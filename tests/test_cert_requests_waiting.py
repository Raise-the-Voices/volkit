"""The staff's row on the home page: how many asks for a certificate wait.

The server decides who sees it. The count is read for the staff only, so for a
volunteer the row is not in the page and no query for it is made.
"""

import json
from pathlib import Path

from django.contrib.auth import get_user_model
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from dashboard import certificates, nav
from dashboard.models import Certificate, CertificateRequest

HOME = Path(__file__).resolve().parents[1] / "dashboards" / "home.json"
ROW = 'class="admin-strip"'


def asks(open_count, issued_count=0):
    """Open asks, and asks the staff have issued, each from its own person."""
    cert = Certificate.objects.create(name="C", slug="c", tasks_required=1)
    users = get_user_model().objects
    for i in range(open_count + issued_count):
        person = users.create_user(username=f"p{i}@example.com", email=f"p{i}@example.com")
        if i < open_count:
            CertificateRequest.objects.create(user=person, certificate=cert)
        else:
            CertificateRequest.objects.create(user=person, certificate=cert,
                                              issued_at=timezone.now(), link="https://example.org/c")


def home(client, user):
    client.force_login(user)
    response = client.get("/")
    assert response.status_code == 200
    return response.content.decode()


def test_staff_see_the_count_and_the_link(client, editor):
    asks(2)
    page = home(client, editor)
    assert ROW in page
    assert "2 certificate requests waiting" in page
    assert 'href="/certificates/requests/">2 certificate requests waiting</a>' in page


def test_one_request_is_singular(client, editor):
    asks(1)
    page = home(client, editor)
    assert "1 certificate request waiting" in page
    assert "1 certificate requests" not in page


def test_with_nothing_waiting_the_row_says_so(client, editor):
    asks(0, issued_count=1)
    page = home(client, editor)
    assert ROW in page
    assert "No certificate requests waiting" in page


def test_a_volunteer_sees_no_row_and_no_query_is_made(client, started):
    asks(2)
    with CaptureQueriesContext(connection) as seen:
        page = home(client, started)
    assert ROW not in page
    assert "certificate requests waiting" not in page
    # Their own asks are read for the certificates card; the staff's count is not.
    assert not [q for q in seen if "dashboard_certificaterequest" in q["sql"] and "COUNT" in q["sql"]]


def test_staff_load_does_query_the_requests(client, editor):
    """The counterpart of the volunteer's test: the query is the staff's alone."""
    asks(1)
    with CaptureQueriesContext(connection) as seen:
        home(client, editor)
    assert [q for q in seen if "dashboard_certificaterequest" in q["sql"] and "COUNT" in q["sql"]]


def test_signed_out_gets_the_landing_page_without_the_row(client, db):
    asks(2)
    response = client.get("/")
    assert response.status_code == 200
    assert ROW not in response.content.decode()
    assert client.get("/d/home/").status_code == 302


def test_it_is_not_a_card_of_the_page():
    """What the staff have to do is in one row, never between a person's own cards."""
    cards = [c["id"] for c in json.loads(HOME.read_text())["cards"]]
    assert "cert-requests-waiting" not in cards


def test_the_nav_and_the_row_say_one_number(client, editor, monkeypatch):
    """links_for reads the count from open_requests(), not a count of its own."""
    asks(2)
    monkeypatch.setattr(nav, "open_requests", lambda: 7)
    client.force_login(editor)
    monkeypatch.setattr(nav, "team_for", lambda email: None)
    links = client.get("/api/nav/").json()["me"]["links"]
    assert next(x for x in links if x["label"] == "Certificate requests")["count"] == 7
    assert certificates.open_requests() == 2
