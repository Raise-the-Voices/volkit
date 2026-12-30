"""Sign-in: OIDC against OIDC_ISSUER (LinkedTrust by default), ending in a Django
session on this host. The provider keeps its own session, so a person already
signed in anywhere else passes straight through (CONTRACT.md section 1)."""

from urllib.parse import urlsplit

from django.conf import settings
from django.contrib.auth import get_user_model, login
from django.db import transaction
from django.shortcuts import redirect, render
from django.urls import path
from django.utils.http import url_has_allowed_host_and_scheme
from linkedtrust_auth import views as lt
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from . import milestones
from .forget import MOVED, forget_address
from .models import Identity
from .people import admin_at_sign_in
from .session import EMAIL_VERIFIED, is_address

NEXT_KEY = "signin_next"
# Somebody pressed Sign out in this browser and nobody has signed in since.
SIGNED_OUT = "signed_out"
# The `error` of a sign-in to an account that is switched off.
INACTIVE = "inactive"


def safe_next(request, raw):
    """A path on this host, or a URL on an origin in EMBED_ORIGINS (a page that
    sent the person here to sign in). Anything else goes home."""
    if not raw:
        return "/"
    if url_has_allowed_host_and_scheme(raw, allowed_hosts={request.get_host()},
                                       require_https=request.is_secure()):
        return raw
    try:
        parts = urlsplit(raw)
    except ValueError:  # not an address at all
        return "/"
    if f"{parts.scheme}://{parts.netloc}" in settings.EMBED_ORIGINS:
        return raw
    return "/"


def login_page(request):
    """The way to the provider. It is a page, not a redirect, when the last sign-in failed
    and after Sign out: the provider keeps its own session, so going straight on would sign
    the person back in without asking, or let the next person at a shared computer in."""
    nxt = safe_next(request, request.GET.get("next"))
    if request.user.is_authenticated:
        return redirect(nxt)
    if "signed_out" in request.GET:
        request.session[SIGNED_OUT] = True
    signed_out = SIGNED_OUT in request.session
    error = request.GET.get("error", "")
    # A sign-in that failed comes back without `next`: where the person was going is still kept.
    if "next" in request.GET or not error:
        request.session[NEXT_KEY] = nxt
    if settings.AUTH_PROVIDERS == ["linkedtrust"] and not error and not signed_out:
        return redirect("linkedtrust_start")
    return render(request, "dashboard/login.html", {
        "providers": settings.AUTH_PROVIDERS,
        "error": error,
        "inactive": error == INACTIVE,
        "signed_out": signed_out,
        "provider_url": settings.OIDC_ISSUER,
    })


@transaction.atomic
def person_for(userinfo):
    """The person this sign-in belongs to.

    1. Already seen: by the provider's id for them (`sub`).
    2. Else an existing account, only when the provider says the email is verified,
       exactly one account has it, and that account has no id from this provider yet.
       Anything looser lets whoever controls a matching email take over an account.
    3. Else a new account.

    An email the provider has not verified is never stored: adding a person by email
    (dashboard.people) trusts the address on an account, and would make whoever typed
    someone else's address an admin. It is stored at a later sign-in that verifies it,
    unless another account has it by then. A person who changed their email with the
    provider gets the new one here the same way: the old address may be someone else's now.
    """
    User = get_user_model()
    sub = str(userinfo.get("sub") or "")
    email = (userinfo.get("email") or "").strip().lower()
    if userinfo.get("email_verified") is not True:
        email = ""
    if not sub:
        raise ValueError("sign-in answer has no subject")
    found = Identity.objects.select_related("user").filter(issuer=settings.OIDC_ISSUER, sub=sub).first()
    if found:
        user = found.user
        if email and user.email.lower() != email and not User.objects.filter(email__iexact=email).exists():
            # Nothing of the account says the old address after this, so the history lets go of it
            # now: a deletion later could not find it.
            for old in {user.email, user.username}:
                if old.lower() != email:
                    forget_address(old, MOVED)
            # The username was made from the old address, so it goes too. Somebody with a
            # password types theirs at the admin, so that one stays.
            if user.email and user.username.lower().startswith(user.email.lower()) and not user.has_usable_password():
                user.username = free_username(User, email)
            user.email = email
            user.save(update_fields=["email", "username"])
        fill_name(user, userinfo)
        return user
    user = None
    if email:
        matches = list(User.objects.filter(email__iexact=email)[:2])
        if len(matches) == 1 and not matches[0].identities.filter(issuer=settings.OIDC_ISSUER).exists():
            user = matches[0]
    if user is None:
        user = User.objects.create_user(
            username=free_username(User, email or f"{sub}@{urlsplit(settings.OIDC_ISSUER).netloc}"),
            email=email,
            first_name=name_from(userinfo),
        )
        user.set_unusable_password()
        user.save()
    else:
        fill_name(user, userinfo)
    Identity.objects.create(user=user, issuer=settings.OIDC_ISSUER, sub=sub)
    return user


def name_from(userinfo):
    """The person's name as the provider gives it, or nothing. An email address in its
    place is not a name: other volunteers are shown the name, never the address."""
    name = str(userinfo.get("name") or "").strip()
    return "" if is_address(name) else name[:150]


def fill_name(user, userinfo):
    """Give an account with no name at all the provider's. An account added by email
    (dashboard.people) starts without one. A name that is there is never changed."""
    name = name_from(userinfo)
    if name and not user.get_full_name():
        user.first_name = name
        user.save(update_fields=["first_name"])


def free_username(User, wanted):
    name, n = wanted[:150], 1
    while User.objects.filter(username=name).exists():
        n += 1
        suffix = f"-{n}"
        name = wanted[:150 - len(suffix)] + suffix
    return name


class Callback(lt.CallbackView):
    """The provider sends the person back here. Sign them in to this host and send
    them where they were going."""

    def get_or_create_user(self, userinfo):
        self._person = person_for(userinfo)
        # What was verified is the address of this sign-in. When the account keeps another
        # one (the new address belongs to a second account), that one is not verified.
        verified = userinfo.get("email_verified") is True
        said = (userinfo.get("email") or "").strip().lower()
        self._email_verified = verified and bool(said) and self._person.email.lower() == said
        # A coordinator named in VOLKIT_ADMIN_EMAILS is an admin here from the first sign-in,
        # until the setting no longer names them.
        self._person.is_staff = admin_at_sign_in(
            self._person.pk, said if verified else "", str(userinfo["sub"]))
        return self._person, {}

    def _success(self, request, tokens):
        # Django keeps no session for an account that is switched off: the page would send the
        # person back here, and round again without a word.
        if not self._person.is_active:
            return self._fail(request, INACTIVE)
        login(request, self._person, backend="django.contrib.auth.backends.ModelBackend")
        milestones.signed_in(self._person)
        # VolKit: "My articles" matches Ghost authors by email, so only a verified one.
        request.session[EMAIL_VERIFIED] = self._email_verified
        request.session.pop(SIGNED_OUT, None)
        return redirect(safe_next(request, request.session.pop(NEXT_KEY, "/")))

    def _fail(self, request, error_code):
        return redirect(f"/auth/login/?error={error_code}")


class ViewerView(APIView):
    """Who is signed in now, for a page the browser kept (static/session.js): the number of
    the account that page was drawn for, or null. It says nothing else about them."""

    permission_classes = [AllowAny]

    def get(self, request):
        return Response({"viewer": request.user.pk}, headers={"Cache-Control": "no-store"})


urls = [
    path("me/viewer/", ViewerView.as_view()),
]
