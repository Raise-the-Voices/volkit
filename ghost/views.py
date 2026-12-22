"""/api/articles/...: the Ghost site's posts, for anyone signed in.
Unset keys answer 404 and a Ghost error 503, so the card can say which."""

import logging

from django.http import Http404
from django.urls import path
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from dashboard.session import email_verified

from . import client

log = logging.getLogger(__name__)


def limit_of(request, default, most):
    try:
        return max(1, min(int(request.GET.get("limit", default)), most))
    except ValueError:
        return default


def down():
    return Response({"detail": "Ghost cannot be read."}, status=503)


def answer(fetch):
    """The posts; 404 when Ghost is unset; 503 when it is down or answers
    something we cannot read. A mistake in our own code is not swallowed."""
    try:
        posts = fetch()
    except (OSError, ValueError, KeyError):
        log.exception("ghost read failed")
        return down()
    if posts is None:
        if client.content_down():
            return down()
        raise Http404
    return Response(posts)


class TeamArticles(APIView):
    """The site's published posts, for anyone signed in."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        return answer(lambda: client.team_posts(limit_of(request, 4, 4)))


class MyArticles(APIView):
    """Drafts are matched to a Ghost author by email, so only a verified email counts."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        if not email_verified(request):
            log.warning("articles/mine: %s refused, email not verified at sign-in", request.user.pk)
            # 403, not 404: the card says why the list is missing.
            raise PermissionDenied("Your email is not verified.")
        return answer(lambda: client.my_posts(request.user.email, limit_of(request, 5, 10)))


urls = [
    path("articles/team/", TeamArticles.as_view()),
    path("articles/mine/", MyArticles.as_view()),
]
