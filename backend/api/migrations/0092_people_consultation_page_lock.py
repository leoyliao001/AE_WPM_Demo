from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("api", "0091_alter_migrationteam_role"),
    ]

    operations = [
        migrations.AddField(
            model_name="peopleconsultationchecklist",
            name="locked_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="peopleconsultationchecklist",
            name="locked_by",
            field=models.CharField(blank=True, default="", max_length=254),
        ),
        migrations.AddField(
            model_name="peopleconsultationchecklist",
            name="lock_history",
            field=models.JSONField(default=list),
        ),
    ]
