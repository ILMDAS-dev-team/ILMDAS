"""Membership test fixtures (ILMDAS-33)."""

import pytest

from apps.membership.models import seed_member_statuses


@pytest.fixture(autouse=True)
def member_statuses(request):
    """Make sure the system member statuses exist.

    Migration 0005 seeds them, but a transactional test flushes the database
    afterwards, which would leave later tests without them.
    """
    marker = request.node.get_closest_marker("django_db")
    if marker is None or marker.kwargs.get("transaction"):
        return
    request.getfixturevalue("db")
    seed_member_statuses()
