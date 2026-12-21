from django import forms
from django.contrib import admin
from django.core.exceptions import ValidationError

from . import event_steps
from .adminforms import ListField
from .models import (App, BoardClaim, Certificate, CertificateRequest, CompanyAsk,
                     CompanyAskDraft, DashLayout, Event, Identity,
                     NavPlace, OnboardingState, PointsRule, PostShare, ShareablePost, Task,
                     TaskClaim, check_due_on)


admin.site.site_header = "VolKit admin"
admin.site.site_title = "VolKit admin"
admin.site.index_title = "Edit what volunteers see"


class VolunteerRecordAdmin(admin.ModelAdmin):
    """A table the volunteers' own doing writes: a claim, a share, a draft, a tick.

    Nobody makes one by hand here, since a row made in the admin would point a
    person at work they never did. Staff may still read and, where the model
    says so, correct one."""

    def has_add_permission(self, request):
        return False


class TechnicalAdmin(VolunteerRecordAdmin):
    """A table only the developer has a reason to open: it is read-only and is
    left off the index for everyone but a superuser."""

    def has_module_permission(self, request):
        return request.user.is_superuser

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(App)
class AppAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "app_url", "api_url", "embed_url")


@admin.register(NavPlace)
class NavPlaceAdmin(admin.ModelAdmin):
    list_display = ("label", "url", "order")
    list_editable = ("order",)


@admin.register(Identity)
class IdentityAdmin(TechnicalAdmin):
    """The provider's id for a person, so a staff member can find it.

    The provider's own id (`sub`) is the link back to the sign-in. It is read,
    not written: a hand-made one points at nothing."""
    list_display = ("user", "issuer", "sub")
    search_fields = ("user__email", "user__username", "sub")
    list_filter = ("issuer",)
    readonly_fields = ("issuer", "sub")


@admin.register(DashLayout)
class DashLayoutAdmin(TechnicalAdmin):
    list_display = ("user", "dashboard")


@admin.register(OnboardingState)
class OnboardingStateAdmin(TechnicalAdmin):
    list_display = ("user", "updated_at")


class TaskForm(forms.ModelForm):
    """The task's form in the admin: a deadline is required, as in the page's
    form and the API. The column allows no date so that tasks written before
    deadlines stay valid; one of those asks for a date when it is saved."""

    tags = ListField(separator=",", rows=2, help_text="Short labels, separated by commas: what kind of work it is.")

    class Meta:
        model = Task
        fields = "__all__"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["due_on"].required = True
        self.fields["due_on"].error_messages["required"] = "Choose a deadline."

    def clean_due_on(self):
        due_on = self.cleaned_data.get("due_on")
        try:
            check_due_on(self.instance, due_on)
        except ValidationError as error:
            raise ValidationError(error.messages)
        return due_on


@admin.register(Task)
class TaskAdmin(admin.ModelAdmin):
    form = TaskForm
    list_display = ("title", "team", "event", "certificate", "minutes", "capacity", "points", "due_on", "order", "active")
    list_editable = ("order", "active")
    list_filter = ("certificate", "event")
    search_fields = ("title", "description", "team")
    actions = ["archive"]

    @admin.action(description="Archive selected tasks")
    def archive(self, request, queryset):
        """Take tasks off the board without losing who finished them. A task
        with a claim cannot be deleted, so this is how it is retired."""
        archived = queryset.filter(active=True).update(active=False)
        self.message_user(request, f"{archived} task{'' if archived == 1 else 's'} archived.")


@admin.register(TaskClaim)
class TaskClaimAdmin(VolunteerRecordAdmin):
    list_display = ("user", "task", "created_at", "completed_at", "points")
    readonly_fields = ("points",)

    def save_model(self, request, obj, form, change):
        """The points follow the finish: a claim marked done here is credited what its
        task is worth now, one marked not done holds none. A finish that was already
        there keeps the points it was credited with."""
        if obj.completed_at is None:
            obj.points = None
        elif obj.points is None:
            obj.points = obj.task.points
        super().save_model(request, obj, form, change)

    def has_delete_permission(self, request, obj=None):
        """A finished claim is the record of the work: points and certificate
        progress are read from it, so it is not deleted here. An unfinished
        claim is only a hold on a task and can still be removed."""
        if obj is not None and obj.completed_at is not None:
            return False
        return super().has_delete_permission(request, obj)


class ShareablePostForm(forms.ModelForm):
    facts = ListField(separator="\n", help_text="One fact on each line.")

    class Meta:
        model = ShareablePost
        fields = "__all__"


@admin.register(ShareablePost)
class ShareablePostAdmin(admin.ModelAdmin):
    form = ShareablePostForm
    list_display = ("author", "summary", "active", "created_at")
    list_editable = ("active",)
    search_fields = ("author", "handle", "summary")


@admin.register(PostShare)
class PostShareAdmin(TechnicalAdmin):
    list_display = ("user", "post", "created_at")


class CompanyAskForm(forms.ModelForm):
    facts = ListField(separator="\n", help_text="One fact on each line.")

    class Meta:
        model = CompanyAsk
        fields = "__all__"


@admin.register(CompanyAsk)
class CompanyAskAdmin(admin.ModelAdmin):
    form = CompanyAskForm
    list_display = ("company", "active", "order", "facts_checked_on", "updated_at")
    list_editable = ("active", "order")
    search_fields = ("company", "quote")
    fields = ("company", "region", "reason", "facts", "facts_checked_on", "link",
              "quote", "active", "order")


@admin.register(CompanyAskDraft)
class CompanyAskDraftAdmin(TechnicalAdmin):
    list_display = ("user", "ask", "updated_at")


@admin.register(Certificate)
class CertificateAdmin(admin.ModelAdmin):
    """A certificate, how many tasks it takes, or the points each of its levels takes.

    With Silver, Gold and Platinum set, the tasks it takes are not used."""
    list_display = ("name", "slug", "tasks_required", "silver_points", "gold_points", "platinum_points",
                    "active", "order")
    list_editable = ("tasks_required", "active", "order")
    prepopulated_fields = {"slug": ("name",)}


@admin.register(CertificateRequest)
class CertificateRequestAdmin(VolunteerRecordAdmin):
    """Who asked for which certificate. Issuing is done on /certificates/requests/."""
    list_display = ("user", "certificate", "requested_at", "issued_at", "issued_by")
    list_filter = ("certificate",)
    readonly_fields = ("requested_at", "linkedtrust_claim_id")


@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
    list_display = ("title", "starts_at", "speaker", "active")
    list_editable = ("active",)
    list_filter = ("active",)
    search_fields = ("title", "speaker")
    actions = ["create_steps"]

    @admin.action(description="Create the five steps")
    def create_steps(self, request, queryset):
        made = sum(event_steps.create_event_steps(event)[1] for event in queryset)
        self.message_user(request, f"{made} steps made.")

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        event_steps.sync_step_activity(obj)

    def delete_model(self, request, obj):
        event_steps.deactivate_steps(obj)
        super().delete_model(request, obj)

    def delete_queryset(self, request, queryset):
        for event in queryset:
            event_steps.deactivate_steps(event)
        super().delete_queryset(request, queryset)


@admin.register(BoardClaim)
class BoardClaimAdmin(VolunteerRecordAdmin):
    list_display = ("user", "item", "title", "claimed_at", "done_at", "points")
    search_fields = ("item", "title", "user__email", "user__username")
    readonly_fields = ("points",)

    def save_model(self, request, obj, form, change):
        """The points follow the finish: one marked done here is credited what the rule
        says now, one marked not done holds none. A finish already there keeps its points."""
        if obj.done_at is None:
            obj.points = None
        elif obj.points is None:
            obj.points = PointsRule.load().board_task_points
        super().save_model(request, obj, form, change)

    def has_delete_permission(self, request, obj=None):
        """A finished claim is the record of the work, as for a task's claim."""
        if obj is not None and obj.done_at is not None:
            return False
        return super().has_delete_permission(request, obj)


@admin.register(PointsRule)
class PointsRuleAdmin(admin.ModelAdmin):
    """What a finished board task is worth. Change only: there is one row."""

    list_display = ("__str__", "board_task_points")

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def changelist_view(self, request, extra_context=None):
        PointsRule.load()
        return super().changelist_view(request, extra_context)
