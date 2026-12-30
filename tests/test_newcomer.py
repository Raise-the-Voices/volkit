"""The home page of a person in their first days: the first cards, and the rest over time."""

import json
import re
from datetime import timedelta

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from dashboard import newcomer
from dashboard.cards import load_dashboard
from dashboard.models import BoardClaim, DashLayout, OnboardingState, Task, TaskClaim, VolunteerMilestone

HOME = load_dashboard("home")
FIRST = [c["id"] for c in HOME["cards"] if c.get("newcomer")]
MORE = "Show the other cards now"


def signed_in(user, days_ago=0, **over):
    VolunteerMilestone.objects.update_or_create(
        user=user, defaults={"first_signed_in_at": timezone.now() - timedelta(days=days_ago), **over})
    return user


@pytest.fixture
def new(started):
    return signed_in(started)


def home(client, user):
    client.force_login(user)
    html = client.get("/").content.decode()
    ids = re.findall(r'data-card="([^"]+)"', html)
    return html, [i for i in ids if not i.startswith("band-")]


def test_the_first_cards_are_four_and_are_what_the_page_shows(client, new):
    html, ids = home(client, new)
    assert ids == FIRST and len(FIRST) == 4
    to_come = sum(1 for c in HOME["cards"] if not c.get("newcomer") and not c.get("in_section"))
    # Finishing a task does not change the page that is open, so the line names the next visit.
    assert MORE in html and f"{to_come} more come the next time you open this page after you finish a task" in html


def test_a_card_whose_neighbour_is_to_come_fills_the_row(client, new):
    assert re.search(r'data-card="cases"[^>]*data-w="12"', home(client, new)[0])
    signed_in(new, 20)
    assert re.search(r'data-card="cases"[^>]*data-w="7"', home(client, new)[0])


def finish_a_task(user):
    TaskClaim.objects.create(user=user, task=Task.objects.create(title="T"), completed_at=timezone.now(), points=1)


@pytest.mark.parametrize("change", [
    finish_a_task,
    lambda user: BoardClaim.objects.create(user=user, item="board:p:task:1", title="x", done_at=timezone.now(), points=1),
    lambda user: signed_in(user, newcomer.NEW_DAYS),
    lambda user: VolunteerMilestone.objects.filter(user=user).delete(),
    lambda user: type(user).objects.filter(pk=user.pk).update(is_staff=True),
], ids=["finished a task", "finished a board item", "two weeks", "no recorded sign-in", "staff"])
def test_the_whole_page_is_there(client, new, change):
    change(new)
    new.refresh_from_db()
    html, ids = home(client, new)
    assert set(FIRST) < set(ids) and "events" in ids and MORE not in html


def test_a_claim_that_is_not_finished_leaves_the_first_cards(client, new):
    TaskClaim.objects.create(user=new, task=Task.objects.create(title="T"))
    assert home(client, new)[1] == FIRST


def test_the_button_shows_every_card_for_good_and_keeps_the_first_time(client, new):
    client.force_login(new)
    ticked = OnboardingState.objects.get(user=new).updated_at
    assert client.post("/me/cards/", follow=True).redirect_chain == [("/", 302)]
    row = OnboardingState.objects.get(user=new)
    assert row.all_cards_at and row.updated_at == ticked
    html, ids = home(client, new)
    assert "events" in ids and MORE not in html
    client.post("/me/cards/")
    assert OnboardingState.objects.get(user=new).all_cards_at == row.all_cards_at


def test_the_button_is_a_post_of_a_signed_in_person(client, new):
    assert client.post("/me/cards/")["Location"].startswith("/auth/login/")
    client.force_login(new)
    assert client.get("/me/cards/").status_code == 405
    assert OnboardingState.objects.get(user=new).all_cards_at is None


def test_the_button_needs_the_csrf_token(new):
    from django.test import Client
    strict = Client(enforce_csrf_checks=True)
    strict.force_login(new)
    assert strict.post("/me/cards/").status_code == 403


def test_a_card_the_person_placed_or_hid_is_on_the_page_and_nothing_is_rewritten(client, new):
    layout = {"items": {"events": {"x": 0, "y": 0, "w": 12}}, "hidden": ["team"], "view": "grid"}
    DashLayout.objects.create(user=new, dashboard="home", layout=layout)
    _, ids = home(client, new)
    assert set(ids) == {*FIRST, "events", "team"}
    assert DashLayout.objects.get(user=new).layout == layout


@pytest.mark.parametrize("layout", [[], "x", {"items": [], "hidden": {}}, {"items": None, "hidden": [1, None, []]}])
def test_a_layout_of_another_shape_is_no_arrangement(client, new, layout):
    DashLayout.objects.create(user=new, dashboard="home", layout=layout)
    assert home(client, new)[1] == FIRST


def test_a_dashboard_that_marks_no_card_is_the_same_for_a_new_person(client, new):
    client.force_login(new)
    html = client.get("/d/activity/").content.decode()
    assert MORE not in html
    for card in load_dashboard("activity")["cards"]:
        assert card.get("in_section") or f'data-card="{card["id"]}"' in html


def test_the_rule_costs_one_query_and_the_arrangement_one_more(new):
    with CaptureQueriesContext(connection) as asked:
        newcomer.first_cards(HOME, new, "home")
    assert len(asked) == 2
    signed_in(new, 20)
    with CaptureQueriesContext(connection) as asked:
        assert newcomer.first_cards(HOME, new, "home") == (HOME, 0)
    assert len(asked) == 1


def test_the_press_is_in_the_download(client, new):
    client.force_login(new)
    client.post("/me/cards/")
    assert json.loads(client.get("/me/data/download/").content)["onboarding"]["all_cards_at"]
