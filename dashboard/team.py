"""The signed-in person's team, as the dashboard may show it.

Taiga holds the membership: the project a volunteer is in, the people in it,
and the role each one has. This reads one question of Taiga's — "the team of
the person with this email address" — and answers it to this app's own
component. Taiga keeps the records; this copies nothing but the names, the
roles and the letters on a badge.

The team's next call is read the same way: the task board holds the call, and
this app shows what it says — a chip of words, or nothing when no call was
sent. A card must not make one up.

The projection below is strict: the row is built key by key, so a field Taiga
sends that was not expected is dropped rather than passed on. The task board
unset, down, slow, or answering something we cannot read: the team is empty
and the card hides. It never raises.

A person in no project has no team, and the card is not on the page for them.
"""

import json
import logging
import urllib.parse
import urllib.request

from django.conf import settings
from django.core.cache import cache
from django.urls import path
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .session import email_verified

log = logging.getLogger(__name__)

TIMEOUT = 5
CACHE_SECONDS = 300  # a team changes rarely; a read now and then is enough
TEAM_PATH = "/api/v1/team"


def _base():
    """The task board's address, without a trailing slash."""
    return settings.VOLKIT_TASK_BOARD_URL.rstrip("/")


def _fetch(email):
    """The task board's answer for this email address, as JSON.

    The team of the person with this email address. Raises when the task board
    is unreachable, answers something we cannot read, or answers a shape we did
    not expect."""
    query = urllib.parse.urlencode({"email": email})
    url = f"{_base()}{TEAM_PATH}?{query}"
    req = urllib.request.Request(url, headers={"Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        return json.load(r)


def _member(member):
    """One member of the team, as the dashboard may show them.

    The fields below are the whole row. A field the task board sends that is
    not one of them is dropped."""
    if not isinstance(member, dict):
        raise ValueError("a member is not an object")
    return {
        "name": member.get("name") or "",
        "role_name": member.get("role_name") or "",
        "initials": member.get("initials") or "",
        "is_owner": bool(member.get("is_owner")),
        "is_you": bool(member.get("is_you")),
    }


def _next_call(team):
    """The team's next call, as the dashboard may show it: a chip of words.

    The task board holds the call; this app shows what it says. A field it
    sends that is not one of these is dropped, like every other row."""
    call = team.get("next_call")
    if not isinstance(call, dict):
        return None
    label = call.get("label")
    if not isinstance(label, str) or not label.strip():
        return None
    return {"label": label.strip()}


def _team(team):
    """The team, as the dashboard may show it.

    The fields below are the whole team. A member with no name is left out: a
    membership with nobody behind it is an invitation that was never accepted,
    and there is no one to show."""
    if not isinstance(team, dict):
        raise ValueError("a team is not an object")
    members = team.get("members")
    if not isinstance(members, list):
        raise ValueError("a team has no list of members")
    rows = [_member(member) for member in members]
    rows = [row for row in rows if row["name"]]
    if not rows:
        raise ValueError("a team has no members to show")
    return {
        "name": team.get("name") or "",
        "slug": team.get("slug") or "",
        "members": rows,
        "next_call": _next_call(team),
    }


def my_team(request):
    """The signed-in person's team, or None when there is none.

    The team is found by the person's own email address, and only when the
    sign-in said the email is verified: an unverified address may belong to
    somebody else, and the team would then be the wrong one."""
    user = request.user
    email = (getattr(user, "email", "") or "").strip()
    if not email or not email_verified(request):
        return None
    return team_for(email)


def _cache_key(email):
    """Where the roster of this address is held, in the cache.

    The board's address is part of the key: two boards are two sets of
    rosters."""
    return f"volkit:team:{_base()}:{email.strip().lower()}"


def forget(email):
    """Let go of the roster this app holds for this address.

    A write to the board changed it, so the copy this app holds is the old
    one and is let go: the next read asks the board again."""
    cache.delete(_cache_key(email))


def team_for(email):
    """The team of the person with this email address, or None.

    An empty list is the answer for every failure of the task board: unset,
    unreachable, slow, or answering something we cannot read. The card hides
    then; it never shows a broken card. A mistake in our own code is not
    swallowed: it is raised, not hidden as a missing card."""
    if not settings.VOLKIT_TASK_BOARD_URL:
        return None
    key = _cache_key(email)
    cached = cache.get(key)
    if cached is not None:
        return cached
    try:
        data = _fetch(email)
        if not isinstance(data, dict):
            raise ValueError("the team endpoint did not answer an object")
        team = data.get("team")
        if team is None:
            rows = None
        else:
            rows = _team(team)
    except (OSError, ValueError, KeyError) as error:
        log.warning("team read failed: %s", error)
        return None
    cache.set(key, rows, CACHE_SECONDS)
    return rows


class TeamView(APIView):
    """The signed-in person's own team: the project they are in, the people in
    it, and the role each one has. Nobody else's."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response({
            "team": my_team(request),
            # Whether this person may put someone on the team. It is said here
            # and nowhere else: the server is the gate, and the button in the
            # card is a convenience.
            "can_edit": request.user.is_staff,
        })


urls = [
    path("team/", TeamView.as_view()),
]
