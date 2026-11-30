from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("api", "0083_projectattributesaccess_baseline_kpis")]

    operations = [
        migrations.AddField(
            model_name="opportunityassessmentscope",
            name="locked_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="opportunityassessmentscope",
            name="locked_by",
            field=models.CharField(blank=True, default="", max_length=254),
        ),
        migrations.AddField(
            model_name="opportunityassessmentscope",
            name="unlock_history",
            field=models.JSONField(default=list),
        ),
    ]
