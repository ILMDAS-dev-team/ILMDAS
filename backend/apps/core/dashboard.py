"""Live figures for the staff library dashboard.

The dashboard shows one snapshot of the catalogue, membership and circulation
modules. Aggregating here keeps the staff screen a single request and lets every
staff role see the overview without needing direct access to each module's list
endpoints (for example, journal editors cannot list the member register).

Circulation has no loan tables yet, so its figures are zero and ``recorded`` is
false: the dashboard shows that honestly instead of inventing activity.
"""

from __future__ import annotations

import calendar
import datetime as dt

from django.db.models import Count
from django.db.models.functions import TruncMonth
from django.utils import timezone
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.constants import STAFF_ROLE_CODES
from apps.accounts.permissions import HasRole
from apps.catalogue.models import Resource
from apps.membership.models import Member, MemberStatus

# The formats the dashboard groups records into. "Archives & other" keeps the
# remaining catalogue types visible instead of hiding them from the totals.
FORMAT_GROUPS: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    (
        "books",
        "E-books",
        (Resource.ResourceType.EBOOK, Resource.ResourceType.BOOK),
    ),
    ("video", "Video", (Resource.ResourceType.VIDEO,)),
    (
        "audio",
        "Audio",
        (Resource.ResourceType.AUDIO, Resource.ResourceType.AUDIOBOOK),
    ),
    (
        "journals",
        "Journals",
        (
            Resource.ResourceType.JOURNAL,
            Resource.ResourceType.ARTICLE,
            Resource.ResourceType.THESIS,
            Resource.ResourceType.REPORT,
        ),
    ),
    (
        "archives",
        "Archives & other",
        (
            Resource.ResourceType.MANUSCRIPT,
            Resource.ResourceType.MAP,
            Resource.ResourceType.DIGITAL_OBJECT,
            Resource.ResourceType.OTHER,
        ),
    ),
)

MONTHS = 6


def _month_keys(months: int = MONTHS) -> list[tuple[int, int]]:
    """The last ``months`` calendar months, oldest first."""
    today = timezone.localdate()
    current = today.year * 12 + (today.month - 1)
    return [
        ((current - offset) // 12, (current - offset) % 12 + 1)
        for offset in range(months - 1, -1, -1)
    ]


def _month_start(year: int, month: int) -> dt.datetime:
    return timezone.make_aware(dt.datetime(year, month, 1))


def _format_group(resource_type: str) -> str | None:
    for key, _label, resource_types in FORMAT_GROUPS:
        if resource_type in resource_types:
            return key
    return None


def _catalogue_payload() -> dict:
    type_counts = {
        row["resource_type"]: row["count"]
        for row in Resource.objects.values("resource_type").annotate(count=Count("id"))
    }
    formats = [
        {
            "key": key,
            "label": label,
            "count": sum(type_counts.get(resource_type, 0) for resource_type in types),
        }
        for key, label, types in FORMAT_GROUPS
    ]

    month_keys = _month_keys()
    monthly = {
        f"{year:04d}-{month:02d}": {
            "month": f"{year:04d}-{month:02d}",
            "label": calendar.month_abbr[month],
            **{key: 0 for key, _label, _types in FORMAT_GROUPS},
        }
        for year, month in month_keys
    }
    resource_rows = (
        Resource.objects.filter(created_at__gte=_month_start(*month_keys[0]))
        .annotate(month=TruncMonth("created_at"))
        .values("month", "resource_type")
        .annotate(count=Count("id"))
    )
    for row in resource_rows:
        bucket = monthly.get(row["month"].strftime("%Y-%m"))
        group = _format_group(row["resource_type"])
        if bucket is not None and group is not None:
            bucket[group] += row["count"]

    published = Resource.objects.filter(status=Resource.ResourceStatus.PUBLISHED).count()
    return {
        "total": sum(item["count"] for item in formats),
        "published": published,
        "drafts": Resource.objects.count() - published,
        "formats": formats,
        "monthly": list(monthly.values()),
        "books_added_last_six_months": sum(item["books"] for item in monthly.values()),
    }


def _membership_payload() -> dict:
    counts = {
        row["status"]: row["count"]
        for row in Member.objects.values("status").annotate(count=Count("id"))
    }
    statuses = [
        {"code": status.code, "label": status.name, "count": counts.get(status.code, 0)}
        for status in MemberStatus.objects.order_by("sort_order", "name")
    ]
    total = sum(status["count"] for status in statuses)
    month_keys = _month_keys()
    new_last_six_months = Member.objects.filter(
        created_at__gte=_month_start(*month_keys[0])
    ).count()
    return {
        "total": total,
        "active": Member.objects.filter(status__counts_as_active=True).count(),
        "statuses": statuses,
        "new_last_six_months": new_last_six_months,
    }


def _circulation_payload() -> dict:
    month_keys = _month_keys()
    return {
        "recorded": False,
        "loans": 0,
        "overdue": 0,
        "holds": 0,
        "monthly": [
            {
                "month": f"{year:04d}-{month:02d}",
                "label": calendar.month_abbr[month],
                "loans": 0,
                "previous": 0,
            }
            for year, month in month_keys
        ],
    }


class StaffDashboardView(APIView):
    """A live overview of the collection and membership for any staff member."""

    permission_classes = [IsAuthenticated, HasRole]
    required_roles = STAFF_ROLE_CODES

    def get(self, request):
        payload = {
            "generated_at": timezone.now().isoformat(),
            "catalogue": _catalogue_payload(),
            "membership": _membership_payload(),
            "circulation": _circulation_payload(),
        }
        response = Response(payload)
        response["Cache-Control"] = "no-store"
        return response
