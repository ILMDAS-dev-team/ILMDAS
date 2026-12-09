"""Test helpers: an in-memory stand-in for object storage, and digital objects with files."""

from __future__ import annotations

import hashlib
from collections.abc import Iterator

from django.utils import timezone

from apps.catalogue.models import Resource
from apps.core.storage import ObjectStorageError, StoredFile, StoredObject

from .models import DigitalObject


class FakeStorage:
    """Stands in for ``ObjectStorage`` so tests don't need S3. State is class-wide."""

    bodies: dict[str, bytes] = {}
    deleted: list[str] = []
    fail = False

    @classmethod
    def reset(cls) -> None:
        cls.bodies = {}
        cls.deleted = []
        cls.fail = False

    def _check(self) -> None:
        if FakeStorage.fail:
            raise ObjectStorageError("storage is down")

    def put_private(self, object_key, body, content_type="application/octet-stream"):
        self._check()
        FakeStorage.bodies[object_key] = body
        return StoredObject(
            reference=f"s3://test/{object_key}",
            checksum_sha256=hashlib.sha256(body).hexdigest(),
            object_key=object_key,
        )

    def put_private_stream(self, object_key, fileobj, content_type="application/octet-stream"):
        self._check()
        fileobj.seek(0)
        body = fileobj.read()
        fileobj.close()  # like boto3's upload_fileobj, which closes the file when done
        FakeStorage.bodies[object_key] = body
        return StoredFile(
            object_key=object_key,
            checksum_sha256=hashlib.sha256(body).hexdigest(),
            size=len(body),
        )

    def get_private(self, object_key):
        self._check()
        return FakeStorage.bodies[object_key]

    def open_private_range(self, object_key, start=None, end=None) -> Iterator[bytes]:
        self._check()
        body = FakeStorage.bodies[object_key]
        if start is not None:
            body = body[start : (len(body) if end is None else end + 1)]
        return iter([body])

    def checksum_private(self, object_key):
        body = self.get_private(object_key)
        return hashlib.sha256(body).hexdigest(), len(body)

    def delete(self, object_key):
        if object_key:
            FakeStorage.deleted.append(object_key)
            FakeStorage.bodies.pop(object_key, None)


def use_fake_storage(monkeypatch) -> type[FakeStorage]:
    """Point every module that opens storage at ``FakeStorage``."""
    from apps.archive import delivery, services
    from apps.catalogue import services as catalogue_services

    FakeStorage.reset()
    for module in (services, delivery, catalogue_services):
        monkeypatch.setattr(module, "ObjectStorage", FakeStorage)
    return FakeStorage


def make_object(
    resource: Resource,
    body: bytes,
    *,
    kind: str = DigitalObject.Kind.PDF,
    mime: str = "application/pdf",
    role: str = DigitalObject.Role.ACCESS,
    status: str = DigitalObject.Status.COMPLETE,
    access_level: str = "",
    identifier: str = "",
) -> DigitalObject:
    """A digital object whose file is already in ``FakeStorage``."""
    count = DigitalObject.objects.count() + 1
    identifier = identifier or f"DO-TEST{count:05d}"
    key = f"archive/{resource.identifier}/{identifier}/file"
    FakeStorage.bodies[key] = body
    return DigitalObject.objects.create(
        identifier=identifier,
        resource=resource,
        kind=kind,
        role=role,
        status=status,
        access_level=access_level,
        object_key=key,
        file_name=f"{identifier}.bin",
        mime=mime,
        size=len(body),
        sha256=hashlib.sha256(body).hexdigest(),
        uploaded_at=timezone.now(),
    )
