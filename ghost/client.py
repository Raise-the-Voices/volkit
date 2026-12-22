"""Reads the Ghost site (an existing system: Ghost stays the record, nothing is copied).

Content API for published posts, Admin API for a person's own drafts. Both are
off when their key is unset. Keys and URL are VOLKIT_GHOST_* settings."""

import json
import time
import urllib.parse
import urllib.request

import jwt
from django.conf import settings
from django.core.cache import cache

TIMEOUT = 5
TEAM_CACHE_SECONDS = 300  # published posts change rarely; drafts are never cached
# A read of the Content API that failed is kept this long, so a Ghost that is down
# or slow is not asked again by every page: the first failure costs TIMEOUT, the
# next ones nothing. Posts read in time are kept TEAM_CACHE_SECONDS as before.
FAILED_CACHE_SECONDS = 30


def _get(path, params, headers=None):
    url = f"{settings.VOLKIT_GHOST_URL}{path}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers={"Accept-Version": "v6.0", **(headers or {})})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        return json.load(r)


CONTENT_FAILED_KEY = "volkit:ghost:content:failed"


def _content(params):
    """One read of the Content API's posts. Unset, or failed in the last 30
    seconds: None, with no request. A read that fails is raised once, to the
    caller that asked, and kept, so the pages after it do not wait for a Ghost
    that is down."""
    if cache.get(CONTENT_FAILED_KEY):
        return None
    try:
        data = _get("/ghost/api/content/posts/", {
            "key": settings.VOLKIT_GHOST_CONTENT_KEY, "order": "published_at desc", **params})
        posts = data.get("posts", [])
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
        raw = _content({"limit": limit, "fields": "title,url,published_at"})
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
            "fields": "id,title,url,published_at,excerpt,custom_excerpt,visibility"})
        if raw is None:
            return None
        posts = [{
            "id": p["id"], "title": p["title"], "url": p["url"],
            "published_at": p["published_at"],
            "excerpt": p.get("custom_excerpt") or p.get("excerpt") or "",
            "tags": [t["name"] for t in p.get("tags") or []
                     if t.get("name") and t.get("visibility", "public") == "public"],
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


def my_posts(email, limit):
    """Posts whose author is the Ghost staff user with this email, drafts first,
    then scheduled, then published, each newest change first, at most `limit`:
    [{title, status, label, updated_at, edit_url, url}], or {"no_author": True} when no
    Ghost staff user has this email. `url` (Ghost's public
    address) is there only on a published post. None when the Admin API is off.

    Two reads, so that a draft is not pushed out of the answer by newer
    published posts: the unfinished posts, and the published ones, each asked
    for `limit` at most and each newest change first."""
    if not (settings.VOLKIT_GHOST_URL and settings.VOLKIT_GHOST_ADMIN_KEY) or not email:
        return None
    auth = {"Authorization": f"Ghost {_admin_token()}"}
    users = _get("/ghost/api/admin/users/", {"filter": "email:'%s'" % email.replace("'", "\\'"), "fields": "slug"}, auth)
    if not users.get("users"):
        return {"no_author": True}
    slug = users["users"][0]["slug"]
    rows = []
    # Ghost's filter: `+` is "and", `[a,b]` is "in"; a slug needs no quotes.
    for status in ("[draft,scheduled]", "published"):
        data = _get("/ghost/api/admin/posts/", {
            "filter": f"authors:{slug}+status:{status}", "limit": limit,
            "fields": "id,title,status,updated_at,url", "order": "updated_at desc",
        }, auth)
        for p in data.get("posts", []):
            if p["status"] not in STATES:
                continue
            row = {
                "title": p["title"], "status": p["status"], "label": STATES[p["status"]],
                "updated_at": p["updated_at"],
                "edit_url": f"{settings.VOLKIT_GHOST_URL}/ghost/#/editor/post/{p['id']}",
            }
            if p["status"] == "published" and p.get("url"):
                row["url"] = p["url"]
            rows.append(row)
    # Each read came newest first; the sort is stable, so that holds in each state.
    return sorted(rows, key=lambda r: list(STATES).index(r["status"]))[:limit]
