"""Member categories and statuses become reference data (ILMDAS-33), step 1 of 2.

Creates the two tables, seeds the system statuses, and gives every existing plan a
category of its own (same slug and name), so no production category list is invented.
Each member is pointed at their plan's category in a temporary column; 0006 swaps the
columns over. Category codes are as long as plan slugs, so every plan's slug fits and
no two plans share a category. The data moves here and the schema changes in 0006, so PostgreSQL never
alters a table with pending trigger events in the same transaction.
"""

import django.db.models.deletion
from django.db import migrations, models

SYSTEM_STATUSES = [
    # code, name, counts_as_active, sort_order
    ("active", "Active", True, 10),
    ("suspended", "Suspended", False, 20),
    ("inactive", "Inactive", False, 30),
]


def seed_reference_data(apps, schema_editor):
    MemberCategory = apps.get_model("membership", "MemberCategory")
    MemberStatus = apps.get_model("membership", "MemberStatus")
    MembershipPlan = apps.get_model("membership", "MembershipPlan")
    Member = apps.get_model("membership", "Member")

    for code, name, counts_as_active, sort_order in SYSTEM_STATUSES:
        MemberStatus.objects.update_or_create(
            code=code,
            defaults={
                "name": name,
                "counts_as_active": counts_as_active,
                "is_active": True,
                "is_system": True,
                "sort_order": sort_order,
            },
        )

    for plan in MembershipPlan.objects.all():
        category, _ = MemberCategory.objects.get_or_create(
            code=plan.slug,
            defaults={
                "name": plan.name,
                "is_active": plan.is_active,
                "sort_order": plan.sort_order,
            },
        )
        MembershipPlan.objects.filter(pk=plan.pk).update(category=category)
        Member.objects.filter(category_id=plan.pk).update(member_category=category)


class Migration(migrations.Migration):
    dependencies = [
        ("membership", "0004_member_requires_user"),
    ]

    operations = [
        migrations.CreateModel(
            name="MemberCategory",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
                    ),
                ),
                ("code", models.SlugField(max_length=120, unique=True)),
                ("name", models.CharField(max_length=120, unique=True)),
                ("description", models.TextField(blank=True)),
                (
                    "is_active",
                    models.BooleanField(
                        default=True,
                        help_text="Retired categories cannot be given to members or plans.",
                    ),
                ),
                ("sort_order", models.PositiveIntegerField(default=0)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={
                "ordering": ["sort_order", "name"],
                "verbose_name_plural": "member categories",
            },
        ),
        migrations.CreateModel(
            name="MemberStatus",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
                    ),
                ),
                ("code", models.SlugField(max_length=32, unique=True)),
                ("name", models.CharField(max_length=120, unique=True)),
                ("description", models.TextField(blank=True)),
                (
                    "counts_as_active",
                    models.BooleanField(
                        default=False,
                        help_text="Whether a member with this status is treated as active.",
                    ),
                ),
                (
                    "is_active",
                    models.BooleanField(
                        default=True, help_text="Retired statuses cannot be given to members."
                    ),
                ),
                (
                    "is_system",
                    models.BooleanField(
                        default=False,
                        editable=False,
                        help_text="Used by the system; cannot be retired.",
                    ),
                ),
                ("sort_order", models.PositiveIntegerField(default=0)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={
                "ordering": ["sort_order", "name"],
                "verbose_name_plural": "member statuses",
            },
        ),
        migrations.AddField(
            model_name="membershipplan",
            name="category",
            field=models.ForeignKey(
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="plans",
                to="membership.membercategory",
            ),
        ),
        migrations.AddField(
            model_name="member",
            name="member_category",
            field=models.ForeignKey(
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="+",
                to="membership.membercategory",
            ),
        ),
        migrations.RunPython(seed_reference_data, migrations.RunPython.noop),
    ]
