"""How long a task takes is always a number: a missing one is the model's, a null is refused."""

import json

import pytest

from conftest import EMBED
from dashboard.models import Task

BODY = {"title": "t", "description": "d", "tags": [], "due_on": "2099-01-01"}


@pytest.mark.parametrize("method", ["post", "put"])
def test_no_minutes_at_all_is_refused_in_words_and_not_a_crash(client, editor, method):
    task = Task.objects.create(title="t", description="d")
    client.force_login(editor)
    url = "/api/tasks/" if method == "post" else f"/api/tasks/{task.id}/"
    answer = getattr(client, method)(url, json.dumps({**BODY, "minutes": None}),
                                     content_type="application/json", **EMBED)
    assert answer.status_code == 400 and "minutes" in answer.json()


def test_minutes_left_out_are_the_models_own(client, editor):
    client.force_login(editor)
    answer = client.post("/api/tasks/", json.dumps(BODY), content_type="application/json", **EMBED)
    assert answer.status_code == 201 and answer.json()["minutes"] == Task._meta.get_field("minutes").default
