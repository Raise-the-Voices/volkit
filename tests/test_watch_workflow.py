"""The watch on the live site looks for words that are on the front page.

Words that were changed on the page and not in the workflow would be an alarm every
15 minutes about a site that is up."""

import re
from pathlib import Path

WATCH = Path(__file__).resolve().parent.parent / ".github" / "workflows" / "watch.yml"


def test_the_words_it_looks_for_are_on_the_front_page(client, db):
    words = re.search(r"^ +WORDS: (.+)$", WATCH.read_text(), re.M).group(1)
    page = client.get("/")
    assert page.status_code == 200
    assert words in page.content.decode()


def test_a_missing_page_does_not_carry_the_words(client, db):
    words = re.search(r"^ +WORDS: (.+)$", WATCH.read_text(), re.M).group(1)
    assert words not in client.get("/nope").content.decode()
