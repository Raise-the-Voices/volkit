"""A task gets a capacity, and a claim is no longer unique across a task.

Every task that exists gets capacity 1, so each one is still held by one person
at a time. The one-holder rule moves from the database to the claim view, which
locks the task and counts (dashboard/tasks.py).

Going back puts the unique constraint on the task again. That fails when a task
has more than one claim, because the database then refuses the second row of the
same task: remove the extra claims before reversing.
"""

import django.core.validators
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('dashboard', '0015_ask_region_reason_checked'),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name='taskclaim',
            name='uniq_task_claim_task',
        ),
        migrations.AddField(
            model_name='task',
            name='capacity',
            field=models.PositiveSmallIntegerField(default=1, help_text='How many people can take it. 1: one person at a time.', validators=[django.core.validators.MinValueValidator(1), django.core.validators.MaxValueValidator(500)]),
        ),
    ]
