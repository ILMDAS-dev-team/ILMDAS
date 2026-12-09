"""Loading media into digital objects: checked downloads, the demo seed, a folder import."""

from __future__ import annotations

import hashlib
import io
from pathlib import Path

import pytest
from django.core.management import CommandError, call_command
from django.test import override_settings
from django.utils import timezone

from apps.accounts.constants import ROLE_DIGITAL_ARCHIVIST, ROLE_LIBRARIAN
from apps.accounts.testing import make_user
from apps.archive import media_import
from apps.archive.models import DigitalObject
from apps.archive.testing import FakeStorage, use_fake_storage
from apps.catalogue.management.commands.seed_demo_catalogue import media_manifest
from apps.catalogue.models import Resource

PDF = b"%PDF-1.4\n%%EOF\n"
HEADS = {
    "pdf": PDF,
    "video": b"\x1a\x45\xdf\xa3" + b"\x00" * 32,
    "audio": b"OggS" + b"\x00" * 32,
    "image": b"\xff\xd8\xff\xe0" + b"\x00" * 32,
}


@pytest.fixture(autouse=True)
def fake_storage(monkeypatch):
    return use_fake_storage(monkeypatch)


@pytest.fixture(autouse=True)
def waits(monkeypatch):
    """Record the pauses between downloads instead of sleeping."""
    slept: list[float] = []
    monkeypatch.setattr(media_import.time, "sleep", slept.append)
    return slept


# ---- Checked downloads ----


class _Response(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def test_a_download_is_checked_and_then_reused_offline(tmp_path, monkeypatch):
    body = b"open licence"
    calls = []

    def fake_urlopen(request, timeout):
        calls.append(request.full_url)
        return _Response(body)

    monkeypatch.setattr(media_import.urllib.request, "urlopen", fake_urlopen)
    dest = tmp_path / "file.bin"
    sha1 = hashlib.sha1(body).hexdigest()  # noqa: S324
    assert media_import.download("https://example.org/f", dest, sha1=sha1).read_bytes() == body
    media_import.download("https://example.org/f", dest, sha1=sha1)  # cached: no request
    assert len(calls) == 1


def test_a_download_with_the_wrong_checksum_is_not_kept(tmp_path, monkeypatch):
    monkeypatch.setattr(media_import.urllib.request, "urlopen", lambda r, timeout: _Response(b"x"))
    dest = tmp_path / "file.bin"
    with pytest.raises(media_import.DownloadError, match="checksum"):
        media_import.download("https://example.org/f", dest, sha1="0" * 40)
    assert list(tmp_path.iterdir()) == []


def test_a_busy_server_is_asked_again_after_it_says_when(tmp_path, monkeypatch, waits):
    import urllib.error

    body = b"open licence"
    answers: list[object] = [
        urllib.error.HTTPError(
            "https://example.org/f", 429, "Too many", _headers({"Retry-After": "7"}), None
        ),
        _Response(body),
    ]

    def busy_then_ok(request, timeout):
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(media_import.urllib.request, "urlopen", busy_then_ok)
    sha1 = hashlib.sha1(body).hexdigest()  # noqa: S324
    assert media_import.download("https://example.org/f", tmp_path / "f", sha1=sha1).exists()
    assert waits == [7, media_import.PAUSE_SECONDS]


def _headers(values):
    from email.message import Message

    message = Message()
    for key, value in values.items():
        message[key] = value
    return message


def test_offline_is_a_download_error(tmp_path, monkeypatch):
    def offline(request, timeout):
        raise OSError("network is unreachable")

    monkeypatch.setattr(media_import.urllib.request, "urlopen", offline)
    with pytest.raises(media_import.DownloadError):
        media_import.download("https://example.org/f", tmp_path / "f", sha1="0" * 40)


# ---- seed_demo_catalogue --media ----


def _fake_download(url, dest, *, sha1, timeout=120):
    """Write a small file of the right type, unique per source, instead of fetching."""
    entry = next(e for e in media_manifest() if e["url"] == url)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(HEADS[entry["kind"]] + entry["file_name"].encode())
    return dest


@pytest.mark.django_db
@override_settings(DEBUG=True)
def test_seed_media_attaches_each_open_licence_file_once(monkeypatch, tmp_path):
    monkeypatch.setattr(media_import, "download", _fake_download)
    with override_settings(BASE_DIR=tmp_path):
        call_command("seed_demo_catalogue", "--with-accounts", "--media")
        call_command("seed_demo_catalogue", "--media")  # nothing new the second time

    manifest = media_manifest()
    sourced = DigitalObject.objects.exclude(source_url="")
    assert sourced.count() == len(manifest)
    assert not sourced.exclude(status=DigitalObject.Status.COMPLETE).exists()
    assert set(sourced.values_list("created_by__username", flat=True)) == {"demo_archivist"}

    coffee = Resource.objects.get(identifier="DEMO-0020")
    video = coffee.digital_objects.get()
    assert video.kind == "video"
    assert video.rights_statement == "CC BY-SA 4.0"
    assert "Wikimedia Commons" in video.attribution
    assert video.source_url.startswith("https://commons.wikimedia.org/")
    assert video.duration_seconds == 30  # from the manifest: mutagen can't read WebM

    # A real book replaces the generated placeholder PDF rather than adding a second one.
    history = Resource.objects.get(identifier="DEMO-0003")
    assert history.digital_objects.count() == 1
    assert history.digital_objects.get().source_url

    # Two-part recordings keep their labels, in order, for the player's part picker.
    anthems = Resource.objects.get(identifier="DEMO-0023").digital_objects.order_by("sequence")
    assert [o.label for o in anthems] == [e["label"] for e in manifest if e["row"] == 23]


@pytest.mark.django_db
@override_settings(DEBUG=True)
def test_seed_media_offline_skips_with_a_warning(monkeypatch, tmp_path):
    def offline(url, dest, *, sha1, timeout=120):
        raise media_import.DownloadError("network is unreachable")

    monkeypatch.setattr(media_import, "download", offline)
    err = io.StringIO()
    with override_settings(BASE_DIR=tmp_path):
        call_command("seed_demo_catalogue", "--media", stderr=err)
    assert "Skipped" in err.getvalue()
    assert not DigitalObject.objects.exclude(source_url="").exists()


@pytest.mark.django_db
@override_settings(DEBUG=True)
def test_seed_media_needs_storage():
    with pytest.raises(CommandError, match="--media"):
        call_command("seed_demo_catalogue", "--media", "--no-files")


# ---- import_media ----


def _folder(tmp_path: Path, csv_text: str, files: dict[str, bytes]) -> Path:
    for name, body in files.items():
        (tmp_path / name).write_bytes(body)
    (tmp_path / "files.csv").write_text(csv_text, encoding="utf-8")
    return tmp_path


@pytest.mark.django_db
def test_import_creates_records_and_files_and_is_safe_to_run_again(tmp_path):
    make_user("archivist-import", ROLE_DIGITAL_ARCHIVIST)
    existing = Resource.objects.create(
        identifier="RES-IMP-1",
        title="Gadaa lecture",
        resource_type=Resource.ResourceType.VIDEO,
        status=Resource.ResourceStatus.PUBLISHED,
        published_at=timezone.now(),
    )
    folder = _folder(
        tmp_path,
        "file,title,kind,type,language,category,access_level,label,rights_statement\n"
        "song.ogg,Weedduu Jimmaa,audio,audio,om,literature,member,Side A,IQQO\n"
        "talk.webm,Gadaa lecture,video,,,,,,\n",
        {"song.ogg": HEADS["audio"] + b"song", "talk.webm": HEADS["video"] + b"talk"},
    )
    out = io.StringIO()
    call_command("import_media", str(folder), "--as", "archivist-import", stdout=out)
    assert "Imported 2 files" in out.getvalue()

    song = Resource.objects.get(title="Weedduu Jimmaa")
    assert (song.status, song.language, song.access_level) == ("published", "om", "member")
    track = song.digital_objects.get()
    assert (track.kind, track.label, track.rights_statement, track.mime) == (
        "audio",
        "Side A",
        "IQQO",
        "audio/ogg",
    )
    assert existing.digital_objects.get().mime == "video/webm"  # matched by title

    again = io.StringIO()
    call_command("import_media", str(folder), "--as", "archivist-import", stdout=again)
    assert "Imported 0 files; 2 already there" in again.getvalue()
    assert DigitalObject.objects.count() == 2


@pytest.mark.django_db
def test_import_reports_bad_rows_and_loads_the_rest(tmp_path):
    make_user("archivist-bad", ROLE_DIGITAL_ARCHIVIST)
    folder = _folder(
        tmp_path,
        "file,title,kind\n"
        "map.jpg,A map,image\n"
        "song.ogg,Wrong kind,pdf\n"
        "../outside.pdf,Escape,pdf\n"
        "missing.pdf,Missing,pdf\n"
        "notes.pdf,Bad kind,book\n",
        {"map.jpg": HEADS["image"], "song.ogg": HEADS["audio"], "notes.pdf": PDF},
    )
    err = io.StringIO()
    with pytest.raises(CommandError, match="4 rows"):
        call_command("import_media", str(folder), "--as", "archivist-bad", stderr=err)
    messages = err.getvalue()
    assert "Row 3 (song.ogg)" in messages  # a recording listed as a PDF is refused by type
    assert "Row 4" in messages and "Row 5" in messages and "Row 6" in messages
    assert Resource.objects.get(title="A map").digital_objects.get().kind == "image"
    assert not Resource.objects.filter(title__in=["Wrong kind", "Escape", "Missing"]).exists()
    assert len(FakeStorage.bodies) == 1


@pytest.mark.django_db
def test_only_archivists_may_import(tmp_path):
    make_user("librarian-import", ROLE_LIBRARIAN)
    folder = _folder(tmp_path, "file,title,kind\n", {})
    with pytest.raises(CommandError, match="Digital Archivist"):
        call_command("import_media", str(folder), "--as", "librarian-import")
