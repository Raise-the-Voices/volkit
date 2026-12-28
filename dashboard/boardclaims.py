"""A volunteer's claim on a task or story that lives on the task board.

The board keeps the work. This keeps one row per claimed item (`BoardClaim`): who,
which item, its title then, and when it was finished and for how many points.

  * POST   /api/board-claims/            {id}  take an item that the board shows open.
  * POST   /api/board-claims/<pk>/done/        "I finished it", once the board shows it closed.
  * DELETE /api/board-claims/<pk>/             let go of a claim that is not finished.

One holder per item. A finish is awarded only after one fresh read of that item shows
it closed on the board; a board that cannot be read, or shows it open, awards nothing.
Whoever closed it on the board does not matter: the holder earns it. A finished claim
is never undone and never let go. The board is never written to. With the board unset
every endpoint answers 404.
"""

from django.conf import settings
from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404
from django.urls import path
from django.utils import timezone
from rest_framework import serializers
from rest_framework.exceptions import APIException, NotFound
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .board import board_item, board_tasks, item_allowed, item_id, projects
from .expiry import release_expired
from .claimlimits import check_limit
from . import milestones
from .models import BOARD_ITEM_MAX, BOARD_TITLE_MAX, BoardClaim, PointsRule
from .session import SOMEBODY, is_address, is_called, name_for


class Conflict(APIException):
    status_code = 409
    default_detail = "This is taken by another volunteer."
    default_code = "conflict"


class BoardUnreadable(APIException):
    status_code = 503
    default_detail = "The board could not be read. Nothing was awarded."
    default_code = "board_unreadable"


def board_is_on():
    """Whether there is a board to claim from: its address and a project are set."""
    return bool(settings.VOLKIT_TASK_BOARD_URL.strip() and projects())


class ItemSerializer(serializers.Serializer):
    """What a claim is asked for: the row's id, and nothing else."""

    id = serializers.CharField(max_length=BOARD_ITEM_MAX, trim_whitespace=False)

    def validate_id(self, value):
        if not item_allowed(value):
            raise serializers.ValidationError("This is not a task of the board.")
        return value


def shown(claim, viewer):
    """A claim as the browser is told it: its id, the item, and what it earned."""
    return {"id": claim.pk, "item": claim.item, "mine": claim.user_id == viewer.id,
            "holder": name_for(viewer, claim.user), "done": claim.done_at is not None, "points": claim.points}


def assigned_elsewhere(row, user):
    """Whether the board gives this item to somebody who is not this person. The board
    tells a name and nothing else, so the names are compared, as the nav's count does.
    Who holds a claim of this app is never decided here: that is the claim's user."""
    who = (row.get("assignee") or {}).get("name")
    return bool(who) and not is_called(user, who)


def assignee_for(row, viewer):
    """The board's assignee as this reader is told it: somebody else whose name on the
    board is an email address is "another volunteer"."""
    assignee = row.get("assignee") or {}
    if is_address(assignee.get("name")) and (viewer is None or assigned_elsewhere(row, viewer)):
        return {"name": SOMEBODY, "initials": ""}
    return assignee


def taken_by_other(claim, viewer):
    who = name_for(viewer, claim.user)
    return Conflict({"detail": f"Taken by {who or SOMEBODY}.", "holder": who, "item": claim.item})


class BoardClaimView(APIView):
    """POST: take an item on."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        if not board_is_on():
            raise NotFound()
        serializer = ItemSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        item = serializer.validated_data["id"]
        rows = board_tasks()
        release_expired([item_id(r) for r in rows])
        held = BoardClaim.objects.filter(item=item).select_related("user").first()
        if held is not None:
            return self.held(request, held)
        # Only what the board shows open now can be taken. The list holds open
        # items only; a closed, unknown or unlisted one is simply not there.
        row = next((r for r in rows if item_id(r) == item), None)
        if row is None:
            raise NotFound("The board does not show this as open.")
        if assigned_elsewhere(row, request.user):
            who = assignee_for(row, request.user)["name"]
            raise Conflict({"detail": f"Assigned to {who} on the board.", "holder": who, "item": item})
        try:
            with transaction.atomic():
                check_limit(request.user)
                claim = BoardClaim.objects.create(user=request.user, item=item,
                                                  title=(row.get("title") or "")[:BOARD_TITLE_MAX])
                milestones.claimed(request.user)
        except IntegrityError:
            # Somebody else took it between the look and the write.
            held = BoardClaim.objects.filter(item=item).select_related("user").first()
            if held is None:
                raise
            return self.held(request, held)
        return Response(shown(claim, request.user), status=201)

    def held(self, request, held):
        """The item has a holder: the same person asking again is the same claim."""
        if held.user_id == request.user.id:
            return Response(shown(held, request.user))
        raise taken_by_other(held, request.user)


class BoardClaimDetailView(APIView):
    """DELETE: let go of a claim that is not finished."""

    permission_classes = [IsAuthenticated]

    def delete(self, request, pk):
        if not board_is_on():
            raise NotFound()
        with transaction.atomic():
            # Locked before it is looked at, so a finish at the same moment is never erased.
            claim = get_object_or_404(BoardClaim.objects.select_for_update(), pk=pk, user=request.user)
            if claim.done_at is not None:
                raise Conflict({"detail": "This is done; it stays done.", "id": claim.pk, "done": True})
            claim.delete()
        return Response(status=204)


class BoardClaimDoneView(APIView):
    """POST: the holder says they finished it. The board decides."""

    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        if not board_is_on():
            raise NotFound()
        claim = get_object_or_404(BoardClaim.objects.select_related("user"), pk=pk, user=request.user)
        if claim.done_at is not None:
            return Response(shown(claim, request.user))
        fresh = board_item(claim.item)
        if fresh is None:
            raise BoardUnreadable()
        if not fresh["is_closed"]:
            raise Conflict({"detail": "The board still shows it open.", "id": claim.pk, "done": False})
        with transaction.atomic():
            # The finish and its points are written together, once: the first
            # time it is finished is the time, and the rule's value then is the points.
            # A claim let go while the board was asked is gone: 404, nothing awarded.
            claim = get_object_or_404(
                BoardClaim.objects.select_for_update(of=("self",)).select_related("user"), pk=claim.pk)
            if claim.done_at is None:
                claim.points = PointsRule.load().board_task_points
                claim.done_at = timezone.now()
                claim.save(update_fields=["done_at", "points"])
        return Response(shown(claim, request.user))


urls = [
    path("board-claims/", BoardClaimView.as_view()),
    path("board-claims/<int:pk>/", BoardClaimDetailView.as_view()),
    path("board-claims/<int:pk>/done/", BoardClaimDoneView.as_view()),
]
