"""What one volunteer is told another is called: a name, never an email or the username
made from it. The person themselves and the staff pages still have the email."""

from unittest import mock

import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import override_settings
from django.utils import timezone

from conftest import EMBED, called
from dashboard import team
from dashboard.auth import person_for
from dashboard.models import BoardClaim, Task, TaskClaim
from dashboard.nav import open_for_me
from dashboard.session import is_called, name_for
from test_board_claims import ITEM, ON, Board, listed

THEIRS = "s@example.com"


@pytest.fixture(params=["nothing", "an address"])
def nameless(other, request):
    """Another person with no name to tell: none at all, or an email in its place."""
    return other if request.param == "nothing" else called(other, THEIRS)


@pytest.fixture
def board():
    with override_settings(**ON), mock.patch("urllib.request.urlopen", Board([listed()])) as b:
        yield b


def assigned(name):
    return listed(assigned_to_extra_info={"full_name_display": name})


# --- Another person's name ---

@pytest.mark.parametrize("done", [False, True])
def test_no_task_tells_another_volunteer_s_email(client, person, nameless, done):
    task = Task.objects.create(title="T", description="d")
    TaskClaim.objects.create(user=nameless, task=task, completed_at=timezone.now() if done else None, points=1 if done else None)
    client.force_login(person)
    listing = client.get("/api/tasks/")
    page = client.get(f"/tasks/{task.id}/").content.decode()
    refused = client.post(f"/api/tasks/{task.id}/claim/", {}, content_type="application/json", **EMBED)
    assert listing.json()["tasks"][0]["claimed_by"] == {"name": "", "is_you": False}
    assert refused.status_code == 409 and refused.json()["claimed_by"]["name"] == ""
    assert "by another volunteer." in page
    assert THEIRS not in page + listing.content.decode() + refused.content.decode()


def test_no_board_claim_tells_another_volunteer_s_email(client, person, nameless, board):
    BoardClaim.objects.create(user=nameless, item=ITEM, title="t")
    client.force_login(person)
    listing = client.get("/api/tasks/")
    refused = client.post("/api/board-claims/", {"id": ITEM}, content_type="application/json")
    assert listing.json()["board_tasks"][0]["claim"]["holder"] == ""
    assert refused.status_code == 409
    assert (refused.json()["holder"], refused.json()["detail"]) == ("", "Taken by another volunteer.")
    assert THEIRS not in listing.content.decode() + refused.content.decode()


def test_an_address_the_board_gives_as_a_name_is_not_passed_on(client, person, board):
    board.open_rows = [assigned(THEIRS)]
    client.force_login(person)
    listing = client.get("/api/tasks/")
    refused = client.post("/api/board-claims/", {"id": ITEM}, content_type="application/json")
    assert listing.json()["board_tasks"][0]["assignee"] == {"name": "another volunteer", "initials": ""}
    assert refused.status_code == 409 and refused.json()["holder"] == "another volunteer"
    assert THEIRS not in listing.content.decode() + refused.content.decode()


def test_a_teammate_named_by_an_address_is_on_the_team_without_it():
    rows = [team._member({"name": THEIRS, "is_you": mine})["name"] for mine in (False, True)]
    assert rows == ["A team member", THEIRS]


def test_a_person_still_sees_their_own_email_and_the_staff_see_everyone_s(client, person, editor):
    task = Task.objects.create(title="T", description="d")
    TaskClaim.objects.create(user=person, task=task, completed_at=timezone.now(), points=1)
    assert name_for(person, person) == "a@example.com"
    client.force_login(person)
    assert client.get("/api/nav/").json()["me"]["name"] == "a@example.com"
    client.force_login(editor)
    assert "a@example.com" in client.get("/tasks/completions/").content.decode()


# --- Whether an item is somebody else's ---

def test_an_item_i_hold_is_mine_whatever_the_board_calls_me(client, person, board):
    board.open_rows = [assigned("Annie on the board")]
    BoardClaim.objects.create(user=person, item=ITEM, title="t")
    client.force_login(person)
    row = client.get("/api/tasks/").json()["board_tasks"][0]
    assert row["claim"]["mine"] is True and row["assigned_elsewhere"] is False


def test_two_people_of_one_name_are_told_apart_by_the_claim(client, person, other, board):
    called(person, "Ann Lee")
    BoardClaim.objects.create(user=called(other, "Ann Lee"), item=ITEM, title="t")
    client.force_login(person)
    assert client.get("/api/tasks/").json()["board_tasks"][0]["claim"]["mine"] is False
    assert client.post("/api/board-claims/", {"id": ITEM}, content_type="application/json").status_code == 409


def test_the_board_may_know_a_person_by_name_or_by_email(person, board):
    called(person, "Ann Lee")
    assert is_called(person, "ann lee ") and is_called(person, "A@example.com")
    assert not is_called(person, "") and not is_called(person, None) and not is_called(person, "Ann")
    board.open_rows = [assigned("a@example.com")]
    cache.clear()
    assert open_for_me(person) == 1


# --- The name the sign-in gives ---

def said(sub="7", **more):
    return {"sub": sub, "email": "a@example.com", "email_verified": True, **more}


def test_an_account_added_by_email_gets_its_name_at_the_first_sign_in(person):
    assert person_for(said(name=" Ann Lee ")).first_name == "Ann Lee"
    person.refresh_from_db()
    assert person.get_full_name() == "Ann Lee"


def test_a_name_that_comes_later_is_taken_then_and_never_changed_after(person):
    assert person_for(said()).get_full_name() == ""
    assert person_for(said(name="Ann Lee")).get_full_name() == "Ann Lee"
    assert person_for(said(name="Somebody Else")).get_full_name() == "Ann Lee"


def test_a_name_that_is_there_is_not_overwritten_by_the_first_sign_in(person):
    person.last_name = "Lee"
    person.save()
    assert person_for(said(name="Somebody Else")).get_full_name() == "Lee"


@pytest.mark.parametrize("sub", ["7", "8"])
def test_an_email_is_not_a_name(person, sub):
    email = "a@example.com" if sub == "7" else "new@example.com"
    user = person_for(said(sub, email=email, name=email))
    assert user.get_full_name() == "" and get_user_model().objects.get(pk=user.pk).first_name == ""
