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
    """(a day, a week); 0 is no limit. A read: with no row yet the model's own
    defaults are the rule, and nothing is written (the list reads this on a GET)."""
    rule = ClaimRule.objects.filter(pk=1).first() or ClaimRule()
    return rule.per_day, rule.per_week


def refusal(user):
    """Why this person may not take another task now, in the words they are told;
    empty when they may. The one place that counts, and the one place the words are:
    the claim's refusal and the list's `claim_limit` both read it. An event's steps
    are not counted; a claim let go is deleted and no longer counts."""
    per_day, per_week = limits()
    if not per_day and not per_week:
        return ""
    today = timezone.localdate()

    def taken_since(day):
        return (TaskClaim.objects.filter(user=user, task__event__isnull=True,
                                         created_at__date__gte=day).count()
                + BoardClaim.objects.filter(user=user, claimed_at__date__gte=day).count())

    if per_day and taken_since(today) >= per_day:
        return (f"You have taken your {per_day} {'task' if per_day == 1 else 'tasks'} for today. "
                "Come back tomorrow.")
    if per_week and taken_since(today - timedelta(days=6)) >= per_week:
        return (f"You have taken your {per_week} {'task' if per_week == 1 else 'tasks'} "
                "for these 7 days.")
    return ""


def check_limit(user):
    """Refuse a new claim that would pass a limit. Call inside the transaction that
    writes the claim: the person's row is locked, so two presses at once are counted
    one after the other."""
    if not any(limits()):
        return
    get_user_model().objects.select_for_update().get(pk=user.pk)
    reason = refusal(user)
    if reason:
        raise TooMany(reason)


def state(user):
    """What the list tells the person before they press: how many tasks a day they
    may take (0: no limit), whether they may take another ordinary task now, and
    the refusal's own sentence when they may not. Read only: nothing is locked."""
    reason = refusal(user)
    return {"per_day": limits()[0], "can_claim": not reason, "reason": reason}
