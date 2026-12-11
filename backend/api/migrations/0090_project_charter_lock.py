from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("api", "0089_stakeholder_page_lock"),
    ]

    operations = [
        migrations.AddField(
            model_name="projectcharter",
            name="locked_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="projectcharter",
            name="locked_by",
            field=models.CharField(blank=True, default="", max_length=254),
        ),
        migrations.AddField(
            model_name="projectcharter",
            name="locked_snapshot",
            field=models.JSONField(default=dict),
        ),
        migrations.CreateModel(
            name="ProjectCharterAuditArchive",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("audit_log", models.JSONField(default=list)),
                ("last_revision", models.PositiveIntegerField(default=0)),
                ("project", models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, to="api.migrationintakesubmission")),
            ],
            options={"db_table": "project_charter_audit_archive"},
        ),
    ]
