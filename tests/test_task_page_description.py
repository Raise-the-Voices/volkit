"""A task's description keeps its lines on the task's own page."""

import re

import pytest

from dashboard.models import Task

WORDS = "Read the brief.\n\nThen:\n- note the sources\n- write two lines\n\nSee https://example.org/brief <b>now</b>"


def rule(selector):
    """The declarations of the rules that name the selector, in dashboard.css."""
    css = open("dashboard/static/dashboard.css").read()
    return " ".join(body for names, body in re.findall(r"^([^{}\n/]+)\{([^}]*)\}", css, re.M)
                    if selector in [n.strip() for n in names.split(",")])


@pytest.mark.django_db
def test_the_page_writes_the_description_with_its_line_breaks(client, person):
    task = Task.objects.create(title="t", description=WORDS)
    client.force_login(person)
    html = client.get(f"/tasks/{task.id}/").content.decode()
    written = re.search(r'<p class="task-desc">(.*?)</p>', html, re.S).group(1)
    assert written.count("\n") == WORDS.count("\n")
    assert "Read the brief.\n\nThen:\n- note the sources\n- write two lines\n\n" in written


@pytest.mark.django_db
def test_the_description_stays_text_and_its_addresses_are_links(client, person):
    """No markup is made of the words: a tag is escaped. Only a web address is a link."""
    task = Task.objects.create(title="t", description=WORDS)
    client.force_login(person)
    html = client.get(f"/tasks/{task.id}/").content.decode()
    written = re.search(r'<p class="task-desc">(.*?)</p>', html, re.S).group(1)
    assert "&lt;b&gt;now&lt;/b&gt;" in written
    assert "<br" not in written
    assert written.count("<a ") == 1
    assert ('<a href="https://example.org/brief" target="_blank" rel="noopener noreferrer">'
            "https://example.org/brief</a>") in written


def test_only_a_web_address_becomes_a_link():
    from dashboard.templatetags.dashboard_tags import linked

    assert linked("no address here") == "no address here"
    assert linked(None) == ""
    # The full stop ends the sentence, not the address.
    assert linked("See https://example.org/a.") == (
        'See <a href="https://example.org/a" target="_blank" rel="noopener noreferrer">'
        "https://example.org/a</a>.")
    # Nothing but http and https, and nothing that is not an address.
    for words in ("javascript:alert(1)", "mailto:a@example.org", "ftp://example.org/x", "https://", "http:///x"):
        assert "<a" not in linked(words), words
    # What is written around and inside an address cannot leave the link.
    made = linked('<script>x</script> https://example.org/?q=1&r=2"onmouseover="x')
    assert "<script>" not in made and "&lt;script&gt;" in made
    assert 'href="https://example.org/?q=1&amp;r=2"' in made
    assert "&quot;onmouseover=&quot;x" in made and made.count("<a ") == 1


def test_the_page_and_the_list_keep_the_lines_by_one_rule():
    """`pre-line`: a line break is a line break, and a run of spaces is one space."""
    assert "white-space: pre-line" in rule(".task-desc")
    assert "white-space: pre-line" in rule(".next-task-why")
    # Written once, for both.
    assert open("dashboard/static/dashboard.css").read().count(
        ".next-task-why, .task-desc { white-space: pre-line; }") == 1
