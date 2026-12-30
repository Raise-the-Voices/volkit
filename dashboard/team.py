"""The signed-in person's team, as the dashboard may show it.

Taiga holds the membership: the project a volunteer is in, the people in it,
and the role each one has. This reads one question of Taiga's — "the team of
the person with this email address" — and answers it to this app's own
component. Taiga keeps the records; this copies nothing but the names, the
roles and the letters on a badge.

The team's next call is read the same way: the task board holds the call, and
this app shows what it says — a chip of words, or nothing when no call was
sent. A card must not make one up.

The call comes as a schedule — the weekday and the time in UTC — and not as a
date, because the day depends on when the person is reading. The date is
worked out here, on the server's clock, so that every reader is told the same
thing about a call that is at the same time for everybody. The schedule is
held in the cache; the date is not, because a date goes by.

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
from datetime import datetime, timedelta, timezone

from django.conf import settings
from django.core.cache import cache
from django.urls import path
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .net import no_answer, whole_answer
from .session import email_verified, is_address

log = logging.getLogger(__name__)

TIMEOUT = 5
CACHE_SECONDS = 300  # a team changes rarely; a read now and then is enough
# A failed read is kept too: a dead board costs one wait, not one per page, and
# one for everybody, not one per person (`_silent_key`).
FAILED = ":failed"
FAILED_SECONDS = 30
NAMELESS = "A team member"  # a member whose name on the board is an address
NO_TEAM = "none"  # what the cache holds for no team: None would read as a miss
TEAM_PATH = "/api/v1/team"

# The days of the week, as the schedule names them: three letters, the way a
# day is written on a calendar. Monday first, as Python counts them.
WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")


def _base():
    """The task board's address, without a trailing slash."""
    return settings.VOLKIT_TASK_BOARD_URL.rstrip("/")


def write_open():
    """Whether the card may put someone on the team: the board is named, this
    app holds the secret for the write, and a volunteer role is named. The role
    is what every person added from the card gets, so without it nobody is
    added, and the card does not offer the button."""
    return bool(settings.VOLKIT_TASK_BOARD_URL.strip()
                and settings.VOLKIT_TASK_BOARD_TOKEN
                and settings.VOLKIT_TASK_BOARD_ROLE.strip())


def _fetch(email):
    """The task board's answer for this email address, as JSON.

    The team of the person with this email address. Raises when the task board
    is unreachable, answers something we cannot read, or answers a shape we did
    not expect."""
    query = urllib.parse.urlencode({"email": email})
    url = f"{_base()}{TEAM_PATH}?{query}"
    req = urllib.request.Request(url, headers={"Accept": "application/json"})
    with whole_answer(), urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        return json.load(r)


def _member(member):
    """One member of the team, as the dashboard may show them.

    The fields below are the whole row. A field the task board sends that is
    not one of them is dropped. A member the board names by an email address is
    still on the team, without the address."""
    if not isinstance(member, dict):
        raise ValueError("a member is not an object")
    name = member.get("name") or ""
    if is_address(name) and not member.get("is_you"):
        name = NAMELESS
    return {
        "name": name,
        "role_name": member.get("role_name") or "",
        "initials": member.get("initials") or "",
        "is_owner": bool(member.get("is_owner")),
        "is_you": bool(member.get("is_you")),
    }


def _next_call(team):
    """The team's weekly call, as the task board holds it.

    The board sends a schedule — the weekday and the time in UTC the team
    meets at — and not a date: the day depends on when the person is reading,
    and this app works that out. The fields below are the whole schedule. A
    field the board sends that is not one of them is dropped, like every other
    row.

    A schedule that cannot be read is no schedule: the answer says so with no
    call on it, and the card leaves the line out."""
    call = team.get("next_call")
    if not isinstance(call, dict):
        return None
    day = call.get("weekday")
    if not isinstance(day, str) or day.strip().lower() not in WEEKDAYS:
        return None
    time = call.get("time")
    if not isinstance(time, str):
        return None
    parts = time.strip().split(":")
    if len(parts) != 2:
        return None
    try:
        hour, minute = int(parts[0]), int(parts[1])
    except ValueError:
        return None
    if not 0 <= hour <= 23 or not 0 <= minute <= 59:
        return None
    return {"weekday": day.strip().lower(), "time": "%02d:%02d" % (hour, minute)}


def _occurrence(schedule, now):
    """The next time this team meets, as the dashboard may show it.

    The schedule is a weekday and a time in UTC, and the team meets at that
    time every week. The next meeting is the coming one: this week if the time
    has not yet passed, and the week after if it has. "Today" is said of the
    day it is today, so a volunteer can see at a glance whether the call is
    now or in a few days.

    The time is UTC, because that is what the schedule is written in, and the
    answer says so. The clock is the server's, so that every reader is told the
    same thing about a call that is at the same time for everybody."""
    if not schedule:
        return None
    try:
        hour, minute = (int(part) for part in schedule["time"].split(":"))
    except (KeyError, ValueError):
        return None
    today = now.astimezone(timezone.utc).date()
    # Monday is the first day of the week here, and so it is in the list.
    wanted = WEEKDAYS.index(schedule["weekday"])
    # The weekday of today, counted the same way: Monday is the first.
    current = today.weekday()
    days = (wanted - current) % 7
    # The day of the next call: this week's weekday, if it is still to come,
    # and the same weekday a week later if it has gone by.
    day = today + timedelta(days=days)
    when = datetime(day.year, day.month, day.day, hour, minute,
                    tzinfo=timezone.utc)
    if days == 0 and now.astimezone(timezone.utc) >= when:
        # Today's call has gone by: the next one is a week away.
        when += timedelta(days=7)
    return {
        "date": when.date().isoformat(),
        "time": schedule["time"],
        # Today is said of the server's today, in the schedule's own time.
        "today": today.isoformat(),
    }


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


def projected(team, now=None):
    """The team the board answered with, as this app shows it.

    The read and the write both go through here, so the roster the card paints
    after an add is the same shape as the roster it paints when it opens: one
    projection, one place."""
    if not isinstance(team, dict):
        raise ValueError("a team is not an object")
    if now is None:
        now = datetime.now(timezone.utc)
    return _shown(_team(team), now)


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


def _shown(rows, now):
    """The team as it is now, with the next call worked out.

    The roster is held in the cache, but a date cannot be: it goes by. The
    schedule is held; the day of the next call is worked out on every read, so
    a card that has been open since yesterday names tomorrow's call and not
    yesterday's."""
    if rows is None:
        return None
    schedule = rows.get("next_call")
    shown = dict(rows)
    shown["next_call"] = _occurrence(schedule, now)
    return shown


def _cache_key(email):
    """Where the roster of this address is held, in the cache.

    The board's address is part of the key: two boards are two sets of
    rosters."""
    return f"volkit:team:{_base()}:{email.strip().lower()}"


def _silent_key():
    """Where it is held that the board did not answer, whoever was asked for."""
    return f"volkit:team:silent:{_base()}"


def forget(email):
    """Let go of the roster this app holds for this address.

    A write to the board changed it, so the copy this app holds is the old
    one and is let go: the next read asks the board again, which answers now."""
    cache.delete_many([_cache_key(email), _cache_key(email) + FAILED, _silent_key()])


def team_failed(email):
    """Whether the last read for this address failed: "no team" and "the board
    cannot be read" are not the same answer."""
    key = _cache_key(email)
    return bool(cache.get(key + FAILED) or (cache.get(_silent_key()) and cache.get(key) is None))


def team_for(email, now=None):
    """The team of the person with this email address, or None.

    An empty list is the answer for every failure of the task board: unset,
    unreachable, slow, or answering something we cannot read. The card hides
    then; it never shows a broken card. A mistake in our own code is not
    swallowed: it is raised, not hidden as a missing card.

    The clock is the server's, and it is asked for here, once the roster has
    come back from the cache: a date that was worked out before the roster was
    cached would go by while the roster was still held."""
    if not settings.VOLKIT_TASK_BOARD_URL or not email:
        return None
    if now is None:
        now = datetime.now(timezone.utc)
    key = _cache_key(email)
    if cache.get(key + FAILED):
        return None
    cached = cache.get(key)
    if cached is not None:
        return None if cached == NO_TEAM else _shown(cached, now)
    if cache.get(_silent_key()):
        return None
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
        cache.set(key, NO_TEAM, FAILED_SECONDS)
        cache.set(key + FAILED, True, FAILED_SECONDS)
        if no_answer(error):
            cache.set(_silent_key(), True, FAILED_SECONDS)
        return None
    cache.set(key, NO_TEAM if rows is None else rows, CACHE_SECONDS)
    return _shown(rows, now)


class TeamView(APIView):
    """The signed-in person's own team: the project they are in, the people in
    it, and the role each one has. Nobody else's."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        team = my_team(request)
        if team is None and team_failed((request.user.email or "").strip()):
            return Response({"detail": "The task board cannot be read."}, status=503)
        return Response({
            "team": team,
            # Whether this person may put someone on the team. It is said here
            # and nowhere else: the server is the gate, and the button in the
            # card is a convenience.
            "can_edit": request.user.is_staff and write_open(),
            # Why something is missing, so the card can say it: the team is not
            # looked up without a verified email, and an editor has no way to
            # add while the write is not set up.
            "unverified": not email_verified(request),
            "add_closed": request.user.is_staff and not write_open(),
        })


urls = [
    path("team/", TeamView.as_view()),
]
