"""Rebuild the catalogue search index from the authoritative PostgreSQL rows (FR-CAT-009)."""

from __future__ import annotations

from django.core.management.base import BaseCommand, CommandError

from apps.audit.models import AuditOutcome, record_audit_event
from apps.catalogue.indexing import rebuild_index
from apps.core.search import CatalogueIndex, SearchNotConfigured


class Command(BaseCommand):
    help = "Delete and recreate the catalogue index from approved PostgreSQL resources."

    def handle(self, *args, **options):
        index = CatalogueIndex()
        try:
            count = rebuild_index(index)
        except SearchNotConfigured as exc:
            record_audit_event(
                action="search.index.rebuild.failed",
                actor="system",
                object_type="CatalogueIndex",
                object_id=index.index_name,
                details={"error": str(exc)},
                outcome=AuditOutcome.FAILURE,
            )
            raise CommandError(f"Catalogue index is not configured: {exc}") from exc
        except PermissionError as exc:
            record_audit_event(
                action="search.index.rebuild.failed",
                actor="system",
                object_type="CatalogueIndex",
                object_id=index.index_name,
                details={"error": str(exc)[:1000]},
                outcome=AuditOutcome.FAILURE,
            )
            raise CommandError(f"Catalogue index rebuild refused: {exc}") from exc
        except Exception as exc:
            record_audit_event(
                action="search.index.rebuild.failed",
                actor="system",
                object_type="CatalogueIndex",
                object_id=index.index_name,
                details={"error": str(exc)[:1000]},
                outcome=AuditOutcome.FAILURE,
            )
            raise CommandError(f"Catalogue index rebuild failed: {exc}") from exc

        record_audit_event(
            action="search.index.rebuild",
            actor="system",
            object_type="CatalogueIndex",
            object_id=index.index_name,
            details={"documents": count, "source": "management_command"},
        )
        self.stdout.write(
            self.style.SUCCESS(
                f"Rebuilt catalogue index '{index.index_name}' from {count} approved resource(s)."
            )
        )
