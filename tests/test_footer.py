"""The page's footer: what the page is, and the places it goes to.

It is on every page. Its links are the nav places: the rows an admin writes
down, each a label and an address. A place with no address is left out, and
that is not an error."""

import re
from pathlib import Path

import pytest

from dashboard.footer import places
from dashboard.navtools import row
from dashboard.models import NavPlace, ShareablePost

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / "dashboard" / "templates" / "dashboard" / "_footer.html"
CSS = ROOT / "dashboard" / "static" / "dashboard.css"

# The places a fresh deploy gets, from deploy/seed.json.
SEED = [
    ("Handbook", "https://help.raisethevoices.org/onboarding/"),
    ("Tasks", "https://tasks.raisethevoices.org/"),
    ("Cases", "https://cases.raisethevoices.org/"),
    ("RTV site", "https://raisethevoices.org/"),
]


@pytest.fixture
def places_rows(db):
    """The nav places a fresh deploy gets."""
    for i, (label, url) in enumerate(SEED):
        NavPlace.objects.create(label=label, url=url, order=i)


def test_the_footer_is_on_every_page(client, started, places_rows):
    """The footer is the page's own chrome: it is on every page."""
    landing = client.get("/").content.decode()
    assert '<footer class="site-footer page">' in landing

    # The sign-in page hands over to the sign-in provider, so it is asked for
    # with an error: that is the way it renders.
    login = client.get("/auth/login/?error=1").content.decode()
    assert '<footer class="site-footer page">' in login

    client.force_login(started)
    dashboard = client.get("/").content.decode()
    assert '<footer class="site-footer page">' in dashboard

    post = ShareablePost.objects.create(author="Leyla A.", summary="A case that needs a voice.")
    page = client.get(f"/amplify/{post.id}/").content.decode()
    assert '<footer class="site-footer page">' in page


def test_the_footer_says_what_the_page_is(client, places_rows):
    """It says what the page is, and where the facts come from."""
    body = client.get("/").content.decode()
    assert "Raise the Voices · Volunteer Workspace" in body
    assert "Private case records stay in the cases app." in body


def test_the_footer_carries_a_leaf_by_its_name(client, places_rows):
    """The one mark that says what this workspace is, beside the name."""
    body = client.get("/").content.decode()
    assert 'class="footer-leaf"' in body


def test_the_leaf_is_not_read_out(client, places_rows):
    """A mark of the workspace's own carries no words, so it is not read."""
    body = client.get("/").content.decode()
    assert '<span class="footer-leaf" aria-hidden="true">' in body


def test_the_leaf_stands_still(client, places_rows):
    """A mark that moved would pull the eye off the footer's own words, which
    are about where the facts come from."""
    rules = re.sub(r"/\*.*?\*/", "", CSS.read_text(), flags=re.S)
    leaf = re.search(r"\.footer-leaf\s*\{([^}]*)\}", rules)
    assert leaf, "the footer's leaf has no rule"
    for decl in re.findall(r"([^;{}]+);", leaf.group(1)):
        assert "animation" not in decl, f"the leaf moves: {decl.strip()!r}"
        assert "transition" not in decl, f"the leaf moves: {decl.strip()!r}"


def test_the_footer_links_to_the_places_that_are_configured(client, places_rows):
    """One link per place, with the label and the address as they are written down."""
    body = client.get("/").content.decode()
    for label, url in SEED:
        assert f'href="{url}"' in body, f"the footer does not link to {label}"
        assert f">{label}</a>" in body, f"the footer does not name {label}"


def test_a_place_with_no_address_is_left_out(client, db):
    """An unset place means off, never an error."""
    NavPlace.objects.create(label="Nowhere", url="", order=0)
    NavPlace.objects.create(label="Tasks", url="https://tasks.example/", order=1)
    body = client.get("/").content.decode()
    assert "Nowhere" not in body
    assert "Tasks" in body


def test_a_place_with_no_name_is_left_out(rf, db):
    NavPlace.objects.create(label="", url="https://tasks.example/", order=0)
    assert places(rf.get("/")) == []


def test_a_path_on_this_app_becomes_an_address_on_this_host(rf, db):
    """A path on this app is made absolute, so the link is right on whatever host
    the page is answered on: the shared post's page is read from other hosts."""
    NavPlace.objects.create(label="Home", url="/", order=0)
    assert places(rf.get("/"))[0]["url"] == "http://testserver/"


def test_an_address_that_is_already_absolute_is_left_as_it_is(rf, db):
    NavPlace.objects.create(label="Tasks", url="https://tasks.example/", order=0)
    assert places(rf.get("/"))[0]["url"] == "https://tasks.example/"


def test_a_place_at_the_root_of_a_site_gets_its_slash(rf, db):
    """The rule the nav bar uses, used here too: one address is one address."""
    NavPlace.objects.create(label="Tasks", url="https://tasks.example", order=0)
    assert places(rf.get("/"))[0]["url"] == "https://tasks.example/"


def test_the_places_come_in_the_order_the_admin_wrote_them(rf, db):
    """The rows have their own order; the footer follows it."""
    for i, (label, url) in enumerate(reversed(SEED)):
        NavPlace.objects.create(label=label, url=url, order=i)
    assert [p["label"] for p in places(rf.get("/"))] == [label for label, _ in reversed(SEED)]


def test_the_footer_names_no_host_of_its_own():
    """The links are the configured addresses, not hostnames written into the page."""
    template = TEMPLATE.read_text()
    assert "raisethevoices.org" not in template
    assert "http" not in template

    rules = re.sub(r"/\*.*?\*/", "", CSS.read_text(), flags=re.S)
    assert "raisethevoices.org" not in rules


def test_the_footer_uses_the_page_s_own_width():
    """The width is the page's own rule, written once: the footer carries it."""
    assert 'class="site-footer page"' in TEMPLATE.read_text()


def test_the_footer_s_rules_name_the_theme():
    """Every colour and size in the footer's rules is the theme's."""
    theme = (ROOT / "dashboard" / "static" / "embed" / "theme.css").read_text()
    tokens = set(re.findall(r"--[\w-]+\s*:", theme))
    css = CSS.read_text()
    start = css.index(".site-footer")
    for name in re.findall(r"var\((--[\w-]+)\)", css[start:]):
        assert f"{name}:" in tokens, f"{name} is not in the theme"


# --- The site's own pages: about and privacy ---

ABOUT = "https://site.example/about/"
PRIVACY = "https://site.example/privacy/"


def test_the_sites_own_pages_are_off_when_unset(client, db):
    body = client.get("/").content.decode()
    assert "About &amp; contact" not in body and "Privacy" not in body
    assert 'aria-label="About this site"' not in body


def test_each_of_the_sites_own_pages_shows_on_its_own(client, db, settings):
    settings.VOLKIT_ABOUT_URL = ABOUT
    body = client.get("/").content.decode()
    assert f'<a class="footer-place" href="{ABOUT}">About &amp; contact</a>' in body
    assert "Privacy" not in body
    settings.VOLKIT_PRIVACY_URL = PRIVACY
    assert f'<a class="footer-place" href="{PRIVACY}">Privacy</a>' in client.get("/").content.decode()


@pytest.mark.parametrize("url", ["http://site.example/about/", "javascript:alert(1)", "/about/", "about"])
def test_a_page_that_is_not_https_is_left_out(client, db, settings, url):
    settings.VOLKIT_ABOUT_URL = settings.VOLKIT_PRIVACY_URL = url
    assert 'aria-label="About this site"' not in client.get("/").content.decode()


def test_the_sites_own_pages_are_not_in_the_nav_bar(db, settings):
    settings.VOLKIT_ABOUT_URL, settings.VOLKIT_PRIVACY_URL = ABOUT, PRIVACY
    assert not {ABOUT, PRIVACY} & {place["url"] for place in row()}


# --- "Had a problem? Tell us" ---

FEEDBACK = "https://chat.example/archives/C1"
FEEDBACK_WORDS = "Had a problem? Tell us"


def test_a_signed_in_person_can_say_what_went_wrong(client, started, settings):
    """It opens a tab of its own, so the page the person is stuck on stays open."""
    settings.VOLKIT_FEEDBACK_URL = FEEDBACK
    client.force_login(started)
    link = re.search(rf"<a [^>]*>{re.escape(FEEDBACK_WORDS)}</a>", client.get("/").content.decode())
    assert link, "no feedback link"
    for part in (f'href="{FEEDBACK}"', 'target="_blank"', 'rel="noopener noreferrer"',
                 f'aria-label="{FEEDBACK_WORDS} (opens in a new tab)"'):
        assert part in link.group(0)


def test_a_visitor_gets_no_feedback_link(client, db, settings):
    settings.VOLKIT_FEEDBACK_URL = FEEDBACK
    post = ShareablePost.objects.create(author="Leyla A.", summary="A case that needs a voice.")
    for path in ("/", f"/amplify/{post.id}/"):
        assert FEEDBACK_WORDS not in client.get(path).content.decode()


@pytest.mark.parametrize("url", ["", "http://chat.example/", "javascript:alert(1)", "/chat/", "chat"])
def test_no_https_feedback_address_is_no_link(client, started, settings, url):
    settings.VOLKIT_FEEDBACK_URL = url
    client.force_login(started)
    body = client.get("/").content.decode()
    assert FEEDBACK_WORDS not in body
    # The group is there for a signed-in person now, and holds only "Your data".
    group = body[body.index('aria-label="About this site"'):]
    assert group[:group.index("</nav>")].count('class="footer-place"') == 1


def test_the_other_footer_links_stay_in_the_tab(client, started, places_rows, settings):
    settings.VOLKIT_ABOUT_URL, settings.VOLKIT_FEEDBACK_URL = ABOUT, FEEDBACK
    client.force_login(started)
    body = client.get("/").content.decode()
    footer = body[body.index("<footer"):body.index("</footer>")]
    assert footer.count('target="_blank"') == 1
    assert f'<a class="footer-place" href="{ABOUT}">About &amp; contact</a>' in footer
