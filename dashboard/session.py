"""What this app keeps in the session about the person who signed in.

Sign-in writes these; the parts that need them read them here, so no one has to
reach into the sign-in module's own names."""

EMAIL_VERIFIED = "email_verified"


def email_verified(request):
    """Whether the sign-in said the person's email is verified."""
    return bool(request.session.get(EMAIL_VERIFIED))


def name_of(user):
    """What this app calls a person: their name, their email, their username.

    The sign-in gives a name and an email, and a name is not always there. The
    first one there is used, and a name is never made up: a person with no name
    at all is the empty string."""
    if user is None:
        return ""
    return user.get_full_name() or user.email or user.get_username()
