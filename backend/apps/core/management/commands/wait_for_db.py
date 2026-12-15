"""Wait until the database accepts connections, then exit.

    python manage.py wait_for_db              # wait up to 60 seconds
    python manage.py wait_for_db --timeout 120

The development container runs this before ``runserver``. After a PC or Docker
restart, Docker can start the backend before Postgres; without the wait, the dev
server's start-up check fails, its thread dies and the API stops answering while the
container still shows "Up". Exits with status 1 if the database never comes up, so
Docker's restart policy tries the whole container again.
"""

from __future__ import annotations

import time

from django.core.management.base import BaseCommand
from django.db import connection
from django.db.utils import OperationalError


class Command(BaseCommand):
    help = "Wait until the database accepts connections."

    def add_arguments(self, parser):
        parser.add_argument(
            "--timeout",
            type=int,
            default=60,
            help="Seconds to keep trying before giving up (default: 60).",
        )

    def handle(self, *args, **options):
        deadline = time.monotonic() + max(options["timeout"], 0)
        while True:
            try:
                connection.ensure_connection()
            except OperationalError:
                if time.monotonic() >= deadline:
                    self.stderr.write("Database not reachable; giving up.")
                    raise SystemExit(1) from None
                self.stdout.write("Waiting for the database…")
                time.sleep(1)
                continue
            self.stdout.write("Database ready.")
            return
