"""A local sign-in for the preview, and nothing else.

The real sign-in is LinkedTrust: the provider's callback ends in a Django session
on this host, and it marks the person's email verified. There is no password
path, on purpose (CLAUDE.md: "Sign-in with django-linkedtrust-auth. No password
path").

No LinkedTrust client is registered for this project — not here, and not in the
deployed copy — so the preview cannot use it. This view stands in for it,
locally: it signs one of the seeded people in and writes the same session the
provider's callback writes, so the parts that ask "is this email verified?"
behave as they do in production.

It is a preview affordance. It lives in the preview worktree only, it is never
committed, and it must not be.

It is a POST form with a CSRF token, not a bare GET link, so it is not a
one-click sign-in from any page that can make the browser send the request.
"""

from django.contrib.auth import get_user_model, login
from django.shortcuts import redirect, render
from django.urls import path
from django.views.decorators.http import require_POST

from .session import EMAIL_VERIFIED

# The people the preview offers, and the address each one signs in with.
PEOPLE = ["volunteer@example.com", "editor@example.com"]


def _page(request):
    """The choice: which of the seeded people to sign in as."""
    return render(request, "dashboard/preview_login.html", {"people": PEOPLE})


@require_POST
def preview_login(request):
    """Sign one of the seeded people in, as the provider's callback would."""
    email = (request.POST.get("as") or "").strip().lower()
    if email not in PEOPLE:
        return redirect("/")
    user = get_user_model().objects.filter(email=email).first()
    if user is None:
        return redirect("/")
    login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    # The provider said the address is verified, and this stands in for it.
    request.session[EMAIL_VERIFIED] = True
    nxt = request.POST.get("next") or "/"
    return redirect(nxt)


urls = [
    path("preview-login/", _page, name="preview-login"),
    path("preview-login/do/", preview_login, name="preview-login-do"),
]
