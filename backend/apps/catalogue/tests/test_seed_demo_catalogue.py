"""The demo catalogue seed command (development only)."""

from __future__ import annotations

import pytest
from django.core.management import CommandError, call_command
from django.test import override_settings

from apps.accounts.constants import ROLE_DIGITAL_ARCHIVIST
from apps.accounts.models import User
from apps.archive.models import DigitalObject
from apps.archive.testing import FakeStorage, use_fake_storage
from apps.catalogue.access import can_read
from apps.catalogue.management.commands.seed_demo_catalogue import (
    COPIES,
    WITH_COVER,
    WITH_FILE,
)
from apps.catalogue.models import Resource
from apps.catalogue.public import public_queryset
from apps.circulation.models import PhysicalItem
from apps.core.content_type import detect_mime_type


@pytest.mark.django_db
def test_refuses_to_run_without_debug():
    with override_settings(DEBUG=False), pytest.raises(CommandError):
        call_command("seed_demo_catalogue")


@pytest.mark.django_db
@override_settings(DEBUG=True)
def test_seeds_records_and_accounts_and_is_safe_to_run_again():
    call_command("seed_demo_catalogue", "--with-accounts", "--no-files")
    demo = Resource.objects.filter(identifier__startswith="DEMO-")
    total = demo.count()
    call_command("seed_demo_catalogue", "--with-accounts", "--no-files")
    assert demo.count() == total

    # The staff-only record and the draft stay out of the public catalogue.
    assert public_queryset().filter(identifier__startswith="DEMO-").count() == total - 2
    # The Books tab has two pages; Video and Audio have items.
    assert public_queryset("books").count() > 12
    assert public_queryset("video").exists() and public_queryset("audio").exists()

    member = User.objects.get(username="demo_member")
    reader = User.objects.get(username="demo_reader")
    history = demo.get(title="The Gadaa System Explained")
    science = demo.get(title="Basic Chemistry for Secondary Schools")
    assert can_read(member, history).reason == "plan"
    assert can_read(member, science).reason == "not_in_plan"
    assert can_read(reader, history).reason == "no_membership"


@pytest.mark.django_db
@override_settings(DEBUG=True)
def test_reset_deletes_only_demo_records():
    other = Resource.objects.create(
        identifier="RES-KEEP-0001", title="Real record", resource_type=Resource.ResourceType.BOOK
    )
    call_command("seed_demo_catalogue", "--no-files")
    call_command("seed_demo_catalogue", "--reset", "--no-files")
    assert Resource.objects.filter(pk=other.pk).exists()
    assert Resource.objects.filter(identifier__startswith="DEMO-").exists()


@pytest.mark.django_db
@override_settings(DEBUG=True)
def test_attaches_generated_pdfs_and_covers_once(monkeypatch):
    use_fake_storage(monkeypatch)
    call_command("seed_demo_catalogue", "--with-accounts")
    call_command("seed_demo_catalogue", "--with-accounts")

    demo = Resource.objects.filter(identifier__startswith="DEMO-")
    pdfs = DigitalObject.objects.filter(resource__identifier__startswith="DEMO-")
    # One complete PDF access copy per chosen e-book, even after a second run.
    assert pdfs.count() == len(WITH_FILE)
    assert pdfs.filter(status=DigitalObject.Status.COMPLETE, kind="pdf").count() == len(WITH_FILE)
    assert all(len(obj.sha256) == 64 for obj in pdfs)
    # Uploaded as the demo archivist, who may upload files.
    archivist = User.objects.get(username="demo_archivist")
    assert archivist.has_any_role(ROLE_DIGITAL_ARCHIVIST)
    assert set(pdfs.values_list("created_by", flat=True)) == {archivist.pk}

    assert demo.exclude(cover_object_key="").count() == len(WITH_COVER)
    assert len(FakeStorage.bodies) == len(WITH_FILE) + len(WITH_COVER)
    book = demo.get(identifier="DEMO-0001")
    assert book.has_file
    assert detect_mime_type(FakeStorage.bodies[pdfs.get(resource=book).object_key]) == (
        "application/pdf"
    )
    assert detect_mime_type(FakeStorage.bodies[book.cover_object_key]) == "image/png"
    assert book.description
    # Left without a file, to show "Digital copy coming soon".
    assert not demo.get(identifier="DEMO-0008").has_file


@pytest.mark.django_db
@override_settings(DEBUG=True)
def test_printed_books_get_physical_copies_once():
    call_command("seed_demo_catalogue", "--no-files")
    call_command("seed_demo_catalogue", "--no-files")
    copies = PhysicalItem.objects.filter(barcode__startswith="DEMO-")
    assert copies.count() == len(COPIES)
    assert {copy.resource.resource_type for copy in copies} == {Resource.ResourceType.BOOK}
    assert copies.filter(status=PhysicalItem.Status.ON_LOAN).exists()


@pytest.mark.django_db
@override_settings(DEBUG=True)
def test_reset_removes_demo_files_and_copies_too(monkeypatch):
    use_fake_storage(monkeypatch)
    call_command("seed_demo_catalogue")
    old_keys = set(FakeStorage.bodies)
    call_command("seed_demo_catalogue", "--reset")
    assert DigitalObject.objects.filter(resource__identifier__startswith="DEMO-").count() == len(
        WITH_FILE
    )
    # The old files and covers left storage with their records: nothing is orphaned.
    assert old_keys <= set(FakeStorage.deleted)
    assert len(FakeStorage.bodies) == len(WITH_FILE) + len(WITH_COVER)
    assert PhysicalItem.objects.filter(barcode__startswith="DEMO-").count() == len(COPIES)


@pytest.mark.django_db
@override_settings(DEBUG=True)
def test_without_object_storage_the_files_are_skipped_not_fatal(monkeypatch):
    use_fake_storage(monkeypatch)
    FakeStorage.fail = True
    call_command("seed_demo_catalogue")
    assert Resource.objects.filter(identifier__startswith="DEMO-").exists()
    # A failed attempt is reused on the next run, not duplicated.
    FakeStorage.fail = False
    call_command("seed_demo_catalogue")
    pdfs = DigitalObject.objects.filter(resource__identifier__startswith="DEMO-")
    assert pdfs.count() == len(WITH_FILE)
    assert not pdfs.exclude(status=DigitalObject.Status.COMPLETE).exists()
