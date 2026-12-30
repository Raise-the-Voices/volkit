"""The signed-in person's own arrangement of one dashboard: GET, PUT, DELETE.

The arrangement is theirs: nobody else writes it, and this app copies nothing from it."""

import json

from django.urls import path
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .inputs import storable
from .models import DashLayout


class LayoutView(APIView):
    """GET/PUT/DELETE the signed-in person's own arrangement of one dashboard."""

    permission_classes = [IsAuthenticated]

    MAX_BYTES = 32_000
    MAX_ROWS = 20  # one per dashboard; the name comes from the URL, so it is bounded

    def get(self, request, dashboard):
        row = DashLayout.objects.filter(user=request.user, dashboard=dashboard).first()
        return Response({"layout": row.layout if row else {}})

    def put(self, request, dashboard):
        layout = request.data.get("layout") if isinstance(request.data, dict) else None
        if not isinstance(layout, dict) or len(json.dumps(layout)) > self.MAX_BYTES:
            return Response({"detail": "layout must be an object under 32 KB"}, status=400)
        if not storable(layout):
            return Response({"detail": "layout holds something that cannot be kept"}, status=400)
        mine = DashLayout.objects.filter(user=request.user)
        if mine.count() >= self.MAX_ROWS and not mine.filter(dashboard=dashboard).exists():
            return Response({"detail": "too many dashboards"}, status=400)
        DashLayout.objects.update_or_create(user=request.user, dashboard=dashboard, defaults={"layout": layout})
        return Response({"layout": layout})

    def delete(self, request, dashboard):
        DashLayout.objects.filter(user=request.user, dashboard=dashboard).delete()
        return Response({"layout": {}})


urls = [
    path("me/layouts/<slug:dashboard>/", LayoutView.as_view()),
]
