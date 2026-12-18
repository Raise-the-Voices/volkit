"""The Case Advocate certificate becomes a row, so its number is an admin's to
change. Every task that counted toward a certificate points at it, so nothing a
volunteer sees changes when this ships."""

from django.db import migrations

SLUG = "case-advocate"


def forward(apps, schema_editor):
    Certificate = apps.get_model("dashboard", "Certificate")
    Task = apps.get_model("dashboard", "Task")
    certificate, _ = Certificate.objects.get_or_create(slug=SLUG, defaults={
        "name": "Case Advocate",
        "description": "For finishing case tasks.",
        "tasks_required": 5,
        "active": True,
    })
    Task.objects.filter(counts_toward_certificate=True).update(certificate=certificate)


def backward(apps, schema_editor):
    """The boolean is back from what the tasks point at."""
    Task = apps.get_model("dashboard", "Task")
    Task.objects.filter(certificate__isnull=False).update(counts_toward_certificate=True)
    Task.objects.filter(certificate__isnull=True).update(counts_toward_certificate=False)


class Migration(migrations.Migration):

    dependencies = [
        ("dashboard", "0012_certificates"),
    ]

    operations = [
        migrations.RunPython(forward, backward),
    ]
