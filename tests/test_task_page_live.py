"""The parts of a task's page a press changes.

The row of buttons reads the page again after a press and copies the text of
the parts marked `data-task-live`, so those parts are on the page whatever the
task's state is: a fact with nothing to say is there, empty and hidden."""

import re

import pytest
from django.utils import timezone

from dashboard.models import Task, TaskClaim
from conftest import EMBED
from sources import page_css



def live(html):
    """Each marked part of the page: its name, its text, and whether it (or the
    row of the fact it is in) is hidden."""
    parts = {}
    for row in re.finditer(r'<(div class="task-fact"|p class="task-status[^"]*")([^>]*)>(.*?)</(?:div|p)>', html, re.S):
        marked = re.search(r'data-task-live="([a-z]+)"[^>]*>(.*?)(?:</dd>|$)', row.group(2) + ">" + row.group(3), re.S)
        if marked:
            parts[marked.group(1)] = (" ".join(marked.group(2).split()), "hidden" in row.group(2))
    return parts


def page(client, task):
    return client.get(f"/tasks/{task.id}/").content.decode()


@pytest.mark.django_db
def test_a_free_task_keeps_the_reader_s_facts_on_the_page_hidden(client, person):
    task = Task.objects.create(title="t", description="d")
    client.force_login(person)
    parts = live(page(client, task))
    assert parts["status"] == ("Free. Nobody has taken this task on.", False)
    assert parts["until"] == ("", True)
    assert parts["took"] == ("", True)
    assert parts["finished"] == ("", True)


@pytest.mark.django_db
def test_each_press_changes_what_the_page_says_when_it_is_read_again(client, person):
    task = Task.objects.create(title="t", description="d")
    client.force_login(person)

    assert client.post(f"/api/tasks/{task.id}/claim/", **EMBED).status_code == 200
    parts = live(page(client, task))
    assert parts["status"] == ("You have this task.", False)
    # The server's clock is not the reader's, so a time says whose it is.
    assert parts["took"][0].endswith(" UTC") and not parts["took"][1]
    assert parts["until"][0].startswith("Yours until ") and not parts["until"][1]
    assert parts["last"] == ("", True)
    assert parts["finished"] == ("", True)

    assert client.post(f"/api/tasks/{task.id}/complete/", **EMBED).status_code == 200
    parts = live(page(client, task))
    assert parts["status"] == ("You finished this task.", False)
    assert parts["finished"][0].endswith(" UTC") and not parts["finished"][1]
    assert parts["until"] == ("", True)

    assert client.delete(f"/api/tasks/{task.id}/complete/", **EMBED).status_code == 204
    parts = live(page(client, task))
    assert parts["finished"] == ("", True)
    assert parts["took"][0] and not parts["took"][1]

    assert client.delete(f"/api/tasks/{task.id}/claim/", **EMBED).status_code == 204
    parts = live(page(client, task))
    assert parts["status"] == ("Free. Nobody has taken this task on.", False)
    assert parts["took"] == ("", True)


@pytest.mark.django_db
def test_the_element_is_given_everything_it_reads_again(client, person):
    """The names the element copies from a fresh page are the ones the page writes."""
    task = Task.objects.create(title="t", description="d", capacity=3,
                               due_on=timezone.localdate())
    TaskClaim.objects.create(user=person, task=task)
    client.force_login(person)
    html = page(client, task)
    tag = re.search(r"<volkit-task-actions(.*?)>", html, re.S).group(1)
    written = set(re.findall(r"data-([a-z-]+)=", tag)) - {"up", "task-id"}
    source = open("dashboard/static/task.js").read()
    names = re.search(r"var FACTS = \[(.*?)\];", source, re.S).group(1)
    read = {re.sub(r"[A-Z]", lambda m: "-" + m.group(0).lower(), name)
            for name in re.findall(r"'(\w+)'", names)}
    assert written == read


def test_a_hidden_fact_is_out_of_sight():
    """The row is a grid, and a grid shows a hidden element unless it is told not to."""
    css = page_css()
    assert ".task-fact[hidden] { display: none; }" in css


@pytest.mark.django_db
def test_no_template_comment_reaches_the_reader(client, person):
    """A `{# #}` comment that runs over a line is not a comment to Django: it
    is drawn as text. None is, on the page or in any template."""
    from pathlib import Path

    task = Task.objects.create(title="t", description="d")
    client.force_login(person)
    html = page(client, task)
    assert "{#" not in html and "#}" not in html
    root = Path(__file__).resolve().parent.parent
    for template in list(root.glob("dashboard/templates/**/*.html")) + list(root.glob("ghost/templates/**/*.html")):
        for number, line in enumerate(template.read_text().splitlines(), 1):
            assert line.count("{#") == line.count("#}"), f"{template.name}:{number}"
