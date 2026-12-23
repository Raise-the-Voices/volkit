"""Ghost answering 200 with something this app did not expect: the page and the endpoints
stay up, one bad post is left out, and an answer that is not posts is a failed read."""

import http.client
import logging
from unittest import mock

import pytest

from dashboard.session import EMAIL_VERIFIED
from ghost import client as ghost

AMPLIFY, NEWS = "/api/amplify/", "/api/news/"
TEAM, MINE = "/api/articles/team/", "/api/articles/mine/"

GOOD = {"id": "a" * 24, "title": "Good", "url": "https://ghost.example/good/", "status": "published",
        "published_at": "2026-12-11T14:04:54.000+00:00", "updated_at": "2026-12-11T14:04:54.000+00:00",
        "visibility": "public", "excerpt": "Words", "custom_excerpt": None, "tags": []}

# Not posts at all, whatever is in them.
NOT_POSTS = [["x"], None, "text", 7, {}, {"posts": None}, {"posts": "text"}, {"posts": {"a": 1}},
             {"posts": ["text", 7, None]}]

# One post that cannot be read, beside a good one.
BAD_POSTS = [None, "text", ["x"], {}] + [
    {k: v for k, v in GOOD.items() if k != name} for name in ("title", "url", "published_at")] + [
    {**GOOD, name: value} for name in ("title", "url", "published_at") for value in (None, 7, ["x"], "")] + [
    {**GOOD, "published_at": "2026-13-45T10:00:00Z"}, {**GOOD, "published_at": "yesterday"}]


@pytest.fixture
def reader(client, started, settings):
    """Someone signed in, on a site where both of Ghost's APIs are set."""
    settings.VOLKIT_GHOST_URL = "https://ghost.example"
    settings.VOLKIT_GHOST_CONTENT_KEY = "k"
    settings.VOLKIT_GHOST_ADMIN_KEY = "abc:" + "00" * 32
    client.force_login(started)
    session = client.session
    session[EMAIL_VERIFIED] = True
    session.save()
    return client


def says(data):
    return mock.patch("ghost.client._get", return_value=data)


@pytest.mark.parametrize("data", NOT_POSTS)
@pytest.mark.parametrize("path, status", [("/", 200), (AMPLIFY, 200), (NEWS, 503), (TEAM, 503)])
def test_an_answer_that_is_not_posts_is_a_failed_read_and_is_kept(reader, data, path, status):
    with says(data) as get:
        assert reader.get(path).status_code == status
        assert ghost.content_down()
        assert reader.get(path).status_code == status
    assert get.call_count == 1


@pytest.mark.parametrize("bad", BAD_POSTS)
def test_a_post_that_cannot_be_read_is_left_out_and_the_rest_show(reader, bad):
    with says({"posts": [bad, GOOD]}):
        assert reader.get("/").status_code == 200
        assert [p["title"] for p in reader.get(AMPLIFY).json()["posts"]] == ["Good"]
        assert [e["title"] for e in reader.get(NEWS).json()["entries"]] == ["Good"]
        assert [p["title"] for p in reader.get(TEAM).json()] == ["Good"]


def test_a_post_with_no_id_cannot_be_shared_so_amplify_leaves_it_out(reader):
    with says({"posts": [{**GOOD, "id": None}, GOOD]}):
        assert len(reader.get(AMPLIFY).json()["posts"]) == 1


@pytest.mark.parametrize("tags, facts", [
    (None, []), ("text", []), (7, []), ({"name": "x"}, []),
    (["text", None, {"name": 7}, {"name": None}, {"name": "Justice"}], ["Justice"]),
])
def test_odd_tags_are_dropped_and_the_post_stays(reader, tags, facts):
    with says({"posts": [{**GOOD, "tags": tags}]}):
        [post] = reader.get(AMPLIFY).json()["posts"]
    assert post["facts"][1:] == facts


def test_an_odd_excerpt_is_no_excerpt(reader):
    with says({"posts": [{**GOOD, "custom_excerpt": ["x"], "excerpt": 7}]}):
        [post] = reader.get(AMPLIFY).json()["posts"]
    assert post["summary"] == "Good"


def test_what_is_left_out_is_logged_once_and_without_its_content(caplog, settings):
    settings.VOLKIT_GHOST_URL, settings.VOLKIT_GHOST_CONTENT_KEY = "https://ghost.example", "k"
    caplog.set_level(logging.DEBUG)
    with says({"posts": [{"title": "Private words"}, {"title": "Private words"}, GOOD]}):
        ghost.team_posts(4)
        ghost.team_posts(4)
    assert len(caplog.records) == 1 and "2 post(s)" in caplog.text
    assert "Private words" not in caplog.text


def test_an_answer_cut_short_is_a_failed_read(reader):
    """http.client's own errors are not OSErrors, so no caller would know them."""
    with mock.patch("urllib.request.urlopen", side_effect=http.client.IncompleteRead(b"{")):
        assert reader.get("/").status_code == 200
        assert reader.get(TEAM).status_code == 503


# --- The person's own posts, from the Admin API ---------------------------------

def admin(users, posts):
    return mock.patch("ghost.client._get", side_effect=lambda path, *a: users if "/users/" in path else posts)


USERS = {"users": [{"slug": "vee"}]}


@pytest.mark.parametrize("users", [None, ["x"], {}, {"users": None}, {"users": "text"}, {"users": ["text"]},
                                   {"users": [{}]}, {"users": [{"slug": None}]}])
def test_a_ghost_user_that_cannot_be_read_is_a_503(reader, users):
    with admin(users, {"posts": [GOOD]}):
        assert reader.get(MINE).status_code == 503


@pytest.mark.parametrize("data", NOT_POSTS)
def test_my_posts_that_are_not_posts_are_a_503(reader, data):
    with admin(USERS, data):
        assert reader.get(MINE).status_code == 503


@pytest.mark.parametrize("bad", [None, "text", {}] + [
    {**GOOD, name: value} for name in ("id", "status", "updated_at") for value in (None, 7, ["x"])])
def test_one_of_my_posts_that_cannot_be_read_is_left_out(reader, bad):
    with admin(USERS, {"posts": [bad, GOOD]}):
        assert {p["title"] for p in reader.get(MINE).json()} == {"Good"}


@pytest.mark.parametrize("title", [None, "", 7])
def test_a_draft_with_no_title_is_still_the_persons_own(reader, title):
    """The card calls it "(untitled)"; it is not left out."""
    with admin(USERS, {"posts": [{**GOOD, "status": "draft", "title": title, "url": None}]}):
        assert reader.get(MINE).json()[0]["title"] == ""
