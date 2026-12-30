"""VolKit's own onboarding list: the steps, and what the signed-in person has done
of them. The list is `dashboard/onboarding.json`; the ticks are one row per person.

The guide itself lives at help.raisethevoices.org. The guide keeps its own
checkboxes in the browser; this list is VolKit's own record of what the person
says they have done."""

import json
import logging
from pathlib import Path

from django.db import transaction
from django.urls import path
from django.utils import timezone
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import OnboardingState

log = logging.getLogger(__name__)
LIST_FILE = Path(__file__).resolve().parent / "onboarding.json"


def web_url(url):
    """A link the card may follow: https, nothing else."""
    return url if isinstance(url, str) and url.startswith("https://") else ""


def onboarding_list():
    """The steps and the guide, as the file holds them. A file that cannot be read
    is an empty list: the card then has nothing to show and hides."""
    try:
        spec = json.loads(LIST_FILE.read_text())
    except (OSError, ValueError):
        log.warning("the onboarding list %s could not be read", LIST_FILE)
        return [], ""
    if not isinstance(spec, dict):
        log.warning("the onboarding list %s is not an object", LIST_FILE)
        return [], ""
    steps = [s for s in spec.get("steps", [])
             if isinstance(s, dict) and isinstance(s.get("id"), str) and isinstance(s.get("label"), str)]
    return steps, web_url(spec.get("guide_url", ""))


def ticks_of(user):
    """The step ids this person has ticked."""
    row = OnboardingState.objects.filter(user=user).first()
    done = row.done if row else []
    return {s for s in done if isinstance(s, str)} if isinstance(done, list) else set()


def certificate_words(ready, remaining):
    """What the list's state reads like, in words.

    The words live here, in the one place that knows what "done" means, so the
    two cards that say it say the same thing. Finishing is a mark for the person
    themselves: nothing is issued for it, and nothing here says anything will be.
    """
    if ready:
        return "All steps are done. Well done!"
    if remaining == 1:
        return "One step remains."
    return f"{remaining} steps remain."


def onboarding(user):
    """The list, the person's ticks, and the certificate's state."""
    steps, guide = onboarding_list()
    done = ticks_of(user)
    count = sum(1 for s in steps if s["id"] in done)
    total = len(steps)
    ready = total > 0 and count == total
    remaining = total - count
    return {
        "steps": [{"id": s["id"], "label": s["label"], "url": web_url(s.get("url", "")), "done": s["id"] in done}
                  for s in steps],
        "done": count,
        "total": total,
        "certificate": {"ready": ready, "remaining": remaining,
                        "words": certificate_words(ready, remaining)},
        "guide_url": guide,
    }


class OnboardingView(APIView):
    """The person's own onboarding: the list, what they have done of it, and the
    certificate's state. Only they change it."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(onboarding(request.user))

    def post(self, request):
        body = request.data if isinstance(request.data, dict) else {}
        step = body.get("step")
        done = body.get("done")
        if not isinstance(step, str) or not isinstance(done, bool):
            return Response({"detail": "step and done are needed"}, status=400)
        steps, _ = onboarding_list()
        if step not in {s["id"] for s in steps}:
            return Response({"detail": "unknown step"}, status=400)
        OnboardingState.objects.get_or_create(user=request.user)
        with transaction.atomic():
            # The row is read and written whole, so it is locked first: two ticks at
            # the same moment are taken one after the other, and neither is lost.
            state = OnboardingState.objects.select_for_update().get(user=request.user)
            ticked = [s for s in state.done if isinstance(s, str) and s != step] if isinstance(state.done, list) else []
            if done:
                ticked.append(step)
            state.done = ticked
            # A step keeps the time it was first ticked; unticking forgets it.
            times = dict(state.ticked_at) if isinstance(state.ticked_at, dict) else {}
            if done:
                times.setdefault(step, timezone.now().isoformat())
            else:
                times.pop(step, None)
            state.ticked_at = times
            # A tick for a step the list no longer has does not stand in the way of finishing it.
            # The moment the list is finished is written down once and kept. A later
            # tick or untick does not move it, and an untick does not take it away:
            # the person did finish, and that happened when it happened.
            finished = bool(steps) and {s["id"] for s in steps} <= set(ticked)
            if finished and state.completed_at is None:
                state.completed_at = timezone.now()
            state.save(update_fields=["done", "ticked_at", "completed_at", "updated_at"])
        return Response(onboarding(request.user))


class TourView(APIView):
    """Whether the person has seen the guided tour. The tour opens by itself once;
    after that only the person's own button opens it. Only they change it."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        row = OnboardingState.objects.filter(user=request.user).only("tour_seen_at").first()
        return Response({"seen": bool(row and row.tour_seen_at)})

    def post(self, request):
        # No body: the call says only "I have seen it". The first time is kept.
        state, _ = OnboardingState.objects.get_or_create(user=request.user)
        if state.tour_seen_at is None:
            state.tour_seen_at = timezone.now()
            # Not updated_at: the activity list dates the ticked steps by it.
            state.save(update_fields=["tour_seen_at"])
        return Response({"seen": True})


urls = [
    path("me/onboarding/", OnboardingView.as_view()),
    path("me/tour/", TourView.as_view()),
]
