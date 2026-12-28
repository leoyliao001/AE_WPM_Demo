"""Project lifecycle stage used by the Migration Dashboard phase distribution.

Return the first unfinished phase, or Close & Realize Value after Monitor & Control.
"""
from collections import Counter

from api.models import BaselineKpiRecord, LearningCapabilityRecord, ProjectGanttPlan, ProjectResources
from api.services.learning_capability import learning_progress_summary, training_scores_complete
from api.services.project_artefacts import HR_HIRING_TYPES, scope_source, scope_version_matches

LIFECYCLE_STAGES = ("initiate", "plan", "execute", "monitor_control", "close_realize_value")

# Access and Safety are checked in Execute and Monitor & Control respectively.
INITIATE_PHASES = (
    "phase-stakeholder-registration",
    "phase-opportunity-assessment",
    "phase-scope-statement",
    "phase-business-case",
    "phase-project-charter",
    "phase-approvals",
    "phase-gantt",
)


def _resources_confirmed(resources, source):
    # Mirrors the Project Phases card: submitted and still based on the current scope.
    return bool(resources and resources.status == "confirmed" and scope_version_matches(resources.source_version, source))


def _hr_taa_complete(resources, source):
    rows = resources.rows if resources and isinstance(resources.rows, list) else []
    return bool(
        source["ready"]
        and rows
        and len(rows) == source["population"]
        and all(
            row.get("requisitionId") and row.get("hiringStatus") == "Onboarded"
            for row in rows
            if isinstance(row, dict) and row.get("hiringType") in HR_HIRING_TYPES
        )
    )


def _plan_training_complete(learning):
    if not learning:
        return False
    stages = learning_progress_summary(learning.state, bool(learning.evidence))["stages"]
    # Foundational Training (stage 0) and Area Knowledge Transfer (delivery owner and material).
    return all(stage == 100 for stage in stages[:3])


def _baseline_cohorts(project, resources):
    from api.views.project_gantt import _cohort_names

    cohorts = _cohort_names(resources.rows if resources and isinstance(resources.rows, list) else [])
    baseline = BaselineKpiRecord.objects.filter(project=project).first()
    saved = baseline.state.get("cohorts", {}) if baseline and isinstance(baseline.state, dict) else {}
    if not isinstance(saved, dict):
        return {}
    return {name: saved.get(name) for name in cohorts}


def _weekly_results_complete(cohorts):
    from api.views.baseline_kpis import _cohort_data

    # Use the same week padding as the KPI page, including Hypercare extensions.
    return bool(cohorts) and all(
        value is not None and str(value).strip()
        for name, data in cohorts.items()
        for kpi in _cohort_data(name, data, "")["kpis"]
        for value in kpi["weeklyValues"]
    )


def project_lifecycle_status(project, states=None):
    """`states` may be reused from the Gantt context; only artefact statuses are read here."""
    from api.views.project_gantt import _phase_tracker_states

    plan = ProjectGanttPlan.objects.filter(project=project).first()
    if states is None:
        states = _phase_tracker_states(project, plan, include_charter_review=False)
    stage = _current_stage(project, plan, states)
    completed = stage == "close_realize_value" and all(
        states.get(item, {}).get("status") == "secured"
        for item in ("phase-lessons-learnt", "phase-decisions-agreements")
    )
    return {"lifecycleStage": stage, "lifecycleCompleted": completed}


def _current_stage(project, plan, states):
    resources = ProjectResources.objects.filter(project=project).first()
    source = scope_source(project)

    initiate_done = _resources_confirmed(resources, source) and all(
        states.get(phase, {}).get("status") == "secured" for phase in INITIATE_PHASES
    )
    if not initiate_done:
        return "initiate"

    learning = LearningCapabilityRecord.objects.filter(project=project).first()
    cohorts = _baseline_cohorts(project, resources)
    plan_done = (
        _hr_taa_complete(resources, source)
        and bool(plan)
        and _plan_training_complete(learning)
        and cohorts
        and all(isinstance(c, dict) and c.get("setupSubmitted") for c in cohorts.values())
    )
    if not plan_done:
        return "plan"

    if states.get("phase-access-enablement", {}).get("status") != "secured":
        return "execute"
    cohort_sizes = Counter(str(row.get("cohort") or "").strip() for row in resources.rows)
    if not learning.evidence or not training_scores_complete(learning.state, cohort_sizes):
        return "execute"
    if states.get("phase-safety-resilience", {}).get("status") != "secured" or not _weekly_results_complete(cohorts):
        return "monitor_control"
    return "close_realize_value"
