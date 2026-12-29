from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("api", "0103_opportunity_assessment_business_criticality")]

    operations = [
        migrations.AddField(
            model_name="projectresources",
            name="use_custom_cohorts",
            field=models.BooleanField(default=False),
        ),
    ]
