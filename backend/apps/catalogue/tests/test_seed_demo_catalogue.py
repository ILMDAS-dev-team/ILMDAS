"""The demo catalogue seed command (development only)."""

from __future__ import annotations

import pytest
from django.core.management import CommandError, call_command
from django.test import override_settings

from apps.accounts.models import User
from apps.catalogue.access import can_read
from apps.catalogue.models import Resource
from apps.catalogue.public import public_queryset


@pytest.mark.django_db
def test_refuses_to_run_without_debug():
    with override_settings(DEBUG=False), pytest.raises(CommandError):
        call_command("seed_demo_catalogue")


@pytest.mark.django_db
@override_settings(DEBUG=True)
def test_seeds_records_and_accounts_and_is_safe_to_run_again():
    call_command("seed_demo_catalogue", "--with-accounts")
    demo = Resource.objects.filter(identifier__startswith="DEMO-")
    total = demo.count()
    call_command("seed_demo_catalogue", "--with-accounts")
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
    call_command("seed_demo_catalogue")
    call_command("seed_demo_catalogue", "--reset")
    assert Resource.objects.filter(pk=other.pk).exists()
    assert Resource.objects.filter(identifier__startswith="DEMO-").exists()
