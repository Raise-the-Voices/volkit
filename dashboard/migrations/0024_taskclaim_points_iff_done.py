from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [("dashboard", "0023_taskclaim_points_backfill")]

    operations = [
        migrations.AddConstraint(
            model_name="taskclaim",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("completed_at__isnull", True), ("points__isnull", True)),
                    models.Q(("completed_at__isnull", False), ("points__isnull", False)),
                    _connector="OR"),
                name="claim_points_iff_done"),
        ),
    ]
