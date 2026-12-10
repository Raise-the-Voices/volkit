"""The signed-in person's certificates: what they have earned, and how far they
are on the way to what is next.

Everything here is this app's own record: the onboarding steps they ticked
(OnboardingState) and the tasks they took on that count toward a certificate
(TaskClaim and Task). Nothing is copied from another system, and nothing is
invented: a certificate that has not been earned is not shown as earned.

The credentials themselves are issued through LinkedTrust, and this app holds no
record of one. The card says what this app knows — what has been earned, and how
far along the next one is — and offers no link to a credential that does not
exist here.
"""

from django.urls import path
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import OnboardingState, TaskClaim
from .onboarding import onboarding

# The number of case tasks that earn the Case Advocate certificate.
CASE_ADVOCATE_TASKS = 5

# The name the onboarding certificate is known by.
VOLUNTEER_NAME = "Volunteer, Raise the Voices"


def _onboarding_certificate(user):
    """The onboarding certificate: what it is, and whether it is earned.

    The date is the moment the person finished the list, from this app's own
    row. It is when they earned it, not when it was issued: the issuing is a
    step a human takes in the volunteer Slack."""
    facts = onboarding(user)
    ready = bool(facts["certificate"]["ready"])
    state = OnboardingState.objects.filter(user=user).first()
    earned_at = state.updated_at.isoformat() if (ready and state) else None
    if ready:
        note = "All steps done. The certificate is issued in the volunteer Slack."
    else:
        left = facts["certificate"]["remaining"]
        note = ("One step to go. Finish the list to earn it."
                if left == 1 else f"{left} steps to go. Finish the list to earn it.")
    return {
        "id": "volunteer",
        "name": VOLUNTEER_NAME,
        "state": "earned" if ready else "in_progress",
        "note": note,
        "earned_at": earned_at,
        "progress": facts["done"],
        "target": facts["total"],
    }


def case_advocate_progress(user):
    """How many of the Case Advocate tasks this person has done, and how many there are.

    Only the tasks that count toward a certificate count here, and only the ones
    that are done: a certificate is for work that was finished, not for work
    that was taken on."""
    done = TaskClaim.objects.filter(
        user=user, task__counts_toward_certificate=True,
        completed_at__isnull=False).count()
    return {"done": min(done, CASE_ADVOCATE_TASKS), "target": CASE_ADVOCATE_TASKS}


def _case_advocate_certificate(user):
    """The Case Advocate certificate: how many of its tasks the person has done."""
    progress = case_advocate_progress(user)
    return {
        "id": "case-advocate",
        "name": "Case Advocate",
        "state": "earned" if progress["done"] >= CASE_ADVOCATE_TASKS else "in_progress",
        "note": f"Earned by completing {CASE_ADVOCATE_TASKS} case tasks.",
        "earned_at": None,
        "progress": progress["done"],
        "target": progress["target"],
    }


def certificates(user):
    """The person's certificates, and whether there is anything to show.

    Nothing to show is nothing to show: a person who has not started anything
    gets no card, and the card hides."""
    rows = [_onboarding_certificate(user), _case_advocate_certificate(user)]
    if all(row["progress"] == 0 for row in rows):
        return []
    return rows


class CertificatesView(APIView):
    """The signed-in person's own certificates. Nobody else's."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response({"certificates": certificates(request.user)})


urls = [
    path("me/certificates/", CertificatesView.as_view()),
]
