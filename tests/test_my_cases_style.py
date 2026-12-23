"""The look of <rtv-my-cases>, the cases app's "Cases you follow" component.
The markup is the cases app's; the rules are VolKit's, in dashboard.css."""
import re
from pathlib import Path

CSS = (Path(__file__).resolve().parents[1] / "dashboard" / "static" / "dashboard.css").read_text()
START = "rtv-my-cases { display: block;"
END = ".my-cases-list ~ .my-cases-find:hover"

# The class names that are the contract with the cases app
# (docs/cases-card-contract.md).
CONTRACT = ("my-cases-list", "my-cases-row", "my-cases-name", "my-cases-status",
            "my-cases-stale", "my-cases-dot", "my-cases-renew", "my-cases-warn",
            "my-cases-serious", "my-cases-empty", "my-cases-find")
# my-cases-ok is the default look of the days and the dot, so it has no rule.


def block():
    start = CSS.index(START)
    end = CSS.index(END, start)
    return CSS[start:CSS.index("\n", end)]


def test_the_hidden_component_stays_hidden():
    """The component hides itself with `hidden`; a display of its own would
    show it again."""
    assert re.search(r"rtv-my-cases\[hidden\]\s*\{\s*display:\s*none;?\s*\}", CSS)
    assert re.search(r"rtv-my-cases\s*\{[^}]*display:\s*block", CSS)


def test_the_card_has_its_own_container():
    assert re.search(r"rtv-my-cases\s*\{[^}]*container-name:\s*mycases", CSS)
    assert "@container mycases (min-width: 520px)" in CSS


def test_every_class_of_the_contract_is_styled():
    css = block()
    for name in CONTRACT:
        assert f".{name}" in css, f".{name} has no rule"


def test_the_new_block_writes_no_colour_and_no_size_of_its_own():
    """A colour or a size written here is a second place to change it. The one
    thing a rule may write out is the width of a container query."""
    css = re.sub(r"/\*.*?\*/", "", block(), flags=re.S)
    css = re.sub(r"@container[^{]*", "", css)
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b", css), "a hex colour"
    assert not re.search(r"\b(?:rgba?|hsla?)\s*\(", css), "an rgb or hsl colour"
    assert not re.search(r"(?<![\w-])\d*\.?\d+(?:px|rem|em|pt)\b", css), "a size in px, rem, em or pt"
