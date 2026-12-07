"""Django admin for membership. Decisions go through the API so they are audited."""

from django.contrib import admin

from .models import (
    Member,
    MemberCategory,
    MembershipDocument,
    MembershipPlan,
    MembershipRequest,
    MembershipSubscription,
    MemberStatus,
)


@admin.register(MemberCategory)
class MemberCategoryAdmin(admin.ModelAdmin):
    """Read-only: categories are kept on the audited reference-data screen (ILMDAS-33)."""

    list_display = ("code", "name", "is_active", "sort_order")
    list_filter = ("is_active",)
    search_fields = ("code", "name")

    def has_add_permission(self, request) -> bool:
        return False

    def has_change_permission(self, request, obj=None) -> bool:
        return False

    def has_delete_permission(self, request, obj=None) -> bool:
        return False  # retired, never deleted


@admin.register(MemberStatus)
class MemberStatusAdmin(admin.ModelAdmin):
    """Read-only: statuses are kept on the audited reference-data screen (ILMDAS-33)."""

    list_display = ("code", "name", "counts_as_active", "is_active", "is_system", "sort_order")
    list_filter = ("is_active", "counts_as_active", "is_system")
    search_fields = ("code", "name")

    def has_add_permission(self, request) -> bool:
        return False

    def has_change_permission(self, request, obj=None) -> bool:
        return False

    def has_delete_permission(self, request, obj=None) -> bool:
        return False  # retired, never deleted; approval and expiry rely on system rows


@admin.register(MembershipPlan)
class MembershipPlanAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "category",
        "price",
        "currency",
        "duration_months",
        "requires_documents",
        "is_active",
    )
    list_filter = ("is_active", "category", "currency", "requires_documents")
    search_fields = ("name", "slug")
    prepopulated_fields = {"slug": ("name",)}


class MembershipDocumentInline(admin.TabularInline):
    model = MembershipDocument
    extra = 0
    can_delete = False
    readonly_fields = ("original_name", "content_type", "size", "object_key", "uploaded_at")

    def has_add_permission(self, request, obj=None) -> bool:
        return False


@admin.register(MembershipRequest)
class MembershipRequestAdmin(admin.ModelAdmin):
    """Read-only: payment, approval and rejection are done through the audited API."""

    list_display = ("user", "plan", "status", "amount", "currency", "created_at")
    list_filter = ("status", "plan")
    search_fields = ("user__username", "user__email", "payment_reference")
    inlines = (MembershipDocumentInline,)

    def has_add_permission(self, request) -> bool:
        return False

    def has_change_permission(self, request, obj=None) -> bool:
        return False


@admin.register(MembershipSubscription)
class MembershipSubscriptionAdmin(admin.ModelAdmin):
    list_display = ("user", "plan", "starts_at", "ends_at", "expired_at")
    list_filter = ("plan",)
    search_fields = ("user__username",)

    def has_add_permission(self, request) -> bool:
        return False

    def has_change_permission(self, request, obj=None) -> bool:
        return False


@admin.register(Member)
class MemberAdmin(admin.ModelAdmin):
    """Read-only: members are registered and maintained through the audited API."""

    list_display = ("member_number", "first_name", "last_name", "category", "status", "created_at")
    list_filter = ("status", "category")
    search_fields = ("member_number", "digital_id", "first_name", "last_name", "email")

    def has_add_permission(self, request) -> bool:
        return False

    def has_change_permission(self, request, obj=None) -> bool:
        return False
