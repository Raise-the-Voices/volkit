"""What this app keeps in the session about the person who signed in.

Sign-in writes these; the parts that need them read them here, so no one has to
reach into the sign-in module's own names."""

EMAIL_VERIFIED = "email_verified"


def email_verified(request):
    """Whether the sign-in said the person's email is verified."""
    return bool(request.session.get(EMAIL_VERIFIED))
