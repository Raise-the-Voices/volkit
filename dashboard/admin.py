from django.contrib import admin

from .models import (App, Certificate, CertificateRequest, CompanyAsk,
                     CompanyAskDraft, DashLayout, Identity,
                     NavPlace, OnboardingState, PostShare, ShareablePost, Task,
                     TaskClaim)


@admin.register(App)
class AppAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "app_url", "api_url", "embed_url")


@admin.register(NavPlace)
class NavPlaceAdmin(admin.ModelAdmin):
    list_display = ("label", "url", "order")
    list_editable = ("order",)


@admin.register(Identity)
class IdentityAdmin(admin.ModelAdmin):
    """The provider's id for a person, so a staff member can find it.

    The provider's own id (`sub`) is the link back to the sign-in. It is read,
    not written: a hand-made one points at nothing."""
    list_display = ("user", "issuer", "sub")
    search_fields = ("user__email", "user__username", "sub")
    list_filter = ("issuer",)
    readonly_fields = ("issuer", "sub")


admin.site.register(DashLayout)


@admin.register(OnboardingState)
class OnboardingStateAdmin(admin.ModelAdmin):
    list_display = ("user", "updated_at")


@admin.register(Task)
class TaskAdmin(admin.ModelAdmin):
    list_display = ("title", "team", "certificate", "minutes", "capacity", "order", "active")
    list_editable = ("order", "active")
    list_filter = ("certificate",)
    search_fields = ("title", "description", "team")


@admin.register(TaskClaim)
class TaskClaimAdmin(admin.ModelAdmin):
    list_display = ("user", "task", "created_at", "completed_at")


@admin.register(ShareablePost)
class ShareablePostAdmin(admin.ModelAdmin):
    list_display = ("author", "summary", "active", "created_at")
    list_editable = ("active",)
    search_fields = ("author", "handle", "summary")


@admin.register(PostShare)
class PostShareAdmin(admin.ModelAdmin):
    list_display = ("user", "post", "created_at")


@admin.register(CompanyAsk)
class CompanyAskAdmin(admin.ModelAdmin):
    list_display = ("company", "active", "order", "facts_checked_on", "updated_at")
    list_editable = ("active", "order")
    search_fields = ("company", "quote")
    fields = ("company", "region", "reason", "facts", "facts_checked_on", "link",
              "quote", "active", "order")


@admin.register(CompanyAskDraft)
class CompanyAskDraftAdmin(admin.ModelAdmin):
    list_display = ("user", "ask", "updated_at")


@admin.register(Certificate)
class CertificateAdmin(admin.ModelAdmin):
    """A certificate and how many tasks it takes: the number is edited here."""
    list_display = ("name", "slug", "tasks_required", "active", "order")
    list_editable = ("tasks_required", "active", "order")
    prepopulated_fields = {"slug": ("name",)}


@admin.register(CertificateRequest)
class CertificateRequestAdmin(admin.ModelAdmin):
    """Who asked for which certificate. Issuing is done on /certificates/requests/."""
    list_display = ("user", "certificate", "requested_at", "issued_at", "issued_by")
    list_filter = ("certificate",)
    readonly_fields = ("requested_at",)
