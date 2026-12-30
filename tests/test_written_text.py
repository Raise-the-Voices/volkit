"""The fields a person writes words in. How the written text looks on the page is in
tests/browser/test_text_direction.py."""

import re
from pathlib import Path

TEMPLATES = Path(__file__).resolve().parents[1] / "dashboard" / "templates"


def test_every_field_for_words_reads_both_ways():
    """A text field or a text box says dir="auto", so Arabic is typed from the right. A list of
    emails and a text that is only read do not need it."""
    fields = [tag for path in sorted(TEMPLATES.rglob("*.html"))
              for tag in re.findall(r'<textarea[^>]*>|<input[^>]*type="text"[^>]*>', path.read_text())]
    assert len(fields) > 10
    assert [f for f in fields if 'dir="auto"' not in f and 'name="emails"' not in f and "readonly" not in f] == []
