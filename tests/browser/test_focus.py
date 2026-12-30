"""Where the keyboard is after a press, and what a press on a row does, in a real browser.

Run it as tests/browser/test_pages.py says."""

import pytest
from django.contrib.auth import get_user_model

from dashboard.models import Certificate, Task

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
