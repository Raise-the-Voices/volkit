"""How many tasks a person may take on in a day and in a week (ClaimRule, set in the admin)."""

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.exceptions import APIException

from .models import BoardClaim, ClaimRule, TaskClaim


class TooMany(APIException):
    """A 429, so the page never takes it for "somebody else has it" (409)."""

    status_code = 429
    default_code = "claim_limit"


def limits():
    """(a day, a week); 0 is no limit."""
    rule = ClaimRule.load()
    return rule.per_day, rule.per_week


def check_limit(user):
    """Refuse a new claim that would pass a limit. Call inside the transaction that
    writes the claim: the person's row is locked, so two presses at once are counted
    one after the other. A claim let go is deleted and no longer counts."""
    per_day, per_week = limits()
    if not per_day and not per_week:
        return
    get_user_model().objects.select_for_update().get(pk=user.pk)
    today = timezone.localdate()

    def taken_since(day):
        return (TaskClaim.objects.filter(user=user, task__event__isnull=True,
                                         created_at__date__gte=day).count()
                + BoardClaim.objects.filter(user=user, claimed_at__date__gte=day).count())

    if per_day and taken_since(today) >= per_day:
        raise TooMany(f"You have taken your {per_day} {'task' if per_day == 1 else 'tasks'} for today. "
                      "Come back tomorrow.")
    if per_week and taken_since(today - timedelta(days=6)) >= per_week:
        raise TooMany(f"You have taken your {per_week} {'task' if per_week == 1 else 'tasks'} "
                      "for these 7 days.")
