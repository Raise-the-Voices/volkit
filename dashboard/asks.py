"""The asks a volunteer can put to a company: the list, and the words one
person wrote for one of them.

An ask holds the company, the facts and a quote that is a starting point. The
words that go out are the volunteer's: their own text is kept for them, and
nobody else sees it. An editor — the staff of this app — writes the asks; a
volunteer reads them and asks in their own words.

This app's own list of what there is to ask. It is not another system's list:
those live where that system keeps them."""

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.urls import path
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import (ASK_FACT_MAX, ASK_FACTS_MAX, DRAFT_MAX, CompanyAsk,
                     CompanyAskDraft, CompanyAskShare)
from .net import login_url
from .security import IsEditor


class CompanyAskSerializer(serializers.ModelSerializer):
    """An ask, as it goes over the wire. The limits are the model's."""

    facts = serializers.ListField(
        child=serializers.CharField(max_length=ASK_FACT_MAX),
        max_length=ASK_FACTS_MAX,
        required=False,
    )
    draft = serializers.SerializerMethodField()
    asked = serializers.SerializerMethodField()

    class Meta:
        model = CompanyAsk
        fields = ["id", "company", "region", "reason", "facts", "facts_checked_on",
                  "quote", "link", "x_handle", "bluesky_handle", "active", "order", "created_at", "updated_at", "draft", "asked"]
        read_only_fields = ["id", "active", "order", "created_at", "updated_at", "draft", "asked"]

    def get_draft(self, ask):
        """The words this person wrote for this ask, if any.

        It is nobody else's business: the draft belongs to the person reading
        it. Empty when this person has not written one yet, and then the
        starting point is what is shown."""
        drafts = self.context.get("drafts") or {}
        return drafts.get(ask.id, "")

    def get_asked(self, ask):
        """Whether this person put this ask to its company."""
        return ask.id in (self.context.get("asked") or set())


class DraftSerializer(serializers.Serializer):
    """The volunteer's own words for one ask."""

    text = serializers.CharField(max_length=DRAFT_MAX, allow_blank=False,
                                 trim_whitespace=True)


class AsksMixin:
    """What the asks need to be said: the request, and this person's own drafts."""

    def ask_context(self, request, asks):
        drafts, asked = {}, set()
        if request.user.is_authenticated:
            rows = (CompanyAskDraft.objects
                    .filter(user=request.user, ask__in=asks)
                    .values_list("ask_id", "text"))
            drafts = dict(rows)
            asked = set(CompanyAskShare.objects.filter(user=request.user, ask__in=asks)
                        .values_list("ask_id", flat=True))
        return {"request": request, "drafts": drafts, "asked": asked}


class AskListView(AsksMixin, APIView):
    """GET the asks; POST a new one. A write is for the editors."""

    permission_classes = [IsAuthenticated]

    def get_permissions(self):
        if self.request.method == "POST":
            return [IsAuthenticated(), IsEditor()]
        return super().get_permissions()

    def get(self, request):
        asks = list(CompanyAsk.objects.filter(active=True))
        context = self.ask_context(request, asks)
        return Response({
            "asks": CompanyAskSerializer(asks, many=True, context=context).data,
            "can_edit": request.user.is_staff,
            # Where to sign in, for the person whose session has ended.
            "login_url": login_url(request),
        })

    def post(self, request):
        serializer = CompanyAskSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data, status=201)


class AskDetailView(AsksMixin, APIView):
    """GET one ask; PUT or DELETE it. A write is for the editors."""

    permission_classes = [IsAuthenticated]

    def get_permissions(self):
        if self.request.method in ("PUT", "PATCH", "DELETE"):
            return [IsAuthenticated(), IsEditor()]
        return super().get_permissions()

    def get(self, request, pk):
        # One not offered is the editors' alone.
        shown = CompanyAsk.objects.all() if request.user.is_staff else CompanyAsk.objects.filter(active=True)
        ask = get_object_or_404(shown, pk=pk)
        context = self.ask_context(request, [ask])
        return Response(CompanyAskSerializer(ask, context=context).data)

    def put(self, request, pk):
        with transaction.atomic():
            # Locked before it is read, as a task is: the save writes the whole row.
            ask = get_object_or_404(CompanyAsk.objects.select_for_update(), pk=pk)
            serializer = CompanyAskSerializer(ask, data=request.data, context={"request": request})
            serializer.is_valid(raise_exception=True)
            serializer.save()
        return Response(serializer.data)

    def delete(self, request, pk):
        """An ask nobody used is deleted. One a volunteer wrote words for, or put to
        the company, is taken off the board and kept: deleting it would delete
        their words and their record with it."""
        with transaction.atomic():
            ask = get_object_or_404(CompanyAsk.objects.select_for_update(), pk=pk)
            if ask.drafts.exists() or ask.shares.exists():
                CompanyAsk.objects.filter(pk=ask.pk).update(active=False)
                return Response({"id": ask.id, "archived": True})
            ask.delete()
        return Response(status=204)


class AskDraftView(APIView):
    """GET, POST or DELETE this person's own words for one ask.

    A draft is one person's: nobody else sees it, and nobody else can take it
    away. It never changes the shared ask."""

    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        ask = get_object_or_404(CompanyAsk, pk=pk, active=True)
        draft = CompanyAskDraft.objects.filter(user=request.user, ask=ask).first()
        return Response({
            "id": ask.id,
            "draft": draft.text if draft else "",
            "quote": ask.quote,
        })

    def post(self, request, pk):
        ask = get_object_or_404(CompanyAsk, pk=pk, active=True)
        serializer = DraftSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        draft, _ = CompanyAskDraft.objects.update_or_create(
            user=request.user, ask=ask,
            defaults={"text": serializer.validated_data["text"]})
        return Response({"id": ask.id, "draft": draft.text})

    def delete(self, request, pk):
        ask = get_object_or_404(CompanyAsk, pk=pk, active=True)
        CompanyAskDraft.objects.filter(user=request.user, ask=ask).delete()
        return Response(status=204)


class AskShareView(APIView):
    """POST that this person put the ask to its company."""

    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        ask = get_object_or_404(CompanyAsk, pk=pk, active=True)
        CompanyAskShare.objects.get_or_create(user=request.user, ask=ask)
        return Response({"id": ask.id, "asked": True})


urls = [
    path("asks/", AskListView.as_view()),
    path("asks/<int:pk>/", AskDetailView.as_view()),
    path("asks/<int:pk>/draft/", AskDraftView.as_view()),
    path("asks/<int:pk>/share/", AskShareView.as_view()),
]
