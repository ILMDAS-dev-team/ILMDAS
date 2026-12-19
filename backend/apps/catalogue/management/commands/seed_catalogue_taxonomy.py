"""Development-only seed for configurable catalogue types and categories."""

from __future__ import annotations

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.catalogue.taxonomy import seed_reference_data


class Command(BaseCommand):
    help = (
        "Create or update the default catalogue resource types and categories (development only)."
    )

    def handle(self, *args, **options):
        if (
            not getattr(settings, "DEBUG", False)
            or getattr(settings, "ENVIRONMENT", "") == "production"
        ):
            raise CommandError("Catalogue taxonomy demo data is for development only.")
        seed_reference_data(stdout=self.stdout)
