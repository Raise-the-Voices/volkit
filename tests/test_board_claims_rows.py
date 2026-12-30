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
from conftest import called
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
    called(other, "Sam Ode")
    BoardClaim.objects.create(user=other, item=ITEM, title="t")
    client.force_login(person)
    assert rows(client, [listed()])[0]["claim"] == {
        "id": None, "holder": "Sam Ode", "mine": False, "done": False}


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
    by_id = {r["id"]: r for r in rows(client, [listed()])}
    assert by_id[ITEM]["claim"] is None
    assert by_id["board:sudan:story:4"]["not_listed"] is True


def test_a_board_that_cannot_be_read_is_not_said_to_have_dropped_the_item(client, person):
    """What it lists is not known then, so the row keeps the claim and claims nothing more."""
    held = BoardClaim.objects.create(user=person, item=ITEM, title="t")
    client.force_login(person)
    cache.clear()
    with override_settings(**ON), mock.patch("urllib.request.urlopen", side_effect=OSError("down")):
        row = client.get(LIST).json()["board_tasks"][0]
    assert row["claim"]["id"] == held.pk and row["not_listed"] is False
    assert row["held_until"] is None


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


def test_a_list_of_no_board_rows_costs_a_fixed_number_of_queries(client, person):
    """The two of them that let go of claims that ran out: the days, and the waiting claims."""
    client.force_login(person)
    assert count(client, []) == 6


def test_a_list_of_board_rows_costs_one_query_more_than_none(client, person):
    """With rows: the points rule is read once, and the board claims that ran out are let go."""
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


# --- A claim whose item the board no longer lists as open. -------------------

def test_a_claim_whose_item_closed_still_has_a_row_to_press_done_on(client, person):
    """The board lists open items only. Once the holder closes theirs it leaves the
    list, and with it the only button that proves the finish."""
    held = BoardClaim.objects.create(user=person, item=ITEM, title="Confirm with Jihad")
    client.force_login(person)
    got = rows(client, [])
    assert [r["id"] for r in got] == [ITEM], "the holder has no row for the claim"
    assert got[0]["claim"]["id"] == held.pk


def test_the_holder_gets_a_row_made_from_the_claim(client, person):
    held = BoardClaim.objects.create(user=person, item=ITEM, title="Confirm with Jihad")
    PointsRule.objects.update_or_create(pk=1, defaults={"board_task_points": 3})
    client.force_login(person)
    row = rows(client, [])[0]
    assert row["id"] == ITEM and row["title"] == "Confirm with Jihad"
    assert (row["kind"], row["project_slug"], row["source"]) == ("task", "sudan", "board")
    assert row["claim"] == {"id": held.pk, "holder": "a@example.com", "mine": True, "done": False}
    assert row["points"] == 3 and row["not_listed"] is True
    assert row["description"] == "" and row["url"] == "" and row["assignee"] == {}


def test_a_story_claim_reads_its_kind_from_the_id(client, person):
    BoardClaim.objects.create(user=person, item="board:sudan:story:9", title="Plan")
    client.force_login(person)
    row = rows(client, [])[0]
    assert (row["kind"], row["id"]) == ("story", "board:sudan:story:9")


def test_a_listed_row_is_not_not_listed(client, person):
    client.force_login(person)
    assert rows(client, [listed()])[0]["not_listed"] is False


def test_a_claim_that_is_listed_is_one_row_and_not_two(client, person):
    BoardClaim.objects.create(user=person, item=ITEM, title="t")
    client.force_login(person)
    got = rows(client, [listed()])
    assert [(r["id"], r["not_listed"]) for r in got] == [(ITEM, False)]


def test_the_claim_rows_come_before_the_listed_ones(client, person):
    BoardClaim.objects.create(user=person, item="board:sudan:task:99", title="t")
    client.force_login(person)
    assert [r["id"] for r in rows(client, [listed()])] == ["board:sudan:task:99", ITEM]


def test_the_listed_rows_keep_their_order_behind_the_claim_rows(client, person):
    BoardClaim.objects.create(user=person, item="board:sudan:task:99", title="t")
    client.force_login(person)
    got = rows(client, [listed(ref=7, id=7, modified_date="2026-05-18T00:00:00Z"), listed(ref=8, id=8)])
    assert [r["id"] for r in got] == ["board:sudan:task:99", "board:sudan:task:7", "board:sudan:task:8"]


def test_a_listed_row_the_reader_holds_comes_before_the_other_listed_ones(client, person, other):
    BoardClaim.objects.create(user=person, item="board:sudan:task:8", title="t")
    BoardClaim.objects.create(user=person, item="board:sudan:task:99", title="t")
    board = [listed(ref=7, id=7, modified_date="2026-05-18T00:00:00Z"), listed(ref=9, id=9, modified_date="2026-05-17T23:00:00Z"),
             listed(ref=8, id=8)]
    # Somebody who holds nothing reads the board's own order.
    client.force_login(other)
    assert [r["id"] for r in rows(client, board)] == [
        "board:sudan:task:7", "board:sudan:task:9", "board:sudan:task:8"]
    # The holder: the claim the board no longer lists, the listed one they hold, then the rest in order.
    client.force_login(person)
    assert [r["id"] for r in rows(client, board)] == [
        "board:sudan:task:99", "board:sudan:task:8", "board:sudan:task:7", "board:sudan:task:9"]


def test_a_listed_row_the_reader_finished_keeps_its_place(client, person):
    BoardClaim.objects.create(user=person, item="board:sudan:task:8", title="t",
                              done_at=timezone.now(), points=1)
    client.force_login(person)
    got = rows(client, [listed(ref=7, id=7, modified_date="2026-05-18T00:00:00Z"), listed(ref=8, id=8)])
    assert [r["id"] for r in got] == ["board:sudan:task:7", "board:sudan:task:8"]


def test_nobody_else_s_claim_gets_a_row(client, person, other):
    BoardClaim.objects.create(user=other, item=ITEM, title="t")
    client.force_login(person)
    assert rows(client, []) == []


def test_a_finished_claim_gets_no_row(client, person):
    BoardClaim.objects.create(user=person, item=ITEM, title="t", done_at=timezone.now(), points=1)
    client.force_login(person)
    assert rows(client, []) == []


def test_a_claim_with_an_id_that_is_not_a_row_id_gets_no_row(client, person):
    BoardClaim.objects.create(user=person, item="local:4", title="t")
    client.force_login(person)
    assert rows(client, []) == []


@pytest.mark.parametrize("setting", [{"VOLKIT_TASK_BOARD_URL": ""}, {"VOLKIT_TASK_BOARD_PROJECT": ""}])
def test_with_the_board_unset_there_are_no_such_rows(client, person, setting):
    BoardClaim.objects.create(user=person, item=ITEM, title="t")
    client.force_login(person)
    cache.clear()
    with override_settings(**{**ON, **setting}), mock.patch("urllib.request.urlopen", Board([])):
        assert client.get(LIST).json()["board_tasks"] == []


def test_the_rows_of_claims_cost_no_query_each(client, person):
    client.force_login(person)
    BoardClaim.objects.create(user=person, item="board:sudan:task:90", title="t")
    small = count(client, [listed()])
    for n in range(91, 111):
        BoardClaim.objects.create(user=person, item=f"board:sudan:task:{n}", title="t")
    assert count(client, [listed()]) == small


def test_the_holder_finishes_from_the_row_after_the_item_closed(client, person):
    """The whole path: the item leaves the open list, the row is still there, and the
    press on it is proven by the board."""
    from test_board_claims import closed, finish
    held = BoardClaim.objects.create(user=person, item=ITEM, title="t")
    client.force_login(person)
    row = rows(client, [])[0]
    assert row["claim"]["id"] == held.pk
    cache.clear()
    with override_settings(**ON), mock.patch("urllib.request.urlopen", Board([], by_ref=closed())):
        assert finish(client, row["claim"]["id"]).status_code == 200
    held.refresh_from_db()
    assert held.done_at is not None and held.points == 1
    assert rows(client, []) == []
