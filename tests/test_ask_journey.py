"""The "Ask a company to help" card, driven the way a person uses it: the editor
writes an ask in the admin, the volunteer reads the card, changes the words, and
posts them.

This is the "look at it as a person would" part of the gate, as a test: it goes
through the real admin form, the real page and the real endpoints."""

import re

import pytest
from django.contrib.auth import get_user_model

from dashboard.models import CompanyAsk, CompanyAskDraft

LIST = "/api/asks/"
ROOT_PAGE = "/"


@pytest.fixture
def editor(db):
    """The staff of this app, who writes the asks.

    A superuser, so the admin's own sign-in takes them in: the admin is where
    the asks are written."""
    from conftest import finished_list
    user = get_user_model().objects.create_superuser(
        username="golda@example.com", email="golda@example.com", password="a-password")
    return finished_list(user)


@pytest.fixture
def volunteer(db):
    """A volunteer, who reads the card and asks in their own words."""
    from conftest import finished_list
    user = get_user_model().objects.create_user(
        username="volunteer@example.com", email="volunteer@example.com",
        password="a-password")
    return finished_list(user)


def write_an_ask_in_the_admin(client, editor, company, quote):
    """The editor writes an ask, through the admin's own form.

    The admin's form posts its fields; the facts are a list of labels, and the
    admin's own widget writes them as JSON."""
    client.force_login(editor)
    page = client.get("/admin/dashboard/companyask/add/")
    assert page.status_code == 200
    token = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', page.text)
    got = client.post("/admin/dashboard/companyask/add/", {
        "csrfmiddlewaretoken": token.group(1) if token else "",
        "company": company,
        "facts": '["Regional operations", "Publicly listed"]',
        "quote": quote,
        "link": "https://example.org/where-the-facts-came-from",
        "active": "on",
        "order": "0",
        "_save": "Save",
    }, follow=True)
    assert "was added successfully" in got.content.decode(), got.content.decode()[:400]
    return CompanyAsk.objects.get()


def test_the_editor_writes_an_ask_in_the_admin(client, editor):
    one = write_an_ask_in_the_admin(
        client, editor, "A company with business in the region",
        "We are asking, politely and publicly, for your help.")
    assert one.company == "A company with business in the region"
    assert one.facts == ["Regional operations", "Publicly listed"]
    assert one.quote == "We are asking, politely and publicly, for your help."
    assert one.active is True


def test_the_asks_are_there_in_the_admin_list(client, editor):
    write_an_ask_in_the_admin(client, editor, "A company", "A quote.")
    page = client.get("/admin/dashboard/companyask/")
    assert page.status_code == 200
    assert "A company" in page.content.decode()


def test_the_card_is_on_the_page_when_there_is_an_ask(client, editor, volunteer):
    write_an_ask_in_the_admin(client, editor, "A company with business in the region",
                              "We are asking, politely and publicly, for your help.")
    client.force_login(volunteer)
    page = client.get(ROOT_PAGE).content.decode()
    assert "<volkit-company-ask" in page
    assert "Ask a company to help" in page
    assert "Companies with business in a region have leverage." in page
    assert "asks.js" in page


def test_the_card_is_not_on_the_page_when_there_is_no_ask(client, volunteer):
    client.force_login(volunteer)
    assert "<volkit-company-ask" not in client.get(ROOT_PAGE).content.decode()


def test_the_card_goes_when_the_ask_is_taken_off_the_board(client, editor, volunteer):
    one = write_an_ask_in_the_admin(client, editor, "A company", "A quote.")
    client.force_login(volunteer)
    assert "<volkit-company-ask" in client.get(ROOT_PAGE).content.decode()
    one.active = False
    one.save()
    assert "<volkit-company-ask" not in client.get(ROOT_PAGE).content.decode()


def test_the_volunteer_reads_the_ask_and_changes_it_in_their_own_words(client, editor,
                                                                       volunteer):
    one = write_an_ask_in_the_admin(client, editor, "A company with business in the region",
                                    "We are asking, politely and publicly, for your help.")
    client.force_login(volunteer)

    # What the card reads when the volunteer arrives.
    got = client.get(LIST).json()
    assert got["asks"][0]["quote"] == one.quote
    assert got["asks"][0]["draft"] == "", "the volunteer already had words"

    # The volunteer writes their own.
    wrote = client.post(LIST + f"{one.id}/draft/", {"text": "My own words, in my own way."},
                        content_type="application/json",
                        headers={"X-Embed": "1", "Origin": "http://testserver"})
    assert wrote.status_code == 200

    # What the card reads after that: their words, and the editor's quote still.
    again = client.get(LIST).json()
    assert again["asks"][0]["draft"] == "My own words, in my own way."
    assert again["asks"][0]["quote"] == one.quote, "the shared quote changed"


def test_the_words_are_the_person_s_own(client, editor, volunteer):
    """Another volunteer reads the editor's quote, and has no words of their own."""
    one = write_an_ask_in_the_admin(client, editor, "A company", "A quote.")
    client.force_login(volunteer)
    client.post(LIST + f"{one.id}/draft/", {"text": "My own words."},
                content_type="application/json",
                headers={"X-Embed": "1", "Origin": "http://testserver"})

    other = get_user_model().objects.create_user(
        username="other@example.com", email="other@example.com")
    client.force_login(other)
    assert client.get(LIST).json()["asks"][0]["draft"] == ""


def test_the_volunteer_lets_the_words_go(client, editor, volunteer):
    one = write_an_ask_in_the_admin(client, editor, "A company", "A quote.")
    client.force_login(volunteer)
    client.post(LIST + f"{one.id}/draft/", {"text": "My own words."},
                content_type="application/json",
                headers={"X-Embed": "1", "Origin": "http://testserver"})
    assert client.delete(LIST + f"{one.id}/draft/",
                         headers={"X-Embed": "1", "Origin": "http://testserver"}).status_code == 204
    assert client.get(LIST).json()["asks"][0]["draft"] == ""
    assert not CompanyAskDraft.objects.exists()


def test_the_session_ends_and_the_card_says_where_to_sign_in(client, editor, volunteer):
    """The volunteer's session ends while they are writing.

    The card answers 401: it must say the session has ended, and it must say
    where to sign in, so the person can save the words they wrote."""
    one = write_an_ask_in_the_admin(client, editor, "A company", "A quote.")
    client.force_login(volunteer)

    # The card reads while the session is good: this is what the person sees.
    got = client.get(LIST).json()
    assert got["login_url"] == "http://testserver/auth/login/"

    # The session ends.
    client.logout()

    # The save is refused, and the card is told so.
    refused = client.post(LIST + f"{one.id}/draft/", {"text": "My own words."},
                          content_type="application/json",
                          headers={"X-Embed": "1", "Origin": "http://testserver"})
    assert refused.status_code == 401

    # Nothing was written, so the person's words are still only theirs.
    assert not CompanyAskDraft.objects.exists()
