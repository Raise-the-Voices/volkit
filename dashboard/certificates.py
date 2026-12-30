"""The signed-in person's certificates: what they have earned, and how far they
are on the way to what is next.

Everything here is this app's own record: the onboarding steps they ticked
(OnboardingState), the tasks they finished that count toward a certificate
(TaskClaim and Task.certificate) and their asks for one (CertificateRequest).
Nothing is copied from another system, and nothing is invented: a certificate
that has not been earned is not shown as earned.

A task certificate is a row an admin edits (Certificate): its name and how many
of its tasks a volunteer finishes before they can ask for it. The staff issue it
on /certificates/requests/ and paste the link to it wherever it lives. Issued is
read from the request row and never worked out again, so a task that is archived
or taken back later does not take it away.

A certificate can have levels (Silver, Gold, Platinum) with points each. Then it is not
read by its tasks: the person's level is the highest unlocked one: a level is unlocked when
their points (`points.total`, all finished tasks) reach it, or when its ask was issued. That
is worked out on every read and never stored. Each level is asked for, and issued, on its own:
an issued level stays, an open ask follows the points.
"""

import logging

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import URLValidator
from django.db import IntegrityError, transaction
from django.db.models import Count
from django.shortcuts import get_object_or_404
from django.urls import path
from django.utils import timezone
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from . import linkedtrust, points
from .inputs import storable
from .models import (CERT_LINK_MAX, CERT_REASON_MAX, LEVEL_LABELS, LEVELS, Certificate,
                     CertificateRequest, OnboardingState, TaskClaim)
from .net import app_origin
from .onboarding import onboarding
from .security import IsEditor

log = logging.getLogger(__name__)

# The name the onboarding certificate is known by.
VOLUNTEER_NAME = "Volunteer, Raise the Voices"


def _onboarding_certificate(user):
    """The onboarding certificate: what it is, and whether it is earned.

    The date is the moment the person finished the list, from this app's own
    row. Nothing is issued for it.

    The words are the ones the onboarding list itself uses, so the two cards
    that say this say the same thing."""
    facts = onboarding(user)
    certificate = facts["certificate"]
    ready = bool(certificate["ready"])
    state = OnboardingState.objects.filter(user=user).first()
    earned_at = state.completed_at.isoformat() if (ready and state and state.completed_at) else None
    return {
        "id": "volunteer",
        "name": VOLUNTEER_NAME,
        "state": "earned" if ready else "in_progress",
        "note": certificate["words"],
        "earned_at": earned_at,
        "progress": facts["done"],
        "target": facts["total"],
    }


def certificate_progress(user, certificate):
    """How many of the certificate's tasks this person has finished, and how many
    it takes.

    Only the tasks that point at the certificate count, and only the ones that
    are done: a certificate is for work that was finished, not for work that was
    taken on."""
    done = TaskClaim.objects.filter(
        user=user, task__certificate=certificate, completed_at__isnull=False).count()
    return {"done": min(done, certificate.tasks_required), "target": certificate.tasks_required}


def current_level(certificate, total):
    """The highest level of a certificate that `total` points reach, or None.

    A level is reached when the total is at least its threshold. A certificate
    with no levels has none."""
    reached = [name for name, needed in certificate.thresholds if total >= needed]
    return reached[-1] if reached else None


def _words(state, certificate):
    """What a task certificate's row says about itself."""
    n = certificate.tasks_required
    tasks = f"{n} task" if n == 1 else f"{n} tasks"
    if state == "issued":
        return "Issued by the team."
    if state == "requested":
        return "Asked for. The team will issue it."
    if state == "ready":
        return f"You finished {tasks}. You can ask for it now."
    return certificate.description or f"Finish {tasks} to ask for it."


def _task_certificate(certificate, done, request):
    """One task certificate: how far along it is, and where the ask stands."""
    turned_down = request if request is not None and request.rejected_at else None
    if turned_down:
        request = None
    if request is not None:
        state = "issued" if request.issued_at else "requested"
    elif done >= certificate.tasks_required:
        state = "ready"
    else:
        state = "in_progress"
    row = {
        "id": certificate.slug,
        "name": certificate.name,
        "state": state,
        "note": _words(state, certificate),
        "earned_at": None,
        "progress": min(done, certificate.tasks_required),
        "target": certificate.tasks_required,
    }
    if turned_down:
        row["rejected"] = {"reason": turned_down.reject_reason}
    if state == "issued":
        row["issued_at"] = request.issued_at.isoformat()
        row["link"] = request.link
    return row


def _names(labels):
    """"Silver", "Silver and Gold", "Silver, Gold and Platinum"."""
    return labels[0] if len(labels) == 1 else ", ".join(labels[:-1]) + " and " + labels[-1]


def _level_words(state, certificate, ready, needed):
    """What a row with levels says about itself. `ready` is the names of the levels the
    person can ask for now."""
    if state == "issued":
        return "Issued by the team."
    if state == "requested":
        return "Asked for. The team will issue it."
    if state == "ready":
        return f"You can ask for {_names(ready)} now."
    return certificate.description or f"Earn {needed} points to reach Silver."


def _level_state(asked, name, needed, total):
    """Where one level stands. An issued level is issued whatever the points say; an open
    ask follows the points: below the threshold the level is locked again, and `requested`
    again when the points come back. The ask row itself is never touched."""
    request = asked.get(name)
    if request is not None and request.issued_at:
        return "issued"
    if request is not None and request.rejected_at:
        request = None
    if total < needed:
        return "locked"
    return "ready" if request is None else "requested"


def _level_certificate(certificate, total, asked):
    """One certificate with levels: where the person's points put them, and where the ask
    for each level stands.

    Each level is its own. A level is unlocked when the points reach it, or when its ask
    was issued: an issued level never goes away, an open ask follows the points. Worked out
    from the points each time and never stored. `asked` is the person's requests for this
    certificate, by level."""
    thresholds = certificate.thresholds
    levels = []
    for name, needed in thresholds:
        entry = {"level": name, "level_label": LEVEL_LABELS[name], "points": needed,
                 "state": _level_state(asked, name, needed, total)}
        if entry["state"] == "issued":
            entry["issued_at"] = asked[name].issued_at.isoformat()
            entry["link"] = asked[name].link
        elif name in asked and asked[name].rejected_at:
            entry["rejected"] = {"reason": asked[name].reject_reason}
        elif entry["state"] == "locked" and name in asked:
            # An open ask whose points went back down: the ask is kept, and the card says
            # so, or the person sees their request vanish with no word of why.
            entry["asked"] = True
        levels.append(entry)
    unlocked = [e["level"] for e in levels if total >= e["points"] or e["state"] == "issued"]
    level = unlocked[-1] if unlocked else None
    # What is next is above the highest level the person holds: a person with Gold issued is
    # counted toward Platinum, never "toward Silver".
    top = max((i for i, e in enumerate(levels) if e["level"] in unlocked), default=-1)
    after = [e["level"] for e in levels[top + 1:]]
    next_level = after[0] if after else None
    target = dict(thresholds)[next_level or LEVELS[-1]]
    state = "in_progress"
    for wanted in ("ready", "requested", "issued"):
        if any(e["state"] == wanted for e in levels):
            state = wanted
            break
    ready = [e["level_label"] for e in levels if e["state"] == "ready"]
    row = {
        "id": certificate.slug,
        "name": certificate.name,
        "state": state,
        "note": _level_words(state, certificate, ready, thresholds[0][1]),
        "earned_at": None,
        "progress": total,
        "target": target,
        "level": level,
        "level_label": LEVEL_LABELS[level] if level else None,
        "next_level": next_level,
        "levels": levels,
        "history": [
            {"level": name, "level_label": LEVEL_LABELS[name],
             "issued_at": asked[name].issued_at.isoformat(), "link": asked[name].link}
            for name in LEVELS if name != level and name in asked and asked[name].issued_at],
    }
    issued = [e for e in levels if e["state"] == "issued"]
    if issued:
        row["issued_at"] = issued[-1]["issued_at"]
        row["link"] = issued[-1]["link"]
    return row


def _shown_by_its_row(request):
    """Whether the certificate's own row shows this ask: the certificate is offered, and is
    still counted the way it was then, by levels or by tasks."""
    certificate = request.certificate
    return certificate.active and bool(certificate.thresholds) == bool(request.level)


def _kept_certificate(request):
    """The row of an issued certificate that the certificate's own row no longer shows: it was
    switched off, or was given levels, or lost them, after this was issued. What was issued
    stays the person's, with its link; there is nothing left to ask for or to count."""
    level = LEVEL_LABELS.get(request.level, "")
    name = request.certificate.name
    return {
        "id": f"{request.certificate.slug}:{request.level or 'issued'}",
        "name": f"{name} ({level})" if level else name,
        "state": "issued",
        "note": _words("issued", request.certificate),
        "earned_at": None,
        "progress": 1,
        "target": 1,
        "issued_at": request.issued_at.isoformat(),
        "link": request.link,
    }


def toward(user, certificate) -> str:
    """How far the person is from the certificate, in the certificate's own terms, as the
    card's counter says it: "1 point to Gold" for one with levels, "2 of 5 done" for one
    counted by its tasks. Nothing when there is no level left to reach.

    The numbers are the row's own (`_level_certificate`, `certificate_progress`), so a
    task's page and the card cannot disagree. A page that names one certificate asks
    here; the card's list is `certificates()`."""
    if not certificate.thresholds:
        progress = certificate_progress(user, certificate)
        return f"{progress['done']} of {progress['target']} done"
    asked = {r.level: r for r in CertificateRequest.objects.filter(user=user, certificate=certificate)}
    row = _level_certificate(certificate, points.total(user), asked)
    if not row["next_level"]:
        return ""
    left = max(row["target"] - row["progress"], 0)
    return f"{left} point{'' if left == 1 else 's'} to {LEVEL_LABELS[row['next_level']]}"


def certificates(user):
    """The person's certificates, and whether there is anything to show.

    The onboarding certificate first, then one row for each active certificate, then
    what was issued and those rows no longer show (`_kept_certificate`).
    Nothing to show is nothing to show: a person who has not started anything
    and has asked for nothing gets no card, and the card hides."""
    counts = dict(
        TaskClaim.objects.filter(user=user, completed_at__isnull=False, task__certificate__isnull=False)
        .values_list("task__certificate").annotate(n=Count("id")))
    # One query for the person's asks, one for their points: a certificate with levels
    # reads both from memory.
    requests, by_level, earlier = {}, {}, []
    for r in CertificateRequest.objects.filter(user=user).select_related("certificate"):
        if r.issued_at and not _shown_by_its_row(r):
            earlier.append(r)
        by_level.setdefault(r.certificate_id, {})[r.level] = r
        if r.level == "":
            requests[r.certificate_id] = r
    total = None
    kept = set()
    rows = [_onboarding_certificate(user)]
    for certificate in Certificate.objects.filter(active=True):
        if certificate.thresholds:
            if total is None:
                total = points.total(user)
            rows.append(_level_certificate(certificate, total, by_level.get(certificate.id, {})))
            if by_level.get(certificate.id):
                # An ask, open or issued, keeps the row on the page whatever the points say now.
                kept.add(certificate.slug)
        else:
            rows.append(_task_certificate(
                certificate, counts.get(certificate.id, 0), requests.get(certificate.id)))
            if certificate.id in requests:
                kept.add(certificate.slug)
    rows += [_kept_certificate(r) for r in sorted(earlier, key=lambda r: r.issued_at)]
    if all(row["progress"] == 0 and row["state"] not in ("requested", "issued")
           and row["id"] not in kept for row in rows):
        return []
    return rows


def open_requests() -> int:
    """How many asks for a certificate the staff have not issued yet.

    The one definition of the number: the nav bar's account menu and the staff's
    card on the dashboard both say it, so they cannot disagree."""
    return CertificateRequest.objects.filter(issued_at__isnull=True, rejected_at__isnull=True).count()


class CertificatesView(APIView):
    """The signed-in person's own certificates. Nobody else's."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response({"certificates": certificates(request.user), "linkedtrust": linkedtrust.on()})


def _row_of(user, certificate):
    """The person's row for one certificate, as the list gives it."""
    return next(row for row in certificates(user) if row["id"] == certificate.slug)


class CertificateRequestView(APIView):
    """POST that the signed-in person asks for a certificate.

    The server decides whether they may: the certificate is offered, they have
    finished the tasks it takes, and they have not asked before. One ask per
    person and certificate, open or issued.

    A certificate with levels is asked for one level at a time. The body may name the
    level (`{"level": "silver"|"gold"|"platinum"}`): it is allowed when the person's points
    reach it, and each level is asked once. With no body the server picks the highest level
    the points reach. A body on a certificate without levels is ignored."""

    permission_classes = [IsAuthenticated]

    def post(self, request, slug):
        certificate = get_object_or_404(Certificate, slug=slug, active=True)
        level = ""
        if certificate.thresholds:
            body = request.data if isinstance(request.data, dict) else {}
            if "level" in body:
                level = body["level"]
                if not isinstance(level, str) or level not in LEVELS:
                    return Response({"level": "Use silver, gold or platinum."}, status=400)
                if CertificateRequest.objects.filter(
                        user=request.user, certificate=certificate, level=level,
                        rejected_at__isnull=True).exists():
                    return Response({"detail": "You have already asked for this certificate."}, status=409)
                if points.total(request.user) < dict(certificate.thresholds)[level]:
                    return Response(
                        {"detail": f"Earn the points for {LEVEL_LABELS[level]} before you ask for it."},
                        status=409)
            else:
                level = current_level(certificate, points.total(request.user))
                if level is None:
                    return Response({"detail": "Earn the points for Silver before you ask for it."}, status=409)
        if CertificateRequest.objects.filter(user=request.user, certificate=certificate, level=level,
                                             rejected_at__isnull=True).exists():
            return Response({"detail": "You have already asked for this certificate."}, status=409)
        if not level and certificate_progress(request.user, certificate)["done"] < certificate.tasks_required:
            return Response({"detail": "Finish the tasks it takes before you ask for it."}, status=409)
        try:
            with transaction.atomic():
                # Turned down before: the same row is open again, asked now.
                reopened = CertificateRequest.objects.filter(
                    user=request.user, certificate_id=certificate.pk, level=level,
                    rejected_at__isnull=False).update(
                    rejected_at=None, rejected_by=None, reject_reason="", requested_at=timezone.now())
                if not reopened:
                    CertificateRequest.objects.create(user=request.user, certificate=certificate, level=level)
        except IntegrityError:
            # Two presses at the same time: the other one made the row.
            return Response({"detail": "You have already asked for this certificate."}, status=409)
        return Response(_row_of(request.user, certificate), status=201)


def clean_link(value):
    """The link the staff paste: http or https, one line, within the model's limit.
    Returns the link, or raises ValidationError with what is wrong."""
    if not isinstance(value, str) or not value.strip():
        raise ValidationError("Paste the link to the certificate.")
    value = value.strip()
    if len(value) > CERT_LINK_MAX:
        raise ValidationError(f"At most {CERT_LINK_MAX} characters.")
    try:
        if not storable(value):
            raise ValidationError("not a link")
        URLValidator(schemes=["http", "https"])(value)
    except ValidationError:
        raise ValidationError("Use a link that starts with http:// or https://.")
    return value


class CertificateIssueView(APIView):
    """POST to issue an open request: the staff's link, or a public claim on LinkedTrust.

    With a link, the link is the only thing kept: nothing is uploaded or copied. With no
    link, and LinkedTrust set up (`linkedtrust.on()`), one claim is published there and its
    public page is the link. With no link and LinkedTrust off, the link is required, as it
    always was. Issued is a fact that is written once; a second issue is refused."""

    permission_classes = [IsAuthenticated, IsEditor]

    def post(self, request, pk):
        asked = get_object_or_404(CertificateRequest.objects.select_related("user", "certificate"), pk=pk)
        body = request.data if isinstance(request.data, dict) else {}
        given = body.get("link")
        publishing = linkedtrust.on() and (given is None or (isinstance(given, str) and not given.strip()))
        claim_id = ""
        if not publishing:
            try:
                link = clean_link(given)
            except ValidationError as error:
                return Response({"link": error.messages[0]}, status=400)
        if asked.issued_at:
            return Response({"detail": "This certificate was already issued."}, status=409)
        if asked.rejected_at:
            return Response({"detail": "This request was turned down."}, status=409)
        if publishing:
            # The call to LinkedTrust is made outside any lock. Two presses at once publish
            # the same claim (LinkedTrust names the first one again), and one of them wins below.
            try:
                claim_id, link = linkedtrust.publish(
                    asked, settings.VOLKIT_PUBLIC_URL or app_origin(request))
            except linkedtrust.LinkedTrustError as error:
                return Response({"detail": str(error)}, status=502)
        # One statement decides who issued it: only an open row is changed. If it changes
        # nothing, someone else issued it; a published claim is left alone, as theirs may be it.
        issued = CertificateRequest.objects.filter(
            pk=asked.pk, issued_at__isnull=True, rejected_at__isnull=True).update(
            issued_at=timezone.now(), issued_by=request.user, link=link, linkedtrust_claim_id=claim_id)
        if not issued:
            if claim_id and not CertificateRequest.objects.filter(pk=asked.pk).exists():
                return self.account_deleted(claim_id)
            return Response({"detail": "This certificate was already issued."}, status=409)
        asked.refresh_from_db()
        return Response({"id": asked.id, "issued_at": asked.issued_at.isoformat(), "link": asked.link,
                         "linkedtrust": bool(claim_id)})


    @staticmethod
    def account_deleted(claim_id):
        """The row went while the claim was being published: the account was deleted, so the
        claim was never recorded. It comes down at once, whatever the person chose, since
        nothing says it was issued."""
        try:
            linkedtrust.withdraw(claim_id)
        except linkedtrust.LinkedTrustError:
            log.warning("a claim published for a deleted account is still public: %s", claim_id)
            return Response({"detail": "The account was deleted, so nothing was issued. "
                                       f"The claim {claim_id} is still public on LinkedTrust and "
                                       "could not be withdrawn."}, status=409)
        return Response({"detail": "The account was deleted, so nothing was issued."}, status=409)


class CertificateRejectView(APIView):
    """POST to turn an open request down, with the reason the person reads.

    Nothing they earned is taken away, and they may ask again."""

    permission_classes = [IsAuthenticated, IsEditor]

    def post(self, request, pk):
        asked = get_object_or_404(CertificateRequest, pk=pk)
        body = request.data if isinstance(request.data, dict) else {}
        reason = body.get("reason", "")
        if not isinstance(reason, str) or not reason.strip():
            return Response({"detail": "Write why it is rejected."}, status=400)
        if len(reason.strip()) > CERT_REASON_MAX:
            return Response({"detail": f"Write at most {CERT_REASON_MAX} characters."}, status=400)
        if not storable(reason):
            return Response({"detail": "The reason holds a character that cannot be kept."}, status=400)
        # One statement decides it: only an open row is changed.
        done = CertificateRequest.objects.filter(
            pk=asked.pk, issued_at__isnull=True, rejected_at__isnull=True).update(
            rejected_at=timezone.now(), rejected_by=request.user, reject_reason=reason.strip())
        if not done:
            return Response({"detail": "This request is not open."}, status=409)
        return Response({"id": asked.pk, "rejected": True})


urls = [
    path("me/certificates/", CertificatesView.as_view()),
    path("me/certificates/<slug:slug>/request/", CertificateRequestView.as_view()),
    path("certificates/requests/<int:pk>/issue/", CertificateIssueView.as_view()),
    path("certificates/requests/<int:pk>/reject/", CertificateRejectView.as_view()),
]
