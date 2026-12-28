"""The admin's home, in the order a person works in.

Django lists every table of an app under one heading, by the alphabet, so the
tables an editor opens every day stand between the ones only a developer reads.
Here the same tables are put under headings that say what they are for. Nothing
is added and nothing is hidden: a table shows to whoever could already open it,
and one this file does not name still shows, under the last heading.
"""

from django.contrib import admin
from django.contrib.admin.apps import AdminConfig

# Heading -> the tables under it, by model name, in the order they are read.
GROUPS = [
    ("Everyday work", ["task", "event", "shareablepost", "companyask", "certificaterequest"]),
    ("Rules and settings", ["certificate", "pointsrule", "claimrule", "navplace", "app"]),
    ("What volunteers did", ["taskclaim", "boardclaim"]),
    ("People and access", ["user", "group", "deletionrequest"]),
    ("Technical records", ["identity", "onboardingstate", "dashlayout", "postshare",
                           "companyaskdraft", "companyaskshare", "volunteermilestone"]),
]
OTHER = "Other tables"


def grouped(app_list: list[dict]) -> list[dict]:
    """Django's list of apps, as this file's headings: each a list entry of the
    same shape, so the admin's own templates draw it."""
    found = {m["object_name"].lower(): (app, m) for app in app_list for m in app["models"]}
    out = []
    for name, wanted in GROUPS + [(OTHER, sorted(set(found) - {n for _, names in GROUPS for n in names}))]:
        rows = [found[n] for n in wanted if n in found]
        if not rows:
            continue
        app = rows[0][0]
        out.append({"name": name, "app_label": app["app_label"], "app_url": app["app_url"],
                    "has_module_perms": True, "models": [m for _, m in rows]})
    return out


class VolKitAdminSite(admin.AdminSite):
    def get_app_list(self, request, app_label=None):
        app_list = super().get_app_list(request, app_label)
        # One app's own page (/admin/dashboard/) stays Django's: it is that app's tables.
        return app_list if app_label else grouped(app_list)


class VolKitAdminConfig(AdminConfig):
    default_site = "dashboard.adminsite.VolKitAdminSite"
