"""How long a claim that is not finished stays with the person who made it.

The number of days is the admin's: one for everything (`PointsRule.claim_days`),
and a task of this app's own may carry its own (`Task.claim_days`). A claim past
its days is let go, the same as the person letting it go, when somebody next reads
or takes the work. A finished claim is never touched."""

from datetime import timedelta

from django.utils import timezone

from .models import BoardClaim, PointsRule, TaskClaim


def held_until(claimed_at, days):
    """The moment a claim made then runs out."""
    return claimed_at + timedelta(days=days)


def restarted(claimed_at, days):
    """The date a claim is given when its finish is taken back. A hold with time left goes
    on. One that ran out while the task was done starts again, or the next read of the
    list would let the task go. It starts a day ago, so it does not use up the claim the
    person may take today; a hold of one day has no day to give and starts now. It is held
    work again, so it does count among the claims of these 7 days."""
    now = timezone.now()
    if held_until(claimed_at, days) > now:
        return claimed_at
    return now - timedelta(days=1) if days > 1 else now


def last_day(until):
    """Whether a claim that runs out then has less than a day left."""
    return until is not None and until - timezone.now() < timedelta(days=1)


def release_expired(open_items=()):
    """Let go of the claims that have run out.

    A board claim is let go only while its item is among `open_items`, the ones the
    board lists as open now: an item that left the list may be closed, and its holder
    still has "I finished it" to press.

    Answers the number of days for everything, so a caller reads it once."""
    now = timezone.now()
    default = PointsRule.current_claim_days()
    waiting = (TaskClaim.objects.filter(completed_at__isnull=True)
               .values_list("pk", "created_at", "task__claim_days"))
    gone = [pk for pk, at, days in waiting if held_until(at, days or default) <= now]
    if gone:
        TaskClaim.objects.filter(pk__in=gone, completed_at__isnull=True).delete()
    if open_items:
        BoardClaim.objects.filter(done_at__isnull=True, item__in=list(open_items),
                                  claimed_at__lte=now - timedelta(days=default)).delete()
    return default
