"""The deadline over the API: required when a task is written, never in the past,
and a late task is only labelled, never closed, hidden or moved."""

import datetime

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone

from conftest import EMBED
from dashboard.models import Task, TaskClaim

LIST = "/api/tasks/"
JSON = "application/json"


def day(n):
    return timezone.localdate() + datetime.timedelta(days=n)


def body(**over):
    task = {"title": "T", "description": "D", "team": "", "tags": ["a"], "minutes": 30,
            "certificate": None, "url": "", "capacity": 1, "due_on": day(5).isoformat()}
    task.update(over)
    return task


def a_task(due=None, capacity=1, **over):
    return Task.objects.create(title=over.pop("title", "Write"), description="D", tags=["a"],
                               capacity=capacity, due_on=due, **over)


@pytest.fixture
def people(db):
    return [get_user_model().objects.create_user(username=f"p{i}@example.com", email=f"p{i}@example.com")
            for i in range(3)]


def post(client, who, path, data=None):
    client.force_login(who)
    return client.post(path, data or {}, content_type=JSON, **EMBED)


def row(client, who, task):
    client.force_login(who)
    return next(r for r in client.get(LIST).json()["tasks"] if r["id"] == f"local:{task.id}")


# --- Writing a task needs a date. ----------------------------------------------

def test_a_task_written_without_a_date_is_refused(client, editor):
    client.force_login(editor)
    data = body()
    del data["due_on"]
    refused = client.post(LIST, data, content_type=JSON, **EMBED)
    assert refused.status_code == 400 and refused.json()["due_on"] == ["Choose a deadline."]
    for empty in (None, ""):
        refused = client.post(LIST, body(due_on=empty), content_type=JSON, **EMBED)
        assert refused.status_code == 400 and refused.json()["due_on"] == ["Choose a deadline."]
    assert not Task.objects.exists()


def test_a_date_in_the_past_is_refused_and_today_is_fine(client, editor):
    client.force_login(editor)
    refused = client.post(LIST, body(due_on=day(-1).isoformat()), content_type=JSON, **EMBED)
    assert refused.status_code == 400 and refused.json()["due_on"] == ["The deadline can't be in the past."]
    made = client.post(LIST, body(due_on=day(0).isoformat()), content_type=JSON, **EMBED)
    assert made.status_code == 201 and made.json()["due_on"] == day(0).isoformat()


def test_a_date_that_is_not_a_date_is_refused(client, editor):
    client.force_login(editor)
    refused = client.post(LIST, body(due_on="soon"), content_type=JSON, **EMBED)
    assert refused.status_code == 400 and refused.json()["due_on"] == ["Choose a deadline."]


def test_an_edit_that_keeps_an_old_date_is_allowed(client, editor):
    task = a_task(due=day(-10))
    client.force_login(editor)
    kept = client.put(f"{LIST}{task.id}/", body(title="Renamed", due_on=day(-10).isoformat()),
                      content_type=JSON, **EMBED)
    assert kept.status_code == 200 and kept.json()["title"] == "Renamed"
    moved = client.put(f"{LIST}{task.id}/", body(due_on=day(-9).isoformat()), content_type=JSON, **EMBED)
    assert moved.status_code == 400
    assert client.put(f"{LIST}{task.id}/", body(due_on=day(7).isoformat()),
                      content_type=JSON, **EMBED).status_code == 200


def test_an_edit_of_a_task_with_no_date_needs_one(client, editor):
    task = a_task(due=None)
    client.force_login(editor)
    data = body()
    del data["due_on"]
    assert client.put(f"{LIST}{task.id}/", data, content_type=JSON, **EMBED).status_code == 400
    assert client.put(f"{LIST}{task.id}/", body(due_on=None), content_type=JSON, **EMBED).status_code == 400
    assert client.put(f"{LIST}{task.id}/", body(), content_type=JSON, **EMBED).status_code == 200
    task.refresh_from_db()
    assert task.due_on == day(5)


# --- A task with no date keeps working. ------------------------------------------

def test_a_task_with_no_date_says_so_with_nulls_and_no_overdue(client, people):
    task = a_task(due=None)
    seen = row(client, people[0], task)
    assert (seen["due_on"], seen["overdue"], seen["past_due"]) == (None, False, False)


def test_claim_finish_undo_and_let_go_need_no_date(client, people):
    task = a_task(due=None)
    claim = f"{LIST}{task.id}/claim/"
    assert post(client, people[0], claim).status_code == 200
    assert post(client, people[0], f"{LIST}{task.id}/complete/").status_code == 200
    assert client.delete(f"{LIST}{task.id}/complete/", **EMBED).status_code == 204
    assert client.delete(claim, **EMBED).status_code == 204


# --- Overdue. ----------------------------------------------------------------------

def test_a_task_due_later_or_today_is_not_overdue(client, people):
    for n in (0, 3):
        seen = row(client, people[0], a_task(due=day(n), title=f"t{n}"))
        assert seen["due_on"] == day(n).isoformat() and seen["overdue"] is False and seen["past_due"] is False


def test_a_task_past_its_day_is_overdue_and_stays_claimable(client, people):
    task = a_task(due=day(-1))
    seen = row(client, people[0], task)
    assert (seen["overdue"], seen["past_due"], seen["full"]) == (True, True, False)
    assert post(client, people[0], f"{LIST}{task.id}/claim/").status_code == 200
    assert Task.objects.get().active is True


def test_a_finished_task_of_one_place_is_not_overdue_for_anyone(client, people):
    task = a_task(due=day(-2))
    post(client, people[0], f"{LIST}{task.id}/claim/")
    post(client, people[0], f"{LIST}{task.id}/complete/")
    assert row(client, people[0], task)["overdue"] is False
    assert row(client, people[1], task)["overdue"] is False
    assert row(client, people[1], task)["past_due"] is True


def test_a_group_task_is_overdue_until_the_reader_has_finished_it(client, people):
    task = a_task(due=day(-2), capacity=3)
    for person in people[:2]:
        post(client, person, f"{LIST}{task.id}/claim/")
    post(client, people[0], f"{LIST}{task.id}/complete/")
    assert row(client, people[0], task)["overdue"] is False, "done by me"
    assert row(client, people[1], task)["overdue"] is True, "held, not finished"
    assert row(client, people[2], task)["overdue"] is True, "not held"
    client.force_login(people[0])
    client.delete(f"{LIST}{task.id}/complete/", **EMBED)
    assert row(client, people[0], task)["overdue"] is True, "taking the finish back"


def test_the_order_does_not_follow_the_deadline(client, people):
    late = a_task(due=day(-5), title="late")
    soon = a_task(due=day(2), title="soon")
    none = a_task(due=None, title="none")
    client.force_login(people[0])
    ids = [r["id"] for r in client.get(LIST).json()["tasks"]]
    assert ids == [f"local:{none.id}", f"local:{soon.id}", f"local:{late.id}"], "the model's own order"
    post(client, people[0], f"{LIST}{none.id}/claim/")
    post(client, people[0], f"{LIST}{none.id}/complete/")
    ids = [r["id"] for r in client.get(LIST).json()["tasks"]]
    assert ids == [f"local:{soon.id}", f"local:{late.id}", f"local:{none.id}"], "open first, done after"


def test_the_detail_and_the_save_carry_the_same_facts(client, editor):
    task = a_task(due=day(-1))
    client.force_login(editor)
    got = client.get(f"{LIST}{task.id}/").json()
    assert (got["due_on"], got["overdue"]) == (day(-1).isoformat(), True)


# --- The task's own page. --------------------------------------------------------

def page(client, who, task):
    client.force_login(who)
    return client.get(f"/tasks/{task.id}/").content.decode()


def test_the_page_gives_the_day_and_whether_it_is_overdue(client, people):
    task = a_task(due=day(-3))
    html = page(client, people[0], task)
    assert f'data-due="{day(-3).isoformat()}"' in html
    assert 'data-overdue="1"' in html and 'data-past-due="1"' in html


def test_the_page_of_a_task_not_yet_due_is_not_overdue(client, people):
    html = page(client, people[0], a_task(due=day(4)))
    assert 'data-overdue="0"' in html and 'data-past-due="0"' in html


def test_the_page_of_a_task_with_no_date_says_nothing_of_one(client, people):
    html = page(client, people[0], a_task(due=None))
    assert "data-due" not in html and "data-overdue" not in html


def test_the_page_of_a_finished_task_is_not_overdue_but_remembers_the_day(client, people):
    task = a_task(due=day(-3))
    post(client, people[0], f"{LIST}{task.id}/claim/")
    post(client, people[0], f"{LIST}{task.id}/complete/")
    html = page(client, people[0], task)
    assert 'data-overdue="0"' in html and 'data-past-due="1"' in html


def test_the_form_has_a_required_date_field():
    from pathlib import Path
    html = (Path(__file__).resolve().parents[1] / "dashboard/templates/dashboard/next.html").read_text()
    assert 'name="due_on" type="date" required' in html
