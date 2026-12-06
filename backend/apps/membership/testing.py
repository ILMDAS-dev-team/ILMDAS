"""Test helpers for membership (ILMDAS-33)."""

from __future__ import annotations

from typing import Any

from .models import MemberCategory, MembershipPlan


def make_category(code: str, name: str | None = None, **fields: Any) -> MemberCategory:
    """A member category, created once per code."""
    category, _ = MemberCategory.objects.get_or_create(
        code=code, defaults={"name": name or code.title(), **fields}
    )
    return category


def make_plan(*, name: str, slug: str, category: MemberCategory | None = None, **fields: Any):
    """A plan in its own category (same code and name as the plan) unless one is given."""
    if category is None:
        category = make_category(slug, name)
    return MembershipPlan.objects.create(name=name, slug=slug, category=category, **fields)
