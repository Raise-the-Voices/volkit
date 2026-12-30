"""What a request says is read once, the same way for every endpoint."""

import pytest
from django.utils import timezone

from conftest import EMBED
from dashboard.inputs import limit_of, storable
from dashboard.models import Certificate, CertificateRequest


@pytest.mark.parametrize("asked, given", [
    ("3", 3), ("0", 1), ("-5", 1), ("99", 10), ("9" * 5000, 5), ("x", 5), ("", 5), ("1.5", 5), (None, 5)])
def test_a_limit_is_held_between_one_and_the_most(rf, asked, given):
    request = rf.get("/", {} if asked is None else {"limit": asked})
    assert limit_of(request, 5, 10) == given


@pytest.mark.parametrize("bad", ["\x00", "a\ud800", float("inf"), float("nan"), ["\x00"], {"\x00": 1},
                                 {"a": [{"b": "\udfff"}]}])
def test_what_postgres_cannot_keep_is_not_storable(bad):
    assert not storable(bad)


def test_ordinary_values_are_storable_however_deep():
    deep = []
    for _ in range(5000):
        deep = [deep]
    assert storable({"a": ["متطوّع \U0001f600", 1.5, 10**400, None, True], "deep": deep})


def test_a_body_nested_too_deep_is_the_sender_s_mistake(client, person):
    client.force_login(person)
    got = client.post("/api/me/onboarding/", "[" * 100_000, content_type="application/json", **EMBED)
    assert got.status_code == 400


@pytest.mark.parametrize("bad", ["\\u0000", "\\ud800"])
def test_every_place_with_no_serializer_field_refuses_it(client, editor, person, bad):
    """Sent as JSON writes them: SQLite would keep some of these, Postgres none."""
    client.force_login(editor)
    certificate = Certificate.objects.create(name="C", slug="c")
    asked = CertificateRequest.objects.create(user=person, certificate=certificate)
    at = f"/api/certificates/requests/{asked.pk}"
    due = timezone.localdate().isoformat()

    def send(method, url, body):
        return getattr(client, method)(url, body, content_type="application/json", **EMBED).status_code

    assert send("post", f"{at}/reject/", f'{{"reason": "a{bad}"}}') == 400
    assert send("post", f"{at}/issue/", f'{{"link": "https://x.example/{bad}"}}') == 400
    assert send("put", "/api/me/layouts/home/", f'{{"layout": {{"a": "{bad}"}}}}') == 400
    assert send("put", "/api/me/layouts/home/", '{"layout": {"a": 1e999}}') == 400
    assert send("post", "/api/tasks/", f'{{"title": "t", "description": "d", "due_on": "{due}", '
                                       f'"certificate": "{bad}"}}') == 400


def test_a_dashboard_name_longer_than_a_file_name_is_not_there(client, started):
    client.force_login(started)
    assert client.get(f"/d/{'a' * 500}/").status_code == 404
