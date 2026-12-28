"""The volunteer numbers on /people/progress/: how many people signed in, took a first task,
finished one, and came back after 30 days. Totals only, never a name.

Everything is counted by the database in two queries, however many people there are. The
base is the active volunteers (not staff, not a superuser) with a recorded first sign-in;
the dates come from `VolunteerMilestone`, finishes from the claims, and a return from
`last_login`."""

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.db.models import Count, Exists, F, OuterRef, Q
from django.utils import timezone

from .models import BoardClaim, Identity, TaskClaim

# How long after the first sign-in a later sign-in counts as coming back.
RETURN_DAYS = 30


def volunteers():
    """Active people who are not staff and not a superuser."""
    return get_user_model().objects.filter(is_active=True, is_staff=False, is_superuser=False)


def percent(part: int, whole: int):
    """A whole percent, or None when there is nobody to count."""
    return round(100 * part / whole) if whole else None


def numbers(now=None) -> dict:
    """The counts and percentages, and the people added who never signed in."""
    now = now or timezone.now()
    finished = (Q(Exists(TaskClaim.objects.filter(user=OuterRef("pk"), completed_at__isnull=False)))
                | Q(Exists(BoardClaim.objects.filter(user=OuterRef("pk"), done_at__isnull=False))))
    first = F("milestone__first_signed_in_at")
    window = timedelta(days=RETURN_DAYS)
    base = volunteers().filter(milestone__first_signed_in_at__isnull=False)
    got = base.aggregate(
        signed_in=Count("pk"),
        estimated=Count("pk", filter=Q(milestone__first_sign_in_estimated=True)),
        claimed=Count("pk", filter=Q(milestone__first_claimed_at__isnull=False)),
        finished=Count("pk", filter=finished),
        old_enough=Count("pk", filter=Q(milestone__first_signed_in_at__lte=now - window)),
        returned=Count("pk", filter=Q(last_login__gte=first + window)))
    never = (volunteers().filter(~Exists(Identity.objects.filter(user=OuterRef("pk"))))
             .filter(Q(milestone__isnull=True) | Q(milestone__first_signed_in_at__isnull=True)).count())
    signed_in = got["signed_in"]
    return {
        "signed_in": signed_in,
        "estimated": got["estimated"],
        "claimed": got["claimed"], "claimed_percent": percent(got["claimed"], signed_in),
        "finished": got["finished"], "finished_percent": percent(got["finished"], signed_in),
        "returned": got["returned"], "returned_of": got["old_enough"],
        "returned_percent": percent(got["returned"], got["old_enough"]),
        "never_signed_in": never,
    }
