"""Index approved catalogue changes and keep the responsible account (CAT-04, FR-CAT-009/010)."""

from __future__ import annotations

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from apps.accounts.constants import ROLE_LIBRARIAN, ROLE_MEMBER, ROLE_SYSTEM_ADMINISTRATOR
from apps.accounts.testing import make_user
from apps.audit.models import AuditOutcome, AuditRecord
from apps.catalogue import indexing, services
from apps.catalogue.models import Resource
from apps.core.search import CatalogueIndex, SearchNotConfigured

RESOURCES_URL = "/api/v1/catalogue/resources/"


class FakeIndex:
    """An in-memory stand-in for Elasticsearch that can be told to fail."""

    def __init__(self):
        self.index_name = "ilmdas-catalogue"
        self.documents: dict[str, dict] = {}
        self.rebuild_count = 0
        self.fail = False

    def index_document(self, document_id, document, *, refresh=True):
        if self.fail:
            raise RuntimeError("search node is unreachable")
        self.documents[str(document_id)] = dict(document)

    def delete_document(self, document_id, *, refresh=True):
        if self.fail:
            raise RuntimeError("search node is unreachable")
        self.documents.pop(str(document_id), None)

    def rebuild(self, documents=None):
        self.rebuild_count += 1
        self.documents.clear()
        count = 0
        for document_id, document in documents or ():
            self.index_document(document_id, document, refresh=False)
            count += 1
        return count

    def refresh(self):
        return None


@pytest.fixture
def librarian(db):
    return make_user("lib_index", ROLE_LIBRARIAN)


@pytest.fixture
def fake_index(monkeypatch):
    index = FakeIndex()
    monkeypatch.setattr(indexing, "CatalogueIndex", lambda: index)
    return index


def _payload(**overrides):
    data = {
        "title": "Indexed catalogue record",
        "creator": "Chaltu Bekele",
        "resource_type": Resource.ResourceType.EBOOK,
        "publication_date": "2024",
        "language": Resource.Language.ENGLISH,
        "ownership": Resource.Ownership.LIBRARY,
        "category": Resource.Category.SOCIAL_SCIENCES,
        "access_level": Resource.AccessLevel.PUBLIC,
        "publisher": "IQQO Press",
        "publication_year": 2024,
        "acquisition_model": Resource.AcquisitionModel.PURCHASED,
        "access_scope": Resource.AccessScope.PUBLIC,
        "vendor_url": "https://example.org/ebook.epub",
        "file_format": Resource.FileFormat.EPUB,
    }
    data.update(overrides)
    return data


def _create(api_client, actor, **overrides):
    api_client.force_authenticate(actor)
    return api_client.post(RESOURCES_URL, _payload(**overrides), format="json")


def _audit_actions() -> list[str]:
    return list(AuditRecord.objects.order_by("id").values_list("action", flat=True))


# ---- Saved approved rows are indexed ----


@pytest.mark.django_db
def test_publishing_an_approved_record_adds_it_to_the_index(api_client, librarian, fake_index):
    created = _create(api_client, librarian)
    assert created.status_code == 201
    assert fake_index.documents == {}  # drafts are not approved and are not indexed

    response = api_client.post(f"{RESOURCES_URL}{created.data['id']}/publish/")

    assert response.status_code == 200
    assert response.data["status"] == "published"
    assert response.data["index_status"] == Resource.IndexStatus.INDEXED
    assert response.data["created_by_name"] == "lib_index"
    assert response.data["updated_by_name"] == "lib_index"
    assert response.data["created_at"]
    assert response.data["updated_at"]

    stored = Resource.objects.get(pk=created.data["id"])
    document = fake_index.documents[str(stored.pk)]
    assert document["identifier"] == stored.identifier
    assert document["title"] == "Indexed catalogue record"
    assert "status" not in document
    assert "created_by" not in document
    assert "updated_by" not in document
    assert "ownership" not in document
    assert stored.index_status == Resource.IndexStatus.INDEXED
    assert stored.indexed_at is not None
    assert stored.created_by == librarian
    assert stored.updated_by == librarian


@pytest.mark.django_db
def test_editing_an_approved_record_reindexes_it_and_updates_the_actor(fake_index):
    creator = make_user("creator", ROLE_LIBRARIAN)
    editor = make_user("editor", ROLE_LIBRARIAN)
    resource = services.create_resource(_payload(), actor=creator)
    services.publish_resource(resource, actor=creator)
    assert fake_index.documents[str(resource.pk)]["title"] == "Indexed catalogue record"

    updated = services.update_resource(
        resource, {"title": "Corrected catalogue title"}, actor=editor
    )

    assert updated.created_by == creator
    assert updated.updated_by == editor
    assert updated.index_status == Resource.IndexStatus.INDEXED
    assert fake_index.documents[str(resource.pk)]["title"] == "Corrected catalogue title"


# ---- Index failure is visible; the row stays the authority ----


@pytest.mark.django_db
def test_index_failure_is_visible_without_losing_the_saved_record(
    api_client, librarian, fake_index
):
    created = _create(api_client, librarian)
    fake_index.fail = True

    response = api_client.post(f"{RESOURCES_URL}{created.data['id']}/publish/")

    # The save succeeded: the API reports the published row plus the indexing problem.
    assert response.status_code == 200
    assert response.data["status"] == Resource.ResourceStatus.PUBLISHED
    assert response.data["index_status"] == Resource.IndexStatus.FAILED
    # Staff see a safe message; the raw exception stays in logs and the audit trail.
    assert response.data["index_error"] == indexing.SAFE_INDEX_ERROR

    stored = Resource.objects.get(pk=created.data["id"])
    assert stored.status == Resource.ResourceStatus.PUBLISHED
    assert stored.published_at is not None
    assert stored.index_status == Resource.IndexStatus.FAILED
    assert stored.index_error == indexing.SAFE_INDEX_ERROR
    assert stored.last_index_attempt_at is not None

    failure = AuditRecord.objects.get(action="catalogue.index.failed")
    assert failure.outcome == AuditOutcome.FAILURE
    assert failure.actor == librarian
    assert failure.object_id == str(stored.pk)
    assert failure.details["error"] == "search node is unreachable"


@pytest.mark.django_db
def test_a_failed_index_can_be_retried_without_changing_the_identifier(
    api_client, librarian, fake_index
):
    created = _create(api_client, librarian)
    fake_index.fail = True
    api_client.post(f"{RESOURCES_URL}{created.data['id']}/publish/")
    fake_index.fail = False

    response = api_client.post(f"{RESOURCES_URL}{created.data['id']}/reindex/")

    assert response.status_code == 200
    assert response.data["identifier"] == created.data["identifier"]
    assert response.data["index_status"] == Resource.IndexStatus.INDEXED
    assert response.data["index_error"] == ""
    assert fake_index.documents[str(created.data["id"])]["identifier"] == created.data["identifier"]


@pytest.mark.django_db
def test_members_cannot_retry_the_index(api_client, librarian, fake_index):
    created = _create(api_client, librarian)
    api_client.force_authenticate(make_user("member_index", ROLE_MEMBER))

    response = api_client.post(f"{RESOURCES_URL}{created.data['id']}/reindex/")

    assert response.status_code == 403
    assert fake_index.documents == {}


# ---- Rebuild comes from PostgreSQL ----


@pytest.mark.django_db
def test_rebuild_command_recreates_the_index_from_approved_rows(monkeypatch):
    actor = make_user("rebuilder", ROLE_LIBRARIAN)
    approved = services.create_resource(_payload(title="Approved"), actor=actor)
    Resource.objects.filter(pk=approved.pk).update(status=Resource.ResourceStatus.PUBLISHED)
    draft = services.create_resource(_payload(title="Still a draft"), actor=actor)

    index = FakeIndex()
    monkeypatch.setattr(
        "apps.catalogue.management.commands.rebuild_catalogue_index.CatalogueIndex",
        lambda: index,
    )

    call_command("rebuild_catalogue_index", verbosity=0)

    assert index.rebuild_count == 1
    assert str(approved.pk) in index.documents
    assert str(draft.pk) not in index.documents
    assert index.documents[str(approved.pk)]["title"] == "Approved"

    approved.refresh_from_db()
    assert approved.index_status == Resource.IndexStatus.INDEXED
    assert approved.indexed_at is not None
    assert AuditRecord.objects.filter(action="search.index.rebuild").exists()


@pytest.mark.django_db
def test_rebuild_failure_marks_rows_failed_and_keeps_the_resource_rows(monkeypatch):
    actor = make_user("rebuilder2", ROLE_LIBRARIAN)
    resource = services.create_resource(_payload(), actor=actor)
    Resource.objects.filter(pk=resource.pk).update(status=Resource.ResourceStatus.PUBLISHED)

    class BrokenIndex(FakeIndex):
        def rebuild(self, documents=None):
            raise RuntimeError("cluster down")

    index = BrokenIndex()
    monkeypatch.setattr(
        "apps.catalogue.management.commands.rebuild_catalogue_index.CatalogueIndex",
        lambda: index,
    )

    with pytest.raises(CommandError, match="cluster down"):
        call_command("rebuild_catalogue_index", verbosity=0)

    stored = Resource.objects.get(pk=resource.pk)
    assert stored.status == Resource.ResourceStatus.PUBLISHED
    assert stored.title == "Indexed catalogue record"
    # A partial rebuild must not leave rows claiming the index is current.
    assert stored.index_status == Resource.IndexStatus.FAILED
    assert stored.index_error == indexing.SAFE_REBUILD_ERROR
    assert stored.last_index_attempt_at is not None
    assert AuditRecord.objects.filter(
        action="search.index.rebuild.failed", outcome=AuditOutcome.FAILURE
    ).exists()


@pytest.mark.django_db
def test_rebuild_api_uses_the_database_rows(api_client, fake_index):
    actor = make_user("api_rebuilder", ROLE_LIBRARIAN)
    approved = services.create_resource(_payload(title="From PostgreSQL"), actor=actor)
    Resource.objects.filter(pk=approved.pk).update(status=Resource.ResourceStatus.PUBLISHED)
    admin = make_user("index_admin", ROLE_SYSTEM_ADMINISTRATOR)
    api_client.force_authenticate(admin)

    response = api_client.post("/api/v1/search/catalogue-index/")

    assert response.status_code == 201
    assert response.data["status"] == "rebuilt"
    assert response.data["documents"] == 1
    assert fake_index.documents[str(approved.pk)]["title"] == "From PostgreSQL"


@pytest.mark.django_db
def test_rebuild_api_failure_is_observable_and_keeps_the_rows(api_client, fake_index):
    actor = make_user("api_rebuilder2", ROLE_LIBRARIAN)
    approved = services.create_resource(_payload(), actor=actor)
    Resource.objects.filter(pk=approved.pk).update(status=Resource.ResourceStatus.PUBLISHED)
    fake_index.fail = True
    admin = make_user("index_admin2", ROLE_SYSTEM_ADMINISTRATOR)
    api_client.force_authenticate(admin)

    response = api_client.post("/api/v1/search/catalogue-index/")

    assert response.status_code == 503
    assert response.data["code"] == "unavailable"
    assert Resource.objects.filter(pk=approved.pk).exists()
    assert AuditRecord.objects.filter(
        action="search.index.rebuild.failed", outcome=AuditOutcome.FAILURE
    ).exists()


@pytest.mark.django_db
def test_reindex_reads_the_latest_committed_row(fake_index):
    actor = make_user("latest_editor", ROLE_LIBRARIAN)
    resource = services.create_resource(_payload(title="Older title"), actor=actor)
    services.publish_resource(resource, actor=actor)

    # Another editor commits a newer value after this instance was loaded.
    Resource.objects.filter(pk=resource.pk).update(title="Newer committed title")
    services.reindex_resource(resource, actor=actor)

    assert fake_index.documents[str(resource.pk)]["title"] == "Newer committed title"


@pytest.mark.django_db
def test_reindexing_a_draft_without_a_search_backend_is_not_a_failure(api_client, librarian):
    class UnconfiguredIndex(FakeIndex):
        def delete_document(self, document_id, *, refresh=True):
            raise SearchNotConfigured("Elasticsearch is not configured")

    index = UnconfiguredIndex()
    with pytest.MonkeyPatch.context() as patcher:
        patcher.setattr(indexing, "CatalogueIndex", lambda: index)
        created = _create(api_client, librarian)
        response = api_client.post(f"{RESOURCES_URL}{created.data['id']}/reindex/")

    assert response.status_code == 200
    assert response.data["index_status"] == Resource.IndexStatus.NOT_INDEXED
    assert not AuditRecord.objects.filter(action="catalogue.index.failed").exists()


@pytest.mark.django_db
def test_rebuild_refused_in_production_does_not_mark_rows_failed(monkeypatch, settings):
    actor = make_user("prod_rebuilder", ROLE_LIBRARIAN)
    resource = services.create_resource(_payload(), actor=actor)
    Resource.objects.filter(pk=resource.pk).update(status=Resource.ResourceStatus.PUBLISHED)

    settings.ENVIRONMENT = "production"
    settings.ELASTICSEARCH_URL = "https://search.example.org"
    real_index = CatalogueIndex(index_name="ilmdas-catalogue")
    monkeypatch.setattr(indexing, "CatalogueIndex", lambda: real_index)

    with pytest.raises(PermissionError):
        indexing.rebuild_index()

    stored = Resource.objects.get(pk=resource.pk)
    assert stored.index_status == Resource.IndexStatus.NOT_INDEXED
    assert stored.index_error == ""


# ---- Low-level index contract ----


def test_catalogue_index_document_methods_use_configured_ids():
    class Indices:
        def __init__(self):
            self.refreshed: list[str] = []

        def refresh(self, index):
            self.refreshed.append(index)

    class Client:
        def __init__(self):
            self.indices = Indices()
            self.indexed = {}
            self.deleted = []

        def index(self, *, index, id, document, refresh):
            self.indexed[id] = document

        def delete(self, *, index, id, refresh):
            self.deleted.append(id)

        def search(self, *, index, size, query):
            return {"hits": {"hits": [{"_source": document} for document in self.indexed.values()]}}

    client = Client()
    index = CatalogueIndex(client=client, index_name="ilmdas-catalogue")
    index.index_document(7, {"title": "A title"})
    index.refresh()

    assert client.indexed["7"] == {"title": "A title"}
    assert client.indices.refreshed == ["ilmdas-catalogue"]
    assert index.search("title") == [{"title": "A title"}]
    index.delete_document(7)
    assert client.deleted == ["7"]
