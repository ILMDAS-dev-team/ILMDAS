"""A member always belongs to a subscribing account (ILMDAS-32).

Member records created by hand before this change have no subscription and, mostly,
no account. They are removed so that ``user`` can become required; approval creates
the record again when that person subscribes.
"""

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def remove_members_without_account(apps, schema_editor):
    Member = apps.get_model("membership", "Member")
    Member.objects.filter(user__isnull=True).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("membership", "0003_member"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.RunPython(remove_members_without_account, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="member",
            name="user",
            field=models.OneToOneField(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="member_profile",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
    ]
