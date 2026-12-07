"""Demo records (and optionally demo accounts) for showing the public catalogue.

Development only: refuses to run unless DEBUG is on. Safe to run again: records are
matched on their ``DEMO-*`` identifiers and updated in place.

    python manage.py seed_demo_catalogue                  # records only
    python manage.py seed_demo_catalogue --with-accounts  # plus plans and demo users
    python manage.py seed_demo_catalogue --reset          # delete DEMO-* records first

Demo users (password from --password, default below):
- demo_librarian: catalogue staff; approves the demo membership.
- demo_member: an active "Demo: History" plan. History opens; Science stays locked.
- demo_reader: signed in, no plan. Sees the plans that would open a book.
"""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.accounts.constants import ROLE_LIBRARIAN
from apps.accounts.models import Role, User, UserRole, seed_roles
from apps.catalogue.models import Resource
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
    ("ታሪክ ዘኢትዮጵያ", "Tekle Tsadik Mekuria", R.EBOOK, "1998", "am", C.HISTORY, A.MEMBER,
     "A classic survey of Ethiopian history from the Aksumite period onwards."),
    ("Introduction to Programming with Python", "Abebe Kebede", R.EBOOK, "2022", "en", C.COMPUTER_SCIENCE, A.PUBLIC,
     "A first course in programming, with exercises after each chapter."),
    ("Database Systems for Libraries", "Hana Tesfaye", R.EBOOK, "2021", "en", C.COMPUTER_SCIENCE, A.MEMBER, ""),
    ("Barnoota Saayinsii Kutaa 9", "Ministry of Education", R.EBOOK, "2020", "om", C.SCIENCE, A.PUBLIC, ""),
    ("Basic Chemistry for Secondary Schools", "Tadesse Bekele", R.EBOOK, "2017", "en", C.SCIENCE, A.MEMBER, ""),
    ("Oduu Durii: Collected Folk Tales", "Gemechu Megerssa", R.EBOOK, "2015", "om", C.LITERATURE, A.PUBLIC,
     "Folk tales told across Oromia, collected with notes on where each was heard."),
    ("ፍቅር እስከ መቃብር", "Haddis Alemayehu", R.BOOK, "1966", "am", C.LITERATURE, A.PUBLIC,
     "The much-loved Amharic novel of love and social change in early twentieth-century Gojjam."),
    ("Things Fall Apart", "Chinua Achebe", R.BOOK, "1958", "en", C.LITERATURE, A.PUBLIC, ""),
    ("Society and Change in Ethiopia", "Bahru Zewde", R.EBOOK, "2002", "en", C.SOCIAL_SCIENCES, A.MEMBER, ""),
    ("Galmee Jechootaa Afaan Oromoo", "Oromia Language Bureau", R.EBOOK, "2018", "om", C.REFERENCE, A.PUBLIC,
     "An Afaan Oromoo dictionary with English equivalents and example sentences."),
    ("Research Methods Handbook", "Addis Ababa University", R.EBOOK, "2016", "en", C.REFERENCE, A.RESTRICTED, ""),
    ("Networks and the Internet", "Samuel Girma", R.EBOOK, "2023", "en", C.COMPUTER_SCIENCE, A.PUBLIC, ""),
    ("Ethiopian Journal of Science", "Ethiopian Academy of Sciences", R.JOURNAL, "2024", "en", C.SCIENCE, A.PUBLIC, ""),
    ("Water Quality in the Awash Basin", "Lensa Dinka", R.ARTICLE, "2023", "en", C.SCIENCE, A.MEMBER, ""),
    ("Afaan Oromoo in Primary Schools", "Chaltu Gudina", R.THESIS, "2021", "om", C.SOCIAL_SCIENCES, A.MEMBER, ""),
    ("Annual Library Statistics Report", "ILMDAS Library", R.REPORT, "2025", "en", C.REFERENCE, A.PUBLIC, ""),
    ("Journal of Oromo Studies", "Oromo Studies Association", R.JOURNAL, "2022", "en", C.HISTORY, A.MEMBER, ""),
    ("Coffee Ceremony: A Documentary", "Finfinne Films", R.VIDEO, "2020", "om", C.SOCIAL_SCIENCES, A.PUBLIC,
     "The coffee ceremony filmed in three households, with the families explaining each step."),
    ("Lectures on Ethiopian History, Part 1", "Addis Ababa University", R.VIDEO, "2019", "en", C.HISTORY, A.MEMBER, ""),
    ("ሳይንስ ለልጆች", "EBC", R.VIDEO, "2021", "am", C.SCIENCE, A.PUBLIC, ""),
    ("Weedduu Oromoo: Traditional Songs", "Oromia Culture Bureau", R.AUDIO, "2018", "om", C.LITERATURE, A.PUBLIC,
     "Recordings of work songs, wedding songs and lullabies from across Oromia."),
    ("Fikir Eske Mekabir (Audiobook)", "Haddis Alemayehu", R.AUDIOBOOK, "2020", "am", C.LITERATURE, A.MEMBER, ""),
    ("Oral Histories of Jimma", "Jimma University", R.AUDIO, "2017", "om", C.HISTORY, A.MEMBER, ""),
    ("Letters of Abba Jifar II", "Abba Jifar II", R.MANUSCRIPT, "1890", "om", C.HISTORY, A.RESTRICTED,
     "Court letters from the Kingdom of Jimma, digitised from the originals."),
    ("Map of Oromia Regional State", "Ethiopian Mapping Agency", R.MAP, "2010", "en", C.REFERENCE, A.PUBLIC, ""),
    ("Photographs of Finfinne, 1950s", "", R.DIGITAL_OBJECT, "1955", "en", C.HISTORY, A.PUBLIC, ""),
    ("Old Ge'ez Prayer Book", "", R.MANUSCRIPT, "1700", "am", C.LITERATURE, A.MEMBER, ""),
    ("Library Volunteer Guide", "ILMDAS Library", R.OTHER, "2024", "en", C.OTHER, A.PUBLIC, ""),
]  # fmt: skip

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

    def handle(self, *args: Any, **options: Any) -> None:
        if not settings.DEBUG:
            raise CommandError("Demo data is for development only: DEBUG must be on.")

        with transaction.atomic():
            if options["reset"]:
                deleted, _ = Resource.objects.filter(identifier__startswith=DEMO_PREFIX).delete()
                self.stdout.write(f"Deleted {deleted} demo records.")

            librarian = None
            if options["with_accounts"]:
                librarian = self._accounts(options["password"])
            created = self._records(librarian)

        self.stdout.write(
            self.style.SUCCESS(f"Demo catalogue ready: {created} new, {self._total()} in all.")
        )
        if options["with_accounts"]:
            self.stdout.write(
                "Sign in as demo_member, demo_reader or demo_librarian with the demo password."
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
            title, creator, rtype, year, lang, category, level, _description, status = row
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
                    "status": status,
                    # Newest first, one day apart, in list order.
                    "published_at": now - timedelta(days=index) if published else None,
                    "created_by": librarian,
                    "updated_by": librarian,
                },
            )
            created += was_created
        return created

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
