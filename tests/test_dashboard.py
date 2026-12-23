"""The pages: the landing page, the dashboards, and the cards on them."""

import json
import re
from pathlib import Path

from unittest import mock

import pytest
from django.core.cache import cache

from dashboard import cards
from dashboard.models import App
from dashboard.navtools import guide_url
from dashboard.net import url_origin

LIB = "https://demos.linkedtrust.us/baobab/components/"
STATIC = Path(__file__).resolve().parents[1] / "dashboard" / "static"


def _rules(css):
    """The rules of a stylesheet: (selector, declarations), the first of each."""
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    found = {}
    for selector, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
        for name in selector.split(","):
            found.setdefault(name.strip(), dict(re.findall(r"([-\w]+)\s*:\s*([^;]+);", body)))
    return found


def test_signed_out_lands_on_the_sign_in_page(client, db):
    assert "/auth/login/" in client.get("/").content.decode()
    assert client.get("/d/home/")["Location"].startswith("/auth/login/")


def test_signed_out_front_page_is_a_welcome(client, db):
    body = client.get("/").content.decode()
    assert body.count("<h1") == 1
    assert re.search(r'<a class="btn welcome-btn" href="/auth/login/">Sign in</a>', body)
    assert not re.search(r"<script(?![^>]*\bsrc=)", body)
    assert "Private case records" in body


def test_the_front_page_shows_a_new_person_where_to_start(client, db):
    """The guide's address is the onboarding list's own, not one written in the page."""
    body = client.get("/").content.decode()
    assert "New here? Start here</h2>" in body
    assert f'<a href="{guide_url()}">onboarding guide</a>' in body
    assert body.index("welcome-btn") < body.index("New here?")


def test_what_is_inside_is_not_drawn_as_cards(client, db):
    """The three lines go nowhere, so nothing about them says press me."""
    facts = client.get("/").content.decode().split('<ul class="welcome-facts">')[1].split("</ul>")[0]
    assert facts.count("<li>") == 3
    assert 'class="card"' not in facts and "<a" not in facts


def test_the_front_page_has_no_guide_link_without_a_guide(client, db, monkeypatch):
    monkeypatch.setattr("dashboard.views.guide_url", lambda: "")
    body = client.get("/").content.decode()
    assert "New here? Start here</h2>" in body
    assert "onboarding guide" not in body and 'href=""' not in body


def test_signed_in_front_page_is_not_the_welcome(client, started):
    client.force_login(started)
    assert "welcome-title" not in client.get("/").content.decode()


def test_sign_in_page_with_an_error_keeps_its_note_and_button(client, db):
    body = client.get("/auth/login/?error=1").content.decode()
    assert "That sign-in did not finish. Try again." in body
    assert "Continue with LinkedTrust" in body
    assert body.count("<h1") == 1


def test_signed_in_lands_on_the_home_dashboard(client, started):
    client.force_login(started)
    body = client.get("/").content.decode()
    assert '<h1 class="dash-title">Volunteer Dashboard</h1>' in body
    assert "<site-nav" in body


def test_dashboard_loads_scripts_only_from_apps(client, person, settings):
    App.objects.create(slug="crm", name="CRM", app_url="https://crm.example/",
                       api_url="https://crm.example", embed_url="https://crm.example/embed/crm.js")
    client.force_login(person)
    assert client.get("/")["Content-Security-Policy"] == (
        "script-src 'self' https://crm.example; "
        "object-src 'none'; base-uri 'self'; frame-ancestors 'none'; "
        f"form-action 'self' {url_origin(settings.OIDC_ISSUER)}")


def test_cards_from_apps_own_scripts_and_requires(client, started, settings, tmp_path, monkeypatch):
    App.objects.create(slug="crm", name="CRM", app_url="https://crm.example/",
                       api_url="https://crm.example", embed_url="https://crm.example/embed/crm.js")
    (tmp_path / "home.json").write_text(json.dumps({"title": "Volunteer Dashboard", "cards": [
        {"id": "people", "w": 6, "title": "People", "app": "crm", "tag": "crm-people"},
        {"id": "mine", "w": 6, "title": "Mine", "tag": "acme-mine", "script": "embed/acme.js"},
        {"id": "cases", "w": 6, "title": "Cases", "template": "dashboard/cards/plain.html", "requires": "CASES_URL"},
    ]}))
    monkeypatch.setattr(cards, "DASHBOARDS", tmp_path)
    client.force_login(started)
    body = client.get("/").content.decode()
    assert '<h1 class="dash-title">Volunteer Dashboard</h1>' in body
    assert '<crm-people data-app="https://crm.example/" data-up="https://crm.example"></crm-people>' in body
    assert '<acme-mine data-up="http://testserver"></acme-mine>' in body
    assert "/static/embed/acme.js" in body and "https://crm.example/embed/crm.js" in body
    assert 'data-card="cases"' not in body
    settings.CASES_URL = "https://cases.example"
    assert 'data-card="cases"' in client.get("/").content.decode()


def test_library_cards_only_from_an_app_origin(client, started, tmp_path, monkeypatch, caplog):
    (tmp_path / "home.json").write_text(json.dumps({"title": "Home", "cards": [
        {"id": "claims", "tag": "lt-claims", "script": LIB + "lt-claims.js",
         "attrs": {"data-up": "https://live.linkedtrust.us", "data-query": "elmwood"}},
        {"id": "bad", "tag": "evil-card", "script": "https://evil.example/x.js"},
    ]}))
    monkeypatch.setattr(cards, "DASHBOARDS", tmp_path)
    client.force_login(started)
    assert 'data-card="claims"' not in client.get("/").content.decode()
    assert "not an app's origin" in caplog.text
    App.objects.create(slug="lib", name="Components", app_url=LIB, api_url=LIB, embed_url=LIB + "lt-claims.js")
    body = client.get("/").content.decode()
    assert '<lt-claims data-query="elmwood" data-up="https://live.linkedtrust.us"></lt-claims>' in body
    assert "evil" not in body


def test_a_cards_title_level_reaches_the_page(client, started, tmp_path, monkeypatch):
    """A card's own file says whether its title is a heading or an eyebrow."""
    (tmp_path / "home.json").write_text(json.dumps({"title": "Home", "cards": [
        {"id": "index", "w": 3, "title": "Getting started", "title_level": "eyebrow",
         "template": "dashboard/cards/plain.html"},
        {"id": "cases", "w": 6, "title": "Cases", "template": "dashboard/cards/plain.html"},
    ]}))
    monkeypatch.setattr(cards, "DASHBOARDS", tmp_path)
    client.force_login(started)
    body = client.get("/").content.decode()
    assert '<h2 class="card-title eyebrow">Getting started</h2>' in body
    assert '<h2 class="card-title">Cases</h2>' in body


def test_a_title_level_we_do_not_know_is_logged(client, started, tmp_path, monkeypatch, caplog):
    """The card still shows; its title stays a heading."""
    (tmp_path / "home.json").write_text(json.dumps({"title": "Home", "cards": [
        {"id": "cases", "w": 6, "title": "Cases", "title_level": "shouty",
         "template": "dashboard/cards/plain.html"},
    ]}))
    monkeypatch.setattr(cards, "DASHBOARDS", tmp_path)
    client.force_login(started)
    assert '<h2 class="card-title">Cases</h2>' in client.get("/").content.decode()
    assert "title_level" in caplog.text


def test_a_card_whose_setting_does_not_exist_is_logged(client, started, tmp_path, monkeypatch, caplog):
    """A name that is not a setting is a mistake, not a card that is off."""
    (tmp_path / "home.json").write_text(json.dumps({"title": "Home", "cards": [
        {"id": "typo", "w": 6, "title": "Typo", "template": "dashboard/cards/plain.html",
         "requires": "CASES_URL"},
    ]}))
    monkeypatch.setattr(cards, "DASHBOARDS", tmp_path)
    client.force_login(started)
    assert 'data-card="typo"' not in client.get("/").content.decode()
    assert "CASES_URL" in caplog.text


def test_a_card_whose_setting_is_unset_is_off_and_says_nothing(client, person, tmp_path, monkeypatch, caplog):
    """A setting that is unset means the card is off. That is not worth a warning."""
    (tmp_path / "home.json").write_text(json.dumps({"title": "Home", "cards": [
        {"id": "cases", "w": 6, "title": "Cases", "template": "dashboard/cards/plain.html",
         "requires": "VOLKIT_CASES_URL"},
    ]}))
    monkeypatch.setattr(cards, "DASHBOARDS", tmp_path)
    client.force_login(person)
    assert 'data-card="cases"' not in client.get("/").content.decode()
    assert "VOLKIT_CASES_URL" not in caplog.text


# --- The page's columns: the sidebar, and the grid beside it. ---

def test_the_sidebar_stays_in_view_while_the_page_scrolls():
    """The sidebar is the page's own column beside the grid, and it sticks to
    the top of it: Getting started is in view wherever the page is scrolled to."""
    rules = _rules((STATIC / "dashboard.css").read_text())
    side = rules.get(".dash-side", {})
    assert side.get("position") == "sticky", "the sidebar does not stick"
    assert side.get("top"), "the sidebar has no top to stick to"
    cols = rules.get(".dash-cols", {})
    assert cols.get("align-items") == "start", "the sidebar is stretched, so it cannot travel"


def test_nothing_between_the_sidebar_and_the_page_clips_it():
    """A sticky column travels only while nothing above it clips it."""
    rules = _rules((STATIC / "dashboard.css").read_text())
    for selector in ("body", ".page", ".dash-cols", ".dash-side"):
        overflow = rules.get(selector, {}).get("overflow")
        assert not overflow, f"{selector} clips the sidebar: overflow {overflow}"


def test_a_sidebar_card_with_nothing_to_show_hides():
    """There is no grid in the sidebar to take an empty card off, so the card
    hides itself."""
    css = (STATIC / "dashboard.css").read_text()
    assert ":has(" in css, "an empty card in the sidebar would still show"
    rule = [line for line in css.splitlines() if ".dash-side .card" in line and ":has(" in line]
    assert rule, "the sidebar has no rule for a card with nothing to show"


def test_the_sidebar_card_is_not_a_card_of_the_grid(client, started):
    """It is the page's own column: the volunteer cannot drag it about, and it
    stays in view while the page scrolls."""
    client.force_login(started)
    page = client.get("/").content.decode()
    grid = page.index("<dashboard-grid")
    end = page.index("</dashboard-grid>")
    tag = re.search(r'<section class="card"[^>]*data-card="getting-started"[^>]*>', page)
    assert tag, "Getting started is not a card"
    assert not grid < page.index(tag.group(0)) < end, "Getting started is a card of the grid"
    assert "data-w=" not in tag.group(0), "the sidebar card has a width of its own"


def test_a_cards_place_reaches_the_grid(client, started):
    """The width the file gives a card reaches the grid, so the grid can put
    it there."""
    client.force_login(started)
    page = client.get("/").content.decode()
    assert 'data-card="activity-mine" data-w="5"' in page


def test_a_bands_name_is_said_once(client, editor, settings):
    """The band's name is said once. The band says it on the rail, above its
    cards, and the card that heads the band does not say it again: the same
    words twice, right under each other. A band whose name the card carries in
    its own heading row is said there instead."""
    settings.VOLKIT_CASES_URL = "https://cases.example"
    client.force_login(editor)
    page = client.get("/").content.decode()
    for band in ("Do this next", "Cases that need a voice", "Amplify"):
        said = page.count(band) - page.count(f'data-title="{band}"')  # an attribute is not said
        assert said == 1, f"{band}: the name is said more than once"


def test_the_card_that_heads_a_band_is_marked(client, editor, settings):
    """The card that heads the band knows it, so its template can leave the
    band's name to the rail. The rail's heading is what those cards are
    labelled by."""
    settings.VOLKIT_CASES_URL = "https://cases.example"
    client.force_login(editor)
    page = client.get("/").content.decode()
    assert 'aria-labelledby="band-next-title"' in page
    assert 'aria-labelledby="band-cases-title"' in page
    assert 'aria-labelledby="band-amplify-title"' in page


def test_a_band_whose_name_the_card_carries_is_marked(client, editor, settings):
    """A band whose name is carried by one of its own cards says so.

    The grid needs to know: the band still holds the cards of its band
    together, but it takes no row of its own, so there is no empty row above
    the band for the cards to stand clear of."""
    settings.VOLKIT_CASES_URL = "https://cases.example"
    client.force_login(editor)
    page = client.get("/").content.decode()
    # "Do this next" carries its own band's name, so its band takes no row.
    assert 'data-card="band-next" data-w="12" data-band-heading data-band-in-card' in page
    # The other bands say their name on the rail, so they keep their row.
    assert 'data-card="band-cases" data-w="12" data-band-heading>' in page


def test_a_card_names_the_shape_it_holds_while_it_waits(client, editor, settings, db):
    """The shape a card holds while its body is on its way is named on the
    element, so the card holds the shape of the rows that are coming."""
    from dashboard.models import CompanyAsk

    CompanyAsk.objects.create(
        company="A company with business in the region",
        quote="We are asking, politely and publicly, for their help.",
    )
    # The editor has finished the list, so there is a certificate to show.
    settings.VOLKIT_CASES_URL = "https://cases.example"
    settings.VOLKIT_TASK_BOARD_URL = "https://tasks.example"
    client.force_login(editor)
    page = client.get("/").content.decode()
    for tag, shape in (("volkit-do-this-next", "tasks"),
                       ("volkit-certificates", "certificates"),
                       ("volkit-cases", "cases"),
                       ("volkit-team", "team"),
                       ("volkit-amplify", "posts"),
                       ("volkit-company-ask", "asks")):
        assert f'data-skeleton="{shape}"' in page, f"{tag} names no shape"
    # The whole feed, on its own page: two columns, each holding the shape of
    # the entries that are coming.
    feed = client.get("/d/activity/").content.decode()
    assert feed.count('<volkit-news data-up="http://testserver" data-skeleton="activity"') == 1
    assert feed.count('<volkit-my-activity data-up="http://testserver" data-skeleton="activity"') == 1


# --- the server says which cards will be empty ------------------------------

def test_a_card_with_nothing_to_show_stays_on_the_page(client, started, settings):
    settings.VOLKIT_TASK_BOARD_URL = "https://board.example"
    client.force_login(started)
    page = client.get("/").content.decode()
    for card in ("do-this-next", "certificates", "team", "amplify-posts", "events",
                 "activity-news", "activity-mine", "projects"):
        assert f'data-card="{card}"' in page, card
    # A board with no project named is not set up, and says that, not "no work".
    assert "The task board is not set up on this site yet." in page


def test_a_card_with_something_to_show_is_on_the_page(client, started, monkeypatch, settings):
    """The other way round: the cards that have something are on the page."""
    settings.VOLKIT_CASES_URL = "https://cases.example"
    settings.VOLKIT_TASK_BOARD_URL = "https://tasks.example"
    client.force_login(started)
    page = client.get("/").content.decode()
    assert 'data-card="cases"' in page
    assert 'data-card="team"' in page


def test_the_page_still_says_when_a_card_goes(client, person, monkeypatch):
    """The server's read and the component's read can disagree: the cases app
    may go down between the two. The element still hides the card when it has
    nothing, so the page is never left with a broken card."""
    cases_js = (STATIC / "cases.js").read_text()
    assert "host.hide()" in cases_js, "the card does not leave the page when it has nothing"


def test_the_name_and_the_controls_share_a_row(client, started):
    """The page's name on the left, the grid's controls on the right. On a
    narrow screen the controls wrap to a row of their own, still at the right."""
    rules = _rules((STATIC / "dashboard.css").read_text())
    head = rules.get(".dash-head", {})
    assert head.get("display") == "flex"
    assert head.get("justify-content") == "space-between"
    assert head.get("flex-wrap") == "wrap", "the row does not wrap on a narrow screen"
    client.force_login(started)
    page = client.get("/").content.decode()
    assert '<div class="dash-head">' in page
    assert "data-grid-tools" in page, "the page gives the controls no place of their own"


# --- A card inside a section: an app's own component, in a section's body. ---

def test_an_in_section_card_is_not_a_card_of_the_grid(client, started, tmp_path, monkeypatch):
    """A card inside a section has no place on the grid: the volunteer cannot drag
    it about, and the section's own heading is above it."""
    App.objects.create(slug="cases", name="Cases", app_url="https://cases.example/",
                       api_url="https://cases.example", embed_url="https://cases.example/embed/activity.js")
    (tmp_path / "home.json").write_text(json.dumps({"title": "Home", "cards": [
        {"id": "feed", "w": 12, "x": 0, "y": 0, "section": "dashboard/activity_all.html"},
        {"id": "cases_activity", "in_section": True, "tag": "rtv-activity", "app": "cases"},
    ]}))
    monkeypatch.setattr(cards, "DASHBOARDS", tmp_path)
    client.force_login(started)
    page = client.get("/").content.decode()
    assert 'data-card="cases_activity"' not in page
    # It is inside the section, which is the card of the grid.
    section = page.index('data-card="feed"')
    assert section < page.index("<rtv-activity")


def test_an_in_section_card_carries_the_apps_own_backend_and_page(client, started, tmp_path, monkeypatch):
    """The component reads its own backend, given as data-up: this app's
    backend is not called by another app's backend."""
    App.objects.create(slug="cases", name="Cases", app_url="https://cases.example/",
                       api_url="https://cases.example", embed_url="https://cases.example/embed/activity.js")
    (tmp_path / "home.json").write_text(json.dumps({"title": "Home", "cards": [
        {"id": "feed", "w": 12, "x": 0, "y": 0, "section": "dashboard/activity_all.html"},
        {"id": "cases_activity", "in_section": True, "tag": "rtv-activity", "app": "cases"},
    ]}))
    monkeypatch.setattr(cards, "DASHBOARDS", tmp_path)
    client.force_login(started)
    page = client.get("/").content.decode()
    assert '<rtv-activity data-app="https://cases.example/" data-up="https://cases.example"></rtv-activity>' in page


def test_the_apps_own_file_is_loaded_for_an_in_section_card(client, started, tmp_path, monkeypatch):
    """The component's own file has to be on the page, or the element is empty."""
    App.objects.create(slug="cases", name="Cases", app_url="https://cases.example/",
                       api_url="https://cases.example", embed_url="https://cases.example/embed/activity.js")
    (tmp_path / "home.json").write_text(json.dumps({"title": "Home", "cards": [
        {"id": "feed", "w": 12, "x": 0, "y": 0, "section": "dashboard/activity_all.html"},
        {"id": "cases_activity", "in_section": True, "tag": "rtv-activity", "app": "cases"},
    ]}))
    monkeypatch.setattr(cards, "DASHBOARDS", tmp_path)
    client.force_login(started)
    page = client.get("/").content.decode()
    assert "https://cases.example/embed/activity.js" in page


def test_an_in_section_card_whose_app_is_not_there_is_left_out(client, started, tmp_path, monkeypatch, caplog):
    """The app was never added under Apps: the page is not broken by it, and
    the reason is said."""
    (tmp_path / "home.json").write_text(json.dumps({"title": "Home", "cards": [
        {"id": "feed", "w": 12, "x": 0, "y": 0, "section": "dashboard/activity_all.html"},
        {"id": "cases_activity", "in_section": True, "tag": "rtv-activity", "app": "cases"},
    ]}))
    monkeypatch.setattr(cards, "DASHBOARDS", tmp_path)
    client.force_login(started)
    page = client.get("/").content.decode()
    assert "<rtv-activity" not in page
    assert "no app 'cases'" in caplog.text


def test_an_in_section_card_takes_its_own_attributes(client, started, tmp_path, monkeypatch):
    """The file says what the element needs on it, over and above the app's own."""
    App.objects.create(slug="cases", name="Cases", app_url="https://cases.example/",
                       api_url="https://cases.example", embed_url="https://cases.example/embed/activity.js")
    (tmp_path / "home.json").write_text(json.dumps({"title": "Home", "cards": [
        {"id": "feed", "w": 12, "x": 0, "y": 0, "section": "dashboard/activity_all.html"},
        {"id": "cases_activity", "in_section": True, "tag": "rtv-activity", "app": "cases",
         "attrs": {"data-merge": "1"}},
    ]}))
    monkeypatch.setattr(cards, "DASHBOARDS", tmp_path)
    client.force_login(started)
    page = client.get("/").content.decode()
    assert '<rtv-activity data-app="https://cases.example/" data-merge="1" data-up="https://cases.example"></rtv-activity>' in page


def test_a_page_refuses_plugins_a_base_tag_and_frames(client, person):
    client.force_login(person)
    policy = client.get("/")["Content-Security-Policy"]
    for rule in ("object-src 'none'", "base-uri 'self'", "frame-ancestors 'none'"):
        assert rule in policy


def test_the_superuser_password_has_rules():
    from django.contrib.auth.password_validation import validate_password
    from django.core.exceptions import ValidationError
    with pytest.raises(ValidationError):
        validate_password("12345678")


def test_hsts_is_off_unless_asked(settings):
    assert settings.SECURE_HSTS_SECONDS == 0


def test_a_board_that_cannot_be_read_is_said_and_not_shown_as_empty(client, started, settings):
    cache.clear()
    settings.VOLKIT_TASK_BOARD_URL = "https://board.example"
    settings.VOLKIT_TASK_BOARD_PROJECT = "1"
    client.force_login(started)
    with mock.patch("urllib.request.urlopen", side_effect=OSError("down")):
        page = client.get("/").content.decode()
    assert "so its tasks may be missing" in page and 'data-board="down"' in page
    assert "No open work on the projects right now." not in page


def test_the_tick_is_drawn_only_where_it_meets_the_rail():
    """A name inside a card, or on a page too narrow for the rail, had a dash
    floating before it."""
    css = (Path(__file__).resolve().parents[1] / "dashboard" / "static" / "dashboard.css").read_text()
    ticks = re.findall(r"([^\n{}]*\.dash-band-title::(?:before|after)) \{", css)
    assert [t.strip() for t in ticks] == [".dash-band > .dash-band-title::before", ".dash-band > .dash-band-title::after"]
    # The rail goes at 1100px, and the ticks are inside the query for what is wider.
    wide = css.index("@media (min-width: 1101px) {")
    assert wide < css.index(ticks[0]) < css.index("\n}\n", wide)
    assert re.search(r"@media \(max-width: 1100px\) \{.*?\.dash-rail \{ display: none; \}", css, re.S)


def test_the_page_s_headings_go_down_one_level_at_a_time(client, editor, settings):
    """The page's name, then the bands, then the cards of a band. Every card has a
    heading, and no level is skipped."""
    settings.VOLKIT_CASES_URL = "https://cases.example"
    settings.VOLKIT_TASK_BOARD_URL = "https://board.example"
    client.force_login(editor)
    body = client.get("/").content.decode()
    page = re.sub(r"<dialog.*?</dialog>", "", body[body.index("<main"):body.index("</main>")], flags=re.S)
    heads = [(int(n), re.sub(r"<[^>]*>", "", said).strip())
             for n, said in re.findall(r"<h([1-6])[^>]*>(.*?)</h\1>", page, re.S)]
    assert heads[0][0] == 1 and [n for n, _ in heads].count(1) == 1
    for (before, _), (level, said) in zip(heads, heads[1:]):
        assert level <= before + 1, f"{said}: level {level} after level {before}"
    level = {said: n for n, said in heads}
    assert level["Getting started"] == level["Do this next"] == level["Upcoming events"] == 2
    assert level["Your certificates"] == level["Your team"] == level["Cases you follow"] == level["News"] == 3
    assert '<span class="card-title' not in page


def test_a_card_s_title_is_one_size():
    """A band's name is the section's size; every card's title is the card's size, in one rule."""
    css = (Path(__file__).resolve().parents[1] / "dashboard" / "static" / "dashboard.css").read_text()
    rule = re.search(r"\n(\.card-title, [^{]*)\{([^}]*)\}", css)
    assert "var(--theme-size-card-title)" in rule.group(2)
    for name in ("cert", "cases", "team", "ask", "events", "activity", "projects"):
        assert f".{name}-heading" in rule.group(1), name
        assert not re.search(r"\n\.%s-heading \{" % name, css), f"{name} has a size of its own"
