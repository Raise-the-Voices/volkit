"""The page coming in on a slow line: what stands on it does not move when the rest arrives."""

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone

from conftest import finished_list
from dashboard.models import OnboardingState

sync_api = pytest.importorskip("playwright.sync_api")
expect = sync_api.expect
pytestmark = [pytest.mark.browser, pytest.mark.django_db(transaction=True)]

PLACES = """() => ['.dash-boot', '.dash-data'].map(name => {
  const box = document.querySelector(name).getBoundingClientRect();
  return [name, Math.round(box.x), Math.round(box.y)]; })"""


@pytest.mark.parametrize("width, touch", [(390, True), (390, False), (740, True), (1280, False)])
def test_the_heading_row_holds_the_room_of_the_controls_to_come(new_page, width, touch):
    """The grid's controls and the tour's button are made by scripts that a phone waits for."""
    user = finished_list(get_user_model().objects.create_user("v"))
    OnboardingState.objects.filter(user=user).update(tour_seen_at=timezone.now())
    page = new_page(user, width=width, touch=touch)
    held = []
    for script in ("**/embed/grid/element.js", "**/tour.js"):
        page.route(script, held.append)
    page.goto("/", wait_until="commit")
    expect(page.locator(".dash-boot")).to_have_css("position", "absolute")  # the styles are read
    page.evaluate("document.fonts.ready.then(() => true)")
    before = page.evaluate(PLACES)
    page.wait_for_timeout(300)
    assert len(held) == 2, "a script was not held, so nothing was tested"
    for route in held:
        route.continue_()
    page.wait_for_selector("dashboard-grid[data-state=ready]")
    page.wait_for_selector(".tour-open")
    assert page.evaluate(PLACES) == before
