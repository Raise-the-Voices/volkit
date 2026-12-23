"""A person's points: what the work they finished was worth.

Each finished claim holds the points it was worth when it was finished
(`TaskClaim.points`, `BoardClaim.points`), so the total is the sum of those, worked out
on read and never stored. An archived task still counts: the claim is the record.
Onboarding gives none."""

from django.db.models import Sum

from .models import BoardClaim, TaskClaim


def total(user) -> int:
    """The points of every task and board item `user` finished. Two queries."""
    local = TaskClaim.objects.filter(user=user, completed_at__isnull=False).aggregate(sum=Sum("points"))
    board = BoardClaim.objects.filter(user=user, done_at__isnull=False).aggregate(sum=Sum("points"))
    return (local["sum"] or 0) + (board["sum"] or 0)
