"""An event's step with no link to give is left out of the task list, as the
events card leaves it out; whoever holds or finished it still sees it."""

from datetime import timedelta

import pytest
from django.test import override_settings
from django.utils import timezone

from conftest import EMBED
from dashboard import event_steps, points
from dashboard.models import Event, Task, TaskClaim

GHOST = "https://ghost.example"


def make(**over):
    over.setdefault("url", "https://raisethevoices.org/events/evidence")
    over.setdefault("fundraiser_url", "https://fund.example/leyla")
    event = Event.objects.create(title="Evidence workshop", speaker="Leyla A.",
                                 starts_at=timezone.now() + timedelta(days=5), **over)
    steps, _ = event_steps.create_event_steps(event)
    return event, {s.order: s for s in steps}


def listed(client):
    return {int(t["id"].split(":")[1]) for t in client.get("/api/tasks/").json()["tasks"]}


def on_card(client):
    return {s["id"] for e in client.get("/api/events/").json()["events"] for s in e["steps"]}


@pytest.mark.django_db
def test_the_ghost_step_is_not_listed_while_ghost_is_unset(client, person):
    with override_settings(VOLKIT_GHOST_URL=""):
        event, steps = make()
        client.force_login(person)
        assert steps[5].id not in listed(client)
        assert {steps[n].id for n in (1, 2, 3, 4)} <= listed(client)


@pytest.mark.django_db
def test_the_list_and_the_events_card_show_the_same_steps(client, person):
    for ghost, fund in (("", ""), ("", "https://fund.example/x"), (GHOST, ""), (GHOST, "https://fund.example/x")):
        Task.objects.all().delete()
        Event.objects.all().delete()
        with override_settings(VOLKIT_GHOST_URL=ghost):
            make(fundraiser_url=fund)
            client.force_login(person)
            assert listed(client) == on_card(client), (ghost, fund)


@pytest.mark.django_db
def test_the_ghost_step_is_listed_once_ghost_is_set(client, person):
    with override_settings(VOLKIT_GHOST_URL=GHOST):
        event, steps = make()
        client.force_login(person)
        assert steps[5].id in listed(client)


@pytest.mark.django_db
def test_whoever_holds_the_step_still_sees_it_and_nobody_else_does(client, person, other):
    with override_settings(VOLKIT_GHOST_URL=""):
        event, steps = make()
        TaskClaim.objects.create(user=person, task=steps[5])
        client.force_login(person)
        assert steps[5].id in listed(client)
        client.force_login(other)
        assert steps[5].id not in listed(client)


@pytest.mark.django_db
def test_a_finished_step_stays_with_its_points(client, person):
    with override_settings(VOLKIT_GHOST_URL=GHOST):
        event, steps = make()
        client.force_login(person)
        client.post(f"/api/tasks/{steps[5].id}/claim/", **EMBED)
        client.post(f"/api/tasks/{steps[5].id}/complete/", **EMBED)
    before = points.total(person)
    assert before > 0
    with override_settings(VOLKIT_GHOST_URL=""):
        assert steps[5].id in listed(client)
        assert points.total(person) == before


@pytest.mark.django_db
def test_a_task_that_is_no_step_is_listed_whatever_its_order(client, person):
    with override_settings(VOLKIT_GHOST_URL=""):
        plain = Task.objects.create(title="t", description="d", order=5)
        event, _ = make()
        # A task an editor tied to an event that is none of the five steps stays too.
        extra = Task.objects.create(title="x", description="d", order=9, event=event)
        client.force_login(person)
        assert {plain.id, extra.id} <= listed(client)


@pytest.mark.django_db
def test_the_step_s_page_still_opens(client, person):
    """Only the list leaves it out: the page is reachable, as it was."""
    with override_settings(VOLKIT_GHOST_URL=""):
        event, steps = make()
        client.force_login(person)
        assert client.get(f"/tasks/{steps[5].id}/").status_code == 200
