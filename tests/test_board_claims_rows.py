"""What a board row says about its claim and its points, and where a finished board
task shows up in a person's own activity."""

from unittest import mock

import pytest
from django.core.cache import cache
from django.db import connection
from django.test import override_settings
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from dashboard.models import BoardClaim, PointsRule
from test_board import a_task
from test_board_claims import ITEM, ON, Board, listed

LIST = "/api/tasks/"
MINE = "/api/activity/mine/"


def rows(client, board_rows):
    cache.clear()
    with override_settings(**ON), mock.patch("urllib.request.urlopen", Board(board_rows)):
        return client.get(LIST).json()["board_tasks"]


def test_a_row_nobody_took_says_so_and_carries_the_points(client, person):
    client.force_login(person)
    row = rows(client, [listed()])[0]
    assert row["id"] == ITEM and row["claim"] is None and row["points"] == 1


def test_the_points_are_the_rules_value(client, person):
    PointsRule.objects.update_or_create(pk=1, defaults={"board_task_points": 9})
    client.force_login(person)
    assert rows(client, [listed()])[0]["points"] == 9


def test_reading_the_list_does_not_write_the_rule(client, person):
    client.force_login(person)
    rows(client, [listed()])
    assert not PointsRule.objects.exists()


def test_my_claim_carries_its_id_and_mine(client, person):
    held = BoardClaim.objects.create(user=person, item=ITEM, title="t")
    client.force_login(person)
    assert rows(client, [listed()])[0]["claim"] == {
        "id": held.pk, "holder": "a@example.com", "mine": True, "done": False}


def test_someone_else_s_claim_has_the_name_and_no_id(client, person, other):
    BoardClaim.objects.create(user=other, item=ITEM, title="t")
    client.force_login(person)
    assert rows(client, [listed()])[0]["claim"] == {
        "id": None, "holder": "s@example.com", "mine": False, "done": False}


def test_a_finished_claim_says_done(client, person):
    BoardClaim.objects.create(user=person, item=ITEM, title="t", done_at=timezone.now(), points=2)
    client.force_login(person)
    assert rows(client, [listed()])[0]["claim"]["done"] is True


def test_only_the_item_claimed_carries_a_claim(client, person):
    BoardClaim.objects.create(user=person, item=ITEM, title="t")
    client.force_login(person)
    got = rows(client, [listed(), listed(ref=5, id=9)])
    assert {r["id"]: r["claim"] is not None for r in got} == {ITEM: True, "board:sudan:task:5": False}


def test_a_story_and_a_task_with_the_same_number_are_not_mixed(client, person):
    BoardClaim.objects.create(user=person, item="board:sudan:story:4", title="t")
    client.force_login(person)
    assert rows(client, [listed()])[0]["claim"] is None


def test_the_old_keys_are_still_there(client, person):
    client.force_login(person)
    row = rows(client, [listed()])[0]
    for key in ("id", "source", "title", "description", "status", "is_closed", "finished_date", "assignee",
                "tags", "story_ref", "story_subject", "kind", "project_slug", "project_name", "modified_date", "url"):
        assert key in row


def count(client, board_rows):
    cache.clear()
    with override_settings(**ON), mock.patch("urllib.request.urlopen", Board(board_rows)):
        with CaptureQueriesContext(connection) as queries:
            assert client.get(LIST).status_code == 200
    return len(queries)


def test_the_claims_of_a_long_list_cost_the_queries_of_a_short_one(client, person, other):
    client.force_login(person)
    small = [listed(ref=1, id=101)]
    big = [listed(ref=n, id=100 + n) for n in range(1, 31)]
    for n in range(1, 31, 2):
        BoardClaim.objects.create(user=other if n % 4 else person, item=f"board:sudan:task:{n}", title="t")
    assert count(client, big) == count(client, small)


def test_a_list_of_no_board_rows_costs_no_more_than_before(client, person):
    client.force_login(person)
    assert count(client, []) == 3


def test_a_list_of_board_rows_costs_two_queries_more_than_none(client, person):
    client.force_login(person)
    assert count(client, [listed()]) == count(client, []) + 2


# --- What happened. ----------------------------------------------------------

def test_a_finished_board_task_is_in_the_person_s_activity(client, person):
    BoardClaim.objects.create(user=person, item=ITEM, title="Confirm with Jihad", done_at=timezone.now(), points=1)
    client.force_login(person)
    entries = client.get(MINE).json()["entries"]
    assert [(e["kind"], e["label"], e["title"]) for e in entries] == [
        ("board-done", "Finished a board task", "Confirm with Jihad")]
    assert entries[0]["occurred_at"]


def test_a_claim_not_finished_is_not_in_the_activity(client, person):
    BoardClaim.objects.create(user=person, item=ITEM, title="t")
    client.force_login(person)
    assert client.get(MINE).json()["entries"] == []


def test_nobody_sees_someone_else_s_finished_board_task(client, person, other):
    BoardClaim.objects.create(user=other, item=ITEM, title="t", done_at=timezone.now(), points=1)
    client.force_login(person)
    assert client.get(MINE).json()["entries"] == []


def test_the_nav_total_counts_a_board_finish(client, person):
    BoardClaim.objects.create(user=person, item=ITEM, title="t", done_at=timezone.now(), points=4)
    client.force_login(person)
    assert client.get("/api/nav/").json()["me"]["points"] == 4
