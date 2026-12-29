from django.db import migrations

DEFAULT_COHORT = "Default Cohort"


def move_project_level_cohort_milestones(apps, schema_editor):
    """Confirmed "no cohorts" Resources now plan as the Default Cohort; keep their plans."""
    from api.services.gantt_milestones import MILESTONES, item_id

    ProjectResources = apps.get_model("api", "ProjectResources")
    ProjectGanttPlan = apps.get_model("api", "ProjectGanttPlan")
    ProjectMilestoneCompletion = apps.get_model("api", "ProjectMilestoneCompletion")
    cohort_ids = [milestone["id"] for milestone in MILESTONES if milestone.get("cohort")]
    for record in ProjectResources.objects.filter(no_cohorts_required=True):
        plan = ProjectGanttPlan.objects.filter(project_id=record.project_id).first()
        milestones = plan.milestones if plan and isinstance(plan.milestones, dict) else {}
        items = milestones.get("items")
        if isinstance(items, dict):
            moved = dict(items)
            for milestone_id in cohort_ids:
                if milestone_id in moved:
                    moved.setdefault(item_id(milestone_id, DEFAULT_COHORT), moved[milestone_id])
                    del moved[milestone_id]
            if moved != items:
                plan.milestones = {**milestones, "items": moved}
                plan.save(update_fields=["milestones"])
        completions = ProjectMilestoneCompletion.objects.filter(project_id=record.project_id, milestone_id__in=cohort_ids)
        for completion in completions.filter(cohort=""):
            if completions.filter(milestone_id=completion.milestone_id, cohort=DEFAULT_COHORT).exists():
                completion.delete()
            else:
                completion.cohort = DEFAULT_COHORT
                completion.save(update_fields=["cohort"])
        record.no_cohorts_required = False
        record.save(update_fields=["no_cohorts_required"])


class Migration(migrations.Migration):
    dependencies = [("api", "0104_projectresources_use_custom_cohorts")]

    operations = [migrations.RunPython(move_project_level_cohort_milestones, migrations.RunPython.noop)]
