"""The posts a volunteer can share: the list, the editor's changes, and the fact
that a person shared one.

A post holds the link and the facts. The words are the volunteer's: nothing here
is written for them to post. An editor — the staff of this app — writes the
posts; a volunteer reads the list and shares what they want to.

This app's own list of what there is to amplify. It is not another system's
posts: those live where that system keeps them.

Every post has its own page here, /amplify/<id>/, and that is the link a
volunteer shares: a real page, with the facts on it and where the post points.
The share buttons carry that page's address, worked out from the request, so it
is right on whatever host this app is answered on."""

from django.shortcuts import get_object_or_404
from django.urls import path, reverse
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import FACT_MAX, FACTS_MAX, PostShare, ShareablePost
from .security import IsEditor


def post_page(request, post):
    """Where this app's own page for the post is, in full.

    The link a volunteer shares is this app's own page for the post: it works
    wherever this app is answered, and it is the same link for everyone."""
    return request.build_absolute_uri(reverse("amplify-post", args=[post.id]))


class PostSerializer(serializers.ModelSerializer):
    """A post, as it goes over the wire. The limits are the model's."""

    facts = serializers.ListField(
        child=serializers.CharField(max_length=FACT_MAX),
        max_length=FACTS_MAX,
        required=False,
    )
    badge = serializers.CharField(read_only=True)
    share_url = serializers.SerializerMethodField()
    shared = serializers.SerializerMethodField()

    class Meta:
        model = ShareablePost
        fields = ["id", "author", "initials", "handle", "summary", "facts",
                  "source_url", "share_url", "active", "created_at", "badge", "shared"]
        read_only_fields = ["id", "active", "created_at", "badge", "share_url", "shared"]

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


class PostListView(PostsMixin, APIView):
    """GET the posts; POST a new one. A write is for the editors."""

    permission_classes = [IsAuthenticated]

    def get_permissions(self):
        if self.request.method == "POST":
            return [IsAuthenticated(), IsEditor()]
        return super().get_permissions()

    def get(self, request):
        posts = list(ShareablePost.objects.filter(active=True))
        context = self.post_context(request, posts)
        return Response({
            "posts": PostSerializer(posts, many=True, context=context).data,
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
        post = get_object_or_404(ShareablePost, pk=pk)
        context = self.post_context(request, [post])
        return Response(PostSerializer(post, context=context).data)

    def put(self, request, pk):
        post = get_object_or_404(ShareablePost, pk=pk)
        serializer = PostSerializer(post, data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)

    def delete(self, request, pk):
        get_object_or_404(ShareablePost, pk=pk).delete()
        return Response(status=204)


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
]
