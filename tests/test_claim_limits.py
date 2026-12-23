"""A person takes one task a day and three in seven days, unless the admin says otherwise."""

from datetime import timedelta

import pytest
from django.utils import timezone

from conftest import EMBED
from dashboard.models import ClaimRule, Event, Task, TaskClaim, PointsRule

pytestmark = [pytest.mark.django_db, pytest.mark.claim_limits]


def tasks(n, **fields):
    return [Task.objects.create(title=f"t{i}", description="d", **fields) for i in range(n)]


def claim(client, task):
    return client.post(f"/api/tasks/{task.id}/claim/", **EMBED)


def days_ago(task, days):
    TaskClaim.objects.filter(task=task).update(created_at=timezone.now() - timedelta(days=days))


def test_one_a_day(client, person):
    first, second = tasks(2)
    client.force_login(person)
    assert claim(client, first).status_code == 200
    refused = claim(client, second)
    assert refused.status_code == 429 and "today" in refused.json()["detail"]
    # The same claim asked for twice is not a second one.
    assert claim(client, first).status_code == 200
    # Letting go gives the place in the day back.
    client.delete(f"/api/tasks/{first.id}/claim/", **EMBED)
    assert claim(client, second).status_code == 200


def test_three_in_seven_days(client, person):
    # Held longer than the week here, so no claim runs out during the test.
    PointsRule.objects.update_or_create(pk=1, defaults={"claim_days": 30})
    a, b, c, d = tasks(4)
    client.force_login(person)
    for task, age in ((a, 6), (b, 3), (c, 1)):
        assert claim(client, task).status_code == 200
        days_ago(task, age)
    refused = claim(client, d)
    assert refused.status_code == 429 and "7 days" in refused.json()["detail"]
    days_ago(a, 7)
    assert claim(client, d).status_code == 200


def test_the_admin_sets_the_numbers_and_zero_is_no_limit(client, person):
    ClaimRule.load()
    ClaimRule.objects.update(per_day=0, per_week=0)
    client.force_login(person)
    assert [claim(client, t).status_code for t in tasks(5)] == [200] * 5


def test_an_events_steps_are_not_counted(client, person):
    event = Event.objects.create(title="e", starts_at=timezone.now() + timedelta(days=3))
    steps = [Task.objects.create(title="s", description="d", event=event, order=n, capacity=500) for n in (1, 2)]
    client.force_login(person)
    assert [claim(client, t).status_code for t in steps + tasks(1)] == [200, 200, 200]


def test_the_limits_are_in_the_admin(admin_client):
    page = admin_client.get("/admin/dashboard/claimrule/")
    assert page.status_code == 200 and ClaimRule.objects.get().per_day == 1


# --- the list says the limit before the press -------------------------------

def limit(client):
    return client.get("/api/tasks/").json()["claim_limit"]


def test_the_list_says_the_limit_and_that_another_task_can_be_taken(client, person):
    tasks(1)
    client.force_login(person)
    assert limit(client) == {"per_day": 1, "can_claim": True, "reason": ""}


def test_at_the_limit_the_list_gives_the_refusals_own_sentence(client, person):
    first, second = tasks(2)
    client.force_login(person)
    claim(client, first)
    said = limit(client)
    assert said["per_day"] == 1 and said["can_claim"] is False
    # Not a second wording: what the list says is what the refused claim says.
    assert said["reason"] == claim(client, second).json()["detail"]
    client.delete(f"/api/tasks/{first.id}/claim/", **EMBED)
    assert limit(client) == {"per_day": 1, "can_claim": True, "reason": ""}


def test_the_list_says_the_weeks_limit_too(client, person):
    PointsRule.objects.update_or_create(pk=1, defaults={"claim_days": 30})
    a, b, c, d = tasks(4)
    client.force_login(person)
    for task, age in ((a, 6), (b, 3), (c, 1)):
        claim(client, task)
        days_ago(task, age)
    said = limit(client)
    assert said["can_claim"] is False and said["reason"] == claim(client, d).json()["detail"]
    assert "7 days" in said["reason"]


def test_with_no_limit_the_list_says_so(client, person):
    ClaimRule.load()
    ClaimRule.objects.update(per_day=0, per_week=0)
    first, _ = tasks(2)
    client.force_login(person)
    claim(client, first)
    assert limit(client) == {"per_day": 0, "can_claim": True, "reason": ""}


def test_the_admins_number_is_the_one_said(client, person):
    ClaimRule.load()
    ClaimRule.objects.update(per_day=3, per_week=0)
    client.force_login(person)
    assert limit(client)["per_day"] == 3


def test_a_board_claim_counts_in_what_the_list_says(client, person):
    from dashboard.models import BoardClaim
    BoardClaim.objects.create(user=person, item="board:sudan:task:4", title="t")
    client.force_login(person)
    assert limit(client)["can_claim"] is False


def test_an_events_step_is_marked_as_outside_the_limit(client, person):
    event = Event.objects.create(title="e", starts_at=timezone.now() + timedelta(days=3))
    step = Task.objects.create(title="s", description="d", event=event, order=1, capacity=500)
    ordinary, = tasks(1)
    client.force_login(person)
    # Taking the step does not use up the day.
    claim(client, step)
    answer = client.get("/api/tasks/").json()
    rows = {row["id"]: row["claim_limited"] for row in answer["tasks"]}
    assert rows == {f"local:{step.id}": False, f"local:{ordinary.id}": True}
    assert answer["claim_limit"]["can_claim"] is True
    # At the limit the step can still be taken, as the row says.
    claim(client, ordinary)
    other_step = Task.objects.create(title="s2", description="d", event=event, order=2, capacity=500)
    assert limit(client)["can_claim"] is False
    assert claim(client, other_step).status_code == 200


def test_an_editor_is_held_to_the_limit_like_anyone(client, editor):
    first, second = tasks(2)
    client.force_login(editor)
    claim(client, first)
    assert limit(client)["can_claim"] is False and claim(client, second).status_code == 429


def test_reading_the_list_does_not_write_the_rule(client, person):
    client.force_login(person)
    assert limit(client)["per_day"] == 1
    assert not ClaimRule.objects.exists()
