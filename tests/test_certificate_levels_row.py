"""The row of a certificate with levels in GET /api/me/certificates/: the keys it has,
where the person's points put them, and how few queries it takes."""

from django.db import connection
from django.test.utils import CaptureQueriesContext

from conftest import EMBED
from dashboard.models import Certificate, CertificateRequest
from test_certificate_levels_request import ask, ask_level, earn, issue, levelled, undo_all

MINE = "/api/me/certificates/"
BASE_KEYS = {"id", "name", "state", "note", "earned_at", "progress", "target"}
LEVEL_KEYS = BASE_KEYS | {"level", "level_label", "next_level", "history", "levels"}


def mine(client, slug="storyteller"):
    return next(r for r in client.get(MINE).json()["certificates"] if r["id"] == slug)


def test_below_silver_the_row_is_in_progress_towards_silver(client, person):
    levelled()
    earn(person, 3)
    client.force_login(person)
    got = mine(client)
    assert set(got) == LEVEL_KEYS
    assert (got["state"], got["progress"], got["target"]) == ("in_progress", 3, 5)
    assert (got["level"], got["level_label"], got["next_level"], got["history"]) == (None, None, "silver", [])


def test_at_silver_the_row_is_ready(client, person):
    levelled()
    earn(person, 5)
    client.force_login(person)
    got = mine(client)
    assert (got["state"], got["level"], got["level_label"], got["next_level"]) == ("ready", "silver", "Silver", "gold")
    assert (got["progress"], got["target"]) == (5, 12)
    assert "Silver" in got["note"]


def test_the_ask_answers_with_the_row_requested(client, person):
    levelled()
    earn(person, 5)
    client.force_login(person)
    got = ask(client)
    assert got.status_code == 201
    row = got.json()
    assert set(row) == LEVEL_KEYS
    assert (row["state"], row["level"]) == ("requested", "silver")


def test_issued_carries_when_and_the_link(client, person, editor):
    levelled()
    earn(person, 5)
    client.force_login(person)
    ask(client)
    client.force_login(editor)
    issue(client, CertificateRequest.objects.get().id)
    client.force_login(person)
    got = mine(client)
    assert set(got) == LEVEL_KEYS | {"issued_at", "link"}
    assert (got["state"], got["link"], got["history"]) == ("issued", "https://certs.example/abc", [])


def test_the_next_level_is_a_new_ask_and_the_earlier_one_is_history(client, person, editor):
    levelled()
    earn(person, 5)
    client.force_login(person)
    ask(client)
    client.force_login(editor)
    issue(client, CertificateRequest.objects.get().id)
    client.force_login(person)
    earn(person, 7)
    got = mine(client)
    assert (got["state"], got["level"], got["next_level"]) == ("ready", "gold", "platinum")
    # The row's own date and link are the highest issued level's: Silver's.
    assert got["link"] == "https://certs.example/abc" and got["issued_at"]
    assert [(h["level"], h["level_label"], h["link"]) for h in got["history"]] == [
        ("silver", "Silver", "https://certs.example/abc")]
    assert set(got["history"][0]) == {"level", "level_label", "issued_at", "link"}


def test_history_holds_only_what_was_issued(client, person):
    levelled()
    earn(person, 5)
    client.force_login(person)
    ask(client)
    earn(person, 7)
    assert mine(client)["history"] == []


def test_at_platinum_the_target_is_the_top_and_there_is_no_next(client, person):
    levelled()
    earn(person, 45)
    client.force_login(person)
    got = mine(client)
    assert (got["level"], got["next_level"], got["progress"], got["target"]) == ("platinum", None, 45, 30)


def test_a_certificate_with_no_start_and_no_ask_hides_the_card(client, person):
    levelled()
    client.force_login(person)
    assert client.get(MINE).json()["certificates"] == []


def test_the_level_follows_the_points_and_is_not_stored(client, person):
    levelled()
    earn(person, 12)
    client.force_login(person)
    assert mine(client)["level"] == "gold"
    levelled_row = Certificate.objects.get(slug="storyteller")
    levelled_row.gold_points = 20
    levelled_row.save()
    assert mine(client)["level"] == "silver"


def test_a_plain_certificate_has_the_keys_it_always_had(client, person):
    Certificate.objects.create(name="Plain", slug="plain", tasks_required=2)
    earn(person, 1, certificate=Certificate.objects.get(slug="plain"))
    client.force_login(person)
    assert set(mine(client, "plain")) == BASE_KEYS


def test_the_onboarding_row_is_untouched(client, person):
    levelled()
    earn(person, 5)
    client.force_login(person)
    first = client.get(MINE).json()["certificates"][0]
    assert first["id"] == "volunteer" and set(first) == BASE_KEYS


def test_two_people_see_their_own_levels(client, person, other):
    levelled()
    earn(person, 12)
    earn(other, 5)
    client.force_login(person)
    assert mine(client)["level"] == "gold"
    client.force_login(other)
    assert mine(client)["level"] == "silver"


def test_more_levelled_certificates_do_not_add_queries(client, person):
    levelled("one")
    earn(person, 12)
    client.force_login(person)
    client.get(MINE)
    with CaptureQueriesContext(connection) as few:
        client.get(MINE)
    for slug in ("two", "three", "four", "five"):
        levelled(slug)
    with CaptureQueriesContext(connection) as many:
        client.get(MINE)
    assert len(many) == len(few)
    asks = [q for q in many if "dashboard_certificaterequest" in q["sql"]]
    sums = [q for q in many if "SUM" in q["sql"] and "dashboard_taskclaim" in q["sql"]]
    assert len(asks) == 1 and len(sums) == 1


# --- Each level on its own. ---------------------------------------------------------

def states(row):
    return {e["level"]: e["state"] for e in row["levels"]}


def test_levels_are_always_three_in_order_with_their_points(client, person):
    levelled()
    earn(person, 3)
    client.force_login(person)
    got = mine(client)
    assert [(e["level"], e["level_label"], e["points"], e["state"]) for e in got["levels"]] == [
        ("silver", "Silver", 5, "locked"), ("gold", "Gold", 12, "locked"), ("platinum", "Platinum", 30, "locked")]


def test_reached_levels_are_ready_and_the_row_is_ready(client, person):
    levelled()
    earn(person, 12)
    client.force_login(person)
    got = mine(client)
    assert states(got) == {"silver": "ready", "gold": "ready", "platinum": "locked"}
    assert got["state"] == "ready" and "Gold" in got["note"]


def test_asking_gold_leaves_silver_ready(client, person):
    levelled()
    earn(person, 12)
    client.force_login(person)
    row = ask_level(client, "gold").json()
    assert states(row) == {"silver": "ready", "gold": "requested", "platinum": "locked"}
    assert row["state"] == "ready"


def test_row_state_is_requested_when_nothing_is_ready_and_something_is_asked(client, person):
    levelled()
    earn(person, 12)
    client.force_login(person)
    ask_level(client, "silver")
    row = ask_level(client, "gold").json()
    assert row["state"] == "requested"


def test_issued_level_carries_its_own_date_and_link(client, person, editor):
    levelled()
    earn(person, 12)
    client.force_login(person)
    ask_level(client, "gold")
    client.force_login(editor)
    issue(client, CertificateRequest.objects.get().id)
    client.force_login(person)
    got = mine(client)
    gold = got["levels"][1]
    assert gold["state"] == "issued" and gold["link"] == "https://certs.example/abc" and gold["issued_at"]
    assert "link" not in got["levels"][0]
    assert got["link"] == gold["link"] and got["issued_at"] == gold["issued_at"]
    assert got["state"] == "ready"


def test_an_issued_level_never_goes_back(client, person, editor):
    levelled()
    earn(person, 12)
    client.force_login(person)
    ask_level(client, "gold")
    client.force_login(editor)
    issue(client, CertificateRequest.objects.get().id)
    undo_all(person)
    client.force_login(person)
    got = mine(client)
    assert got["level"] == "gold" and got["level_label"] == "Gold"
    assert states(got) == {"silver": "locked", "gold": "issued", "platinum": "locked"}
    assert got["levels"][1]["link"] == "https://certs.example/abc"
    assert got["state"] == "issued" and got["next_level"] == "platinum"
    assert CertificateRequest.objects.count() == 1


def test_an_open_ask_follows_the_points(client, person):
    levelled()
    earn(person, 12)
    client.force_login(person)
    ask_level(client, "gold")
    undo_all(person)
    earn(person, 5)
    got = mine(client)
    assert got["level"] == "silver" and states(got)["gold"] == "locked"
    # The ask is kept, and the row says so; a level nobody asked for says nothing.
    by_level = {entry["level"]: entry for entry in got["levels"]}
    assert by_level["gold"].get("asked") is True
    assert "asked" not in by_level["silver"] and "asked" not in by_level["platinum"]
    assert CertificateRequest.objects.filter(level="gold").exists()
    assert ask_level(client, "gold").status_code == 409
    earn(person, 7)
    got = mine(client)
    assert states(got)["gold"] == "requested" and got["level"] == "gold"
    assert all("asked" not in entry for entry in got["levels"])


def test_an_open_ask_keeps_the_card_when_the_points_are_gone(client, person):
    levelled()
    earn(person, 12)
    client.force_login(person)
    ask_level(client, "gold")
    undo_all(person)
    got = mine(client)
    assert got["level"] is None and got["progress"] == 0
    assert states(got) == {"silver": "locked", "gold": "locked", "platinum": "locked"}


def test_the_counter_looks_above_the_level_the_person_holds(client, person, editor):
    """Gold issued and the points fallen: the next level is Platinum, never Silver."""
    levelled()
    earn(person, 12)
    client.force_login(person)
    ask_level(client, "gold")
    client.force_login(editor)
    issue(client, CertificateRequest.objects.get().id)
    undo_all(person)
    earn(person, 4)
    client.force_login(person)
    got = mine(client)
    assert got["next_level"] == "platinum" and got["progress"] == 4 and got["target"] == 30


def test_nothing_unlocked_counts_toward_silver_and_all_unlocked_toward_nothing(client, person):
    levelled()
    client.force_login(person)
    earn(person, 2)
    got = mine(client)
    assert got["next_level"] == "silver" and got["target"] == 5
    earn(person, 30)
    got = mine(client)
    assert got["next_level"] is None and got["target"] == 30


def test_the_note_names_every_level_that_can_be_asked_for(client, person):
    levelled()
    client.force_login(person)
    earn(person, 5)
    assert mine(client)["note"] == "You can ask for Silver now."
    earn(person, 7)
    assert mine(client)["note"] == "You can ask for Silver and Gold now."
    earn(person, 18)
    assert mine(client)["note"] == "You can ask for Silver, Gold and Platinum now."
