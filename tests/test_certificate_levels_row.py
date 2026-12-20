"""The row of a certificate with levels in GET /api/me/certificates/: the keys it has,
where the person's points put them, and how few queries it takes."""

from django.db import connection
from django.test.utils import CaptureQueriesContext

from conftest import EMBED
from dashboard.models import Certificate, CertificateRequest
from test_certificate_levels_request import ask, earn, issue, levelled

MINE = "/api/me/certificates/"
BASE_KEYS = {"id", "name", "state", "note", "earned_at", "progress", "target"}
LEVEL_KEYS = BASE_KEYS | {"level", "level_label", "next_level", "history"}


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
    assert "issued_at" not in got and "link" not in got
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
