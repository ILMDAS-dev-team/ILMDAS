"""Django admin for physical copies, requests, loans and fines."""

from django.contrib import admin

from .models import BorrowingRequest, Fine, Loan, PhysicalItem


@admin.register(PhysicalItem)
class PhysicalItemAdmin(admin.ModelAdmin):
    list_display = ("barcode", "resource", "call_number", "location_room", "status", "loanable")
    list_filter = ("status", "loanable")
    search_fields = ("barcode", "call_number", "resource__identifier", "resource__title")
    raw_id_fields = ("resource",)


@admin.register(BorrowingRequest)
class BorrowingRequestAdmin(admin.ModelAdmin):
    list_display = ("id", "member", "physical_item", "status", "request_date", "processed_by")
    list_filter = ("status",)
    search_fields = (
        "member__member_number",
        "member__first_name",
        "member__last_name",
        "physical_item__barcode",
    )
    raw_id_fields = ("member", "physical_item", "processed_by")


@admin.register(Loan)
class LoanAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "member",
        "physical_item",
        "status",
        "borrowing_date",
        "due_date",
        "actual_return_date",
    )
    list_filter = ("status", "return_condition")
    search_fields = (
        "member__member_number",
        "member__first_name",
        "member__last_name",
        "physical_item__barcode",
    )
    raw_id_fields = (
        "member",
        "physical_item",
        "borrowing_request",
        "approved_by",
        "return_processed_by",
    )


@admin.register(Fine)
class FineAdmin(admin.ModelAdmin):
    list_display = ("id", "member", "loan", "kind", "amount", "payment_status", "created_at")
    list_filter = ("kind", "payment_status")
    search_fields = ("member__member_number", "member__first_name", "member__last_name", "reason")
    raw_id_fields = ("loan", "member", "processed_by")
