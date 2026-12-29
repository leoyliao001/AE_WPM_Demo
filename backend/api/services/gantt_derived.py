"""Gantt milestone completion derived from artefact pages.

Resources (Execution / HR-TAA / Area tabs, per cohort), Knowledge Transfer (GSC L&D and Area plan
tabs and Training Scores, per cohort), Baseline & KPIs (KPI definition and
Hypercare close, per cohort), Safety & Resilience (questionnaire submit, BCP Reviewed) and
Lessons Learnt (lesson submitted).
"""
from datetime import datetime

from django.utils import timezone
from django.utils.dateparse import parse_datetime

from api.models import BaselineKpiRecord, BusinessImpactAnalysis, LearningCapabilityRecord, LessonLearnt, ProjectMilestoneCompletion, ProjectResources
from api.services.business_impact_analysis import context as business_impact_context, effective_questionnaire

# Resources tab -> milestone completed by that tab's per-cohort Complete button.
RESOURCE_TAB_MILESTONES = {
    "execution": "resources-execution-complete",
    "hr": "resources-hr-joined",
}
# Knowledge Transfer tab -> milestone completed by that tab's per-cohort Complete button.
KT_TAB_MILESTONES = {
    "foundation": "kt-gsc-training-plan",
    "area": "kt-area-transfer-plan",
    "gsc-scores": "kt-gsc-training-scores",
    "area-scores": "kt-area-training-scores",
}
# Training Scores completions -> the per-FTE score field they lock.
KT_SCORE_FIELDS = {"gsc-scores": "foundation", "area-scores": "kt"}
KT_ARTEFACT_COMPLETION_KEY = "_artefactCompletion"
KT_TAB_LABELS = {
    "foundation": "GSC L&D Foundational Training", "area": "Area Knowledge Transfer",
    "gsc-scores": "GSC training scores", "area-scores": "Area training scores",
}


def _as_datetime(value):
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str) and value:
        parsed = parse_datetime(value)
    else:
        return None
    if parsed and timezone.is_naive(parsed):
        parsed = timezone.make_aware(parsed, timezone.get_default_timezone())
    return parsed


def _state(complete, started, entries=()):
    """entries: iterable of (completed_at, completed_by); the latest one is the Actual."""
    dated = [(_as_datetime(at), by or "") for at, by in entries]
    dated = [item for item in dated if item[0]]
    at, by = max(dated, key=lambda item: item[0]) if complete and dated else (None, "")
    return {"complete": bool(complete), "started": bool(started or complete), "completedAt": at, "completedBy": by}


def cohort_rows(rows, cohort):
    return [
        row for row in rows
        if isinstance(row, dict) and str(row.get("cohort") or "").strip() == cohort
    ]


def resource_tab_completions(project, tab_milestones=None):
    """{(tab, cohort): ProjectMilestoneCompletion} for per-cohort Complete tabs (Resources by default)."""
    by_milestone = {milestone: tab for tab, milestone in (tab_milestones or RESOURCE_TAB_MILESTONES).items()}
    return {
        (by_milestone[record.milestone_id], record.cohort): record
        for record in ProjectMilestoneCompletion.objects.filter(
            project=project, milestone_id__in=by_milestone
        )
    }


def _kt_cells(entry):
    if not isinstance(entry, dict):
        return []
    children = [item for item in (entry.get("l4") or {}).values() if isinstance(item, dict)] if isinstance(entry.get("l4"), dict) else []
    return children if entry.get("expanded") else [entry]


def _straight_to_kt(state, cohort):
    plan = (state.get("plans") or {}).get(cohort) if isinstance(state.get("plans"), dict) else None
    try:
        return not (isinstance(plan, dict) and float(plan.get("fdays") or 0) > 0)
    except (TypeError, ValueError):
        return True


def _score_rows(state, cohort):
    rows = (state.get("scores") or {}).get(cohort) if isinstance(state.get("scores"), dict) else None
    return [row for row in rows if isinstance(row, dict)] if isinstance(rows, list) else []


def _valid_score(value):
    if isinstance(value, bool) or value in (None, ""):
        return False
    try:
        return 0 <= float(value) <= 100
    except (TypeError, ValueError):
        return False


def kt_tab_started(state, tab, cohort):
    if tab in KT_SCORE_FIELDS:
        return any(str(row.get(KT_SCORE_FIELDS[tab]) or "").strip() for row in _score_rows(state, cohort))
    if tab == "foundation":
        plan = (state.get("plans") or {}).get(cohort) if isinstance(state.get("plans"), dict) else None
        return isinstance(plan, dict) and any(str(plan.get(key) or "").strip() for key in ("start", "fdays", "trainer", "details"))
    entries = (state.get("kt") or {}).get(cohort) if isinstance(state.get("kt"), dict) else None
    return isinstance(entries, dict) and any(cell.get("deliveredBy") for entry in entries.values() for cell in _kt_cells(entry))


def kt_completion_blockers(state, tab, cohort, fte_count=0):
    """Readiness check before a Knowledge Transfer cohort tab can be completed."""
    if tab in KT_SCORE_FIELDS:
        if tab == "gsc-scores" and _straight_to_kt(state, cohort):
            return []
        field = KT_SCORE_FIELDS[tab]
        rows = _score_rows(state, cohort)
        scored = sum(1 for row in rows if _valid_score(row.get(field)))
        expected = max(fte_count, len(rows))
        if not expected or scored < expected:
            label = "Foundational score" if tab == "gsc-scores" else "KT score"
            return [f"{cohort}: enter a {label} for every FTE ({scored} / {expected} scored) and save before completing."]
        return []
    if tab == "foundation":
        plan = (state.get("plans") or {}).get(cohort) if isinstance(state.get("plans"), dict) else None
        plan = plan if isinstance(plan, dict) else {}
        missing = [label for key, label in (("start", "Start date"), ("fdays", "Foundational (days)"), ("trainer", "L&D Trainer")) if str(plan.get(key) if plan.get(key) is not None else "").strip() == ""]
        return [f"{cohort}: enter {', '.join(missing)} and save before completing."] if missing else []
    entries = (state.get("kt") or {}).get(cohort) if isinstance(state.get("kt"), dict) else None
    entries = entries if isinstance(entries, dict) else {}
    process_count = state.get("processCount") if isinstance(state.get("processCount"), int) else 0
    updated = sum(
        1 for entry in entries.values()
        if (cells := _kt_cells(entry)) and all(cell.get("deliveredBy") for cell in cells)
    )
    if not entries or updated < process_count:
        return [f"{cohort}: set Training delivered by for every L3 / L4 process ({updated} / {process_count} updated) and save before completing."]
    return []


def kt_artefact_blockers(project, state, rows):
    sizes = {}
    for row in rows:
        name = str(row.get("cohort") or "").strip() if isinstance(row, dict) else ""
        if name:
            sizes[name] = sizes.get(name, 0) + 1
    if not sizes:
        return ["Add at least one cohort in Resources before completing Knowledge Transfer."]
    completions = resource_tab_completions(project, KT_TAB_MILESTONES)
    blockers = []
    for cohort, size in sizes.items():
        for tab, label in KT_TAB_LABELS.items():
            if (tab, cohort) not in completions:
                blockers.append(f"{cohort}: mark {label} Complete.")
            else:
                blockers.extend(f"{label}: {message}" for message in kt_completion_blockers(state, tab, cohort, size))
    return blockers


def impact_questionnaires(project, impact=None):
    impact = impact if impact is not None else BusinessImpactAnalysis.objects.filter(project=project).first()
    source, _ = business_impact_context(project, "")
    changed = bool(impact and impact.source_version != source["version"])
    data = impact.questionnaires if impact and isinstance(impact.questionnaires, dict) else {}
    return [
        effective_questionnaire(data.get(process["id"]), process, source, changed)
        for process in source["processes"]
    ]


def hypercare_state(data):
    kpis = [kpi for kpi in data.get("kpis", []) if isinstance(kpi, dict)] if isinstance(data.get("kpis"), list) else []
    return _state(
        bool(data.get("setupSubmitted")) and bool(kpis) and all(kpi.get("hypercareClosedAt") for kpi in kpis),
        any(kpi.get("hypercareClosedAt") or any(value is not None for value in kpi.get("weeklyValues") or []) for kpi in kpis),
        [(kpi.get("hypercareClosedAt"), kpi.get("hypercareClosedBy")) for kpi in kpis],
    )


def baseline_artefact_blockers(state, cohort_names):
    if not cohort_names:
        return ["Add at least one cohort in Resources before completing Baseline & KPIs."]
    cohorts = state.get("cohorts") if isinstance(state, dict) and isinstance(state.get("cohorts"), dict) else {}
    blockers = []
    for name in cohort_names:
        data = cohorts.get(name) if isinstance(cohorts.get(name), dict) else {}
        kpis = [kpi for kpi in data.get("kpis", []) if isinstance(kpi, dict)] if isinstance(data.get("kpis"), list) else []
        if not (data.get("setupSubmitted") and data.get("setupLocked", True)) or not kpis:
            blockers.append(f"{name}: complete and lock the KPI setup.")
            continue
        open_count = sum(1 for kpi in kpis if not kpi.get("hypercareClosedAt"))
        if open_count:
            blockers.append(f"{name}: close Hypercare for {open_count} of {len(kpis)} KPI{'s' if len(kpis) != 1 else ''}.")
    return blockers


def derived_states(project, cohort_names):
    """{item_id: state} for milestones whose completion comes from artefact page data."""
    from api.services.gantt_milestones import item_id
    from api.services.resource_cohorts import resource_cohort_rows

    states = {}
    resources = ProjectResources.objects.filter(project=project).first()
    rows = resource_cohort_rows(resources)
    completions = resource_tab_completions(project)
    kt_completions = resource_tab_completions(project, KT_TAB_MILESTONES)
    learning = LearningCapabilityRecord.objects.filter(project=project).first()
    learning_state = learning.state if learning and isinstance(learning.state, dict) else {}
    baseline = BaselineKpiRecord.objects.filter(project=project).first()
    baseline_state = baseline.state if baseline and isinstance(baseline.state, dict) else {}
    baseline_cohorts = baseline_state.get("cohorts") if isinstance(baseline_state.get("cohorts"), dict) else {}

    for cohort in cohort_names:
        members = cohort_rows(rows, cohort)
        for tab, milestone in RESOURCE_TAB_MILESTONES.items():
            record = completions.get((tab, cohort))
            started = bool(members) if tab == "execution" else any(
                (row.get("hiringStatus") or "") not in ("", "Pending", "Not Applicable") or row.get("actualDoj")
                for row in members
            )
            states[item_id(milestone, cohort)] = _state(
                record, started, [(record.completed_at, record.completed_by)] if record else []
            )
        states[item_id("resources-area-pid-release", cohort)] = _state(
            bool(members) and all(row.get("areaLockedAt") for row in members),
            any(row.get("areaPid") or row.get("areaLockedAt") for row in members),
            [(row.get("areaLockedAt"), row.get("areaLockedBy")) for row in members],
        )

        for tab, milestone in KT_TAB_MILESTONES.items():
            record = kt_completions.get((tab, cohort))
            states[item_id(milestone, cohort)] = _state(
                record, kt_tab_started(learning_state, tab, cohort),
                [(record.completed_at, record.completed_by)] if record else [],
            )

        data = baseline_cohorts.get(cohort) if isinstance(baseline_cohorts.get(cohort), dict) else {}
        defined = bool(data.get("setupSubmitted")) and bool(data.get("setupLocked", True))
        states[item_id("baseline-kpi-definition", cohort)] = _state(
            defined,
            bool(data),
            [(data.get("setupSubmittedAt") or (baseline.updated_at if baseline else None), data.get("setupSubmittedBy") or (baseline.updated_by if baseline else ""))],
        )
        states[item_id("hypercare-performance-closed", cohort)] = hypercare_state(data)

    impact = BusinessImpactAnalysis.objects.filter(project=project).first()
    questionnaires = impact_questionnaires(project, impact) if impact else []
    states["safety-area-questionnaire"] = _state(
        bool(questionnaires) and all(item["status"] in ("submitted", "signed_off") for item in questionnaires),
        bool(impact),
        [(item.get("submittedAt"), item.get("submittedBy")) for item in questionnaires],
    )
    reviews = [
        item.get("reviews", {}).get("resilience") if isinstance(item.get("reviews"), dict) else None
        for item in questionnaires
    ]
    states["safety-bcp-signoff"] = _state(
        bool(questionnaires) and all(isinstance(review, dict) for review in reviews),
        any(isinstance(item.get("reviews"), dict) and item["reviews"] for item in questionnaires),
        [(review.get("at"), review.get("by")) for review in reviews if isinstance(review, dict)],
    )
    lesson = LessonLearnt.objects.filter(project=project).order_by("created_at", "id").first()
    states["lessons-learnt-closed"] = _state(
        lesson is not None, lesson is not None,
        [(lesson.created_at, lesson.created_by)] if lesson else [],
    )
    return states
