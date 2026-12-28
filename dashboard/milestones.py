"""The two dates kept in `VolunteerMilestone`: a person's first sign-in and first claim.

Each is written once, when it is empty, and never changes after. Both calls are safe to repeat
and to run at the same time: the row is made with `get_or_create`, and the date is set by an
update that matches only an empty column, so the first writer wins."""

from django.utils import timezone

from .models import VolunteerMilestone


def _set_once(user, column: str, **also) -> None:
    row, _ = VolunteerMilestone.objects.get_or_create(user=user)
    VolunteerMilestone.objects.filter(pk=row.pk, **{f"{column}__isnull": True}).update(
        **{column: timezone.now()}, **also)


def signed_in(user) -> None:
    """The person has just signed in. A real sign-in, so it is not an estimate."""
    _set_once(user, "first_signed_in_at", first_sign_in_estimated=False)


def claimed(user) -> None:
    """The person has just taken a task on."""
    _set_once(user, "first_claimed_at")
