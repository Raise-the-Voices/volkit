import csv

from django import forms
from django.contrib import admin, messages
from django.contrib.auth import get_user_model
from django.contrib.auth.admin import UserAdmin
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Exists, OuterRef
from django.forms import BaseModelFormSet
from django.http import HttpResponse
from django.urls import reverse
from django.utils import timezone
from django.utils.html import format_html

from . import event_steps
from .adminforms import ListField
from .forget import forget_in_history
from .models import (App, BoardClaim, Certificate, CertificateRequest, ClaimRule, CompanyAsk,
                     CompanyAskDraft, CompanyAskShare, DashLayout, DeletionRequest, Event, Identity,
                     NavPlace, OnboardingState, PointsRule, PostShare, ShareablePost, Task,
                     TaskClaim, VolunteerMilestone, check_due_on)


admin.site.site_header = "VolKit admin"
admin.site.site_title = "VolKit admin"
admin.site.index_title = "Edit what volunteers see"
admin.site.index_template = "dashboard/admin_index.html"


def csv_cell(value) -> str:
    """One cell of an export. A text that starts like a formula would run in a spreadsheet,
    so it is made plain with a leading apostrophe."""
    text = "" if value is None else str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


def export_csv(modeladmin, request, queryset, filename: str, header: list[str], row) -> HttpResponse:
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{filename}.csv"'
    writer = csv.writer(response)
    writer.writerow(header)
    for item in queryset:
        writer.writerow([csv_cell(cell) for cell in row(item)])
    return response


class KeptRecordMixin:
    """Says in plain words why a delete is refused.

    Finished work is kept, so a task someone took cannot be deleted, nor a person
    with finished work by anyone but a superuser. Django puts that down to a permission the account
    lacks, which sends a superuser looking for one. Here the records in the way
    are named as protected, with the reason and what to do instead above them."""

    kept_message = ""

    def kept_records(self, objs) -> list:
        """The records that keep these from being deleted; none: Django decides."""
        raise NotImplementedError

    def get_deleted_objects(self, objs, request):
        found = super().get_deleted_objects(objs, request)
        kept = self.kept_records(objs)
        if not kept:
            return found
        messages.warning(request, self.kept_message)
        to_delete, counts, _, _ = found
        # Protected refuses the delete itself, on the page and in the list's action.
        return to_delete, counts, set(), [str(record) for record in kept]


# A field that names a person is looked up by typing. Django's own select lists every
# account in the page, so it grows with each person who joins.
PERSON = ("user",)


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
    list_display = ("user", "issuer", "sub", "admin_by_setting")
    search_fields = ("user__email", "user__username", "sub")
    list_filter = ("issuer",)
    readonly_fields = ("issuer", "sub", "admin_by_setting")


@admin.register(DeletionRequest)
class DeletionRequestAdmin(TechnicalAdmin):
    """Who asked for their account to be deleted. Read only, for a superuser: the person asks
    and cancels on /me/data/, and a superuser carries it out on /people/deletions/."""

    list_display = ("user", "requested_at", "withdraw_claims")
    list_select_related = ("user",)


@admin.register(VolunteerMilestone)
class VolunteerMilestoneAdmin(TechnicalAdmin):
    """When a person first signed in and first took a task on. Written by the sign-in and the
    claim views only; read here."""

    list_display = ("user", "first_signed_in_at", "first_sign_in_estimated", "first_claimed_at")
    list_select_related = ("user",)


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


class DeadlineFilter(admin.SimpleListFilter):
    """Tasks by their deadline against today: the ones past their day are the
    ones the admin's home counts, and its link opens this filter."""

    title = "deadline"
    parameter_name = "deadline"

    def lookups(self, request, model_admin):
        return [("past", "Past its day"), ("coming", "Today or later"), ("none", "No deadline")]

    def queryset(self, request, queryset):
        today = timezone.localdate()
        if self.value() == "past":
            return queryset.filter(due_on__lt=today)
        if self.value() == "coming":
            return queryset.filter(due_on__gte=today)
        if self.value() == "none":
            return queryset.filter(due_on__isnull=True)
        return queryset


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
class TaskAdmin(KeptRecordMixin, admin.ModelAdmin):
    kept_message = ("A task that someone took is kept, so what they finished stays on record. "
                    "To take it off the board, archive it instead: untick Active, or use "
                    "\"Archive selected tasks\" in the list.")

    def kept_records(self, objs) -> list:
        return list(TaskClaim.objects.filter(task__in=objs).select_related("user", "task"))

    form = TaskForm

    def get_changelist_form(self, request, **kwargs):
        return super().get_changelist_form(request, form=TaskListForm, **kwargs)

    def get_changelist_formset(self, request, **kwargs):
        return super().get_changelist_formset(request, formset=TaskListFormSet, **kwargs)

    list_display = ("title", "team", "event", "certificate", "minutes", "capacity", "points", "due_on",
                    "good_first", "order", "active")
    list_editable = ("order", "active")
    list_filter = ("active", DeadlineFilter, "good_first", "certificate", "event")
    search_fields = ("title", "description", "team")
    list_select_related = ("certificate", "event")
    date_hierarchy = "due_on"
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
    list_select_related = ("user", "task")
    list_filter = (("completed_at", admin.EmptyFieldListFilter),)
    search_fields = ("user__email", "user__username", "task__title")
    autocomplete_fields = PERSON
    readonly_fields = ("points",)
    actions = ["export"]

    @admin.action(description="Download the selected as CSV")
    def export(self, request, queryset):
        return export_csv(
            self, request, queryset.select_related("user", "task"), "task-claims",
            ["Person", "Email", "Task", "Claimed", "Finished", "Points"],
            lambda c: [c.user.get_username(), c.user.email, c.task.title, c.created_at.date(),
                       c.completed_at.date() if c.completed_at else "", c.points])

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
        progress are read from it, so it is not deleted here, only with the
        person's account (PersonAdmin). An unfinished claim is only a hold on a task and can still be removed."""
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
class CompanyAskAdmin(KeptRecordMixin, admin.ModelAdmin):
    kept_message = ("A volunteer wrote their own words for this ask, or put it to the company, so it is "
                    "kept. To take it off the board, untick Active instead.")

    def kept_records(self, objs) -> list:
        # Counts, not names: who wrote words of their own is nobody else's business.
        drafts = CompanyAskDraft.objects.filter(ask__in=objs).count()
        shares = CompanyAskShare.objects.filter(ask__in=objs).count()
        return ([f"Volunteers' own words: {drafts}"] if drafts else []) + (
            [f"Times put to the company: {shares}"] if shares else [])

    form = CompanyAskForm
    list_display = ("company", "active", "order", "facts_checked_on", "updated_at")
    list_editable = ("active", "order")
    search_fields = ("company", "quote")
    fields = ("company", "x_handle", "bluesky_handle", "region", "reason", "facts", "facts_checked_on", "link",
              "quote", "active", "order")


@admin.register(CompanyAskDraft)
class CompanyAskDraftAdmin(TechnicalAdmin):
    """That a person has words of their own, and never the words."""

    list_display = ("user", "ask", "updated_at")
    exclude = ("text",)


@admin.register(CompanyAskShare)
class CompanyAskShareAdmin(TechnicalAdmin):
    list_display = ("user", "ask", "created_at")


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
    list_display = ("user", "certificate", "level", "requested_at", "state", "issue")
    list_select_related = ("user", "certificate", "issued_by")
    list_filter = ("certificate", ("issued_at", admin.EmptyFieldListFilter),
                   ("rejected_at", admin.EmptyFieldListFilter))
    search_fields = ("user__email", "user__username", "certificate__name")
    autocomplete_fields = (*PERSON, "issued_by", "rejected_by")
    readonly_fields = ("requested_at", "linkedtrust_claim_id")
    actions = ["export"]

    @admin.display(description="State")
    def state(self, obj):
        return "Issued" if obj.issued_at else "Rejected" if obj.rejected_at else "Waiting"

    @admin.display(description="Issue")
    def issue(self, obj):
        """Issuing is done on the staff page, which checks the link and publishes."""
        if obj.issued_at or obj.rejected_at:
            return ""
        return format_html('<a href="{}">Review and issue</a>', reverse("certificate-requests"))

    @admin.action(description="Download the selected as CSV")
    def export(self, request, queryset):
        return export_csv(
            self, request, queryset.select_related("user", "certificate"), "certificate-requests",
            ["Person", "Email", "Certificate", "Level", "Asked", "Issued"],
            lambda r: [r.user.get_username(), r.user.email, r.certificate.name, r.level,
                       r.requested_at.date(), r.issued_at.date() if r.issued_at else ""])


@admin.register(Event)
class EventAdmin(KeptRecordMixin, admin.ModelAdmin):
    kept_message = ("Someone took a step of this event, so it is kept with what they finished. "
                    "To take it off the board, untick Active instead.")

    def kept_records(self, objs) -> list:
        return list(TaskClaim.objects.filter(task__event__in=objs).select_related("user", "task"))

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
        # The admin's change view runs in one transaction, so the event and its
        # steps change together.
        super().save_model(request, obj, form, change)
        if "active" in form.changed_data:
            event_steps.sync_step_activity(obj)
        event_steps.follow_event(obj, "title" in form.changed_data, "starts_at" in form.changed_data)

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
    list_select_related = ("user",)
    list_filter = (("done_at", admin.EmptyFieldListFilter),)
    search_fields = ("item", "title", "user__email", "user__username")
    autocomplete_fields = PERSON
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


@admin.register(ClaimRule)
class ClaimRuleAdmin(admin.ModelAdmin):
    """How many tasks one person may take. Change only: there is one row."""

    list_display = ("__str__", "per_day", "per_week")

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def changelist_view(self, request, extra_context=None):
        ClaimRule.load()
        return super().changelist_view(request, extra_context)


@admin.register(PointsRule)
class PointsRuleAdmin(admin.ModelAdmin):
    """What a finished board task is worth. Change only: there is one row."""

    list_display = ("__str__", "board_task_points", "claim_days")

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def changelist_view(self, request, extra_context=None):
        PointsRule.load()
        return super().changelist_view(request, extra_context)


admin.site.unregister(get_user_model())


@admin.register(get_user_model())
class PersonAdmin(KeptRecordMixin, UserAdmin):
    """Django's own page for an account, with two things said in plain words:
    what happens to finished work when an account is deleted, and where a person is added.

    A person may ask to be deleted, so a superuser can delete an account that has
    finished work, and the work goes with it. This is the only way a finished claim is
    deleted: on its own it is refused, to a superuser too. Other staff who may delete
    accounts are told why this one is kept."""

    kept_message = ("This person has finished work on record, so the account is kept. "
                    "To close it, open the account and untick Active: they can no longer sign in, "
                    "and what they finished stays. If they asked to be deleted, a superuser can do it.")
    gone_message = ("This deletes finished work too, with its points. It cannot be undone, and a finished "
                    "task that is still active is free to take again. To close an account and keep the "
                    "work, untick Active on it instead.")

    def kept_records(self, objs) -> list:
        return [*TaskClaim.objects.filter(user__in=objs, completed_at__isnull=False).select_related("user", "task"),
                *BoardClaim.objects.filter(user__in=objs, done_at__isnull=False).select_related("user")]

    def awaiting_withdrawal(self, objs) -> list:
        """The deletion requests of these people that ask for their public LinkedTrust
        certificates to be withdrawn first, where some are still up."""
        public = CertificateRequest.objects.filter(user=OuterRef("user")).exclude(linkedtrust_claim_id="")
        return list(DeletionRequest.objects.filter(user__in=objs, withdraw_claims=True)
                    .filter(Exists(public)).select_related("user"))

    def get_deleted_objects(self, objs, request):
        """What a delete would remove, and what stops it. A person who asked for their public
        certificates to be withdrawn is stopped here too: only /people/deletions/ takes them
        down first, and this page would delete the account and leave them up."""
        to_delete, counts, lacking, protected = self.deleted_with_work(objs, request)
        held = self.awaiting_withdrawal(objs)
        if held:
            messages.warning(request, format_html(
                'These people asked for their public certificates on LinkedTrust to be withdrawn first, and only '
                '<a href="{}">Account deletions</a> does that. Nothing is deleted here.', reverse("deletions")))
            protected = [*protected, *("A deletion request: their public certificates are to be withdrawn first"
                                       for _ in held)]
        return to_delete, counts, lacking, protected

    def deleted_with_work(self, objs, request):
        if not request.user.is_superuser or not self.kept_records(objs):
            return super().get_deleted_objects(objs, request)
        # Past the mixin, which would protect the finished claims.
        to_delete, counts, lacking, protected = UserAdmin.get_deleted_objects(self, objs, request)
        if "post" not in request.POST:  # the question, not the answer to it
            messages.warning(request, self.gone_message)
        # The claims' own admins refuse a finished one to everyone. Here the claims are
        # these people's, and they go with the account; any other refusal stands.
        lacking = lacking - {TaskClaim._meta.verbose_name, BoardClaim._meta.verbose_name}
        return to_delete, counts, lacking, protected

    # Django writes "deleted <username>" in the history before it calls either of these.
    @transaction.atomic
    def delete_model(self, request, obj):
        forget_in_history(get_user_model().objects.filter(pk=obj.pk))
        super().delete_model(request, obj)

    @transaction.atomic
    def delete_queryset(self, request, queryset):
        forget_in_history(queryset)
        super().delete_queryset(request, queryset)

    def add_view(self, request, form_url="", extra_context=None):
        if request.method == "GET":
            messages.info(request, format_html(
                'To add a person, use <a href="{}">Add people</a>: one email, no password, and they '
                "sign in with LinkedTrust. This page asks for a password and no email, so it does not do that.",
                reverse("people")))
        return super().add_view(request, form_url, extra_context)
