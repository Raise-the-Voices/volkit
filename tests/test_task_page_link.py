"""A task's own link is called a link on its page: it need not be the task board."""

import re

import pytest

from dashboard.models import Task


@pytest.mark.django_db
def test_the_task_s_own_link_is_labelled_link_not_board(client, person):
    task = Task.objects.create(title="t", description="d", url="https://fund.example/leyla")
    client.force_login(person)
    html = client.get(f"/tasks/{task.id}/").content.decode()
    found = re.search(r'<span class="amp-source-label">([^<]*)</span> <a class="amp-source-link" href="([^"]*)"[^>]*>([^<]*)</a>', html)
    assert found.groups() == ("Link", "https://fund.example/leyla", "fund.example")


@pytest.mark.django_db
def test_a_task_with_no_link_has_no_label(client, person):
    task = Task.objects.create(title="t", description="d")
    client.force_login(person)
    assert "amp-source-label" not in client.get(f"/tasks/{task.id}/").content.decode()
