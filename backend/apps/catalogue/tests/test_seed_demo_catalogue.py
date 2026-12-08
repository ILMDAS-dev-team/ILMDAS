"""The demo catalogue seed command (development only)."""

from __future__ import annotations

import pytest
from django.core.management import CommandError, call_command
from django.test import override_settings

from apps.accounts.models import User
from apps.catalogue import services
from apps.catalogue.access import can_read
from apps.catalogue.management.commands.seed_demo_catalogue import WITH_COVER, WITH_FILE
from apps.catalogue.models import Resource
from apps.catalogue.public import public_queryset
from apps.core.content_type import detect_mime_type
from apps.core.storage import ObjectStorageError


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


class _Storage:
    bodies: dict[str, bytes] = {}

    def put_private(self, object_key, body, content_type="application/octet-stream"):
        _Storage.bodies[object_key] = body

    def delete(self, object_key):
        _Storage.bodies.pop(object_key, None)


@pytest.mark.django_db
@override_settings(DEBUG=True)
def test_attaches_generated_pdfs_and_covers_once(monkeypatch):
    _Storage.bodies = {}
    monkeypatch.setattr(services, "ObjectStorage", _Storage)
    call_command("seed_demo_catalogue")
    call_command("seed_demo_catalogue")

    demo = Resource.objects.filter(identifier__startswith="DEMO-")
    assert demo.exclude(file_object_key="").count() == len(WITH_FILE)
    assert demo.exclude(cover_object_key="").count() == len(WITH_COVER)
    assert len(_Storage.bodies) == len(WITH_FILE) + len(WITH_COVER)
    book = demo.get(identifier="DEMO-0001")
    assert detect_mime_type(_Storage.bodies[book.file_object_key]) == "application/pdf"
    assert detect_mime_type(_Storage.bodies[book.cover_object_key]) == "image/png"
    assert book.description
    # Left without a file, to show "Digital copy coming soon".
    assert not demo.get(identifier="DEMO-0008").has_file


@pytest.mark.django_db
@override_settings(DEBUG=True)
def test_without_object_storage_the_files_are_skipped_not_fatal(monkeypatch):
    monkeypatch.setattr(services, "ObjectStorage", _BrokenStorage)
    call_command("seed_demo_catalogue")
    assert Resource.objects.filter(identifier__startswith="DEMO-").exists()


class _BrokenStorage(_Storage):
    def put_private(self, object_key, body, content_type="application/octet-stream"):
        raise ObjectStorageError("down")
