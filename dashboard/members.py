"""Putting a person on the team: one email address, and a name if the
coordinator has one.

The card adds volunteers only. The role is not the editor's to choose: it is
the one in VOLKIT_TASK_BOARD_ROLE, and this app never sends the board a blank
one, because the board gives a blank role the project's admin role. The only
place that makes an admin is /people/.

The task board holds the membership — the project, the people on it, and the
role each one has. This app does not keep a copy: it asks the board to write
the membership, and then shows the roster the board answers with. Taiga stays
the one owner of that record.

A person put on the team also gets an account here, so they can sign in and
start. The account is one thing this app owns, and it is made the same way
whether the person was added from this card or from the page at /people/
(dashboard.people.ensure_account).

A write is for the editors of this app. A volunteer reads the team and does
not change it.

The board is the one that may be down, slow, or answering something we cannot
read. Then nobody was added, and the page says so: an add that half-happened
is worse than one that did not happen.
"""

import json
import logging
import urllib.error
import urllib.request

from django.conf import settings
from django.urls import path
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .net import open_secret, whole_answer
from .people import ensure_account
from .security import IsEditor
from .team import forget, projected, write_open

log = logging.getLogger(__name__)

TIMEOUT = 10
MEMBERS_PATH = "/api/v1/team/members"

# The limits of the two fields. They are the task board's own: an email
# address is 255 characters there, a name 256. The email
# address is held a little shorter, the way an address is held everywhere else
# in this app.
MEMBER_EMAIL_MAX = 254
MEMBER_NAME_MAX = 256


class MemberAddSerializer(serializers.Serializer):
    """The two fields of an add: the address is needed, the name is not. There
    is no model: the board keeps the record. A field the client sends that is
    not one of these is not read, so no role can come from the client."""

    email = serializers.EmailField(max_length=MEMBER_EMAIL_MAX, allow_blank=False,
                                   trim_whitespace=True)
    name = serializers.CharField(max_length=MEMBER_NAME_MAX, required=False,
                                 allow_blank=True, default="", trim_whitespace=True)


def _base():
    """The task board's address, without a trailing slash."""
    return settings.VOLKIT_TASK_BOARD_URL.rstrip("/")


def _post(payload):
    """The board's answer to the write, as JSON.

    Raises when the board is unreachable, answers something we cannot read, or
    answers a shape we did not expect."""
    body = json.dumps(payload).encode()
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if settings.VOLKIT_TASK_BOARD_TOKEN:
        headers["X-Volkit-Token"] = settings.VOLKIT_TASK_BOARD_TOKEN
    req = urllib.request.Request(f"{_base()}{MEMBERS_PATH}", body, method="POST",
                                 headers=headers)
    with whole_answer(), open_secret(req, TIMEOUT) as r:
        return json.load(r)


def _said(error):
    """What the board said, in one line, for the page.

    The board's own message is the useful one: it says which role was not
    found, or that the person is already on the team."""
    if isinstance(error, urllib.error.HTTPError):
        try:
            with whole_answer():
                answer = json.loads(error.read().decode(errors="replace"))
        except (ValueError, OSError):
            answer = {}
        if isinstance(answer, dict) and answer.get("error"):
            return str(answer["error"])
        return f"The task board answered {error.code}."
    return str(error)[:200] or error.__class__.__name__


def _status_of(error, fallback):
    """The status to answer the page with, given the board's own answer.

    A board that refuses — 400, 409 — is the board's answer, and the card
    shows its message: the add did not happen, and the reason is known. A
    board that is down, slow, or answering something unreadable is not an
    answer at all, and the page says the board could not be reached."""
    # 401 and 403 are the board refusing this app's secret, not the person on the page.
    if isinstance(error, urllib.error.HTTPError) and 400 <= error.code < 500 and error.code not in (401, 403):
        return error.code
    return fallback


class MemberAddView(APIView):
    """Put a person on the team. A write is for the editors."""

    permission_classes = [IsAuthenticated]

    def get_permissions(self):
        if self.request.method == "POST":
            return [IsAuthenticated(), IsEditor()]
        return super().get_permissions()

    def post(self, request):
        serializer = MemberAddSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        values = serializer.validated_data
        email = values["email"].strip().lower()

        if not write_open():
            # The board, the secret or the volunteer role unset: the write is
            # closed, and the card hides its button.
            return Response({"error": "Nobody may be added to the team yet."},
                            status=status.HTTP_503_SERVICE_UNAVAILABLE)

        # The role is the volunteer role of this deployment, whatever the
        # client sent: the card adds volunteers only.
        payload = {"email": email, "role": settings.VOLKIT_TASK_BOARD_ROLE}
        if values.get("name"):
            payload["name"] = values["name"]

        try:
            answer = _post(payload)
        except (OSError, ValueError, KeyError) as error:
            log.warning("team add failed: %s", error)
            return Response({"error": _said(error)},
                            status=_status_of(error,
                                              status.HTTP_503_SERVICE_UNAVAILABLE))

        team = answer.get("team") if isinstance(answer, dict) else None
        added = answer.get("added") if isinstance(answer, dict) else None
        if not isinstance(team, dict):
            return Response({"error": "The task board answered something we cannot read."},
                            status=status.HTTP_503_SERVICE_UNAVAILABLE)
        try:
            # The roster is projected the way the read projects it, so the card
            # paints the same shape after an add as when it opens.
            rows = projected(team)
        except ValueError:
            return Response({"error": "The task board answered something we cannot read."},
                            status=status.HTTP_503_SERVICE_UNAVAILABLE)

        # A roster is held for each reader. The person's own and the editor's are
        # the old ones now, so they are let go and read again.
        forget(email)
        forget(request.user.email)

        # The person is on the board. Now they can start here as well: the
        # account is made the same way /people/ makes it, so there is one way
        # to make an account, not two. The board write came first: if it
        # failed, no half-made person was left behind.
        account = ensure_account(email)

        return Response({
            "team": rows,
            "added": added if isinstance(added, dict) else {},
            # The roster as this app shows it, so the card repaints from the
            # answer and does not ask a second time.
            "members": rows["members"],
            # Whether the person can sign in here. The card says it, so an
            # add that did not finish is not a quiet success.
            "account": {"ok": account.ok, "said": account.said},
        }, status=status.HTTP_201_CREATED)


urls = [
    path("members/", MemberAddView.as_view()),
]
