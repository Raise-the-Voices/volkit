"""The people on /people/progress/: who is behind each number, and who needs a follow-up.

A group is a rule, an order and the words the page says about it. The groups behind the numbers
read the rules of dashboard/progress.py. The three follow-up groups are written here: people who
are new and to be welcomed, people who signed in and never took a task, and people who took one
and have not signed in for a while.
Nothing is stored and nobody is written to: the staff read the list and decide."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta
from urllib.parse import quote

from django.db.models import Count, Exists, F, OuterRef, Q
from django.db.models.functions import Coalesce
from django.utils import timezone

from . import progress
from .models import DeletionRequest

# A new person hears from somebody of the team within this long of their first sign-in.
WELCOME_HOURS = 48
# How long after the first sign-in a person with no task is worth a word.
NOT_STARTED_DAYS = 7
# How long without a sign-in a person who took a task is taken to have stopped. A session lasts
# three days, so the last visit can be up to three days later than the last sign-in.
STOPPED_DAYS = 21

FIRST_SEEN = F("milestone__first_signed_in_at")
LAST_SEEN = Coalesce("last_login", "milestone__first_signed_in_at")


def _new(now) -> Q:
    """New until "Not started" could list them, so nobody falls between the two. A person added
    before the dates were kept has an estimate, and is not new."""
    return Q(milestone__first_signed_in_at__gt=now - timedelta(days=NOT_STARTED_DAYS),
             milestone__first_sign_in_estimated=False)


def _not_started(now) -> Q:
    return Q(milestone__first_claimed_at__isnull=True,
             milestone__first_signed_in_at__lte=now - timedelta(days=NOT_STARTED_DAYS))


def _stopped(now) -> Q:
    return progress.CLAIMED & Q(last_seen__lte=now - timedelta(days=STOPPED_DAYS))


def _reachable():
    """The base, without the people who asked for their account to be deleted."""
    return (progress.signed_in().alias(last_seen=LAST_SEEN)
            .filter(~Exists(DeletionRequest.objects.filter(user=OuterRef("pk")))))


@dataclass(frozen=True)
class Group:
    key: str
    title: str
    why: str
    people: Callable  # the people in it, at a moment
    newest: object = FIRST_SEEN  # the date it is ordered by
    follow_up: bool = False

    def listed(self, now):
        """The people, newest first, each with their dates in the same read."""
        return self.people(now).select_related("milestone").order_by(self.newest.desc(), "-pk")


GROUPS = {g.key: g for g in (
    Group("new", "To welcome",
          f"They first signed in less than {NOT_STARTED_DAYS} days ago. Write to each one within {WELCOME_HOURS} hours: "
          "a hello, your name, and one task to start with. This page does not know who was written to.",
          lambda now: _reachable().filter(_new(now)), follow_up=True),
    Group("not-started", "Not started",
          f"They first signed in {NOT_STARTED_DAYS} days ago or more and have not taken a task.",
          lambda now: _reachable().filter(_not_started(now)), follow_up=True),
    Group("stopped", "Stopped",
          f"They took a task before, and their last sign-in was {STOPPED_DAYS} days ago or more.",
          lambda now: _reachable().filter(_stopped(now)), newest=LAST_SEEN, follow_up=True),
    Group("signed-in", "Signed in", "They have signed in at least once.",
          lambda now: progress.signed_in()),
    Group("first-task", "Took a first task", "They took a task, even if they let it go or it ran out later.",
          lambda now: progress.signed_in().filter(progress.CLAIMED)),
    Group("finished", "Finished a task", "They finished at least one task, an event step or a task board item.",
          lambda now: progress.signed_in().filter(progress.FINISHED)),
    Group("first-week", f"Finished a task within {progress.FIRST_WEEK_DAYS} days",
          f"They finished a first task within {progress.FIRST_WEEK_DAYS} days of their first sign-in.",
          lambda now: progress.signed_in().filter(progress.had_a_week(now), progress.FIRST_WEEK)),
    Group("returned", f"Came back after {progress.RETURN_DAYS} days",
          f"They signed in again {progress.RETURN_DAYS} days or more after their first sign-in.",
          lambda now: progress.signed_in().filter(progress.RETURNED), newest=LAST_SEEN),
    Group("never-signed-in", "Added and never signed in",
          "An account was made for them, and they have not signed in.",
          lambda now: progress.never_signed_in(), newest=F("date_joined")),
)}
DEFAULT = "not-started"


def group_of(name) -> Group:
    """The group an address names; the first follow-up group for none, or one that is not there."""
    return GROUPS.get(name) or GROUPS[DEFAULT]


def tabs(now=None) -> list[dict]:
    """The follow-up groups with how many people each holds, counted in one query."""
    now = now or timezone.now()
    got = _reachable().aggregate(
        new=Count("pk", filter=_new(now)),
        not_started=Count("pk", filter=_not_started(now)), stopped=Count("pk", filter=_stopped(now)))
    return [{"group": g, "count": got[g.key.replace("-", "_")]} for g in GROUPS.values() if g.follow_up]


def to_welcome(now=None) -> int:
    """How many people are new, for the editors' row on the home page."""
    return _reachable().filter(_new(now or timezone.now())).count()


def row(user, now=None) -> dict:
    """What the page says of one person. The name is the one they gave: an email never stands in
    for it, because the email has a place of its own."""
    milestone = getattr(user, "milestone", None)
    first = milestone.first_signed_in_at if milestone else None
    welcome_by = first + timedelta(hours=WELCOME_HOURS) if first else None
    return {
        "name": user.get_full_name(),
        "email": user.email,
        "mailto": "mailto:" + quote(user.email, safe="@"),
        "added": user.date_joined,
        "last": user.last_login,
        "first": first,
        "welcome_by": welcome_by,
        "welcome_past": bool(welcome_by and welcome_by < (now or timezone.now())),
        "estimated": bool(milestone and milestone.first_sign_in_estimated),
        "claimed": milestone.first_claimed_at if milestone else None,
    }
