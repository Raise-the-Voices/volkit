"""The grid on a phone: one column in the page's own flow, which measures no card, and
the same arrangement as ever when the window is wide."""

import pytest

from dashboard.models import CompanyAsk, DashLayout, ShareablePost, Task

sync_api = pytest.importorskip("playwright.sync_api")
expect = sync_api.expect
pytestmark = [pytest.mark.browser, pytest.mark.django_db(transaction=True)]

# Counts how often GridStack measures a card, from the moment its script runs.
COUNT = """
window.measured = 0;
let held;
Object.defineProperty(window, 'GridStack', { configurable: true, get: () => held, set(value) {
  const real = value.prototype.resizeToContent;
  value.prototype.resizeToContent = function (...args) { window.measured += 1; return real.apply(this, args); };
  held = value;
} });
"""
# The card's place on the grid: the card itself stands lower until it is scrolled to.
BOXES = """() => Object.fromEntries([...document.querySelectorAll('dashboard-grid [data-card]')]
  .filter(card => card.getClientRects().length)
  .map(card => { const b = card.closest('.grid-stack-item').getBoundingClientRect();
                 return [card.dataset.card, [b.x, b.y + scrollY, b.width, b.height].map(Math.round)]; }))"""


@pytest.fixture
def cards_of_many_heights(db):
    for n in range(4):
        Task.objects.create(title=f"Task {n}", description="Words. " * 60)
    ShareablePost.objects.create(author="The team", summary="A petition. " * 10, facts=["Sudan"] * 4)
    CompanyAsk.objects.create(company="Acme", facts=["f"], quote="Dear Acme")


def settled(page):
    """The boxes of the cards once they stand still."""
    before = None
    for _ in range(40):
        page.wait_for_timeout(150)
        now = page.evaluate(BOXES)
        if now == before:
            return now
        before = now
    raise AssertionError("the cards never stood still")


def test_a_phone_measures_no_card(open_as, cards_of_many_heights):
    page = open_as("v", width=390, before=lambda page: page.add_init_script(COUNT))
    settled(page)
    assert page.evaluate("GridStack.prototype.resizeToContent.length") == 0  # the counter is in place
    assert page.evaluate("window.measured") == 0


def test_a_window_made_wide_lays_the_cards_out_as_a_wide_page_does(open_as, cards_of_many_heights):
    page = open_as("v")
    wide = settled(page)
    page.set_viewport_size({"width": 390, "height": 900})
    narrow = settled(page)
    assert len({box[0] for box in narrow.values()}) == 1
    page.set_viewport_size({"width": 1280, "height": 900})
    assert settled(page) == wide
    page.set_viewport_size({"width": 390, "height": 900})
    page.reload()
    expect(page.locator("dashboard-grid")).to_have_attribute("data-state", "ready")
    assert settled(page) == narrow
    page.set_viewport_size({"width": 1280, "height": 900})
    assert settled(page) == wide


def test_a_choice_made_on_a_phone_moves_no_card(open_as, cards_of_many_heights):
    page = open_as("v")
    card = page.locator("[data-card='do-this-next']")
    card.locator(".bg-move").focus()
    with page.expect_response(lambda r: r.request.method == "PUT" and "/layouts/" in r.url):
        page.keyboard.press("ArrowRight")
    placed = DashLayout.objects.get().layout["items"]
    page.set_viewport_size({"width": 390, "height": 900})
    settled(page)
    with page.expect_response(lambda r: r.request.method == "PUT" and "/layouts/" in r.url):
        page.get_by_role("button", name="One at a time").click()
    saved = DashLayout.objects.get().layout
    assert saved["view"] == "one"
    assert saved["items"] == placed
