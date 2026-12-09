"""Reading the ``Range`` header for streamed files (SRS FR-ARC-006)."""

from __future__ import annotations

import pytest

from apps.archive.delivery import UnsatisfiableRange, parse_range, wants_start
from apps.core.content_type import detect_mime_type


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        ("", None),
        ("bytes=0-99", (0, 99)),
        ("bytes=100-", (100, 999)),
        ("bytes=-100", (900, 999)),
        ("bytes=-5000", (0, 999)),  # more than the file: the whole file
        ("bytes=990-5000", (990, 999)),  # the end is clipped to the file
        ("bytes=0-1,5-9", None),  # several ranges: the whole file instead
        ("items=0-9", None),  # another unit: ignored
        ("bytes=-", None),
    ],
)
def test_parse_range(header, expected):
    assert parse_range(header, 1000) == expected


@pytest.mark.parametrize("header", ["bytes=1000-", "bytes=1500-1600", "bytes=9-3", "bytes=-0"])
def test_unsatisfiable_ranges(header):
    with pytest.raises(UnsatisfiableRange):
        parse_range(header, 1000)


def test_an_open_is_a_request_from_the_start():
    assert wants_start("")
    assert wants_start("bytes=0-")
    assert not wants_start("bytes=500-")


@pytest.mark.parametrize(
    ("head", "mime"),
    [
        (b"\x00\x00\x00\x18ftypisom", "video/mp4"),
        (b"\x00\x00\x00\x18ftypM4A ", "audio/mp4"),
        (b"\x1a\x45\xdf\xa3\x01\x00", "video/webm"),
        (b"OggS\x00\x02", "audio/ogg"),
        (b"RIFF\x24\x00\x00\x00WAVEfmt ", "audio/wav"),
        (b"RIFF\x24\x00\x00\x00WEBPVP8 ", "image/webp"),
        (b"ID3\x04\x00", "audio/mpeg"),
        (b"\xff\xfb\x90\x00", "audio/mpeg"),
        (b"\xff\xd8\xff\xe0", "image/jpeg"),
        (b"PK\x03\x04" + b"\x00" * 26 + b"mimetypeapplication/epub+zip", "application/epub+zip"),
        (b"PK\x03\x04" + b"\x00" * 26 + b"word/document.xml", "application/zip"),
    ],
)
def test_media_types_are_recognised_from_their_first_bytes(head, mime):
    assert detect_mime_type(head) == mime
