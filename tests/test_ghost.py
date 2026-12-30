from unittest import mock
from urllib.error import HTTPError

import pytest
from django.core.cache import cache
from django.test import override_settings

from dashboard.session import EMAIL_VERIFIED
from ghost import client as ghost_client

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
def test_ghost_down_is_a_503(client, person):
    from django.core.cache import cache
    cache.clear()
    with mock.patch("ghost.client._get", side_effect=OSError):
        client.force_login(person)
        assert client.get("/api/articles/team/").status_code == 503


@override_settings(**GHOST)
def test_an_answer_we_cannot_read_is_a_503(client, person):
    from django.core.cache import cache
    cache.clear()
    with mock.patch("ghost.client._get", side_effect=ValueError):
        client.force_login(person)
        assert client.get("/api/articles/team/").status_code == 503


@override_settings(**GHOST)
def test_a_mistake_in_our_own_code_is_not_hidden_as_a_missing_card(client, person):
    """Only Ghost being down hides the card. Our own mistake is not a 404."""
    from django.core.cache import cache
    cache.clear()
    with mock.patch("ghost.client._get", side_effect=TypeError):
        client.force_login(person)
        with pytest.raises(TypeError):
            client.get("/api/articles/team/")


ADMIN = dict(VOLKIT_GHOST_URL="https://ghost.example", VOLKIT_GHOST_ADMIN_KEY="abc:" + "00" * 32)


def mine(client, person, posts, users=({"slug": "vee"},)):
    """What /api/articles/mine/ answers when Ghost's Admin API says `posts`."""
    def answer(path, params, auth=None):
        if "/users/" in path:
            return {"users": list(users)}
        wanted = ("draft", "scheduled") if "draft" in params["filter"] else ("published",)
        kept = [p for p in posts if p["status"] in wanted or p["status"] not in ("draft", "scheduled", "published")]
        # Ghost applies the filter, then the order, then the limit.
        kept.sort(key=lambda p: p["updated_at"], reverse=True)
        return {"posts": kept[:params["limit"]]}
    with mock.patch("ghost.client._get", side_effect=answer) as get:
        client.force_login(person)
        verified(client)
        return client.get("/api/articles/mine/"), get


@override_settings(**ADMIN)
def test_my_articles_are_the_persons_own(client, person):
    r, get = mine(client, person, [{"id": "p1", "title": "Draft", "status": "draft",
                                    "updated_at": "2026-09-20", "url": "https://ghost.example/p/x/"}])
    assert r.json() == [{"title": "Draft", "status": "draft", "label": "Draft", "updated_at": "2026-09-20",
                         "edit_url": "https://ghost.example/ghost/#/editor/post/p1"}]
    assert get.call_args_list[0][0][1]["filter"] == "email:'a@example.com'"
    posts_reads = [c[0][1] for c in get.call_args_list[1:]]
    assert [r["filter"] for r in posts_reads] == ["authors:vee+status:[draft,scheduled]", "authors:vee+status:published"]
    assert all(r["fields"] == "id,title,status,updated_at,url" and r["limit"] == 5 and r["order"] == "updated_at desc"
               for r in posts_reads)


@override_settings(**ADMIN)
def test_only_a_published_post_gives_its_public_address(client, person):
    posts = [{"id": "a", "title": "A", "status": "published", "updated_at": "2026-09-20",
              "url": "https://ghost.example/a/", "html": "<p>secret</p>", "authors": [{"email": "x"}]},
             {"id": "b", "title": "B", "status": "scheduled", "updated_at": "2026-09-19",
              "url": "https://ghost.example/p/b/"}]
    rows = mine(client, person, posts)[0].json()
    assert rows[0]["status"] == "scheduled" and "url" not in rows[0]
    assert rows[1] == {"title": "A", "status": "published", "label": "Published", "updated_at": "2026-09-20",
                       "edit_url": "https://ghost.example/ghost/#/editor/post/a",
                       "url": "https://ghost.example/a/"}


@override_settings(**ADMIN)
def test_drafts_come_first_then_scheduled_then_published_newest_change_first(client, person):
    def post(i, status, day):
        return {"id": i, "title": i, "status": status, "updated_at": f"2026-09-{day}", "url": ""}
    posts = [post("p1", "published", 30), post("d1", "draft", 28), post("s1", "scheduled", 27),
             post("d2", "draft", 20), post("p2", "published", 10)]
    rows = mine(client, person, posts)[0].json()
    assert [r["title"] for r in rows] == ["d1", "d2", "s1", "p1", "p2"]
    assert [r["label"] for r in rows] == ["Draft", "Draft", "Scheduled", "Published", "Published"]


@override_settings(**ADMIN)
def test_a_draft_older_than_the_limit_of_newer_published_posts_is_still_listed(client, person):
    published = [{"id": f"p{i}", "title": f"P{i}", "status": "published", "updated_at": f"2026-09-{20 + i}", "url": ""}
                 for i in range(6)]
    draft = {"id": "d", "title": "Old draft", "status": "draft", "updated_at": "2026-01-01", "url": ""}
    rows = mine(client, person, published + [draft])[0].json()
    assert rows[0]["title"] == "Old draft"
    assert len(rows) == 5


@override_settings(**ADMIN)
def test_the_answer_is_trimmed_to_the_limit_with_drafts_kept_first(client, person):
    posts = [{"id": f"d{i}", "title": f"D{i}", "status": "draft", "updated_at": f"2026-09-{10 + i}", "url": ""}
             for i in range(4)]
    posts += [{"id": f"p{i}", "title": f"P{i}", "status": "published", "updated_at": f"2026-09-{20 + i}", "url": ""}
              for i in range(4)]
    rows = mine(client, person, posts)[0].json()
    assert [r["title"] for r in rows] == ["D3", "D2", "D1", "D0", "P3"]


@pytest.mark.parametrize("failing", [0, 1])
@override_settings(**ADMIN)
def test_either_post_read_failing_is_a_503_with_no_half_answer(client, person, failing):
    reads = []

    def answer(path, params, auth=None):
        if "/users/" in path:
            return {"users": [{"slug": "vee"}]}
        reads.append(params["filter"])
        if len(reads) - 1 == failing:
            raise OSError
        return {"posts": [{"id": "x", "title": "X", "status": "draft", "updated_at": "2026-09-20", "url": ""}]}
    with mock.patch("ghost.client._get", side_effect=answer):
        client.force_login(person)
        verified(client)
        r = client.get("/api/articles/mine/")
    assert r.status_code == 503


@override_settings(**ADMIN)
def test_a_post_in_any_other_state_is_dropped(client, person):
    posts = [{"id": "a", "title": "A", "status": "sent", "updated_at": "2026-09-20"},
             {"id": "b", "title": "B", "status": "review", "updated_at": "2026-09-20"},
             {"id": "c", "title": "C", "status": "draft", "updated_at": "2026-09-20"}]
    assert [r["title"] for r in mine(client, person, posts)[0].json()] == ["C"]


@override_settings(**ADMIN)
def test_a_person_with_no_ghost_account_has_no_articles(client, person):
    r, _ = mine(client, person, [], users=())
    assert r.json() == {"no_author": True}


@override_settings(VOLKIT_GHOST_URL="", VOLKIT_GHOST_ADMIN_KEY="")
def test_my_articles_are_a_404_while_ghost_is_unset(client, person):
    client.force_login(person)
    verified(client)
    assert client.get("/api/articles/mine/").status_code == 404


@override_settings(**ADMIN)
def test_my_articles_are_a_503_while_ghost_is_down(client, person):
    with mock.patch("ghost.client._get", side_effect=OSError):
        client.force_login(person)
        verified(client)
        assert client.get("/api/articles/mine/").status_code == 503


@override_settings(VOLKIT_GHOST_URL="https://ghost.example", VOLKIT_GHOST_ADMIN_KEY="abc:" + "00" * 32)
def test_my_articles_need_a_verified_email(client, person):
    with mock.patch("ghost.client._get") as get:
        client.force_login(person)
        assert client.get("/api/articles/mine/").status_code == 403
    get.assert_not_called()


def test_home_shows_volkit_cards_and_cases_only_when_set(client, started):
    client.force_login(started)
    page = client.get("/").content
    assert b"<volkit-cases" not in page  # no cases app set: the card says so
    assert b'data-card="cases"' in page and b"Not set up on this site yet." in page
    assert b"embed/volkit" in page
    assert b"<volkit-team-articles" not in page  # the News column says the same
    assert b"<volkit-my-articles" not in page  # the card needs the Admin key
    with override_settings(VOLKIT_CASES_URL="https://cases.example"):
        assert b"<volkit-cases" in client.get("/").content
    with override_settings(**ADMIN):
        page = client.get("/").content
    assert b"<volkit-my-articles" in page and b"Your articles" in page
    assert b"embed/volkit.js" in page
    # The News card stays with nothing to read: it says so itself.
    assert b"<volkit-news" in page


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


@override_settings(**GHOST)
def test_a_failed_read_is_asked_once_within_the_window():
    from django.core.cache import cache
    from ghost import client
    cache.clear()
    with mock.patch("ghost.client._get", side_effect=OSError) as get:
        with pytest.raises(OSError):
            client.public_posts(10)
        assert [client.public_posts(10) for _ in range(5)] == [None] * 5
        assert client.public_posts(4) is None  # any limit: Ghost is what failed
    assert get.call_count == 1


@override_settings(**GHOST)
@pytest.mark.parametrize("failure", [OSError, ValueError, KeyError, TypeError])
def test_every_failure_callers_catch_is_kept(failure):
    from django.core.cache import cache
    from ghost import client
    cache.clear()
    with mock.patch("ghost.client._get", side_effect=failure) as get:
        with pytest.raises(failure):
            client.public_posts(10)
        assert client.public_posts(10) is None
    assert get.call_count == 1


@override_settings(**GHOST)
def test_a_failed_read_is_asked_again_after_thirty_seconds():
    import time
    from django.core.cache import cache
    from ghost import client
    cache.clear()
    now = time.time()
    with mock.patch("ghost.client._get", side_effect=OSError) as get:
        with mock.patch("django.core.cache.backends.locmem.time.time", return_value=now):
            with pytest.raises(OSError):
                client.public_posts(10)
        with mock.patch("django.core.cache.backends.locmem.time.time", return_value=now + 29):
            assert client.public_posts(10) is None
        assert get.call_count == 1
        with mock.patch("django.core.cache.backends.locmem.time.time", return_value=now + 31):
            with pytest.raises(OSError):
                client.public_posts(10)
    assert get.call_count == 2


@override_settings(**GHOST)
def test_a_success_clears_the_failure_and_the_marker_is_not_posts():
    from django.core.cache import cache
    from ghost import client
    cache.clear()
    with mock.patch("ghost.client._get", side_effect=OSError):
        with pytest.raises(OSError):
            client.public_posts(10)
    assert client.cached_public_posts(10) is None  # the marker is not a list of posts
    cache.delete(client.CONTENT_FAILED_KEY)
    with mock.patch("ghost.client._get", return_value=RAW):
        assert len(client.public_posts(10)) == 2
    assert cache.get(client.CONTENT_FAILED_KEY) is None
    assert len(client.cached_public_posts(10)) == 2


@override_settings(**GHOST)
def test_a_success_after_the_window_replaces_the_failure():
    from django.core.cache import cache
    from ghost import client
    cache.clear()
    cache.set(client.CONTENT_FAILED_KEY, True, 30)
    with mock.patch("ghost.client._get", return_value=RAW) as get:
        assert client.public_posts(10) is None  # kept: not asked
        cache.delete(client.CONTENT_FAILED_KEY)  # the window passed
        assert len(client.public_posts(10)) == 2
    assert get.call_count == 1


def test_ghost_unset_still_answers_none_even_with_a_failure_kept():
    from django.core.cache import cache
    from ghost import client
    cache.set(client.CONTENT_FAILED_KEY, True, 30)
    assert client.public_posts(10) is None


@override_settings(**GHOST)
def test_with_ghost_failing_the_home_page_asks_ghost_once_across_requests(client, started):
    from django.core.cache import cache
    cache.clear()
    client.force_login(started)
    with mock.patch("ghost.client._get", side_effect=OSError) as get:
        for _ in range(4):
            assert client.get("/").status_code == 200
            assert client.get("/api/amplify/").status_code == 200
    assert get.call_count == 1  # the news check and the Amplify list share one failure


@override_settings(**GHOST)
def test_a_share_with_ghost_failing_is_a_404_without_asking_again(client, started):
    from django.core.cache import cache
    cache.clear()
    client.force_login(started)
    with mock.patch("ghost.client._get", side_effect=OSError) as get:
        for _ in range(3):
            assert client.post(f"/api/amplify/ghost:{'a' * 24}/share/").status_code == 404
    assert get.call_count == 1


@override_settings(**GHOST)
def test_the_team_read_shares_the_failure_the_amplify_read_kept():
    from django.core.cache import cache
    from ghost import client
    cache.clear()
    with mock.patch("ghost.client._get", side_effect=OSError) as get:
        with pytest.raises(OSError):
            client.team_posts(4)
        assert client.team_posts(4) is None and client.public_posts(10) is None
    assert get.call_count == 1


@override_settings(**ADMIN)
def test_an_email_with_a_quote_stays_inside_the_ghost_filter(client, person):
    person.email = "o'neil@example.com"
    person.save()
    _, get = mine(client, person, [])
    assert get.call_args_list[0][0][1]["filter"] == r"email:'o\'neil@example.com'"


@override_settings(**ADMIN)
def test_my_articles_do_not_wait_again_for_a_ghost_that_did_not_answer(client, person):
    client.force_login(person)
    verified(client)
    with mock.patch("ghost.client._get", side_effect=TimeoutError) as get:
        assert client.get("/api/articles/mine/").status_code == 503
        assert client.get("/api/articles/mine/").status_code == 503
        assert get.call_count == 1
    cache.delete(ghost_client.ADMIN_FAILED_KEY)  # the window passed
    with mock.patch("ghost.client._get", return_value={"users": []}):
        assert client.get("/api/articles/mine/").json() == {"no_author": True}


@override_settings(**ADMIN)
def test_an_answer_that_fails_for_one_author_is_not_everybody_s(client, person):
    client.force_login(person)
    verified(client)
    refused = HTTPError("https://ghost.example/", 422, "no", {}, None)
    with mock.patch("ghost.client._get", side_effect=refused) as get:
        for _ in range(2):
            assert client.get("/api/articles/mine/").status_code == 503
    assert get.call_count == 2
