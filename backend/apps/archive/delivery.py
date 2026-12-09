"""Stream a digital object's file, whole or in byte ranges (SRS FR-ARC-006, ILMDAS-61).

Audio and video players ask for the part they need (``Range: bytes=start-end``), so a
reader can skip ahead without downloading the whole file. The response is streamed from
object storage in chunks. Access is checked by the caller before this runs.
"""

from __future__ import annotations

import re

from django.conf import settings
from django.http import HttpResponse, StreamingHttpResponse
from django.http.response import HttpResponseBase
from django.utils.http import content_disposition_header

from apps.core.exceptions import ServiceUnavailable
from apps.core.storage import ObjectStorage, ObjectStorageError

from .models import DigitalObject

_RANGE = re.compile(r"^bytes=(\d*)-(\d*)$")


class UnsatisfiableRange(Exception):
    pass


def parse_range(header: str, size: int) -> tuple[int, int] | None:
    """The inclusive byte range a ``Range`` header asks for, or None for the whole file.

    A header we don't support (several ranges, other units) is ignored, as RFC 9110
    allows: the whole file is sent. A range outside the file raises
    ``UnsatisfiableRange`` (416).
    """
    match = _RANGE.match(header.strip()) if header else None
    if not match:
        return None
    first, last = match.groups()
    if not first and not last:
        return None
    if not first:  # the last N bytes
        length = int(last)
        if length == 0 or size == 0:  # RFC 9110: no suffix of an empty file
            raise UnsatisfiableRange
        return max(size - length, 0), size - 1
    start = int(first)
    end = int(last) if last else size - 1
    if start >= size or end < start:
        raise UnsatisfiableRange
    return start, min(end, size - 1)


def wants_start(header: str) -> bool:
    """Whether a request starts at the beginning of the file (counted as one open)."""
    try:
        requested = parse_range(header, 1 << 62)
    except UnsatisfiableRange:
        return False
    return requested is None or requested[0] == 0


def stream_response(
    obj: DigitalObject,
    range_header: str,
    *,
    storage: ObjectStorage | None = None,
    head: bool = False,
) -> HttpResponseBase:
    """A 200 or 206 streaming response for the object's file, or 416 for a bad range.

    With ``head`` the headers are the same but storage is not read and there is no body.
    """
    try:
        requested = parse_range(range_header, obj.size)
    except UnsatisfiableRange:
        refused = HttpResponse(status=416)
        refused["Content-Range"] = f"bytes */{obj.size}"
        return refused

    content_type = obj.mime or "application/octet-stream"
    response: HttpResponseBase
    if head:
        response = HttpResponse(content_type=content_type)
    else:
        storage = storage or ObjectStorage()
        try:
            if requested is None:
                chunks = storage.open_private_range(obj.object_key)
            else:
                chunks = storage.open_private_range(obj.object_key, *requested)
        except ObjectStorageError as exc:
            raise ServiceUnavailable() from exc
        response = StreamingHttpResponse(chunks, content_type=content_type)
    if requested is None:
        response["Content-Length"] = str(obj.size)
    else:
        start, end = requested
        response.status_code = 206
        response["Content-Range"] = f"bytes {start}-{end}/{obj.size}"
        response["Content-Length"] = str(end - start + 1)
    response["Accept-Ranges"] = "bytes"
    response["Content-Disposition"] = (
        content_disposition_header(as_attachment=False, filename=obj.file_name) or "inline"
    )
    response["X-Content-Type-Options"] = "nosniff"
    response["Cache-Control"] = "private, no-store"
    # The e-book reader frames PDFs; allow only our own site and the frontend.
    response.xframe_options_exempt = True  # type: ignore[attr-defined]
    response["Content-Security-Policy"] = f"frame-ancestors 'self' {settings.FRONTEND_BASE_URL}"
    return response
