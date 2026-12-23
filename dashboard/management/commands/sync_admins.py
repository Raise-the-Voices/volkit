"""Take admin away from people whose email was taken out of VOLKIT_ADMIN_EMAILS.

    manage.py sync_admins

Run it after the setting changes: otherwise they stay admins until they next sign
in. Admins made at /people/ or in the Django admin are left alone."""

from django.core.management.base import BaseCommand

from dashboard.people import revoke_removed_admins


class Command(BaseCommand):
    help = "Take admin away from people VOLKIT_ADMIN_EMAILS no longer names."

    def handle(self, **options):
        self.stdout.write(f"no longer admins: {revoke_removed_admins()}")
