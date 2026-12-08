"""The tasks a volunteer can pick up: the list, one task, and a person's claim.

The tasks are this app's own list of what a volunteer can do next, not another
system's tasks. An editor — the staff of this app — writes them; a volunteer
reads the list, claims one, and lets it go. A claim is one person's: nobody
else sees it, and it is nobody else's to take away.
"""

from django.conf import settings
from django.shortcuts import get_object_or_404
from django.urls import path
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import (MINUTES_MAX, MINUTES_MIN, TAG_MAX, TAGS_MAX, Task,
                     TaskClaim)
from .security import IsEditor


class TaskSerializer(serializers.ModelSerializer):
    """A task, as it goes over the wire. The limits are the model's."""

    tags = serializers.ListField(
        child=serializers.CharField(max_length=TAG_MAX),
        max_length=TAGS_MAX,
        required=False,
    )
    minutes = serializers.IntegerField(min_value=MINUTES_MIN, max_value=MINUTES_MAX)
    claimed = serializers.SerializerMethodField()

    class Meta:
        model = Task
        fields = ["id", "title", "description", "team", "tags", "minutes",
                  "counts_toward_certificate", "url", "order", "active", "claimed"]
        read_only_fields = ["id", "order", "active", "claimed"]

    def get_claimed(self, task):
        """Whether this person has taken this task on."""
        return task.id in self.context.get("claimed", ())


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


class TaskListView(APIView):
    """GET the tasks; POST a new one. A write is for the editors."""

    permission_classes = [IsAuthenticated]

    def get_permissions(self):
        if self.request.method == "POST":
            return [IsAuthenticated(), IsEditor()]
        return super().get_permissions()

    def get(self, request):
        tasks = list(Task.objects.filter(active=True))
        return Response({
            "tasks": TaskSerializer(tasks, many=True,
                                    context={"claimed": claimed_ids(request.user, tasks)}).data,
            "can_edit": request.user.is_staff,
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
        return Response(TaskSerializer(task, context={"claimed": claimed_ids(request.user, [task])}).data)

    def put(self, request, pk):
        task = get_object_or_404(Task, pk=pk)
        serializer = TaskSerializer(task, data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(TaskSerializer(serializer.save()).data)

    def delete(self, request, pk):
        get_object_or_404(Task, pk=pk).delete()
        return Response(status=204)


class TaskClaimView(APIView):
    """POST that this person took the task on; DELETE that they let it go."""

    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        task = get_object_or_404(Task, pk=pk)
        TaskClaim.objects.get_or_create(user=request.user, task=task)
        return Response({"id": task.id, "claimed": True})

    def delete(self, request, pk):
        task = get_object_or_404(Task, pk=pk)
        TaskClaim.objects.filter(user=request.user, task=task).delete()
        return Response(status=204)


urls = [
    path("tasks/", TaskListView.as_view()),
    path("tasks/<int:pk>/", TaskDetailView.as_view()),
    path("tasks/<int:pk>/claim/", TaskClaimView.as_view()),
]
