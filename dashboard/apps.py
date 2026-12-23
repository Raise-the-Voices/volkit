from django.apps import AppConfig, apps as global_apps
from django.db.models.signals import post_migrate

# The two groups a fresh install starts with: name -> {model: the permissions it gets}.
# Staff are put in one of them instead of being given permissions one by one.
STARTER_GROUPS = {
    "Content editors": {
        "task": ("add", "change", "delete", "view"),
        "event": ("add", "change", "delete", "view"),
        "shareablepost": ("add", "change", "delete", "view"),
        "companyask": ("add", "change", "delete", "view"),
        "certificate": ("add", "change", "view"),
    },
    "Certificate reviewers": {
        "certificaterequest": ("view", "change"),
        "certificate": ("view",),
        "taskclaim": ("view",),
        "boardclaim": ("view",),
    },
}


def make_starter_groups(sender, **kwargs):
    """Make the starter groups, once. A group that exists is left as it is: whoever
    changed its permissions in the admin keeps what they chose."""
    from django.contrib.auth.management import create_permissions
    from django.contrib.auth.models import Group, Permission

    create_permissions(sender, verbosity=0, apps=kwargs.get("apps") or global_apps, using=kwargs.get("using", "default"))
    for name, models in STARTER_GROUPS.items():
        group, made = Group.objects.get_or_create(name=name)
        if not made:
            continue
        codenames = [f"{action}_{model}" for model, actions in models.items() for action in actions]
        group.permissions.set(Permission.objects.filter(
            content_type__app_label="dashboard", codename__in=codenames))


class FrameConfig(AppConfig):
    name = "dashboard"

    def ready(self):
        post_migrate.connect(make_starter_groups, sender=self)
