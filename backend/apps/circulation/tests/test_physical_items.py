"""Physical copies of a record (ILMDAS-40, ILMDAS-43) and how the public page shows them."""

from __future__ import annotations

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.accounts.testing import make_user
from apps.catalogue.models import Resource
from apps.circulation.models import PhysicalItem

ITEMS = "/api/v1/catalogue/items/"


def _book(identifier: str, access_level: str = Resource.AccessLevel.PUBLIC) -> Resource:
    return Resource.objects.create(
        identifier=identifier,
        title="Things Fall Apart",
        resource_type=Resource.ResourceType.BOOK,
        access_level=access_level,
        category=Resource.Category.LITERATURE,
        status=Resource.ResourceStatus.PUBLISHED,
        published_at=timezone.now(),
    )


@pytest.mark.django_db
def test_a_record_has_zero_or_many_copies_and_barcodes_are_unique():
    book = _book("RES-COPY-1")
    assert book.copies.count() == 0
    PhysicalItem.objects.create(resource=book, barcode="B-1")
    PhysicalItem.objects.create(resource=book, barcode="B-2")
    assert book.copies.count() == 2
    with pytest.raises(IntegrityError), transaction.atomic():
        PhysicalItem.objects.create(resource=_book("RES-COPY-2"), barcode="B-1")


@pytest.mark.django_db
def test_the_public_page_lists_copies_with_their_shelf(api_client):
    book = _book("RES-COPY-3")
    PhysicalItem.objects.create(
        resource=book,
        barcode="B-3",
        call_number="823.914 ACH",
        location_room="Main reading room",
        location_shelf="Shelf B-03",
    )
    PhysicalItem.objects.create(
        resource=book, barcode="B-4", call_number="823.914 ACH", status=PhysicalItem.Status.ON_LOAN
    )
    copies = api_client.get(f"{ITEMS}{book.pk}/").data["copies"]
    assert copies[0] == {
        "call_number": "823.914 ACH",
        "location": "Main reading room · Shelf B-03",
        "status": "available",
        "status_label": "Available",
        "loanable": True,
    }
    assert copies[1]["status"] == "on_loan"
    # Barcodes are for staff only.
    assert "B-3" not in str(copies)


@pytest.mark.django_db
def test_the_shelf_is_hidden_when_the_reader_may_not_see_the_record(api_client):
    restricted = _book("RES-COPY-4", access_level=Resource.AccessLevel.RESTRICTED)
    PhysicalItem.objects.create(
        resource=restricted, barcode="B-5", call_number="X", location_room="Vault"
    )
    api_client.force_authenticate(make_user("reader-copies"))
    copy = api_client.get(f"{ITEMS}{restricted.pk}/").data["copies"][0]
    assert copy["location"] == ""
    assert copy["call_number"] == "X"
