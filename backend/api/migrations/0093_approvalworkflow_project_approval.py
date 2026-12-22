from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("api", "0092_people_consultation_page_lock")]
    operations = [
        migrations.AddField(
            model_name="approvalworkflow",
            name="project_approval",
            field=models.JSONField(blank=True, default=dict),
        ),
    ]
