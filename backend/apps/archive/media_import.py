"""Put media files into digital objects: from a checked download or a local folder.

Used by ``seed_demo_catalogue --media`` (open-licence samples from the manifest) and by
``import_media`` (the library's own files). Both go through ``services.upload_file``,
so type, size and checksum rules are the same as a staff upload (ILMDAS-57). Running
again never adds a second copy of a file a record already has.
"""

from __future__ import annotations

import hashlib
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from django.core.files.uploadedfile import UploadedFile

from apps.catalogue.models import Resource

from . import services
from .models import DigitalObject

USER_AGENT = "ILMDAS-demo-seed/1.0 (open-licence sample loader)"
CHUNK_SIZE = 1024 * 1024
RIGHTS_FIELDS = ("rights_statement", "attribution", "source_url")
# Wikimedia limits how fast one client may fetch: wait between files, and back off when
# it answers 429 (too many requests) or 503.
PAUSE_SECONDS = 2.0
RETRY_WAITS = (10, 30, 60)
RETRY_STATUSES = (429, 503)


class DownloadError(Exception):
    """A file could not be fetched, or it did not match its published checksum."""


def file_digest(path: Path, algorithm: str = "sha256") -> str:
    digest = hashlib.new(algorithm)
    with path.open("rb") as handle:
        while chunk := handle.read(CHUNK_SIZE):
            digest.update(chunk)
    return digest.hexdigest()


def download(url: str, dest: Path, *, sha1: str, timeout: int = 120) -> Path:
    """Fetch ``url`` to ``dest`` once, checked against the SHA-1 the source publishes.

    A file already in ``dest`` with the right checksum is reused, so later runs work
    offline. A partial or wrong download is removed, never kept. When the server says it
    is busy (429 or 503) the fetch waits and tries again, a few times.
    """
    if dest.exists() and file_digest(dest, "sha1") == sha1:
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    for wait in (*RETRY_WAITS, None):
        try:
            _fetch(url, dest, sha1=sha1, timeout=timeout)
        except DownloadError as exc:
            status = getattr(exc.__cause__, "code", None)
            if wait is None or status not in RETRY_STATUSES:
                raise
            retry_after = getattr(exc.__cause__, "headers", {}).get("Retry-After", "")
            time.sleep(int(retry_after) if retry_after.isdigit() else wait)
            continue
        time.sleep(PAUSE_SECONDS)  # be gentle with the next request
        return dest
    raise AssertionError("unreachable")  # pragma: no cover


def _fetch(url: str, dest: Path, *, sha1: str, timeout: int) -> None:
    partial = dest.with_name(dest.name + ".part")
    digest = hashlib.sha1()  # noqa: S324 - matches the checksum Wikimedia Commons publishes
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})  # noqa: S310
    try:
        with (
            urllib.request.urlopen(request, timeout=timeout) as response,  # noqa: S310
            partial.open("wb") as out,
        ):
            while chunk := response.read(CHUNK_SIZE):
                digest.update(chunk)
                out.write(chunk)
    except OSError as exc:  # URLError and timeouts are OSErrors
        partial.unlink(missing_ok=True)
        raise DownloadError(f"{url}: {exc}") from exc
    if digest.hexdigest() != sha1:
        partial.unlink(missing_ok=True)
        raise DownloadError(f"{url}: the file does not match its published checksum")
    partial.replace(dest)


def attach(
    resource: Resource,
    path: Path,
    *,
    kind: str,
    actor: Any,
    label: str = "",
    file_name: str = "",
    rights: dict[str, str] | None = None,
    duration_seconds: int | None = None,
    replace_placeholder: bool = False,
) -> tuple[DigitalObject, bool]:
    """Upload ``path`` as one of ``resource``'s files. Returns the object and whether it
    was uploaded now (False when the record already had this exact file).

    ``replace_placeholder`` puts the file into the record's existing object of that kind
    that has no source yet (the generated demo PDF) instead of adding another.
    """
    details = {key: value for key, value in (rights or {}).items() if key in RIGHTS_FIELDS}
    if label:
        details["label"] = label

    checksum = file_digest(path)
    same = resource.digital_objects.filter(
        sha256=checksum, status=DigitalObject.Status.COMPLETE
    ).first()
    if same is not None:
        return same, False

    objects = resource.digital_objects.filter(kind=kind)
    target = None
    if replace_placeholder:
        target = objects.filter(source_url="").first()
    if target is None:
        # An earlier attempt that failed or never uploaded: reuse it, so re-runs never
        # pile up empty objects.
        target = objects.exclude(status=DigitalObject.Status.COMPLETE).filter(label=label).first()
    if target is None:
        target = services.register_object(resource, {"kind": kind, **details}, actor=actor)
    elif details:
        target = services.update_object(target, details, actor=actor)

    with path.open("rb") as handle:
        upload = UploadedFile(handle, name=file_name or path.name, size=path.stat().st_size)
        target = services.upload_file(target, upload, actor=actor)
    if target.duration_seconds is None and duration_seconds:
        target.duration_seconds = duration_seconds
        target.save(update_fields=["duration_seconds", "updated_at"])
    return target, True
