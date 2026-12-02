"""Django admin for catalogue resources. Maintenance goes through the audited API."""

from django.contrib import admin

from .models import Resource


@admin.register(Resource)
class ResourceAdmin(admin.ModelAdmin):
    """Read-only: resources are created and edited through the audited API."""

    list_display = (
        "identifier",
        "title",
        "creator",
        "resource_type",
        "publication_date",
        "access_level",
    )
    list_filter = ("resource_type", "access_level", "language")
    search_fields = ("identifier", "title", "creator", "category")

    def has_add_permission(self, request) -> bool:
        return False

    def has_change_permission(self, request, obj=None) -> bool:
        return False
