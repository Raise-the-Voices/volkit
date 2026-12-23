"""The events a volunteer can come to: the table, the list, and the editor's
changes. An editor is the staff of this app; a volunteer reads."""

import json
import re
from datetime import timedelta
from pathlib import Path

import pytest
from django.core.exceptions import ValidationError
from django.utils import timezone

from conftest import EMBED
from dashboard.models import EVENT_PLACE_MAX, EVENT_SPEAKER_MAX, EVENT_TITLE_MAX, EVENT_URL_MAX, Event

LIST = "/api/events/"
ROOT = Path(__file__).resolve().parents[1]
SCHEMA = ROOT / "dashboard" / "static" / "events" / "schema.mjs"


def soon(days=3):
    return timezone.now() + timedelta(days=days)


def make(title="Evidence workshop", days=3, **over):
    return Event.objects.create(title=title, starts_at=soon(days), **over)


def body(**over):
    """An event as the form sends it."""
    one = {
        "title": "Evidence workshop",
        "starts_at": soon().isoformat(),
        "url": "https://raisethevoices.org/events/evidence",
        "speaker": "Leyla A.",
        "fundraiser_url": "https://fund.example/leyla",
    }
    one.update(over)
    return one


def send(client, method, path, data=None):
    return getattr(client, method)(path, json.dumps(data) if data is not None else None,
                                   content_type="application/json", **EMBED)


# --- the table ----------------------------------------------------------------

@pytest.mark.django_db
def test_an_event_holds_what_the_card_shows():
    event = make(speaker="Leyla A.", url="https://x.example/e", fundraiser_url="https://x.example/f")
    event.full_clean()
    assert event.active is True
    assert str(event) == "Evidence workshop"


@pytest.mark.django_db
def test_the_events_are_in_the_order_they_happen():
    make("later", days=9)
    make("sooner", days=2)
    assert [e.title for e in Event.objects.all()] == ["sooner", "later"]


@pytest.mark.django_db
@pytest.mark.parametrize("field", ["url", "fundraiser_url"])
@pytest.mark.parametrize("link", ["http://x.example/e", "javascript:alert(1)", "ftp://x.example/e"])
def test_a_link_that_is_not_https_is_refused_by_the_model(field, link):
    event = make(**{field: link})
    with pytest.raises(ValidationError) as caught:
        event.full_clean()
    assert field in caught.value.message_dict


@pytest.mark.django_db
def test_the_links_the_speaker_and_the_title_are_held_to_their_limits():
    # Not saved: Postgres refuses a row this long before the model's check is asked.
    event = Event(title="x" * (EVENT_TITLE_MAX + 1), speaker="y" * (EVENT_SPEAKER_MAX + 1),
                  starts_at=timezone.now(), url="https://x.example/" + "z" * EVENT_URL_MAX)
    with pytest.raises(ValidationError) as caught:
        event.full_clean()
    assert {"title", "speaker", "url"} <= set(caught.value.message_dict)


# --- the list -----------------------------------------------------------------

def test_the_list_needs_a_sign_in(client, db):
    assert client.get(LIST).status_code == 401


def test_a_volunteer_reads_the_events_to_come(client, person):
    make(speaker="Leyla A.", fundraiser_url="https://fund.example/leyla")
    client.force_login(person)
    got = client.get(LIST).json()
    assert got["can_edit"] is False
    assert [e["title"] for e in got["events"]] == ["Evidence workshop"]
    assert got["events"][0]["speaker"] == "Leyla A."
    assert got["events"][0]["fundraiser_url"] == "https://fund.example/leyla"


def test_an_event_stays_for_its_day_and_leaves_the_day_after(client, person):
    midnight = timezone.localtime().replace(hour=0, minute=0, second=0, microsecond=0)
    Event.objects.create(title="began today", starts_at=midnight)
    Event.objects.create(title="yesterday", starts_at=midnight - timedelta(seconds=1))
    client.force_login(person)
    assert [e["title"] for e in client.get(LIST).json()["events"]] == ["began today"]
    Event.objects.all().delete()
    make("past", days=-1)
    make("coming", days=1)
    client.force_login(person)
    assert [e["title"] for e in client.get(LIST).json()["events"]] == ["coming"]


def test_an_event_that_is_switched_off_is_not_in_the_list(client, person):
    make("off", active=False)
    client.force_login(person)
    assert client.get(LIST).json()["events"] == []


def test_the_list_is_soonest_first(client, person):
    make("c", days=9)
    make("a", days=1)
    make("b", days=4)
    client.force_login(person)
    assert [e["title"] for e in client.get(LIST).json()["events"]] == ["a", "b", "c"]


def test_the_list_holds_the_events_behind_read_more_unless_asked_for_fewer(client, person):
    for n in range(8):
        make(f"e{n}", days=n + 1)
    client.force_login(person)
    assert len(client.get(LIST).json()["events"]) == 8
    assert len(client.get(LIST + "?limit=2").json()["events"]) == 2


def test_the_list_is_never_more_than_twenty(client, person):
    for n in range(25):
        make(f"e{n}", days=n + 1)
    client.force_login(person)
    assert len(client.get(LIST + "?limit=500").json()["events"]) == 20
    assert len(client.get(LIST + "?limit=0").json()["events"]) == 1
    assert len(client.get(LIST + "?limit=many").json()["events"]) == 20


def test_an_editor_is_told_they_may_edit(client, editor):
    client.force_login(editor)
    assert client.get(LIST).json()["can_edit"] is True


# --- the editor's changes -----------------------------------------------------

def test_signed_out_cannot_write(client, db):
    assert send(client, "post", LIST, body()).status_code == 401


def test_a_volunteer_cannot_write_the_events(client, person):
    event = make()
    client.force_login(person)
    assert send(client, "post", LIST, body()).status_code == 403
    assert send(client, "put", f"{LIST}{event.id}/", body(title="x")).status_code == 403
    assert send(client, "delete", f"{LIST}{event.id}/").status_code == 403
    assert Event.objects.get().title == "Evidence workshop"


def test_an_editor_adds_an_event(client, editor):
    client.force_login(editor)
    answer = send(client, "post", LIST, body())
    assert answer.status_code == 201
    event = Event.objects.get()
    assert event.title == "Evidence workshop"
    assert event.active is True
    assert answer.json()["id"] == event.id


def test_an_editor_adds_an_event_with_only_a_title_and_a_time(client, editor):
    client.force_login(editor)
    answer = send(client, "post", LIST, {"title": "Vigil", "starts_at": soon().isoformat()})
    assert answer.status_code == 201
    assert Event.objects.get().url == ""


def test_an_editor_changes_an_event(client, editor):
    event = make()
    client.force_login(editor)
    assert send(client, "put", f"{LIST}{event.id}/", body(title="Moved")).status_code == 200
    assert Event.objects.get().title == "Moved"


def test_an_editor_takes_an_event_away(client, editor):
    event = make()
    client.force_login(editor)
    assert send(client, "delete", f"{LIST}{event.id}/").status_code == 204
    assert Event.objects.count() == 0


def test_a_save_cannot_switch_an_event_off_or_on(client, editor):
    client.force_login(editor)
    send(client, "post", LIST, body(active=False))
    assert Event.objects.get().active is True


@pytest.mark.parametrize("field", ["url", "fundraiser_url"])
@pytest.mark.parametrize("link", ["http://x.example/e", "javascript:alert(1)"])
def test_the_server_refuses_a_link_that_is_not_https(client, editor, field, link):
    client.force_login(editor)
    answer = send(client, "post", LIST, body(**{field: link}))
    assert answer.status_code == 400
    assert field in answer.json()
    assert Event.objects.count() == 0


def test_the_server_refuses_a_missing_title_or_time(client, editor):
    client.force_login(editor)
    assert send(client, "post", LIST, body(title="")).status_code == 400
    assert send(client, "post", LIST, body(starts_at="")).status_code == 400
    assert send(client, "post", LIST, body(starts_at="soon")).status_code == 400
    assert send(client, "post", LIST, body(title="x" * (EVENT_TITLE_MAX + 1))).status_code == 400


PAST = "Pick a start in the future. Past events are not shown on the card."


@pytest.mark.django_db
def test_a_new_event_in_the_past_is_refused_with_a_message_on_the_start(client, editor):
    client.force_login(editor)
    answer = send(client, "post", LIST, body(starts_at="1999-06-09T10:00:00Z"))
    assert answer.status_code == 400
    assert answer.json()["starts_at"] == [PAST]
    assert Event.objects.count() == 0


@pytest.mark.django_db
@pytest.mark.parametrize("delta", [timedelta(minutes=1), timedelta(days=7)])
def test_a_new_event_from_a_minute_ahead_on_is_made(client, editor, delta):
    client.force_login(editor)
    answer = send(client, "post", LIST, body(starts_at=(timezone.now() + delta).isoformat()))
    assert answer.status_code == 201


@pytest.mark.django_db
def test_an_event_cannot_be_moved_to_the_past(client, editor):
    event = make()
    client.force_login(editor)
    answer = send(client, "put", f"{LIST}{event.pk}/", body(starts_at="1999-06-09T10:00:00Z"))
    assert answer.status_code == 400
    assert answer.json()["starts_at"] == [PAST]
    event.refresh_from_db()
    assert event.starts_at > timezone.now()


@pytest.mark.django_db
def test_an_event_already_past_may_be_saved_with_its_start_unchanged(client, editor):
    event = make(days=-30)
    client.force_login(editor)
    answer = send(client, "put", f"{LIST}{event.pk}/",
                  body(title="Renamed", starts_at=event.starts_at.isoformat()))
    assert answer.status_code == 200
    event.refresh_from_db()
    assert event.title == "Renamed"


@pytest.mark.django_db
def test_a_volunteer_still_cannot_write_and_gets_403_not_a_message(client, person):
    client.force_login(person)
    assert send(client, "post", LIST, body(starts_at="1999-06-09T10:00:00Z")).status_code == 403


def test_the_form_and_the_server_say_the_same_words_about_a_past_start():
    from dashboard.events import PAST_START
    assert f"'{PAST_START}'" in SCHEMA.read_text()


def test_a_missing_event_is_a_404(client, editor):
    client.force_login(editor)
    assert send(client, "put", f"{LIST}99/", body()).status_code == 404
    assert send(client, "delete", f"{LIST}99/").status_code == 404


# --- the form holds to the model ----------------------------------------------

def test_the_forms_limits_are_the_models():
    source = SCHEMA.read_text()
    found = {k: int(v) for k, v in re.findall(r"(\w+Max):\s*(\d+)", source)}
    assert found == {
        "titleMax": EVENT_TITLE_MAX,
        "speakerMax": EVENT_SPEAKER_MAX,
        "placeMax": EVENT_PLACE_MAX,
        "urlMax": EVENT_URL_MAX,
    }


# --- the card -----------------------------------------------------------------

def test_the_page_has_the_card_when_an_event_is_to_come(client, started):
    make()
    client.force_login(started)
    html = client.get("/").content.decode()
    assert "<volkit-events" in html


def test_the_card_stays_for_a_volunteer_when_nothing_is_to_come(client, started):
    make("past", days=-2)
    client.force_login(started)
    assert "<volkit-events" in client.get("/").content.decode()


def test_an_editor_has_the_card_with_nothing_to_come_so_the_first_event_can_be_added(client, editor):
    client.force_login(editor)
    html = client.get("/").content.decode()
    assert "<volkit-events" in html
    assert "data-events-add" in html


def test_a_volunteer_is_not_given_the_form(client, started):
    make()
    client.force_login(started)
    html = client.get("/").content.decode()
    assert "events-dialog" not in html
    assert "data-events-add" not in html


# --- one event, by id: the same set as the list for a volunteer -----------------

def test_a_volunteer_reads_an_event_to_come_by_id(client, person):
    event = make()
    client.force_login(person)
    assert client.get(f"{LIST}{event.id}/").status_code == 200


def test_a_volunteer_cannot_read_a_past_event_by_id(client, person):
    event = make("past", days=-1)
    client.force_login(person)
    assert client.get(f"{LIST}{event.id}/").status_code == 404


def test_a_volunteer_cannot_read_a_switched_off_event_by_id(client, person):
    event = make("off", active=False)
    client.force_login(person)
    assert client.get(f"{LIST}{event.id}/").status_code == 404


def test_an_editor_reads_past_and_switched_off_events_by_id(client, editor):
    past, off = make("past", days=-1), make("off", active=False)
    client.force_login(editor)
    assert client.get(f"{LIST}{past.id}/").status_code == 200
    assert client.get(f"{LIST}{off.id}/").status_code == 200


def test_the_steps_follow_a_new_name_and_a_new_day(client, editor):
    event = make(url="https://x.example/e")
    client.force_login(editor)
    send(client, "post", f"{LIST}{event.id}/steps/", {})
    later = soon(10)
    assert send(client, "put", f"{LIST}{event.id}/",
                body(title="New name", starts_at=later.isoformat())).status_code == 200
    step = event.steps.get(order=1)
    assert step.title == "Share the event: New name"
    assert step.due_on == timezone.localtime(later).date() - timedelta(days=1)
