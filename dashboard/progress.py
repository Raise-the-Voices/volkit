"""The volunteer numbers on /people/progress/: how many people signed in, took a first task,
finished one, and came back after 30 days. Who they are is dashboard/followup.py.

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


def signed_in():
    """The base: the volunteers with a recorded first sign-in."""
    return volunteers().filter(milestone__first_signed_in_at__isnull=False)


def never_signed_in():
    """The people an account was made for who have not signed in. They are outside the base."""
    return (volunteers().filter(~Exists(Identity.objects.filter(user=OuterRef("pk"))))
            .filter(Q(milestone__isnull=True) | Q(milestone__first_signed_in_at__isnull=True)))


# What each number asks of a person in the base. The count and the list of the people behind it
# (dashboard/followup.py) both read these, so they cannot disagree.
CLAIMED = Q(milestone__first_claimed_at__isnull=False)
FINISHED = (Q(Exists(TaskClaim.objects.filter(user=OuterRef("pk"), completed_at__isnull=False)))
            | Q(Exists(BoardClaim.objects.filter(user=OuterRef("pk"), done_at__isnull=False))))
RETURNED = Q(last_login__gte=F("milestone__first_signed_in_at") + timedelta(days=RETURN_DAYS))


def percent(part: int, whole: int):
    """A whole percent, or None when there is nobody to count."""
    return round(100 * part / whole) if whole else None


def numbers(now=None) -> dict:
    """The counts and percentages, and the people added who never signed in."""
    now = now or timezone.now()
    window = timedelta(days=RETURN_DAYS)
    got = signed_in().aggregate(
        signed_in=Count("pk"),
        estimated=Count("pk", filter=Q(milestone__first_sign_in_estimated=True)),
        claimed=Count("pk", filter=CLAIMED),
        finished=Count("pk", filter=FINISHED),
        old_enough=Count("pk", filter=Q(milestone__first_signed_in_at__lte=now - window)),
        returned=Count("pk", filter=RETURNED))
    base = got["signed_in"]
    return {
        "signed_in": base,
        "estimated": got["estimated"],
        "claimed": got["claimed"], "claimed_percent": percent(got["claimed"], base),
        "finished": got["finished"], "finished_percent": percent(got["finished"], base),
        "returned": got["returned"], "returned_of": got["old_enough"],
        "returned_percent": percent(got["returned"], got["old_enough"]),
        "never_signed_in": never_signed_in().count(),
    }
