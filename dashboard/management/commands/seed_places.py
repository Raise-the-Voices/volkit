"""Create the apps and nav places listed in a JSON file, if missing.
Rows that exist are left alone: after the first deploy they are admin data.

A place the row knows takes its address from the setting that gives it, so a
seed points at the places this app is set for: the addresses in the file are
the ones of the place, and where the setting says otherwise the setting wins.
A place the row does not know keeps the address in the file."""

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
            NavPlace.objects.get_or_create(label=n["label"], defaults={"url": url, "order": i})
