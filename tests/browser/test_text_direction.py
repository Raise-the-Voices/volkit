"""What people write, on the page: a title pasted with no space in it, and a text in Arabic.
Run like the rest of tests/browser (see test_pages.py)."""

from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone

from dashboard.models import CompanyAsk, Event, ShareablePost, Task, TaskClaim, VolunteerMilestone
from test_cases_api import upstream

sync_api = pytest.importorskip("playwright.sync_api")
expect = sync_api.expect
pytestmark = [pytest.mark.browser, pytest.mark.django_db(transaction=True)]

LONG = "Averylongtitle" * 6
# Short, so it stays on one line at phone width.
ARABIC = "شهادات (Zamzam) 2024!"

# Where the last letter of an element stands from its first, across the page. An Arabic line that is
# read from the right ends to the left of where it starts; read as English its "!" lands on the right.
ENDS = """el => {
  const nodes = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
  const node = nodes.nextNode();
  const at = (i) => { const r = document.createRange(); r.setStart(node, i); r.setEnd(node, i + 1);
    return r.getBoundingClientRect(); };
  return at(node.length - 1).left - at(0).left;
}"""


def written(text):
    """One of everything a person writes, with `text` in it."""
    now = timezone.now()
    task = Task.objects.create(title=text, description=text, team=text[:60], tags=[text])
    ShareablePost.objects.create(author=text[:80], handle="@" + text[:50], summary=text, facts=[text],
                                 source_url="https://site.example/post")
    CompanyAsk.objects.create(company=text, facts=[text], quote=text, region=text[:60], reason=text)
    Event.objects.create(title=text, speaker=text[:80], place=text, starts_at=now + timedelta(days=3),
                         url="https://site.example/talk")
    return task


@pytest.mark.parametrize("width", [1280, 390])
def test_a_word_with_no_space_stays_in_its_card(open_as, width):
    task = written(LONG)
    page = open_as("e", staff=True, width=width)
    expect(page.locator(".next-task-title")).to_have_text(LONG)
    expect(page.locator(".ask-quote")).to_have_text(LONG)
    TaskClaim.objects.create(task=task, user=get_user_model().objects.get(), completed_at=timezone.now(), points=1)
    for path in ("/", f"/tasks/{task.pk}/", "/tasks/completions/", "/d/activity/"):
        page.goto(path)
        page.wait_for_load_state("networkidle")
        past = page.evaluate("""() => [...document.querySelectorAll('main *')].filter(e => {
          const r = e.getBoundingClientRect(); return r.width && r.right > window.innerWidth + 1;
        }).map(e => e.className)""")
        assert not past, (path, past)


def test_an_arabic_text_is_read_from_the_right(open_as, settings, monkeypatch):
    settings.VOLKIT_CASES_URL = "https://cases.example"
    monkeypatch.setattr("dashboard.cases._fetch", lambda: {"entries": [upstream(display_name="أحمد عبد الرحمن")]})
    task = written(ARABIC)
    page = open_as("v", width=390)
    for name in (".next-task-title", ".next-task-why", ".amp-post-text", ".ask-company", ".ask-quote", ".events-title"):
        words = page.locator(name).first
        expect(words).to_have_text(ARABIC)
        assert words.evaluate(ENDS) < 0, name
    # A name reads from the right and still stands beside its dot.
    gap = page.locator(".cases-row").evaluate("""row => {
      const left = (el) => { const r = document.createRange(); r.selectNodeContents(el);
        return r.getBoundingClientRect().left; };
      return left(row.querySelector('.cases-name')) - left(row.querySelector('.cases-why')); }""")
    assert abs(gap) <= 1
    page.goto(f"/tasks/{task.pk}/")
    for name in (".task-title", ".task-desc"):
        assert page.locator(name).evaluate(ENDS) < 0, name


def test_each_line_of_a_description_has_its_own_direction(open_as):
    task = Task.objects.create(title="Translate", description=f"Read this:\n{ARABIC}")
    page = open_as("v")
    page.goto(f"/tasks/{task.pk}/")
    ends = """el => { const node = el.firstChild, line = node.data.indexOf('\\n') + 1;
      const at = (i) => { const r = document.createRange(); r.setStart(node, i); r.setEnd(node, i + 1);
        return r.getBoundingClientRect().left; };
      return [at(line - 2) - at(0), at(node.length - 1) - at(line)]; }"""
    english, arabic = page.locator(".task-desc").evaluate(ends)
    assert english > 0 > arabic


def test_a_field_takes_the_direction_of_what_is_typed(open_as):
    CompanyAsk.objects.create(company="Acme", facts=["f"], quote="Dear Acme")
    page = open_as("e", staff=True)
    page.locator("[data-next-add]").click()
    for name in ("title", "description", "team", "tags"):
        field = page.locator(f"#next-field-{name}")
        field.fill(ARABIC)
        assert field.evaluate("el => getComputedStyle(el).direction") == "rtl", name
        field.fill("Plain words")
        assert field.evaluate("el => getComputedStyle(el).direction") == "ltr", name
    page.keyboard.press("Escape")
    page.get_by_role("button", name="Close without saving").click()
    page.get_by_role("button", name="Edit the draft").click()
    draft = page.locator(".ask-editor textarea")
    draft.fill(ARABIC)
    assert draft.evaluate("el => getComputedStyle(el).direction") == "rtl"


def test_an_arabic_name_in_a_staff_list_starts_with_its_row(open_as):
    person = get_user_model().objects.create_user("a", "a@example.com", first_name="محمد عبد الله")
    VolunteerMilestone.objects.create(user=person, first_signed_in_at=timezone.now())
    page = open_as("e", staff=True)
    page.goto("/people/progress/?group=new")
    gap = page.locator(".numbers-person").evaluate("""row => {
      const r = document.createRange(); r.selectNodeContents(row.querySelector('.dones-who'));
      return r.getBoundingClientRect().left - row.getBoundingClientRect().left; }""")
    assert abs(gap) <= 1
