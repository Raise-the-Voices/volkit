"""The posts a volunteer can share: the list, and the editor's changes.

A post holds the link and the facts. The words are the volunteer's: nothing here
is written for them to post. An editor — the staff of this app — writes the
posts; a volunteer reads the list and shares what they want to.

This app's own list of what there is to amplify. It is not another system's
posts: those live where that system keeps them."""

from django.shortcuts import get_object_or_404
from django.urls import path
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import FACT_MAX, FACTS_MAX, ShareablePost
from .security import IsEditor


class PostSerializer(serializers.ModelSerializer):
    """A post, as it goes over the wire. The limits are the model's."""

    facts = serializers.ListField(
        child=serializers.CharField(max_length=FACT_MAX),
        max_length=FACTS_MAX,
        required=False,
    )
    badge = serializers.CharField(read_only=True)

    class Meta:
        model = ShareablePost
        fields = ["id", "author", "initials", "handle", "summary", "facts", "url",
                  "active", "created_at", "badge"]
        read_only_fields = ["id", "active", "created_at", "badge"]


class PostListView(APIView):
    """GET the posts; POST a new one. A write is for the editors."""

    permission_classes = [IsAuthenticated]

    def get_permissions(self):
        if self.request.method == "POST":
            return [IsAuthenticated(), IsEditor()]
        return super().get_permissions()

    def get(self, request):
        posts = list(ShareablePost.objects.filter(active=True))
        return Response({
            "posts": PostSerializer(posts, many=True).data,
            "can_edit": request.user.is_staff,
        })

    def post(self, request):
        serializer = PostSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(PostSerializer(serializer.save()).data, status=201)


class PostDetailView(APIView):
    """GET one post; PUT or DELETE it. A write is for the editors."""

    permission_classes = [IsAuthenticated]

    def get_permissions(self):
        if self.request.method in ("PUT", "PATCH", "DELETE"):
            return [IsAuthenticated(), IsEditor()]
        return super().get_permissions()

    def get(self, request, pk):
        post = get_object_or_404(ShareablePost, pk=pk)
        return Response(PostSerializer(post).data)

    def put(self, request, pk):
        post = get_object_or_404(ShareablePost, pk=pk)
        serializer = PostSerializer(post, data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(PostSerializer(serializer.save()).data)

    def delete(self, request, pk):
        get_object_or_404(ShareablePost, pk=pk).delete()
        return Response(status=204)


urls = [
    path("amplify/", PostListView.as_view()),
    path("amplify/<int:pk>/", PostDetailView.as_view()),
]
