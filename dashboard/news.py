"""What is new: the site's own posts, for anyone signed in.

This app's own news comes from Ghost, which stays the record: the posts are read
through its Content API and nothing is copied here. Ghost unset, or down, and
the answer is 404 — the card then has nothing to show and hides.

The other apps' news is not here. Each app's own component reads its own
backend, given as `data-up`, and the browser merges the lists: backends do not
call each other.

An entry says what it is, when it happened, and where it points. A post with no
publishing time, or a link that is not https, is left out and logged: a card
never shows a broken row.
"""

import logging

from django.http import Http404
from django.urls import path
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from ghost import client

log = logging.getLogger(__name__)

# The most posts one list holds.
DEFAULT_LIMIT = 10
MAX_LIMIT = 50

KIND_POST = "post"


def limit_of(request, default=DEFAULT_LIMIT, most=MAX_LIMIT):
    """How many posts to give: what was asked for, held to the limits."""
    try:
        return max(1, min(int(request.GET.get("limit", default)), most))
    except ValueError:
        return default


def web_url(url):
    """A link a person may follow: https, nothing else."""
    return url if isinstance(url, str) and url.startswith("https://") else ""


def entries_from_posts(posts):
    """The posts as feed entries. A post that cannot be shown is left out."""
    entries = []
    for post in posts or []:
        url = web_url(post.get("url"))
        when = post.get("published_at")
        if not url or not when:
            log.warning("news: a post without a link or a time is left out")
            continue
        entries.append({
            "kind": KIND_POST,
            "id": f"post-{url}",
            "title": post.get("title") or "",
            "detail": "",
            "url": url,
            "occurred_at": when,
        })
    return entries


class NewsView(APIView):
    """The site's published posts, for anyone signed in.

    Ghost unset answers 404 and Ghost down 503, so the card can say which. Nothing else is
    swallowed: a mistake in this app's own code is not a missing Ghost."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        limit = limit_of(request)
        try:
            posts = client.team_posts(limit)
        except (OSError, ValueError, KeyError):
            log.exception("news: the ghost read failed")
            return Response({"detail": "Ghost cannot be read."}, status=503)
        if posts is None:
            if client.content_down():
                return Response({"detail": "Ghost cannot be read."}, status=503)
            raise Http404
        return Response({"entries": entries_from_posts(posts)})


urls = [
    path("news/", NewsView.as_view()),
]
