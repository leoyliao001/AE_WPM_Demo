import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("api", "0098_merge_intake_program_and_summary_removal"),
    ]

    operations = [
        migrations.AddField(
            model_name="projectganttplan",
            name="milestones",
            field=models.JSONField(
                blank=True,
                default=dict,
                help_text=(
                    "{items: {<milestoneId>[::<cohort>]: {plan:{start,end}, owner:{email,name}, "
                    "comments:[{id, at, text, updatedBy, fromPlan, toPlan}]}}}"
                ),
            ),
        ),
        migrations.CreateModel(
            name="ProjectMilestoneCompletion",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("milestone_id", models.CharField(max_length=80)),
                ("cohort", models.CharField(blank=True, default="", max_length=255)),
                ("completed_at", models.DateTimeField()),
                ("completed_by", models.CharField(blank=True, default="", max_length=254)),
                (
                    "project",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="milestone_completions",
                        to="api.migrationintakesubmission",
                    ),
                ),
            ],
            options={
                "db_table": "project_milestone_completion",
                "constraints": [
                    models.UniqueConstraint(
                        fields=("project", "milestone_id", "cohort"),
                        name="uniq_project_milestone_cohort",
                    )
                ],
            },
        ),
    ]
