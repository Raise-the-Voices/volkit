from unittest import mock

import pytest
from django.test import override_settings

from dashboard.session import EMAIL_VERIFIED

GHOST = {"VOLKIT_GHOST_URL": "https://ghost.example", "VOLKIT_GHOST_CONTENT_KEY": "k"}


def verified(client):
    session = client.session
    session[EMAIL_VERIFIED] = True
    session.save()


def test_team_articles_off_when_ghost_unset(client, person):
    client.force_login(person)
    assert client.get("/api/articles/team/").status_code == 404


@override_settings(**GHOST)
def test_team_articles_for_anyone_signed_in(client, person):
    posts = [{"title": "A", "url": "https://ghost.example/a/", "published_at": "2026-09-01"}]
    with mock.patch("ghost.client._get", return_value={"posts": posts}) as get:
        assert client.get("/api/articles/team/").status_code in (401, 403)
        client.force_login(person)
        r = client.get("/api/articles/team/?limit=99")
    assert r.status_code == 200 and r.json() == posts
    assert get.call_args[0][1]["limit"] == 4


@override_settings(**GHOST)
def test_ghost_down_hides_the_card(client, person):
    from django.core.cache import cache
    cache.clear()
    with mock.patch("ghost.client._get", side_effect=OSError):
        client.force_login(person)
        assert client.get("/api/articles/team/").status_code == 404


@override_settings(**GHOST)
def test_an_answer_we_cannot_read_hides_the_card(client, person):
    from django.core.cache import cache
    cache.clear()
    with mock.patch("ghost.client._get", side_effect=ValueError):
        client.force_login(person)
        assert client.get("/api/articles/team/").status_code == 404


@override_settings(**GHOST)
def test_a_mistake_in_our_own_code_is_not_hidden_as_a_missing_card(client, person):
    """Only Ghost being down hides the card. Our own mistake is not a 404."""
    from django.core.cache import cache
    cache.clear()
    with mock.patch("ghost.client._get", side_effect=TypeError):
        client.force_login(person)
        with pytest.raises(TypeError):
            client.get("/api/articles/team/")


@override_settings(VOLKIT_GHOST_URL="https://ghost.example", VOLKIT_GHOST_ADMIN_KEY="abc:" + "00" * 32)
def test_my_articles_are_the_persons_own(client, person):
    answers = [{"users": [{"slug": "vee"}]},
               {"posts": [{"id": "p1", "title": "Draft", "status": "draft", "updated_at": "2026-09-20"}]}]
    with mock.patch("ghost.client._get", side_effect=answers) as get:
        client.force_login(person)
        verified(client)
        r = client.get("/api/articles/mine/")
    assert r.json() == [{"title": "Draft", "status": "draft", "updated_at": "2026-09-20",
                         "edit_url": "https://ghost.example/ghost/#/editor/post/p1"}]
    assert get.call_args_list[0][0][1]["filter"] == "email:'a@example.com'"
    assert get.call_args_list[1][0][1]["filter"] == "authors:vee"


@override_settings(VOLKIT_GHOST_URL="https://ghost.example", VOLKIT_GHOST_ADMIN_KEY="abc:" + "00" * 32)
def test_my_articles_need_a_verified_email(client, person):
    with mock.patch("ghost.client._get") as get:
        client.force_login(person)
        assert client.get("/api/articles/mine/").status_code == 404
    get.assert_not_called()


def test_home_shows_volkit_cards_and_cases_only_when_set(client, started):
    client.force_login(started)
    page = client.get("/").content
    assert b"Cases that need a voice" not in page
    assert b"<volkit-team-articles" in page and b"embed/volkit" in page
    with override_settings(VOLKIT_CASES_URL="https://cases.example"):
        assert b"Cases that need a voice" in client.get("/").content


RAW = {"posts": [
    {"id": "a" * 24, "title": "One", "url": "https://ghost.example/one/",
     "published_at": "2026-12-11T14:04:54.000+00:00", "visibility": "public",
     "custom_excerpt": "Own words", "excerpt": "From the body",
     "tags": [{"name": "Justice", "visibility": "public"}, {"name": "#internal", "visibility": "internal"}]},
    {"id": "b" * 24, "title": "Two", "url": "https://ghost.example/two/",
     "published_at": "2026-12-05T19:48:27.000+00:00", "visibility": "public",
     "custom_excerpt": None, "excerpt": "From the body", "tags": []},
]}


def test_public_posts_off_when_ghost_unset():
    from ghost import client
    with mock.patch("ghost.client._get") as get:
        assert client.public_posts(10) is None
    get.assert_not_called()


@override_settings(**GHOST)
def test_public_posts_ask_for_public_posts_with_tags_and_keep_what_a_post_needs():
    from django.core.cache import cache
    from ghost import client
    cache.clear()
    with mock.patch("ghost.client._get", return_value=RAW) as get:
        posts = client.public_posts(10)
    params = get.call_args[0][1]
    assert params["filter"] == "visibility:public" and params["include"] == "tags"
    assert params["limit"] == 10 and params["order"] == "published_at desc"
    assert posts[0] == {"id": "a" * 24, "title": "One", "url": "https://ghost.example/one/",
                        "published_at": "2026-12-11T14:04:54.000+00:00",
                        "excerpt": "Own words", "tags": ["Justice"]}
    assert posts[1]["excerpt"] == "From the body" and posts[1]["tags"] == []


@override_settings(**GHOST)
def test_public_posts_are_cached_for_five_minutes():
    from django.core.cache import cache
    from ghost import client
    cache.clear()
    with mock.patch("ghost.client._get", return_value=RAW) as get, \
            mock.patch.object(cache, "set", wraps=cache.set) as put:
        client.public_posts(10)
        client.public_posts(10)
    assert get.call_count == 1
    assert put.call_args[0][2] == 300


@override_settings(**GHOST)
def test_public_posts_leave_out_a_post_that_is_not_public():
    from django.core.cache import cache
    from ghost import client
    cache.clear()
    raw = {"posts": [{**RAW["posts"][0], "visibility": "members"}, RAW["posts"][1]]}
    with mock.patch("ghost.client._get", return_value=raw):
        assert [p["title"] for p in client.public_posts(10)] == ["Two"]


@override_settings(**GHOST)
def test_the_cached_read_never_calls_ghost():
    from django.core.cache import cache
    from ghost import client
    cache.clear()
    with mock.patch("ghost.client._get", return_value=RAW) as get:
        assert client.cached_public_posts(10) is None
        client.public_posts(10)
        assert [p["title"] for p in client.cached_public_posts(10)] == ["One", "Two"]
    assert get.call_count == 1
