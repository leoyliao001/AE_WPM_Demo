from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("api", "0088_projectpageeditleaseaudit_projectpageeditlease"),
    ]

    operations = [
        migrations.AddField(
            model_name="stakeholderregistration",
            name="page_locked_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="stakeholderregistration",
            name="page_locked_by",
            field=models.CharField(blank=True, default="", max_length=254),
        ),
    ]
