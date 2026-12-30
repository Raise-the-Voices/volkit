"""Where the keyboard is after a press, and what a press on a row does, in a real browser.

Run it as tests/browser/test_pages.py says."""

from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone

from dashboard.models import Certificate, CompanyAsk, Event, ShareablePost, Task

sync_api = pytest.importorskip("playwright.sync_api")
expect = sync_api.expect
pytestmark = [pytest.mark.browser, pytest.mark.django_db(transaction=True)]


@pytest.fixture
def first_steps(new_page):
    page = new_page(get_user_model().objects.create_user("v"))
    page.goto("/onboarding/")
    expect(page.locator(".gs-box").first).to_be_visible()
    return page


def test_a_press_on_the_rows_free_space_ticks_the_step(first_steps):
    page = first_steps
    row = page.locator(".gs-step").first
    size = row.bounding_box()
    link = row.locator("a").bounding_box()
    # Between the end of the name and the count.
    beside = {"x": (link["x"] + link["width"] - size["x"] + size["width"]) / 2, "y": size["height"] / 2}
    row.click(position=beside)
    expect(row.locator(".gs-box")).to_be_checked()
    expect(page.locator(".gs-count-step").first).to_have_text("1/1")
    row.click(position=beside)
    expect(row.locator(".gs-box")).not_to_be_checked()
    # The box itself is ticked once, not twice, and the name still opens the guide.
    row.locator(".gs-box").click()
    expect(row.locator(".gs-box")).to_be_checked()
    with page.context.expect_page() as opened:
        row.locator("a").click()
    opened.value.close()
    expect(row.locator(".gs-box")).to_be_checked()


def test_the_keyboard_stays_on_the_box_and_ends_on_the_congratulations(first_steps):
    page = first_steps
    boxes = page.locator(".gs-box")
    for at in range(boxes.count()):
        boxes.nth(at).focus()
        page.keyboard.press("Space")
        if at < 3:
            page.wait_for_load_state("networkidle")
            expect(boxes.nth(at)).to_be_focused()
    expect(page.locator(".gs-celebration-title")).to_be_focused()


def test_a_finished_task_opens_its_certificate_and_the_ask_is_said(open_as):
    """The two cards are on one page: the certificate follows the task with no reload."""
    Certificate.objects.all().delete()
    certificate = Certificate.objects.create(slug="helper", name="Helper", tasks_required=1)
    Task.objects.create(title="Translate a report", description="d", certificate=certificate)
    page = open_as("v")
    card = page.locator("volkit-certificates")
    ask = card.get_by_role("button", name="Request certificate")
    expect(card).to_contain_text("Helper")
    expect(ask).to_have_count(0)
    page.get_by_role("button", name="Claim this task").click()
    page.get_by_role("button", name="I finished it").click()
    expect(ask).to_be_visible()
    ask.press("Enter")
    expect(card.locator(".cert-status")).to_be_focused()
    expect(card.get_by_role("status")).to_have_text("You asked for the certificate. The team will issue it.")


def test_the_keyboard_stays_in_the_row_of_a_tasks_page(new_page):
    task = Task.objects.create(title="Translate a report", description="d")
    page = new_page(get_user_model().objects.create_user("v"))
    page.goto(f"/tasks/{task.pk}/")
    for press, then in [("Claim this task", "I finished it"), ("I finished it", "undo done"),
                        ("undo done", "I finished it"), ("Let it go", "Claim this task")]:
        page.get_by_role("button", name=press).press("Enter")
        expect(page.get_by_role("button", name=then)).to_be_focused()
        page.wait_for_load_state("networkidle")
        expect(page.get_by_role("button", name=then)).to_be_focused()


@pytest.mark.parametrize("way", ["Escape", "Skip tour"])
def test_closing_the_tour_gives_the_keyboard_back(open_as, way):
    page = open_as("v")
    button = page.get_by_role("button", name="Take the tour")
    button.press("Enter")
    expect(page.locator(".tour-panel")).to_be_visible()
    if way == "Escape":
        page.keyboard.press("Escape")
    else:
        page.get_by_role("button", name=way).press("Enter")
    expect(page.locator(".tour-panel")).to_have_count(0)
    expect(button).to_be_focused()


FORMS = {
    "task": ("[data-next-add]", "Edit this task", "next"),
    "event": ("[data-events-add]", "Edit this event", "events"),
    "post": ("[data-amplify-add]", "Edit this post", "amplify"),
}


@pytest.mark.parametrize("name", FORMS)
def test_the_keyboard_comes_back_from_an_editors_form(open_as, name):
    Task.objects.create(title="One", description="d", due_on=timezone.localdate() + timedelta(days=5))
    Event.objects.create(title="One", starts_at=timezone.now() + timedelta(days=2))
    ShareablePost.objects.create(author="Raise the Voices", summary="One")
    page = open_as("e", staff=True)
    add, words, part = FORMS[name]
    edit = page.get_by_role("button", name=words)
    edit.press("Enter")
    # "Keep it" goes back to the button that asked.
    delete = page.locator(f"[data-{part}-delete]")
    delete.press("Enter")
    page.locator(f"[data-{part}-delete-no]").press("Enter")
    expect(delete).to_be_focused()
    # A save draws the list again.
    page.locator(f"[data-{part}-save]").press("Enter")
    expect(page.locator(f"#{part}-dialog")).to_be_hidden()
    page.wait_for_load_state("networkidle")
    expect(edit).to_be_focused()


@pytest.mark.parametrize("name", ["event", "post"])
def test_after_a_delete_the_keyboard_is_on_the_button_that_adds_one(open_as, name):
    Event.objects.create(title="One", starts_at=timezone.now() + timedelta(days=2))
    ShareablePost.objects.create(author="Raise the Voices", summary="One")
    page = open_as("e", staff=True)
    add, words, part = FORMS[name]
    page.get_by_role("button", name=words.replace("Edit", "Delete")).press("Enter")
    page.locator(f"[data-{part}-delete-yes]").press("Enter")
    expect(page.locator(add)).to_be_focused()


def test_the_keyboard_comes_back_from_the_draft(open_as):
    CompanyAsk.objects.create(company="Acme", quote="Please help")
    page = open_as("v")
    edit = page.get_by_role("button", name="Edit the draft")
    edit.press("Enter")
    page.get_by_role("button", name="Cancel").press("Enter")
    expect(edit).to_be_focused()
    edit.press("Enter")
    page.locator(".ask-editor textarea").fill("My own words")
    page.get_by_role("button", name="Save my words").press("Enter")
    expect(page.locator(".ask-quote")).to_have_text("My own words")
    expect(edit).to_be_focused()
