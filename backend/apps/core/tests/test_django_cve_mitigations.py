"""Regression tests for Django CVE application-level mitigations (Django 5.2.19).

The project pins ``Django==5.2.19`` and must not be upgraded. ``pip-audit`` reports
seven CVEs in ``django 5.2.19``, all fixed in ``5.2.20``. This module verifies the
application-level exposure of each CVE and locks in configuration guardrails so the
vulnerable components are not introduced or used by ILMDAS.

CVEs with no ILMDAS application-level exposure (the vulnerable component is not
used; remediation requires the Django upgrade):
  CVE-2026-132809  django.contrib.gis.gdal.OGRGeometry.wkb buffer overread
  CVE-2026-124827  django.contrib.gis.db.models.RasterField file creation
  CVE-2026-115868  truncatechars_html / Truncator.chars(html=True) XSS
  CVE-2026-125673  cache_page / UpdateCacheMiddleware cache poisoning

CVEs with ILMDAS exposure mitigated in application code:
  CVE-2026-127929  Admin changelist enumeration via reverse-relation lookups
  CVE-2026-119642  Admin changelist enumeration via custom OneToOneField pk alias
  CVE-2026-132092  SQL injection via range/in lookups with aliases/key transforms
"""

from __future__ import annotations

from django.conf import settings
from django.test import Client, TestCase
from django.urls import reverse

from apps.accounts.testing import make_user


class DjangoCveMitigationTests(TestCase):
    """Guardrails: vulnerable Django components must not be wired into ILMDAS."""

    def test_gis_not_installed(self):
        """CVE-2026-132809 / CVE-2026-124827: django.contrib.gis must not be enabled."""
        self.assertNotIn("django.contrib.gis", settings.INSTALLED_APPS)
        self.assertNotIn("django.contrib.gis.db", settings.INSTALLED_APPS)

    def test_no_truncatechars_html_or_truncator_usage(self):
        """CVE-2026-115868: the XSS-vulnerable truncation helpers are unused."""
        import os

        hits = []
        self_path = os.path.abspath(__file__)
        for root, dirs, files in os.walk(settings.BASE_DIR):
            dirs[:] = [d for d in dirs if d not in ("__pycache__", "migrations", ".venv")]
            for name in files:
                if not name.endswith(".py"):
                    continue
                path = os.path.join(root, name)
                if os.path.abspath(path) == self_path:
                    continue
                with open(path, encoding="utf-8") as handle:
                    source = handle.read()
                if "truncatechars_html" in source or "Truncator" in source:
                    hits.append(path)
        self.assertEqual(hits, [], f"truncatechars_html/Truncator used in: {hits}")

    def test_no_cache_middleware_or_cache_page(self):
        """CVE-2026-125673: cache poisoning middleware/decorator must not be used."""
        middleware = list(settings.MIDDLEWARE)
        self.assertNotIn("django.middleware.cache.UpdateCacheMiddleware", middleware)
        self.assertNotIn("django.middleware.cache.FetchFromCacheMiddleware", middleware)
        import os

        hits = []
        self_path = os.path.abspath(__file__)
        for root, dirs, files in os.walk(settings.BASE_DIR):
            dirs[:] = [d for d in dirs if d not in ("__pycache__", "migrations", ".venv")]
            for name in files:
                if not name.endswith(".py"):
                    continue
                path = os.path.join(root, name)
                if os.path.abspath(path) == self_path:
                    continue
                with open(path, encoding="utf-8") as handle:
                    source = handle.read()
                if "cache_page" in source:
                    hits.append(path)
        self.assertEqual(hits, [], f"cache_page used in: {hits}")


class AdminEnumerationCveTests(TestCase):
    """CVE-2026-127929 / CVE-2026-119642: admin changelist is staff-only."""

    def setUp(self):
        self.client = Client()
        self.staff = make_user("librarian-staff", is_staff=True, is_superuser=True)
        self.member = make_user("circulation-member")

    def test_non_staff_cannot_reach_admin_changelist(self):
        self.client.force_login(self.member)
        url = reverse("admin:circulation_physicalitem_changelist")
        response = self.client.get(url)
        # Django admin requires is_staff: a non-staff account is redirected to login.
        self.assertNotEqual(response.status_code, 200)

    def test_staff_can_reach_admin_changelist(self):
        self.client.force_login(self.staff)
        url = reverse("admin:circulation_physicalitem_changelist")
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)


class RangeInSqlInjectionCveTests(TestCase):
    """CVE-2026-132092: __range/__in lookups must not receive raw user strings."""

    def setUp(self):
        from apps.catalogue.models import Resource
        from apps.circulation.models import PhysicalItem

        self.client = Client()
        self.staff = make_user("qr-staff", is_staff=True, is_superuser=True)
        self.book = Resource.objects.create(
            identifier="RES-CVE-SQLI",
            title="Things Fall Apart",
            creator="Chinua Achebe",
            resource_type=Resource.ResourceType.BOOK,
            access_level=Resource.AccessLevel.PUBLIC,
            category=Resource.Category.LITERATURE,
            status=Resource.ResourceStatus.PUBLISHED,
        )
        self.item = PhysicalItem.objects.create(resource=self.book, barcode="PI-CVE-SQLI-1")
        self.client.force_login(self.staff)

    def test_bulk_label_ids_are_integer_cast(self):
        """Bulk label endpoint rejects non-integer ids (parameterized __in query)."""
        url = reverse("circulation-item-labels")
        response = self.client.get(url, {"ids": "abc,1; DROP TABLE items--"})
        self.assertEqual(response.status_code, 400)

    def test_bulk_label_valid_integer_ids(self):
        url = reverse("circulation-item-labels")
        response = self.client.get(url, {"ids": str(self.item.pk)})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get("Content-Type"), "application/pdf")
