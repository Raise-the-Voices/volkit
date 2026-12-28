"""Taking a person's name out of the admin's history, for the two places that delete an account:
the admin's own page (dashboard/admin.py) and the superuser's page of requests (dashboard/deletions.py)."""

from django.contrib.admin.models import LogEntry
from django.contrib.auth import get_user_model
from django.contrib.contenttypes.models import ContentType
from django.db.models import CASCADE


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
                                ).update(object_repr="a deleted account", change_message="")
