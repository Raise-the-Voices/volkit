"""An event's step is a task: its page and its row in "Do this next" give the
link the events card gives it, so the work can be done from there too."""

import re
from datetime import timedelta

import pytest
from django.test import override_settings
from django.utils import timezone

from dashboard import event_steps, tasks
from dashboard.models import Event, Task, TaskClaim

URL = "https://raisethevoices.org/events/evidence"
FUND = "https://fund.example/leyla"
GHOST = "https://ghost.example"


def make(days=5, **over):
    over.setdefault("url", URL)
    over.setdefault("fundraiser_url", FUND)
    event = Event.objects.create(title="Evidence workshop", speaker="Leyla A.",
                                 starts_at=timezone.now() + timedelta(days=days), **over)
    steps, _ = event_steps.create_event_steps(event)
    return event, {s.order: s for s in steps}


def row(client, task):
    return next(t for t in client.get("/api/tasks/").json()["tasks"] if t["id"] == f"local:{task.id}")


def page_link(client, task):
    """The step's link on the task's page: (href, words, the whole tag), or None."""
    html = client.get(f"/tasks/{task.id}/").content.decode()
    found = re.search(r'<p class="amp-source">(<a class="amp-source-link" href="([^"]*)"[^>]*>([^<]*)</a>)</p>', html)
    return (found.group(2), found.group(3), found.group(1)) if found else None


@pytest.mark.django_db
def test_a_step_s_row_gives_the_link_the_events_card_gives(client, person):
    event, steps = make()
    client.force_login(person)
    assert row(client, steps[4])["step_link"] == {"url": FUND, "label": "Support the speaker"}
    assert row(client, steps[3])["step_link"] == {"url": URL, "label": "Open the event"}
    assert row(client, steps[1])["step_link"] == {"url": URL, "label": "Open the event"}
    card = {s["id"]: s["link"] for s in client.get("/api/events/").json()["events"][0]["steps"]}
    for step in steps.values():
        said = row(client, step)["step_link"] if step.id in card else None
        assert (said or {}).get("url") == card.get(step.id)


@pytest.mark.django_db
def test_the_ghost_step_links_the_editor_when_ghost_is_set(client, person):
    with override_settings(VOLKIT_GHOST_URL=GHOST):
        event, steps = make()
        client.force_login(person)
        assert row(client, steps[5])["step_link"] == {
            "url": GHOST + event_steps.GHOST_NEW_POST, "label": "Write in Ghost"}


@pytest.mark.django_db
def test_one_task_s_own_answer_carries_the_link_too(client, person):
    event, steps = make()
    client.force_login(person)
    assert client.get(f"/api/tasks/{steps[4].id}/").json()["step_link"]["url"] == FUND


@pytest.mark.django_db
def test_a_task_that_is_no_step_has_no_step_link(client, person):
    # The same order as a step, and no event: it is no step.
    task = Task.objects.create(title="t", description="d", order=4, url="https://example.org/x")
    client.force_login(person)
    assert row(client, task)["step_link"] is None
    assert page_link(client, task) is None


@pytest.mark.django_db
def test_a_step_with_no_link_to_give_has_none(client, person):
    event, steps = make(fundraiser_url="")
    TaskClaim.objects.create(user=person, task=steps[4])
    client.force_login(person)
    assert row(client, steps[4])["step_link"] is None
    assert page_link(client, steps[4]) is None


@pytest.mark.django_db
def test_the_link_is_read_from_the_event_each_time(client, person):
    event, steps = make()
    client.force_login(person)
    Event.objects.filter(pk=event.pk).update(fundraiser_url="https://fund.example/new")
    assert row(client, steps[4])["step_link"]["url"] == "https://fund.example/new"
    assert page_link(client, steps[4])[0] == "https://fund.example/new"


@pytest.mark.django_db
def test_a_link_that_is_not_https_is_not_given():
    event, steps = make()
    Event.objects.filter(pk=event.pk).update(fundraiser_url="javascript:alert(1)")
    assert tasks.step_link(Task.objects.get(pk=steps[4].id)) is None


@pytest.mark.django_db
def test_the_step_s_page_gives_the_link_in_a_new_tab(client, person):
    event, steps = make()
    client.force_login(person)
    href, words, tag = page_link(client, steps[4])
    assert (href, words) == (FUND, "Support the speaker")
    assert 'target="_blank"' in tag and 'rel="noopener noreferrer"' in tag


@pytest.mark.django_db
def test_a_closed_step_nobody_here_took_gives_no_link_on_its_page(client, person):
    event, steps = make()
    Event.objects.filter(pk=event.pk).update(starts_at=timezone.now() - timedelta(days=2))
    client.force_login(person)
    assert page_link(client, steps[4]) is None


def test_the_words_are_the_events_card_s_own():
    """The labels are written in events.js for the card; this file's copy follows it."""
    source = open("dashboard/static/events.js").read()
    said = re.search(r"\{ 4: '([^']*)', 5: '([^']*)' \}\[step\.order\] \|\| '([^']*)'", source)
    assert said, "events.js no longer names the steps' links this way"
    assert tasks.STEP_LINK_LABELS == {4: said.group(1), 5: said.group(2)}
    assert tasks.STEP_LINK_LABEL == said.group(3)


@pytest.mark.django_db
def test_the_list_reads_the_events_in_one_query(client, person, django_assert_max_num_queries):
    make()
    make()
    client.force_login(person)
    with django_assert_max_num_queries(30) as few:
        client.get("/api/tasks/")
    one = len(few.captured_queries)
    make()
    make()
    with django_assert_max_num_queries(one):
        client.get("/api/tasks/")
