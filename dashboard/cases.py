"""The cases app's stale cases, as the dashboard may show them.

The cases app keeps the records; VolKit reads them and copies nothing. The read
goes to the card endpoint, which the cases app has already masked: a partial
name, a disclosed location, no location where the case withholds one. The
unmasked list is never read here.

The projection below is strict: the row is built key by key, so a field the
cases app sends that we did not expect is dropped rather than passed on. The
cases app unset, down, slow, or answering something we cannot read: the list is
empty and the section hides. It never raises.

The case's own page comes from the cases app, which knows where its pages
live. We only build one ourselves when it does not send it.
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
CARD_PATH = "/api/persons/watchdog/card/"


def _base():
    """The cases app's address, without a trailing slash."""
    return settings.VOLKIT_CASES_URL.rstrip("/")


def _fetch():
    """The cases app's card endpoint, as JSON.

    The list of cases the card shows: most stale first. Raises when the cases
    app is unreachable, answers something we cannot read, or answers a shape we
    did not expect."""
    url = f"{_base()}{CARD_PATH}"
    req = urllib.request.Request(url, headers={"Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        return json.load(r)


def _href(case, case_id):
    """The case's own page: where the cases app says it is, or where we think
    it is when it does not say.

    The cases app's pages live under its own mount, so the url it sends is
    used as it is. The one we build is a last resort: it points at the path
    the page has, with no trailing slash, because a trailing slash sends the
    reader through a redirect."""
    url = case.get("url")
    if isinstance(url, str) and url:
        return url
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
    location = case.get("location")
    if isinstance(location, dict):
        row["location"] = {
            "country": location.get("country") or "",
            "display": location.get("display") or "",
        }
    row["href"] = _href(case, case_id)
    return row


def stale_cases():
    """The stale cases, as the dashboard may show them: [] when there are none.

    An empty list is the answer for every failure of the cases app: unset,
    unreachable, slow, or answering something we cannot read. The section
    hides then; it never shows a broken card. A mistake in our own code is not
    swallowed: it is raised, not hidden as a missing card."""
    if not settings.VOLKIT_CASES_URL:
        return []
    key = f"volkit:cases:stale:{_base()}"
    rows = cache.get(key)
    if rows is not None:
        return rows
    try:
        data = _fetch()
        if not isinstance(data, list):
            raise ValueError("the card endpoint did not answer a list")
        rows = [_row(case) for case in data]
    except (OSError, ValueError, KeyError) as error:
        log.warning("cases read failed: %s", error)
        return []
    cache.set(key, rows, CACHE_SECONDS)
    return rows


class StaleCasesView(APIView):
    """The stale cases, for anyone signed in.

    The cases app holds the records; this answers the fields the dashboard may
    show and the case's own page, and nothing else."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        rows = stale_cases()
        return Response({"cases": rows, "total": len(rows)})


urls = [
    path("cases/", StaleCasesView.as_view()),
]
