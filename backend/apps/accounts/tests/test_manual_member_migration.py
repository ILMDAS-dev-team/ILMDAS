"""Migration 0007 removes member roles assigned by hand (ILMDAS-32)."""

from importlib import import_module

import pytest
from django.apps import apps

from apps.accounts.models import Role, User, UserRole, seed_roles

migration = import_module("apps.accounts.migrations.0007_remove_manual_member_roles")


def _codes(user: User) -> set[str]:
    return set(UserRole.objects.filter(user=user).values_list("role__code", flat=True))


@pytest.mark.django_db
def test_manual_member_roles_are_removed_and_roleless_accounts_get_guest():
    seed_roles()
    member = Role.objects.get(code="member")
    guest = Role.objects.get(code="guest")

    # New accounts get guest automatically; a legacy account may hold only the member role.
    only_manual = User.objects.create(username="only_manual")
    UserRole.objects.filter(user=only_manual, role=guest).delete()
    UserRole.objects.create(user=only_manual, role=member, source=UserRole.Source.MANUAL)
    manual_and_guest = User.objects.create(username="manual_and_guest")
    UserRole.objects.get_or_create(user=manual_and_guest, role=guest)
    UserRole.objects.create(user=manual_and_guest, role=member, source=UserRole.Source.MANUAL)
    subscriber = User.objects.create(username="subscriber")
    UserRole.objects.create(user=subscriber, role=member, source=UserRole.Source.MEMBERSHIP)

    migration.remove_manual_member_roles(apps, None)

    assert _codes(only_manual) == {"guest"}
    assert _codes(manual_and_guest) == {"guest"}
    # A member role from a subscription is kept.
    assert _codes(subscriber) == {"guest", "member"}
