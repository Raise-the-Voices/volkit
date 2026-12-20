"""A person's points: what the tasks they finished were worth.

Each finished claim holds the points its task was worth when it was finished
(`TaskClaim.points`), so the total is the sum of those, worked out on read and
never stored. An archived task still counts: the claim is the record. Onboarding
gives none."""

from django.db.models import Sum

from .models import TaskClaim


def total(user) -> int:
    """The points of every task `user` finished. One query."""
    summed = TaskClaim.objects.filter(user=user, completed_at__isnull=False).aggregate(sum=Sum("points"))
    return summed["sum"] or 0
