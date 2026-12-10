"""The "What happened" card, as a person finds it on the page.

The card is a section of the dashboard: the news and the person's own activity,
each in its own column, under one heading. Each hides itself when it has
nothing to show, and the card they are in hides with them.
"""

import json
import re
from pathlib import Path

import pytest
from django.contrib.auth import get_user_model
from django.test import override_settings

from dashboard.models import OnboardingState, PostShare, ShareablePost, Task, TaskClaim

STATIC = "dashboard/static"
HOME = Path(__file__).resolve().parents[1] / "dashboards" / "home.json"


def _rules(css):
    """The rules of a stylesheet: (selector, declarations), the first of each."""
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    found = {}
    for selector, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
        for name in selector.split(","):
            found.setdefault(name.strip(), dict(re.findall(r"([-\w]+)\s*:\s*([^;]+);", body)))
    return found


@pytest.fixture
def person(db):
    return get_user_model().objects.create_user(username="a@example.com", email="a@example.com")


def test_the_section_is_on_the_dashboard(client, person):
    OnboardingState.objects.create(user=person, done=["team-chat"])
    client.force_login(person)
    page = client.get("/").content.decode()
    assert 'data-card="activity-mine"' in page
    assert "Your activity" in page


@override_settings(VOLKIT_GHOST_URL="https://ghost.example", VOLKIT_GHOST_CONTENT_KEY="k")
def test_the_news_card_is_there_when_there_are_posts(client, person):
    """The news is a card of its own, and it is there when there is a source
    to read."""
    from django.core.cache import cache
    from unittest import mock
    cache.clear()
    posts = [{"title": "A new report", "url": "https://ghost.example/a/",
              "published_at": "2026-09-01T10:00:00.000Z"}]
    with mock.patch("ghost.client._get", return_value={"posts": posts}):
        client.force_login(person)
        page = client.get("/").content.decode()
    assert 'data-card="activity-news"' in page
    assert "<volkit-news" in page


def test_the_section_is_not_there_when_there_is_nothing(client, person):
    """Nothing new, nothing done: the section is not on the page."""
    client.force_login(person)
    page = client.get("/").content.decode()
    assert 'data-card="activity-news"' not in page
    assert 'data-card="activity-mine"' not in page
    assert "Your activity" not in page


def test_the_two_cards_share_a_row(client, person):
    """The news on the wide side of the row, the person's own activity on the
    narrow side beside it."""
    cards = json.loads(HOME.read_text())["cards"]
    widths = {c["id"]: c.get("w") for c in cards}
    assert widths["activity-news"] == 7
    assert widths["activity-mine"] == 5


@override_settings(VOLKIT_GHOST_URL="https://ghost.example", VOLKIT_GHOST_CONTENT_KEY="k")
def test_the_news_and_the_activity_are_beside_each_other(client, person):
    """They are read across: the news first, the person's own activity after
    it, on the same row."""
    from django.core.cache import cache
    from unittest import mock
    cache.clear()
    posts = [{"title": "A new report", "url": "https://ghost.example/a/",
              "published_at": "2026-09-01T10:00:00.000Z"}]
    OnboardingState.objects.create(user=person, done=["team-chat"])
    with mock.patch("ghost.client._get", return_value={"posts": posts}):
        client.force_login(person)
        page = client.get("/").content.decode()
    grid = page.index("<dashboard-grid")
    end = page.index("</dashboard-grid>")
    cards = re.findall(r'data-card="([^"]+)"', page[grid:end])
    news = cards.index("activity-news")
    mine = cards.index("activity-mine")
    assert mine == news + 1, "the two are not beside each other"


def test_the_persons_activity_column_is_there_when_they_have_done_something(client, person):
    OnboardingState.objects.create(user=person, done=["team-chat"])
    client.force_login(person)
    page = client.get("/").content.decode()
    assert "<volkit-my-activity" in page


def test_the_news_column_is_not_there_when_ghost_is_unset(client, person):
    """Ghost unset means no news: the column is not there, and no link to a
    page with nothing on it."""
    OnboardingState.objects.create(user=person, done=["team-chat"])
    client.force_login(person)
    page = client.get("/").content.decode()
    assert "<volkit-news" not in page
    assert "See everything →" not in page


@override_settings(VOLKIT_GHOST_URL="https://ghost.example", VOLKIT_GHOST_CONTENT_KEY="k")
def test_the_news_column_is_there_when_there_are_posts(client, person):
    from django.core.cache import cache
    from unittest import mock
    cache.clear()
    posts = [{"title": "A new report", "url": "https://ghost.example/a/",
              "published_at": "2026-09-01T10:00:00.000Z"}]
    with mock.patch("ghost.client._get", return_value={"posts": posts}):
        client.force_login(person)
        page = client.get("/").content.decode()
    assert "<volkit-news" in page
    assert "See everything →" in page
    assert "/d/activity/" in page


@override_settings(VOLKIT_GHOST_URL="https://ghost.example", VOLKIT_GHOST_CONTENT_KEY="k")
def test_ghost_down_does_not_break_the_page(client, person):
    from django.core.cache import cache
    from unittest import mock
    cache.clear()
    with mock.patch("ghost.client._get", side_effect=OSError):
        client.force_login(person)
        assert client.get("/").status_code == 200


def test_the_whole_feed_is_a_page_of_its_own(client, person):
    client.force_login(person)
    page = client.get("/d/activity/").content.decode()
    assert "What happened" in page
    assert "<volkit-news" in page
    assert "<volkit-my-activity" in page
    assert "See everything →" not in page


def test_the_two_columns_are_side_by_side(client, person):
    """On the feed page the news and the person's own activity are read
    across, not down: the times sit next to their own lines."""
    css = (Path(__file__).resolve().parents[1] / STATIC / "dashboard.css").read_text()
    rules = _rules(css)
    assert rules.get(".activity-all .activity-inner", {}).get("grid-template-columns"), \
        "the feed page does not put the two columns side by side"
    assert "one column" not in rules.get(".activity-all .activity-inner", {}).get(
        "grid-template-columns", ""), "the feed page stacks the columns"


def test_the_whole_feed_is_two_columns_wide(client, person):
    """The feed page is the whole feed, not a narrower card."""
    client.force_login(person)
    page = client.get("/d/activity/").content.decode()
    assert 'data-card="activity-all" data-w="12"' in page


def test_the_other_apps_component_is_in_the_news_column(client, person):
    """The other app's component is mounted in the news column, with its own
    backend and page on it, and it merges into the one list."""
    from dashboard.models import App
    App.objects.create(slug="cases", name="Cases", app_url="https://cases.example/",
                       api_url="https://cases.example",
                       embed_url="https://cases.example/embed/activity.js")
    client.force_login(person)
    page = client.get("/d/activity/").content.decode()
    assert '<rtv-activity data-app="https://cases.example/" data-merge="1" ' \
           'data-up="https://cases.example"></rtv-activity>' in page


def test_the_script_is_on_the_page(client, person):
    client.force_login(person)
    page = client.get("/").content.decode()
    assert "activity.js" in page


def test_the_persons_activity_reaches_the_page(client, person):
    task = Task.objects.create(title="Write the report", description="It is short.")
    TaskClaim.objects.create(user=person, task=task)
    client.force_login(person)
    body = client.get("/api/activity/mine/").json()
    assert body["entries"][0]["title"] == "Write the report"


def test_a_share_reaches_the_page(client, person):
    post = ShareablePost.objects.create(author="Nadia", summary="A case with no voice")
    PostShare.objects.create(user=person, post=post)
    client.force_login(person)
    body = client.get("/api/activity/mine/").json()
    assert body["entries"][0]["title"] == "A case with no voice"


def test_an_onboarding_step_reaches_the_page(client, person):
    OnboardingState.objects.create(user=person, done=["team-chat"])
    client.force_login(person)
    body = client.get("/api/activity/mine/").json()
    assert body["entries"][0]["title"] == "Join the team chat"


def test_the_classes_the_script_uses_are_styled():
    """A class the script puts on the page has a rule in the stylesheet."""
    from pathlib import Path
    js = (Path(__file__).resolve().parents[1] / STATIC / "activity.js").read_text()
    css = (Path(__file__).resolve().parents[1] / STATIC / "dashboard.css").read_text()
    for name in ("act-row", "act-row-news", "act-mark", "act-text", "act-title",
                 "act-detail", "act-when", "act-badge", "act-group",
                 "act-group-heading", "act-list"):
        assert name in js, "%s is not used by the script" % name
        assert re.search(r"\.%s\b" % re.escape(name), css), "%s has no rule" % name


def test_the_classes_the_templates_use_are_styled():
    """A class the template puts on the page has a rule in the stylesheet."""
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    css = (root / STATIC / "dashboard.css").read_text()
    for name in ("activity-section", "activity-head", "activity-head-text",
                 "activity-heading", "activity-sub", "activity-inner",
                 "activity-card", "activity-card-title", "activity-card-sub",
                 "activity-see-all", "activity-news", "activity-mine",
                 "activity-all"):
        assert re.search(r"\.%s\b" % re.escape(name), css), "%s has no rule" % name


def test_the_script_writes_no_size():
    """A size in the script is a size written out."""
    import re
    from pathlib import Path
    js = (Path(__file__).resolve().parents[1] / STATIC / "activity.js").read_text()
    sizes = re.findall(r"\d*\.?\d+(?:px|em|rem)\b", js)
    assert not sizes, f"activity.js writes a size: {sizes[0]}"


def test_the_script_writes_no_html():
    """No innerHTML: the data reaches the page as text."""
    from pathlib import Path
    js = (Path(__file__).resolve().parents[1] / STATIC / "activity.js").read_text()
    assert "innerHTML" not in js
    assert "insertAdjacentHTML" not in js


def test_the_component_renders_what_a_person_reads():
    """The component's own rendering: the groups, the order, and the hiding.

    Run in node, against a small stand-in for the browser's DOM."""
    import shutil
    import subprocess
    from pathlib import Path
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not here")
    script = Path(__file__).resolve().parent / "activity_dom_check.js"
    result = subprocess.run([node, str(script)], capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr
