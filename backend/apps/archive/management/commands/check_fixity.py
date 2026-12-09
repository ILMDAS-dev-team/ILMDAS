"""Check stored files against their recorded SHA-256 (FR-ARC-002).

    python manage.py check_fixity                 # every stored object
    python manage.py check_fixity --older-than 30 # only those not checked for 30 days

Each check is saved on the object and audited; a mismatch is logged as an error.
Meant to be scheduled (cron or a Celery beat task). Exits with status 1 if any file
does not match, so a scheduler can raise an alert.
"""

from __future__ import annotations

from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.db.models import Q
from django.utils import timezone
from rest_framework.exceptions import APIException

from apps.archive import services
from apps.archive.models import DigitalObject


class Command(BaseCommand):
    help = "Recompute the SHA-256 of stored archive files and compare it with the recorded one."

    def add_arguments(self, parser):
        parser.add_argument(
            "--older-than",
            type=int,
            default=0,
            metavar="DAYS",
            help="Only objects not checked in this many days (default: all).",
        )

    def handle(self, *args, **options):
        objects = DigitalObject.objects.filter(status=DigitalObject.Status.COMPLETE).exclude(
            object_key=""
        )
        days = options["older_than"]
        if days < 0:
            raise CommandError("--older-than must be 0 or more.")
        if days:
            cutoff = timezone.now() - timedelta(days=days)
            objects = objects.filter(
                Q(fixity_checked_at__isnull=True) | Q(fixity_checked_at__lt=cutoff)
            )

        checked = mismatched = errors = 0
        for obj in objects.order_by("id").iterator():
            try:
                services.check_fixity(obj)
            except APIException as exc:
                errors += 1
                self.stderr.write(f"{obj.identifier}: could not check ({exc.detail})")
                continue
            checked += 1
            if not obj.fixity_ok:
                mismatched += 1
                self.stderr.write(f"{obj.identifier}: checksum mismatch")

        self.stdout.write(
            f"Checked {checked} files: {mismatched} mismatched, {errors} not checked."
        )
        if mismatched:
            raise SystemExit(1)
