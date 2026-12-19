"""The database holds one step per (event, order), so two presses at once
cannot leave an event with a doubled step."""

from datetime import timedelta
from unittest import mock

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from dashboard import event_steps
from dashboard.models import Event, Task


def make_event():
    return Event.objects.create(title="Evidence workshop", starts_at=timezone.now() + timedelta(days=5))


def make_task(**over):
    data = {"title": "t", "description": "d", "tags": ["x"], "due_on": timezone.localdate() + timedelta(days=3)}
    data.update(over)
    return Task.objects.create(**data)


@pytest.mark.django_db
def test_the_database_refuses_a_second_step_in_the_same_place():
    event = make_event()
    make_task(event=event, order=1)
    with pytest.raises(IntegrityError), transaction.atomic():
        make_task(event=event, order=1)
    assert Task.objects.filter(event=event).count() == 1


@pytest.mark.django_db
def test_another_event_or_another_place_is_allowed():
    one, two = make_event(), make_event()
    make_task(event=one, order=1)
    make_task(event=one, order=2)
    make_task(event=two, order=1)
    assert Task.objects.count() == 3


@pytest.mark.django_db
def test_tasks_of_no_event_may_share_an_order():
    make_task(order=1)
    make_task(order=1)
    make_task(event=None, order=1)
    assert Task.objects.filter(event__isnull=True, order=1).count() == 3


@pytest.mark.django_db
def test_when_an_event_goes_its_steps_become_plain_tasks_that_may_share_an_order():
    event = make_event()
    event_steps.create_event_steps(event)
    event.delete()
    assert Task.objects.filter(event__isnull=True).count() == 5


@pytest.mark.django_db
def test_two_calls_leave_five_steps():
    event = make_event()
    first, made = event_steps.create_event_steps(event)
    again, made_again = event_steps.create_event_steps(event)
    assert (len(first), made, len(again), made_again) == (5, 5, 5, 0)
    assert Task.objects.filter(event=event).count() == 5


@pytest.mark.django_db
def test_a_lost_race_ends_with_five_steps_and_no_error():
    """A concurrent request makes step 1 between the lookup and the insert."""
    event = make_event()
    real = event_steps._make_step
    raced = []

    def lose_the_first(ev, step):
        if not raced:
            raced.append(make_task(event=ev, order=1, title="made by the other press"))
        return real(ev, step)

    with mock.patch.object(event_steps, "_make_step", side_effect=lose_the_first):
        steps, made = event_steps.create_event_steps(event)
    assert [s.order for s in steps] == [1, 2, 3, 4, 5]
    assert Task.objects.filter(event=event).count() == 5
    assert made == 4
    assert steps[0].pk == raced[0].pk and steps[0].title == "made by the other press"


@pytest.mark.django_db
def test_an_integrity_error_with_no_matching_step_is_raised_again():
    event = make_event()
    with mock.patch.object(Task.objects, "create", side_effect=IntegrityError("other fault")):
        with pytest.raises(IntegrityError, match="other fault"):
            event_steps.create_event_steps(event)
    assert not Task.objects.filter(event=event).exists()


@pytest.mark.django_db
def test_validation_reports_a_duplicate_instead_of_a_server_error():
    event = make_event()
    make_task(event=event, order=1)
    other = make_task(event=event, order=2)
    other.order = 1
    with pytest.raises(ValidationError) as caught:
        other.full_clean()
    assert "already has a step in that place" in str(caught.value)


@pytest.mark.django_db
def test_the_admin_form_shows_the_refusal_and_does_not_fail(client):
    user = get_user_model().objects.create_superuser("root", "root@example.com", "x")
    client.force_login(user)
    event = make_event()
    make_task(event=event, order=1)
    other = make_task(event=event, order=2)
    got = client.post(f"/admin/dashboard/task/{other.pk}/change/", {
        "title": "t", "description": "d", "team": "", "tags": '["x"]', "minutes": 30,
        "capacity": 1, "order": 1, "active": "on", "url": "", "event": event.pk,
        "due_on": (timezone.localdate() + timedelta(days=3)).isoformat()})
    assert got.status_code == 200
    assert "already has a step in that place" in got.content.decode()
    other.refresh_from_db()
    assert other.order == 2
