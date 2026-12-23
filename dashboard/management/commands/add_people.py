"""Add people from the command line, the same way /people/ does.

    manage.py add_people a@example.org b@example.org [--admin]

    --dry-run      say what would happen, change nothing
    --no-crm       do not touch the CRM
    --no-board     do not touch the task board
"""

from django.core.management.base import BaseCommand, CommandError

from dashboard.people import BATCH_LIMIT, Batch, add_person, parse_emails


class Command(BaseCommand):
    help = "Add people here, to the CRM and to the task board, by email."

    def add_arguments(self, parser):
        parser.add_argument("emails", nargs="+")
        parser.add_argument("--admin", action="store_true", help="make them admins")
        parser.add_argument("--dry-run", action="store_true",
                            help="say what would happen, change nothing")
        parser.add_argument("--no-crm", action="store_true", help="do not touch the CRM")
        parser.add_argument("--no-board", action="store_true",
                            help="do not touch the task board")

    def handle(self, *args, emails, admin, dry_run, no_crm, no_board, **opts):
        good, bad, over = parse_emails(" ".join(emails))
        if bad:
            # The good ones are still added: one bad address is not a reason to
            # hold up the rest, and the page at /people/ does the same.
            self.stderr.write(f"not an email, not added: {', '.join(bad)}")
        if over:
            raise CommandError(f"too many addresses: at most {BATCH_LIMIT} at a time")
        if not good:
            raise CommandError("no addresses to add")

        failed = False
        batch = Batch()  # no time limit: nothing kills a command
        for email in good:
            if dry_run:
                self.stdout.write(f"{email}: would be added"
                                  + (" as an admin" if admin else ""))
                continue
            steps = add_person(email, admin=admin, skip_crm=no_crm, skip_board=no_board,
                               batch=batch)
            failed |= not all(s.ok for s in steps)
            self.stdout.write(f"{email}: " + "; ".join(
                f"{s.place} {'ok' if s.ok else 'FAILED'}: {s.said}" for s in steps))
        if failed:
            raise CommandError("some places failed; see above")
