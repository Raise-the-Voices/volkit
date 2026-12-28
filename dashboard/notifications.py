"""The bell in the nav bar: what is new for the signed-in person.

Nothing is stored but one time, `OnboardingState.notifications_seen_at`, the last
moment the person opened the bell. The notifications are worked out from rows that
already exist, on every read, and the same rows give the same list:

  * a certificate the staff issued, or turned down, in the last 30 days;
  * a claim, of a task here or of the board, on its last day;
  * an event that starts within the next 24 hours (for everyone signed in). It became
    true 24 hours before the start, or when the event was last changed, whichever is
    later: an event added or edited inside its last day is new to everyone, not read.

`at` is when it became true. It is unread when it is later than the time the person
last opened the bell, or when they never have. Reading writes nothing, lets no claim
go, and calls no other system: a claim that has run out is simply not on the list.
"""

from datetime import timedelta

from django.db import transaction
from django.db.models import Q
from django.urls import path
from django.utils import timezone
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .expiry import held_until, last_day
from .models import BoardClaim, CertificateRequest, Event, OnboardingState, PointsRule, TaskClaim

# How far back a certificate's answer is news, and how many entries the bell holds.
CERTIFICATE_DAYS = 30
LIMIT = 20

KIND_ISSUED = "certificate-issued"
KIND_REJECTED = "certificate-rejected"
KIND_CLAIM_ENDING = "claim-ending"
KIND_BOARD_CLAIM_ENDING = "board-claim-ending"
KIND_EVENT_SOON = "event-soon"


def _entry(kind, row_id, title, detail, url, at, due=None):
    """`at` is when it became true; `due` is when the thing it reminds of happens (an
    event's start, a claim's end), and None for what has already happened."""
    return {"id": f"{kind}-{row_id}", "kind": kind, "title": title, "detail": detail, "url": url,
            "at": at, "due": due}


def _certificate_name(request_row):
    name = request_row.certificate.name
    return f"{name} ({request_row.get_level_display()})" if request_row.level else name


def _found(user, address):
    """Every notification that is true now for this person, in no order."""
    now = timezone.now()
    default_days = PointsRule.current_claim_days()
    found = []

    since = now - timedelta(days=CERTIFICATE_DAYS)
    answered = CertificateRequest.objects.filter(
        Q(issued_at__gte=since) | Q(rejected_at__gte=since), user=user).select_related("certificate")
    for row in answered:
        if row.issued_at:
            found.append(_entry(KIND_ISSUED, row.pk, f"Your certificate was issued: {_certificate_name(row)}",
                                "", row.link, row.issued_at))
        else:
            found.append(_entry(KIND_REJECTED, row.pk,
                                f"Your certificate request was turned down: {_certificate_name(row)}",
                                row.reject_reason, address("/"), row.rejected_at))

    for claim in TaskClaim.objects.filter(user=user, completed_at__isnull=True, task__active=True).select_related("task"):
        until = held_until(claim.created_at, claim.task.claim_days or default_days)
        if until > now and last_day(until):
            found.append(_entry(KIND_CLAIM_ENDING, claim.pk, f"Last day to finish: {claim.task.title}",
                                "", address(f"/tasks/{claim.task_id}/"), until - timedelta(days=1), until))

    for claim in BoardClaim.objects.filter(user=user, done_at__isnull=True):
        until = held_until(claim.claimed_at, default_days)
        if until > now and last_day(until):
            found.append(_entry(KIND_BOARD_CLAIM_ENDING, claim.pk, f"Last day to finish: {claim.title}",
                                "", address("/"), until - timedelta(days=1), until))

    for event in Event.objects.filter(active=True, starts_at__gte=now, starts_at__lte=now + timedelta(days=1)):
        found.append(_entry(KIND_EVENT_SOON, event.pk, f"Starting soon: {event.title}",
                            event.place, event.url or address("/"), max(event.starts_at - timedelta(days=1), event.updated_at),
                            event.starts_at))
    return found


def notifications_of(user, address):
    """The person's bell: `{"unread": n, "entries": [...]}`, newest first, at most 20.

    `address` makes a path of this app absolute. Unread is counted over the entries
    that are listed, so the number never says more than the list shows."""
    seen = (OnboardingState.objects.filter(user=user)
            .values_list("notifications_seen_at", flat=True).first())
    found = sorted(_found(user, address), key=lambda e: (e["at"], e["id"]), reverse=True)[:LIMIT]
    for e in found:
        e["unread"] = seen is None or e["at"] > seen
        e["at"] = e["at"].isoformat()
        e["due"] = e["due"].isoformat() if e["due"] else None
    return {"unread": sum(1 for e in found if e["unread"]), "entries": found}


def unread_count(user, address):
    """How many are unread: the number on the bell, from the same list the bell opens."""
    return notifications_of(user, address)["unread"]


class NotificationsView(APIView):
    """GET: the person's own notifications. Writes nothing."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(notifications_of(request.user, request.build_absolute_uri))


class NotificationsSeenView(APIView):
    """POST, no body: the person opened the bell. Only they change it."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        with transaction.atomic():
            state, _ = OnboardingState.objects.get_or_create(user=request.user)
            state.notifications_seen_at = timezone.now()
            # Not updated_at: the activity list dates the ticked steps by it.
            state.save(update_fields=["notifications_seen_at"])
        return Response({"unread": 0})


urls = [
    path("me/notifications/", NotificationsView.as_view()),
    path("me/notifications/seen/", NotificationsSeenView.as_view()),
]
