"""Taking a board item on, letting it go, and finishing it once the board shows it closed."""

import json
import urllib.error
from unittest import mock

import pytest
from django.core.cache import cache
from django.test import override_settings

from conftest import EMBED, called
from dashboard import points
from dashboard.models import BoardClaim, PointsRule
from dashboard.session import name_of
from test_board import FakeResponse, a_task

URL = "https://tasks.example"
ITEM = "board:sudan:task:4"
ON = dict(VOLKIT_TASK_BOARD_URL=URL, VOLKIT_TASK_BOARD_PROJECT="sudan")
JSON = {"content_type": "application/json", **EMBED}
CLAIMS = "/api/board-claims/"


class Board:
    """A stand-in board: what it lists as open, and what each by_ref read says."""

    def __init__(self, open_rows=(), by_ref=None):
        self.open_rows = list(open_rows)
        self.by_ref = by_ref
        self.reads = []

    def __call__(self, req, timeout=None):
        url = req.full_url
        if "by_slug" in url:
            return FakeResponse(json.dumps({"id": 6, "slug": "sudan"}).encode(), {})
        if "by_ref" in url:
            self.reads.append(url)
            if isinstance(self.by_ref, Exception):
                raise self.by_ref
            if self.by_ref is None:
                raise urllib.error.HTTPError(url, 404, "x", {}, None)
            return FakeResponse(json.dumps(self.by_ref).encode(), {})
        if "/api/v1/userstories?" in url:
            return FakeResponse(b"[]", {})
        if "/api/v1/tasks?" in url:
            return FakeResponse(json.dumps(self.open_rows).encode(), {})
        return FakeResponse(json.dumps({"description": ""}).encode(), {})


def listed(**over):
    return a_task(**{"ref": 4, "id": 8, "subject": "Confirm with Jihad", **over})


def closed(**over):
    return listed(**{"is_closed": True, "status_extra_info": {"name": "Done", "is_closed": True}, **over})


@pytest.fixture
def board():
    """The board lists item 4 as open and, asked about it fresh, says it is open."""
    stand_in = Board([listed()], by_ref=listed())
    with override_settings(**ON), mock.patch("urllib.request.urlopen", stand_in):
        yield stand_in


def claim(client, item=ITEM):
    return client.post(CLAIMS, {"id": item}, **JSON)


def finish(client, pk):
    return client.post(f"{CLAIMS}{pk}/done/", {}, **JSON)


def release(client, pk):
    return client.delete(f"{CLAIMS}{pk}/", **EMBED)


# --- Taking an item. ---------------------------------------------------------

def test_a_volunteer_takes_an_open_item(client, person, board):
    client.force_login(person)
    got = claim(client)
    assert got.status_code == 201
    row = BoardClaim.objects.get()
    assert (row.user, row.item, row.title, row.done_at, row.points) == (person, ITEM, "Confirm with Jihad", None, None)
    assert got.json()["id"] == row.pk and got.json()["mine"] is True and got.json()["done"] is False


def test_asking_twice_is_the_same_claim(client, person, board):
    client.force_login(person)
    first = claim(client).json()["id"]
    again = claim(client)
    assert again.status_code == 200 and again.json()["id"] == first
    assert BoardClaim.objects.count() == 1


def test_another_person_is_told_who_holds_it(client, person, other, board):
    called(person, "Ann Lee")
    client.force_login(person)
    claim(client)
    client.force_login(other)
    got = claim(client)
    assert got.status_code == 409
    assert got.json()["holder"] == "Ann Lee" and "Ann Lee" in got.json()["detail"]
    assert BoardClaim.objects.get().user == person


def listing_after_a_rival_took_it(rival):
    """The board list is read after the check for a holder and before the write, so a
    claim written by this stand-in lands exactly in the gap between the two."""
    from dashboard import boardclaims
    real = boardclaims.board_tasks

    def read():
        BoardClaim.objects.create(user=rival, item=ITEM, title="x")
        return real()

    return mock.patch.object(boardclaims, "board_tasks", side_effect=read)


def test_a_race_for_the_same_item_gives_one_holder(client, person, other, board):
    called(other, "Sam Ode")
    client.force_login(person)
    with listing_after_a_rival_took_it(other):
        got = claim(client)
    assert got.status_code == 409 and got.json()["holder"] == "Sam Ode"
    assert BoardClaim.objects.get().user == other


def test_a_race_for_the_same_item_by_the_same_person_is_the_same_claim(client, person, board):
    client.force_login(person)
    with listing_after_a_rival_took_it(person):
        got = claim(client)
    assert got.status_code == 200 and got.json()["mine"] is True and BoardClaim.objects.count() == 1


def test_an_item_the_board_does_not_list_cannot_be_taken(client, person, board):
    client.force_login(person)
    assert claim(client, "board:sudan:task:99").status_code == 404
    assert not BoardClaim.objects.exists()


def test_a_closed_item_is_not_listed_and_cannot_be_taken(client, person):
    stand_in = Board([closed()], by_ref=closed())
    client.force_login(person)
    with override_settings(**ON), mock.patch("urllib.request.urlopen", stand_in):
        assert claim(client).status_code == 404
    assert not BoardClaim.objects.exists()


@pytest.mark.parametrize("item", [
    "board:other:task:4", "local:4", "board:sudan:bug:4", "board:sudan:task:0", "x" * 300, "", "board:sudan:task:4 "])
def test_an_id_that_is_not_an_item_of_the_project_is_refused(client, person, board, item):
    client.force_login(person)
    assert claim(client, item).status_code == 400
    assert not BoardClaim.objects.exists()


@pytest.mark.parametrize("data", [{}, {"id": 4}, {"id": None}, {"id": ["a"]}, {"item": ITEM}])
def test_a_body_without_an_id_string_is_refused(client, person, board, data):
    client.force_login(person)
    assert client.post(CLAIMS, data, **JSON).status_code == 400


def test_the_title_kept_is_held_to_the_column(client, person):
    stand_in = Board([a_task(ref=4, subject="t" * 600)])
    client.force_login(person)
    with override_settings(**ON), mock.patch("urllib.request.urlopen", stand_in):
        assert claim(client).status_code == 201
    assert len(BoardClaim.objects.get().title) == 300


def test_a_story_can_be_taken(client, person):
    story = {"id": 3, "ref": 9, "project": 6, "subject": "Plan", "status_extra_info": {"name": "New", "is_closed": False},
             "project_extra_info": {"name": "Sudan", "slug": "sudan", "id": 6}, "is_closed": False}

    def stand_in(req, timeout=None):
        url = req.full_url
        if "by_slug" in url:
            return FakeResponse(json.dumps({"id": 6}).encode(), {})
        if "/userstories?" in url:
            return FakeResponse(json.dumps([story]).encode(), {})
        if "/tasks?" in url:
            return FakeResponse(b"[]", {})
        return FakeResponse(b"{}", {})

    client.force_login(person)
    with override_settings(**ON), mock.patch("urllib.request.urlopen", stand_in):
        assert claim(client, "board:sudan:story:9").status_code == 201


# --- The endpoint's rules. ---------------------------------------------------

def test_nobody_signed_out_can_do_any_of_it(client, board):
    assert client.post(CLAIMS, {"id": ITEM}, **JSON).status_code == 401
    assert client.post(CLAIMS + "1/done/", {}, **JSON).status_code == 401
    assert client.delete(CLAIMS + "1/", **EMBED).status_code == 401


def test_a_write_from_an_origin_that_is_not_allowed_is_refused(client, person, board):
    client.force_login(person)
    got = client.post(CLAIMS, {"id": ITEM}, content_type="application/json",
                      HTTP_X_EMBED="1", HTTP_ORIGIN="https://evil.example")
    assert got.status_code in (401, 403)
    assert not BoardClaim.objects.exists()


def test_a_get_is_not_an_endpoint(client, person, board):
    client.force_login(person)
    assert client.get(CLAIMS).status_code == 405


# --- The board is off. -------------------------------------------------------

@pytest.mark.parametrize("setting", [{"VOLKIT_TASK_BOARD_URL": ""}, {"VOLKIT_TASK_BOARD_PROJECT": ""}])
def test_with_the_board_unset_every_endpoint_is_404(client, person, setting):
    row = BoardClaim.objects.create(user=person, item=ITEM, title="t")
    client.force_login(person)
    with override_settings(**{**ON, **setting}):
        assert claim(client).status_code == 404
        assert finish(client, row.pk).status_code == 404
        assert release(client, row.pk).status_code == 404
    assert BoardClaim.objects.count() == 1


# --- Finishing. --------------------------------------------------------------

def test_the_holder_finishes_it_once_the_board_shows_it_closed(client, person, board):
    client.force_login(person)
    pk = claim(client).json()["id"]
    board.by_ref = closed()
    got = finish(client, pk)
    assert got.status_code == 200 and got.json()["done"] is True and got.json()["points"] == 1
    row = BoardClaim.objects.get()
    assert row.done_at is not None and row.points == 1
    assert points.total(person) == 1


def test_a_closed_item_in_the_status_shape_counts_too(client, person, board):
    client.force_login(person)
    pk = claim(client).json()["id"]
    board.by_ref = {**listed(), "is_closed": False, "status_extra_info": {"name": "Done", "is_closed": True}}
    assert finish(client, pk).status_code == 200


def test_the_points_are_what_the_rule_says_at_the_finish(client, person, board):
    PointsRule.objects.update_or_create(pk=1, defaults={"board_task_points": 7})
    client.force_login(person)
    pk = claim(client).json()["id"]
    board.by_ref = closed()
    assert finish(client, pk).json()["points"] == 7
    PointsRule.objects.filter(pk=1).update(board_task_points=50)
    assert BoardClaim.objects.get().points == 7
    assert points.total(person) == 7


def test_an_item_the_board_still_shows_open_awards_nothing(client, person, board):
    client.force_login(person)
    pk = claim(client).json()["id"]
    got = finish(client, pk)
    assert got.status_code == 409 and got.json()["detail"] == "The board still shows it open."
    row = BoardClaim.objects.get()
    assert (row.done_at, row.points) == (None, None)


@pytest.mark.parametrize("fault", [None, TimeoutError("slow"), urllib.error.URLError("down")], ids=["404", "timeout", "down"])
def test_an_unreadable_board_awards_nothing(client, person, board, fault):
    client.force_login(person)
    pk = claim(client).json()["id"]
    board.by_ref = fault
    got = finish(client, pk)
    assert got.status_code == 503
    assert BoardClaim.objects.get().done_at is None and points.total(person) == 0


def test_an_answer_for_another_item_awards_nothing(client, person, board):
    client.force_login(person)
    pk = claim(client).json()["id"]
    board.by_ref = closed(ref=5)
    assert finish(client, pk).status_code == 503
    assert BoardClaim.objects.get().done_at is None


def test_who_closed_it_on_the_board_does_not_matter(client, person, board):
    client.force_login(person)
    pk = claim(client).json()["id"]
    board.by_ref = closed(assigned_to=99, assigned_to_extra_info={"full_name_display": "Somebody Else"})
    assert finish(client, pk).status_code == 200
    assert BoardClaim.objects.get().user == person


def test_finishing_twice_is_the_same_finish_and_reads_nothing(client, person, board):
    client.force_login(person)
    pk = claim(client).json()["id"]
    board.by_ref = closed()
    finish(client, pk)
    first = BoardClaim.objects.get()
    reads = len(board.reads)
    board.by_ref = listed()
    again = finish(client, pk)
    assert again.status_code == 200 and again.json()["done"] is True
    assert len(board.reads) == reads
    assert BoardClaim.objects.get().done_at == first.done_at and points.total(person) == 1


def test_nobody_finishes_someone_else_s_claim(client, person, other, board):
    client.force_login(person)
    pk = claim(client).json()["id"]
    board.by_ref = closed()
    client.force_login(other)
    assert finish(client, pk).status_code == 404
    assert BoardClaim.objects.get().done_at is None and points.total(other) == 0


def test_a_claim_that_does_not_exist_is_404(client, person, board):
    client.force_login(person)
    assert finish(client, 9999).status_code == 404


def test_the_finish_reads_the_item_with_no_credentials_and_no_write(client, person, board):
    seen = []
    client.force_login(person)
    pk = claim(client).json()["id"]
    board.by_ref = closed()
    real = Board.__call__

    def watch(self, req, timeout=None):
        seen.append((req.get_method(), req.data, dict(req.header_items()), timeout))
        return real(self, req, timeout)

    with mock.patch.object(Board, "__call__", watch):
        finish(client, pk)
    assert seen
    for method, data, headers, timeout in seen:
        assert method == "GET" and data is None and timeout <= 5
        assert not {"Authorization", "X-volkit-token"} & set(headers)


# --- Letting go. -------------------------------------------------------------

def test_the_holder_lets_go_of_an_unfinished_claim(client, person, other, board):
    client.force_login(person)
    pk = claim(client).json()["id"]
    assert release(client, pk).status_code == 204
    assert not BoardClaim.objects.exists()
    client.force_login(other)
    assert claim(client).status_code == 201


def test_a_finished_claim_is_never_let_go(client, person, board):
    client.force_login(person)
    pk = claim(client).json()["id"]
    board.by_ref = closed()
    finish(client, pk)
    got = release(client, pk)
    assert got.status_code == 409
    assert BoardClaim.objects.get().done_at is not None and points.total(person) == 1


def test_nobody_lets_go_of_someone_else_s_claim(client, person, other, board):
    client.force_login(person)
    pk = claim(client).json()["id"]
    client.force_login(other)
    assert release(client, pk).status_code == 404
    assert BoardClaim.objects.count() == 1


def test_letting_go_of_nothing_is_404(client, person, board):
    client.force_login(person)
    assert release(client, 9999).status_code == 404


def test_the_section_stays_for_a_claim_the_board_no_longer_lists(client, person, board):
    """Nothing else to show: the holder still needs "I finished it"."""
    client.force_login(person)
    for step in client.get("/api/me/onboarding/").json()["steps"]:
        client.post("/api/me/onboarding/", {"step": step["id"], "done": True}, **JSON)
    claim(client)
    board.open_rows = []
    cache.clear()
    assert "<volkit-do-this-next" in client.get("/").content.decode()


def test_an_item_the_board_gives_to_somebody_else_cannot_be_claimed(client, person, board):
    board.open_rows = [listed(assigned_to_extra_info={"full_name_display": "Somebody Else"})]
    client.force_login(person)
    got = claim(client)
    assert got.status_code == 409
    assert got.json()["holder"] == "Somebody Else"
    assert not BoardClaim.objects.exists()
    assert client.get("/api/tasks/").json()["board_tasks"][0]["assigned_elsewhere"] is True


def test_the_board_s_own_assignee_can_claim_the_item(client, person, board):
    board.open_rows = [listed(assigned_to_extra_info={"full_name_display": name_of(person)})]
    client.force_login(person)
    assert claim(client).status_code == 201
