"""The events a volunteer can come to: the list, and the editor's changes.

An event is this app's own record: what it is, when it starts, who speaks, and
where to read more. The speaker's fundraiser is a link, shown beside the event
and never collected here. Nobody who comes is recorded.

The list is the events still to happen, soonest first. An event that has begun,
or that is switched off, is not in it. A volunteer reads; an editor — the staff
of this app — adds, changes and takes away."""

from django.shortcuts import get_object_or_404
from django.urls import path
from django.utils import timezone
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Event
from .security import IsEditor

# How many events the list holds: five unless the card asks for another number,
# and never more than twenty.
DEFAULT_LIMIT = 5
MAX_LIMIT = 20


def limit_of(request):
    """How many events to give: what was asked for, held to the limits."""
    try:
        return max(1, min(int(request.GET.get("limit", DEFAULT_LIMIT)), MAX_LIMIT))
    except ValueError:
        return DEFAULT_LIMIT


def upcoming(limit):
    """The events still to happen, soonest first."""
    return list(Event.objects.filter(active=True, starts_at__gte=timezone.now())[:limit])


def waiting():
    """How many events are to come. It is what decides whether a volunteer has
    the card at all."""
    return Event.objects.filter(active=True, starts_at__gte=timezone.now()).count()


class EventSerializer(serializers.ModelSerializer):
    """An event, as it goes over the wire. The limits and the https rule are the
    model's."""

    class Meta:
        model = Event
        fields = ["id", "title", "starts_at", "url", "speaker", "fundraiser_url", "active"]
        read_only_fields = ["id", "active"]


class EventListView(APIView):
    """GET the events to come; POST a new one. A write is for the editors."""

    permission_classes = [IsAuthenticated]

    def get_permissions(self):
        if self.request.method == "POST":
            return [IsAuthenticated(), IsEditor()]
        return super().get_permissions()

    def get(self, request):
        return Response({
            "events": EventSerializer(upcoming(limit_of(request)), many=True).data,
            "can_edit": request.user.is_staff,
        })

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
        return Response(EventSerializer(get_object_or_404(Event, pk=pk, active=True)).data)

    def put(self, request, pk):
        serializer = EventSerializer(get_object_or_404(Event, pk=pk), data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)

    def delete(self, request, pk):
        get_object_or_404(Event, pk=pk).delete()
        return Response(status=204)


urls = [
    path("events/", EventListView.as_view()),
    path("events/<int:pk>/", EventDetailView.as_view()),
]
