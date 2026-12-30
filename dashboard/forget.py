"""Taking a person's name out of the admin's history, for the two places that delete an account
(the admin's own page, dashboard/admin.py, and the superuser's page of requests, dashboard/deletions.py) and for the
sign-in that replaces an address (dashboard/auth.py)."""

import re

from django.contrib.admin.models import LogEntry
from django.contrib.auth import get_user_model
from django.contrib.contenttypes.models import ContentType
from django.db.models import CASCADE, Q

NOBODY = "a deleted account"
MOVED = "an earlier address"


def forget_in_history(people):
    """Take these people's names out of the admin's history, before they are deleted.

    The history keeps the text of each record it is about: an account's is its username,
    made from the email, and so is a claim's. What was done, when and by whom stays."""
    User = get_user_model()
    ids = list(people.values_list("pk", flat=True))
    about = [(User, ids)]
    for link in User._meta.related_objects:
        if link.on_delete is CASCADE and link.related_model is not LogEntry:
            rows = link.related_model._base_manager.filter(**{f"{link.field.name}__in": ids})
            about.append((link.related_model, list(rows.values_list("pk", flat=True))))
    for model, pks in about:
        LogEntry.objects.filter(content_type=ContentType.objects.get_for_model(model),
                                object_id__in=[str(pk) for pk in pks],
                                ).update(object_repr=NOBODY, change_message="")
    for user in User.objects.filter(pk__in=ids):
        for address in {user.email, user.username}:
            forget_address(address)


def forget_address(address, word=NOBODY):
    """The entries about records that are gone already (a claim let go, a request cancelled), and
    those of another record that name the person: only the address goes, and `word` stands for it.
    A username that is not an address is left: a plain word would match what is not about them."""
    if "@" not in address:
        return
    # The whole address: "ana@example.com" is not in "joana@example.com".
    whole = re.compile(rf"(?<![\w.+-]){re.escape(address)}(?![\w-]|\.\w)", re.IGNORECASE)
    for entry in LogEntry.objects.filter(Q(object_repr__icontains=address) | Q(change_message__icontains=address)):
        entry.object_repr = whole.sub(word, entry.object_repr)[:200]
        entry.change_message = whole.sub(word, entry.change_message)
        entry.save(update_fields=["object_repr", "change_message"])
