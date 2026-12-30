"""Back after leaving a page. The browser keeps the last pages whole and shows them again
without asking the server, so a page checks who is signed in before it shows."""

import os
import threading

import pytest
from django.contrib.auth import get_user_model

from dashboard import auth

pytestmark = pytest.mark.browser
sync_api = pytest.importorskip("playwright.sync_api")
expect = sync_api.expect

# Set by the test in the page itself: a page that was read again does not have it.
KEPT = "document.documentElement.dataset.kept = 'yes'; document.querySelector('textarea').value = 'typed'"


@pytest.fixture
def keeps_pages(browser):
    """Playwright switches the browser's kept pages off. This browser has them on, like a person's."""
    path = os.environ.get("VOLKIT_BROWSER_PATH")
    # The full browser in its new headless mode: the lighter headless shell refuses to keep pages
    # (BackForwardCacheDisabledForDelegate), flag or no flag.
    kept = browser.browser_type.launch(
        executable_path=path, channel=None if path else "chromium",
        ignore_default_args=["--disable-back-forward-cache"], args=[
            "--enable-features=BackForwardCache",
            # Signed out, a page may go on to the sign-in provider: this browser reaches this machine only.
            "--no-proxy-server", "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE localhost"])
    yield kept
    kept.close()


@pytest.fixture
def people_page(keeps_pages, live_server, client):
    """An editor's page, with a word typed in it, then left for another page."""
    boss = get_user_model().objects.create_user("boss@example.com", "boss@example.com", is_staff=True)
    client.force_login(boss)
    context = keeps_pages.new_context(base_url=live_server.url)
    context.add_cookies([{"name": "volkit_session", "url": live_server.url,
                          "value": client.cookies["volkit_session"].value}])
    page = context.new_page()
    page.goto("/people/")
    page.wait_for_load_state("networkidle")
    # Not the box: the browser does not always keep a page with the keyboard in a text box.
    page.locator(".people-back").focus()
    page.evaluate(KEPT)
    page.goto("/nowhere/")
    page.wait_for_load_state("networkidle")
    yield page
    context.close()


def test_back_after_the_sign_out_shows_nothing_of_the_page(people_page, monkeypatch):
    page = people_page
    page.locator("site-nav .bn-me").click()
    page.get_by_role("button", name="Sign out").click()
    expect(page.get_by_text("sign out there too")).to_be_visible()
    # Held at the server: Playwright does not see what a kept page asks for as it comes back.
    answer, asked, real = threading.Event(), threading.Event(), auth.ViewerView.get

    def held(self, request):
        asked.set()
        answer.wait(4)
        return real(self, request)

    monkeypatch.setattr(auth.ViewerView, "get", held)
    page.evaluate("history.go(-2)")
    expect(page.locator("html[data-kept]")).to_have_count(1)
    # The server has not answered yet, and nothing is shown meanwhile.
    assert asked.wait(4)
    expect(page.locator("textarea")).to_be_hidden()
    answer.set()
    expect(page.get_by_role("link", name="Continue with LinkedTrust")).to_be_visible()
    assert "next=" in page.url and page.locator("textarea").count() == 0


def test_nothing_of_the_dashboard_shows_while_the_page_is_held(open_as):
    """Six seconds after it opened, the dashboard's own animation holds its parts visible."""
    page = open_as("v")
    shown = """() => [...document.querySelectorAll('body *')].filter((el) =>
      el.checkVisibility({ visibilityProperty: true, opacityProperty: true })).length"""
    page.wait_for_function("() => document.querySelector('dashboard-grid').getAnimations()"
                           ".some((a) => a.animationName === 'dash-unmask' && a.playState === 'finished')", timeout=15000)
    assert page.evaluate(shown) > 0
    page.evaluate("document.documentElement.dataset.held = ''")
    assert page.evaluate(shown) == 0
    page.evaluate("delete document.documentElement.dataset.held")
    assert page.evaluate(shown) > 0


def test_back_for_the_same_person_shows_the_page_as_they_left_it(people_page):
    page = people_page
    # page.go_back() waits for a load that a kept page never has.
    page.evaluate("history.back()")
    expect(page.locator("html[data-kept]")).to_have_count(1)
    expect(page.locator("textarea")).to_be_visible()
    expect(page.locator("textarea")).to_have_value("typed")
    expect(page.locator(".people-back")).to_be_focused()
