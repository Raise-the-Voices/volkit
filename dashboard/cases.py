"""The cases app's cases that need a voice, as the dashboard may show them.

The cases app keeps the records; VolKit reads them and copies nothing. The read
goes to the attention endpoint, and the cases app decides what it publishes: the
name at the level each case publishes it (a case whose level is blank publishes
the full name, as the public case page does), a disclosed location, no location
where the case withholds one. The advocate's own record is never read here.

The projection below is strict: the row is built key by key, so a field the
cases app sends that we did not expect is dropped rather than passed on. The
cases app unset, down, slow, or answering something we cannot read: the list is
empty and the section hides. It never raises.
"""

import json
import logging
import urllib.request

from django.conf import settings
from django.core.cache import cache
from django.urls import path
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

log = logging.getLogger(__name__)

TIMEOUT = 5
CACHE_SECONDS = 300  # the stale list changes rarely; a read now and then is enough
# A failed read is kept too, for less time, so a cases app that is down costs one
# wait and not one on every page, as with the task board.
FAILED_SECONDS = 15
ATTENTION_PATH = "/api/persons/attention/"
# The words the cases app uses for how stale a case is (cases/attention.py there).
# The 30 and 90 day steps behind them are the cases app's; we pass the word on.
SEVERITIES = ("ok", "warn", "serious")


def _base():
    """The cases app's address, without a trailing slash."""
    return settings.VOLKIT_CASES_URL.rstrip("/")


def _fetch():
    """The cases app's attention endpoint, as JSON.

    The cases that need a voice, most stale first. Raises when the cases app
    is unreachable, answers something we cannot read, or answers a shape we
    did not expect."""
    url = f"{_base()}{ATTENTION_PATH}"
    req = urllib.request.Request(url, headers={"Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        return json.load(r)


def _href(case_id):
    """The case's own page.

    The cases app does not publish the address of a case, so we build it. It
    points at the path the page has, with no trailing slash, because a
    trailing slash sends the reader through a redirect."""
    return f"{_base()}/persons/{case_id}"


def _row(case):
    """One case, as the dashboard may show it: the safe fields only.

    The cases app masks what it sends. We do not mask it again, and we do not
    pass its row through: the fields below are the whole row. A field the
    cases app sends that is not one of them is dropped."""
    if not isinstance(case, dict):
        raise ValueError("a case is not an object")
    case_id = case.get("id")
    if not isinstance(case_id, int) or isinstance(case_id, bool):
        raise ValueError("a case has no id")
    days = case.get("days_since_last_report")
    if days is not None and (not isinstance(days, int) or isinstance(days, bool)):
        raise ValueError("a case has no number of days")
    row = {
        "id": case_id,
        "display_name": case.get("display_name") or "",
        "status": case.get("status") or "",
        "status_label": case.get("status_label") or "",
        "days_since_last_report": days,
    }
    severity = case.get("severity")
    if severity in SEVERITIES:
        row["severity"] = severity
    location = case.get("location")
    if isinstance(location, dict):
        row["location"] = {
            "country": location.get("country") or "",
            "display": location.get("display") or "",
        }
    row["href"] = _href(case_id)
    return row


def stale_cases():
    """The stale cases, as the dashboard may show them: [] when there are none or
    the cases app is not set, None when it cannot be read (unreachable, slow, or
    answering something we cannot read), so the card can say which. A mistake in
    our own code is not swallowed: it is raised."""
    if not settings.VOLKIT_CASES_URL:
        return []
    key = f"volkit:cases:stale:{_base()}"
    rows = cache.get(key)
    if rows is not None:
        return None if rows is False else rows
    try:
        data = _fetch()
        if not isinstance(data, dict):
            raise ValueError("the attention endpoint did not answer an object")
        entries = data.get("entries")
        if not isinstance(entries, list):
            raise ValueError("the attention endpoint did not answer a list of entries")
        rows = [_row(case) for case in entries]
    except (OSError, ValueError, KeyError) as error:
        log.warning("cases read failed: %s", error)
        cache.set(key, False, FAILED_SECONDS)
        return None
    cache.set(key, rows, CACHE_SECONDS)
    return rows


class StaleCasesView(APIView):
    """The stale cases, for anyone signed in.

    The cases app holds the records; this answers the fields the dashboard may
    show and the case's own page, and nothing else."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        rows = stale_cases()
        if rows is None:
            return Response({"detail": "The cases app cannot be read."}, status=503)
        return Response({"cases": rows, "total": len(rows)})


urls = [
    path("cases/", StaleCasesView.as_view()),
]
