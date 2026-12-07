"""Member categories and statuses become reference data (ILMDAS-33), step 2 of 2.

``Member.category`` now points at ``MemberCategory`` instead of the plan, and
``Member.status`` becomes a foreign key to ``MemberStatus`` that still stores the code
in the ``status`` column. The foreign key replaces the old check constraint.

It can be reversed only on a database with no member records; with members, reversing
stops with a clear error before changing anything.
"""

import django.db.models.deletion
from django.db import migrations, models


def refuse_to_reverse_with_members(apps, schema_editor):
    """Reversing would re-add a required plan link that no data step fills in."""
    Member = apps.get_model("membership", "Member")
    if Member.objects.exists():
        raise RuntimeError(
            "Migration 0006 can't be reversed while member records exist: members now "
            "belong to categories, not plans. Restore a backup taken before 0005 instead."
        )


class Migration(migrations.Migration):
    dependencies = [
        ("membership", "0005_member_reference_data"),
    ]

    operations = [
        migrations.RemoveIndex(
            model_name="member",
            name="membership__categor_13d581_idx",
        ),
        migrations.RemoveConstraint(
            model_name="member",
            name="membership_member_status_valid",
        ),
        migrations.RemoveField(
            model_name="member",
            name="category",
        ),
        migrations.RenameField(
            model_name="member",
            old_name="member_category",
            new_name="category",
        ),
        migrations.AlterField(
            model_name="member",
            name="category",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="members",
                to="membership.membercategory",
            ),
        ),
        migrations.AlterField(
            model_name="member",
            name="status",
            field=models.ForeignKey(
                db_column="status",
                default="active",
                on_delete=django.db.models.deletion.PROTECT,
                related_name="members",
                to="membership.memberstatus",
                to_field="code",
            ),
        ),
        migrations.AlterField(
            model_name="membershipplan",
            name="category",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="plans",
                to="membership.membercategory",
            ),
        ),
        migrations.AddIndex(
            model_name="member",
            index=models.Index(
                fields=["category", "status"], name="membership__categor_13d581_idx"
            ),
        ),
        # Last, so that it is the first step run when reversing.
        migrations.RunPython(migrations.RunPython.noop, refuse_to_reverse_with_members),
    ]
