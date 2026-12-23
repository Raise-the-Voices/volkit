"""The events a volunteer can come to: the list, and the editor's changes.

An event is this app's own record: what it is, when it starts, who speaks, and
where to read more. The speaker's fundraiser is a link, shown beside the event
and never collected here. Nobody who comes is recorded.

The list is the events of today and after, soonest first. An event stays through
its own day; one from an earlier day, or switched off, is not in it. A volunteer reads; an editor — the staff
of this app — adds, changes and takes away."""

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.urls import path
from django.utils import timezone
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from . import event_steps
from .models import Event, Task, TaskClaim
from .security import IsEditor

# How many events the list holds: twenty unless the card asks for fewer, and
# never more. The card shows five and opens the rest on request.
DEFAULT_LIMIT = 20
MAX_LIMIT = 20

# What an editor reads when the start is already past. The form's rule
# (static/events/schema.mjs) says the same words.
PAST_START = "Pick a start in the future. Past events are not shown on the card."


def limit_of(request):
    """How many events to give: what was asked for, held to the limits."""
    try:
        return max(1, min(int(request.GET.get("limit", DEFAULT_LIMIT)), MAX_LIMIT))
    except ValueError:
        return DEFAULT_LIMIT


def from_today():
    """The start of today, by the server's date: an event stays on the list for
    the whole of its day, and leaves it the day after."""
    return timezone.localtime().replace(hour=0, minute=0, second=0, microsecond=0)


def upcoming(limit):
    """The events of today and after, soonest first."""
    return list(Event.objects.filter(active=True, starts_at__gte=from_today())[:limit])


class EventSerializer(serializers.ModelSerializer):
    """An event, as it goes over the wire. The limits and the https rule are the
    model's."""

    class Meta:
        model = Event
        fields = ["id", "title", "starts_at", "url", "speaker", "place", "fundraiser_url", "active"]
        read_only_fields = ["id", "active"]

    def validate_starts_at(self, value):
        """A new event, or a changed start, is not in the past: the card shows
        only events to come, so such an event would vanish from it. A start left
        as it is stays allowed, so an old row can still be saved."""
        unchanged = self.instance is not None and value == self.instance.starts_at
        if value < timezone.now() and not unchanged:
            raise serializers.ValidationError(PAST_START)
        return value


def step_data(event, task, done):
    """One step as the card reads it: what it is, when it is due, whether this
    person has finished it, and the link it offers. The link is read from the
    event, so it is never older than the event."""
    step = event_steps.step_for(task)
    return {
        "id": task.id,
        "title": task.title,
        "description": task.description,
        "order": task.order,
        "due_on": task.due_on.isoformat() if task.due_on else None,
        "done": done,
        "link": event_steps.link_of(event, step) if step else "",
    }


def steps_of(events, viewer):
    """The steps of each event, for one viewer, in order: {event id: [step, …]}.

    A step with no link to offer is left out, so a step is never shown with
    nowhere to go. Two reads, however many events there are."""
    tasks = list(Task.objects.filter(event__in=events, active=True).order_by("order", "id"))
    finished = set(TaskClaim.objects.filter(
        user=viewer, task__in=tasks, completed_at__isnull=False).values_list("task_id", flat=True))
    by_id = {e.id: e for e in events}
    out = {e.id: [] for e in events}
    for task in tasks:
        event = by_id[task.event_id]
        if event_steps.is_offered(event, event_steps.step_for(task)):
            out[task.event_id].append(step_data(event, task, task.id in finished))
    return out


def made_steps(events):
    """The ids of the events that have steps made, whatever they offer."""
    return set(Task.objects.filter(event__in=events).values_list("event_id", flat=True))


def makeable(events):
    """The ids of the events that lack a step they would offer: the editor's
    button makes it. A step that would be left out (no link) does not count."""
    orders = {e.id: set() for e in events}
    for event_id, order in Task.objects.filter(event__in=events).values_list("event_id", "order"):
        orders[event_id].add(order)
    return {e.id for e in events
            if any(event_steps.is_offered(e, s) and s["order"] not in orders[e.id]
                   for s in event_steps.STEPS)}


class EventListView(APIView):
    """GET the events to come; POST a new one. A write is for the editors."""

    permission_classes = [IsAuthenticated]

    def get_permissions(self):
        if self.request.method == "POST":
            return [IsAuthenticated(), IsEditor()]
        return super().get_permissions()

    def get(self, request):
        events = upcoming(limit_of(request))
        steps = steps_of(events, request.user)
        made = made_steps(events)
        lacking = makeable(events)
        data = EventSerializer(events, many=True).data
        for row in data:
            row["steps"] = steps[row["id"]]
            row["has_steps"] = row["id"] in made
            row["can_make_steps"] = row["id"] in lacking
        return Response({"events": data, "can_edit": request.user.is_staff})

    def post(self, request):
        serializer = EventSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data, status=201)


class EventDetailView(APIView):
    """GET one event; PUT or DELETE it. A write is for the editors."""

    permission_classes = [IsAuthenticated]

    def get_permissions(self):
        if self.request.method in ("PUT", "PATCH", "DELETE"):
            return [IsAuthenticated(), IsEditor()]
        return super().get_permissions()

    def get(self, request, pk):
        # A volunteer reads the events the list holds, and no others. An editor
        # reads any event, so a past or switched-off one can still be opened.
        events = Event.objects.all() if request.user.is_staff else Event.objects.filter(
            active=True, starts_at__gte=from_today())
        return Response(EventSerializer(get_object_or_404(events, pk=pk)).data)

    def put(self, request, pk):
        event = get_object_or_404(Event, pk=pk)
        title, starts_at = event.title, event.starts_at
        serializer = EventSerializer(event, data=request.data)
        serializer.is_valid(raise_exception=True)
        # The event and its steps change together, or not at all.
        with transaction.atomic():
            serializer.save()
            event_steps.follow_event(event, event.title != title, event.starts_at != starts_at)
            event_steps.sync_step_activity(event)
        return Response(serializer.data)

    def delete(self, request, pk):
        event = get_object_or_404(Event, pk=pk)
        # The steps are switched off first: they stay, with whoever finished
        # them, but nobody is offered them any more.
        event_steps.deactivate_steps(event)
        event.delete()
        return Response(status=204)


class EventStepsView(APIView):
    """POST to make the event's five steps. A write is for the editors.

    It makes only the steps that are missing, so pressing it twice is the same
    as pressing it once: 201 when it made any, 200 when all five were there."""

    permission_classes = [IsAuthenticated, IsEditor]

    def post(self, request, pk):
        event = get_object_or_404(Event, pk=pk)
        if timezone.localtime(event.starts_at).date() < timezone.localdate():
            return Response({"detail": "This event is over."}, status=409)
        tasks, made = event_steps.create_event_steps(event)
        done = set(TaskClaim.objects.filter(
            user=request.user, task__in=tasks, completed_at__isnull=False).values_list("task_id", flat=True))
        return Response({"steps": [step_data(event, t, t.id in done) for t in tasks]},
                        status=201 if made else 200)


urls = [
    path("events/", EventListView.as_view()),
    path("events/<int:pk>/", EventDetailView.as_view()),
    path("events/<int:pk>/steps/", EventStepsView.as_view()),
]
