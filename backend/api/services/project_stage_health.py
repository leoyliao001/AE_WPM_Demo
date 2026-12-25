"""Stage-level project health for the Leadership Hub Project Health Overview.

Each Gantt stage is judged on its collapsed Planned End (the latest milestone or
cohort Planned End in the stage), today's date and whether every stage item is complete.
"""
from datetime import date

from django.conf import settings

from api.services.gantt_milestones import build_milestone_tree

COMPLETED, ON_TRACK, AT_RISK, DELAYED, NOT_PLANNED = (
    "completed", "on_track", "at_risk", "delayed", "not_planned"
)


def at_risk_days():
    return int(getattr(settings, "WPM_HEALTH_AT_RISK_DAYS", 7))


def _days_until_end(planned_end, today):
    return (date.fromisoformat(planned_end) - today).days if planned_end else None


def health_status(planned_end, completed, today):
    if completed:
        return COMPLETED
    if not planned_end:
        return NOT_PLANNED
    days_left = _days_until_end(planned_end, today)
    if days_left < 0:
        return DELAYED
    return AT_RISK if days_left <= at_risk_days() else ON_TRACK


def _schedule_dates(plan, actual_end, today):
    return {
        "plannedStart": plan["start"] if plan else None,
        "plannedEnd": plan["end"] if plan else None,
        "actualEnd": actual_end,
        "daysUntilPlannedEnd": _days_until_end(plan["end"], today) if plan else None,
    }


def _leaf_rows(milestone):
    return milestone["cohorts"] if milestone["cohortTracked"] else [milestone]


def project_gantt_context(project):
    """Phase states, cohort mode and milestone tree — the same inputs as the Gantt page."""
    from api.views.project_gantt import _gantt_cohort_configuration, _phase_tracker_states

    plan = getattr(project, "gantt_plan", None)
    states = _phase_tracker_states(project, plan)
    resources_ready = states.get("phase-resources", {}).get("status") == "secured"
    mode, names = _gantt_cohort_configuration(project, resources_ready)
    tree = build_milestone_tree(project, plan, states, [""] if mode == "project" else names)
    return states, mode, tree


def project_stage_health(project, today=None, tree=None):
    today = today or date.today()
    if tree is None:
        _, _, tree = project_gantt_context(project)

    stages = []
    for stage in tree["stages"]:
        dates = _schedule_dates(stage["plan"], stage["actual"]["end"] if stage["actual"] else None, today)
        items = []
        for artefact in stage["artefacts"]:
            for milestone in artefact["milestones"]:
                for row in _leaf_rows(milestone):
                    end = row["plan"]["end"] if row["plan"] else None
                    status = health_status(end, row["status"] == "completed", today)
                    items.append({
                        "artefactId": artefact["id"],
                        "artefact": artefact["name"],
                        "milestoneId": milestone["id"],
                        "milestone": milestone["name"],
                        "cohort": row.get("cohort") or "",
                        **_schedule_dates(row["plan"], row["completedAt"][:10] if row["completedAt"] else None, today),
                        "health": status,
                    })
        stages.append({
            "id": stage["id"],
            **dates,
            "health": health_status(dates["plannedEnd"], stage["status"] == "completed", today),
            "items": items,
        })
    return stages
