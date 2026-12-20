import django.core.validators
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('dashboard', '0021_taskclaim_task_protect'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name='task',
            name='points',
            field=models.PositiveSmallIntegerField(default=1, help_text='What finishing it is worth. Each person who finishes it is credited this many.', validators=[django.core.validators.MinValueValidator(1), django.core.validators.MaxValueValidator(100)]),
        ),
        migrations.AddField(
            model_name='taskclaim',
            name='points',
            field=models.PositiveSmallIntegerField(blank=True, default=None, help_text='What the task was worth when this was finished. Empty while it is not done.', null=True),
        ),
    ]
