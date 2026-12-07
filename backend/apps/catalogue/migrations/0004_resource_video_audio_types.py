"""Split the audiovisual resource type into video and audio (public catalogue tabs).

Existing audiovisual records become video. Reversing turns video and audio back into
audiovisual.
"""

from django.db import migrations, models


def audiovisual_to_video(apps, schema_editor):
    Resource = apps.get_model("catalogue", "Resource")
    Resource.objects.filter(resource_type="audiovisual").update(resource_type="video")


def video_and_audio_to_audiovisual(apps, schema_editor):
    Resource = apps.get_model("catalogue", "Resource")
    Resource.objects.filter(resource_type__in=["video", "audio"]).update(
        resource_type="audiovisual"
    )


class Migration(migrations.Migration):
    dependencies = [
        ("catalogue", "0003_resource_index_status"),
    ]

    operations = [
        migrations.AlterField(
            model_name="resource",
            name="resource_type",
            field=models.CharField(
                choices=[
                    ("ebook", "E-book"),
                    ("book", "Book"),
                    ("audiobook", "Audiobook"),
                    ("journal", "Journal"),
                    ("article", "Article"),
                    ("thesis", "Thesis"),
                    ("report", "Report"),
                    ("manuscript", "Manuscript"),
                    ("map", "Map"),
                    ("video", "Video"),
                    ("audio", "Audio"),
                    ("digital_object", "Digital object"),
                    ("other", "Other"),
                ],
                max_length=32,
            ),
        ),
        migrations.RunPython(audiovisual_to_video, video_and_audio_to_audiovisual),
    ]
