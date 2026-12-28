"""/people/deletions/: where a superuser carries out the account deletions people asked for.

A person asks on /me/data/ (dashboard/mydata.py) and the ask waits as a `DeletionRequest`.
Here a superuser reads it, asks for the public certificates to come down if the person chose
that, and deletes the account. Nothing is deleted before the withdrawal has worked, and no
network call is made inside the transaction that deletes.

The page stops short of gunicorn's 30 seconds: with too little time left for another call to
LinkedTrust it says so, and pressing the button again carries on, since each claim that came
down has had its id cleared."""

import logging
import time
from dataclasses import dataclass

from django.conf import settings
from django.contrib import messages
from django.contrib.admin.models import DELETION, LogEntry
from django.contrib.auth import get_user_model
from django.contrib.auth.views import redirect_to_login
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Count, Sum
from django.http import Http404, HttpResponse, HttpResponseNotAllowed
from django.shortcuts import redirect, render

from . import linkedtrust
from .forget import forget_in_history
from .models import BoardClaim, CertificateRequest, DeletionRequest, TaskClaim

log = logging.getLogger(__name__)

# How long this page may spend taking claims down, in seconds. gunicorn kills a request at 30.
BUDGET = 20
# The least time worth starting a call to LinkedTrust with. With less, stop and say so.
MIN_CALL = 3

clock = time.monotonic


@dataclass
class Outcome:
    done: bool       # the account is deleted
    message: str     # one plain sentence for the superuser


def waiting() -> int:
    """How many requests wait, for the strip on the home page."""
    return DeletionRequest.objects.count()


def withdraw_claims(deletion, deadline) -> str:
    """Take the person's public claims down, one at a time. Returns "" when none is left, else
    the reason it stopped. A claim that came down has its id cleared at once, so a second
    press carries on where this one stopped."""
    rows = list(CertificateRequest.objects.filter(user_id=deletion.user_id)
                .exclude(linkedtrust_claim_id="").order_by("pk"))
    if not rows:
        return ""
    if not linkedtrust.on():
        return "LinkedTrust is not set up here, so the public certificates cannot be withdrawn."
    for n, row in enumerate(rows):
        left = deadline - clock()
        if left < MIN_CALL:
            more = len(rows) - n
            return (f"There was no time to withdraw the last {more} certificate{'' if more == 1 else 's'}. "
                    "Press the button again.")
        try:
            linkedtrust.withdraw(row.linkedtrust_claim_id, timeout=min(linkedtrust.TIMEOUT, left))
        except linkedtrust.LinkedTrustError as error:
            log.warning("a public claim of request %s could not be withdrawn", deletion.pk)
            return f"A public certificate could not be withdrawn: {error}"
        CertificateRequest.objects.filter(pk=row.pk).update(linkedtrust_claim_id="")
    return ""


def carry_out(pk, by) -> Outcome:
    """Delete the account behind request `pk`, for the superuser `by`."""
    deletion = DeletionRequest.objects.select_related("user").filter(pk=pk).first()
    if deletion is None:
        return Outcome(False, "That request is gone: it was cancelled or carried out. Nothing was deleted.")
    if deletion.user_id == by.pk:
        return Outcome(False, "This is your own account. Another superuser deletes it. Nothing was deleted.")
    if deletion.withdraw_claims:
        stopped = withdraw_claims(deletion, clock() + BUDGET)
        if stopped:
            return Outcome(False, f"{stopped} Nothing was deleted.")
    with transaction.atomic():
        # Locked and read again: the person may have cancelled while the claims came down.
        deletion = (DeletionRequest.objects.select_for_update().select_related("user")
                    .filter(pk=pk).first())
        if deletion is None:
            return Outcome(False, "The person cancelled their request meanwhile. Nothing was deleted.")
        user = deletion.user
        # The person's certificates are locked too, so an issue that lands now waits for this
        # transaction. One published after the claims were listed is seen here, and nothing
        # is deleted: the next press withdraws it.
        held = list(CertificateRequest.objects.select_for_update().filter(user_id=user.pk))
        if deletion.withdraw_claims and any(row.linkedtrust_claim_id for row in held):
            return Outcome(False, "A certificate was published meanwhile. Press the button again "
                                  "to withdraw it. Nothing was deleted.")
        User = get_user_model()
        forget_in_history(User.objects.filter(pk=user.pk))
        LogEntry.objects.create(
            user=by, content_type=ContentType.objects.get_for_model(User), object_id=str(user.pk),
            object_repr="a deleted account", action_flag=DELETION, change_message="")
        user.delete()
    log.info("account deleted on request %s by superuser %s", pk, by.pk)
    return Outcome(True, "The account was deleted.")


def places_to_clean() -> list[dict]:
    """The other places that keep the person, for the superuser to clean by hand. A link where
    the address is known."""
    ghost = settings.VOLKIT_GHOST_URL
    return [
        {"name": "CRM", "todo": "close their user", "url": settings.VOLKIT_CRM_URL},
        {"name": "Task board", "todo": "remove them from the project", "url": settings.VOLKIT_TASK_BOARD_URL},
        {"name": "Ghost", "todo": "check for articles they wrote", "url": f"{ghost}/ghost/" if ghost else ""},
    ]


def rows_for(requests) -> list[dict]:
    """What each request holds for the superuser to read, with a fixed number of queries."""
    ids = [r.user_id for r in requests]
    tasks = {r["user"]: r for r in TaskClaim.objects.filter(user__in=ids, completed_at__isnull=False)
             .values("user").annotate(n=Count("pk"), p=Sum("points"))}
    board = {r["user"]: r for r in BoardClaim.objects.filter(user__in=ids, done_at__isnull=False)
             .values("user").annotate(n=Count("pk"), p=Sum("points"))}
    public = {r["user"]: r["n"] for r in CertificateRequest.objects.filter(user__in=ids)
              .exclude(linkedtrust_claim_id="").values("user").annotate(n=Count("pk"))}
    admins = set(settings.VOLKIT_ADMIN_EMAILS)
    rows = []
    for r in requests:
        t, b = tasks.get(r.user_id), board.get(r.user_id)
        rows.append({
            "request": r, "name": r.user.get_full_name(), "email": r.user.email,
            "finished": (t["n"] if t else 0) + (b["n"] if b else 0),
            "points": ((t["p"] if t else 0) or 0) + ((b["p"] if b else 0) or 0),
            "public": public.get(r.user_id, 0),
            "own": False,
            "admin_by_setting": r.user.email.strip().lower() in admins,
        })
    return rows


def deletions_page(request):
    """GET the waiting requests, oldest first; GET ?confirm=<id> asks before one is deleted;
    POST `request_id` deletes it. Superusers only."""
    if not request.user.is_authenticated:
        return redirect_to_login(request.get_full_path(), "/auth/login/")
    if not request.user.is_superuser:
        raise PermissionDenied
    if request.method == "POST":
        try:
            pk = int(request.POST.get("request_id", ""))
        except ValueError:
            return HttpResponse("Unknown request.", status=400, content_type="text/plain; charset=utf-8")
        outcome = carry_out(pk, request.user)
        (messages.success if outcome.done else messages.error)(request, outcome.message)
        return redirect("deletions")
    if request.method not in ("GET", "HEAD"):
        return HttpResponseNotAllowed(["GET", "HEAD", "POST"])
    queue = list(DeletionRequest.objects.select_related("user"))
    rows = rows_for(queue)
    for row in rows:
        row["own"] = row["request"].user_id == request.user.pk
    confirming = None
    asked = request.GET.get("confirm", "")
    if asked:
        confirming = next((row for row in rows if str(row["request"].pk) == asked), None)
        if confirming is None:
            raise Http404
    response = render(request, "dashboard/deletions.html", {
        "title": "Account deletions",
        "rows": rows,
        "confirming": confirming,
        "places": places_to_clean(),
    })
    response["Cache-Control"] = "no-store"
    return response

