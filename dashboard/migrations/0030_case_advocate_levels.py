"""Case Advocate is the one certificate, and it has levels: Silver 2, Gold 3, Platinum 5.

The numbers are only where it starts. They are fields of the row, and the admin changes them
there whenever they like. The migration sets them only when the row has no levels at all, so a
number the admin already wrote is never touched, and a database without the row is left alone."""

from django.db import migrations

SLUG = "case-advocate"
START = {"silver_points": 2, "gold_points": 3, "platinum_points": 5}


def forward(apps, schema_editor):
    Certificate = apps.get_model("dashboard", "Certificate")
    Certificate.objects.filter(
        slug=SLUG, silver_points__isnull=True, gold_points__isnull=True, platinum_points__isnull=True,
    ).update(**START)


def backward(apps, schema_editor):
    """Only the numbers this migration wrote are taken back: an admin's own stay."""
    Certificate = apps.get_model("dashboard", "Certificate")
    Certificate.objects.filter(slug=SLUG, **START).update(
        silver_points=None, gold_points=None, platinum_points=None)


class Migration(migrations.Migration):

    dependencies = [
        ("dashboard", "0029_certificaterequest_linkedtrust_claim_id"),
    ]

    operations = [
        migrations.RunPython(forward, backward),
    ]
