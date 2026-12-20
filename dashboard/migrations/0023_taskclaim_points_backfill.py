"""A claim finished before points existed is worth what its task is worth now.

That is the only number there is for it. The constraint that ties points to the
finish comes in the next migration, once every finished claim has its points."""

from django.db import migrations
from django.db.models import OuterRef, Subquery


def credit_finished_claims(apps, schema_editor):
    Task = apps.get_model("dashboard", "Task")
    TaskClaim = apps.get_model("dashboard", "TaskClaim")
    TaskClaim.objects.filter(completed_at__isnull=False, points__isnull=True).update(
        points=Subquery(Task.objects.filter(pk=OuterRef("task_id")).values("points")[:1]))


class Migration(migrations.Migration):

    dependencies = [("dashboard", "0022_task_points")]

    operations = [migrations.RunPython(credit_finished_claims, migrations.RunPython.noop)]
