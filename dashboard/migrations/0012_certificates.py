import dashboard.models
import django.core.validators
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('dashboard', '0011_postshare_ghost_id'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='Certificate',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('name', models.CharField(help_text='What the certificate is called.', max_length=80)),
                ('slug', models.SlugField(help_text='Its name in addresses.', unique=True)),
                ('description', models.CharField(blank=True, help_text='One short line on what it is for.', max_length=200)),
                ('tasks_required', models.PositiveSmallIntegerField(default=5, help_text='How many of its tasks a volunteer finishes before they can ask for it.', validators=[django.core.validators.MinValueValidator(1), django.core.validators.MaxValueValidator(100)])),
                ('active', models.BooleanField(default=True, help_text='Whether it is offered at all.')),
                ('order', models.PositiveSmallIntegerField(default=0, help_text='The order the certificates are shown in.')),
            ],
            options={
                'ordering': ['order', 'id'],
            },
        ),
        migrations.AddField(
            model_name='task',
            name='certificate',
            field=models.ForeignKey(blank=True, help_text='The certificate this task counts toward. Empty: it counts toward none.', null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='tasks', to='dashboard.certificate'),
        ),
        migrations.CreateModel(
            name='CertificateRequest',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('requested_at', models.DateTimeField(auto_now_add=True)),
                ('issued_at', models.DateTimeField(blank=True, default=None, null=True)),
                ('link', models.URLField(blank=True, help_text='Where the certificate is. Set when it is issued.', max_length=300, validators=[dashboard.models.web_link])),
                ('certificate', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='requests', to='dashboard.certificate')),
                ('issued_by', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='certificates_issued', to=settings.AUTH_USER_MODEL)),
                ('user', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='certificate_requests', to=settings.AUTH_USER_MODEL)),
            ],
            options={
                'ordering': ['-requested_at'],
                'constraints': [models.UniqueConstraint(fields=('user', 'certificate'), name='uniq_certificate_request'), models.CheckConstraint(condition=models.Q(models.Q(('issued_at__isnull', True), ('link', '')), models.Q(('issued_at__isnull', False), models.Q(('link', ''), _negated=True)), _connector='OR'), name='certificate_issued_iff_link')],
            },
        ),
    ]
