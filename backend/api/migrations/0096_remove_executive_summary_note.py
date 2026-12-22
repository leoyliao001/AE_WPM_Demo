from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("api", "0095_manualemailevidence"),
    ]

    operations = [
        migrations.DeleteModel(name="ExecutiveSummaryNote"),
    ]
