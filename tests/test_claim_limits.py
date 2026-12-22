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
