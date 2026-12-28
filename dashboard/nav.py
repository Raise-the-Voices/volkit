"""The nav bar's data: the places, the row of tools, who is signed in, and signing out.

<site-nav> reads this from any page, so it is public to anyone: the places and
the row are only for someone signed in."""

from django.conf import settings
from django.contrib.auth import logout
from django.urls import path
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from . import points, staffpages
from .board import board_tasks
from .cases import stale_cases
from .certificates import open_requests
from .models import NavPlace
from .navtools import row
from .notifications import unread_count
from .net import login_url
from .session import email_verified, is_called, name_of
from .team import team_for


def me_of(user):
    """Who is signed in: their name, and when they joined.

    The join date is the day the account was made, which is the day they signed
    in for the first time. The staff of this app are not volunteers, so they
    are given no badge of one — but they are named like anyone else."""
    me = {"name": name_of(user)}
    if not (user.is_staff or user.is_superuser):
        me["since"] = user.date_joined.date().isoformat()
    return me


def links_for(user, request):
    """The staff pages a person may open, for the account menu: the list in
    `staffpages.py`, then Django's admin.

    The server decides who gets what: a volunteer gets none, and the count of
    waiting requests is not read for them. Django's admin is offered only to
    someone who can change something there, since staff alone would bring
    them to a page with nothing on it. Nav.js draws `tools` and these links;
    `places` is not drawn there, so a page is reached from here and not from it."""
    if not user.is_staff:
        return []
    links = []
    for page in staffpages.for_user(user):
        link = {"label": page.label, "url": request.build_absolute_uri(page.path())}
        if page.url_name == "certificate-requests":
            link["count"] = open_requests()
        links.append(link)
    if user.is_superuser or user.has_module_perms("dashboard"):
        links.append({"label": "Django admin", "url": request.build_absolute_uri("/admin/")})
    return links


def open_for_me(user):
    """How many of the board's items are open and are this person's.

    An item is a task or a user story that carries the tag. The board holds
    them and knows who holds what, so this is a read of the board and a count
    of what it says. Nothing is copied here. A story that has tasks to do is
    already replaced by those tasks in the read, so a story and its tasks are
    never counted twice, and a closed item is not read at all.

    A board that cannot be read gives no number at all, rather than a wrong
    one: the place then carries no note."""
    tasks = board_tasks()
    return sum(1 for t in tasks
               if not t.get("is_closed")
               and is_called(user, (t.get("assignee") or {}).get("name")))


def notes_for(user, team):
    """What each place says beside its name: how much of it is waiting, or who
    to ask.

    The counts are the task board's and the cases app's own, read from the
    places that already show them. A place with nothing waiting says nothing:
    there is no number to put on a place that has none."""
    open_tasks = open_for_me(user)
    attention = len(stale_cases() or [])
    return {
        "board": f"{open_tasks} open for you" if open_tasks else "",
        "cases": f"{attention} need attention" if attention else "",
        "chat": f"#{team['slug']}" if team and team.get("slug") else "",
        "person": f"@{settings.VOLKIT_HELP_NAME.strip()} in Slack"
                  if settings.VOLKIT_HELP_NAME.strip() else "",
    }


class NavView(APIView):
    """What <site-nav> shows: the site, the places, the row of tools, and who is signed in."""

    permission_classes = [AllowAny]

    def get(self, request):
        u = request.user
        signed_in = u.is_authenticated
        places = [{"label": p.label, "url": request.build_absolute_uri(p.url)}
                  for p in NavPlace.objects.all()] if signed_in else []
        # An admin adds people from here: the place is theirs alone.
        if signed_in and u.is_staff:
            places.append({"label": "Add people", "url": request.build_absolute_uri("/people/")})
        tools = row() if signed_in else []
        me = me_of(u) if signed_in else None
        if signed_in:
            # The roster is found by email, so only a verified one, as the team card does.
            team = team_for(u.email) if email_verified(request) else None
            notes = notes_for(u, team)
            for tool in tools:
                note = notes.get(tool.get("kind", ""), "")
                if note:
                    tool["note"] = note
            # The person's own team, for the chip on the bar. The same team the
            # chat's note names, so the two cannot disagree.
            if team and team.get("name"):
                me["team"] = team["name"]
            me["links"] = links_for(u, request)
            me["points"] = points.total(u)
            me["unread"] = unread_count(u, request.build_absolute_uri)
            # The person's own page of what is kept about them: for everyone signed in.
            me["data_url"] = request.build_absolute_uri("/me/data/")
        return Response({
            "site": {"name": settings.SITE_NAME, "url": request.build_absolute_uri("/")},
            "places": places,
            "me": me,
            "login_url": login_url(request),
            "tools": tools,
        })


class LogoutView(APIView):
    """Sign out of this dashboard app, from <site-nav> on any page, with X-Embed."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        logout(request)
        return Response(status=204)


urls = [
    path("nav/", NavView.as_view()),
    path("logout/", LogoutView.as_view()),
]
