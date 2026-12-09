"""Django admin for physical copies, until the staff copy form arrives (ILMDAS-43)."""

from django.contrib import admin

from .models import PhysicalItem


@admin.register(PhysicalItem)
class PhysicalItemAdmin(admin.ModelAdmin):
    list_display = ("barcode", "resource", "call_number", "location_room", "status", "loanable")
    list_filter = ("status", "loanable")
    search_fields = ("barcode", "call_number", "resource__identifier", "resource__title")
    raw_id_fields = ("resource",)
