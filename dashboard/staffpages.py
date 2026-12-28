"""The staff's pages, written once: what each is called, which URL name it has, and who is offered it.

The account menu (`nav.links_for`) and the row on every staff page (`_staff_nav.html`) read this
list. The home page's strip does not: its links are written in `_admin_strip.html`. A link here
grants nothing: each page checks the person itself. The Django admin is not on the list; the
account menu adds it last by its own rule."""

from dataclasses import dataclass

from django.urls import reverse


@dataclass(frozen=True)
class StaffPage:
    label: str
    url_name: str
    superuser_only: bool = False

    def offered_to(self, user) -> bool:
        return bool(user.is_superuser if self.superuser_only else user.is_staff)

    def path(self) -> str:
        return reverse(self.url_name)


# In the order a person reads them.
PAGES = (
    StaffPage("Volunteer numbers", "people-progress"),
    StaffPage("Finished tasks", "task-completions"),
    StaffPage("Certificate requests", "certificate-requests"),
    StaffPage("Add people", "people"),
    StaffPage("Account deletions", "deletions", superuser_only=True),
)


def for_user(user) -> list[StaffPage]:
    """The pages this person is offered, in order. A volunteer gets none."""
    if not getattr(user, "is_authenticated", False):
        return []
    return [p for p in PAGES if p.offered_to(user)]
