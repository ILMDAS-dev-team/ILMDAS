"""Payments admin (ILMDAS-66). Read-only: payments change only through ``services``."""

from django.contrib import admin

from .models import Payment


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = (
        "local_reference",
        "user",
        "purpose",
        "amount",
        "currency",
        "provider",
        "channel",
        "status",
        "created_at",
    )
    list_filter = ("status", "provider", "channel", "currency")
    search_fields = ("local_reference", "provider_reference", "user__username")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
