"""Create the apps and nav places listed in a JSON file, if missing.
Rows that exist are left alone: after the first deploy they are admin data.

A place the row knows takes its address from the setting that gives it, so a
seed points at the places this app is set for: the addresses in the file are
the ones of the place, and where the setting says otherwise the setting wins.
A place the row does not know keeps the address in the file.

A row is found by its name and by its address, because a place is one place
however it is called: the seed that says "Task board" finds the row an older
seed wrote down as "Tasks", at the same address, and renames it. A row that is
there already under a different name for a different place is left alone, and
the seed's row is added beside it."""

import json

from django.core.management.base import BaseCommand

from dashboard.models import App, NavPlace
from dashboard.navtools import place_of


class Command(BaseCommand):
    help = "Create missing apps and nav places from a JSON file."

    def add_arguments(self, parser):
        parser.add_argument("path")

    def handle(self, path, **options):
        data = json.loads(open(path).read())
        for a in data.get("apps", []):
            App.objects.get_or_create(slug=a["slug"], defaults={k: a.get(k, "") for k in ("name", "app_url", "api_url", "embed_url")})
        for i, n in enumerate(data.get("nav", [])):
            place = place_of(n["label"])
            url = place["url"] if place else n["url"]
            row = NavPlace.objects.filter(label=n["label"]).first()
            if row is None:
                row = NavPlace.objects.filter(url=url).first()
            if row is None:
                NavPlace.objects.create(label=n["label"], url=url, order=i)
            elif row.label != n["label"]:
                # The same place, called something else. The name is the
                # seed's to give; the address is the admin's, and it stays.
                row.label = n["label"]
                row.save(update_fields=["label"])
