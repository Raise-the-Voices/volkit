"""Who is signed in now, for a page the browser kept: dashboard/static/session.js asks."""

import re


def test_it_says_the_account_and_nothing_else(client, person):
    got = client.get("/api/me/viewer/")
    assert got.json() == {"viewer": None} and got["Cache-Control"] == "no-store"
    client.force_login(person)
    assert client.get("/api/me/viewer/").json() == {"viewer": person.pk}


def test_every_page_of_somebody_signed_in_is_checked(client, person):
    for path in ("/me/data/", "/nowhere/"):
        assert "session.js" not in client.get(path, follow=path == "/nowhere/").content.decode()
    client.force_login(person)
    for path in ("/me/data/", "/nowhere/"):
        html = client.get(path).content.decode()
        assert re.search(rf'<script src="[^"]*session[^"]*\.js" data-viewer="{person.pk}" defer>', html)
