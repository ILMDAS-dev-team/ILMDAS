"""The public catalogue: which records anyone may browse, grouped into format tabs.

Only published records at the public, member or restricted level are listed. Drafts
and staff-only records never appear here, not even for staff: staff use the staff
workspace for those. Whether a listed record can be *read* is a separate question,
answered by ``access.decide``.

The format tabs match the frontend (``frontend/src/lib/publicCatalogue.ts``).
"""

from __future__ import annotations

from django.db.models import Exists, OuterRef, QuerySet

from apps.archive.models import DigitalObject, deliverable

from .models import Resource

T = Resource.ResourceType

FORMAT_TYPES: dict[str, tuple[str, ...]] = {
    "books": (T.EBOOK, T.BOOK),
    "journals": (T.JOURNAL, T.ARTICLE, T.THESIS, T.REPORT),
    "video": (T.VIDEO,),
    "audio": (T.AUDIO, T.AUDIOBOOK),
    "archives": (T.MANUSCRIPT, T.MAP, T.DIGITAL_OBJECT),
}

# "all" lists every type, including "other", which has no tab of its own.
FORMATS: tuple[str, ...] = ("all", *FORMAT_TYPES)

PUBLIC_ACCESS_LEVELS = (
    Resource.AccessLevel.PUBLIC,
    Resource.AccessLevel.MEMBER,
    Resource.AccessLevel.RESTRICTED,
)

_FORMAT_OF = {
    resource_type: name for name, types in FORMAT_TYPES.items() for resource_type in types
}


def format_of(resource_type: str) -> str | None:
    """The tab a resource type belongs to; None for types shown only under All."""
    return _FORMAT_OF.get(resource_type)


def with_has_media(queryset: QuerySet[Resource]) -> QuerySet[Resource]:
    """Annotate ``has_media`` (a complete access copy exists) in the same query, so
    ``Resource.has_file`` costs no query per record."""
    files = deliverable(DigitalObject.objects.filter(resource=OuterRef("pk")))
    return queryset.annotate(has_media=Exists(files))


def public_queryset(format_code: str = "all") -> QuerySet[Resource]:
    """Records anyone may see in the catalogue, limited to one format tab.

    Each carries ``has_media``: whether it has a file the catalogue may offer (a complete
    access copy), worked out in the same query rather than once per record.
    """
    queryset = with_has_media(
        Resource.objects.filter(
            status=Resource.ResourceStatus.PUBLISHED,
            access_level__in=PUBLIC_ACCESS_LEVELS,
        )
    ).prefetch_related("categories")
    if format_code != "all":
        queryset = queryset.filter(resource_type__in=FORMAT_TYPES[format_code])
    return queryset
