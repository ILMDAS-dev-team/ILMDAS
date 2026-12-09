"""Migration archive 0002 moves each record's PDF into a digital object, and back."""

from __future__ import annotations

import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

BEFORE = [("catalogue", "0005_resource_description_cover_file"), ("archive", "0001_initial")]
AFTER = [("catalogue", "0006_resource_files_to_digital_objects")]


def _migrate(targets):
    executor = MigrationExecutor(connection)
    executor.loader.build_graph()
    executor.migrate(targets)
    return executor.loader.project_state(targets).apps


@pytest.mark.django_db(transaction=True)
def test_files_move_into_digital_objects_and_back():
    old = _migrate(BEFORE)
    Resource = old.get_model("catalogue", "Resource")
    with_file = Resource.objects.create(
        identifier="RES-MIG-1",
        title="With a PDF",
        resource_type="ebook",
        file_object_key="catalogue/files/RES-MIG-1/a.pdf",
        file_name="Book.pdf",
        file_mime="application/pdf",
        file_size=1234,
    )
    Resource.objects.create(identifier="RES-MIG-2", title="Without", resource_type="ebook")

    new = _migrate(AFTER)
    DigitalObject = new.get_model("archive", "DigitalObject")
    moved = DigitalObject.objects.get()
    assert moved.resource_id == with_file.pk
    assert moved.object_key == "catalogue/files/RES-MIG-1/a.pdf"  # the stored file stays put
    assert (moved.kind, moved.role, moved.status) == ("pdf", "access", "complete")
    assert (moved.file_name, moved.size) == ("Book.pdf", 1234)
    # An object uploaded later must survive going back.
    DigitalObject.objects.create(
        identifier="DO-LATER", resource_id=with_file.pk, kind="video", status="complete"
    )

    back = _migrate(BEFORE)
    Resource = back.get_model("catalogue", "Resource")
    restored = Resource.objects.get(identifier="RES-MIG-1")
    assert restored.file_object_key == "catalogue/files/RES-MIG-1/a.pdf"
    assert restored.file_size == 1234
    assert list(
        back.get_model("archive", "DigitalObject").objects.values_list("identifier", flat=True)
    ) == ["DO-LATER"]

    _migrate([("archive", "0002_move_catalogue_files"), *AFTER])
