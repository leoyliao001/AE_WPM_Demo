from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("api", "0099_gantt_milestones")]

    operations = [
        migrations.AddField(
            model_name="projectresources",
            name="no_cohorts_required",
            field=models.BooleanField(default=False),
        ),
    ]
