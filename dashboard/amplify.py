"""The posts a volunteer can share: the list, the editor's changes, and the fact
that a person shared one.

A post holds the link and the facts. The words are the volunteer's: nothing here
is written for them to post. An editor — the staff of this app — writes the
posts; a volunteer reads the list and shares what they want to.

This app's own list of what there is to amplify, and beside it the site's own
latest posts, read from Ghost (read only, nothing copied: a post is its title,
its link and a few words, shown while it is cached). The two are one list, newest
first, the latest ten. A Ghost post's share link is Ghost's own address for it;
this app has no page for it.

Every post has its own page here, /amplify/<id>/, and that is the link a
volunteer shares: a real page, with the facts on it and where the post points.
The share buttons carry that page's address, worked out from the request, so it
is right on whatever host this app is answered on."""

import logging
import re

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.http import Http404
from django.urls import path, reverse
from django.utils.dateparse import parse_datetime
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from ghost import client

from .edits import VersionedSerializer
from .models import FACT_MAX, FACTS_MAX, SUMMARY_MAX, PostShare, ShareablePost
from .security import IsEditor

log = logging.getLogger(__name__)

# The most posts the list holds, hand-written and Ghost's together.
LIST_MAX = 10
SOURCE_HAND = "hand"
SOURCE_GHOST = "ghost"
GHOST_PREFIX = "ghost:"
GHOST_ID = re.compile(r"[0-9a-f]{24}")  # what Ghost's ids are
GHOST_AUTHOR = "Raise the Voices"
GHOST_BADGE = "RTV"
GHOST_TAGS_MAX = 3
GHOST_UNTITLED = "Shared a post from our site"


def post_page(request, post):
    """Where this app's own page for the post is, in full.

    The link a volunteer shares is this app's own page for the post: it works
    wherever this app is answered, and it is the same link for everyone."""
    return request.build_absolute_uri(reverse("amplify-post", args=[post.id]))


class PostSerializer(VersionedSerializer):
    """A post, as it goes over the wire. The limits are the model's."""

    facts = serializers.ListField(
        child=serializers.CharField(max_length=FACT_MAX),
        max_length=FACTS_MAX,
        required=False,
    )
    badge = serializers.CharField(read_only=True)
    source = serializers.SerializerMethodField()
    share_url = serializers.SerializerMethodField()
    shared = serializers.SerializerMethodField()

    class Meta:
        model = ShareablePost
        fields = ["id", "author", "initials", "handle", "summary", "facts",
                  "source_url", "share_url", "active", "created_at", "badge", "shared", "source", "version"]
        read_only_fields = ["id", "active", "created_at", "badge", "share_url", "shared", "source"]

    def get_source(self, post):
        return SOURCE_HAND

    def get_share_url(self, post):
        request = self.context.get("request")
        return post_page(request, post) if request else ""

    def get_shared(self, post):
        """Whether this person shared the post. It is nobody else's business."""
        return post.id in (self.context.get("shared") or set())


class PostsMixin:
    """What the posts need to be said: the request, and what this person shared."""

    def post_context(self, request, posts):
        shared = set()
        if request.user.is_authenticated:
            shared = set(PostShare.objects.filter(user=request.user, post__in=posts)
                         .values_list("post_id", flat=True))
        return {"request": request, "shared": shared}


def cut(text, most=SUMMARY_MAX):
    """The text on one line, cut to `most` characters at a word boundary with an
    ellipsis, when it is longer."""
    text = " ".join((text or "").split())
    if len(text) <= most:
        return text
    head = text[:most - 1]
    if " " in head and not text[most - 1].isspace():
        head = head.rsplit(" ", 1)[0]
    return head.rstrip(" ,;:.-") + "\u2026"


def published(post):
    """When a Ghost post was published, as a datetime, or None if it says nothing
    a date can be read from."""
    when = parse_datetime(post.get("published_at") or "")
    return when if when and when.tzinfo else None


def ghost_item(post, when, shared):
    """A Ghost post as an item of the list, in the shape a hand post has.

    From the site, with no handle; the summary is the editor's own excerpt or
    Ghost's, cut; the facts are the day it was published and a few of its tags.
    Its share link is Ghost's own address for it."""
    facts = [f"Published {when.day} {when:%b %Y}"]
    facts += [tag[:FACT_MAX] for tag in post["tags"][:GHOST_TAGS_MAX]]
    return {
        "id": GHOST_PREFIX + post["id"],
        "source": SOURCE_GHOST,
        "author": GHOST_AUTHOR,
        "initials": GHOST_BADGE,
        "badge": GHOST_BADGE,
        "handle": "",
        "title": post["title"],
        "summary": cut(post["excerpt"] or post["title"]),
        "facts": facts,
        "source_url": "",
        "share_url": post["url"],
        "active": True,
        "created_at": when.isoformat(),
        "shared": (GHOST_PREFIX + post["id"]) in shared,
    }


def ghost_posts():
    """The site's latest public posts, or [] when Ghost is unset, down, or says
    something unreadable. The reason is logged; the hand posts still show."""
    try:
        posts = client.public_posts(LIST_MAX)
    except (OSError, ValueError, KeyError, TypeError):
        log.exception("amplify: the ghost read failed")
        return []
    return posts or []


def web_url(url):
    return isinstance(url, str) and url.startswith("https://")


def readable_ghost_posts():
    """The Ghost posts the list can show, each with its time: [(datetime, post)].
    A post without a date or an https link is left out and logged."""
    readable = []
    for post in ghost_posts():
        when = published(post)
        if when is None or not web_url(post.get("url")):
            log.warning("amplify: a ghost post without a date or an https link is left out")
            continue
        readable.append((when, post))
    return readable


def waiting(user):
    """How many posts of the list (ten at most) this person has not shared yet: the
    number beside the card's title, before the card itself is drawn."""
    dated = [(when, pk) for pk, when in
             ShareablePost.objects.filter(active=True).values_list("id", "created_at")[:LIST_MAX]]
    dated += [(when, GHOST_PREFIX + post["id"]) for when, post in readable_ghost_posts()]
    listed = [ident for _, ident in sorted(dated, key=lambda pair: pair[0], reverse=True)[:LIST_MAX]]
    shares = PostShare.objects.filter(user=user).values_list("post_id", "ghost_id") if listed else []
    shared = {ident for pair in shares for ident in pair}
    return sum(ident not in shared for ident in listed)


class PostListView(PostsMixin, APIView):
    """GET the posts; POST a new one. A write is for the editors."""

    permission_classes = [IsAuthenticated]

    def get_permissions(self):
        if self.request.method == "POST":
            return [IsAuthenticated(), IsEditor()]
        return super().get_permissions()

    def get(self, request):
        posts = list(ShareablePost.objects.filter(active=True)[:LIST_MAX])
        context = self.post_context(request, posts)
        shared = set(PostShare.objects.filter(user=request.user, ghost_id__isnull=False)
                     .values_list("ghost_id", flat=True))
        dated = [(post.created_at, data) for post, data in
                 zip(posts, PostSerializer(posts, many=True, context=context).data)]
        dated += [(when, ghost_item(post, when, shared)) for when, post in readable_ghost_posts()]
        dated.sort(key=lambda pair: pair[0], reverse=True)
        return Response({
            "posts": [data for _, data in dated[:LIST_MAX]],
            "can_edit": request.user.is_staff,
        })

    def post(self, request):
        serializer = PostSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data, status=201)


class PostDetailView(PostsMixin, APIView):
    """GET one post; PUT or DELETE it. A write is for the editors."""

    permission_classes = [IsAuthenticated]

    def get_permissions(self):
        if self.request.method in ("PUT", "PATCH", "DELETE"):
            return [IsAuthenticated(), IsEditor()]
        return super().get_permissions()

    def get(self, request, pk):
        # One not offered is the editors' alone.
        shown = ShareablePost.objects.all() if request.user.is_staff else ShareablePost.objects.filter(active=True)
        post = get_object_or_404(shown, pk=pk)
        context = self.post_context(request, [post])
        return Response(PostSerializer(post, context=context).data)

    def put(self, request, pk):
        with transaction.atomic():
            # Locked before it is read, as a task is: the save writes the whole row.
            post = get_object_or_404(ShareablePost.objects.select_for_update(), pk=pk)
            serializer = PostSerializer(post, data=request.data, context={"request": request})
            serializer.is_valid(raise_exception=True)
            serializer.save()
        return Response(serializer.data)

    def delete(self, request, pk):
        # Off the board, not out of the table: its link is out in the world, and
        # who shared it is their own history.
        post = get_object_or_404(ShareablePost, pk=pk)
        post.active = False
        post.save(update_fields=["active"])
        return Response(status=204)


class GhostShareView(APIView):
    """POST that this person shared a post of the site's.

    Only a post in the current read of Ghost can be shared: an id that is not
    well formed, or not there, is a 404. The record is the id and nothing else."""

    permission_classes = [IsAuthenticated]

    def post(self, request, ghost_id):
        if not GHOST_ID.fullmatch(ghost_id):
            raise Http404
        if not any(post["id"] == ghost_id for post in ghost_posts()):
            raise Http404
        PostShare.objects.get_or_create(user=request.user, ghost_id=GHOST_PREFIX + ghost_id)
        return Response({"id": GHOST_PREFIX + ghost_id, "shared": True})


class PostShareView(APIView):
    """POST that this person shared the post.

    A share is one person's: nobody else sees it, and nobody else can take it
    away. It is kept so the card can say the post has been shared."""

    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        post = get_object_or_404(ShareablePost, pk=pk, active=True)
        PostShare.objects.get_or_create(user=request.user, post=post)
        return Response({"id": post.id, "shared": True})


urls = [
    path("amplify/", PostListView.as_view()),
    path("amplify/<int:pk>/", PostDetailView.as_view()),
    path("amplify/<int:pk>/share/", PostShareView.as_view()),
    path("amplify/ghost:<str:ghost_id>/share/", GhostShareView.as_view()),
]
