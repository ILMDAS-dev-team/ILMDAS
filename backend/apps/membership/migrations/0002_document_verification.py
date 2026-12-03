"""Document verification, and mark approval-granted member roles (PR #17 review).

Member roles held by accounts with a subscription came from an approval, so they are
marked ``source=membership`` and expiry may remove them. Every other member role
stays ``manual``.
"""

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def mark_membership_roles(apps, schema_editor):
    UserRole = apps.get_model("accounts", "UserRole")
    MembershipSubscription = apps.get_model("membership", "MembershipSubscription")
    subscriber_ids = MembershipSubscription.objects.values("user_id")
    UserRole.objects.filter(role__code="member", user_id__in=subscriber_ids).update(
        source="membership"
    )


class Migration(migrations.Migration):
    dependencies = [
        ("membership", "0001_initial"),
        ("accounts", "0006_userrole_source_user_email_unique"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name="membershipdocument",
            name="verified_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="membershipdocument",
            name="verified_by",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="+",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.RunPython(mark_membership_roles, migrations.RunPython.noop),
    ]
