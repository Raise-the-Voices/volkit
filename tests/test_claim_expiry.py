"""An unfinished claim runs out after the days the admin set."""

from datetime import timedelta

from django.utils import timezone

from conftest import EMBED
from dashboard.expiry import release_expired
from dashboard.models import BoardClaim, PointsRule, Task, TaskClaim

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
