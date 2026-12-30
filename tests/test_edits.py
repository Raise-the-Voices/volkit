"""Two editors on one row: the second save is told, and writes nothing."""

import json
from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone

from dashboard.models import Event, ShareablePost, Task, TaskClaim

pytestmark = pytest.mark.django_db


@pytest.fixture
def editor(client):
    client.force_login(get_user_model().objects.create_user("ed", "ed@example.com", is_staff=True))
    return client


def task(**over):
    return {"title": "Call the school", "description": "One page.", "minutes": 20,
            "due_on": (timezone.localdate() + timedelta(days=9)).isoformat(), **over}


def event(**over):
    return {"title": "Open call", "url": "https://meet.example/a",
            "starts_at": (timezone.now() + timedelta(days=9)).isoformat(), **over}


def post(**over):
    return {"author": "Team", "handle": "", "summary": "Read this.", "facts": ["One"],
            "source_url": "https://social.example/1", **over}


CASES = [("/api/tasks/", task, "title", Task), ("/api/events/", event, "title", Event),
         ("/api/amplify/", post, "summary", ShareablePost)]


def send(client, method, url, body):
    return getattr(client, method)(url, json.dumps(body), content_type="application/json")


def make(client, url, body):
    made = send(client, "post", url, body)
    assert made.status_code == 201, made.content
    row = made.json()
    return f"{url}{str(row['id']).split(':')[-1]}/", row["version"]


@pytest.mark.parametrize("url,body,field,model", CASES)
def test_the_second_of_two_saves_is_a_conflict_and_the_first_stands(editor, url, body, field, model):
    row, version = make(editor, url, body())
    first = send(editor, "put", row, body(**{field: "The first editor's"}, version=version))
    assert first.status_code == 200, first.content
    second = send(editor, "put", row, body(version=version))
    assert second.status_code == 409
    assert "Someone changed this while you were editing" in second.json()["detail"]
    assert getattr(model.objects.get(), field) == "The first editor's"


@pytest.mark.parametrize("url,body,field,model", CASES)
def test_a_save_answers_the_version_the_next_one_is_sent_with(editor, url, body, field, model):
    row, version = make(editor, url, body())
    for words in ("One", "Two"):
        answer = send(editor, "put", row, body(**{field: words}, version=version))
        assert answer.status_code == 200, answer.content
        version = answer.json()["version"]


def test_the_list_gives_the_version_a_save_answered(editor):
    for url, body, name in (("/api/tasks/", task, "tasks"), ("/api/events/", event, "events"),
                            ("/api/amplify/", post, "posts")):
        _, version = make(editor, url, body())
        assert [row["version"] for row in editor.get(url).json()[name]] == [version]


def test_a_save_without_a_version_is_taken(editor):
    row, _ = make(editor, "/api/tasks/", task())
    assert send(editor, "put", row, task(title="No version")).status_code == 200


def test_a_claim_is_not_a_change(editor):
    row, version = make(editor, "/api/tasks/", task())
    TaskClaim.objects.create(task=Task.objects.get(), user=get_user_model().objects.get())
    assert send(editor, "put", row, task(title="Still mine", version=version)).status_code == 200


@pytest.mark.parametrize("wrong", [["a"], {"a": 1}, 7])
def test_a_version_that_is_not_one_is_a_conflict(editor, wrong):
    row, _ = make(editor, "/api/tasks/", task())
    assert send(editor, "put", row, task(version=wrong)).status_code == 409
