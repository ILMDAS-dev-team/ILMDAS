"""Move each catalogue record's e-book PDF into a digital object (ILMDAS-40, ILMDAS-56).

Until now one PDF was stored on the record itself (``Resource.file_*``). A record now
has zero or more digital objects, so each existing file becomes one complete access
copy. The stored file is not moved or copied: only its key changes owner. Its checksum
was not recorded before, so it stays blank until the first fixity check.

Reversible: going back copies the first PDF access copy onto the record again.
"""

from django.db import migrations


def forward(apps, schema_editor):
    Resource = apps.get_model("catalogue", "Resource")
    DigitalObject = apps.get_model("archive", "DigitalObject")
    for resource in Resource.objects.exclude(file_object_key=""):
        DigitalObject.objects.create(
            identifier=f"DO-{resource.identifier}",
            resource=resource,
            kind="pdf",
            role="access",
            object_key=resource.file_object_key,
            file_name=resource.file_name,
            mime=resource.file_mime or "application/pdf",
            size=resource.file_size,
            uploaded_at=resource.file_uploaded_at,
            status="complete",
            created_by_id=resource.updated_by_id,
            updated_by_id=resource.updated_by_id,
        )


def backward(apps, schema_editor):
    """Put the moved PDFs back on their records. Objects uploaded later are kept."""
    Resource = apps.get_model("catalogue", "Resource")
    DigitalObject = apps.get_model("archive", "DigitalObject")
    for obj in DigitalObject.objects.filter(kind="pdf"):
        resource = Resource.objects.get(pk=obj.resource_id)
        if obj.identifier != f"DO-{resource.identifier}":
            continue
        resource.file_object_key = obj.object_key
        resource.file_name = obj.file_name
        resource.file_mime = obj.mime
        resource.file_size = obj.size
        resource.file_uploaded_at = obj.uploaded_at
        resource.save(
            update_fields=[
                "file_object_key",
                "file_name",
                "file_mime",
                "file_size",
                "file_uploaded_at",
            ]
        )
        obj.delete()


class Migration(migrations.Migration):
    dependencies = [
        ("archive", "0001_initial"),
        ("catalogue", "0005_resource_description_cover_file"),
    ]

    operations = [migrations.RunPython(forward, backward)]
