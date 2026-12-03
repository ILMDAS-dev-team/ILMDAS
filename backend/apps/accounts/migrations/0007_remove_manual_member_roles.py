"""Remove member roles assigned by hand (ILMDAS-32).

Membership comes only from an approved subscription, and the member role can no
longer be assigned by hand. This removes the assignments made before that rule, so
``User.is_member`` and the role list agree. An account left with no role gets guest,
because every account keeps at least one role.
"""

from django.db import migrations


def remove_manual_member_roles(apps, schema_editor):
    Role = apps.get_model("accounts", "Role")
    UserRole = apps.get_model("accounts", "UserRole")

    manual = UserRole.objects.filter(role__code="member", source="manual")
    user_ids = list(manual.values_list("user_id", flat=True))
    if not user_ids:
        return
    manual.delete()

    still_holding = set(
        UserRole.objects.filter(user_id__in=user_ids).values_list("user_id", flat=True)
    )
    roleless = [user_id for user_id in user_ids if user_id not in still_holding]
    if roleless:
        guest, _ = Role.objects.get_or_create(
            code="guest",
            defaults={
                "name": "Guest",
                "description": (
                    "Registered account without a membership: public discovery and own account."
                ),
            },
        )
        UserRole.objects.bulk_create(
            [UserRole(user_id=user_id, role=guest) for user_id in roleless]
        )


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0006_userrole_source_user_email_unique"),
    ]

    operations = [
        # Not reversible in content: the removed assignments are not recreated.
        migrations.RunPython(remove_manual_member_roles, migrations.RunPython.noop),
    ]
