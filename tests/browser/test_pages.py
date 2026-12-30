"""The dashboard in a real browser: what the DOM shim cannot say.

Run with `pytest -m browser` after `pip install -r requirements-dev.txt` and
`playwright install chromium`. VOLKIT_BROWSER_PATH names a Chromium already installed.

The live server's threads share one connection on in-memory SQLite, and two requests at once break
it, so these tests need Postgres: set DATABASE_URL."""

from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.contrib.sessions.models import Session
from django.test import Client
from django.utils import timezone

from conftest import finished_list
from dashboard.models import (Certificate, CertificateRequest, CompanyAsk, DashLayout, ShareablePost, Task, TaskClaim,
                              VolunteerMilestone)

sync_api = pytest.importorskip("playwright.sync_api")
expect = sync_api.expect
pytestmark = [pytest.mark.browser, pytest.mark.django_db(transaction=True)]


@pytest.mark.parametrize("width", [1280, 390])
def test_the_dashboard_opens_without_a_sideways_scroll(open_as, width):
    Task.objects.create(title="Translate a report", description="d")
    page = open_as("v", width=width)
    expect(page.get_by_text("Translate a report")).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")


def test_an_editor_adds_a_task_and_a_volunteer_finishes_it(open_as):
    editor = open_as("e", staff=True)
    editor.locator("[data-next-add]").click()
    editor.locator("#next-field-title").fill("Check the sources")
    editor.locator("#next-field-description").fill("Read and note them.")
    editor.locator("#next-field-due").fill((timezone.localdate() + timedelta(days=3)).isoformat())
    editor.locator("[data-next-save]").dblclick()
    expect(editor.locator("volkit-do-this-next").get_by_text("Check the sources")).to_be_visible()
    assert Task.objects.count() == 1

    volunteer = open_as("v")
    volunteer.get_by_role("button", name="Claim this task").click()
    volunteer.get_by_role("button", name="I finished it").click()
    expect(volunteer.locator("volkit-do-this-next")).to_contain_text("The task is done.")
    assert Task.objects.get().claims.get().completed_at


def test_the_draft_opens_on_the_ask_that_was_pressed(open_as):
    for order, company in enumerate(("Acme", "Globex")):
        CompanyAsk.objects.create(company=company, facts=["f"], quote=f"Dear {company}", order=order)
    page = open_as("v")
    second = page.locator(".ask-item").nth(1)
    second.get_by_role("button", name="Edit the draft").click()
    expect(second.locator(".ask-editor textarea")).to_have_value("Dear Globex")
    expect(page.locator(".ask-item").first.locator(".ask-editor")).to_have_count(0)


def test_a_save_that_lost_the_network_says_so_and_the_next_press_saves(open_as):
    lost = []

    def lose_the_first(route):
        if lost:
            return route.continue_()
        lost.append(route.request.url)
        return route.abort()

    page = open_as("e", staff=True, before=lambda page: page.route("**/next/schema.mjs*", lose_the_first))
    page.locator("[data-next-add]").click()
    page.locator("#next-field-title").fill("Check the sources")
    page.locator("#next-field-description").fill("Read and note them.")
    page.locator("#next-field-due").fill((timezone.localdate() + timedelta(days=3)).isoformat())
    page.locator("[data-next-save]").click()
    expect(page.locator("#next-form [data-error='form']")).to_be_visible()
    expect(page.locator("#next-form [data-error='form']")).to_contain_text("The task was not saved.")
    expect(page.locator("#next-field-title")).to_have_value("Check the sources")
    page.locator("[data-next-save]").click()
    expect(page.locator("volkit-do-this-next").get_by_text("Check the sources")).to_be_visible()
    assert Task.objects.count() == 1


def test_tasks_that_cannot_load_say_so(open_as):
    Task.objects.create(title="t", description="d")
    page = open_as("v", before=lambda page: page.route("**/api/tasks/", lambda route: route.abort()))
    expect(page.locator("volkit-do-this-next")).to_contain_text("The tasks could not be loaded.")
    expect(page.locator("volkit-do-this-next[aria-busy='true']")).to_have_count(0)


@pytest.mark.claim_limits
def test_a_second_task_in_a_day_says_why_not(open_as):
    for title in ("First", "Second"):
        Task.objects.create(title=title, description="d")
    page = open_as("v")
    # The limit is said before anyone meets it.
    expect(page.locator("volkit-do-this-next .next-limit")).to_have_text("You can take 1 task a day.")
    page.get_by_role("button", name="Read more (1 more)").first.click()
    claim = page.get_by_role("button", name="Claim this task")
    claim.first.click()
    # The other task cannot be taken today: its button is closed and its own row says why.
    expect(claim).to_have_count(1)
    expect(claim).to_be_disabled()
    expect(page.locator("volkit-do-this-next .next-item").filter(has=claim)).to_contain_text("Come back tomorrow.")


def test_one_at_a_time_names_each_card(open_as, settings, monkeypatch):
    settings.VOLKIT_CASES_URL = "https://cases.example"
    case = {"id": 1, "display_name": "A case", "status_label": "Open", "href": "",
            "days_since_last_report": 40}
    monkeypatch.setattr("dashboard.cases.stale_cases", lambda: [case])
    page = open_as("e", staff=True)
    page.get_by_role("button", name="One at a time").click()
    tabs = page.get_by_role("tab")
    expect(tabs.filter(has_text="Posts you can share")).to_have_count(1)
    expect(tabs.filter(has_text="Cases that need a voice")).to_have_count(1)
    ids = set(page.locator("[data-card]").evaluate_all("nodes => nodes.map(n => n.dataset.card)"))
    titles = tabs.all_inner_texts()
    assert not ids.intersection(titles)
    assert "Add a post" not in titles


def test_taking_a_task_off_the_board_is_asked_about(open_as):
    volunteer = finished_list(get_user_model().objects.create_user("w"))
    task = Task.objects.create(title="Old work", description="d")
    TaskClaim.objects.create(task=task, user=volunteer, completed_at=timezone.now(), points=1)
    page = open_as("e", staff=True)
    page.goto(page.url.rstrip("/") + "/tasks/completions/")
    page.once("dialog", lambda dialog: dialog.dismiss())
    page.get_by_role("button", name="Take this task off the board").click()
    assert Task.objects.get().active
    page.once("dialog", lambda dialog: dialog.accept())
    page.get_by_role("button", name="Take this task off the board").click()
    expect(page.get_by_text("Off the board", exact=True)).to_be_visible()


def test_escape_closes_the_menus(open_as):
    page = open_as("v")
    account = page.locator("site-nav .bn-me")
    account.click()
    page.keyboard.press("Escape")
    expect(page.locator("site-nav .bn-menu")).to_be_hidden()
    expect(account).to_be_focused()
    page.locator("[data-card='certificates'] .bg-hide").click(force=True)
    add = page.get_by_role("button", name="Add a card")
    add.click()
    page.keyboard.press("Escape")
    expect(page.locator(".bg-add ul")).to_be_hidden()
    expect(add).to_be_focused()


def test_hiding_a_card_is_said_and_can_be_undone(open_as):
    page = open_as("v")
    card = page.locator("[data-card='certificates']")
    hide = card.locator(".bg-hide")
    said = page.locator("dashboard-grid .bg-notice")
    expect(said).to_have_attribute("role", "status")
    expect(said).to_be_empty()
    hide.focus()
    page.keyboard.press("Enter")
    expect(card).to_be_hidden()
    expect(said).to_contain_text("is hidden.")
    expect(said).to_contain_text("Add a card")
    undo = said.get_by_role("button", name="Undo")
    expect(undo).to_be_focused()
    undo.click()
    expect(card).to_be_visible()
    expect(said).to_be_empty()
    expect(hide).to_be_focused()
    expect(page.get_by_role("button", name="Add a card")).to_be_hidden()


def test_a_card_added_back_on_a_phone_is_still_there_after_a_reload(open_as):
    def hidden(page):
        """Hidden before, on a wide screen: a phone has no control to hide with."""
        DashLayout.objects.create(user=get_user_model().objects.get(username="v"), dashboard="home",
                                  layout={"items": {}, "hidden": ["certificates"], "view": "grid"})

    page = open_as("v", width=390, before=hidden)
    card = page.locator("[data-card='certificates']")
    expect(card).to_be_hidden()
    page.get_by_role("button", name="Add a card").click()
    with page.expect_response(lambda r: "/api/me/layouts/" in r.url and r.request.method == "PUT", timeout=5000):
        page.get_by_role("button", name="Your certificates").click()
    page.reload()
    expect(card).to_be_visible()


def test_resetting_the_arrangement_is_asked_about(open_as):
    page = open_as("v")
    card = page.locator("[data-card='certificates']")
    with page.expect_response(lambda r: r.request.method == "PUT" and "/layouts/" in r.url):
        card.locator(".bg-hide").click(force=True)
    expect(card).to_be_hidden()
    reset = page.get_by_role("button", name="Reset layout")
    page.once("dialog", lambda dialog: dialog.dismiss())
    reset.click()
    expect(card).to_be_hidden()
    page.once("dialog", lambda dialog: dialog.accept())
    with page.expect_response(lambda r: r.request.method == "DELETE" and "/layouts/" in r.url):
        reset.click()
    expect(card).to_be_visible()


def test_the_arrows_move_between_the_tabs(open_as):
    page = open_as("v")
    page.get_by_role("button", name="One at a time").click()
    tabs = page.get_by_role("tab")
    tabs.first.focus()
    page.keyboard.press("ArrowRight")
    expect(tabs.nth(1)).to_be_focused()
    expect(tabs.nth(1)).to_have_attribute("aria-selected", "true")
    page.keyboard.press("ArrowLeft")
    page.keyboard.press("ArrowLeft")
    expect(tabs.last).to_be_focused()


AFTER_ITS_NEIGHBOUR = """() => {
  const left = id => document.querySelector(`[data-card='${id}']`).getBoundingClientRect().x;
  return left('do-this-next') > left('certificates');
}"""


def test_a_card_moves_with_the_arrow_keys(open_as):
    Task.objects.create(title="t", description="d")
    page = open_as("v")
    card = page.locator("[data-card='do-this-next']")
    beside = page.locator("[data-card='certificates']")
    assert card.bounding_box()["x"] < beside.bounding_box()["x"]
    move = card.locator(".bg-move")
    move.focus()
    with page.expect_response(lambda r: r.request.method == "PUT" and "/layouts/" in r.url):
        page.keyboard.press("ArrowRight")
    expect(move).to_be_focused()
    page.wait_for_function(AFTER_ITS_NEIGHBOUR)  # the cards glide to their places
    page.reload()
    expect(page.locator("dashboard-grid")).to_have_attribute("data-state", "ready")
    page.wait_for_function(AFTER_ITS_NEIGHBOUR)  # the cards glide to their places


def test_a_touch_screen_shows_the_hide_control(open_as):
    page = open_as("v", touch=True)
    hide = page.locator("[data-card='certificates'] .bg-hide")
    expect(hide).to_have_css("opacity", "1")


def height(locator):
    """How tall it is on the page. The browser counts in fractions, and 36 can come back as 35.99998."""
    return round(locator.bounding_box()["height"], 1)


def test_quiet_controls_are_a_taps_height_on_touch(open_as):
    Task.objects.create(title="t", description="d")
    page = open_as("v", width=390, touch=True)
    link = page.locator("volkit-do-this-next a.next-alt").first
    expect(link).to_be_visible()
    assert height(link) >= 36
    assert height(page.get_by_role("button", name="One at a time")) >= 36


def test_copying_a_link_is_said_in_a_status(open_as):
    ShareablePost.objects.create(author="Raise the Voices", summary="A fact", facts=[])
    page = open_as("v")
    page.context.grant_permissions(["clipboard-read", "clipboard-write"])
    said = page.locator("volkit-share .amp-copied")
    expect(said).to_have_attribute("role", "status")
    page.get_by_role("button", name="Copy link").click()
    expect(said).to_have_text("Copied ✓")


def test_a_shared_post_is_not_waiting_any_more(open_as):
    for summary in ("A fact", "Another"):
        ShareablePost.objects.create(author="Raise the Voices", summary=summary)
    page = open_as("v")
    page.context.grant_permissions(["clipboard-read", "clipboard-write"])
    count = page.locator(".amplify-count")
    expect(count).to_have_text("2 waiting")
    copy = page.get_by_role("button", name="Copy link")
    copy.first.click()
    expect(count).to_have_text("1 waiting")
    copy.last.click()
    expect(count).to_have_count(0)


def test_the_keyboard_stays_on_the_row_after_an_action(open_as):
    Task.objects.create(title="Keep me", description="d")
    page = open_as("v")
    row = page.locator("volkit-do-this-next .next-item")
    row.get_by_role("button", name="Claim this task").press("Enter")
    expect(row.get_by_role("button", name="Let it go")).to_be_focused()
    row.get_by_role("button", name="I finished it").press("Enter")
    expect(row.get_by_role("button", name="undo done")).to_be_focused()


def test_a_failed_sign_out_says_so(open_as):
    page = open_as("v", before=lambda page: page.route("**/api/logout/", lambda route: route.abort()))
    page.locator("site-nav .bn-me").click()
    page.get_by_role("button", name="Sign out").click()
    expect(page.get_by_role("alert").filter(has_text="Sign out did not work")).to_be_visible()


@pytest.mark.parametrize("width", [1440, 768, 390])
def test_the_cards_line_up_with_the_page(open_as, width):
    page = open_as("v", width=width)
    box = page.evaluate("""() => {
      const at = (q) => document.querySelector(q).getBoundingClientRect();
      const cards = [...document.querySelectorAll('dashboard-grid [data-card]')]
        .filter((c) => c.offsetParent).map((c) => c.getBoundingClientRect());
      return { right: Math.max(...cards.map((c) => c.right)), left: Math.min(...cards.map((c) => c.left)),
               top: Math.min(...cards.map((c) => c.top)), side: at('.dash-side').top,
               head: at('.dash-head').right, start: at('dashboard-grid').left };
    }""")
    assert abs(box["right"] - box["head"]) < 1 and abs(box["left"] - box["start"]) < 1
    if width > 1100:
        assert abs(box["top"] - box["side"]) < 20  # the cards are still rising into place


@pytest.mark.parametrize("width", [1101, 1280, 1400, 1440])
def test_the_bar_does_not_push_the_page_sideways(open_as, width):
    """Between a tablet and a wide screen the places, the team and the month did not fit in one row."""
    page = open_as("v", width=width)
    expect(page.locator("site-nav .bn-me")).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth") <= width


STAFF_LINKS = [("Volunteer numbers", "Volunteer numbers"), ("Finished tasks", "What has been done"),
               ("Certificate requests", "Requests"), ("Add people", "Add people"),
               ("Account deletions", "Account deletions")]


@pytest.mark.parametrize("width", [1280, 390])
def test_every_staff_page_is_reached_by_clicking_and_none_scrolls_sideways(open_as, width):
    page = open_as("boss", width=width, superuser=True)
    home = page.url
    for label, heading in STAFF_LINKS:
        page.goto(home)
        if label == "Account deletions":
            # The strip shows it only while a request waits, so it is reached from the account menu.
            page.locator("site-nav .bn-me").click()
            page.locator("site-nav .bn-menu").get_by_role("link", name=label).click()
        else:
            page.locator("aside.admin-strip").get_by_role("link", name=label).first.click()
        expect(page.get_by_role("heading", level=1, name=heading)).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), label
        # From here, every other staff page is one click, and so is the way back.
        nav = page.get_by_role("navigation", name="Staff pages")
        expect(nav.locator("a")).to_have_count(5)
        expect(nav.locator("[aria-current=page]")).to_have_text(label)
        page.get_by_role("link", name="Back to the dashboard").click()
        expect(page.locator("dashboard-grid")).to_have_attribute("data-state", "ready")


@pytest.mark.parametrize("width", [1280, 390])
def test_a_number_opens_the_people_behind_it(open_as, width):
    ago = timezone.now() - timedelta(days=60)
    user = get_user_model().objects.create_user(
        "quiet", f"{'a-long-address-' * 5}@example.com", first_name="Quiet", last_name="Volunteer")
    get_user_model().objects.filter(pk=user.pk).update(last_login=ago)
    VolunteerMilestone.objects.create(user=user, first_signed_in_at=ago, first_claimed_at=ago)
    page = open_as("ed", staff=True, width=width)
    page.locator("aside.admin-strip").get_by_role("link", name="Volunteer numbers").click()
    people = page.locator("#people")
    expect(people.get_by_text("Nobody needs a follow-up here right now.")).to_be_visible()
    page.get_by_role("link", name="Took a first task: 1. Show the people").click()
    expect(people.get_by_role("heading", name="Took a first task")).to_be_in_viewport()
    expect(people.get_by_text("Quiet Volunteer")).to_be_visible()
    people.get_by_role("link", name="Stopped (1)").click()
    expect(people.get_by_role("heading", name="Stopped")).to_be_in_viewport()
    expect(people.get_by_text("Quiet Volunteer")).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")


@pytest.mark.parametrize("width", [1280, 390])
def test_a_new_person_sees_the_first_cards_and_then_all_of_them_on_a_press(open_as, width):
    def new(page):
        VolunteerMilestone.objects.create(
            user=get_user_model().objects.get(username="v"), first_signed_in_at=timezone.now())

    page = open_as("v", width=width, before=new)
    cards = page.locator(".card[data-card]")
    expect(cards).to_have_count(4)
    more = page.get_by_role("button", name="Show the other cards now")
    # The line stands under the last card, inside the page.
    last = page.locator("[data-card='cases']").bounding_box()
    assert more.bounding_box()["y"] >= last["y"] + last["height"]
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    more.click()
    expect(page.locator("dashboard-grid")).to_have_attribute("data-state", "ready")
    expect(page.locator("[data-card='events']")).to_have_count(1)
    expect(more).to_have_count(0)


def test_what_a_new_person_moves_fits_the_whole_page_later(open_as):
    """"Cases" is wide only until its neighbour comes, and the width is not saved as theirs."""
    def new(page):
        VolunteerMilestone.objects.create(
            user=get_user_model().objects.get(username="v"), first_signed_in_at=timezone.now())

    page = open_as("v", before=new)
    with page.expect_response(lambda r: "/api/me/layouts/" in r.url and r.request.method == "PUT"):
        page.locator("[data-card='do-this-next'] .bg-move").press("ArrowRight")
    page.get_by_role("button", name="Show the other cards now").click()
    expect(page.locator("dashboard-grid")).to_have_attribute("data-state", "ready")
    expect(page.locator("[data-card='team']")).to_be_visible()
    cases, team = (page.locator(f"[data-card='{name}']").bounding_box() for name in ("cases", "team"))
    assert team["x"] >= cases["x"] + cases["width"]
    assert abs(team["y"] - cases["y"]) < 60, (cases, team)


def test_a_step_shows_where_to_press_and_keeps_its_plant(new_page):
    user = get_user_model().objects.create_user("n")
    page = new_page(user)
    page.goto("/onboarding/")
    box = page.locator(".gs-box").first
    ring = "el => { const s = getComputedStyle(el, '::before'); return [parseFloat(s.width), s.borderTopStyle]; }"
    width, line = box.evaluate(ring)
    assert width >= 16 and line == "solid"
    # The row under the pointer takes a ground of its own, and the plant is drawn over it.
    page.locator(".gs-step").first.hover()
    over = """el => { const r = el.getBoundingClientRect(); el.closest('.gs-tree').style.pointerEvents = 'auto';
      const top = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
      el.closest('.gs-tree').style.pointerEvents = ''; return !!top.closest('.gs-tree'); }"""
    leaf = page.locator(".gs-tree-leaf").first
    assert leaf.evaluate(over)
    # A press on the plant ticks, as a press on the ring does.
    spot = leaf.bounding_box()
    page.mouse.click(spot["x"] + spot["width"] / 2, spot["y"] + spot["height"] / 2)
    expect(box).to_be_checked()
    assert box.evaluate("el => getComputedStyle(el, '::after').transform") != "none"
    assert leaf.evaluate(over)


def test_a_reject_waits_for_the_person_to_sign_in_again(open_as, live_server):
    volunteer = get_user_model().objects.create_user("v", first_name="Ann")
    certificate = Certificate.objects.create(name="Writer", slug="writer", tasks_required=1)
    ask = CertificateRequest.objects.create(user=volunteer, certificate=certificate)
    page = open_as("e", staff=True)
    page.goto("/certificates/requests/")
    page.locator('input[name="reason"]').fill("Add the link to the article.")
    Session.objects.all().delete()
    page.locator('input[name="reason"]').press("Enter")
    expect(page.locator(".creq-error")).to_have_text("You are signed out. Sign in in another tab, then try again.")
    # The sign-in in the other tab gives the browser a new session and a new CSRF token.
    client = Client()
    client.force_login(get_user_model().objects.get(username="e"))
    page.context.add_cookies([{"name": "volkit_session", "url": live_server.url,
                               "value": client.cookies["volkit_session"].value},
                              {"name": "volkit_csrftoken", "url": live_server.url, "value": "a" * 32}])
    page.locator('input[name="reason"]').press("Enter")
    expect(page.get_by_role("heading", name="Rejected")).to_be_visible()
    ask.refresh_from_db()
    assert ask.reject_reason == "Add the link to the article."


def test_a_card_moved_by_a_key_says_what_it_did(open_as):
    page = open_as("v")
    said = page.locator("dashboard-grid .bg-notice")
    move = page.locator("[data-card='do-this-next'] .bg-move")
    move.focus()
    page.keyboard.press("ArrowLeft")
    expect(said).to_have_text("There is no card that way.")
    page.keyboard.press("ArrowRight")
    expect(said).to_have_text("“Do this next” moved right, past “Your certificates”.")
    expect(move).to_be_focused()
    page.keyboard.press("Enter")
    expect(said).to_have_text("Press an arrow key to move this card.")


def test_a_card_s_heading_is_its_name_alone(open_as):
    page = open_as("v")
    expect(page.get_by_role("heading", name="Your certificates", exact=True)).to_be_visible()
    inside = page.locator("dashboard-grid").evaluate("""grid => [...grid.querySelectorAll('h2, h3')]
      .filter(h => h.querySelector('.bg-hide, .bg-move')).map(h => h.id)""")
    assert inside == []
    # Beside it, each card still has both.
    assert page.locator("[data-card='certificates'] :is(.bg-hide, .bg-move)").count() == 2


def test_a_printed_page_holds_every_card(open_as):
    page = open_as("v")
    # The cards further down wait until the person scrolls to them; on paper nobody does.
    waiting = page.locator(".grid-stack-item[data-enter='wait'] > .grid-stack-item-content")
    assert waiting.count()
    page.emulate_media(media="print")
    assert set(waiting.evaluate_all("all => all.map(el => getComputedStyle(el).opacity)")) == {"1"}
