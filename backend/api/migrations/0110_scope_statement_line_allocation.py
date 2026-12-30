from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("api", "0109_remove_opportunityassessment_location"),
    ]

    operations = [
        migrations.CreateModel(
            name="ScopeStatementLineAllocation",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("gsc", models.CharField(max_length=128)),
                ("country", models.CharField(max_length=128)),
                ("migratable_fte", models.PositiveIntegerField(default=0)),
                ("final_fte", models.PositiveIntegerField(default=0)),
                (
                    "line",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="allocations",
                        to="api.scopestatementline",
                    ),
                ),
            ],
            options={
                "db_table": "scope_statement_line_allocation",
                "ordering": ["gsc", "country", "id"],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("line", "gsc", "country"),
                        name="scope_alloc_unique_line_gsc_country",
                    ),
                ],
            },
        ),
    ]
