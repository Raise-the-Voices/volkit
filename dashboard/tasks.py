"""The tasks a volunteer can pick up: the list, one task, and a person's claim.

The list has two sources, and they are kept apart.

The task board holds the tasks a volunteer is given. This app reads them and
shows what they say; it never writes to the board, and it keeps no copy of
its own. A task from the board is read-only here: it has no claim, no
completion and no page of this app's, because those belong to the board.

This app's own list is for the rest: the extra, urgent task that the board
does not carry. An editor — the staff of this app — writes them; a volunteer
reads the list, claims one, and lets it go until it is done. A task that is
done stays done: it cannot be let go, and everyone sees who did it.

A task has a capacity: how many people can take it, 1 by default. With 1 it is held
by one volunteer at a time and the holder's name is shown to the others, so
nobody duplicates the work. With more, each person holds it with a claim of
their own and the others see only the counts, never names. A claim that has been
finished carries the time it was finished at: that is what the staff read.
"""

from django.conf import settings
from django.db import transaction
from django.db.models import Exists, OuterRef, Q
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.urls import path, reverse
from django.utils import timezone
from rest_framework import serializers
from rest_framework.exceptions import APIException, PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .board import board_down, board_tasks, item_id, parse_item
from .boardclaims import assigned_elsewhere, assignee_for, board_is_on
from .claimlimits import check_limit, state as claim_limit_state
from .edits import VersionedSerializer
from .event_steps import closed, is_offered, link_of, step_for
from .events import from_today
from .expiry import held_until, last_day, release_expired, restarted
from .inputs import storable
from . import milestones, points
from django.core.exceptions import ValidationError

from .models import (BoardClaim, PointsRule, CAPACITY_MAX, CAPACITY_MIN, MINUTES_MAX, MINUTES_MIN, POINTS_MAX, POINTS_MIN, TAG_MAX,
                     TAGS_MAX, Certificate, Task, TaskClaim, check_capacity, check_due_on)
from .security import IsEditor
from .session import name_for

LOCAL = "local"
BOARD = "board"


class Conflict(APIException):
    """The request is fine; the thing it asks for is already taken.

    A task is held by one person at a time, so a volunteer who asks for a task
    that is held is told so, and told who holds it."""

    status_code = 409
    default_detail = "This task is taken by another volunteer."
    default_code = "conflict"


# What the link of an event's step is called: the words the events card puts on
# the same link (events.js), which a test holds these to. The first two steps are
# share buttons there; here they are the event's own link.
STEP_LINK_LABELS = {4: "Support the speaker", 5: "Write in Ghost"}
STEP_LINK_LABEL = "Open the event"


def step_link(task):
    """The link an event's step offers, and what it is called: where the work of
    the step is done. Nothing for a task that is no step, or a step with no link
    to give. Read from the event each time and never stored, so it is never
    older than the event; https only, as every link a person follows is."""
    if not task.event_id:
        return None
    step = step_for(task)
    if not is_offered(task.event, step):
        return None
    url = link_of(task.event, step)
    if not url.startswith("https://"):
        return None
    return {"url": url, "label": STEP_LINK_LABELS.get(step["order"], STEP_LINK_LABEL)}


def open_to_all(task):
    """Whether the task is open to everyone: it has as many places as a task can
    have (`CAPACITY_MAX`), which is how an event's steps are made. Its count of
    places tells a volunteer nothing, so the page and the row leave it out."""
    return task.capacity >= CAPACITY_MAX


def not_offered(task):
    """Whether this is an event's step with no link to give: the events card
    leaves it out (`is_offered`), and so does the list, so the two agree."""
    if not task.event_id:
        return False
    step = step_for(task)
    return step is not None and not is_offered(task.event, step)


def not_past_for(user):
    """Every task but the steps of a past event (`closed`), and of those the ones this
    person took. In the query, so the years of past events and their claims are not read."""
    return (Q(event=None) | Q(event__starts_at__gte=from_today())
            | Exists(TaskClaim.objects.filter(task=OuterRef("pk"), user=user)))


def task_page(request, task):
    """Where this app's own page for the task is, in full.

    The link a volunteer opens the task on is this app's own page for it: it
    works wherever this app is answered, and it is the same link for everyone."""
    return request.build_absolute_uri(reverse("task-page", args=[task.id]))


def holder_of(claim, viewer):
    """Who holds a task, as the browser is told: their name, and whether it is
    the person reading.

    A name is never made up, and an email is never told to another volunteer: a
    holder with no name is the empty string, and the page says "another volunteer" instead."""
    if claim is None:
        return None
    return {"name": name_for(viewer, claim.user), "is_you": claim.user_id == viewer.id}


class CertificateField(serializers.SlugRelatedField):
    """A certificate, by its slug. The slug is looked up as it is sent, so one the
    database cannot even be asked about is refused here."""

    def to_internal_value(self, data):
        if not storable(data):
            self.fail("invalid")
        return super().to_internal_value(data)


class TaskSerializer(VersionedSerializer):
    """A task of this app's own, as it goes over the wire. The limits are the
    model's."""

    tags = serializers.ListField(
        child=serializers.CharField(max_length=TAG_MAX),
        max_length=TAGS_MAX,
        required=False,
    )
    minutes = serializers.IntegerField(min_value=MINUTES_MIN, max_value=MINUTES_MAX, required=False)
    capacity = serializers.IntegerField(min_value=CAPACITY_MIN, max_value=CAPACITY_MAX, required=False)
    points = serializers.IntegerField(min_value=POINTS_MIN, max_value=POINTS_MAX, required=False)
    good_first = serializers.BooleanField(required=False)
    due_on = serializers.DateField(
        error_messages={"required": "Choose a deadline.", "null": "Choose a deadline.",
                        "invalid": "Choose a deadline.", "blank": "Choose a deadline."})
    certificate = CertificateField(
        slug_field="slug", queryset=Certificate.objects.all(), allow_null=True, required=False)
    certificate_name = serializers.SerializerMethodField()
    id = serializers.SerializerMethodField()
    source = serializers.SerializerMethodField()
    claimed = serializers.SerializerMethodField()
    claimed_by = serializers.SerializerMethodField()
    completed = serializers.SerializerMethodField()
    completed_by = serializers.SerializerMethodField()
    taken = serializers.SerializerMethodField()
    done_count = serializers.SerializerMethodField()
    full = serializers.SerializerMethodField()
    overdue = serializers.SerializerMethodField()
    past_due = serializers.SerializerMethodField()
    page_url = serializers.SerializerMethodField()
    held_until = serializers.SerializerMethodField()
    last_day = serializers.SerializerMethodField()
    claim_limited = serializers.SerializerMethodField()
    step_link = serializers.SerializerMethodField()
    open_to_all = serializers.SerializerMethodField()

    class Meta:
        model = Task
        fields = ["id", "source", "title", "description", "team", "tags", "minutes", "capacity", "points",
                  "due_on", "overdue", "past_due", "certificate", "certificate_name", "url", "good_first", "order", "active", "claimed",
                  "claimed_by", "completed", "completed_by", "taken", "done_count", "full",
                  "page_url", "held_until", "last_day", "claim_limited", "step_link", "open_to_all", "version"]
        read_only_fields = ["id", "source", "certificate_name", "order", "active", "claimed", "claimed_by",
                            "completed", "completed_by", "taken", "done_count", "full", "overdue", "past_due", "page_url", "held_until", "last_day",
                            "claim_limited", "step_link", "open_to_all"]

    def validate_due_on(self, value):
        """A deadline is required and is not in the past: the model's own words."""
        try:
            check_due_on(self.instance, value)
        except ValidationError as error:
            raise serializers.ValidationError(error.messages)
        return value

    def validate_capacity(self, value):
        """The places cannot go below the people who hold the task: the model's own words."""
        try:
            check_capacity(self.instance, value)
        except ValidationError as error:
            raise serializers.ValidationError(error.messages)
        return value

    def get_id(self, task):
        """The id of the row, named for where it came from.

        The two sources are apart in their ids as well as in their rows, so a
        reader can never take one for the other."""
        return f"{LOCAL}:{task.id}"

    def get_source(self, task):
        """Where the task came from: this app's own list."""
        return LOCAL

    def get_certificate_name(self, task):
        """What the certificate is called, or nothing: the task counts toward none."""
        return task.certificate.name if task.certificate else ""

    def stand(self, task):
        """What this reader is told about the task's claims, worked out once a row:
        eight fields read it, and a group task may have hundreds of claims."""
        stands = self.context.setdefault("stands", {})
        if task.id not in stands:
            stands[task.id] = standing(task, self.context.get("holders", {}).get(task.id, []), self.viewer)
        return stands[task.id]

    def get_claimed(self, task):
        """Whether this person has taken this task on."""
        return self.stand(task)["claimed"]

    def get_claimed_by(self, task):
        """Who holds this task: a task of one place says who; a group task says
        only who the reader is, never the others. Nobody: it is free."""
        return self.stand(task)["claimed_by"]

    def get_completed(self, task):
        """Whether the task has been marked as done (a group task: by this reader)."""
        return self.stand(task)["completed"]

    def get_completed_by(self, task):
        """Who marked the task as done. Nobody: it is not done."""
        return self.stand(task)["completed_by"]

    def get_taken(self, task):
        """How many people hold the task."""
        return self.stand(task)["taken"]

    def get_done_count(self, task):
        """How many of those have finished it."""
        return self.stand(task)["done_count"]

    def get_overdue(self, task):
        """Past its day and not finished by this reader (a task of one place:
        not finished by anyone). The server's date decides, never the browser's."""
        return self.stand(task)["overdue"]

    def get_past_due(self, task):
        """Past its day, finished or not: what the row falls back to when a
        finish is taken back."""
        return past_due(task)

    def get_full(self, task):
        """Whether every place is taken and this reader holds none of them."""
        return self.stand(task)["full"]

    def runs_out(self, task):
        """The moment this reader's unfinished claim runs out, or nothing."""
        mine = next((c for c in self.context.get("holders", {}).get(task.id, [])
                     if self.viewer is not None and c.user_id == self.viewer.id
                     and not c.completed_at), None)
        if not mine:
            return None
        days = task.claim_days or self.context.get("claim_days") or PointsRule.current_claim_days()
        return held_until(mine.created_at, days)

    def get_held_until(self, task):
        """The day this reader's unfinished claim runs out, or nothing."""
        until = self.runs_out(task)
        return until.date().isoformat() if until else None

    def get_last_day(self, task):
        """Whether this reader's unfinished claim has less than a day left."""
        return last_day(self.runs_out(task))

    def get_claim_limited(self, task):
        """Whether taking this task counts toward the day's and the week's limit:
        an event's step does not (the claim view's own rule)."""
        return counts_toward_limit(task)

    def get_open_to_all(self, task):
        """True for a task with every place a task can have: no count is shown."""
        return open_to_all(task)

    def get_step_link(self, task):
        """Where an event's step is done (`url`, `label`), or nothing."""
        return step_link(task)

    def get_page_url(self, task):
        """Where the task's own page is."""
        request = self.context.get("request")
        return task_page(request, task) if request else ""

    @property
    def viewer(self):
        """The person reading. A task's holder is named beside them."""
        request = self.context.get("request")
        return request.user if request else None


class BoardTaskSerializer(serializers.Serializer):
    """A task from the board, as it goes over the wire.

    The board holds it, and this app only shows it: there is no page here. A
    volunteer's claim on it is `claim` (see boardclaims.py). The row says which board it came from and which
    project it is on, and it carries the board's own address, so the work is
    done where the task lives. It is a task or a user story, and its `kind`
    says which."""

    id = serializers.SerializerMethodField()
    source = serializers.SerializerMethodField()
    title = serializers.CharField()
    description = serializers.CharField()
    status = serializers.CharField()
    is_closed = serializers.BooleanField()
    finished_date = serializers.CharField()
    assignee = serializers.SerializerMethodField()
    tags = serializers.ListField(child=serializers.CharField())
    story_ref = serializers.IntegerField(allow_null=True)
    story_subject = serializers.CharField()
    kind = serializers.CharField()
    project_slug = serializers.CharField()
    project_name = serializers.CharField()
    modified_date = serializers.CharField()
    url = serializers.CharField()
    claim = serializers.SerializerMethodField()
    points = serializers.SerializerMethodField()
    not_listed = serializers.SerializerMethodField()
    assigned_elsewhere = serializers.SerializerMethodField()
    held_until = serializers.SerializerMethodField()
    last_day = serializers.SerializerMethodField()

    def runs_out(self, task):
        """The moment this reader's unfinished claim runs out. Nothing for an item the board no
        longer lists: such a claim is not let go."""
        held = self.context.get("board_claims", {}).get(item_id(task))
        viewer = self.context.get("viewer")
        if (held is None or viewer is None or held.user_id != viewer.id or held.done_at
                or task.get("not_listed")):
            return None
        return held_until(held.claimed_at, self.context["claim_days"])

    def get_held_until(self, task):
        """The day this reader's unfinished claim runs out, or nothing."""
        until = self.runs_out(task)
        return until.date().isoformat() if until else None

    def get_last_day(self, task):
        """Whether this reader's unfinished claim has less than a day left."""
        return last_day(self.runs_out(task))

    def get_assigned_elsewhere(self, task):
        """True when the board gives the item to somebody else: it cannot be claimed here.
        An item the reader holds is theirs, whatever name the board has for them."""
        viewer = self.context.get("viewer")
        held = self.context.get("board_claims", {}).get(item_id(task))
        if held is not None and viewer is not None and held.user_id == viewer.id:
            return False
        return viewer is not None and assigned_elsewhere(task, viewer)

    def get_assignee(self, task):
        """Who the board gives the item to: a name, never an address of somebody else."""
        return assignee_for(task, self.context.get("viewer"))

    def get_not_listed(self, task):
        """True for a row made from the viewer's own claim, because the board no
        longer lists the item as open (it may be closed). False for a listed row, and
        while the board cannot be read: what it lists is not known then."""
        return bool(task.get("not_listed")) and not self.context.get("board_down")

    def get_claim(self, task):
        """Who has taken this item here, or nothing: the claim's id, the holder's name,
        whether it is the reader, and whether they finished it. Read from the one list
        of claims the view made for every row, never one query per row."""
        held = self.context.get("board_claims", {}).get(item_id(task))
        viewer = self.context.get("viewer")
        if held is None:
            return None
        mine = viewer is not None and held.user_id == viewer.id
        # The id is only for the holder: it is what they press to finish or let go.
        return {"id": held.pk if mine else None, "holder": name_for(viewer, held.user), "mine": mine,
                "done": held.done_at is not None}

    def get_points(self, task):
        """What finishing it is worth: the rule's value, read once for the list."""
        return self.context.get("board_points")

    def get_id(self, task):
        """The id of the row, named for where it came from, then the project,
        then whether it is a task or a story, then the project's number for it.

        A task and a story are two counters on the board, so the kind is in the
        id. It is this app's own, never a link, and nothing addresses a task of
        this app's own with it: only the number after `local:` does."""
        return item_id(task)

    def get_source(self, task):
        """Where the task came from: the board."""
        return BOARD


def help_contact():
    """Who to ask for help, and where. Unset: there is nobody to ask."""
    name = settings.VOLKIT_HELP_NAME.strip()
    chat_url = settings.VOLKIT_TEAM_CHAT_URL.strip()
    if not name and not chat_url:
        return None
    return {"name": name, "chat_url": chat_url}


def board_url():
    """Where the board is: the address a volunteer picks another task from.

    The board owns the tasks, so the link points at it. Unset, or not on
    https, there is no link to give."""
    url = settings.VOLKIT_TASK_BOARD_URL.strip()
    return url if url.startswith("https://") else ""


def holders_of(tasks):
    """The claims on each of these tasks: the task's id and the list of claim
    rows, read in one query for the whole list."""
    rows = TaskClaim.objects.filter(task__in=tasks).select_related("user")
    held = {}
    for row in rows:
        held.setdefault(row.task_id, []).append(row)
    return held


def board_claims_of(rows, viewer=None):
    """The claims that matter to a list of board rows, in one query.

    Two kinds: the claims on the listed rows (by item id, anyone's), and the viewer's
    own unfinished claims, wherever their item is. Returns the claims by item id and
    the viewer's unfinished claims whose item is not in the list."""
    ids = [item_id(row) for row in rows]
    wanted = Q(item__in=ids)
    if viewer is not None:
        wanted |= Q(user=viewer, done_at__isnull=True)
    claims = list(BoardClaim.objects.filter(wanted).select_related("user")) if (ids or viewer) else []
    by_item = {c.item: c for c in claims if c.item in set(ids)}
    unlisted = [c for c in claims if viewer is not None and c.user_id == viewer.id
                and c.done_at is None and c.item not in by_item]
    return by_item, unlisted


def holds(claim, viewer):
    """Whether this claim on a board item is the viewer's own and not finished."""
    return claim is not None and claim.user_id == viewer.id and claim.done_at is None


def unlisted_row(claim):
    """A board row made from a claim, for an item the board no longer lists as open.

    Only what was kept (the item id and the title then) and what the id says (project,
    kind, number): nothing is read from the board. `not_listed` says it is not from the list."""
    parsed = parse_item(claim.item)
    if parsed is None:
        return None
    slug, kind, ref = parsed
    return {"ref": ref, "kind": kind, "project_slug": slug, "project_name": "", "title": claim.title,
            "description": "", "status": "", "is_closed": False, "finished_date": "", "assignee": {},
            "tags": [], "story_ref": None, "story_subject": "", "modified_date": "", "url": "",
            "not_listed": True}


def past_due(task):
    """Whether the task's day has gone, by the server's own date."""
    return task.due_on is not None and task.due_on < timezone.localdate()


def standing(task, claims, viewer):
    """What one reader is told about one task's claims.

    A task of one place is held by one person, and everybody is told who: the
    holder's name, and whether they finished. A task of several places tells
    the reader only about themselves, and everybody else only as counts, so no
    name is passed on. `completed` there means the reader's own finish; how
    many have finished is `done_count`."""
    mine = next((c for c in claims if viewer is not None and c.user_id == viewer.id), None)
    shown = (claims[0] if claims else None) if task.capacity == 1 else mine
    completed = bool(shown and shown.completed_at)
    return {
        "claimed": mine is not None,
        "claimed_by": holder_of(shown, viewer),
        "completed": completed,
        "completed_by": holder_of(shown, viewer) if completed else None,
        "taken": len(claims),
        "done_count": sum(1 for c in claims if c.completed_at),
        "full": len(claims) >= task.capacity and mine is None,
        "overdue": past_due(task) and not completed,
    }


def counts_toward_limit(task):
    """Whether a claim on this task is held to the claim limits. An event's steps
    are not: the one rule, read by the claim and by the row."""
    return not task.event_id


def task_context(request, task):
    """What the serializer needs to say a task's claims to this reader."""
    return {"request": request, "holders": holders_of([task])}


class TaskListView(APIView):
    """GET the tasks; POST a new one. A write is for the editors."""

    permission_classes = [IsAuthenticated]

    def get_permissions(self):
        if self.request.method == "POST":
            return [IsAuthenticated(), IsEditor()]
        return super().get_permissions()

    def get(self, request):
        rows = board_tasks()
        claim_days = release_expired([item_id(row) for row in rows])
        tasks = list(Task.objects.filter(not_past_for(request.user), active=True)
                     .select_related("certificate", "event"))
        holders = holders_of(tasks)
        # A past event's step stays only for the people who took it (`not_past_for`), and
        # so does a step with no link to give (Ghost unset, no fundraiser): the events
        # card leaves that one out, and a claim on it is never lost from sight.
        tasks = [t for t in tasks
                 if not not_offered(t)
                 or any(c.user_id == request.user.id for c in holders.get(t.id, []))]
        # What is next stays on top: the tasks the reader holds and has not
        # finished first (their own work is never behind the others'), then the
        # other open tasks, the done ones after, each part in the model's own
        # order. A task is done for the reader the way the row says: the holder's
        # finish, or their own for a group task; held is the reader's own claim.
        # This is the one place that decides the order; the browser keeps the
        # order it is given.
        stands = {t.id: standing(t, holders.get(t.id, []), request.user) for t in tasks}
        finished = {t.id: stands[t.id]["completed"] for t in tasks}
        held = {t.id: stands[t.id]["claimed"] and not finished[t.id] for t in tasks}
        # A person who has finished nothing yet is shown the tasks the editor marked
        # as a good first one before the other open tasks: where to begin is the
        # question they have. Anyone with a finished task gets the order as it was.
        waiting = [t for t in tasks if not held[t.id] and not finished[t.id]]
        if any(t.good_first for t in waiting) and points.total(request.user) == 0:
            waiting = [t for t in waiting if t.good_first] + [t for t in waiting if not t.good_first]
        tasks = ([t for t in tasks if held[t.id]]
                 + waiting
                 + [t for t in tasks if finished[t.id]])
        local = TaskSerializer(tasks, many=True, context={
            "request": request,
            "holders": holders,
            "stands": stands,
            "claim_days": claim_days,
        }).data
        # The board lists open items only. A claim of this viewer's whose item is no
        # longer listed (the holder closed it on the board) keeps a row, before the
        # listed ones (it waits for their press), so the finish can be proven; nobody else's claim ever does.
        on = board_is_on()
        claims, unlisted = board_claims_of(rows, request.user) if on else ({}, [])
        extra = [row for row in map(unlisted_row, unlisted) if row is not None]
        # The listed items the reader holds and has not finished come next, in the
        # board's order, then the rest as the board gave them.
        rows = ([r for r in rows if holds(claims.get(item_id(r)), request.user)]
                + [r for r in rows if not holds(claims.get(item_id(r)), request.user)])
        board = BoardTaskSerializer(extra + rows, many=True, context={
            "viewer": request.user,
            "board_claims": {**claims, **{c.item: c for c in unlisted}},
            "claim_days": claim_days,
            "board_down": board_down(),
            "board_points": PointsRule.current() if (rows or extra) else None,
        }).data
        return Response({
            # The two sources are kept apart, so a reader is never shown one
            # for the other: the board's tasks first, then this app's own.
            "board_tasks": board,
            "tasks": local,
            "can_edit": request.user.is_staff,
            # What a task can count toward: for the editor's form, and for nobody else.
            "certificates": ([{"slug": c.slug, "name": c.name}
                              for c in Certificate.objects.filter(active=True)]
                             if request.user.is_staff else []),
            "help": help_contact(),
            "board_url": board_url(),
            # Said before the press, so the limit is not a surprise: the same
            # count and the same sentence the claim's refusal gives.
            "claim_limit": claim_limit_state(request.user),
        })

    def post(self, request):
        serializer = TaskSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        task = serializer.save()
        return Response(TaskSerializer(task, context=task_context(request, task)).data, status=201)


class TaskDetailView(APIView):
    """GET one task; PUT or DELETE it. A write is for the editors. A task with
    claims is archived by DELETE, never deleted."""

    permission_classes = [IsAuthenticated]

    def get_permissions(self):
        if self.request.method in ("PUT", "PATCH", "DELETE"):
            return [IsAuthenticated(), IsEditor()]
        return super().get_permissions()

    def get(self, request, pk):
        task = get_object_or_404(Task, pk=pk)
        # An archived task is there only for someone who holds a claim on it.
        if not task.active and not TaskClaim.objects.filter(task=task, user=request.user).exists():
            raise Http404
        return Response(TaskSerializer(task, context=task_context(request, task)).data)

    def put(self, request, pk):
        with transaction.atomic():
            # The save writes the whole row, so the row is locked before it is read: an archive, a
            # delete or a claim of the same moment is seen here and never written over.
            task = get_object_or_404(Task.objects.select_for_update(), pk=pk)
            serializer = TaskSerializer(task, data=request.data)
            serializer.is_valid(raise_exception=True)
            task = serializer.save()
        return Response(TaskSerializer(task, context=task_context(request, task)).data)

    def delete(self, request, pk):
        """A task nobody took is deleted. A task with a claim, done or not, is
        archived instead: the claim is the record of the work, and the points
        and the certificate's progress are read from it. Archiving twice is the
        same as once."""
        with transaction.atomic():
            # The claim locks the same row, so nobody takes the task between the look and the delete.
            task = get_object_or_404(Task.objects.select_for_update(), pk=pk)
            if TaskClaim.objects.filter(task=task).exists():
                Task.objects.filter(pk=task.pk).update(active=False)
                return Response({"id": task.id, "archived": True})
            task.delete()
        return Response(status=204)


class TaskClaimView(APIView):
    """POST that this person took the task on; DELETE that they let it go.

    A task that is done cannot be let go: the answer is a conflict.

    A task holds as many people as its capacity says, one claim each; with the
    default capacity of 1 it is held by one person at a time. The limit is kept
    here, not by the database: the claim runs in a transaction that locks the
    task's row while it counts the claims, so two people who ask for the last
    place at the same moment are taken one after the other. A person who asks
    for a task that is full is told so, and the answer is a conflict."""

    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        release_expired()
        with transaction.atomic():
            # The lock is on the task: whoever asks next waits for this count.
            # (A database without row locks, SQLite, ignores it; Postgres,
            # where this app runs, holds it until the transaction ends.)
            task = get_object_or_404(Task.objects.select_for_update(), pk=pk, active=True)
            claims = list(TaskClaim.objects.filter(task=task).select_related("user"))
            mine = next((c for c in claims if c.user_id == request.user.id), None)
            if mine is not None:
                # The same claim asked for twice is the same claim.
                return Response({"id": task.id, "claimed": True, "taken": len(claims),
                                 "claimed_by": holder_of(mine, request.user)
                                 if task.capacity == 1 else None,
                                 "completed": bool(mine.completed_at)})
            if closed(task):
                raise Conflict({"detail": "This event is over; the task is closed.", "id": task.id,
                                "claimed": False})
            if len(claims) >= task.capacity:
                # Plain JSON, so the counts reach the page as numbers.
                return Response(full_answer(task, claims, request.user), status=409)
            if counts_toward_limit(task):
                check_limit(request.user)
            claim = TaskClaim.objects.create(user=request.user, task=task)
            milestones.claimed(request.user)
        return Response({"id": task.id, "claimed": True, "taken": len(claims) + 1,
                         "claimed_by": holder_of(claim, request.user)
                         if task.capacity == 1 else None,
                         "completed": False})

    def delete(self, request, pk):
        task = get_object_or_404(Task, pk=pk)
        with transaction.atomic():
            # Locked before it is looked at: a finish that lands at the same moment
            # is either seen here, or finds the claim gone. It is never erased.
            mine = locked_claim(task, request.user)
            if mine is None:
                if task.capacity == 1 and TaskClaim.objects.filter(task=task).exists():
                    raise PermissionDenied("This task is held by another volunteer.")
                # Nothing of theirs is held: there is nothing to let go of.
                return Response(status=204)
            if mine.completed_at:
                # A task that is done stays done: letting it go would erase the
                # completion and the certificate's credit, and free the place again.
                raise Conflict({
                    "detail": "This task is done; it stays done.",
                    "id": task.id,
                    "completed": True,
                })
            mine.delete()
        return Response(status=204)


def locked_claim(task, user):
    """This person's claim on the task, locked until the transaction ends, or
    nothing. Call inside a transaction, and decide only on what it returns."""
    return (TaskClaim.objects.select_for_update(of=("self",))
            .filter(task=task, user=user).select_related("user").first())


def full_answer(task, claims, viewer):
    """What a person is told when the task has no place left.

    A task of one place says who holds it, as it always has. A task of several
    places says only the counts: nobody's name is passed on."""
    answer = {"id": task.id, "claimed": False, "capacity": task.capacity,
              "taken": len(claims), "full": True}
    if task.capacity == 1:
        answer["detail"] = "This task is taken by another volunteer."
        answer["claimed_by"] = holder_of(claims[0], viewer)
    else:
        answer["detail"] = "This task is full."
    return answer


class TaskCompleteView(APIView):
    """POST that the holder of the task marked it as done; DELETE that they take it back.

    Only a holder can do either, and only for their own claim: each person who
    holds the task finishes it, or takes the finish back, for themselves.
    Undoing a done is not a release: the claim stays, and is open again, with time
    to finish it even when its days ran out while it was done."""

    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        task = get_object_or_404(Task, pk=pk, active=True)
        with transaction.atomic():
            mine = locked_claim(task, request.user)
            if mine is None:
                raise PermissionDenied("Claim the task before marking it done.")
            # The finish and its points are written together, so a done claim always has
            # them. The first time it was done is the time it was done, and the points
            # are the task's at that moment: a later edit of the task does not change them.
            if not mine.completed_at:
                mine.points = Task.objects.values_list("points", flat=True).get(pk=task.pk)
                mine.completed_at = timezone.now()
                mine.save(update_fields=["completed_at", "points"])
        return Response({"id": task.id, "completed": True,
                         "completed_by": holder_of(mine, request.user)})

    def delete(self, request, pk):
        """Take back a done that was marked by mistake. The claim stays."""
        task = get_object_or_404(Task, pk=pk)
        with transaction.atomic():
            mine = locked_claim(task, request.user)
            if mine is None:
                raise PermissionDenied("Only the person who holds the task can undo it.")
            if not task.active:
                # An archived task cannot be finished again, so the points would be gone for good.
                raise Conflict({"detail": "This task was taken off the board; it stays done.",
                                "id": task.id, "completed": True})
            if mine.completed_at:
                mine.completed_at = None
                mine.points = None
                mine.created_at = restarted(mine.created_at,
                                            task.claim_days or PointsRule.current_claim_days())
                mine.save(update_fields=["completed_at", "points", "created_at"])
        return Response(status=204)


urls = [
    path("tasks/", TaskListView.as_view()),
    path("tasks/<int:pk>/", TaskDetailView.as_view()),
    path("tasks/<int:pk>/claim/", TaskClaimView.as_view()),
    path("tasks/<int:pk>/complete/", TaskCompleteView.as_view()),
]
