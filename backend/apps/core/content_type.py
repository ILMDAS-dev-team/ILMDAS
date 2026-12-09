"""Magic byte inspection and content validation for upload controls (SEC-09)."""

from __future__ import annotations

import json

from rest_framework.exceptions import ValidationError

MAX_UPLOAD_SIZE = 10 * 1024 * 1024  # 10 MB limit

ALLOWED_MIME_TYPES = {
    "application/pdf",
    "image/jpeg",
    "image/png",
    "image/tiff",
    "image/gif",
    "application/zip",
    "text/plain",
    "application/json",
    "application/xml",
}


def _detect_media(body: bytes) -> str | None:
    """MP4/M4A, WebM, Ogg, WAV and MP3, from their first bytes."""
    if body[4:8] == b"ftyp":
        # M4A and M4B are audio-only brands; any other MP4 brand may carry video.
        return "audio/mp4" if body[8:11] in (b"M4A", b"M4B") else "video/mp4"
    if body.startswith(b"\x1a\x45\xdf\xa3"):
        return "video/webm"
    if body.startswith(b"OggS"):
        return "audio/ogg"
    if body[:4] == b"RIFF" and body[8:12] == b"WAVE":
        return "audio/wav"
    # MP3: an ID3 tag, or a valid MPEG Layer III frame header. JPEG is checked first.
    if body.startswith(b"ID3") or _is_mp3_frame(body):
        return "audio/mpeg"
    return None


def _is_mp3_frame(body: bytes) -> bool:
    """An MPEG audio Layer III frame header: 11 sync bits, a known version, layer III,
    a usable bitrate and sample rate. A bare ``FF Ex`` prefix (e.g. a UTF-16 BOM) is not."""
    if len(body) < 3 or body[0] != 0xFF or body[1] & 0xE0 != 0xE0:
        return False
    version = (body[1] >> 3) & 0b11
    layer = (body[1] >> 1) & 0b11
    bitrate = body[2] >> 4
    sample_rate = (body[2] >> 2) & 0b11
    return version != 0b01 and layer == 0b01 and bitrate not in (0, 0xF) and sample_rate != 0b11


def detect_mime_type(body: bytes) -> str:
    """Inspect magic bytes to determine the actual content type."""
    if not body:
        return "application/octet-stream"

    # PDF: %PDF-
    if body.startswith(b"%PDF-"):
        return "application/pdf"

    # JPEG: \xff\xd8\xff
    if body.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"

    # PNG: \x89PNG\r\n\x1a\n
    if body.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"

    # WebP: RIFF....WEBP (catalogue covers; not in ALLOWED_MIME_TYPES for other uploads)
    if body[:4] == b"RIFF" and body[8:12] == b"WEBP":
        return "image/webp"

    # Audio and video for archive digital objects (ILMDAS-57). Containers that hold
    # either sound or picture are reported as video here; the object's kind decides.
    media = _detect_media(body)
    if media:
        return media

    # TIFF: II*\x00 (little-endian) or MM\x00* (big-endian)
    if body.startswith(b"II*\x00") or body.startswith(b"MM\x00*"):
        return "image/tiff"

    # GIF: GIF87a or GIF89a
    if body.startswith(b"GIF87a") or body.startswith(b"GIF89a"):
        return "image/gif"

    # ZIP: PK\x03\x04. An EPUB is a ZIP whose first entry is "mimetype".
    if body.startswith(b"PK\x03\x04"):
        if body[30:58] == b"mimetypeapplication/epub+zip":
            return "application/epub+zip"
        return "application/zip"

    # XML: <?xml or <svg
    stripped = body[:1024].strip()
    if stripped.startswith(b"<?xml") or stripped.startswith(b"<svg"):
        return "application/xml"

    # JSON: starts with { or [ and parses cleanly
    if (stripped.startswith(b"{") and stripped.endswith(b"}")) or (
        stripped.startswith(b"[") and stripped.endswith(b"]")
    ):
        try:
            json.loads(body.decode("utf-8"))
            return "application/json"
        except (ValueError, UnicodeDecodeError):
            pass

    # Plain text: validate utf-8 decodability without null bytes
    if b"\x00" not in body[:1024]:
        try:
            body.decode("utf-8")
            return "text/plain"
        except UnicodeDecodeError:
            pass

    return "application/octet-stream"


def validate_upload_content(body: bytes) -> str:
    """Validate upload size and verify content type by inspecting magic bytes."""
    if len(body) > MAX_UPLOAD_SIZE:
        raise ValidationError(
            {"bodyBase64": [f"File size exceeds maximum allowed limit of {MAX_UPLOAD_SIZE} bytes."]}
        )

    mime_type = detect_mime_type(body)
    if mime_type not in ALLOWED_MIME_TYPES:
        allowed = ", ".join(sorted(ALLOWED_MIME_TYPES))
        raise ValidationError(
            {
                "bodyBase64": [
                    f"Content type '{mime_type}' is not permitted. Allowed types: {allowed}."
                ]
            }
        )

    return mime_type
