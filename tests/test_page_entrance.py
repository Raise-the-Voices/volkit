"""The page coming in: the pieces that have to hold together.

The page is held behind a placeholder until its cards have answered, then the
cards come in together. The parts are in four files; each names the same
things, and a name that drifts in one of them leaves a page that never shows.
"""

import json
import re
from pathlib import Path

from dashboard import cards
from dashboard.models import App
from sources import page_css

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "dashboard" / "static"
TEMPLATES = ROOT / "dashboard" / "templates" / "dashboard"
CSS = page_css()
ELEMENT = (STATIC / "embed" / "grid" / "element.js").read_text()
GRID_CSS = (STATIC / "embed" / "grid" / "grid.css").read_text()
THEME = (STATIC / "embed" / "theme.css").read_text()


def test_the_grid_is_pending_when_the_page_is_sent(client, started):
    client.force_login(started)
    body = client.get("/").content.decode()
    assert 'data-state="pending"' in body
    assert '<div class="dash-boot" aria-hidden="true">' in body


def test_the_placeholder_has_one_card_beside_three():
    page = (TEMPLATES / "dashboard.html").read_text()
    side = re.search(r'dash-boot-side">(.*?)</div>', page, re.S).group(1)
    main = re.search(r'dash-boot-main">(.*?)</div>', page, re.S).group(1)
    assert side.count("_boot_card.html") == 1
    assert main.count("_boot_card.html") == 3


def test_the_placeholder_card_is_bars_and_no_words():
    card = (TEMPLATES / "_boot_card.html").read_text()
    assert "vk-bar-title" in card
    assert card.count('class="vk-bar') >= 5
    card = re.sub(r"{% comment %}.*?{% endcomment %}", "", card, flags=re.S)
    text = re.sub(r"{%.*?%}|<[^>]*>", "", card, flags=re.S).strip()
    assert text == "", "the placeholder says something"


def test_the_grid_says_when_it_is_ready():
    """CSS holds the page while data-state is pending; the grid sets it to ready."""
    assert "dataset.state = 'pending'" in ELEMENT
    assert ELEMENT.count("dataset.state = 'ready'") == 2, \
        "ready is set when the cards come in and when the grid could not load"


def test_the_page_lets_go_on_its_own():
    """A card that never answers must not hold the page: the hold ends by the
    clock in the stylesheet, whatever the script does."""
    assert "animation: dash-unmask 0s linear var(--theme-boot-limit) forwards" in CSS
    assert "animation: dash-boot-gone 0s linear var(--theme-boot-limit) forwards" in CSS
    assert "--theme-boot-limit" in THEME


def test_the_hold_is_for_a_page_with_scripting():
    hidden = CSS.index('body:has(dashboard-grid[data-state="pending"])')
    opened = CSS.rindex("@media (scripting: enabled)", 0, hidden)
    assert "\n}" not in CSS[opened:hidden], "the hold is outside the scripting query"


def test_the_coming_in_is_left_out_for_less_motion():
    assert "@media (scripting: enabled) and (prefers-reduced-motion: no-preference)" in CSS
    assert "prefers-reduced-motion: reduce" in GRID_CSS


def test_the_grid_and_the_page_read_the_same_tokens():
    for name in ("--theme-duration-enter", "--theme-stagger", "--theme-enter-distance",
                 "--theme-boot-limit", "--theme-height-boot"):
        assert re.search(re.escape(name) + r":", THEME), f"{name} is not in the theme"
        assert name in CSS or name in GRID_CSS, f"nothing reads {name}"


def test_the_grid_waits_no_longer_than_the_page_does():
    """The script's wait is shorter than the stylesheet's hold, so the cards
    come in before the placeholder lets go."""
    wait = int(re.search(r"var SETTLE_MAX = (\d+);", ELEMENT).group(1))
    hold = float(re.search(r"--theme-boot-limit: ([\d.]+)s", THEME).group(1)) * 1000
    assert wait < hold


def test_another_app_s_component_is_marked_for_the_wait(client, started, tmp_path, monkeypatch):
    """The page does not wait long for a script that is not its own, so the page
    says which cards those are: an app's, and a library's."""
    App.objects.create(slug="lib", name="Lib", app_url="https://lib.example/",
                       api_url="https://lib.example/", embed_url="https://lib.example/a.js")
    (tmp_path / "home.json").write_text(json.dumps({"title": "Home", "cards": [
        {"id": "app", "w": 6, "title": "A", "tag": "lib-a", "app": "lib"},
        {"id": "library", "w": 6, "title": "B", "tag": "lib-b", "script": "https://lib.example/b.js"},
        {"id": "own", "w": 12, "title": "C", "tag": "volkit-c", "script": "embed/volkit.js"},
    ]}))
    monkeypatch.setattr(cards, "DASHBOARDS", tmp_path)
    client.force_login(started)
    body = client.get("/").content.decode()
    assert 'data-card="app" data-w="6" data-outside>' in body
    assert 'data-card="library" data-w="6" data-outside>' in body
    assert 'data-card="own" data-w="12">' in body


def test_a_component_still_on_its_way_is_not_called_down():
    """The line holds its room, so nothing jumps, and says it only after a while.
    A component that hid itself has answered: its line shows at once."""
    line = ":not(:defined) + .app-down { visibility: hidden; animation: dash-unmask 0s linear var(--theme-wait-app) forwards; }"
    assert line in CSS
    assert "[hidden] + .app-down { visibility" not in CSS
