"""Migrations 0005 and 0006 move existing data to categories and statuses (ILMDAS-33).

Each existing plan gets a category of its own (same slug and name), every member
follows their plan's category, and stored status codes stay valid.
"""

from __future__ import annotations

from decimal import Decimal

import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

BEFORE = [("membership", "0004_member_requires_user")]
AFTER = [("membership", "0006_member_category_status_fks")]


def _migrate(targets):
    executor = MigrationExecutor(connection)
    executor.loader.build_graph()
    executor.migrate(targets)
    return executor.loader.project_state(targets).apps


@pytest.mark.django_db(transaction=True)
def test_existing_plans_and_members_move_to_categories_and_statuses():
    old = _migrate(BEFORE)
    User = old.get_model("accounts", "User")
    Plan = old.get_model("membership", "MembershipPlan")
    Member = old.get_model("membership", "Member")

    standard = Plan.objects.create(
        name="Standard", slug="standard", price=Decimal("250"), duration_months=12
    )
    retired = Plan.objects.create(
        name="Old", slug="old", price=Decimal("5"), duration_months=1, is_active=False
    )
    for number, (plan, status) in enumerate(
        [(standard, "active"), (standard, "suspended"), (retired, "inactive")], start=1
    ):
        Member.objects.create(
            member_number=f"MBR-2026-{number:06d}",
            digital_id=f"DIG-{number}",
            first_name="M",
            last_name=str(number),
            category=plan,
            status=status,
            user=User.objects.create(username=f"member{number}", email=f"m{number}@example.org"),
        )

    new = _migrate(AFTER)
    Category = new.get_model("membership", "MemberCategory")
    Status = new.get_model("membership", "MemberStatus")
    Plan = new.get_model("membership", "MembershipPlan")
    Member = new.get_model("membership", "Member")

    categories = {c.code: c for c in Category.objects.all()}
    assert set(categories) == {"standard", "old"}
    assert categories["standard"].name == "Standard" and categories["standard"].is_active
    # A retired plan's category starts retired too.
    assert categories["old"].is_active is False
    assert Plan.objects.get(slug="standard").category_id == categories["standard"].pk

    assert {s.code for s in Status.objects.filter(is_system=True)} == {
        "active",
        "suspended",
        "inactive",
    }
    rows = {
        m.member_number: (m.category.code, m.status_id)
        for m in Member.objects.select_related("category")
    }
    assert rows == {
        "MBR-2026-000001": ("standard", "active"),
        "MBR-2026-000002": ("standard", "suspended"),
        "MBR-2026-000003": ("old", "inactive"),
    }


@pytest.mark.django_db(transaction=True)
def test_reversing_with_members_stops_with_a_clear_error():
    new = _migrate(AFTER)
    User = new.get_model("accounts", "User")
    Category = new.get_model("membership", "MemberCategory")
    Member = new.get_model("membership", "Member")
    Status = new.get_model("membership", "MemberStatus")
    category = Category.objects.create(code="standard", name="Standard")
    # An earlier transactional test may have flushed the seeded statuses.
    Status.objects.get_or_create(code="active", defaults={"name": "Active", "is_system": True})
    Member.objects.create(
        member_number="MBR-2026-000001",
        digital_id="DIG-1",
        first_name="M",
        last_name="1",
        category=category,
        status_id="active",
        user=User.objects.create(username="member1", email="m1@example.org"),
    )

    with pytest.raises(RuntimeError, match="can't be reversed while member records exist"):
        _migrate(BEFORE)
    # Nothing was changed: the member still has its category.
    assert Member.objects.get().category_id == category.pk
