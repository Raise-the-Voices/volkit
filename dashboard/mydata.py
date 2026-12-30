"""The "Your data" page: what this app keeps about the signed-in person, a download of it,
and a request for their account to be deleted.

A page, not an API: plain forms and CSRF, no script. Everything here acts on `request.user`
and on nothing a browser names, and reads this app's own tables only: no call to Ghost,
Taiga, the CRM or LinkedTrust. Deleting is not done here. The person asks, and may cancel
while it waits; a superuser carries it out (dashboard/deletions.py)."""

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.views import redirect_to_login
from django.db.models import Count, Q
from django.http import HttpResponse, HttpResponseNotAllowed
from django.shortcuts import redirect, render

from . import linkedtrust, points
from .models import (LEVEL_LABELS, BoardClaim, CertificateRequest, CompanyAskDraft, CompanyAskShare,
                     DashLayout, DeletionRequest, Identity, OnboardingState, PostShare, TaskClaim, VolunteerMilestone)
from .onboarding import web_url
from .people import board_on, crm_on

def kept(user) -> dict:
    """What is kept about this person, as counts for the page. A few queries, none per row."""
    tasks = TaskClaim.objects.filter(user=user).aggregate(
        all=Count("pk"), done=Count("pk", filter=Q(completed_at__isnull=False)))
    board = BoardClaim.objects.filter(user=user).aggregate(
        all=Count("pk"), done=Count("pk", filter=Q(done_at__isnull=False)))
    onboarding = OnboardingState.objects.filter(user=user).first()
    milestone = VolunteerMilestone.objects.filter(user=user).first()
    return {
        "name": user.get_full_name(),
        "email": user.email,
        "joined": user.date_joined,
        "last_sign_in": user.last_login,
        "sign_in_ids": list(Identity.objects.filter(user=user).order_by("pk").values_list("sub", flat=True)),
        "first_signed_in": milestone.first_signed_in_at if milestone else None,
        "first_sign_in_estimated": bool(milestone and milestone.first_sign_in_estimated),
        "first_claimed": milestone.first_claimed_at if milestone else None,
        "task_claims": tasks["all"], "task_claims_done": tasks["done"],
        "board_claims": board["all"], "board_claims_done": board["done"],
        "points": points.total(user),
        "certificate_requests": CertificateRequest.objects.filter(user=user).count(),
        "post_shares": PostShare.objects.filter(user=user).count(),
        "drafts": CompanyAskDraft.objects.filter(user=user).count(),
        "asks_sent": CompanyAskShare.objects.filter(user=user).count(),
        "layouts": DashLayout.objects.filter(user=user).count(),
        "steps": len(onboarding.done) if onboarding else 0,
    }


def public_claims(user) -> list[dict]:
    """The person's certificates that were published on LinkedTrust and not yet withdrawn:
    the name of each and the link where it is public."""
    rows = (CertificateRequest.objects.filter(user=user).exclude(linkedtrust_claim_id="")
            .select_related("certificate").order_by("requested_at", "pk"))
    return [{"name": r.certificate.name, "level": LEVEL_LABELS.get(r.level, ""), "link": r.link} for r in rows]


def other_places() -> list[str]:
    """What this deletion does not reach, in the words the page uses. The CRM and the task
    board only where they are set up: naming a system this app does not use would be made up."""
    places = ["your LinkedTrust account"]
    if crm_on():
        places.append("your user in the CRM")
    if board_on():
        places.append("your membership of the task board")
    places.append("the articles you wrote on the site's Ghost")
    return places


def pending(user):
    return DeletionRequest.objects.filter(user=user).first()


def cancel(user) -> str:
    """Take the person's request back, and what the page says of it. The certificates come down
    one at a time before the account goes, so some may be down already when a request that
    asked for it is cancelled: their rows still hold the public link, and no claim id."""
    down = (CertificateRequest.objects.filter(user=user, linkedtrust_claim_id="",
                                              link__startswith=linkedtrust.share_url("")).exists())
    asked = pending(user)
    withdrawn = bool(asked and asked.withdraw_claims and down)
    DeletionRequest.objects.filter(user=user).delete()
    if withdrawn:
        return ("Your request was cancelled and your account stays. Public certificates that were already "
                "withdrawn from LinkedTrust stay withdrawn, so their links no longer open.")
    return "Your request was cancelled. Nothing was deleted."


def data_page(request):
    """GET: the page. POST `action=request` asks for the account's deletion, `action=cancel`
    takes the ask back. Both act on the signed-in person and on nobody else."""
    if not request.user.is_authenticated:
        return redirect_to_login(request.get_full_path(), "/auth/login/")
    error = ""
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "request":
            if request.POST.get("confirm") != "on":
                error = "Tick the box to say you understand this cannot be undone."
            else:
                # A second press finds the row and changes nothing, so the choice made first stands.
                withdraw = request.POST.get("withdraw") == "on" and bool(public_claims(request.user))
                _, made = DeletionRequest.objects.get_or_create(
                    user=request.user, defaults={"withdraw_claims": withdraw})
                messages.info(request, "Your request was sent." if made else "Your request was already sent.")
        elif action == "cancel":
            messages.info(request, cancel(request.user))
        else:
            return HttpResponse("Unknown action.", status=400, content_type="text/plain; charset=utf-8")
        if not error:
            return redirect("my-data")
    elif request.method not in ("GET", "HEAD"):
        return HttpResponseNotAllowed(["GET", "HEAD", "POST"])
    response = render(request, "dashboard/my_data.html", {
        "title": "Your data",
        "kept": kept(request.user),
        "claims": public_claims(request.user),
        "pending": pending(request.user),
        "others": other_places(),
        "privacy_url": web_url(settings.VOLKIT_PRIVACY_URL),
        "error": error,
    }, status=400 if error else 200)
    response["Cache-Control"] = "no-store"
    return response
