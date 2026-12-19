from django import forms
from django.contrib import admin
from django.core.exceptions import ValidationError
from django.forms import BaseModelFormSet

from . import event_steps
from .models import (App, Certificate, CertificateRequest, CompanyAsk,
                     CompanyAskDraft, DashLayout, Event, Identity,
                     NavPlace, OnboardingState, PostShare, ShareablePost, Task,
                     TaskClaim, check_due_on)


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


class TaskForm(forms.ModelForm):
    """The task's form in the admin: a deadline is required, as in the page's
    form and the API. The column allows no date so that tasks written before
    deadlines stay valid; one of those asks for a date when it is saved."""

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


class TaskListForm(forms.ModelForm):
    """One row of the task list, edited in place. The list shows no event, so
    Django would skip the (event, order) rule for it; the event is kept in the
    check, and a place another step of the event holds is a form error."""

    def _get_validation_exclusions(self):
        return super()._get_validation_exclusions() - {"event"}


class TaskListFormSet(BaseModelFormSet):
    """The rows of the task list. Two rows given the same place in one event
    pass the check against the database one by one, so they are compared here."""

    def clean(self):
        super().clean()
        seen = set()
        for form in self.forms:
            if not form.is_valid() or not form.has_changed():
                continue
            event_id, order = form.instance.event_id, form.cleaned_data.get("order")
            if event_id is None:
                continue
            if (event_id, order) in seen:
                raise ValidationError("Two steps of one event cannot take the same place.")
            seen.add((event_id, order))


@admin.register(Task)
class TaskAdmin(admin.ModelAdmin):
    form = TaskForm

    def get_changelist_form(self, request, **kwargs):
        return super().get_changelist_form(request, form=TaskListForm, **kwargs)

    def get_changelist_formset(self, request, **kwargs):
        return super().get_changelist_formset(request, formset=TaskListFormSet, **kwargs)

    list_display = ("title", "team", "event", "certificate", "minutes", "capacity", "due_on", "order", "active")
    list_editable = ("order", "active")
    list_filter = ("certificate", "event")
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


@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
    list_display = ("title", "starts_at", "speaker", "active")
    list_editable = ("active",)
    list_filter = ("active",)
    search_fields = ("title", "speaker")
    actions = ["create_steps"]

    @admin.action(description="Create the four steps")
    def create_steps(self, request, queryset):
        made = sum(event_steps.create_event_steps(event)[1] for event in queryset)
        self.message_user(request, f"{made} steps made.")

    def save_model(self, request, obj, form, change):
        # The admin's change view runs in one transaction, so the event and its
        # steps change together.
        super().save_model(request, obj, form, change)
        event_steps.sync_step_activity(obj)
        event_steps.refresh_step_titles(obj)

    def delete_model(self, request, obj):
        event_steps.deactivate_steps(obj)
        super().delete_model(request, obj)

    def delete_queryset(self, request, queryset):
        for event in queryset:
            event_steps.deactivate_steps(event)
        super().delete_queryset(request, queryset)
