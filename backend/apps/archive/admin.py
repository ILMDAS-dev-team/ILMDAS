"""Django admin for digital objects. Uploads go through the audited archive API."""

from django.contrib import admin

from .models import DigitalObject


@admin.register(DigitalObject)
class DigitalObjectAdmin(admin.ModelAdmin):
    """Read-only: objects are registered and uploaded through the audited API."""

    list_display = ("identifier", "resource", "kind", "role", "status", "size", "uploaded_at")
    list_filter = ("kind", "role", "status", "ocr_status")
    search_fields = ("identifier", "resource__identifier", "resource__title", "file_name")

    def has_add_permission(self, request) -> bool:
        return False

    def has_change_permission(self, request, obj=None) -> bool:
        return False
