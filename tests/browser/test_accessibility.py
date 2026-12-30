"""Whether everyone can use the pages: axe on every page, on what opens over it and on what it
says when a read fails, in the light and the dark; then what axe cannot see: the keyboard's way
through a page, a narrow window, wider text spacing, less motion.

Run like the rest of tests/browser (see test_pages.py). A new page goes in PAGES, and
`test_every_page_is_in_the_list` fails until it does. A failure names the rule, the element and
axe's page on it. Nothing is let through by a list of exceptions: a finding is fixed in the page."""

import json
from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone

from conftest import finished_list
from config.urls import urlpatterns
from dashboard.models import (Certificate, CertificateRequest, CompanyAsk, DeletionRequest, Event, OnboardingState,
                              ShareablePost, Task, TaskClaim, VolunteerMilestone)
from test_board_claims import Board, listed
from test_cases_api import upstream
from test_team import A_TEAM

sync_api = pytest.importorskip("playwright.sync_api")
axe = pytest.importorskip("axe_playwright_python.base")
expect = sync_api.expect
pytestmark = [pytest.mark.browser, pytest.mark.django_db(transaction=True)]

WIDTHS = [1280, 390]
THEMES = ["light", "dark"]

# WCAG 2.2 A and AA, and axe's own good practice (one h1, landmarks, the order of the headings).
# target-size is off in axe unless it is asked for by name.
OPTIONS = {
    "runOnly": {"type": "tag", "values": ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"]},
    "rules": {"target-size": {"enabled": True}},
    "resultTypes": ["violations"],
}

# What moves on the page now. An animation that takes no time is a clock, not a movement
# (dashboard.css lets go of a held page that way).
MOVING = """document.getAnimations().filter(a => a.playState === 'running'
  && a.effect.getComputedTiming().activeDuration > 0)"""


# --- The site the checks read: something in every list, so every row and badge is on a page. ---

@pytest.fixture
def site(settings, monkeypatch):
    """A site in use, and the superuser who looks at it. The other systems answer from here."""
    settings.VOLKIT_CASES_URL = "https://cases.example"
    settings.VOLKIT_TASK_BOARD_URL = "https://tasks.example"
    settings.VOLKIT_TASK_BOARD_PROJECT = "sudan"
    settings.VOLKIT_GHOST_URL = "https://ghost.example"
    settings.VOLKIT_GHOST_CONTENT_KEY = "k"
    settings.VOLKIT_PRIVACY_URL = settings.VOLKIT_ABOUT_URL = "https://site.example/about"
    settings.VOLKIT_FEEDBACK_URL = "https://site.example/feedback"
    now = timezone.now()
    monkeypatch.setattr("dashboard.cases._fetch", lambda: {"entries": [
        upstream(id=n, display_name=f"Person {n}", days_since_last_report=40 * n) for n in range(1, 9)]})
    monkeypatch.setattr("dashboard.team.team_for", lambda email, now=None: A_TEAM["team"])
    monkeypatch.setattr("ghost.client._get", lambda *a, **k: {"posts": [
        {"title": "A report from the field", "url": "https://ghost.example/a/", "excerpt": "What we saw.",
         "custom_excerpt": "What we saw.",
         "published_at": now.isoformat(), "tags": []}]})
    monkeypatch.setattr("urllib.request.urlopen", Board([listed(), listed(ref=5, id=9, subject="Call the family")]))

    User = get_user_model()
    boss = finished_list(User.objects.create_user("boss", "boss@example.com", first_name="Bo", last_name="Ss",
                                                  is_staff=True, is_superuser=True))
    OnboardingState.objects.filter(user=boss).update(tour_seen_at=now)
    ann = User.objects.create_user("ann", "ann@example.com", first_name="Ann", last_name="Lee", last_login=now)
    VolunteerMilestone.objects.create(user=ann, first_signed_in_at=now - timedelta(days=50), first_claimed_at=now)
    cert = Certificate.objects.create(name="Thank You", slug="thank-you", tasks_required=1)
    event = Event.objects.create(title="A talk", starts_at=now + timedelta(hours=20), url="https://site.example/talk",
                                 speaker="Sam", place="Online", fundraiser_url="https://site.example/give")
    due = timezone.localdate() + timedelta(days=3)
    tasks = [Task.objects.create(title=title, description="Read and note them.", team="Research", tags=["writing"],
                                 minutes=20, due_on=due, certificate=cert, good_first=n == 0,
                                 event=event if n == 3 else None, url="https://site.example/work")
             for n, title in enumerate(["Check the sources", "Translate a report", "Write a letter", "Invite people"])]
    TaskClaim.objects.create(task=tasks[1], user=boss)
    TaskClaim.objects.create(task=tasks[2], user=boss, completed_at=now, points=2)
    TaskClaim.objects.create(task=tasks[2], user=ann, completed_at=now, points=2)
    other = Certificate.objects.create(name="Writer", slug="writer", tasks_required=1)
    CertificateRequest.objects.create(user=ann, certificate=cert)
    CertificateRequest.objects.create(user=boss, certificate=other, issued_at=now, link="https://certs.example/1")
    CertificateRequest.objects.create(user=ann, certificate=other, rejected_at=now, reject_reason="Not done yet.")
    DeletionRequest.objects.create(user=ann, withdraw_claims=True)
    ShareablePost.objects.create(author="Raise the Voices", handle="@rtv", summary="What happened in May",
                                 facts=["40 days", "One city"], source_url="https://site.example/post")
    ShareablePost.objects.create(author="Gone", summary="Off the board", facts=[], active=False)
    CompanyAsk.objects.create(company="Acme", facts=["Sells there"], quote="Dear Acme", region="Sudan",
                              link="https://site.example/facts", reason="They can help.", facts_checked_on=now.date())
    return boss


def address(path):
    """A page's address, with the row it is about."""
    return path.format(task=Task.objects.order_by("id").first().pk,
                       post=ShareablePost.objects.get(active=True).pk,
                       gone=ShareablePost.objects.get(active=False).pk)


# (the page, who opens it, the name of its address). None: no one is signed in.
PAGES = {
    "landing": ("/", None, "home"),
    # With an error it is a page; without one it goes straight on to LinkedTrust.
    "sign-in": ("/auth/login/?error=1", None, "login"),
    "sign-in, after signing out": ("/auth/login/?signed_out=1", None, "login"),
    "a shared post": ("/amplify/{post}/", None, "amplify-post"),
    "a post that is gone": ("/amplify/{gone}/", None, "amplify-post"),
    "a page that is not there": ("/nowhere/", None, None),
    "a page that is refused": ("/people/", "volunteer", None),
    "the dashboard": ("/", "boss", "home"),
    "the dashboard in the first days": ("/", "first", "home"),
    "what happened": ("/d/activity/", "boss", "dashboard"),
    "onboarding": ("/onboarding/", "new", "onboarding"),
    "onboarding, finished": ("/onboarding/", "boss", "onboarding"),
    "a task": ("/tasks/{task}/", "boss", "task-page"),
    "certificate requests": ("/certificates/requests/", "boss", "certificate-requests"),
    "finished tasks": ("/tasks/completions/", "boss", "task-completions"),
    "add people": ("/people/", "boss", "people"),
    "volunteer numbers": ("/people/progress/?group=signed-in", "boss", "people-progress"),
    "account deletions": ("/people/deletions/", "boss", "deletions"),
    "your data": ("/me/data/", "boss", "my-data"),
}
# Addresses that answer with no page of their own to look at.
NOT_PAGES = {"robots", "my-data-download", "show-all-cards", "task-completion-delete", "linkedtrust_start", "linkedtrust_callback"}


@pytest.fixture
def visit(new_page, site):
    """Open one of PAGES as the person it is for, and wait until it has settled."""
    def _visit(name, listen=None, **options):
        path, who, _ = PAGES[name]
        user = site if who == "boss" else None
        if who in ("new", "volunteer"):
            user = get_user_model().objects.create_user(who, f"{who}@example.com")
        if who == "first":
            user = finished_list(get_user_model().objects.create_user(who, f"{who}@example.com"))
            OnboardingState.objects.filter(user=user).update(tour_seen_at=timezone.now())
            VolunteerMilestone.objects.create(user=user, first_signed_in_at=timezone.now())
        # A narrow screen is a phone, so it is touched.
        options = {"reduced_motion": "reduce", "touch": options.get("width") == 390, **options}
        page = new_page(user, **options)
        stay_here(page)
        if listen:
            listen(page)
        page.goto(address(path))
        settled(page)
        return page
    return _visit


def stay_here(page):
    """No check reaches another site: what a page asks of one is refused before it leaves."""
    page.route(lambda url: not url.startswith(("http://localhost:", "http://127.0.0.1:")), lambda route: route.abort())


def settled(page):
    """The page has read its lists, drawn its cards and stopped moving."""
    page.wait_for_load_state("networkidle")
    if page.locator("dashboard-grid").count():
        expect(page.locator("dashboard-grid")).to_have_attribute("data-state", "ready")
    expect(page.locator("main [aria-busy='true']")).to_have_count(0)
    page.evaluate("document.fonts.ready")
    page.wait_for_function(f"() => !({MOVING}).some(a => a.effect.getComputedTiming().iterations !== Infinity)")


def problems(page, where, over=None):
    """What axe finds on the page as it stands, in the light and the dark, one entry an element.

    `over` is a menu that is open over the page. A press beside it closes it, so what it half covers
    is not a target until then: only the menu's own controls are measured for their size."""
    page.evaluate(axe.AXE_SCRIPT)
    runs = [("document", OPTIONS)]
    if over:
        runs = [("document", {**OPTIONS, "rules": {"target-size": {"enabled": False}}}),
                (json.dumps(over), {"runOnly": ["target-size"]})]
    found = []
    for theme in THEMES:
        page.evaluate("theme => document.documentElement.setAttribute('data-theme', theme)", theme)
        settled(page)
        broken = [rule for what, options in runs
                  for rule in page.evaluate(f"options => axe.run({what}, options)", options)["violations"]]
        for rule in broken:
            for node in rule["nodes"]:
                why = " ".join(c["message"] for c in node["any"] + node["all"] + node["none"])
                found.append(f"{where}, {theme}: {rule['id']} ({rule['impact']}) {node['target']}\n"
                             f"    {node['html'][:160]}\n    {why}\n    {rule['helpUrl']}")
    return found


def none(found):
    assert not found, "\n" + "\n".join(found)


@pytest.mark.parametrize("width", WIDTHS)
@pytest.mark.parametrize("name", PAGES)
def test_axe_finds_nothing_on_a_page(visit, name, width):
    none(problems(visit(name, width=width), name))


def test_every_page_is_in_the_list():
    """A page nobody listed is a page nobody checks."""
    served = {p.name for p in urlpatterns if getattr(p, "name", None)}
    assert served - NOT_PAGES == {name for _, _, name in PAGES.values() if name}


# --- What opens over a page, and what it says when something is wrong. ---

def the_form(opener, save):
    """A form, opened and saved empty, so its errors are on the page too."""
    def _open(page):
        page.locator(opener).first.click()
        page.locator(save).click()
        expect(page.locator("dialog[open] [aria-invalid='true']").first).to_be_visible()
    return _open


def the_form_deleting(name, delete, yes):
    def _open(page):
        page.get_by_role("button", name=name).first.click()
        page.locator(delete).click()
        expect(page.locator(yes)).to_be_visible()
    return _open


def everything_unfolded(page):
    more = page.get_by_role("button", name="Read more")
    for _ in range(more.count()):
        more.first.click()  # it says "Show fewer" now, so the next one is first
    expect(more).to_have_count(0)


def the_account_menu(page):
    page.locator("site-nav .bn-me").click()
    expect(page.locator("site-nav .bn-menu")).to_be_visible()


def the_bell(page):
    page.locator("site-nav .bn-bell").click()
    expect(page.locator("site-nav .bn-note").first).to_be_visible()


def one_at_a_time(page):
    page.get_by_role("button", name="One at a time").click()
    expect(page.get_by_role("tab").first).to_be_visible()


def a_hidden_card(page):
    page.locator("[data-card='certificates'] .bg-hide").click(force=True)
    expect(page.locator("dashboard-grid .bg-notice")).to_contain_text("is hidden.")


def the_draft(page):
    page.get_by_role("button", name="Edit the draft").click()
    expect(page.locator(".ask-editor textarea")).to_be_visible()


def the_tour(page):
    page.locator(".tour-open").click()
    expect(page.locator(".tour-panel")).to_be_visible()


def leaving_a_form(page):
    page.locator("[data-amplify-add]").click()
    page.locator("#amplify-field-summary").fill("Words not saved")
    page.keyboard.press("Escape")
    expect(page.get_by_role("button", name="Keep writing")).to_be_visible()


STATES = {
    "the task form": the_form("[data-next-add]", "[data-next-save]"),
    "the event form": the_form("[data-events-add]", "[data-events-save]"),
    "the post form": the_form("[data-amplify-add]", "[data-amplify-save]"),
    "taking a task off": the_form_deleting("Edit this task", "[data-next-delete]", "[data-next-delete-yes]"),
    "deleting an event": the_form_deleting("Edit this event", "[data-events-delete]", "[data-events-delete-yes]"),
    "deleting a post": the_form_deleting("Edit this post", "[data-amplify-delete]", "[data-amplify-delete-yes]"),
    "leaving a form": leaving_a_form,
    "everything unfolded": everything_unfolded,
    "the account menu": the_account_menu,
    "the bell": the_bell,
    "one at a time": one_at_a_time,
    "a hidden card": a_hidden_card,
    "the draft": the_draft,
    "the tour": the_tour,
}


# The menus among them.
OVER = {"the account menu": "site-nav .bn-menu", "the bell": "site-nav .bn-notes"}


@pytest.mark.parametrize("width", WIDTHS)
@pytest.mark.parametrize("state", STATES)
def test_axe_finds_nothing_on_what_opens(visit, state, width):
    if state == "a hidden card" and width == 390:
        pytest.skip("a phone has one column and no control to hide a card")
    page = visit("the dashboard", width=width)
    STATES[state](page)
    none(problems(page, state, over=OVER.get(state)))


def test_axe_finds_nothing_on_the_phone_menu(visit):
    page = visit("the dashboard", width=390)
    page.locator("site-nav .bn-burger").click()
    expect(page.locator("site-nav .bn-tool").first).to_be_visible()
    none(problems(page, "the phone menu", over="site-nav .bn-places"))


@pytest.mark.parametrize("staff", [False, True])
def test_axe_finds_nothing_on_an_empty_dashboard(open_as, staff):
    """Nothing in any list and nothing set up: every card says so in its one line."""
    page = open_as("v", staff=staff, reduced_motion="reduce")
    none(problems(page, "an empty dashboard"))


def test_axe_finds_nothing_when_the_lists_cannot_be_read(open_as):
    page = open_as("v", reduced_motion="reduce", before=lambda page: page.route(
        lambda url: "/api/" in url and "/api/nav/" not in url, lambda route: route.abort()))
    expect(page.locator("volkit-do-this-next")).to_contain_text("could not be loaded")
    none(problems(page, "the lists cannot be read"))


def test_axe_finds_nothing_on_the_welcome_of_a_first_visit(visit, site):
    OnboardingState.objects.filter(user=site).update(tour_seen_at=None)
    page = visit("the dashboard")
    expect(page.locator(".tour-panel")).to_be_visible()
    none(problems(page, "the welcome"))


def test_axe_finds_nothing_on_people_just_added(visit):
    page = visit("add people")
    page.locator("#people-emails").fill("new.person@example.com\nnot an email")
    page.get_by_role("button", name="Add", exact=True).click()
    expect(page.locator(".people-row")).to_be_visible()
    none(problems(page, "people just added"))


def test_axe_finds_nothing_on_a_request_refused_by_the_form(visit):
    page = visit("certificate requests")
    page.get_by_role("button", name="Reject").first.click()  # with no reason written
    expect(page.locator(".creq-error").first).to_be_visible()
    none(problems(page, "a request with an error"))


def test_axe_finds_nothing_on_the_page_that_failed(new_page, site, monkeypatch):
    def fail(*args):
        raise RuntimeError("on purpose")

    monkeypatch.setattr("dashboard.views.load_dashboard", fail)
    page = new_page(site)
    assert page.goto("/d/home/").status == 500
    none(problems(page, "the page that failed"))


# --- What axe cannot see. ---

@pytest.mark.parametrize("name", PAGES)
def test_a_page_opens_with_nothing_refused(visit, name):
    """No file of this site missing, no error in the console, nothing the page's own rules stop."""
    said = []
    page = visit(name, listen=lambda page: (
        page.on("console", lambda m: said.append(m.text) if m.type == "error" and "ERR_FAILED" not in m.text else None),
        page.on("response", lambda r: said.append(f"{r.status} {r.url}") if r.status >= 400 else None)))
    own = {"a post that is gone": 410, "a page that is not there": 404, "a page that is refused": 403}.get(name)
    if own:  # the page itself answers so, and the browser says it in the console too
        said = [line for line in said if str(own) not in line]
    assert said == []
    assert page.title()


# Every control the Tab key should stop at. In a group of radio buttons it stops at one.
CONTROLS = """() => {
  const all = [...document.querySelectorAll('a[href], button, input, select, textarea, summary, [tabindex]')]
    .filter(e => e.tabIndex >= 0 && !e.disabled && e.checkVisibility({visibilityProperty: true}));
  all.forEach((e, i) => { e.__stop = i; e.__plain = window.__look(e); });
  return all.map(e => e.outerHTML.slice(0, 140));
}"""
LOOK = """() => { window.__look = e => {
  const c = getComputedStyle(e);
  return [c.outlineStyle === 'none' ? '' : c.outlineStyle + c.outlineWidth + c.outlineColor, c.boxShadow,
          c.borderColor, c.backgroundColor, c.textDecorationLine].join('|');
}; }"""
STOP = """() => {
  const e = document.activeElement;
  if (!e || e === document.body) return null;
  const box = e.getBoundingClientRect();
  const x = Math.min(Math.max(box.x + box.width / 2, 0), innerWidth - 1);
  const y = Math.min(Math.max(box.y + Math.min(box.height / 2, 20), 0), innerHeight - 1);
  const top = document.elementFromPoint(x, y);
  return { stop: e.__stop, html: e.outerHTML.slice(0, 140), seen: window.__look(e) !== e.__plain,
           clear: !!top && (e.contains(top) || top.contains(e)),
           inside: box.bottom > 0 && box.top < innerHeight && box.right > 0 && box.left < innerWidth };
}"""


def walk(page, where):
    """Press Tab from the top to the end. Every control is met, says it has the focus, and is not covered."""
    page.evaluate(LOOK)
    controls = page.evaluate(CONTROLS)
    met, found = set(), []
    for _ in range(len(controls) + 5):
        page.keyboard.press("Tab")
        at = page.evaluate(STOP)
        if at is None or at["stop"] in met:
            break
        met.add(at["stop"])
        for ok, words in (("seen", "does not show the focus"), ("clear", "is covered"), ("inside", "is off the screen")):
            if not at[ok]:
                found.append(f"{where}: {words}: {at['html']}")
    found += [f"{where}: Tab never reaches: {html}" for i, html in enumerate(controls) if i not in met]
    return found


@pytest.mark.parametrize("width", WIDTHS)
@pytest.mark.parametrize("name", PAGES)
def test_the_keyboard_reaches_every_control(visit, name, width):
    none(walk(visit(name, width=width), name))


SIDEWAYS = """() => document.documentElement.scrollWidth <= innerWidth ? [] :
  [...document.querySelectorAll('body *')].filter(e => e.getBoundingClientRect().right > innerWidth + 1
    && e.checkVisibility()).slice(0, 5).map(e => e.outerHTML.slice(0, 140))"""


@pytest.mark.parametrize("name", PAGES)
def test_a_page_at_400_percent_does_not_scroll_sideways(visit, name):
    """WCAG 1.4.10: a window of 1280 zoomed to 400% is 320 wide."""
    page = visit(name, width=320)
    assert page.evaluate(SIDEWAYS) == []
    assert page.evaluate("document.documentElement.scrollWidth") <= 320


# WCAG 1.4.12: the reader's own spacing. Set as a sheet the script makes: the page's rules refuse a <style>.
SPACING = """() => {
  const sheet = new CSSStyleSheet();
  sheet.replaceSync(`* { line-height: 1.5 !important; letter-spacing: 0.12em !important; word-spacing: 0.16em !important; }
                     p { margin-bottom: 2em !important; }`);
  document.adoptedStyleSheets = [...document.adoptedStyleSheets, sheet];
}"""
CUT = """() => [...document.querySelectorAll('body *')].filter(e => {
  const c = getComputedStyle(e);
  const clips = v => v === 'hidden' || v === 'clip';
  return e.innerText && e.checkVisibility({visibilityProperty: true, opacityProperty: true}) && e.clientWidth > 1
    && ((clips(c.overflowY) && e.scrollHeight > e.clientHeight + 2) || (clips(c.overflowX) && e.scrollWidth > e.clientWidth + 2));
}).map(e => e.outerHTML.slice(0, 140))"""


@pytest.mark.parametrize("width", WIDTHS)
@pytest.mark.parametrize("name", PAGES)
def test_wider_text_spacing_cuts_nothing_off(visit, name, width):
    page = visit(name, width=width)
    before = page.evaluate(CUT)
    page.evaluate(SPACING)
    settled(page)
    assert [html for html in page.evaluate(CUT) if html not in before] == []
    assert page.evaluate(SIDEWAYS) == []


@pytest.mark.parametrize("name", PAGES)
def test_nothing_moves_when_less_motion_is_asked_for(visit, name):
    page = visit(name)
    moving = page.evaluate(f"() => {MOVING}.map(a => a.animationName + ' ' + a.effect.target.outerHTML.slice(0, 140))")
    assert moving == []
