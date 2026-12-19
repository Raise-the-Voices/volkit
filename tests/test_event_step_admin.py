"""The Task list in the admin: a step's place edited in the row never reaches
the database as a duplicate, and an ordinary task is edited as before."""

from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone

from dashboard import event_steps
from dashboard.models import Event, Task

LIST = "/admin/dashboard/task/"
MESSAGE = "This event already has a step in that place."


@pytest.fixture
def boss(client, db):
    user = get_user_model().objects.create_superuser("root@example.com", "root@example.com", "x")
    client.force_login(user)
    return user


def make_event(**over):
    over.setdefault("title", "Evidence workshop")
    return Event.objects.create(starts_at=timezone.now() + timedelta(days=5), **over)


def rows(client, tasks, **orders):
    """Post the list's formset: each task with the order given (or its own)."""
    data = {"form-TOTAL_FORMS": len(tasks), "form-INITIAL_FORMS": len(tasks),
            "form-MIN_NUM_FORMS": 0, "form-MAX_NUM_FORMS": 1000, "_save": "Save"}
    for i, task in enumerate(tasks):
        data[f"form-{i}-id"] = task.pk
        data[f"form-{i}-order"] = orders.get(f"t{task.pk}", task.order)
        if task.active:
            data[f"form-{i}-active"] = "on"
    return client.post(LIST, data)


def orders_of(event):
    return list(Task.objects.filter(event=event).order_by("order").values_list("order", flat=True))


@pytest.mark.django_db
def test_a_step_given_a_place_another_step_holds_is_a_form_error(client, boss):
    event = make_event()
    steps, _ = event_steps.create_event_steps(event)
    got = rows(client, steps, **{f"t{steps[1].pk}": 1})
    assert got.status_code == 200
    assert MESSAGE in got.content.decode()
    assert orders_of(event) == [1, 2, 3, 4]


@pytest.mark.django_db
def test_two_steps_given_the_same_new_place_are_refused_and_nothing_is_saved(client, boss):
    event = make_event()
    steps, _ = event_steps.create_event_steps(event)
    got = rows(client, steps, **{f"t{steps[0].pk}": 7, f"t{steps[1].pk}": 7})
    assert got.status_code == 200
    assert "cannot take the same place" in got.content.decode()
    assert orders_of(event) == [1, 2, 3, 4]


@pytest.mark.django_db
def test_a_step_may_take_a_free_place_in_the_list(client, boss):
    event = make_event()
    steps, _ = event_steps.create_event_steps(event)
    got = rows(client, steps, **{f"t{steps[3].pk}": 9})
    assert got.status_code == 302
    assert orders_of(event) == [1, 2, 3, 9]


@pytest.mark.django_db
def test_an_ordinary_task_is_edited_in_the_list_as_before(client, boss):
    due = timezone.localdate() + timedelta(days=3)
    one = Task.objects.create(title="a", description="d", tags=["x"], order=1, due_on=due)
    two = Task.objects.create(title="b", description="d", tags=["x"], order=1, due_on=due)
    got = rows(client, [one, two], **{f"t{two.pk}": 5})
    assert got.status_code == 302
    two.refresh_from_db()
    assert two.order == 5
    got = rows(client, [one, two], **{f"t{one.pk}": 5})   # a plain task may share a place
    assert got.status_code == 302


@pytest.mark.django_db
def test_the_add_form_refuses_a_place_the_event_already_has(client, boss):
    event = make_event()
    event_steps.create_event_steps(event)
    got = client.post(LIST + "add/", {
        "title": "t", "description": "d", "team": "", "tags": '["x"]', "minutes": 30,
        "capacity": 1, "order": 1, "active": "on", "url": "", "event": event.pk,
        "due_on": (timezone.localdate() + timedelta(days=3)).isoformat()})
    assert got.status_code == 200 and MESSAGE in got.content.decode()
    assert Task.objects.filter(event=event).count() == 4


# --- a new title goes onto the steps -------------------------------------------

def event_form(event, title):
    return {"title": title, "starts_at_0": event.starts_at.date().isoformat(),
            "starts_at_1": event.starts_at.time().strftime("%H:%M:%S"), "url": event.url,
            "speaker": event.speaker, "fundraiser_url": event.fundraiser_url, "active": "on"}


def titles(event):
    return list(Task.objects.filter(event=event).order_by("order").values_list("title", flat=True))


@pytest.mark.django_db
def test_renaming_an_event_in_the_admin_renames_its_steps(client, boss):
    event = make_event()
    event_steps.create_event_steps(event)
    got = client.post(f"/admin/dashboard/event/{event.pk}/change/", event_form(event, "Safety clinic"))
    assert got.status_code == 302
    assert titles(event) == ["Share the event: Safety clinic", "Invite your friends: Safety clinic",
                             "Post about the event live: Safety clinic", "Support the speaker: Safety clinic"]


@pytest.mark.django_db
def test_renaming_an_event_through_the_api_renames_its_steps(client, boss):
    from conftest import EMBED
    event = make_event(url="https://r.example/e")
    event_steps.create_event_steps(event)
    got = client.put(f"/api/events/{event.pk}/", {"title": "Safety clinic", "starts_at": event.starts_at.isoformat(),
                                                 "url": event.url}, content_type="application/json", **EMBED)
    assert got.status_code == 200
    assert titles(event)[0] == "Share the event: Safety clinic"


@pytest.mark.django_db
def test_a_very_long_new_title_is_cut_as_at_creation(client, boss):
    from dashboard.models import TITLE_MAX
    event = make_event()
    event_steps.create_event_steps(event)
    long = "w" * 120
    client.post(f"/admin/dashboard/event/{event.pk}/change/", event_form(event, long))
    got = titles(event)
    assert all(len(t) <= TITLE_MAX for t in got)
    assert got[0] == event_steps.step_title("Share the event", long) and got[0].endswith("…")


@pytest.mark.django_db
def test_renaming_an_event_with_no_steps_is_no_error(client, boss):
    event = make_event()
    got = client.post(f"/admin/dashboard/event/{event.pk}/change/", event_form(event, "Safety clinic"))
    assert got.status_code == 302 and not Task.objects.filter(event=event).exists()


@pytest.mark.django_db
def test_a_rename_leaves_everything_but_the_title_alone(client, boss):
    from dashboard.models import TaskClaim
    event = make_event()
    steps, _ = event_steps.create_event_steps(event)
    TaskClaim.objects.create(user=boss, task=steps[0], completed_at=timezone.now())
    other = Task.objects.create(title="Mine", description="d", tags=["x"], event=event, order=9,
                                due_on=timezone.localdate() + timedelta(days=3))
    before = list(Task.objects.filter(event=event).order_by("order").values(
        "description", "due_on", "url", "active", "capacity", "tags"))
    client.post(f"/admin/dashboard/event/{event.pk}/change/", event_form(event, "Safety clinic"))
    after = list(Task.objects.filter(event=event).order_by("order").values(
        "description", "due_on", "url", "active", "capacity", "tags"))
    assert before == after
    assert TaskClaim.objects.get(task=steps[0]).completed_at is not None
    other.refresh_from_db()
    assert other.title == "Mine"


# --- step 4 is on offer only while the event has a fundraiser link --------------

def active_of(event):
    return list(Task.objects.filter(event=event).order_by("order").values_list("active", flat=True))


@pytest.mark.django_db
def test_step_four_is_made_but_off_while_there_is_no_fundraiser_link():
    event = make_event(url="https://r.example/e")
    steps, made = event_steps.create_event_steps(event)
    assert (len(steps), made) == (4, 4)
    assert active_of(event) == [True, True, True, False]
    _, again = event_steps.create_event_steps(event)
    assert again == 0 and Task.objects.filter(event=event).count() == 4


@pytest.mark.django_db
def test_step_four_goes_on_when_the_admin_saves_a_link_and_off_when_it_is_taken_away(client, boss):
    event = make_event(url="https://r.example/e")
    event_steps.create_event_steps(event)
    form = event_form(event, event.title)
    client.post(f"/admin/dashboard/event/{event.pk}/change/", {**form, "fundraiser_url": "https://f.example/x"})
    assert active_of(event) == [True] * 4
    client.post(f"/admin/dashboard/event/{event.pk}/change/", {**form, "fundraiser_url": ""})
    assert active_of(event) == [True, True, True, False]


@pytest.mark.django_db
def test_step_four_follows_the_link_through_the_api(client, boss):
    from conftest import EMBED
    event = make_event(url="https://r.example/e")
    event_steps.create_event_steps(event)
    send = lambda link: client.put(f"/api/events/{event.pk}/", {
        "title": event.title, "starts_at": event.starts_at.isoformat(), "url": event.url,
        "fundraiser_url": link}, content_type="application/json", **EMBED)
    assert send("https://f.example/x").status_code == 200
    assert active_of(event) == [True] * 4
    assert send("").status_code == 200
    assert active_of(event) == [True, True, True, False]


@pytest.mark.django_db
def test_a_switched_off_event_keeps_every_step_off_whatever_it_links(client, boss):
    event = make_event(url="https://r.example/e", fundraiser_url="https://f.example/x", active=False)
    event_steps.create_event_steps(event)
    assert active_of(event) == [False] * 4
    form = event_form(event, event.title)
    client.post(f"/admin/dashboard/event/{event.pk}/change/", {**form, "fundraiser_url": "https://f.example/x"})
    assert active_of(event) == [True] * 4
