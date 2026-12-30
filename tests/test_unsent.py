"""A form sent after the session ended: the sign-in comes first, and the page the person comes
back to says that what they sent was not received. Nothing of what they typed is kept."""

import pytest

LINE = "Your session had ended, so what you sent was not received."
SENT = {"/me/data/": {"action": "request", "confirm": "on"}, "/people/": {"emails": "new@example.org"}}


@pytest.mark.parametrize("page", SENT)
def test_the_page_says_so_once_the_person_is_back(client, editor, page):
    got = client.post(page, SENT[page])
    assert got.status_code == 302 and got["Location"] == f"/auth/login/?next={page}%3Funsent%3D1"
    assert "new@example.org" not in str(dict(client.session))
    client.force_login(editor)
    assert client.get(f"{page}?unsent=1").content.decode().count(LINE) == 1


@pytest.mark.parametrize("page", SENT)
def test_it_is_not_said_otherwise(client, editor, page):
    assert "unsent" not in client.get(page)["Location"]
    client.force_login(editor)
    assert LINE not in client.get(page).content.decode()


def test_it_is_gone_when_the_form_is_sent_again(client, editor):
    """The form posts to the address it is on, so the mark is still in it."""
    client.force_login(editor)
    assert LINE not in client.post("/people/?unsent=1", {"emails": "not an address"}).content.decode()
