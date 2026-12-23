"""What the signed-in person has done, and what is new.

Two lists, kept apart: the person's own doings (this app's tables only) and
the news (this app's own site posts, from Ghost)."""

import json
from unittest import mock

import pytest
from django.test import override_settings

from django.utils import timezone
from dashboard.onboarding import onboarding_list
from dashboard.models import OnboardingState, PostShare, ShareablePost, Task, TaskClaim

MINE = "/api/activity/mine/"
NEWS = "/api/news/"

GHOST = {"VOLKIT_GHOST_URL": "https://ghost.example", "VOLKIT_GHOST_CONTENT_KEY": "k"}


def test_signed_out_is_told_to_sign_in(client, db):
    assert client.get(MINE).status_code == 401
    assert client.get(NEWS).status_code == 401


# --- Your activity: this app's own tables, and nothing else. ---------------

def test_a_person_with_nothing_done_has_an_empty_list(client, person):
    client.force_login(person)
    assert client.get(MINE).json()["entries"] == []


def test_a_task_the_person_took_is_in_the_list(client, person):
    task = Task.objects.create(title="Write the report", description="It is short.",
                               team="Sudan team", url="https://cases.example/khalid")
    TaskClaim.objects.create(user=person, task=task)
    client.force_login(person)
    entries = client.get(MINE).json()["entries"]
    assert [e["kind"] for e in entries] == ["claimed"]
    assert entries[0]["title"] == "Write the report"
    assert entries[0]["detail"] == "Sudan team"
    assert entries[0]["url"] == "https://cases.example/khalid"
    assert entries[0]["occurred_at"]


def test_a_post_the_person_shared_is_in_the_list(client, person):
    post = ShareablePost.objects.create(author="Nadia", summary="A case with no voice",
                                        source_url="https://cases.example/khalid")
    PostShare.objects.create(user=person, post=post)
    client.force_login(person)
    entries = client.get(MINE).json()["entries"]
    assert [e["kind"] for e in entries] == ["shared"]
    assert entries[0]["title"] == "A case with no voice"
    assert entries[0]["detail"] == "Nadia"
    assert entries[0]["url"] == "https://cases.example/khalid"


def test_an_onboarding_step_the_person_ticked_is_in_the_list(client, person):
    OnboardingState.objects.create(user=person, done=["team-chat"])
    client.force_login(person)
    entries = client.get(MINE).json()["entries"]
    assert [e["kind"] for e in entries] == ["onboarding"]
    assert entries[0]["title"] == "Join the team chat"


def test_an_entry_says_what_kind_of_thing_it_was(client, person):
    """The card's badge shows this, so the card holds no words of its own."""
    task = Task.objects.create(title="Write the report", description="It is short.")
    TaskClaim.objects.create(user=person, task=task)
    client.force_login(person)
    entries = client.get(MINE).json()["entries"]
    assert entries[0]["label"] == "Claimed a task"


def test_every_kind_has_words(client, person):
    """Each kind this app sends says what it was, in words."""
    task = Task.objects.create(title="Write the report", description="It is short.")
    TaskClaim.objects.create(user=person, task=task)
    post = ShareablePost.objects.create(author="Nadia", summary="A case with no voice")
    PostShare.objects.create(user=person, post=post)
    OnboardingState.objects.create(user=person, done=["team-chat"])
    client.force_login(person)
    entries = client.get(MINE).json()["entries"]
    assert {e["kind"]: e["label"] for e in entries} == {
        "claimed": "Claimed a task",
        "shared": "Shared a post",
        "onboarding": "Completed a step",
    }


def test_one_persons_activity_is_not_anothers(client, person, other):
    task = Task.objects.create(title="Write the report", description="It is short.")
    TaskClaim.objects.create(user=other, task=task)
    client.force_login(person)
    assert client.get(MINE).json()["entries"] == []


def test_the_newest_thing_is_first(client, person):
    task = Task.objects.create(title="Write the report", description="It is short.")
    TaskClaim.objects.create(user=person, task=task)
    post = ShareablePost.objects.create(author="Nadia", summary="A case with no voice")
    PostShare.objects.create(user=person, post=post)
    client.force_login(person)
    entries = client.get(MINE).json()["entries"]
    assert [e["kind"] for e in entries] == ["shared", "claimed"]


def test_the_list_is_capped(client, person):
    for i in range(5):
        task = Task.objects.create(title=f"Task {i}", description="It is short.")
        TaskClaim.objects.create(user=person, task=task)
    client.force_login(person)
    assert len(client.get(MINE + "?limit=2").json()["entries"]) == 2


def test_a_bad_limit_does_not_break_the_list(client, person):
    client.force_login(person)
    assert client.get(MINE + "?limit=not-a-number").status_code == 200


# --- News: this app's own site posts, read from Ghost. --------------------

def test_the_news_is_off_when_ghost_is_unset(client, person):
    client.force_login(person)
    assert client.get(NEWS).status_code == 404


@override_settings(**GHOST)
def test_a_published_post_is_in_the_news(client, person):
    from django.core.cache import cache
    cache.clear()
    posts = [{"title": "A new report", "url": "https://ghost.example/a/",
              "published_at": "2026-09-01T10:00:00.000Z"}]
    with mock.patch("ghost.client._get", return_value={"posts": posts}):
        client.force_login(person)
        entries = client.get(NEWS).json()["entries"]
    assert entries == [{"kind": "post", "id": "post-https://ghost.example/a/",
                        "title": "A new report", "detail": "",
                        "url": "https://ghost.example/a/",
                        "occurred_at": "2026-09-01T10:00:00.000Z"}]


@override_settings(**GHOST)
def test_a_post_without_a_link_is_left_out(client, person):
    from django.core.cache import cache
    cache.clear()
    posts = [{"id": "p1", "title": "No link", "url": "http://insecure.example/a/",
              "published_at": "2026-09-01T10:00:00.000Z"}]
    with mock.patch("ghost.client._get", return_value={"posts": posts}):
        client.force_login(person)
        assert client.get(NEWS).json()["entries"] == []


@override_settings(**GHOST)
def test_a_post_without_a_time_is_left_out(client, person):
    from django.core.cache import cache
    cache.clear()
    posts = [{"id": "p1", "title": "No time", "url": "https://ghost.example/a/",
              "published_at": None}]
    with mock.patch("ghost.client._get", return_value={"posts": posts}):
        client.force_login(person)
        assert client.get(NEWS).json()["entries"] == []


@override_settings(**GHOST)
def test_ghost_down_is_said_and_not_read_as_unset(client, person):
    from django.core.cache import cache
    cache.clear()
    with mock.patch("ghost.client._get", side_effect=OSError):
        client.force_login(person)
        assert client.get(NEWS).status_code == 503
        # Kept as failed for 30 seconds: still "down", not "not set up".
        assert client.get(NEWS).status_code == 503


@override_settings(**GHOST)
def test_a_mistake_in_our_own_code_is_not_hidden_as_missing_news(client, person):
    """Only Ghost being down hides the card. Our own mistake is not a 404."""
    from django.core.cache import cache
    cache.clear()
    with mock.patch("ghost.client._get", side_effect=TypeError):
        client.force_login(person)
        with pytest.raises(TypeError):
            client.get(NEWS)


def test_a_step_keeps_the_time_it_was_ticked(client, person):
    client.force_login(person)
    step = onboarding_list()[0][0]["id"]
    body = {"step": step, "done": True}
    client.post("/api/me/onboarding/", body, content_type="application/json")
    first = client.get(MINE).json()["entries"][0]["occurred_at"]
    client.post("/api/me/tour/")
    client.post("/api/me/onboarding/", body, content_type="application/json")
    assert client.get(MINE).json()["entries"][0]["occurred_at"] == first


def test_a_finished_task_is_in_the_list_and_links_to_its_page(client, person):
    task = Task.objects.create(title="Call", description="Short.")
    claim = TaskClaim.objects.create(user=person, task=task)
    TaskClaim.objects.filter(pk=claim.pk).update(completed_at=timezone.now(), points=1)
    client.force_login(person)
    entries = client.get(MINE).json()["entries"]
    assert [e["kind"] for e in entries] == ["done", "claimed"]
    assert {e["url"] for e in entries} == {f"http://testserver/tasks/{task.id}/"}
