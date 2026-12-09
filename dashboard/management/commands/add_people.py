"""Add people from the command line, the same way /people/ does.

    manage.py add_people a@example.org b@example.org [--admin]
"""

from django.core.management.base import BaseCommand, CommandError

from dashboard.people import add_person, parse_emails


class Command(BaseCommand):
    help = "Add people here, to the CRM and to the task board, by email."

    def add_arguments(self, parser):
        parser.add_argument("emails", nargs="+")
        parser.add_argument("--admin", action="store_true", help="make them admins")

    def handle(self, *args, emails, admin, **opts):
        good, bad = parse_emails(" ".join(emails))
        if bad:
            raise CommandError(f"not an email: {', '.join(bad)}")
        failed = False
        for email in good:
            steps = add_person(email, admin=admin)
            failed |= not all(s.ok for s in steps)
            self.stdout.write(f"{email}: " + "; ".join(f"{s.place} {'ok' if s.ok else 'FAILED'}: {s.said}" for s in steps))
        if failed:
            raise CommandError("some places failed; see above")
