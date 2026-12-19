"""The public catalogue API: browse, search and open records by format (ILMDAS-41)."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from apps.accounts.constants import ROLE_LIBRARIAN
from apps.accounts.testing import make_user
from apps.catalogue.models import Resource
from apps.catalogue.public import FORMAT_TYPES, format_of
from apps.membership import services
from apps.membership.testing import make_plan

ITEMS = "/api/v1/catalogue/items/"
FACETS = "/api/v1/catalogue/items/facets/"

_counter = iter(range(1, 100_000))


def _resource(
    title: str = "A book",
    *,
    resource_type: str = Resource.ResourceType.EBOOK,
    access_level: str = Resource.AccessLevel.PUBLIC,
    category: str = Resource.Category.HISTORY,
    language: str = Resource.Language.ENGLISH,
    status: str = Resource.ResourceStatus.PUBLISHED,
    creator: str = "",
    days_ago: int = 0,
) -> Resource:
    published = status == Resource.ResourceStatus.PUBLISHED
    return Resource.objects.create(
        identifier=f"RES-PUB-{next(_counter):05d}",
        title=title,
        creator=creator,
        resource_type=resource_type,
        access_level=access_level,
        category=category,
        language=language,
        status=status,
        publication_date="2019-05",
        published_at=timezone.now() - timedelta(days=days_ago) if published else None,
    )


def _ids(response) -> list[int]:
    return [item["id"] for item in response.data["results"]]


@pytest.fixture
def librarian(db):
    return make_user("lib1", ROLE_LIBRARIAN)


@pytest.fixture
def history_plan(db):
    return make_plan(
        name="History reader",
        slug="history-reader",
        price=Decimal("250.00"),
        duration_months=12,
        covered_subjects=[Resource.Category.HISTORY],
    )


@pytest.fixture
def member(db, history_plan, librarian):
    user = make_user("reader1", email="reader@example.org")
    membership_request = services.create_request(user, history_plan)
    services.record_payment(membership_request, actor=librarian, method="cash", reference="R-1")
    services.approve(membership_request, actor=librarian)
    return user


# ---- Formats and visibility ----


def test_every_type_belongs_to_at_most_one_tab_and_other_to_none():
    listed = [t for types in FORMAT_TYPES.values() for t in types]
    assert len(listed) == len(set(listed))
    assert set(listed) | {Resource.ResourceType.OTHER} == set(Resource.ResourceType.values)
    assert format_of(Resource.ResourceType.OTHER) is None


@pytest.mark.django_db
def test_tabs_list_their_types_and_other_appears_only_under_all(api_client):
    ebook = _resource(resource_type=Resource.ResourceType.EBOOK)
    video = _resource(resource_type=Resource.ResourceType.VIDEO)
    audiobook = _resource(resource_type=Resource.ResourceType.AUDIOBOOK)
    other = _resource(resource_type=Resource.ResourceType.OTHER)

    assert set(_ids(api_client.get(ITEMS))) == {ebook.pk, video.pk, audiobook.pk, other.pk}
    assert _ids(api_client.get(ITEMS, {"format": "books"})) == [ebook.pk]
    assert _ids(api_client.get(ITEMS, {"format": "video"})) == [video.pk]
    assert _ids(api_client.get(ITEMS, {"format": "audio"})) == [audiobook.pk]
    response = api_client.get(ITEMS, {"format": "video"})
    assert response.data["results"][0]["format"] == "video"


@pytest.mark.django_db
def test_drafts_and_staff_only_records_never_appear_even_for_staff(api_client, librarian):
    shown = _resource(access_level=Resource.AccessLevel.MEMBER)
    restricted = _resource(access_level=Resource.AccessLevel.RESTRICTED)
    draft = _resource(status=Resource.ResourceStatus.DRAFT)
    staff_only = _resource(access_level=Resource.AccessLevel.STAFF)

    api_client.force_authenticate(librarian)
    assert set(_ids(api_client.get(ITEMS))) == {shown.pk, restricted.pk}
    assert api_client.get(f"{ITEMS}{draft.pk}/").status_code == 404
    assert api_client.get(f"{ITEMS}{staff_only.pk}/").status_code == 404


# ---- Search, filters, sort ----


@pytest.mark.django_db
def test_search_matches_title_author_and_identifier_ignoring_case(api_client):
    gadaa = _resource("The Gadaa System")
    achebe = _resource("Things Fall Apart", creator="Chinua Achebe")
    _resource("Unrelated")

    assert _ids(api_client.get(ITEMS, {"q": "gadaa"})) == [gadaa.pk]
    assert _ids(api_client.get(ITEMS, {"q": "ACHEBE"})) == [achebe.pk]
    assert _ids(api_client.get(ITEMS, {"q": gadaa.identifier.lower()})) == [gadaa.pk]


@pytest.mark.django_db
def test_filters_by_subject_language_and_access(api_client):
    history_om = _resource(category=Resource.Category.HISTORY, language=Resource.Language.OROMOO)
    science_en = _resource(category=Resource.Category.SCIENCE)
    members = _resource(access_level=Resource.AccessLevel.MEMBER)
    restricted = _resource(access_level=Resource.AccessLevel.RESTRICTED)

    assert _ids(api_client.get(ITEMS, {"category": "science"})) == [science_en.pk]
    assert _ids(api_client.get(ITEMS, {"language": "om"})) == [history_om.pk]
    assert set(_ids(api_client.get(ITEMS, {"access": "member"}))) == {members.pk, restricted.pk}
    assert set(_ids(api_client.get(ITEMS, {"access": "public"}))) == {history_om.pk, science_en.pk}


@pytest.mark.django_db
def test_sorts_newest_first_by_default_or_by_title(api_client):
    older = _resource("Alpha", days_ago=5)
    newer = _resource("beta", days_ago=1)
    newest = _resource("Gamma", days_ago=0)

    assert _ids(api_client.get(ITEMS)) == [newest.pk, newer.pk, older.pk]
    assert _ids(api_client.get(ITEMS, {"sort": "title"})) == [older.pk, newer.pk, newest.pk]


@pytest.mark.django_db
@pytest.mark.parametrize(
    "params",
    [
        {"format": "podcasts"},
        {"category": "cooking"},
        {"language": "fr"},
        {"access": "staff"},
        {"sort": "oldest"},
        {"page": "0"},
        {"page": "two"},
        {"q": "x" * 201},
    ],
)
def test_bad_filters_answer_400_in_the_standard_error_shape(api_client, params):
    response = api_client.get(ITEMS, params)
    assert response.status_code == 400
    assert response.data["code"] == "validation_error"
    assert set(response.data["errors"]) == set(params)


# ---- Pages ----


@pytest.mark.django_db
def test_lists_in_numbered_pages_of_twenty_four(api_client):
    for index in range(26):
        _resource(f"Book {index:02d}", days_ago=index)

    first = api_client.get(ITEMS).data
    assert {
        k: first[k] for k in ("count", "page", "total_pages", "page_size", "next", "previous")
    } == {
        "count": 26,
        "page": 1,
        "total_pages": 2,
        "page_size": 24,
        "next": 2,
        "previous": None,
    }
    assert len(first["results"]) == 24
    second = api_client.get(ITEMS, {"page": 2}).data
    assert (len(second["results"]), second["next"], second["previous"]) == (2, None, 1)
    assert api_client.get(ITEMS, {"page": 3}).status_code == 404


@pytest.mark.django_db
def test_list_query_count_does_not_grow_with_the_page(api_client, member):
    for _ in range(3):
        _resource(access_level=Resource.AccessLevel.MEMBER)
    api_client.force_authenticate(member)
    with CaptureQueriesContext(connection) as few:
        api_client.get(ITEMS)
    for _ in range(9):
        _resource(access_level=Resource.AccessLevel.MEMBER)
    with CaptureQueriesContext(connection) as many:
        api_client.get(ITEMS)
    assert len(many) == len(few)


# ---- What is shown, and access ----


@pytest.mark.django_db
def test_items_show_public_fields_only(api_client):
    book = _resource()
    item = api_client.get(ITEMS).data["results"][0]
    assert set(item) == {
        "id",
        "identifier",
        "title",
        "creator",
        "resource_type",
        "format",
        "publication_date",
        "publication_year",
        "language",
        "category",
        "access_level",
        "published_at",
        "has_file",
        "has_cover",
        "access",
    }
    assert item["publication_year"] == "2019"
    detail = api_client.get(f"{ITEMS}{book.pk}/").data
    assert set(detail) == {
        *item,
        "description",
        "subtitle",
        "publisher",
        "place_of_publication",
        "series_name",
        "series_volume",
        "tags",
        "target_audience",
        "reading_level",
        "acquisition_model",
        "access_scope",
        "edition_statement",
        "e_isbn",
        "doi",
        "oclc_number",
        "lcsh_headings",
        "mesh_headings",
        "ddc_classification",
        "lc_call_number",
        "summary",
        "table_of_contents",
        "license_statement",
        "creative_commons_uri",
        "screen_reader_ready",
        "has_alt_text",
        "tagged_pdf",
        "wcag_level",
        "media",
        "copies",
    }
    for private in ("created_by", "updated_by", "index_status", "index_error", "status"):
        assert private not in detail


@pytest.mark.django_db
def test_each_item_says_whether_this_reader_may_read_it(api_client, member):
    free = _resource()
    history = _resource(access_level=Resource.AccessLevel.MEMBER)
    science = _resource(
        access_level=Resource.AccessLevel.MEMBER, category=Resource.Category.SCIENCE
    )

    def reasons():
        return {
            item["id"]: (item["access"]["can_read"], item["access"]["reason"])
            for item in api_client.get(ITEMS).data["results"]
        }

    assert reasons() == {
        free.pk: (True, "public"),
        history.pk: (False, "sign_in"),
        science.pk: (False, "sign_in"),
    }
    api_client.force_authenticate(member)
    assert reasons() == {
        free.pk: (True, "public"),
        history.pk: (True, "plan"),
        science.pk: (False, "not_in_plan"),
    }


@pytest.mark.django_db
def test_detail_lists_the_plans_that_would_open_a_locked_item(api_client, history_plan):
    book = _resource(access_level=Resource.AccessLevel.MEMBER)
    access = api_client.get(f"{ITEMS}{book.pk}/").data["access"]
    assert access["can_read"] is False
    assert access["reason"] == "sign_in"
    assert [plan["slug"] for plan in access["unlocking_plans"]] == [history_plan.slug]


@pytest.mark.django_db
def test_unknown_item_is_404(api_client):
    assert api_client.get(f"{ITEMS}999999/").status_code == 404


# ---- Counts ----


@pytest.mark.django_db
def test_facets_count_tabs_and_subjects_within_a_tab(api_client):
    _resource(resource_type=Resource.ResourceType.EBOOK, category=Resource.Category.HISTORY)
    _resource(resource_type=Resource.ResourceType.BOOK, category=Resource.Category.SCIENCE)
    _resource(resource_type=Resource.ResourceType.VIDEO, category=Resource.Category.HISTORY)
    _resource(resource_type=Resource.ResourceType.OTHER, category=Resource.Category.OTHER)
    _resource(status=Resource.ResourceStatus.DRAFT)

    data = api_client.get(FACETS, {"format": "books"}).data
    assert data["formats"] == {
        "all": 4,
        "books": 2,
        "journals": 0,
        "video": 1,
        "audio": 0,
        "archives": 0,
    }
    assert data["categories"]["history"] == 1
    assert data["categories"]["science"] == 1
    assert data["categories"]["other"] == 0
    assert set(data["categories"]) == set(Resource.Category.values)
    assert api_client.get(FACETS, {"format": "podcasts"}).status_code == 400
