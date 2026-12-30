"""Another system begins to answer and breaks off: a failed read, never a failed page."""

import http.client
import io
import urllib.error
from unittest import mock

import pytest
from django.core.cache import cache

from conftest import EMBED
from dashboard import linkedtrust, members, net
from dashboard.models import BoardClaim

BROKEN = [http.client.IncompleteRead(b"["), http.client.BadStatusLine("x")]


class CutShort(io.BytesIO):
    """An answer whose body breaks off as it is read."""

    status, headers = 200, {}

    def read(self, *args):
        raise http.client.IncompleteRead(b"[")


@pytest.fixture(params=BROKEN, ids=["cut", "status"])
def broken(request, settings):
    settings.VOLKIT_TASK_BOARD_URL = settings.VOLKIT_CASES_URL = "https://other.example"
    settings.VOLKIT_TASK_BOARD_PROJECT, settings.VOLKIT_TASK_BOARD_TOKEN = "5", "secret"
    settings.VOLKIT_TASK_BOARD_ROLE = "Volunteer"
    with mock.patch("urllib.request.urlopen", side_effect=request.param) as asked, \
            mock.patch.object(net._secret_opener, "open", side_effect=request.param):
        yield asked


def test_the_home_page_and_its_list_stand(client, editor, broken):
    client.force_login(editor)
    for url in ("/", "/api/tasks/", "/api/nav/"):
        assert client.get(url).status_code == 200, url
    # The failure is kept like any other, so the pages after it do not wait again.
    asked = broken.call_count
    client.get("/api/tasks/")
    assert broken.call_count == asked


def test_a_body_that_breaks_off_while_it_is_read(client, editor, settings):
    settings.VOLKIT_TASK_BOARD_URL, settings.VOLKIT_TASK_BOARD_PROJECT = "https://board.example", "5"
    client.force_login(editor)
    with mock.patch("urllib.request.urlopen", side_effect=lambda *a, **k: CutShort()):
        assert client.get("/api/tasks/").status_code == 200


def test_the_cards_say_the_other_system_cannot_be_read(client, editor, broken):
    client.force_login(editor)
    session = client.session
    session["email_verified"] = True
    session.save()
    assert client.get("/api/team/").status_code == 503
    assert client.get("/api/cases/").status_code == 503


def test_nothing_is_awarded_or_written(client, editor, broken):
    client.force_login(editor)
    cache.set("volkit:board:project-id:https://other.example:sudan", 5)
    claim = BoardClaim.objects.create(user=editor, item="board:sudan:task:4", title="t")
    assert client.post(f"/api/board-claims/{claim.pk}/done/", **EMBED).status_code == 503
    claim.refresh_from_db()
    assert claim.done_at is None
    answer = client.post("/api/members/", {"email": "m@example.org"}, **EMBED)
    assert answer.status_code == 503 and "broke off" in answer.json()["error"]


def refused(code):
    return urllib.error.HTTPError("https://other.example", code, "x", {}, CutShort())


def test_a_refusal_whose_words_break_off_is_still_a_refusal():
    assert members._said(refused(409)) == "The task board answered 409."


@pytest.mark.parametrize("error", [*BROKEN, refused(500)], ids=["cut", "status", "refusal"])
def test_linkedtrust_did_not_answer(settings, monkeypatch, error):
    settings.VOLKIT_LINKEDTRUST_CLIENT_ID = settings.VOLKIT_LINKEDTRUST_CLIENT_SECRET = "s"
    monkeypatch.setattr(linkedtrust, "_opener", mock.Mock(open=mock.Mock(side_effect=error)))
    with pytest.raises(linkedtrust.LinkedTrustError):
        linkedtrust.withdraw("4242")
