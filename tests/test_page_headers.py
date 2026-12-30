"""The headers every page carries: where its forms may go, and the browser features it gives up."""

from urllib.parse import urlsplit

import pytest
from django.contrib.auth import get_user_model

ISSUER = "https://signin.example:8443"


@pytest.fixture
def issuer(settings):
    """The sign-in on an address of its own, with a path."""
    settings.OIDC_ISSUER = settings.LINKEDTRUST_URL = ISSUER + "/realm"


def form_action(response):
    rules = dict(rule.strip().split(" ", 1) for rule in response["Content-Security-Policy"].split(";"))
    return rules["form-action"].split()


def test_a_form_goes_to_this_app_or_the_sign_in_and_nowhere_else(client, started, issuer):
    assert form_action(client.get("/auth/login/?error=x")) == ["'self'", ISSUER]
    client.force_login(started)
    for path in ("/", "/nowhere/"):
        assert form_action(client.get(path)) == ["'self'", ISSUER]


def test_a_form_sent_after_the_session_ran_out_ends_where_forms_may_go(client, editor, issuer):
    """The browser checks each redirect of a form against form-action, so every step of
    the way to the sign-in is either here or on the origin the page allowed."""
    client.force_login(editor)
    allowed = form_action(client.get("/people/"))
    client.logout()
    answer = client.post("/people/", {"emails": "a@example.org"}, follow=True)
    left = [url for url, _ in answer.redirect_chain if urlsplit(url).netloc not in ("", "testserver")]
    assert left and all("{0.scheme}://{0.netloc}".format(urlsplit(url)) in allowed for url in left)


def test_pages_give_up_the_features_nobody_uses(client, started):
    client.force_login(started)
    policy = client.get("/")["Permissions-Policy"]
    for name in ("camera", "microphone", "geolocation", "payment", "usb"):
        assert f"{name}=()" in policy
    # The share buttons use these two.
    assert "web-share" not in policy and "clipboard-write" not in policy


def test_the_admin_has_the_permissions_policy_and_no_script_policy(client, db):
    client.force_login(get_user_model().objects.create_superuser("root", "r@example.com", "x"))
    page = client.get("/admin/")
    assert "camera=()" in page["Permissions-Policy"] and "Content-Security-Policy" not in page


def test_an_answer_that_is_not_a_page_has_neither(client, db):
    answer = client.get("/api/nav/")
    assert "Permissions-Policy" not in answer and "Content-Security-Policy" not in answer


def test_the_admin_cannot_be_shown_in_a_frame(client, db):
    """The admin has no script policy, so this header is what keeps it out of another site's frame."""
    assert client.get("/admin/login/")["X-Frame-Options"] == "DENY"
