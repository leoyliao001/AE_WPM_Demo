import json
from pathlib import Path

from django.db import migrations, models


def seed_migration_intake_options(apps, schema_editor):
    Option = apps.get_model("api", "MigrationIntakeOption")
    Submission = apps.get_model("api", "MigrationIntakeSubmission")
    database = schema_editor.connection.alias
    data_directory = Path(__file__).resolve().parent.parent / "data"
    with (data_directory / "intake_options.json").open(encoding="utf-8") as source:
        intake = json.load(source)
    with (data_directory / "languageOptions.json").open(encoding="utf-8") as source:
        languages = json.load(source)

    rows = []

    def add(category, value, label=None, parent_value=""):
        rows.append(Option(
            category=category,
            value=value,
            label=label or value,
            parent_value=parent_value,
            sort_order=len(rows),
        ))

    for item in intake["migrationTypes"]:
        add("migration_type", item["value"], item["label"])
    programs = {
        str(program).strip()
        for program in (
        Submission.objects.using(database)
        .exclude(program__isnull=True)
        .exclude(program="")
        .values_list("program", flat=True)
        .distinct()
        .order_by("program")
        )
        if str(program).strip()
    }
    for program in sorted(programs):
        add("program", program)
    for region, areas in intake["regionAreaMapping"].items():
        add("region", region)
        for area in areas:
            add("area", area, parent_value=region)
    for area, countries in intake["areaCountryMapping"].items():
        for country in countries:
            add("country", country, parent_value=area)
    for area, mapping in intake["areaLocationMapping"].items():
        for site in mapping.get("supportingSites", []):
            add("default_site", site, parent_value=area)
    for site in intake["customLocationStrategyOptions"]:
        add("custom_site", site)
    for function, products in intake["functionProductMapping"].items():
        add("function", function)
        for product in products:
            add("product", product, parent_value=function)
    for language in languages:
        add("language", language)
    Option.objects.using(database).bulk_create(rows)


class Migration(migrations.Migration):

    dependencies = [
        ("api", "0111_scope_migratable_fte_replace_final"),
    ]

    operations = [
        migrations.CreateModel(
            name="MigrationIntakeOption",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("category", models.CharField(choices=[
                    ("migration_type", "Migration Type"),
                    ("program", "Program"),
                    ("region", "Region"),
                    ("area", "Area"),
                    ("country", "Country"),
                    ("default_site", "Default Location Strategy"),
                    ("custom_site", "Custom Location Strategy"),
                    ("function", "Function"),
                    ("product", "Product"),
                    ("language", "Language"),
                ], max_length=32)),
                ("value", models.CharField(max_length=255)),
                ("label", models.CharField(max_length=255)),
                ("parent_value", models.CharField(blank=True, default="", max_length=255)),
                ("is_active", models.BooleanField(default=True)),
                ("sort_order", models.PositiveIntegerField(default=0)),
                ("revision", models.PositiveIntegerField(default=0)),
                ("updated_by", models.CharField(blank=True, default="", max_length=254)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={
                "db_table": "migration_intake_option",
                "ordering": ["category", "parent_value", "sort_order", "value"],
            },
        ),
        migrations.AddConstraint(
            model_name="migrationintakeoption",
            constraint=models.UniqueConstraint(
                fields=("category", "parent_value", "value"),
                name="migration_intake_option_unique_parent_value",
            ),
        ),
        migrations.RunPython(seed_migration_intake_options, migrations.RunPython.noop),
    ]
