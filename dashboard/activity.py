"""What the signed-in person has done, and what is new in the apps this dashboard
shows.

Two lists, and they are kept apart on purpose:

  * `/api/activity/mine/` is this app's own record of the person's own doings:
    the tasks they took on, the board tasks they finished, the posts they shared, the
    onboarding steps they ticked. It is read from this app's tables and from nowhere else. A person's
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

Every entry carries a label: the kind of thing it was, in words ("Claimed a
task"). The card's badge shows that, so the card holds no words of its own, and
another app's entries bring their own.
"""

from django.urls import path
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from ghost import client

from .amplify import GHOST_AUTHOR, GHOST_PREFIX, GHOST_UNTITLED, LIST_MAX
from .models import BoardClaim, CompanyAskShare, OnboardingState, PostShare, ShareablePost, TaskClaim
from .onboarding import onboarding_list

# The kinds of thing that can be in the feed. The kind says what the entry is,
# so the card can style it without reading the text.
KIND_CLAIMED = "claimed"
KIND_SHARED = "shared"
KIND_ONBOARDING = "onboarding"
KIND_BOARD_DONE = "board-done"
KIND_ASKED = "asked"
KIND_DONE = "done"

# What each kind is, in words. The card's badge says this, so the card needs no
# vocabulary of its own. Another app's entries bring their own words.
KIND_LABELS = {
    KIND_CLAIMED: "Claimed a task",
    KIND_SHARED: "Shared a post",
    KIND_ONBOARDING: "Completed a step",
    KIND_BOARD_DONE: "Finished a board task",
    KIND_ASKED: "Asked a company",
    KIND_DONE: "Finished a task",
}

# The most entries one list holds. A long list is not a page.
DEFAULT_LIMIT = 20
MAX_LIMIT = 100


def entry(kind, entry_id, title, detail, url, occurred_at):
    """One entry, in the shape the list is sent in.

    The label is the kind of thing it was, in words: the card's badge shows it,
    so the card holds no words of its own. A kind with no words has no badge."""
    return {
        "kind": kind,
        "id": entry_id,
        "title": title,
        "detail": detail,
        "url": url,
        "occurred_at": occurred_at,
        "label": KIND_LABELS.get(kind, ""),
    }


def limit_of(request, default=DEFAULT_LIMIT, most=MAX_LIMIT):
    """How many entries to give: what was asked for, held to the limits."""
    try:
        return max(1, min(int(request.GET.get("limit", default)), most))
    except ValueError:
        return default


def entries_of(user, limit, address=lambda path: path):
    """What this person has done, newest first.

    Only this app's own tables are read: a claim, a share, a ticked onboarding
    step. Nothing is copied in from another system, and nothing is invented."""
    entries = []

    for claim in (TaskClaim.objects.filter(user=user)
                  .select_related("task")
                  .order_by("-created_at")[:limit]):
        entries.append(entry(
            KIND_CLAIMED,
            f"claim-{claim.id}",
            claim.task.title,
            claim.task.team,
            claim.task.url or address(f"/tasks/{claim.task_id}/"),
            claim.created_at.isoformat(),
        ))

    for claim in (TaskClaim.objects.filter(user=user, completed_at__isnull=False)
                  .select_related("task").order_by("-completed_at")[:limit]):
        entries.append(entry(
            KIND_DONE, f"done-{claim.id}", claim.task.title, claim.task.team,
            claim.task.url or address(f"/tasks/{claim.task_id}/"), claim.completed_at.isoformat()))

    # A Ghost post's title is not kept here: it comes from the cached read of
    # Ghost while the post is still in it, and is a generic line after that.
    ghost = {GHOST_PREFIX + p["id"]: p for p in client.cached_public_posts(LIST_MAX) or []}
    for share in (PostShare.objects.filter(user=user)
                  .select_related("post")
                  .order_by("-created_at")[:limit]):
        if share.post_id:
            title, detail, url = share.post.summary, share.post.author, share.post.source_url
        else:
            post = ghost.get(share.ghost_id)
            title = post["title"] if post else GHOST_UNTITLED
            detail, url = GHOST_AUTHOR, post["url"] if post else ""
        entries.append(entry(KIND_SHARED, f"share-{share.id}", title, detail, url,
                             share.created_at.isoformat()))

    # A board task the person finished: titled from the row kept when they took it.
    for done in (BoardClaim.objects.filter(user=user, done_at__isnull=False).order_by("-done_at")[:limit]):
        entries.append(entry(KIND_BOARD_DONE, f"board-claim-{done.id}", done.title, "", "",
                             done.done_at.isoformat()))

    for asked in (CompanyAskShare.objects.filter(user=user)
                  .select_related("ask").order_by("-created_at")[:limit]):
        entries.append(entry(KIND_ASKED, f"ask-{asked.id}", asked.ask.company, "", asked.ask.link,
                             asked.created_at.isoformat()))

    entries.extend(onboarding_entries(user, limit))

    entries.sort(key=lambda e: e["occurred_at"], reverse=True)
    return entries[:limit]


def onboarding_entries(user, limit):
    """The onboarding steps this person ticked, newest first, each dated by when
    it was ticked. A step with no time of its own takes the row's."""
    state = OnboardingState.objects.filter(user=user).first()
    if not state or not isinstance(state.done, list):
        return []
    labels = {s["id"]: s["label"] for s in onboarding_list()[0]}
    times = state.ticked_at if isinstance(state.ticked_at, dict) else {}
    older = (state.completed_at or state.updated_at).isoformat()
    entries = [entry(KIND_ONBOARDING, f"onboarding-{step}", labels.get(step, step), "", "",
                     times.get(step) or older)
               for step in state.done if isinstance(step, str)]
    return sorted(entries, key=lambda e: e["occurred_at"], reverse=True)[:limit]


class MyActivityView(APIView):
    """The signed-in person's own doings: the tasks they took, the posts they
    shared, the onboarding steps they ticked. Only they see it."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response({"entries": entries_of(request.user, limit_of(request), request.build_absolute_uri)})


urls = [
    path("activity/mine/", MyActivityView.as_view()),
]
