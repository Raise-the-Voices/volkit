"""The Amplify list with the site's own posts in it: one list, newest first, the
latest ten; Ghost read only; a share of a Ghost post is the person's own."""

import datetime
from unittest import mock

import pytest
from django.test import override_settings

from dashboard.amplify import cut
from dashboard.models import PostShare, ShareablePost
from sources import page_css

LIST = "/api/amplify/"
GHOST = {"VOLKIT_GHOST_URL": "https://ghost.example", "VOLKIT_GHOST_CONTENT_KEY": "k"}


def gid(n):
    return f"{n:024x}"


def gpost(n, day, **more):
    return {"id": gid(n), "title": f"Post {n}", "url": f"https://ghost.example/p{n}/",
            "published_at": f"2026-12-{day:02d}T10:00:00.000+00:00",
            "excerpt": f"About {n}", "tags": ["Justice", "Human Rights"], **more}


def hand(summary, day, **more):
    post = ShareablePost.objects.create(author="Someone", summary=summary, **more)
    ShareablePost.objects.filter(pk=post.pk).update(
        created_at=datetime.datetime(2026, 12, day, 12, tzinfo=datetime.timezone.utc))
    return post


def ghost(*posts):
    return mock.patch("ghost.client.public_posts", return_value=list(posts))


def down():
    return mock.patch("ghost.client.public_posts", side_effect=OSError)


def get(client, user):
    client.force_login(user)
    r = client.get(LIST)
    assert r.status_code == 200
    return r.json()["posts"]


@override_settings(**GHOST)
def test_the_list_is_one_list_newest_first(client, started):
    hand("hand-old", 1)
    hand("hand-new", 9)
    with ghost(gpost(1, 5), gpost(2, 12)):
        posts = get(client, started)
    assert [(p["source"], p["summary"]) for p in posts] == [
        ("ghost", "About 2"), ("hand", "hand-new"), ("ghost", "About 1"), ("hand", "hand-old")]


@override_settings(**GHOST)
def test_the_list_holds_the_latest_ten(client, started):
    for n in range(1, 8):
        hand(f"h{n}", n)
    with ghost(*[gpost(n, 7 + n) for n in range(1, 8)]):
        posts = get(client, started)
    assert len(posts) == 10
    assert {p["summary"] for p in posts} >= {"About 7", "About 1", "h7"}
    assert "h1" not in {p["summary"] for p in posts}  # the oldest are the ones that go


def test_hand_posts_only_when_ghost_is_unset(client, started):
    hand("h", 1)
    posts = get(client, started)
    assert [p["source"] for p in posts] == ["hand"]
    assert isinstance(posts[0]["id"], int) and "/amplify/" in posts[0]["share_url"]


@override_settings(**GHOST)
def test_ghost_posts_only(client, started):
    with ghost(gpost(1, 3)):
        posts = get(client, started)
    assert [p["source"] for p in posts] == ["ghost"]


@override_settings(**GHOST)
@pytest.mark.parametrize("failure", [OSError, ValueError, KeyError])
def test_ghost_down_leaves_the_hand_posts(client, started, failure):
    hand("h", 1)
    with mock.patch("ghost.client.public_posts", side_effect=failure):
        assert [p["source"] for p in get(client, started)] == ["hand"]


@override_settings(**GHOST)
def test_a_post_of_ours_in_our_own_code_is_not_hidden(client, started):
    client.force_login(started)
    with mock.patch("ghost.client.public_posts", side_effect=AttributeError), \
            pytest.raises(AttributeError):
        client.get(LIST)


def test_a_hand_post_that_is_not_offered_is_left_out(client, started):
    hand("on", 1)
    hand("off", 2, active=False)
    assert [p["summary"] for p in get(client, started)] == ["on"]


@override_settings(**GHOST)
def test_a_ghost_item_is_from_the_site_and_carries_ghosts_own_link(client, started):
    with ghost(gpost(1, 11, excerpt="x" * 400, tags=["A", "B", "C", "D", "t" * 90])):
        [item] = get(client, started)
    assert item["id"] == "ghost:" + gid(1)
    assert (item["author"], item["badge"], item["handle"]) == ("Raise the Voices", "RTV", "")
    assert item["share_url"] == "https://ghost.example/p1/"
    assert item["facts"] == ["Published 11 Dec 2026", "A", "B", "C"]
    assert len(item["summary"]) <= 300 and item["summary"].endswith("…")
    assert item["created_at"].startswith("2026-12-11T10:00:00")
    assert item["shared"] is False


@override_settings(**GHOST)
def test_a_tag_is_cut_to_a_fact(client, started):
    with ghost(gpost(1, 11, tags=["t" * 90])):
        [item] = get(client, started)
    assert len(item["facts"][1]) == 60


@override_settings(**GHOST)
def test_a_ghost_post_without_a_date_or_an_https_link_is_left_out(client, started):
    bad = [gpost(1, 1, published_at=""), gpost(2, 2, url="http://ghost.example/x/"), gpost(3, 3)]
    with ghost(*bad):
        assert [p["id"] for p in get(client, started)] == ["ghost:" + gid(3)]


def test_cut_is_at_a_word_with_an_ellipsis():
    assert cut("short text") == "short text"
    out = cut("word " * 100)
    assert len(out) <= 300 and out.endswith("word…")
    assert len(cut("x" * 500)) == 300


@override_settings(**GHOST)
def test_a_share_of_a_ghost_post_is_written_once(client, started):
    client.force_login(started)
    with ghost(gpost(1, 3)):
        for _ in range(2):
            r = client.post(f"{LIST}ghost:{gid(1)}/share/")
            assert r.status_code == 200 and r.json() == {"id": "ghost:" + gid(1), "shared": True}
        assert PostShare.objects.filter(user=started, ghost_id="ghost:" + gid(1)).count() == 1
        assert get(client, started)[0]["shared"] is True


@override_settings(**GHOST)
def test_a_share_of_an_unknown_or_badly_formed_ghost_id_is_a_404(client, started):
    client.force_login(started)
    with ghost(gpost(1, 3)):
        for bad in (gid(2), "nothex", "A" * 24, gid(1)[:-1]):
            assert client.post(f"{LIST}ghost:{bad}/share/").status_code == 404
    assert PostShare.objects.count() == 0


@override_settings(**GHOST)
def test_a_share_of_a_ghost_post_when_ghost_is_down_is_a_404(client, started):
    client.force_login(started)
    with down():
        assert client.post(f"{LIST}ghost:{gid(1)}/share/").status_code == 404


def test_a_share_needs_a_sign_in(client):
    assert client.post(f"{LIST}ghost:{gid(1)}/share/").status_code in (401, 403)


@override_settings(**GHOST)
def test_nobody_sees_another_persons_shares(client, started, other):
    PostShare.objects.create(user=other, ghost_id="ghost:" + gid(1))
    with ghost(gpost(1, 3)):
        assert get(client, started)[0]["shared"] is False
        client.logout()
        assert get(client, other)[0]["shared"] is True


def test_the_numeric_share_is_as_it_was(client, started):
    post = hand("h", 1)
    client.force_login(started)
    assert client.post(f"{LIST}{post.id}/share/").json() == {"id": post.id, "shared": True}


@override_settings(**GHOST)
def test_activity_lists_a_ghost_share_with_its_title_while_it_is_cached(client, started):
    from ghost import client as ghost_client
    PostShare.objects.create(user=started, ghost_id="ghost:" + gid(1))
    client.force_login(started)
    with ghost(gpost(1, 3)), mock.patch.object(ghost_client, "cached_public_posts",
                                               return_value=[gpost(1, 3)]):
        shared = [e for e in client.get("/api/activity/mine/").json()["entries"] if e["kind"] == "shared"]
    assert [(e["title"], e["url"], e["label"]) for e in shared] == [
        ("Post 1", "https://ghost.example/p1/", "Shared a post")]


@override_settings(**GHOST)
def test_activity_says_something_generic_when_the_post_is_not_cached(client, started):
    PostShare.objects.create(user=started, ghost_id="ghost:" + gid(1))
    client.force_login(started)
    with mock.patch("ghost.client._get") as get_:
        entries = client.get("/api/activity/mine/").json()["entries"]
    get_.assert_not_called()  # the activity list never asks Ghost
    [shared] = [e for e in entries if e["kind"] == "shared"]
    assert shared["title"] == "Shared a post from our site" and shared["url"] == ""


def test_activity_still_lists_a_hand_post_share(client, started):
    PostShare.objects.create(user=started, post=hand("a hand post", 1))
    client.force_login(started)
    [shared] = [e for e in client.get("/api/activity/mine/").json()["entries"] if e["kind"] == "shared"]
    assert shared["title"] == "a hand post"


STATIC = __import__("pathlib").Path(__file__).resolve().parents[1] / "dashboard" / "static"


def test_the_card_tags_where_a_post_comes_from():
    js = (STATIC / "amplify.js").read_text()
    assert "post.source === 'ghost' ? 'Ghost' : 'By hand'" in js
    assert ".amp-source" in page_css()


def test_the_card_carries_the_share_link_the_server_gave():
    js = (STATIC / "amplify.js").read_text()
    assert "share.dataset.url = post.share_url" in js


def test_the_editor_has_no_controls_on_a_post_that_is_ghosts():
    js = (STATIC / "amplify.js").read_text()
    assert "this.canEdit && post.source !== 'ghost'" in js


def test_the_card_builds_nothing_from_text():
    js = (STATIC / "amplify.js").read_text()
    assert "innerHTML" not in js and "insertAdjacentHTML" not in js


def page(client, user):
    client.force_login(user)
    return client.get("/").content.decode()


@override_settings(**GHOST)
def test_a_volunteer_has_the_section_when_only_ghost_has_posts(client, started):
    with ghost(gpost(1, 3), gpost(2, 4)):
        html = page(client, started)
    assert "<volkit-amplify" in html and "2 waiting" in html


@override_settings(**GHOST)
def test_the_count_is_the_list_not_the_sum_of_two(client, started):
    for n in range(1, 8):
        hand(f"h{n}", n)
    with ghost(*[gpost(n, 7 + n) for n in range(1, 8)]):
        assert "10 waiting" in page(client, started)


@override_settings(**GHOST)
def test_a_volunteer_keeps_the_section_with_nothing_to_share(client, started):
    with ghost():
        assert "<volkit-amplify" in page(client, started)


@override_settings(**GHOST)
def test_an_editor_still_sees_the_section_to_add_one(client, editor):
    with down():
        html = page(client, editor)
    assert "<volkit-amplify" in html and "data-amplify-count" not in html


@override_settings(**GHOST)
def test_ghost_down_leaves_the_count_of_the_hand_posts(client, started):
    hand("h", 1)
    with down():
        assert "1 waiting" in page(client, started)


def test_ghost_not_set_is_said_on_the_card(client, started, settings):
    settings.VOLKIT_GHOST_URL = ""
    assert "Posts from the site are not set up yet." in page(client, started)


@override_settings(**GHOST)
def test_a_post_the_person_shared_is_not_waiting(client, started):
    """A hand post and one of the site's, each shared, and another person's share."""
    other = type(started).objects.create_user("other-sharer")
    mine, theirs = hand("mine", 1), hand("theirs", 2)
    PostShare.objects.create(user=started, post=mine)
    PostShare.objects.create(user=started, ghost_id="ghost:" + gid(1))
    PostShare.objects.create(user=other, post=theirs)
    with ghost(gpost(1, 3), gpost(2, 4)):
        assert "2 waiting" in page(client, started)
        PostShare.objects.create(user=started, post=theirs)
        PostShare.objects.create(user=started, ghost_id="ghost:" + gid(2))
        assert "data-amplify-count" not in page(client, started)
