"""Demo records (and optionally demo accounts) for showing the public catalogue.

Development only: refuses to run unless DEBUG is on. Safe to run again: records are
matched on their ``DEMO-*`` identifiers and updated in place.

    python manage.py seed_demo_catalogue                  # records only
    python manage.py seed_demo_catalogue --with-accounts  # plus plans and demo users
    python manage.py seed_demo_catalogue --reset          # delete DEMO-* records first
    python manage.py seed_demo_catalogue --no-files       # skip covers and PDFs (no MinIO)
    python manage.py seed_demo_catalogue --media          # plus real open-licence media

Most demo e-books get a small generated PDF, stored as a digital object like an
archivist's upload, and many get a cover. A few are left without, to show "Digital copy
coming soon" and the cover placeholder. The printed books get physical copies with call
numbers and shelf locations.

With --media, the real works some records describe get their files (about 90 MB, listed
in ``demo_media/manifest.json``): three public-domain books, two videos, four recordings,
a map, a photograph and two manuscript pages, each with its licence and source.

Demo users (password from --password, default below):
- demo_librarian: catalogue staff; approves the demo membership.
- demo_archivist: digital archivist; the only demo user who may upload files.
- demo_member: an active "Demo: History" plan. History opens; Science stays locked.
- demo_reader: signed in, no plan. Sees the plans that would open a book.
"""

from __future__ import annotations

import json
import struct
import zlib
from datetime import timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.accounts.constants import ROLE_DIGITAL_ARCHIVIST, ROLE_LIBRARIAN
from apps.accounts.models import Role, User, UserRole, seed_roles
from apps.archive import media_import
from apps.archive import services as archive
from apps.archive.models import DigitalObject
from apps.catalogue import services as catalogue
from apps.catalogue.models import Resource
from apps.catalogue.taxonomy import seed_reference_data
from apps.circulation.models import PhysicalItem
from apps.core.exceptions import ServiceUnavailable
from apps.core.storage import ObjectStorageError
from apps.membership import services as membership
from apps.membership.models import MemberCategory, MembershipPlan

DEMO_PREFIX = "DEMO-"
DEFAULT_PASSWORD = "Demo@ILMDAS-2026"  # noqa: S105  # pragma: allowlist secret

R = Resource.ResourceType
A = Resource.AccessLevel
C = Resource.Category

# title, creator, type, year, language, category, access level, description
RECORDS: list[tuple[str, str, str, str, str, str, str, str]] = [
    ("Seenaa Oromoo: Jalqaba Hanga Har'aa", "Mohammed Hassen", R.EBOOK, "2019", "om", C.HISTORY, A.PUBLIC,
     "A short history of the Oromo people from early times to the present, written for general readers."),
    ("The Gadaa System Explained", "Asmarom Legesse", R.EBOOK, "2006", "en", C.HISTORY, A.MEMBER,
     "How generation grades, assemblies and elections worked in the Gadaa system."),
    ("A History of Ethiopia, Nubia and Abyssinia", "E. A. Wallis Budge", R.EBOOK, "1928", "en", C.HISTORY, A.MEMBER,
     "Budge's survey of Ethiopian and Nubian history from ancient times to the twentieth century."),
    ("Introduction to Programming with Python", "Abebe Kebede", R.EBOOK, "2022", "en", C.COMPUTER_SCIENCE, A.PUBLIC,
     "A first course in programming, with exercises after each chapter."),
    ("Database Systems for Libraries", "Hana Tesfaye", R.EBOOK, "2021", "en", C.COMPUTER_SCIENCE, A.MEMBER, ""),
    ("Mallattoolee COVID-19", "U.S. Centers for Disease Control and Prevention", R.EBOOK, "2020", "om", C.SCIENCE,
     A.PUBLIC, "A health leaflet in Afaan Oromoo on the symptoms of COVID-19 and when to get care."),
    ("Basic Chemistry for Secondary Schools", "Tadesse Bekele", R.EBOOK, "2017", "en", C.SCIENCE, A.MEMBER, ""),
    ("Oduu Durii: Collected Folk Tales", "Gemechu Megerssa", R.EBOOK, "2015", "om", C.LITERATURE, A.PUBLIC,
     "Folk tales told across Oromia, collected with notes on where each was heard."),
    ("ፍቅር እስከ መቃብር", "Haddis Alemayehu", R.BOOK, "1966", "am", C.LITERATURE, A.PUBLIC,
     "The much-loved Amharic novel of love and social change in early twentieth-century Gojjam."),
    ("Things Fall Apart", "Chinua Achebe", R.BOOK, "1958", "en", C.LITERATURE, A.PUBLIC, ""),
    ("Society and Change in Ethiopia", "Bahru Zewde", R.EBOOK, "2002", "en", C.SOCIAL_SCIENCES, A.MEMBER, ""),
    ("A Grammar of the Galla Language", "Karl Tutschek", R.EBOOK, "1845", "en", C.REFERENCE, A.PUBLIC,
     "One of the first printed grammars of Afaan Oromoo. \"Galla\" is an old outsiders' name for the Oromo, "
     "now considered offensive; it is kept here only as the book's original title."),
    ("Research Methods Handbook", "Addis Ababa University", R.EBOOK, "2016", "en", C.REFERENCE, A.RESTRICTED, ""),
    ("Networks and the Internet", "Samuel Girma", R.EBOOK, "2023", "en", C.COMPUTER_SCIENCE, A.PUBLIC, ""),
    ("Ethiopian Journal of Science", "Ethiopian Academy of Sciences", R.JOURNAL, "2024", "en", C.SCIENCE, A.PUBLIC, ""),
    ("Water Quality in the Awash Basin", "Lensa Dinka", R.ARTICLE, "2023", "en", C.SCIENCE, A.MEMBER, ""),
    ("Afaan Oromoo in Primary Schools", "Chaltu Gudina", R.THESIS, "2021", "om", C.SOCIAL_SCIENCES, A.MEMBER, ""),
    ("Annual Library Statistics Report", "ILMDAS Library", R.REPORT, "2025", "en", C.REFERENCE, A.PUBLIC, ""),
    ("Journal of Oromo Studies", "Oromo Studies Association", R.JOURNAL, "2022", "en", C.HISTORY, A.MEMBER, ""),
    ("Buna Qalaa: Traditional Coffee Roasting", "Keria T", R.VIDEO, "2026", "om", C.SOCIAL_SCIENCES, A.PUBLIC,
     "The coffee roasting ceremony, Buna Qalaa, filmed step by step. Among the Borana Oromo it is "
     "a central sign of hospitality."),
    ("Oromo Talk Show with Habtamu Lamu", "Qaanqee Show", R.VIDEO, "2017", "om", C.SOCIAL_SCIENCES, A.MEMBER,
     "An Afaan Oromoo television talk show."),
    ("ሳይንስ ለልጆች", "EBC", R.VIDEO, "2021", "am", C.SCIENCE, A.PUBLIC, ""),
    ("Historical National Anthems of Ethiopia", "Kevork Nalbandian and others", R.AUDIO, "1930", "am", C.HISTORY,
     A.PUBLIC, "Two recordings: the imperial anthem sung from 1930 to 1974, and the anthem of 1975 to 1992."),
    ("Fikir Eske Mekabir (Audiobook)", "Haddis Alemayehu", R.AUDIOBOOK, "2020", "am", C.LITERATURE, A.MEMBER, ""),
    ("Speeches of Emperor Haile Selassie I", "Imperial Ethiopian Government", R.AUDIO, "1955", "am", C.HISTORY,
     A.MEMBER, "The 1955 address on constitutional reform and the 1968 United Nations Day speech on human rights."),
    ("Letters of Abba Jifar II", "Abba Jifar II", R.MANUSCRIPT, "1890", "om", C.HISTORY, A.RESTRICTED,
     "Court letters from the Kingdom of Jimma, digitised from the originals."),
    ("Map of Abyssinia and the Source of the Nile", "James Bruce", R.MAP, "1790", "en", C.REFERENCE, A.PUBLIC,
     "Bruce's map of his travels, centred on Lake Tana, from Gondar south to the springs of the Blue Nile."),
    ("Haile Selassie in His Study, Addis Ababa", "U.S. Office of War Information", R.DIGITAL_OBJECT, "1942", "en",
     C.HISTORY, A.PUBLIC, "A wartime press photograph of the Emperor at the palace, from the Library of Congress."),
    ("Four Gospels in Ge'ez (Tetraevangelion)", "", R.MANUSCRIPT, "", "am", C.LITERATURE, A.PUBLIC,
     "Two openings of a thirteenth-century Gospel book written in Ge'ez."),
    ("Library Volunteer Guide", "ILMDAS Library", R.OTHER, "2024", "en", C.OTHER, A.PUBLIC, ""),
]  # fmt: skip

# Rows (1-based, as in RECORDS) that get a PDF or a cover. E-books 8 and 14 stay without
# a file ("Digital copy coming soon"); the rest of the covers stay as placeholders.
WITH_FILE = {1, 2, 3, 4, 5, 6, 7, 11, 12, 13}
WITH_COVER = {1, 2, 4, 6, 7, 8, 9, 12, 20, 23}

# Printed books (rows 9 and 10): physical copies with call numbers, shelves and statuses.
# row, barcode suffix, call number, room, shelf, status
COPIES = [
    (9, "C1", "892.81 HAD", "Main reading room", "Shelf A-12", PhysicalItem.Status.AVAILABLE),
    (9, "C2", "892.81 HAD", "Main reading room", "Shelf A-12", PhysicalItem.Status.ON_LOAN),
    (10, "C1", "823.914 ACH", "Main reading room", "Shelf B-03", PhysicalItem.Status.AVAILABLE),
]

# Open-licence files for the demo records (--media): source, checksum, licence, author.
MEDIA_MANIFEST = Path(__file__).resolve().parents[2] / "demo_media" / "manifest.json"


def media_manifest() -> list[dict[str, Any]]:
    return json.loads(MEDIA_MANIFEST.read_text(encoding="utf-8"))["files"]


COVER_COLOURS: dict[str, tuple[int, int, int]] = {
    C.HISTORY: (10, 69, 58),
    C.LITERATURE: (122, 83, 16),
    C.SCIENCE: (20, 133, 111),
    C.COMPUTER_SCIENCE: (23, 47, 43),
    C.SOCIAL_SCIENCES: (82, 104, 95),
    C.REFERENCE: (207, 143, 30),
    C.OTHER: (82, 104, 95),
}


def demo_pdf(title: str, identifier: str) -> bytes:
    """A one-page PDF naming the book. Non-Latin titles show the identifier only."""
    heading = title.encode("latin-1", "ignore").decode("latin-1").strip() or identifier
    heading = heading.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    lines = [
        f"BT /F1 24 Tf 72 720 Td ({heading}) Tj ET",
        f"BT /F1 12 Tf 72 690 Td (ILMDAS demo e-book {identifier}) Tj ET",
        "BT /F1 12 Tf 72 670 Td (This sample file stands in for the real book.) Tj ET",
    ]
    stream = "\n".join(lines).encode("latin-1")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{offset:010d} 00000 n \n".encode() for offset in offsets)
    out += (
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    )
    return bytes(out)


def demo_cover(colour: tuple[int, int, int], width: int = 240, height: int = 320) -> bytes:
    """A plain PNG cover: the subject's colour with a gold band."""
    gold = (244, 187, 69)
    rows = []
    for y in range(height):
        pixel = gold if height * 0.62 < y < height * 0.68 else colour
        rows.append(b"\x00" + bytes(pixel) * width)

    def chunk(kind: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
        )

    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(b"".join(rows), 9))
        + chunk(b"IEND", b"")
    )


# These two must never appear in the public catalogue.
HIDDEN_RECORDS = [
    ("Staff Cataloguing Manual", R.EBOOK, A.STAFF, Resource.ResourceStatus.PUBLISHED),
    ("Unfinished Draft Record", R.EBOOK, A.PUBLIC, Resource.ResourceStatus.DRAFT),
]

# slug, name, price, subjects, restricted archive access
PLANS = [
    ("demo-history", "Demo: History", Decimal("100.00"), [C.HISTORY], False),
    ("demo-lit-sci", "Demo: Literature and science", Decimal("150.00"), [C.LITERATURE, C.SCIENCE], False),
    ("demo-research", "Demo: Research", Decimal("400.00"), list(C.values), True),
]  # fmt: skip


class Command(BaseCommand):
    help = "Create demo catalogue records (and, with --with-accounts, demo plans and users)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--with-accounts",
            action="store_true",
            help="Also create demo plans and the demo_librarian, demo_member, demo_reader users.",
        )
        parser.add_argument(
            "--reset", action="store_true", help="Delete DEMO-* records before seeding."
        )
        parser.add_argument(
            "--password", default=DEFAULT_PASSWORD, help="Password for the demo users."
        )
        parser.add_argument(
            "--no-files",
            action="store_true",
            help="Skip covers and PDFs (when object storage is not running).",
        )
        parser.add_argument(
            "--media",
            action="store_true",
            help=(
                "Also attach the open-licence books, videos, recordings and scans listed in "
                "demo_media/manifest.json. Downloaded once into backend/.demo-media/."
            ),
        )

    def _delete_stored(self, keys: list[str]) -> None:
        """Remove the reset records' files and covers from storage, after the rows are gone."""
        storage = archive.ObjectStorage()
        try:
            for key in keys:
                storage.delete(key)
        except ObjectStorageError:
            self.stdout.write(
                self.style.WARNING("Object storage is not running: old demo files were kept.")
            )
            return
        self.stdout.write(f"Deleted {len(keys)} stored demo files.")

    def handle(self, *args: Any, **options: Any) -> None:
        if not settings.DEBUG:
            raise CommandError("Demo data is for development only: DEBUG must be on.")
        if options["media"] and options["no_files"]:
            raise CommandError("--media needs object storage: leave out --no-files.")

        # Make the configurable catalogue vocabulary available to demo records.
        seed_reference_data(stdout=self.stdout)

        stale_keys: list[str] = []
        with transaction.atomic():
            if options["reset"]:
                demo = {"resource__identifier__startswith": DEMO_PREFIX}
                files = DigitalObject.objects.filter(**demo)
                covers = Resource.objects.filter(identifier__startswith=DEMO_PREFIX)
                stale_keys = [
                    *files.exclude(object_key="").values_list("object_key", flat=True),
                    *covers.exclude(cover_object_key="").values_list("cover_object_key", flat=True),
                ]
                files.delete()
                PhysicalItem.objects.filter(**demo).delete()
                deleted, _ = Resource.objects.filter(identifier__startswith=DEMO_PREFIX).delete()
                self.stdout.write(f"Deleted {deleted} demo records.")

            librarian = None
            if options["with_accounts"]:
                librarian = self._accounts(options["password"])
            created = self._records(librarian)
            self._copies(librarian)

        if stale_keys:
            self._delete_stored(stale_keys)

        if not options["no_files"]:
            self._files(librarian)
        if options["media"]:
            self._media(librarian)
        self.stdout.write(
            self.style.SUCCESS(f"Demo catalogue ready: {created} new, {self._total()} in all.")
        )
        if options["with_accounts"]:
            self.stdout.write(
                "Sign in as demo_member, demo_reader, demo_librarian or demo_archivist "
                "with the demo password."
            )

    def _total(self) -> int:
        return Resource.objects.filter(identifier__startswith=DEMO_PREFIX).count()

    def _records(self, librarian: User | None) -> int:
        now = timezone.now()
        created = 0
        rows = [
            (title, creator, rtype, year, lang, category, level, description,
             Resource.ResourceStatus.PUBLISHED)
            for title, creator, rtype, year, lang, category, level, description in RECORDS
        ] + [
            (title, "ILMDAS Library", rtype, "2025", "en", C.REFERENCE, level, "", status)
            for title, rtype, level, status in HIDDEN_RECORDS
        ]  # fmt: skip
        for index, row in enumerate(rows, start=1):
            title, creator, rtype, year, lang, category, level, description, status = row
            published = status == Resource.ResourceStatus.PUBLISHED
            _, was_created = Resource.objects.update_or_create(
                identifier=f"{DEMO_PREFIX}{index:04d}",
                defaults={
                    "title": title,
                    "creator": creator,
                    "resource_type": rtype,
                    "publication_date": year,
                    "language": lang,
                    "category": category,
                    "access_level": level,
                    "description": description,
                    "status": status,
                    # Newest first, one day apart, in list order.
                    "published_at": now - timedelta(days=index) if published else None,
                    "created_by": librarian,
                    "updated_by": librarian,
                },
            )
            created += was_created
        return created

    def _copies(self, librarian: User | None) -> None:
        for row, suffix, call_number, room, shelf, status in COPIES:
            PhysicalItem.objects.update_or_create(
                barcode=f"{DEMO_PREFIX}{row:04d}-{suffix}",
                defaults={
                    "resource": Resource.objects.get(identifier=f"{DEMO_PREFIX}{row:04d}"),
                    "call_number": call_number,
                    "location_room": room,
                    "location_shelf": shelf,
                    "status": status,
                    "created_by": librarian,
                },
            )

    def _files(self, librarian: User | None) -> None:
        """Covers and PDFs for the chosen rows, stored like staff uploads. Kept on re-runs.

        PDFs are digital objects uploaded as the demo archivist when there is one.
        """
        uploader = User.objects.filter(username="demo_archivist").first() or librarian
        added = 0
        for index in sorted(WITH_FILE | WITH_COVER):
            resource = Resource.objects.get(identifier=f"{DEMO_PREFIX}{index:04d}")
            try:
                if index in WITH_FILE and not resource.has_file:
                    pdf = demo_pdf(resource.title, resource.identifier)
                    upload = SimpleUploadedFile(f"{resource.identifier}.pdf", pdf)
                    # Reuse an earlier attempt that failed (storage was down), so re-runs
                    # never pile up objects.
                    obj = resource.digital_objects.filter(
                        kind=DigitalObject.Kind.PDF
                    ).first() or archive.register_object(
                        resource, {"kind": DigitalObject.Kind.PDF}, actor=uploader
                    )
                    archive.upload_file(obj, upload, actor=uploader)
                    added += 1
                if index in WITH_COVER and not resource.has_cover:
                    png = demo_cover(COVER_COLOURS.get(resource.category, (82, 104, 95)))
                    upload = SimpleUploadedFile("cover.png", png)
                    catalogue.upload_cover(resource, upload, actor=librarian)
                    added += 1
            except ServiceUnavailable:
                self.stderr.write(
                    "Object storage is not reachable: covers and PDFs were skipped. "
                    "Start MinIO, or run with --no-files."
                )
                return
        self.stdout.write(f"Added {added} covers and PDFs.")

    def _media(self, librarian: User | None) -> None:
        """Attach the manifest's open-licence files, each with its licence and source.

        Files are fetched once into ``backend/.demo-media/`` and checked against the
        checksum Wikimedia Commons publishes. A file that cannot be fetched is skipped with
        a warning; the rest still load. Running again adds nothing new.
        """
        uploader = User.objects.filter(username="demo_archivist").first() or librarian
        cache = Path(settings.BASE_DIR) / ".demo-media"
        added = skipped = 0
        for entry in media_manifest():
            resource = Resource.objects.get(identifier=f"{DEMO_PREFIX}{entry['row']:04d}")
            try:
                path = media_import.download(
                    entry["url"],
                    cache / f"{entry['sha1']}-{entry['file_name']}",
                    sha1=entry["sha1"],
                )
                _, uploaded = media_import.attach(
                    resource,
                    path,
                    kind=entry["kind"],
                    actor=uploader,
                    label=entry["label"],
                    file_name=entry["file_name"],
                    rights={key: entry[key] for key in media_import.RIGHTS_FIELDS},
                    duration_seconds=entry["duration_seconds"],
                    replace_placeholder=entry["kind"] == DigitalObject.Kind.PDF,
                )
            except media_import.DownloadError as exc:
                self.stderr.write(f"Skipped {entry['file_name']}: {exc}")
                skipped += 1
                continue
            except ServiceUnavailable:
                self.stderr.write("Object storage is not reachable: demo media was skipped.")
                return
            added += uploaded
        self.stdout.write(f"Added {added} open-licence files ({skipped} skipped).")

    def _user(self, username: str, first: str, last: str, password: str, *roles: str) -> User:
        user, _ = User.objects.get_or_create(
            username=username,
            defaults={
                "email": f"{username}@demo.ilmdas.local",
                "first_name": first,
                "last_name": last,
            },
        )
        user.is_active = True
        user.set_password(password)
        user.save()
        for code in roles:
            UserRole.objects.get_or_create(user=user, role=Role.objects.get(code=code))
        return user

    def _accounts(self, password: str) -> User:
        seed_roles()
        for order, (slug, name, price, subjects, restricted) in enumerate(PLANS, start=100):
            category, _ = MemberCategory.objects.get_or_create(code=slug, defaults={"name": name})
            MembershipPlan.objects.update_or_create(
                slug=slug,
                defaults={
                    "name": name,
                    "category": category,
                    "price": price,
                    "duration_months": 12,
                    "covered_subjects": subjects,
                    "restricted_archive_access": restricted,
                    "is_active": True,
                    "sort_order": order,
                },
            )

        librarian = self._user("demo_librarian", "Demo", "Librarian", password, ROLE_LIBRARIAN)
        self._user("demo_archivist", "Demo", "Archivist", password, ROLE_DIGITAL_ARCHIVIST)
        member = self._user("demo_member", "Demo", "Member", password)
        self._user("demo_reader", "Demo", "Reader", password)

        if membership.active_plan(member) is None:
            plan = MembershipPlan.objects.get(slug="demo-history")
            request = membership.create_request(member, plan)
            membership.record_payment(
                request, actor=librarian, method="cash", reference="DEMO-SEED"
            )
            membership.approve(request, actor=librarian)
        return librarian
