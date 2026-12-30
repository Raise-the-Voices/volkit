"""An unfinished claim runs out after the days the admin set."""

from datetime import timedelta

import pytest
from django.utils import timezone

from conftest import EMBED
from dashboard.expiry import held_until, release_expired
from dashboard.models import BoardClaim, PointsRule, Task, TaskClaim
from dashboard.tasks import BoardTaskSerializer, item_id

ITEM = "board:sudan:task:4"


def a_task(**over):
    return Task.objects.create(title="Call", description="Call them", **over)


def claimed(user, task, days_ago, **over):
    claim = TaskClaim.objects.create(user=user, task=task, **over)
    TaskClaim.objects.filter(pk=claim.pk).update(created_at=timezone.now() - timedelta(days=days_ago))
    return claim


def test_five_days_is_the_start(db):
    assert PointsRule.current_claim_days() == 5


def test_an_old_claim_is_free_again(person):
    claimed(person, a_task(), 6)
    release_expired()
    assert not TaskClaim.objects.exists()


def test_a_claim_in_its_days_stays(person):
    claimed(person, a_task(), 4)
    release_expired()
    assert TaskClaim.objects.exists()


def test_the_admin_s_number_decides(person):
    PointsRule.objects.update_or_create(pk=1, defaults={"claim_days": 10})
    claimed(person, a_task(), 6)
    release_expired()
    assert TaskClaim.objects.exists()


def test_a_task_s_own_number_wins(person):
    claimed(person, a_task(claim_days=2), 3)
    release_expired()
    assert not TaskClaim.objects.exists()


def test_a_finished_claim_is_never_let_go(person):
    claimed(person, a_task(), 30, completed_at=timezone.now(), points=1)
    release_expired()
    assert TaskClaim.objects.exists()


def test_a_board_claim_is_let_go_only_while_the_board_lists_it_open(person):
    claim = BoardClaim.objects.create(user=person, item=ITEM, title="t")
    BoardClaim.objects.filter(pk=claim.pk).update(claimed_at=timezone.now() - timedelta(days=6))
    release_expired()
    assert BoardClaim.objects.exists(), "it may be closed: its holder still has to press"
    release_expired([ITEM])
    assert not BoardClaim.objects.exists()


def test_somebody_else_can_take_a_task_that_ran_out(client, person, other):
    task = a_task()
    claimed(person, task, 6)
    client.force_login(other)
    got = client.post(f"/api/tasks/{task.id}/claim/", {}, content_type="application/json", **EMBED)
    assert got.status_code == 200
    assert TaskClaim.objects.get().user == other


def test_the_holder_is_told_until_when(client, person):
    claimed(person, a_task(), 1)
    client.force_login(person)
    row = client.get("/api/tasks/").json()["tasks"][0]
    assert row["held_until"] == (timezone.now() + timedelta(days=4)).date().isoformat()


def the_row(client, person):
    client.force_login(person)
    return client.get("/api/tasks/").json()["tasks"][0]


@pytest.mark.parametrize("days_ago, last", [(3.9, False), (4.1, True)])
def test_the_last_day_is_said(client, person, days_ago, last):
    claimed(person, a_task(), days_ago)
    assert the_row(client, person)["last_day"] is last


def test_the_last_day_follows_the_task_s_own_days(client, person):
    claimed(person, a_task(claim_days=30), 4.5)
    assert the_row(client, person)["last_day"] is False


def test_a_finished_claim_has_no_last_day(client, person):
    claimed(person, a_task(), 4.5, completed_at=timezone.now(), points=1)
    assert the_row(client, person)["last_day"] is False


def test_only_the_holder_is_told(client, person, other):
    claimed(person, a_task(), 4.5)
    row = the_row(client, other)
    assert row["last_day"] is False and row["held_until"] is None


def test_the_task_s_page_says_the_last_day_in_place_of_the_date(client, person):
    task = a_task()
    claimed(person, task, 4.5)
    client.force_login(person)
    page = client.get(f"/tasks/{task.id}/").content.decode()
    assert "Less than a day left to finish it." in page
    assert "Yours until" not in page


def test_an_archived_task_is_not_said_to_have_a_day_to_finish_it(client, person):
    task = a_task(active=False)
    claimed(person, task, 4.5)
    client.force_login(person)
    page = client.get(f"/tasks/{task.id}/").content.decode()
    assert "Less than a day left" not in page
    assert "Yours until" in page


@pytest.mark.parametrize("days_ago, last", [(3.9, False), (4.1, True)])
def test_the_last_day_of_a_board_claim_is_said(person, days_ago, last):
    claim = BoardClaim(user=person, item=ITEM, title="t",
                       claimed_at=timezone.now() - timedelta(days=days_ago))
    seen = BoardTaskSerializer(context={"viewer": person, "claim_days": 5, "board_claims": {ITEM: claim}})
    row = {"kind": "task", "id": 4, "project_slug": "sudan", "ref": 4}
    assert item_id(row) == ITEM
    assert seen.get_last_day(row) is last
    assert seen.get_last_day({**row, "not_listed": True}) is False


# --- a finish that is taken back ---------------------------------------------


def undo(client, person, task):
    client.force_login(person)
    assert client.delete(f"/api/tasks/{task.pk}/complete/", **EMBED).status_code == 204
    client.get("/api/tasks/")  # the read that lets go of what has run out
    return TaskClaim.objects.filter(user=person, task=task).first()


@pytest.mark.parametrize("claim_days", [None, 1, 2])
def test_a_finish_taken_back_after_the_days_ran_out_is_held_again(client, person, claim_days):
    task = a_task(claim_days=claim_days)
    claimed(person, task, 6, completed_at=timezone.now(), points=1)
    mine = undo(client, person, task)
    assert mine is not None and mine.completed_at is None
    # There is time to finish it: a day at least.
    assert held_until(mine.created_at, claim_days or 5) > timezone.now() + timedelta(hours=23)
    assert client.post(f"/api/tasks/{task.pk}/complete/", **EMBED).status_code == 200


def test_a_finish_taken_back_in_its_days_keeps_the_day_it_runs_out(client, person):
    task = a_task()
    claim = claimed(person, task, 3, completed_at=timezone.now(), points=1)
    claim.refresh_from_db()
    assert undo(client, person, task).created_at == claim.created_at


@pytest.mark.claim_limits
def test_a_finish_taken_back_does_not_use_up_today_s_claim(client, person):
    task = a_task()
    claimed(person, task, 6, completed_at=timezone.now(), points=1)
    undo(client, person, task)
    assert client.post(f"/api/tasks/{a_task().pk}/claim/", **EMBED).status_code == 200
