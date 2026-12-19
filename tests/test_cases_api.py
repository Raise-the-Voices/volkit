"""The cases that need a voice, as the dashboard may show them.

The cases app keeps the records; VolKit reads them and copies nothing. The
privacy test is the important one: only the safe fields reach the dashboard.
"""

import socket
import urllib.error
from unittest import mock

import pytest
from django.core.cache import cache
from django.test import override_settings

CASES = "https://cases.example"
LIST = "/api/cases/"


@pytest.fixture(autouse=True)
def no_cache():
    """Each test reads the cases app afresh."""
    cache.clear()
    yield
    cache.clear()


def upstream(**over):
    """An entry as the cases app's attention endpoint sends it."""
    entry = {
        "id": 12,
        "display_name": "Khalid M.",
        "status": "detained",
        "status_label": "Detained",
        "location": {"country": "Sudan", "display": "Port Sudan", "precision": "city"},
        "days_since_last_report": 94,
        "severity": "serious",
        "withheld": [],
    }
    entry.update(over)
    return entry


def read(client, person, entries):
    """The endpoint's answer, with the cases app answering these entries."""
    client.force_login(person)
    with mock.patch("dashboard.cases._fetch", return_value={"entries": entries}):
        return client.get(LIST)


# --- the safe fields only -------------------------------------------------

@override_settings(VOLKIT_CASES_URL=CASES)
def test_a_volunteer_reads_the_cases_that_need_a_voice(client, person):
    r = read(client, person, [upstream()])
    assert r.status_code == 200
    assert r.json() == {
        "cases": [{
            "id": 12,
            "display_name": "Khalid M.",
            "status": "detained",
            "status_label": "Detained",
            "location": {"country": "Sudan", "display": "Port Sudan"},
            "days_since_last_report": 94,
            "severity": "serious",
            "href": "https://cases.example/persons/12",
        }],
        "total": 1,
    }


@override_settings(VOLKIT_CASES_URL=CASES)
def test_a_row_holds_the_safe_fields_and_nothing_else(client, person):
    """The row is built key by key: a field the cases app sends that we did
    not expect is dropped, not passed on."""
    r = read(client, person, [upstream()])
    row = r.json()["cases"][0]
    assert set(row) == {"id", "display_name", "status", "status_label", "location",
                        "days_since_last_report", "severity", "href"}
    assert set(row["location"]) == {"country", "display"}


@override_settings(VOLKIT_CASES_URL=CASES)
def test_the_severity_the_cases_app_sends_reaches_the_card(client, person):
    """The cases app says how stale a case is; the dashboard passes the word on."""
    for word in ("ok", "warn", "serious"):
        cache.clear()
        r = read(client, person, [upstream(severity=word)])
        assert r.json()["cases"][0]["severity"] == word


@override_settings(VOLKIT_CASES_URL=CASES)
def test_an_unknown_or_missing_severity_is_dropped(client, person):
    for word in ("urgent", "", None, 3, ["serious"]):
        cache.clear()
        r = read(client, person, [upstream(severity=word)])
        assert r.status_code == 200
        assert "severity" not in r.json()["cases"][0]
    entry = upstream()
    del entry["severity"]
    cache.clear()
    assert "severity" not in read(client, person, [entry]).json()["cases"][0]


@override_settings(VOLKIT_CASES_URL=CASES)
def test_the_withheld_list_does_not_reach_the_dashboard(client, person):
    """What a case withholds stays in the cases app."""
    r = read(client, person, [upstream(withheld=["identity", "location"])])
    assert r.status_code == 200
    row = r.json()["cases"][0]
    assert "withheld" not in row
    assert "withheld" not in r.content.decode()


@override_settings(VOLKIT_CASES_URL=CASES)
def test_the_precision_of_the_location_does_not_reach_the_dashboard(client, person):
    """How precise the location is, is the cases app's business."""
    r = read(client, person, [upstream(location={"country": "Sudan", "display": "Port Sudan",
                                                  "precision": "city"})])
    row = r.json()["cases"][0]
    assert set(row["location"]) == {"country", "display"}
    assert "precision" not in r.content.decode()
    assert "city" not in r.content.decode()


@override_settings(VOLKIT_CASES_URL=CASES)
def test_a_case_that_carries_more_than_it_should_leaks_nothing(client, person):
    """The cases app masks what it sends; if it ever sends more, the extra
    stays in the cases app."""
    leaky = upstream(
        full_name="Khalid Mohammed",
        date_of_birth="1979-04-02",
        narrative="He was taken from his home at dawn.",
        aliases=["Khalid M.", "the engineer"],
        medical_status="malnourished",
        advocate_notes="Call his family first.",
        email="khalid@example.com",
        photo_url="https://cases.example/photos/12.jpg",
        url="https://cases.example/testimonies/persons/12",
    )
    r = read(client, person, [leaky])
    assert r.status_code == 200
    row = r.json()["cases"][0]
    assert set(row) == {"id", "display_name", "status", "status_label", "location",
                        "days_since_last_report", "severity", "href"}
    body = r.content.decode()
    for secret in ("Khalid Mohammed", "1979-04-02", "at dawn", "the engineer",
                   "malnourished", "Call his family", "khalid@example.com", "photos/12.jpg"):
        assert secret not in body


@override_settings(VOLKIT_CASES_URL=CASES)
def test_a_case_that_withholds_its_location_has_no_location(client, person):
    """The cases app sends no location at all when the case withholds one."""
    r = read(client, person, [upstream(location=None)])
    row = r.json()["cases"][0]
    assert "location" not in row
    assert set(row) == {"id", "display_name", "status", "status_label",
                        "days_since_last_report", "severity", "href"}


@override_settings(VOLKIT_CASES_URL=CASES)
def test_a_case_with_no_report_at_all_has_no_days(client, person):
    """A case that has never been reported is the most stale, not the least."""
    r = read(client, person, [upstream(days_since_last_report=None, severity="serious")])
    row = r.json()["cases"][0]
    assert row["days_since_last_report"] is None
    assert row["severity"] == "serious"


@override_settings(VOLKIT_CASES_URL=CASES)
def test_the_href_is_the_cases_own_page(client, person):
    r = read(client, person, [upstream(id=7), upstream(id=8)])
    assert [c["href"] for c in r.json()["cases"]] == [
        "https://cases.example/persons/7",
        "https://cases.example/persons/8",
    ]


@override_settings(VOLKIT_CASES_URL="https://cases.example/")
def test_the_href_has_no_trailing_slash(client, person):
    """A trailing slash would send every case link through a redirect."""
    r = read(client, person, [upstream()])
    assert r.json()["cases"][0]["href"] == "https://cases.example/persons/12"


@override_settings(VOLKIT_CASES_URL=CASES)
def test_the_most_stale_comes_first(client, person):
    r = read(client, person, [upstream(id=1, days_since_last_report=94),
                              upstream(id=2, days_since_last_report=300)])
    assert [c["id"] for c in r.json()["cases"]] == [1, 2]
    assert r.json()["total"] == 2


# --- the cases app is not there -------------------------------------------

@override_settings(VOLKIT_CASES_URL=CASES)
def test_the_cases_app_unreachable_answers_an_empty_list(client, person):
    client.force_login(person)
    with mock.patch("dashboard.cases._fetch", side_effect=OSError):
        r = client.get(LIST)
    assert r.status_code == 200
    assert r.json() == {"cases": [], "total": 0}


@override_settings(VOLKIT_CASES_URL=CASES)
def test_a_timeout_answers_an_empty_list(client, person):
    """A timeout is what urlopen raises when the cases app is too slow."""
    client.force_login(person)
    with mock.patch("urllib.request.urlopen", side_effect=socket.timeout):
        r = client.get(LIST)
    assert r.status_code == 200
    assert r.json() == {"cases": [], "total": 0}


@override_settings(VOLKIT_CASES_URL=CASES)
def test_a_mistake_in_our_own_code_is_not_hidden_as_a_missing_section(client, person):
    """Only the cases app being down empties the list. Our own mistake is raised."""
    client.force_login(person)
    with mock.patch("dashboard.cases._fetch", side_effect=TypeError):
        with pytest.raises(TypeError):
            client.get(LIST)


@override_settings(VOLKIT_CASES_URL=CASES)
def test_the_cases_app_answering_something_else_answers_an_empty_list(client, person):
    client.force_login(person)
    with mock.patch("dashboard.cases._fetch", side_effect=ValueError):
        r = client.get(LIST)
    assert r.status_code == 200
    assert r.json() == {"cases": [], "total": 0}


@override_settings(VOLKIT_CASES_URL=CASES)
def test_a_non_200_answers_an_empty_list(client, person):
    """A 500 from the cases app is a response, not a crash."""
    client.force_login(person)
    with mock.patch("urllib.request.urlopen") as open_url:
        open_url.side_effect = urllib.error.HTTPError(
            "https://cases.example/api/persons/attention/",
            500, "Server Error", {}, None)
        r = client.get(LIST)
    assert r.status_code == 200
    assert r.json() == {"cases": [], "total": 0}


@override_settings(VOLKIT_CASES_URL=CASES)
def test_bad_json_answers_an_empty_list(client, person):
    client.force_login(person)
    with mock.patch("dashboard.cases.json.load", side_effect=ValueError):
        r = client.get(LIST)
    assert r.status_code == 200
    assert r.json() == {"cases": [], "total": 0}


@override_settings(VOLKIT_CASES_URL=CASES)
def test_a_bare_list_is_not_read(client, person):
    """The attention endpoint answers with an object holding the entries."""
    client.force_login(person)
    with mock.patch("dashboard.cases._fetch", return_value=[upstream()]):
        r = client.get(LIST)
    assert r.status_code == 200
    assert r.json() == {"cases": [], "total": 0}


@override_settings(VOLKIT_CASES_URL=CASES)
def test_an_answer_without_entries_is_not_read(client, person):
    client.force_login(person)
    with mock.patch("dashboard.cases._fetch", return_value={"cases": []}):
        r = client.get(LIST)
    assert r.status_code == 200
    assert r.json() == {"cases": [], "total": 0}


@override_settings(VOLKIT_CASES_URL=CASES)
def test_a_case_without_an_id_is_not_read(client, person):
    client.force_login(person)
    with mock.patch("dashboard.cases._fetch", return_value={"entries": [upstream(id=None)]}):
        r = client.get(LIST)
    assert r.status_code == 200
    assert r.json() == {"cases": [], "total": 0}


@override_settings(VOLKIT_CASES_URL=CASES)
def test_a_case_with_a_days_count_that_is_not_a_number_is_not_read(client, person):
    client.force_login(person)
    with mock.patch("dashboard.cases._fetch",
                    return_value={"entries": [upstream(days_since_last_report="many")]}):
        r = client.get(LIST)
    assert r.status_code == 200
    assert r.json() == {"cases": [], "total": 0}


def test_the_cases_app_unset_answers_an_empty_list(client, person):
    with override_settings(VOLKIT_CASES_URL=""):
        client.force_login(person)
        with mock.patch("dashboard.cases._fetch") as fetch:
            r = client.get(LIST)
    assert r.status_code == 200
    assert r.json() == {"cases": [], "total": 0}
    fetch.assert_not_called()


def test_the_cases_app_is_not_asked_for_the_unmasked_list(client, person):
    """Only the attention endpoint is read."""
    with override_settings(VOLKIT_CASES_URL=CASES):
        client.force_login(person)
        with mock.patch("urllib.request.urlopen") as open_url:
            open_url.return_value.__enter__.return_value.read.return_value = b"{}"
            r = client.get(LIST)
    assert open_url.call_count == 1
    asked = open_url.call_args[0][0].full_url
    assert asked == "https://cases.example/api/persons/attention/"
    assert r.status_code == 200


# --- who may read ---------------------------------------------------------

def test_signed_out_is_told_to_sign_in(client, db):
    assert client.get(LIST).status_code == 401


@override_settings(VOLKIT_CASES_URL=CASES)
def test_a_signed_in_person_reads_the_cases(client, person):
    client.force_login(person)
    with mock.patch("dashboard.cases._fetch", return_value={"entries": [upstream()]}):
        r = client.get(LIST)
    assert r.status_code == 200
    assert r.json()["total"] == 1


# --- the read itself ------------------------------------------------------

@override_settings(VOLKIT_CASES_URL=CASES)
def test_the_read_times_out_after_five_seconds():
    from dashboard import cases as cases_module
    assert cases_module.TIMEOUT == 5


@override_settings(VOLKIT_CASES_URL=CASES)
def test_the_read_is_cached_for_a_short_while(client, person):
    client.force_login(person)
    with mock.patch("dashboard.cases._fetch",
                    return_value={"entries": [upstream()]}) as fetch:
        assert client.get(LIST).json()["total"] == 1
        assert client.get(LIST).json()["total"] == 1
    assert fetch.call_count == 1
