"""How long a sign-in lasts: three days, on the cookie and in the database."""

from datetime import timedelta

import pytest
from django.contrib.sessions.middleware import SessionMiddleware
from django.contrib.sessions.models import Session
from django.http import HttpResponse
from django.utils import timezone


@pytest.mark.django_db
def test_a_sign_in_lasts_three_days(rf, settings):
    def sign_in(request):
        request.session["signed_in"] = True
        return HttpResponse()

    response = SessionMiddleware(sign_in)(rf.get("/"))

    assert response.cookies[settings.SESSION_COOKIE_NAME]["max-age"] == 3 * 24 * 60 * 60
    left = Session.objects.get().expire_date - timezone.now()
    assert timedelta(days=2, hours=23) < left <= timedelta(days=3)


def test_the_cookies_are_sent_over_https_only(settings):
    """The tests run with DEBUG off, as the server does (deploy/ansible/templates/env.j2)."""
    assert settings.SESSION_COOKIE_SECURE and settings.CSRF_COOKIE_SECURE
