"""A page left open longer than the session, in a real browser: every card says that the person is
signed out, not to try again, and what they wrote can be saved once they sign in.

Run it as tests/browser/test_pages.py says."""

from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.contrib.sessions.models import Session
from django.test import Client
from django.utils import timezone

from dashboard.event_steps import create_event_steps
from dashboard.models import CompanyAsk, CompanyAskDraft, Event, ShareablePost, Task

sync_api = pytest.importorskip("playwright.sync_api")
expect = sync_api.expect
pytestmark = [pytest.mark.browser, pytest.mark.django_db(transaction=True)]

SIGNED_OUT = "You are signed out. Sign in in another tab, then try again."


def test_each_card_says_the_person_is_signed_out(open_as):
    Task.objects.create(title="Translate a report", description="d", due_on=timezone.localdate() + timedelta(days=5))
    ShareablePost.objects.create(author="Raise the Voices", summary="s")
    event = Event.objects.create(title="A talk", starts_at=timezone.now() + timedelta(days=2),
                                 url="https://example.org/talk")
    create_event_steps(event)
    page = open_as("e", staff=True)
    Session.objects.all().delete()

    tasks = page.locator("volkit-do-this-next")
    tasks.get_by_role("button", name="Claim this task").first.click()
    expect(tasks.locator(".next-status")).to_have_text(SIGNED_OUT)
    expect(tasks.locator(".next-item").first.locator(".next-note")).to_have_text(SIGNED_OUT)

    page.locator(".events-steps-head").click()
    page.locator(".events-done").first.click()
    expect(page.locator(".events-status")).to_have_text(SIGNED_OUT)

    page.get_by_role("button", name="Edit this event").click()
    page.locator("[data-events-save]").click()
    expect(page.locator("#events-form [data-error=form]")).to_have_text(SIGNED_OUT)
    page.keyboard.press("Escape")

    page.get_by_role("button", name="Edit this post").click()
    page.locator("[data-amplify-save]").click()
    expect(page.locator("#amplify-form [data-error=form]")).to_have_text(SIGNED_OUT)


def test_a_tasks_page_and_the_first_steps_say_it_too(new_page):
    user = get_user_model().objects.create_user("v")
    task = Task.objects.create(title="Translate a report", description="d")
    page = new_page(user)
    page.goto("/onboarding/")
    box = page.locator(".gs-box").first
    expect(box).to_be_visible()
    Session.objects.all().delete()
    box.click()
    expect(page.locator("volkit-getting-started [role=alert]")).to_have_text(SIGNED_OUT)
    expect(box).not_to_be_checked()

    other = new_page(get_user_model().objects.create_user("w"))
    other.goto(f"/tasks/{task.pk}/")
    expect(other.locator("volkit-task-actions button")).to_have_text("Claim this task")
    other.wait_for_load_state("networkidle")
    Session.objects.all().delete()
    other.get_by_role("button", name="Claim this task").click()
    expect(other.locator(".task-status-line")).to_have_text(SIGNED_OUT)


def test_words_written_before_the_session_ended_are_saved_after_signing_in(open_as):
    CompanyAsk.objects.create(company="Acme", facts=["f"], quote="Dear Acme")
    page = open_as("v")
    page.get_by_role("button", name="Edit the draft").click()
    page.locator(".ask-editor textarea").fill("My own words")
    Session.objects.all().delete()
    page.get_by_role("button", name="Save my words").click()
    with page.context.expect_page() as opened:
        page.get_by_role("link", name="Sign in").click()
    opened.value.close()
    # Signed in again, in that other tab: the session is the browser's, not the tab's.
    client = Client()
    client.force_login(get_user_model().objects.get(username="v"))
    page.context.add_cookies([{"name": "volkit_session", "url": page.url,
                               "value": client.cookies["volkit_session"].value}])
    page.get_by_role("button", name="Save my words").click()
    expect(page.locator("volkit-company-ask")).to_contain_text("Your words are saved.")
    assert CompanyAskDraft.objects.get().text == "My own words"
