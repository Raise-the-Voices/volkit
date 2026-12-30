"""What this app keeps in the session about the person who signed in.

Sign-in writes these; the parts that need them read them here, so no one has to
reach into the sign-in module's own names."""

from django.contrib.auth.views import redirect_to_login

EMAIL_VERIFIED = "email_verified"
# In the address a person comes back to when the form they sent met an ended session.
UNSENT = "unsent"


def to_sign_in(request):
    """To the sign-in, and back to this page. A form sent after the session ended comes back
    empty and nothing was done, so the address says so and the page can (`unsent`). Nothing
    of what was typed is kept."""
    if request.method == "POST":
        return redirect_to_login(f"{request.path}?{UNSENT}=1", "/auth/login/")
    return redirect_to_login(request.get_full_path(), "/auth/login/")


def unsent(request):
    """Whether this page is being shown because the form sent before the sign-in went nowhere."""
    return request.method == "GET" and UNSENT in request.GET


def email_verified(request):
    """Whether the sign-in said the person's email is verified."""
    return bool(request.session.get(EMAIL_VERIFIED))


# What stands in another person's place when all there is to call them by is an address.
SOMEBODY = "another volunteer"


def name_of(user):
    """What this app calls a person to themselves and to the staff: their name, their
    email, their username. Never what one volunteer is told about another: that is
    `name_for`.

    The sign-in gives a name and an email, and a name is not always there. The
    first one there is used, and a name is never made up: a person with no name
    at all is the empty string."""
    if user is None:
        return ""
    return user.get_full_name() or user.email or user.get_username()


def is_address(text):
    """Whether a name is, or holds, an email address."""
    return isinstance(text, str) and "@" in text


def name_for(viewer, user):
    """What `viewer` is told `user` is called.

    A person is told their own name as `name_of` has it. Anyone else is their full name
    or the empty string, and the page says "another volunteer": the email is theirs, and
    the username is made from it, so neither is passed on. A name that is an address
    (a sign-in may give one) is no name either."""
    if user is None:
        return ""
    if viewer is not None and user.pk == viewer.pk:
        return name_of(user)
    name = user.get_full_name()
    return "" if is_address(name) else name


def is_called(user, name):
    """Whether a name another system gives, with no id, is this person's: one of the
    names this app knows them by. A blank name is nobody's."""
    name = (name or "").strip().casefold()
    return bool(name) and name in {
        known.strip().casefold() for known in (user.get_full_name(), user.email, user.get_username())}
