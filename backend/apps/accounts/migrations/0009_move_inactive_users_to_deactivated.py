"""Normalise legacy ``inactive`` accounts to ``deactivated``.

``User.deactivate()`` now writes ``DEACTIVATED``. Accounts deactivated before that
change still carry ``INACTIVE``, which would make status filters inconsistent. Move
them so a filter on ``DEACTIVATED`` covers every deactivated account.

``INACTIVE`` remains an accepted lifecycle value for compatibility with existing
records and callers, but this project no longer produces it through deactivation.

Reversing cannot tell which rows were originally ``INACTIVE``, so the reverse is a
no-op.
"""

from django.db import migrations


def move_inactive_to_deactivated(apps, schema_editor):
    user_model = apps.get_model("accounts", "User")
    user_model.objects.filter(status="inactive").update(status="deactivated", is_active=False)


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0008_merge_password_reset_and_member_roles"),
    ]

    operations = [
        migrations.RunPython(move_inactive_to_deactivated, migrations.RunPython.noop),
    ]
