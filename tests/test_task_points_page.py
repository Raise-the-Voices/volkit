"""A task page says what the task is worth."""

import pytest

from dashboard.models import Task


@pytest.mark.parametrize("value,words", [(1, "Worth 1 point<"), (4, "Worth 4 points<")])
def test_the_task_page_says_what_it_is_worth(client, person, value, words):
    task = Task.objects.create(title="Write the report", description="It is short.", points=value)
    client.force_login(person)
    assert words in client.get(f"/tasks/{task.id}/").content.decode()
