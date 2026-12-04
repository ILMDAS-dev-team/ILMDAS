from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0007_passwordresettoken"),
        ("accounts", "0007_remove_manual_member_roles"),
    ]

    operations = []
