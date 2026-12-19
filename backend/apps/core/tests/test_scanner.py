"""ClamAV (clamd) protocol tests and fail-closed scanner status behavior."""

from __future__ import annotations

import io
import os
import socket
import tempfile
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from types import TracebackType
from typing import Self

import pytest
from django.test import override_settings

from apps.core.scanner import (
    EICAR_SIGNATURE,
    MAX_RESPONSE_BYTES,
    MalwareScanStatus,
    scan_object,
)

SAFE_BODY = b"%PDF-1.4\nsafe catalogue content\n%%EOF"
CLAMAV_OK = b"stream: OK\0"
CLAMAV_FOUND = b"stream: Eicar-Signature FOUND\0"


class _FakeClamd:
    """One-shot clamd server that records the INSTREAM payload it received."""

    def __init__(self, server: socket.socket, response: bytes) -> None:
        self.server = server
        self.response = response
        self.received = bytearray()
        self.command = b""
        self.errors: list[str] = []
        self.thread = threading.Thread(target=self._serve, daemon=True)

    def __enter__(self) -> Self:
        self.thread.start()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.server.close()
        self.thread.join(timeout=5)
        if self.thread.is_alive():
            self.errors.append("fake clamd server did not finish")

    def _serve(self) -> None:
        try:
            self.server.settimeout(5)
            conn, _address = self.server.accept()
            with conn:
                conn.settimeout(3)
                buffer = bytearray()
                while b"\0" not in buffer:
                    part = conn.recv(4096)
                    if not part:
                        return
                    buffer.extend(part)
                end = buffer.index(0)
                self.command = bytes(buffer[:end])
                del buffer[: end + 1]
                while True:
                    length = int.from_bytes(self._read_exact(conn, buffer, 4), "big")
                    if length == 0:
                        break
                    self.received.extend(self._read_exact(conn, buffer, length))
                conn.sendall(self.response)
        except Exception as exc:  # pragma: no cover - asserted through self.errors
            self.errors.append(repr(exc))

    @staticmethod
    def _read_exact(conn: socket.socket, buffer: bytearray, size: int) -> bytes:
        while len(buffer) < size:
            part = conn.recv(4096)
            if not part:
                raise EOFError("connection closed before the stream ended")
            buffer.extend(part)
        data = bytes(buffer[:size])
        del buffer[:size]
        return data

    def check(self, expected_body: bytes) -> None:
        assert not self.errors, self.errors
        assert self.command == b"zINSTREAM"
        assert bytes(self.received) == expected_body


@contextmanager
def _fake_unix_clamd(response: bytes) -> Iterator[tuple[str, _FakeClamd]]:
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "clamd.sock")
        server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        server.bind(path)
        server.listen(1)
        with _FakeClamd(server, response) as fake:
            yield path, fake


@contextmanager
def _fake_tcp_clamd(response: bytes) -> Iterator[tuple[int, _FakeClamd]]:
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind(("127.0.0.1", 0))
    server.listen(1)
    port = int(server.getsockname()[1])
    with _FakeClamd(server, response) as fake:
        yield port, fake


def test_eicar_is_rejected_without_an_engine_configured() -> None:
    result = scan_object(b"%PDF-1.4\n" + EICAR_SIGNATURE)
    assert result["status"] == MalwareScanStatus.INFECTED
    assert "EICAR" in result["detail"]


def test_unconfigured_engine_stays_pending_truthfully() -> None:
    result = scan_object(SAFE_BODY, "book.pdf")
    assert result["status"] == MalwareScanStatus.PENDING
    assert "not yet scanned" in result["detail"].lower()
    assert "not configured" in result["detail"].lower()
    assert "clean" not in result["detail"].lower()


def test_streaming_file_is_scanned_and_rewound() -> None:
    body = b"%PDF-1.4\n" + b"a" * 150_000 + b"\n%%EOF"
    stream = io.BytesIO(body)
    with _fake_tcp_clamd(CLAMAV_OK) as (port, fake):
        with override_settings(
            AV_SCANNER_HOST="127.0.0.1",
            AV_SCANNER_PORT=port,
            AV_SCANNER_SOCKET="",
            AV_SCANNER_TIMEOUT=2,
        ):
            result = scan_object(stream, "book.pdf")
        fake.check(body)
    assert result["status"] == MalwareScanStatus.CLEAN
    assert stream.tell() == 0


def test_eicar_split_across_chunks_is_detected_while_streaming() -> None:
    payload = b"A" * (65536 - 2) + EICAR_SIGNATURE + b"B" * 100
    stream = io.BytesIO(payload)
    result = scan_object(stream)
    assert result["status"] == MalwareScanStatus.INFECTED
    assert "EICAR" in result["detail"]
    assert stream.tell() == 0


def test_unreachable_engine_stays_pending_truthfully() -> None:
    probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    probe.bind(("127.0.0.1", 0))
    port = int(probe.getsockname()[1])
    probe.close()
    with override_settings(
        AV_SCANNER_HOST="127.0.0.1",
        AV_SCANNER_PORT=port,
        AV_SCANNER_SOCKET="",
        AV_SCANNER_TIMEOUT=0.5,
    ):
        result = scan_object(SAFE_BODY)
    assert result["status"] == MalwareScanStatus.PENDING
    assert "unavailable" in result["detail"].lower()
    assert "clean" not in result["detail"].lower()


def test_clamd_clean_reply_marks_file_clean_and_streams_body() -> None:
    body = b"%PDF-1.4\n" + b"a" * 150_000 + b"\n%%EOF"
    with _fake_tcp_clamd(CLAMAV_OK) as (port, fake):
        with override_settings(
            AV_SCANNER_HOST="127.0.0.1",
            AV_SCANNER_PORT=port,
            AV_SCANNER_SOCKET="",
            AV_SCANNER_TIMEOUT=2,
        ):
            result = scan_object(body, "book.pdf")
        fake.check(body)
    assert result == {
        "status": MalwareScanStatus.CLEAN,
        "detail": "ClamAV scan clean",
    }


def test_clamd_found_reply_reports_signature_as_infected() -> None:
    with _fake_unix_clamd(CLAMAV_FOUND) as (path, fake):
        with override_settings(
            AV_SCANNER_HOST="",
            AV_SCANNER_SOCKET=path,
            AV_SCANNER_TIMEOUT=2,
        ):
            result = scan_object(SAFE_BODY, "book.pdf")
        fake.check(SAFE_BODY)
    assert result["status"] == MalwareScanStatus.INFECTED
    assert "Eicar-Signature" in result["detail"]


@pytest.mark.parametrize(
    "reply",
    [
        b"stream: INSTREAM size limit exceeded. ERROR\0",
        b'<?xml version="1.0"?><error>bad</error>\0',
    ],
)
def test_unexpected_clamd_reply_stays_pending(reply: bytes) -> None:
    with (
        _fake_unix_clamd(reply) as (path, _fake),
        override_settings(
            AV_SCANNER_HOST="",
            AV_SCANNER_SOCKET=path,
            AV_SCANNER_TIMEOUT=2,
        ),
    ):
        result = scan_object(SAFE_BODY)
    assert result["status"] == MalwareScanStatus.PENDING
    assert "error" in result["detail"].lower()
    assert "clean" not in result["detail"].lower()


def test_empty_reply_and_oversized_reply_stay_pending() -> None:
    with (
        _fake_unix_clamd(b"") as (path, _fake),
        override_settings(
            AV_SCANNER_HOST="",
            AV_SCANNER_SOCKET=path,
            AV_SCANNER_TIMEOUT=2,
        ),
    ):
        empty = scan_object(SAFE_BODY)
    assert empty["status"] == MalwareScanStatus.PENDING
    assert "clean" not in empty["detail"].lower()

    oversized = b"x" * (MAX_RESPONSE_BYTES + 100) + b"\0"
    with (
        _fake_unix_clamd(oversized) as (path, _fake),
        override_settings(
            AV_SCANNER_HOST="",
            AV_SCANNER_SOCKET=path,
            AV_SCANNER_TIMEOUT=2,
        ),
    ):
        too_big = scan_object(SAFE_BODY)
    assert too_big["status"] == MalwareScanStatus.PENDING
    assert "clean" not in too_big["detail"].lower()
