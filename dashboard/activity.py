"""What the signed-in person has done, and what is new in the apps this dashboard
shows.

Two lists, and they are kept apart on purpose:

  * `/api/activity/mine/` is this app's own record of the person's own doings:
    the tasks they took on, the posts they shared, the onboarding steps they
    ticked. It is read from this app's tables and from nowhere else. A person's
    own doings are nobody else's business.

  * `/api/news/` is what is new: this app's own site posts (from Ghost) and
    whatever an app's own component says. Each app's component talks to its own
    backend, given as `data-up`, so the browser merges the lists. This app's
    backend never calls another app's backend.

There is no certificate here and no counter of points: the certificate is issued
through LinkedTrust, and until those endpoints are wired in there is nothing
real to show.

Every entry is dated by when the row was written, so the feed reads "2h", "Tue",
"24 Jul" — the time a thing happened to the dashboard, not the time it happened
in the world.
"""

from django.urls import path
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import OnboardingState, PostShare, ShareablePost, TaskClaim
from .onboarding import onboarding_list

# The kinds of thing that can be in the feed. The kind says what the entry is,
# so the card can style it without reading the text.
KIND_CLAIMED = "claimed"
KIND_SHARED = "shared"
KIND_ONBOARDING = "onboarding"

# The most entries one list holds. A long list is not a page.
DEFAULT_LIMIT = 20
MAX_LIMIT = 100


def limit_of(request, default=DEFAULT_LIMIT, most=MAX_LIMIT):
    """How many entries to give: what was asked for, held to the limits."""
    try:
        return max(1, min(int(request.GET.get("limit", default)), most))
    except ValueError:
        return default


def entries_of(user, limit):
    """What this person has done, newest first.

    Only this app's own tables are read: a claim, a share, a ticked onboarding
    step. Nothing is copied in from another system, and nothing is invented."""
    entries = []

    for claim in (TaskClaim.objects.filter(user=user)
                  .select_related("task")
                  .order_by("-created_at")[:limit]):
        entries.append({
            "kind": KIND_CLAIMED,
            "id": f"claim-{claim.id}",
            "title": claim.task.title,
            "detail": claim.task.team,
            "url": claim.task.url,
            "occurred_at": claim.created_at.isoformat(),
        })

    for share in (PostShare.objects.filter(user=user)
                  .select_related("post")
                  .order_by("-created_at")[:limit]):
        entries.append({
            "kind": KIND_SHARED,
            "id": f"share-{share.id}",
            "title": share.post.summary,
            "detail": share.post.author,
            "url": share.post.source_url,
            "occurred_at": share.created_at.isoformat(),
        })

    entries.extend(onboarding_entries(user, limit))

    entries.sort(key=lambda e: e["occurred_at"], reverse=True)
    return entries[:limit]


def onboarding_entries(user, limit):
    """The onboarding steps this person ticked, newest first.

    The steps are ticked one at a time and the row holds no time of its own
    beyond the last change, so every step shares the row's timestamp. The
    person's last change is when the list they show was true."""
    state = OnboardingState.objects.filter(user=user).first()
    if not state or not isinstance(state.done, list):
        return []
    labels = {s["id"]: s["label"] for s in onboarding_list()[0]}
    ticked = [s for s in state.done if isinstance(s, str)]
    if not ticked:
        return []
    when = state.updated_at.isoformat()
    return [{
        "kind": KIND_ONBOARDING,
        "id": f"onboarding-{step}",
        "title": labels.get(step, step),
        "detail": "",
        "url": "",
        "occurred_at": when,
    } for step in ticked[:limit]]


class MyActivityView(APIView):
    """The signed-in person's own doings: the tasks they took, the posts they
    shared, the onboarding steps they ticked. Only they see it."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response({"entries": entries_of(request.user, limit_of(request))})


urls = [
    path("activity/mine/", MyActivityView.as_view()),
]
