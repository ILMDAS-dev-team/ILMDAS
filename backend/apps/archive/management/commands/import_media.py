"""Load a folder of the library's own files into the catalogue, before a demo or a launch.

    python manage.py import_media /path/to/folder                 # as demo_archivist
    python manage.py import_media /path/to/folder --as archivist1

The folder holds the files and a ``files.csv`` describing them, one file per row:

    file,title,kind,creator,type,year,language,category,access_level,label,description,
    rights_statement,attribution,source_url,identifier

Only ``file``, ``title`` and ``kind`` (pdf, epub, image, audio or video) are required.
A row is linked to the record with that ``identifier``, or else to the record with that
exact title; a missing record is created and published. The rest default to: type from
the kind, language ``en``, category ``other``, access level ``public``.

Files go through the same checks as a staff upload (real type, size limit, SHA-256), and
only a Digital Archivist or System Administrator may import (ILMDAS-56). Running it again
skips files a record already has. A bad row is reported and the others still load.
"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser
from rest_framework.exceptions import ValidationError

from apps.accounts.models import User
from apps.archive import media_import
from apps.archive import services as archive
from apps.archive.models import DigitalObject
from apps.catalogue import services as catalogue
from apps.catalogue.models import Resource
from apps.core.content_type import detect_mime_type
from apps.core.exceptions import ServiceUnavailable

R = Resource.ResourceType
TYPE_FOR_KIND: dict[str, str] = {
    DigitalObject.Kind.PDF: R.EBOOK,
    DigitalObject.Kind.EPUB: R.EBOOK,
    DigitalObject.Kind.VIDEO: R.VIDEO,
    DigitalObject.Kind.AUDIO: R.AUDIO,
    DigitalObject.Kind.IMAGE: R.DIGITAL_OBJECT,
}


class RowError(Exception):
    pass


def _choice(value: str, choices: Any, field: str, default: str) -> str:
    value = (value or "").strip() or default
    if value not in choices.values:
        raise RowError(f"{field} must be one of: {', '.join(choices.values)}")
    return value


def _first_message(error: ValidationError) -> str:
    detail = error.detail
    if isinstance(detail, dict):
        for messages in detail.values():
            return str(messages[0] if isinstance(messages, list) else messages)
    if isinstance(detail, list) and detail:
        return str(detail[0])
    return str(detail)


class Command(BaseCommand):
    help = "Import a folder of media files (with files.csv) as digital objects."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("folder", help="Folder holding the files and files.csv.")
        parser.add_argument(
            "--as",
            dest="username",
            default="demo_archivist",
            help="The archivist recorded as uploader (default: demo_archivist).",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        folder = Path(options["folder"]).resolve()
        listing = folder / "files.csv"
        if not listing.is_file():
            raise CommandError(f"No files.csv in {folder}.")
        actor = User.objects.filter(username=options["username"]).first()
        if actor is None:
            raise CommandError(f"No user {options['username']!r}.")
        if not actor.is_archivist:
            raise CommandError("Only a Digital Archivist or System Administrator may import files.")

        with listing.open(encoding="utf-8-sig", newline="") as handle:
            rows = list(csv.DictReader(handle))
        loaded = unchanged = failed = 0
        for number, row in enumerate(rows, start=2):  # row 1 is the header
            row = {key.strip(): (value or "").strip() for key, value in row.items() if key}
            try:
                uploaded = self._import(folder, row, actor)
            except RowError as exc:
                self.stderr.write(f"Row {number} ({row.get('file', '?')}): {exc}")
                failed += 1
                continue
            except ServiceUnavailable as exc:
                raise CommandError("Object storage is not reachable. Start MinIO.") from exc
            loaded += uploaded
            unchanged += not uploaded
        self.stdout.write(
            self.style.SUCCESS(
                f"Imported {loaded} files; {unchanged} already there; {failed} failed."
            )
        )
        if failed:
            raise CommandError(f"{failed} rows could not be imported.")

    def _import(self, folder: Path, row: dict[str, str], actor: User) -> bool:
        name, title = row.get("file", ""), row.get("title", "")
        if not name or not title:
            raise RowError("file and title are required.")
        path = (folder / name).resolve()
        if folder not in path.parents or not path.is_file():
            raise RowError("the file is not in the folder.")
        kind = _choice(row.get("kind", ""), DigitalObject.Kind, "kind", "")
        # Check the type before creating a record, so a wrong file leaves nothing behind.
        with path.open("rb") as handle:
            detected = detect_mime_type(handle.read(4096))
        if detected not in archive.KIND_TYPES[kind]:
            raise RowError(f"this is not a {archive.KIND_FORMATS[kind]} file.")

        resource = self._resource(row, title, kind, actor)
        try:
            _, uploaded = media_import.attach(
                resource,
                path,
                kind=kind,
                actor=actor,
                label=row.get("label", ""),
                rights={key: row.get(key, "") for key in media_import.RIGHTS_FIELDS},
            )
        except ValidationError as exc:
            raise RowError(_first_message(exc)) from exc
        return uploaded

    def _resource(self, row: dict[str, str], title: str, kind: str, actor: User) -> Resource:
        identifier = row.get("identifier", "")
        if identifier:
            found = Resource.objects.filter(identifier=identifier).first()
            if found is None:
                raise RowError(f"no record {identifier}.")
            return found
        found = Resource.objects.filter(title__iexact=title).order_by("pk").first()
        if found is not None:
            return found
        data = {
            "title": title,
            "creator": row.get("creator", ""),
            "resource_type": _choice(row.get("type", ""), R, "type", TYPE_FOR_KIND[kind]),
            "publication_date": row.get("year", ""),
            "language": _choice(row.get("language", ""), Resource.Language, "language", "en"),
            "category": _choice(row.get("category", ""), Resource.Category, "category", "other"),
            "access_level": _choice(
                row.get("access_level", ""), Resource.AccessLevel, "access_level", "public"
            ),
            "description": row.get("description", "")[:2000],
        }
        resource = catalogue.create_resource(data, actor=actor)
        return catalogue.publish_resource(resource, actor=actor)
