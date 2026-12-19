"""ClamAV (clamd) antivirus scanning for uploaded objects (SEC-09).

Digital-object and storage uploads are streamed to a configured ``clamd`` daemon
using the INSTREAM protocol and its answer is mapped truthfully to
``MalwareScanStatus``:

- ``OK`` -> ``clean``
- ``FOUND`` -> ``infected`` with the detected signature
- not configured, unreachable, timeout or protocol error -> ``pending``

Only a positive ``OK`` from the real engine marks a file clean. The EICAR test
signature is also rejected locally so the standard antivirus test file is never
accepted while the engine is unavailable.
"""

from __future__ import annotations

import contextlib
import logging
import socket
import struct
from collections.abc import Iterator
from typing import Protocol, TypeGuard, cast

from django.conf import settings

logger = logging.getLogger("ilmdas.scanner")

EICAR_SIGNATURE = b"X5O!P%@AP[4\\PZX54(P^)7CC)7}$EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*"
_EICAR_OVERLAP = len(EICAR_SIGNATURE) - 1

CHUNK_SIZE = 64 * 1024
MAX_RESPONSE_BYTES = 16 * 1024
DEFAULT_TIMEOUT_SECONDS = 60.0

type MemorySource = bytes | bytearray | memoryview


class ReadableSource(Protocol):
    """A seekable binary upload, such as Django's ``UploadedFile`` or ``BytesIO``."""

    def read(self, size: int = -1, /) -> bytes: ...

    def seek(self, offset: int, whence: int = 0, /) -> int: ...


type ScanSource = MemorySource | ReadableSource


class MalwareScanStatus:
    PENDING = "pending"
    CLEAN = "clean"
    INFECTED = "infected"
    SKIPPED = "skipped"


class _EicarDetected(Exception):
    """Raised while streaming when the EICAR test signature is seen locally."""


def _result(status: str, detail: str) -> dict[str, str]:
    return {"status": status, "detail": detail[:255]}


def _pending(reason: str) -> dict[str, str]:
    return _result(MalwareScanStatus.PENDING, f"Not yet scanned: {reason}")


def _infected_eicar() -> dict[str, str]:
    return _result(MalwareScanStatus.INFECTED, "EICAR test malware signature detected")


def _scanner_target() -> tuple[str, int, str, float]:
    """The configured clamd endpoint and timeout, from Django settings."""
    host = str(getattr(settings, "AV_SCANNER_HOST", "") or "").strip()
    socket_path = str(getattr(settings, "AV_SCANNER_SOCKET", "") or "").strip()
    try:
        port = int(getattr(settings, "AV_SCANNER_PORT", 3310) or 3310)
    except (TypeError, ValueError):
        port = 3310
    try:
        timeout = float(
            getattr(settings, "AV_SCANNER_TIMEOUT", DEFAULT_TIMEOUT_SECONDS)
            or DEFAULT_TIMEOUT_SECONDS
        )
    except (TypeError, ValueError):
        timeout = DEFAULT_TIMEOUT_SECONDS
    if timeout <= 0:
        timeout = DEFAULT_TIMEOUT_SECONDS
    return host, port, socket_path, timeout


def _is_memory(source: ScanSource) -> TypeGuard[MemorySource]:
    return isinstance(source, bytes | bytearray | memoryview)


def _rewind(source: ScanSource) -> None:
    if _is_memory(source):
        return
    with contextlib.suppress(OSError, ValueError):
        cast(ReadableSource, source).seek(0)


def _iter_chunks(source: ScanSource) -> Iterator[bytes]:
    """Yield an upload in bounded chunks without loading a large file into memory."""
    if _is_memory(source):
        view = memoryview(source)
        for start in range(0, len(view), CHUNK_SIZE):
            yield bytes(view[start : start + CHUNK_SIZE])
        return
    readable = cast(ReadableSource, source)
    _rewind(readable)
    while True:
        chunk = readable.read(CHUNK_SIZE)
        if not chunk:
            break
        yield bytes(chunk)


def _contains_eicar(chunks: Iterator[bytes]) -> bool:
    """Find the test signature even when it spans two chunks."""
    tail = b""
    for chunk in chunks:
        window = tail + chunk
        if EICAR_SIGNATURE in window:
            return True
        tail = window[-_EICAR_OVERLAP:]
    return False


def _source_has_eicar(source: ScanSource) -> bool:
    if _is_memory(source):
        return EICAR_SIGNATURE in bytes(source)
    try:
        return _contains_eicar(_iter_chunks(source))
    except Exception:
        logger.warning("Could not check an upload for the EICAR test signature")
        return False
    finally:
        _rewind(source)


def _read_response(sock: socket.socket) -> str:
    """Read one NUL-terminated clamd reply, capped so a bad peer cannot exhaust memory."""
    data = bytearray()
    while b"\0" not in data:
        if len(data) >= MAX_RESPONSE_BYTES:
            raise ValueError("clamd response is too large")
        chunk = sock.recv(min(4096, MAX_RESPONSE_BYTES - len(data)))
        if not chunk:
            break
        data.extend(chunk)
    response = bytes(data).split(b"\0", 1)[0].decode("utf-8", "replace").strip()
    if not response:
        raise ValueError("clamd returned an empty response")
    return response


def _send_chunks(sock: socket.socket, source: ScanSource) -> None:
    """Stream INSTREAM length-prefixed chunks and reject EICAR along the way."""
    tail = b""
    for chunk in _iter_chunks(source):
        window = tail + chunk
        if EICAR_SIGNATURE in window:
            raise _EicarDetected
        tail = window[-_EICAR_OVERLAP:]
        sock.sendall(struct.pack("!I", len(chunk)))
        sock.sendall(chunk)
    sock.sendall(struct.pack("!I", 0))


def _clamd_scan(
    source: ScanSource, *, host: str, port: int, socket_path: str, timeout: float
) -> str:
    """Send ``source`` to clamd with INSTREAM and return its raw reply."""
    if socket_path:
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.settimeout(timeout)
        try:
            sock.connect(socket_path)
        except Exception:
            sock.close()
            raise
    else:
        sock = socket.create_connection((host, port), timeout=timeout)
    with sock:
        sock.settimeout(timeout)
        sock.sendall(b"zINSTREAM\0")
        _send_chunks(sock, source)
        return _read_response(sock)


def _interpret_response(response: str) -> dict[str, str]:
    """Map a clamd reply to a scan result; anything but OK/FOUND stays pending."""
    payload = response.strip()
    if payload.lower().startswith("stream:"):
        payload = payload.split(":", 1)[1].strip()
    if payload.upper() == "OK":
        return _result(MalwareScanStatus.CLEAN, "ClamAV scan clean")
    if payload.upper().endswith(" FOUND"):
        signature = payload[: -len(" FOUND")].strip() or "malware"
        return _result(MalwareScanStatus.INFECTED, f"ClamAV detected {signature}")
    logger.warning("Unexpected ClamAV reply: %s", response[:200])
    return _pending("antivirus engine returned an error.")


def scan_object(source: ScanSource, filename: str = "") -> dict[str, str]:
    """Scan ``source`` (bytes or a readable file) with the configured ClamAV daemon.

    This never claims a file is clean unless clamd answers ``OK``. Any missing
    configuration, connection failure, timeout or malformed reply is fail-closed:
    the result is ``pending`` with a truthful reason, which keeps publishing blocked.
    Files are streamed in chunks, so a large archive upload is not loaded into memory.
    """
    if _is_memory(source) and EICAR_SIGNATURE in bytes(source):
        return _infected_eicar()

    host, port, socket_path, timeout = _scanner_target()
    if not socket_path and not host:
        if _source_has_eicar(source):
            return _infected_eicar()
        return _pending("antivirus engine is not configured.")

    try:
        response = _clamd_scan(
            source,
            host=host,
            port=port,
            socket_path=socket_path,
            timeout=timeout,
        )
    except _EicarDetected:
        _rewind(source)
        return _infected_eicar()
    except OSError as exc:
        logger.warning("Antivirus scan unavailable: %s", exc)
        _rewind(source)
        if _source_has_eicar(source):
            return _infected_eicar()
        return _pending("antivirus engine unavailable.")
    except Exception as exc:
        logger.warning("Antivirus scan failed: %s", exc)
        _rewind(source)
        if _source_has_eicar(source):
            return _infected_eicar()
        return _pending("antivirus engine returned an error.")
    finally:
        _rewind(source)
    return _interpret_response(response)
