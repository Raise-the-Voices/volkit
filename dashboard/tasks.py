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

A task is held by one volunteer at a time, so two people do not work on the same
task. The holder's name is shown to the others, so nobody duplicates the work.
A claim that has been finished carries the time it was finished at: that is what
the staff read.
"""

from django.conf import settings
from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404
from django.urls import path, reverse
from django.utils import timezone
from rest_framework import serializers
from rest_framework.exceptions import APIException, PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .board import board_tasks
from .models import (MINUTES_MAX, MINUTES_MIN, TAG_MAX, TAGS_MAX, Certificate, Task,
                     TaskClaim)
from .security import IsEditor
from .session import name_of

LOCAL = "local"
BOARD = "board"


class Conflict(APIException):
    """The request is fine; the thing it asks for is already taken.

    A task is held by one person at a time, so a volunteer who asks for a task
    that is held is told so, and told who holds it."""

    status_code = 409
    default_detail = "This task is taken by another volunteer."
    default_code = "conflict"


def task_page(request, task):
    """Where this app's own page for the task is, in full.

    The link a volunteer opens the task on is this app's own page for it: it
    works wherever this app is answered, and it is the same link for everyone."""
    return request.build_absolute_uri(reverse("task-page", args=[task.id]))


def holder_of(claim, viewer):
    """Who holds a task, as the browser is told: their name, and whether it is
    the person reading.

    A name is never made up: a holder with no name at all is the empty string,
    and the page says "another volunteer" instead."""
    if claim is None:
        return None
    return {"name": name_of(claim.user), "is_you": claim.user_id == viewer.id}


class TaskSerializer(serializers.ModelSerializer):
    """A task of this app's own, as it goes over the wire. The limits are the
    model's."""

    tags = serializers.ListField(
        child=serializers.CharField(max_length=TAG_MAX),
        max_length=TAGS_MAX,
        required=False,
    )
    minutes = serializers.IntegerField(min_value=MINUTES_MIN, max_value=MINUTES_MAX,
                                       required=False, allow_null=True)
    certificate = serializers.SlugRelatedField(
        slug_field="slug", queryset=Certificate.objects.all(), allow_null=True, required=False)
    certificate_name = serializers.SerializerMethodField()
    id = serializers.SerializerMethodField()
    source = serializers.SerializerMethodField()
    claimed = serializers.SerializerMethodField()
    claimed_by = serializers.SerializerMethodField()
    completed = serializers.SerializerMethodField()
    completed_by = serializers.SerializerMethodField()
    page_url = serializers.SerializerMethodField()

    class Meta:
        model = Task
        fields = ["id", "source", "title", "description", "team", "tags", "minutes",
                  "certificate", "certificate_name", "url", "order", "active", "claimed",
                  "claimed_by", "completed", "completed_by", "page_url"]
        read_only_fields = ["id", "source", "certificate_name", "order", "active", "claimed", "claimed_by",
                            "completed", "completed_by", "page_url"]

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

    def get_claimed(self, task):
        """Whether this person has taken this task on."""
        return task.id in self.context.get("claimed", ())

    def get_claimed_by(self, task):
        """Who holds this task. Nobody: it is free."""
        return holder_of(self.context.get("holders", {}).get(task.id), self.viewer)

    def get_completed(self, task):
        """Whether the task has been marked as done."""
        claim = self.context.get("holders", {}).get(task.id)
        return bool(claim and claim.completed_at)

    def get_completed_by(self, task):
        """Who marked the task as done. Nobody: it is not done."""
        claim = self.context.get("holders", {}).get(task.id)
        if claim is None or not claim.completed_at:
            return None
        return holder_of(claim, self.viewer)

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

    The board holds it, and this app only shows it: there is no page here, no
    claim and no completion. The row says which board it came from and which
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
    assignee = serializers.DictField()
    tags = serializers.ListField(child=serializers.CharField())
    story_ref = serializers.IntegerField(allow_null=True)
    story_subject = serializers.CharField()
    kind = serializers.CharField()
    project_slug = serializers.CharField()
    project_name = serializers.CharField()
    modified_date = serializers.CharField()
    url = serializers.CharField()

    def get_id(self, task):
        """The id of the row, named for where it came from, then the project,
        then whether it is a task or a story, then the project's number for it.

        A task and a story are two counters on the board, so the kind is in the
        id. It is this app's own, never a link, and nothing addresses a task of
        this app's own with it: only the number after `local:` does."""
        return (f"{BOARD}:{task.get('project_slug') or ''}:"
                f"{task.get('kind')}:{task.get('ref')}")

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


def claimed_ids(user, tasks):
    """The ids of the tasks this person has taken on."""
    return set(TaskClaim.objects.filter(user=user, task__in=tasks).values_list("task_id", flat=True))


def holders_of(tasks):
    """Who holds each of these tasks: the task's id and its claim row.

    A task is held by one person at a time, so there is one claim row for each
    task that is held. They are read in one query for the whole list."""
    rows = TaskClaim.objects.filter(task__in=tasks).select_related("user")
    return {row.task_id: row for row in rows}


def is_done(claim):
    """Whether this claim row says its task was marked as done."""
    return bool(claim and claim.completed_at)


class TaskListView(APIView):
    """GET the tasks; POST a new one. A write is for the editors."""

    permission_classes = [IsAuthenticated]

    def get_permissions(self):
        if self.request.method == "POST":
            return [IsAuthenticated(), IsEditor()]
        return super().get_permissions()

    def get(self, request):
        tasks = list(Task.objects.filter(active=True).select_related("certificate"))
        holders = holders_of(tasks)
        # What is next stays on top: the open tasks first, the done ones after,
        # each part in the model's own order. This is the one place that
        # decides the order; the browser keeps the order it is given.
        tasks = ([t for t in tasks if not is_done(holders.get(t.id))]
                 + [t for t in tasks if is_done(holders.get(t.id))])
        local = TaskSerializer(tasks, many=True, context={
            "request": request,
            "claimed": claimed_ids(request.user, tasks),
            "holders": holders,
        }).data
        board = BoardTaskSerializer(board_tasks(), many=True).data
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
        })

    def post(self, request):
        serializer = TaskSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(TaskSerializer(serializer.save()).data, status=201)


class TaskDetailView(APIView):
    """GET one task; PUT or DELETE it. A write is for the editors."""

    permission_classes = [IsAuthenticated]

    def get_permissions(self):
        if self.request.method in ("PUT", "PATCH", "DELETE"):
            return [IsAuthenticated(), IsEditor()]
        return super().get_permissions()

    def get(self, request, pk):
        task = get_object_or_404(Task, pk=pk)
        return Response(TaskSerializer(task, context={
            "request": request,
            "claimed": claimed_ids(request.user, [task]),
            "holders": holders_of([task]),
        }).data)

    def put(self, request, pk):
        task = get_object_or_404(Task, pk=pk)
        serializer = TaskSerializer(task, data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(TaskSerializer(serializer.save()).data)

    def delete(self, request, pk):
        get_object_or_404(Task, pk=pk).delete()
        return Response(status=204)


class TaskClaimView(APIView):
    """POST that this person took the task on; DELETE that they let it go.

    A task that is done cannot be let go: the answer is a conflict.

    A task is held by one person at a time. Another volunteer who asks for a
    task that is held is told who holds it, and the answer is a conflict."""

    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        task = get_object_or_404(Task, pk=pk, active=True)
        held = TaskClaim.objects.filter(task=task).select_related("user").first()
        if held is not None:
            if held.user_id == request.user.id:
                # The same claim asked for twice is the same claim.
                return Response({"id": task.id, "claimed": True,
                                 "claimed_by": holder_of(held, request.user),
                                 "completed": bool(held.completed_at)})
            raise Conflict({
                "detail": "This task is taken by another volunteer.",
                "id": task.id,
                "claimed": False,
                "claimed_by": holder_of(held, request.user),
            })
        try:
            with transaction.atomic():
                claim = TaskClaim.objects.create(user=request.user, task=task)
        except IntegrityError:
            # Two volunteers asked for the same task at the same time. The one
            # that lost is told who holds it now.
            held = TaskClaim.objects.filter(task=task).select_related("user").first()
            raise Conflict({
                "detail": "This task is taken by another volunteer.",
                "id": task.id,
                "claimed": False,
                "claimed_by": holder_of(held, request.user),
            })
        return Response({"id": task.id, "claimed": True,
                         "claimed_by": holder_of(claim, request.user),
                         "completed": False})

    def delete(self, request, pk):
        task = get_object_or_404(Task, pk=pk)
        held = TaskClaim.objects.filter(task=task).select_related("user").first()
        if held is None:
            # Nothing is held: there is nothing to let go of.
            return Response(status=204)
        if held.user_id != request.user.id:
            raise PermissionDenied("This task is held by another volunteer.")
        if held.completed_at:
            # A task that is done stays done: letting it go would erase the
            # completion and the certificate's credit, and free the task again.
            raise Conflict({
                "detail": "This task is done; it stays done.",
                "id": task.id,
                "completed": True,
            })
        held.delete()
        return Response(status=204)


class TaskCompleteView(APIView):
    """POST that the holder of the task marked it as done; DELETE that they take it back.

    Only the holder can do either: the task is theirs until they let it go.
    Undoing a done is not a release: the task stays held by the same person,
    and is open again."""

    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        task = get_object_or_404(Task, pk=pk, active=True)
        held = TaskClaim.objects.filter(task=task).select_related("user").first()
        if held is None or held.user_id != request.user.id:
            raise PermissionDenied("Claim the task before marking it done.")
        if not held.completed_at:
            # The first time it was done is the time it was done.
            held.completed_at = timezone.now()
            held.save(update_fields=["completed_at"])
        return Response({"id": task.id, "completed": True,
                         "completed_by": holder_of(held, request.user)})

    def delete(self, request, pk):
        """Take back a done that was marked by mistake. The claim stays."""
        task = get_object_or_404(Task, pk=pk)
        held = TaskClaim.objects.filter(task=task).first()
        if held is None or held.user_id != request.user.id:
            raise PermissionDenied("Only the person who holds the task can undo it.")
        if held.completed_at:
            held.completed_at = None
            held.save(update_fields=["completed_at"])
        return Response(status=204)


urls = [
    path("tasks/", TaskListView.as_view()),
    path("tasks/<int:pk>/", TaskDetailView.as_view()),
    path("tasks/<int:pk>/claim/", TaskClaimView.as_view()),
    path("tasks/<int:pk>/complete/", TaskCompleteView.as_view()),
]
