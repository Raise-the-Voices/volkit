"""The five steps of an event: Tasks that point at their event. An editor makes
them by an explicit press; a volunteer finishes them with the task's own
claim and complete."""

from datetime import timedelta

import pytest
from django.test import override_settings
from django.utils import timezone

from conftest import EMBED
from dashboard import event_steps
from dashboard.models import TITLE_MAX, Event, Task, TaskClaim

LIST = "/api/events/"
URL = "https://raisethevoices.org/events/evidence"
FUND = "https://fund.example/leyla"


def make(title="Evidence workshop", days=5, **over):
    over.setdefault("url", URL)
    over.setdefault("fundraiser_url", FUND)
    over.setdefault("speaker", "Leyla A.")
    return Event.objects.create(title=title, starts_at=timezone.now() + timedelta(days=days), **over)


def post(client, event):
    return client.post(f"/api/events/{event.id}/steps/", **EMBED)


def steps_in_list(client, event_id=None):
    events = client.get(LIST).json()["events"]
    return events if event_id is None else next(e for e in events if e["id"] == event_id)


# --- the table ----------------------------------------------------------------

@pytest.mark.django_db
def test_a_task_may_belong_to_an_event_and_the_event_may_go():
    event = make()
    task = Task.objects.create(title="t", description="d", tags=["x"], event=event, capacity=1)
    assert list(event.steps.all()) == [task]
    task.full_clean()
    assert Task._meta.get_field("event").null is True


@pytest.mark.django_db
def test_deleting_an_event_keeps_its_steps_and_their_claims(person):
    event = make()
    event_steps.create_event_steps(event)
    task = event.steps.first()
    TaskClaim.objects.create(user=person, task=task)
    event_steps.deactivate_steps(event)
    event.delete()
    task.refresh_from_db()
    assert task.event is None and task.active is False
    assert TaskClaim.objects.filter(task=task).count() == 1
    assert Task.objects.count() == 5


# --- making the steps ---------------------------------------------------------

@pytest.mark.django_db
def test_five_steps_are_made_in_order_with_their_due_days():
    event = make(days=5)
    tasks, made = event_steps.create_event_steps(event)
    day = timezone.localtime(event.starts_at).date()
    assert made == 5
    assert [t.order for t in tasks] == [1, 2, 3, 4, 5]
    assert [t.title.split(":")[0] for t in tasks] == [
        "Share the event", "Invite your friends", "Post about the event live", "Support the speaker",
        "Write about the speaker"]
    assert [t.due_on for t in tasks] == [day - timedelta(days=1)] * 2 + [day] * 3
    assert all(t.capacity == 500 and t.active and t.url == "" and t.event_id == event.id for t in tasks)


@pytest.mark.django_db
def test_a_second_call_makes_none():
    event = make()
    event_steps.create_event_steps(event)
    tasks, made = event_steps.create_event_steps(event)
    assert made == 0 and len(tasks) == 5 and Task.objects.count() == 5


@pytest.mark.django_db
def test_a_partial_set_gets_only_what_is_missing():
    event = make()
    event_steps.create_event_steps(event)
    event.steps.filter(order__in=[2, 5]).delete()
    tasks, made = event_steps.create_event_steps(event)
    assert made == 2 and [t.order for t in tasks] == [1, 2, 3, 4, 5]


@pytest.mark.django_db
def test_a_day_that_has_gone_is_never_given_as_the_deadline():
    event = make(days=0)
    tasks, _ = event_steps.create_event_steps(event)
    assert all(t.due_on >= timezone.localdate() for t in tasks)


@pytest.mark.django_db
@pytest.mark.parametrize("title", ["x" * 120, "é" * 120, "Short"])
def test_a_step_title_never_goes_over_the_task_limit(title):
    event = make(title=title)
    tasks, _ = event_steps.create_event_steps(event)
    for task in tasks:
        task.full_clean()
        assert len(task.title) <= TITLE_MAX
    assert tasks[2].title.startswith("Post about the event live: ")
    assert tasks[0].title.startswith("Share the event: ")


@pytest.mark.django_db
def test_the_steps_hold_no_words_to_post_and_no_link():
    tasks, _ = event_steps.create_event_steps(make())
    assert all("http" not in t.description and t.url == "" for t in tasks)


@pytest.mark.django_db
def test_a_step_of_an_event_that_is_off_is_made_off_and_follows_it():
    event = make(active=False)
    event_steps.create_event_steps(event)
    assert not event.steps.filter(active=True).exists()
    event.active = True
    event.save()
    event_steps.sync_step_activity(event)
    assert event.steps.filter(active=True).count() == 5


@pytest.mark.django_db
def test_saving_an_event_does_not_make_steps():
    make()
    assert Task.objects.count() == 0


# --- the endpoint -------------------------------------------------------------

@pytest.mark.django_db
def test_an_editor_makes_the_steps_201_then_200(client, editor):
    event = make()
    client.force_login(editor)
    first = post(client, event)
    assert first.status_code == 201
    assert [s["order"] for s in first.json()["steps"]] == [1, 2, 3, 4, 5]
    assert post(client, event).status_code == 200
    assert Task.objects.count() == 5


@pytest.mark.django_db
def test_a_volunteer_cannot_make_the_steps(client, person):
    event = make()
    client.force_login(person)
    assert post(client, event).status_code == 403
    assert Task.objects.count() == 0


@pytest.mark.django_db
def test_signed_out_cannot_make_the_steps(client, db):
    assert post(client, make()).status_code in (401, 403)


@pytest.mark.django_db
def test_an_unknown_event_is_a_404(client, editor):
    client.force_login(editor)
    assert client.post("/api/events/999999/steps/", **EMBED).status_code == 404


# --- the list -----------------------------------------------------------------

@pytest.mark.django_db
def test_the_list_gives_each_event_its_steps_in_order_with_their_links(client, person):
    event = make()
    event_steps.create_event_steps(event)
    client.force_login(person)
    row = steps_in_list(client, event.id)
    assert row["has_steps"] is True
    assert [s["order"] for s in row["steps"]] == [1, 2, 3, 4]
    assert [s["link"] for s in row["steps"]] == [URL, URL, URL, FUND]
    assert set(row["steps"][0]) == {"id", "title", "description", "order", "due_on", "done", "link"}


@pytest.mark.django_db
def test_an_event_without_steps_says_so(client, person):
    event = make()
    client.force_login(person)
    row = steps_in_list(client, event.id)
    assert row["steps"] == [] and row["has_steps"] is False


@pytest.mark.django_db
def test_step_four_is_left_out_without_a_fundraiser(client, person):
    event = make(fundraiser_url="")
    event_steps.create_event_steps(event)
    client.force_login(person)
    assert [s["order"] for s in steps_in_list(client, event.id)["steps"]] == [1, 2, 3]


@pytest.mark.django_db
def test_every_step_is_left_out_without_an_event_link_but_the_fundraiser(client, person):
    event = make(url="")
    event_steps.create_event_steps(event)
    client.force_login(person)
    assert [s["order"] for s in steps_in_list(client, event.id)["steps"]] == [4]


@pytest.mark.django_db
def test_the_link_is_the_events_own_so_it_cannot_go_stale(client, person):
    event = make()
    event_steps.create_event_steps(event)
    Event.objects.filter(pk=event.pk).update(url="https://new.example/e")
    client.force_login(person)
    assert steps_in_list(client, event.id)["steps"][0]["link"] == "https://new.example/e"


@pytest.mark.django_db
def test_the_viewers_own_done_state_is_told_and_nobody_elses(client, person, other):
    event = make()
    event_steps.create_event_steps(event)
    first = event.steps.get(order=1)
    TaskClaim.objects.create(user=person, task=first, completed_at=timezone.now(), points=1)
    TaskClaim.objects.create(user=other, task=event.steps.get(order=2), completed_at=timezone.now(), points=1)
    client.force_login(person)
    assert [s["done"] for s in steps_in_list(client, event.id)["steps"]] == [True, False, False, False]
    client.force_login(other)
    assert [s["done"] for s in steps_in_list(client, event.id)["steps"]] == [False, True, False, False]


@pytest.mark.django_db
def test_a_volunteer_finishes_a_step_with_the_tasks_own_claim_and_complete(client, person):
    event = make()
    event_steps.create_event_steps(event)
    step = event.steps.get(order=3)
    client.force_login(person)
    assert client.post(f"/api/tasks/{step.id}/claim/", **EMBED).status_code == 200
    assert client.post(f"/api/tasks/{step.id}/complete/", **EMBED).status_code == 200
    assert steps_in_list(client, event.id)["steps"][2]["done"] is True
    assert client.delete(f"/api/tasks/{step.id}/complete/", **EMBED).status_code == 204
    assert steps_in_list(client, event.id)["steps"][2]["done"] is False


@pytest.mark.django_db
def test_many_volunteers_can_take_the_same_step(client, person, other):
    event = make()
    event_steps.create_event_steps(event)
    step = event.steps.get(order=1)
    for who in (person, other):
        client.force_login(who)
        assert client.post(f"/api/tasks/{step.id}/claim/", **EMBED).status_code == 200


@pytest.mark.django_db
def test_an_event_that_is_off_hides_its_steps_from_the_list_and_the_tasks_card(client, person):
    event = make()
    event_steps.create_event_steps(event)
    client.force_login(person)
    # Four: the fifth has no link while Ghost is unset, and the list leaves it out as the card does.
    assert len(client.get("/api/tasks/").json()["tasks"]) == 4
    event.active = False
    event.save()
    event_steps.sync_step_activity(event)
    assert client.get(LIST).json()["events"] == []
    assert client.get("/api/tasks/").json()["tasks"] == []


@pytest.mark.django_db
def test_the_steps_are_in_the_normal_tasks_card(client, person):
    event = make()
    event_steps.create_event_steps(event)
    client.force_login(person)
    titles = {t["title"] for t in client.get("/api/tasks/").json()["tasks"]}
    assert any(t.startswith("Share the event") for t in titles)


@pytest.mark.django_db
def test_deleting_an_event_over_the_api_keeps_the_steps_off(client, editor, person):
    event = make()
    event_steps.create_event_steps(event)
    TaskClaim.objects.create(user=person, task=event.steps.first())
    client.force_login(editor)
    answer = client.delete(f"/api/events/{event.id}/", **EMBED)
    assert answer.status_code == 200 and answer.json() == {"id": event.id, "archived": True}
    event.refresh_from_db()
    assert event.active is False and event.steps.filter(active=False).count() == 5
    assert TaskClaim.objects.count() == 1
    assert client.get(LIST).json()["events"] == []


@pytest.mark.django_db
def test_deleting_an_event_nobody_took_a_step_of_deletes_it(client, editor):
    event = make()
    event_steps.create_event_steps(event)
    client.force_login(editor)
    assert client.delete(f"/api/events/{event.id}/", **EMBED).status_code == 204
    assert not Event.objects.exists()
    assert Task.objects.filter(event__isnull=True, active=False).count() == 5


@pytest.mark.claim_limits
@pytest.mark.django_db
def test_an_events_steps_never_use_up_the_daily_limit_even_when_the_event_goes(client, editor, person):
    event = make()
    event_steps.create_event_steps(event)
    TaskClaim.objects.create(user=person, task=event.steps.first())
    client.force_login(editor)
    client.delete(f"/api/events/{event.id}/", **EMBED)
    ordinary = Task.objects.create(title="t", description="d")
    client.force_login(person)
    assert client.post(f"/api/tasks/{ordinary.id}/claim/", **EMBED).status_code == 200


@pytest.mark.django_db
def test_changing_an_event_leaves_an_archived_step_archived(client, editor):
    event = make()
    event_steps.create_event_steps(event)
    event.steps.filter(order=2).update(active=False)
    client.force_login(editor)
    answer = client.put(f"/api/events/{event.id}/", {
        "title": "Moved", "starts_at": event.starts_at.isoformat(), "url": URL},
        content_type="application/json", **EMBED)
    assert answer.status_code == 200
    assert list(event.steps.filter(active=False).values_list("order", flat=True)) == [2]
    assert event.steps.get(order=1).title.endswith("Moved")


# --- the admin ----------------------------------------------------------------

@pytest.fixture
def boss(db):
    from django.contrib.auth import get_user_model
    return get_user_model().objects.create_superuser("root@example.com", "root@example.com", "x")


@pytest.mark.django_db
def test_the_admin_action_makes_the_steps(client, boss):
    event = make()
    client.force_login(boss)
    got = client.post("/admin/dashboard/event/", {"action": "create_steps", "_selected_action": [event.id]})
    assert got.status_code == 302 and event.steps.count() == 5


@pytest.mark.django_db
def test_switching_an_event_off_in_the_admin_switches_its_steps_off(client, boss):
    event = make()
    event_steps.create_event_steps(event)
    client.force_login(boss)
    client.post(f"/admin/dashboard/event/{event.id}/change/", {
        "title": event.title, "starts_at_0": event.starts_at.date().isoformat(),
        "starts_at_1": event.starts_at.time().strftime("%H:%M:%S"), "url": event.url,
        "speaker": event.speaker, "fundraiser_url": event.fundraiser_url})   # active absent: off
    event.refresh_from_db()
    assert event.active is False and not event.steps.filter(active=True).exists()


@pytest.mark.django_db
def test_deleting_an_event_in_the_admin_switches_its_steps_off(client, boss):
    event = make()
    event_steps.create_event_steps(event)
    client.force_login(boss)
    client.post(f"/admin/dashboard/event/{event.id}/delete/", {"post": "yes"})
    assert not Event.objects.exists()
    assert Task.objects.filter(active=False, event__isnull=True).count() == 5


@pytest.mark.django_db
def test_the_admin_keeps_an_event_whose_step_someone_took(client, boss, person):
    event = make()
    event_steps.create_event_steps(event)
    TaskClaim.objects.create(user=person, task=event.steps.first())
    client.force_login(boss)
    assert "Someone took a step" in client.get(f"/admin/dashboard/event/{event.id}/delete/").content.decode()
    client.post(f"/admin/dashboard/event/{event.id}/delete/", {"post": "yes"})
    client.post("/admin/dashboard/event/", {
        "action": "delete_selected", "_selected_action": [event.id], "post": "yes"})
    assert Event.objects.filter(pk=event.pk).exists()


@pytest.mark.django_db
def test_changing_an_event_in_the_admin_leaves_an_archived_step_archived(client, boss):
    event = make()
    event_steps.create_event_steps(event)
    event.steps.filter(order=2).update(active=False)
    client.force_login(boss)
    client.post(f"/admin/dashboard/event/{event.id}/change/", {
        "title": "Moved", "starts_at_0": event.starts_at.date().isoformat(),
        "starts_at_1": event.starts_at.time().strftime("%H:%M:%S"), "url": event.url,
        "speaker": event.speaker, "fundraiser_url": event.fundraiser_url, "active": "on"})
    event.refresh_from_db()
    assert event.title == "Moved"
    assert list(event.steps.filter(active=False).values_list("order", flat=True)) == [2]


@pytest.mark.django_db
def test_the_task_admin_shows_the_event(client, boss):
    event = make()
    event_steps.create_event_steps(event)
    client.force_login(boss)
    got = client.get("/admin/dashboard/task/")
    assert got.status_code == 200 and "Evidence workshop" in got.content.decode()


# --- step 5: write about the speaker, in Ghost ---------------------------------

GHOST = {"VOLKIT_GHOST_URL": "https://ghost.example"}


@pytest.mark.django_db
def test_step_five_is_made_with_its_due_day():
    event = make(days=5)
    tasks, _ = event_steps.create_event_steps(event)
    five = tasks[4]
    assert five.order == 5 and five.title == "Write about the speaker: Evidence workshop"
    assert five.due_on == timezone.localtime(event.starts_at).date()
    assert five.url == "" and "http" not in five.description
    five.full_clean()


@pytest.mark.django_db
def test_an_event_with_steps_one_to_four_gets_only_step_five():
    event = make()
    event_steps.create_event_steps(event)
    before = {t.order: (t.pk, t.title, t.due_on) for t in event.steps.filter(order__lte=4)}
    event.steps.filter(order=5).delete()
    tasks, made = event_steps.create_event_steps(event)
    assert made == 1 and [t.order for t in tasks] == [1, 2, 3, 4, 5]
    assert {t.order: (t.pk, t.title, t.due_on) for t in tasks if t.order <= 4} == before


@pytest.mark.django_db
def test_step_five_is_left_out_while_ghost_is_unset(client, person):
    event = make()
    event_steps.create_event_steps(event)
    client.force_login(person)
    with override_settings(VOLKIT_GHOST_URL=""):
        steps = steps_in_list(client, event.id)["steps"]
    assert [s["order"] for s in steps] == [1, 2, 3, 4]


@pytest.mark.django_db
@override_settings(**GHOST)
def test_step_five_is_the_ghost_editor_when_ghost_is_set(client, person):
    event = make()
    event_steps.create_event_steps(event)
    client.force_login(person)
    steps = steps_in_list(client, event.id)["steps"]
    assert [s["order"] for s in steps] == [1, 2, 3, 4, 5]
    assert steps[4]["link"] == "https://ghost.example/ghost/#/editor/post"
    assert [s["link"] for s in steps[:4]] == [URL, URL, URL, FUND]


@pytest.mark.django_db
@override_settings(**GHOST)
def test_step_five_does_not_need_the_event_to_have_a_link(client, person):
    event = make(url="", fundraiser_url="")
    event_steps.create_event_steps(event)
    client.force_login(person)
    assert [s["order"] for s in steps_in_list(client, event.id)["steps"]] == [5]


def can_make(client, event_id):
    return steps_in_list(client, event_id)["can_make_steps"]


@pytest.mark.django_db
def test_an_event_with_no_steps_can_make_them(client, person):
    event = make()
    client.force_login(person)
    assert can_make(client, event.id) is True


@pytest.mark.django_db
def test_steps_one_to_four_and_no_ghost_leave_nothing_to_make(client, person):
    event = make()
    event_steps.create_event_steps(event)
    event.steps.filter(order=5).delete()
    client.force_login(person)
    row = steps_in_list(client, event.id)
    assert row["can_make_steps"] is False and row["has_steps"] is True


@pytest.mark.django_db
@override_settings(**GHOST)
def test_steps_one_to_four_with_ghost_set_can_make_the_fifth(client, person):
    event = make()
    event_steps.create_event_steps(event)
    event.steps.filter(order=5).delete()
    client.force_login(person)
    assert can_make(client, event.id) is True


@pytest.mark.django_db
@override_settings(**GHOST)
def test_after_making_the_steps_there_is_nothing_to_make(client, person, editor):
    event = make()
    event_steps.create_event_steps(event)
    event.steps.filter(order=5).delete()
    client.force_login(editor)
    assert client.post(f"/api/events/{event.id}/steps/", **EMBED).status_code == 201
    assert can_make(client, event.id) is False


@pytest.mark.django_db
@override_settings(**GHOST)
def test_a_missing_step_that_would_not_be_offered_does_not_count(client, person):
    event = make(fundraiser_url="")
    event_steps.create_event_steps(event)
    event.steps.filter(order=4).delete()
    client.force_login(person)
    assert can_make(client, event.id) is False


@pytest.mark.django_db
def test_the_steps_follow_the_event_when_it_is_renamed_or_moved(client, editor):
    event = make(days=5)
    event_steps.create_event_steps(event)
    client.force_login(editor)
    later = event.starts_at + timedelta(days=7)
    got = client.put(f"/api/events/{event.id}/", {"title": "Moved", "starts_at": later.isoformat()},
                     content_type="application/json", **EMBED)
    assert got.status_code == 200
    day = timezone.localtime(later).date()
    first, _, third = list(event.steps.order_by("order"))[:3]
    assert first.title == "Share the event: Moved"
    assert (first.due_on, third.due_on) == (day - timedelta(days=1), day)


@pytest.mark.django_db
def test_a_step_closes_after_the_events_day_but_its_holder_may_finish(client, person, other):
    event = make(days=5)
    event_steps.create_event_steps(event)
    task = event.steps.first()
    TaskClaim.objects.create(user=person, task=task)
    Event.objects.filter(pk=event.pk).update(starts_at=timezone.now() - timedelta(days=2))

    def rows():
        return [r["id"] for r in client.get("/api/tasks/").json()["tasks"]]

    client.force_login(other)
    assert rows() == []
    assert client.post(f"/api/tasks/{task.id}/claim/", **EMBED).status_code == 409
    assert "This event is over" in client.get(f"/tasks/{task.id}/").content.decode()
    client.force_login(person)
    assert rows() == [f"local:{task.id}"]
    assert client.post(f"/api/tasks/{task.id}/complete/", **EMBED).status_code < 300


@pytest.mark.django_db
def test_the_task_page_says_when_it_was_added_taken_and_finished(client, person):
    task = Task.objects.create(title="t", description="d")
    TaskClaim.objects.create(user=person, task=task, completed_at=timezone.now(), points=1)
    client.force_login(person)
    page = client.get(f"/tasks/{task.id}/").content.decode()
    assert task.created_at and all(label in page for label in ("Added", "You took it", "You finished it"))
