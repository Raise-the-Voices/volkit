"""The download on the "Your data" page: everything this app keeps about the signed-in person,
as one JSON file.

A page view and not an /api/ endpoint: it answers a GET from the signed-in person only, and no
CORS header is sent for it, so no other site can read it. It reads this app's own tables and
acts on `request.user` alone."""

import json

from django.contrib.auth import get_user_model
from django.contrib.auth.views import redirect_to_login
from django.core.serializers.json import DjangoJSONEncoder
from django.http import HttpResponse, HttpResponseNotAllowed
from django.utils import timezone

from . import points
from .models import (BoardClaim, CertificateRequest, CompanyAskDraft, CompanyAskShare, DashLayout, Identity,
                     OnboardingState, PostShare, TaskClaim, VolunteerMilestone)
from .mydata import other_places, pending

# Every relation that points at the account, and what the download does with it. A relation
# is either a key of the file or left out with a reason. tests/test_my_data_download.py walks
# the user model's relations and fails on one that is in neither, so a table added later is
# not forgotten without a word.
EXPORTED = {
    "dashboard.Identity.user": "identities",
    "dashboard.OnboardingState.user": "onboarding",
    "dashboard.DashLayout.user": "dashboard_layouts",
    "dashboard.TaskClaim.user": "task_claims",
    "dashboard.BoardClaim.user": "board_claims",
    "dashboard.CertificateRequest.user": "certificate_requests",
    "dashboard.PostShare.user": "post_shares",
    "dashboard.CompanyAskDraft.user": "company_ask_drafts",
    "dashboard.CompanyAskShare.user": "company_ask_shares",
    "dashboard.DeletionRequest.user": "deletion_request",
    "dashboard.VolunteerMilestone.user": "milestones",
}
EXCLUDED = {
    "dashboard.CertificateRequest.issued_by": "Another person's request: this account only issued it.",
    "dashboard.CertificateRequest.rejected_by": "Another person's request: this account only turned it down.",
    "admin.LogEntry.user": "The admin's history of what staff changed: it is about other records.",
    "auth.User_groups.user": "The access an admin gave. The file says only whether the account is staff.",
    "auth.User_user_permissions.user": "The access an admin gave. The file says only whether the account is staff.",
}

NOT_HERE = "Not read for this file, because other systems hold them: "


def relations() -> set[str]:
    """The user model's relations as "app.Model.field", the form EXPORTED and EXCLUDED use."""
    return {f"{rel.related_model._meta.label}.{rel.field.name}"
            for rel in get_user_model()._meta.get_fields(include_hidden=True)
            if rel.auto_created and not rel.concrete and (rel.one_to_many or rel.one_to_one)}


def export(user) -> dict:
    """Everything this app keeps about one person, as plain data. Only this person's rows are
    read, and only this app's tables."""
    onboarding = OnboardingState.objects.filter(user=user).first()
    deletion = pending(user)
    milestone = VolunteerMilestone.objects.filter(user=user).first()
    claims = TaskClaim.objects.filter(user=user).select_related("task").order_by("created_at", "pk")
    certificates = (CertificateRequest.objects.filter(user=user).select_related("certificate")
                    .order_by("requested_at", "pk"))
    shares = PostShare.objects.filter(user=user).select_related("post").order_by("created_at", "pk")
    drafts = CompanyAskDraft.objects.filter(user=user).select_related("ask").order_by("updated_at", "pk")
    sent = CompanyAskShare.objects.filter(user=user).select_related("ask").order_by("created_at", "pk")
    return {
        "account": {
            "name": user.get_full_name(), "email": user.email, "username": user.get_username(),
            "joined": user.date_joined, "last_sign_in": user.last_login, "is_staff": user.is_staff,
        },
        "identities": [{"issuer": i.issuer, "sub": i.sub}
                       for i in Identity.objects.filter(user=user).order_by("pk")],
        "onboarding": None if onboarding is None else {
            "steps_done": onboarding.done, "completed_at": onboarding.completed_at,
            "ticked_at": onboarding.ticked_at, "tour_seen_at": onboarding.tour_seen_at,
            "notifications_seen_at": onboarding.notifications_seen_at,
            "all_cards_at": onboarding.all_cards_at, "updated_at": onboarding.updated_at,
        },
        "dashboard_layouts": [{"dashboard": d.dashboard, "layout": d.layout, "updated_at": d.updated_at}
                              for d in DashLayout.objects.filter(user=user).order_by("dashboard")],
        "task_claims": [{"task": c.task.title, "claimed_at": c.created_at, "completed_at": c.completed_at,
                         "points": c.points} for c in claims],
        "board_claims": [{"item": c.item, "title": c.title, "claimed_at": c.claimed_at, "done_at": c.done_at,
                          "points": c.points}
                         for c in BoardClaim.objects.filter(user=user).order_by("claimed_at", "pk")],
        "points_total": points.total(user),
        "certificate_requests": [{
            "certificate": r.certificate.name, "level": r.level, "requested_at": r.requested_at,
            "issued_at": r.issued_at, "link": r.link, "rejected_at": r.rejected_at,
            "reject_reason": r.reject_reason, "linkedtrust_claim_id": r.linkedtrust_claim_id,
        } for r in certificates],
        "post_shares": [{"post": s.post.summary if s.post else None, "ghost_id": s.ghost_id,
                         "shared_at": s.created_at} for s in shares],
        "company_ask_drafts": [{"company": d.ask.company, "text": d.text, "updated_at": d.updated_at}
                               for d in drafts],
        "company_ask_shares": [{"company": s.ask.company, "shared_at": s.created_at} for s in sent],
        "deletion_request": None if deletion is None else {
            "requested_at": deletion.requested_at, "withdraw_claims": deletion.withdraw_claims},
        "milestones": None if milestone is None else {
            "first_signed_in_at": milestone.first_signed_in_at,
            "first_sign_in_estimated": milestone.first_sign_in_estimated,
            "first_claimed_at": milestone.first_claimed_at},
        "not_in_this_file": NOT_HERE + ", ".join(other_places()) + ".",
    }


def download(request):
    """The person's data as one JSON file."""
    if not request.user.is_authenticated:
        return redirect_to_login(request.get_full_path(), "/auth/login/")
    if request.method not in ("GET", "HEAD"):
        return HttpResponseNotAllowed(["GET", "HEAD"])
    body = json.dumps(export(request.user), cls=DjangoJSONEncoder, indent=2, ensure_ascii=False)
    response = HttpResponse(body + "\n", content_type="application/json; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="my-data-{timezone.localdate().isoformat()}.json"'
    response["Cache-Control"] = "no-store"
    return response

