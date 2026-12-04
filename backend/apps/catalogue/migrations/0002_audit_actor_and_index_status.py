import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("catalogue", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="resource",
            name="index_error",
            field=models.TextField(blank=True),
        ),
        migrations.AddField(
            model_name="resource",
            name="index_status",
            field=models.CharField(
                choices=[
                    ("not_indexed", "Not indexed"),
                    ("indexed", "Indexed"),
                    ("failed", "Indexing failed"),
                ],
                db_index=True,
                default="not_indexed",
                max_length=16,
            ),
        ),
        migrations.AddField(
            model_name="resource",
            name="indexed_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="resource",
            name="last_index_attempt_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="resource",
            name="updated_by",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="+",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
    ]
