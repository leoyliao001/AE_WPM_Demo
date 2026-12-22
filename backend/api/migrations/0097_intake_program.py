from django.db import migrations, models
from django.db.models import F, Q


def backfill_program(apps, schema_editor):
    submission = apps.get_model("api", "MigrationIntakeSubmission")
    submission.objects.using(schema_editor.connection.alias).filter(
        Q(program__isnull=True) | Q(program="")
    ).update(program=F("project_name"))


class Migration(migrations.Migration):
    dependencies = [
        ("api", "0095_manualemailevidence"),
    ]

    operations = [
        migrations.AddField(
            model_name="migrationintakesubmission",
            name="program",
            field=models.CharField(blank=True, max_length=255, null=True),
        ),
        migrations.RunPython(backfill_program, migrations.RunPython.noop),
    ]
