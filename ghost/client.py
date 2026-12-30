"""Reads the Ghost site (an existing system: Ghost stays the record, nothing is copied).

Content API for published posts, Admin API for a person's own drafts. Both are
off when their key is unset. Keys and URL are VOLKIT_GHOST_* settings.

This is the one place that checks what Ghost answers, so the callers can trust what
they get: a post that cannot be read is left out, and an answer that is not posts at
all is a GhostAnswerError."""

import http.client
import json
import logging
import time
import urllib.parse
import urllib.request

import jwt
from django.conf import settings
from django.core.cache import cache
from django.utils.dateparse import parse_datetime

from dashboard.net import no_answer, open_secret

log = logging.getLogger(__name__)

TIMEOUT = 5
TEAM_CACHE_SECONDS = 300  # published posts change rarely; drafts are never cached
# A read of the Content API that failed is kept this long, so a Ghost that is down
# or slow is not asked again by every page: the first failure costs TIMEOUT, the
# next ones nothing. Posts read in time are kept TEAM_CACHE_SECONDS as before.
FAILED_CACHE_SECONDS = 30


class GhostAnswerError(ValueError):
    """Ghost answered, and not with what was asked for. A ValueError, which is what
    the callers already read as "Ghost cannot be read". It never holds the answer."""


def _get(path, params, headers=None):
    url = f"{settings.VOLKIT_GHOST_URL}{path}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers={"Accept-Version": "v6.0", **(headers or {})})
    # The admin token goes to Ghost's own address only; the public read has none to lose.
    send = open_secret if req.has_header("Authorization") else urllib.request.urlopen
    try:
        with send(req, timeout=TIMEOUT) as r:
            return json.load(r)
    except http.client.HTTPException as e:  # an answer cut short; it is not an OSError
        raise GhostAnswerError(f"Ghost's answer broke off ({type(e).__name__})") from e


def _listed(data, name):
    """The list Ghost keeps under `name`. Anything else there, or a list that holds
    things and not one record, is not an answer to what was asked."""
    rows = data.get(name) if isinstance(data, dict) else None
    if not isinstance(rows, list) or (rows and not any(isinstance(row, dict) for row in rows)):
        raise GhostAnswerError(f"Ghost answered with no list of {name}")
    return rows


def _text(value):
    return value if isinstance(value, str) else ""


def _is_date(value):
    """Whether a date can be read from it. parse_datetime raises for a day that does
    not exist, such as month 13."""
    try:
        return parse_datetime(_text(value)) is not None
    except ValueError:
        return False


def _posts(data, *needed):
    """The posts of an answer that have the text fields named in `needed`. The others
    are left out, so one bad post does not take the list down. The log gives their
    number and nothing of what they say."""
    rows = _listed(data, "posts")
    kept = [p for p in rows if isinstance(p, dict) and all(_text(p.get(name)) for name in needed)
            and ("published_at" not in needed or _is_date(p["published_at"]))]
    if len(kept) < len(rows):
        log.warning("ghost: %s post(s) that cannot be read left out", len(rows) - len(kept))
    return kept


def _tag_names(tags):
    """The names of a post's public tags. An odd tag is dropped and the post stays."""
    return [t["name"] for t in (tags if isinstance(tags, list) else [])
            if isinstance(t, dict) and _text(t.get("name")) and t.get("visibility", "public") == "public"]


CONTENT_FAILED_KEY = "volkit:ghost:content:failed"


def _content(params, *needed):
    """One read of the Content API's posts, those that have the `needed` fields.
    Unset, or failed in the last 30 seconds: None, with no request. A read that
    fails, or whose answer is not posts, is raised once, to the caller that asked,
    and kept, so the pages after it do not wait for a Ghost that is down."""
    if cache.get(CONTENT_FAILED_KEY):
        return None
    try:
        posts = _posts(_get("/ghost/api/content/posts/", {
            "key": settings.VOLKIT_GHOST_CONTENT_KEY, "order": "published_at desc", **params}), *needed)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        cache.set(CONTENT_FAILED_KEY, True, FAILED_CACHE_SECONDS)
        raise
    cache.delete(CONTENT_FAILED_KEY)
    return posts


def content_on():
    """Whether the Content API is set: the site's published posts."""
    return bool(settings.VOLKIT_GHOST_URL and settings.VOLKIT_GHOST_CONTENT_KEY)


def content_down():
    """Whether a read of the Content API failed in the last 30 seconds."""
    return bool(cache.get(CONTENT_FAILED_KEY))


def team_posts(limit):
    """The newest published posts: [{title, url, published_at}]."""
    if not content_on():
        return None
    key = f"volkit:ghost:team:{limit}"
    posts = cache.get(key)
    if posts is None:
        raw = _content({"limit": limit, "fields": "title,url,published_at"},
                       "title", "url", "published_at")
        if raw is None:
            return None
        posts = [{"title": p["title"], "url": p["url"], "published_at": p["published_at"]}
                 for p in raw]
        cache.set(key, posts, TEAM_CACHE_SECONDS)
    return posts


def public_posts(limit):
    """The newest public posts, with what a post to share needs:
    [{id, title, url, published_at, excerpt, tags}]. `excerpt` is the editor's
    own (custom_excerpt) when there is one, else Ghost's; `tags` are names.
    None when the Content API is off, and for 30 seconds after a read failed
    (the failure itself is raised once, to the caller that asked)."""
    if not content_on():
        return None
    key = f"volkit:ghost:public:{limit}"
    posts = cache.get(key)
    if posts is None:
        raw = _content({
            "limit": limit, "include": "tags", "filter": "visibility:public",
            "fields": "id,title,url,published_at,excerpt,custom_excerpt,visibility"},
            "id", "title", "url", "published_at")
        if raw is None:
            return None
        posts = [{
            "id": p["id"], "title": p["title"], "url": p["url"],
            "published_at": p["published_at"],
            "excerpt": _text(p.get("custom_excerpt")) or _text(p.get("excerpt")),
            "tags": _tag_names(p.get("tags")),
        } for p in raw if p.get("visibility", "public") == "public"]
        cache.set(key, posts, TEAM_CACHE_SECONDS)
    return posts


def cached_public_posts(limit):
    """What the last `public_posts(limit)` read holds, with no request to Ghost:
    None when nothing is cached (or Ghost is off)."""
    return cache.get(f"volkit:ghost:public:{limit}")


def _admin_token():
    kid, secret = settings.VOLKIT_GHOST_ADMIN_KEY.split(":", 1)
    now = int(time.time())
    return jwt.encode({"iat": now, "exp": now + 300, "aud": "/admin/"},
                      bytes.fromhex(secret), algorithm="HS256", headers={"kid": kid})


# The states of a post this app shows, in the order they are listed, and the
# words for them. Ghost has no others that a person writes: a post of any other
# state is not shown.
STATES = {"draft": "Draft", "scheduled": "Scheduled", "published": "Published"}


ADMIN_FAILED_KEY = "volkit:ghost:admin:failed"


def admin_down():
    """Whether Ghost did not answer a read of the Admin API in the last 30 seconds."""
    return bool(cache.get(ADMIN_FAILED_KEY))


def my_posts(email, limit):
    """Posts whose author is the Ghost staff user with this email, drafts first,
    then scheduled, then published, each newest change first, at most `limit`:
    [{title, status, label, updated_at, edit_url, url}], or {"no_author": True} when no
    Ghost staff user has this email. `url` (Ghost's public
    address) is there only on a published post. None when the Admin API is off,
    and for 30 seconds after Ghost did not answer at all, for anybody: each of the
    reads may wait TIMEOUT, and the posts themselves are never kept. The failure is
    raised once, to the caller that asked.

    Two reads, so that a draft is not pushed out of the answer by newer
    published posts: the unfinished posts, and the published ones, each asked
    for `limit` at most and each newest change first."""
    if not (settings.VOLKIT_GHOST_URL and settings.VOLKIT_GHOST_ADMIN_KEY) or not email or admin_down():
        return None
    try:
        return _my_posts(email, limit)
    except OSError as error:
        if no_answer(error):
            cache.set(ADMIN_FAILED_KEY, True, FAILED_CACHE_SECONDS)
        raise


def _my_posts(email, limit):
    auth = {"Authorization": f"Ghost {_admin_token()}"}
    users = _listed(_get("/ghost/api/admin/users/", {
        "filter": "email:'%s'" % email.replace("'", "\\'"), "fields": "slug"}, auth), "users")
    if not users:
        return {"no_author": True}
    slug = _text(users[0].get("slug")) if isinstance(users[0], dict) else ""
    if not slug:
        raise GhostAnswerError("Ghost named a user with no slug")
    rows = []
    # Ghost's filter: `+` is "and", `[a,b]` is "in"; a slug needs no quotes.
    for status in ("[draft,scheduled]", "published"):
        data = _get("/ghost/api/admin/posts/", {
            "filter": f"authors:{slug}+status:{status}", "limit": limit,
            "fields": "id,title,status,updated_at,url", "order": "updated_at desc",
        }, auth)
        # A draft may have no title yet, so a title is not asked for: the card says "(untitled)".
        for p in _posts(data, "id", "status", "updated_at"):
            if p["status"] not in STATES:
                continue
            row = {
                "title": _text(p.get("title")), "status": p["status"], "label": STATES[p["status"]],
                "updated_at": p["updated_at"],
                "edit_url": f"{settings.VOLKIT_GHOST_URL}/ghost/#/editor/post/{p['id']}",
            }
            if p["status"] == "published" and _text(p.get("url")):
                row["url"] = p["url"]
            rows.append(row)
    # Each read came newest first; the sort is stable, so that holds in each state.
    return sorted(rows, key=lambda r: list(STATES).index(r["status"]))[:limit]
