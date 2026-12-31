"""Toll Gates artefact progress shared by Toll Gates and the Portfolio.

Artefact states come from the Gantt phase tracker; phase and RAG follow the
Project Health Status lifecycle stage and its current-stage health.
"""
from api.services.lifecycle_stage import project_lifecycle_status
from api.services.project_stage_health import (
    AT_RISK,
    COMPLETED,
    DELAYED,
    NOT_PLANNED,
    ON_TRACK,
    project_gantt_context,
    project_stage_health,
)
from api.models import ProjectPhaseArtefactRisk, ProjectPhaseArtefactRiskEvent

SECURED, IN_PROGRESS, NOT_STARTED = "secured", "in_progress", "not_started"

PHASE_TO_GANTT_STAGE = {
    "initiating": "initiate",
    "planning": "plan",
    "executing": "execute",
    "monitor-control": "monitor_control",
    "closing": "close_realize_value",
}

SOURCE_TO_GANTT_ARTEFACT = {
    "stakeholders": "stakeholder-registration",
    "opportunity": "opportunity-assessment",
    "scope_statement": "scope-statement",
    "business_case": "business-case",
    "project_charter": "project-charter",
    "approvals": "approvals",
    "people_consultation": "people-consultation",
    "resources": "resources",
    "access_enablement": "access-enablement",
    "business_impact_analysis": "safety-resilience",
    "knowledge-transfer": "knowledge-transfer",
    "baseline_kpis": "baseline-kpis",
    "lessons_learnt": "lessons-learnt",
    "bau_controls": "decisions-agreements",
}

# Toll Gates artefact source -> Gantt phase tracker task id.
SOURCE_PHASE_IDS = {
    "stakeholders": "phase-stakeholder-registration",
    "opportunity": "phase-opportunity-assessment",
    "scope_statement": "phase-scope-statement",
    "business_case": "phase-business-case",
    "project_charter": "phase-project-charter",
    "approvals": "phase-approvals",
    "people_consultation": "phase-people-consultation",
    "resources": "phase-resources",
    "access_enablement": "phase-access-enablement",
    "business_impact_analysis": "phase-safety-resilience",
    "knowledge-transfer": "phase-knowledge-transfer",
    "baseline_kpis": "phase-baseline-kpis",
    "lessons_learnt": "phase-lessons-learnt",
    "bau_controls": "phase-decisions-agreements",
}

TOLL_GATE_STAGES = [
    {"id": "initiating", "title": "Initiate", "items": [
        ("Stakeholder Registration", "stakeholders"),
        ("Opportunity Assessment", "opportunity"),
        ("Scope Statement", "scope_statement"),
        ("Business Case", "business_case"),
        ("Project Charter", "project_charter"),
        ("Approvals", "approvals"),
        ("People Consultation & Compliance", "people_consultation"),
        ("Resources (FTE)", "resources"),
        ("Access & Enablement Requirements", "access_enablement"),
        ("Safety & Resilience", "business_impact_analysis"),
        ("Gantt", "gantt:initiate"),
    ]},
    {"id": "planning", "title": "Plan", "items": [
        ("Gantt", "gantt:plan"),
        ("Resources (FTE)", "resources"),
        ("Knowledge Transfer", "knowledge-transfer"),
        ("Baseline & KPIs", "baseline_kpis"),
    ]},
    {"id": "executing", "title": "Execute", "items": [
        ("Gantt", "gantt:execute"),
        ("Access and enablement requirements", "access_enablement"),
        ("Knowledge transfer", "knowledge-transfer"),
    ]},
    {"id": "monitor-control", "title": "Monitor & Control", "items": [
        ("Gantt", "gantt:monitor_control"),
        ("Baseline & KPIs", "baseline_kpis"),
        ("Safety & Resilience", "business_impact_analysis"),
    ]},
    {"id": "closing", "title": "Close & Realise Value", "items": [
        ("Gantt", "gantt:close_realize_value"),
        ("Resources (FTE)", "resources"),
        ("Lessons Learnt", "lessons_learnt"),
        ("Decisions & Agreements", "bau_controls"),
    ]},
]

RAG_ON_TRACK, RAG_AT_RISK, RAG_OFF_TRACK, RAG_NOT_PLANNED = "on_track", "at_risk", "off_track", "not_planned"

LIFECYCLE_TITLES = {
    "initiate": "Initiate",
    "plan": "Plan",
    "execute": "Execute",
    "monitor_control": "Monitor & Control",
    "close_realize_value": "Close & Realise Value",
}


def _gantt_stage_status(tree, cohort_mode, stage_id):
    # Pending Resources can omit cohort rows, so a fully planned visible subset is not enough.
    stage = next((entry for entry in tree["stages"] if entry["id"] == stage_id), None)
    if not stage:
        return NOT_STARTED
    leaves = [
        row
        for artefact in stage["artefacts"]
        for milestone in artefact["milestones"]
        for row in (milestone["cohorts"] if milestone["cohortTracked"] else [milestone])
    ]
    planned = sum(1 for row in leaves if (row.get("plan") or {}).get("start"))
    if leaves and planned == len(leaves) and cohort_mode in ("default", "cohorts"):
        return SECURED
    return IN_PROGRESS if planned else NOT_STARTED


HEALTH_TO_RAG = {
    DELAYED: RAG_OFF_TRACK,
    AT_RISK: RAG_AT_RISK,
    NOT_PLANNED: RAG_NOT_PLANNED,
    ON_TRACK: RAG_ON_TRACK,
    COMPLETED: RAG_ON_TRACK,
}


def schedule_rag(stage_health, lifecycle):
    """Same rule as the Project Health Status Health column, mapped to Portfolio RAG."""
    if lifecycle["lifecycleCompleted"]:
        return RAG_ON_TRACK
    current = next((stage for stage in stage_health if stage["id"] == lifecycle["lifecycleStage"]), None)
    return HEALTH_TO_RAG[current["health"]] if current else RAG_NOT_PLANNED


def project_progress(project, today=None, include_risk_history=False):
    states, cohort_mode, tree = project_gantt_context(project)
    prefetched_risks = getattr(project, "_prefetched_objects_cache", {}).get("phase_artefact_risks")
    risk_by_key = {
        (risk.stage, risk.artefact_id): risk
        for risk in (
            prefetched_risks
            if prefetched_risks is not None
            else ProjectPhaseArtefactRisk.objects.filter(project=project)
        )
    }
    risk_history_by_key = {}
    if include_risk_history:
        prefetched_events = getattr(project, "_prefetched_objects_cache", {}).get(
            "phase_artefact_risk_events"
        )
        events = (
            prefetched_events
            if prefetched_events is not None
            else ProjectPhaseArtefactRiskEvent.objects.filter(project=project).order_by(
                "-changed_at", "-pk"
            )
        )
        for event in events:
            risk_history_by_key.setdefault(
                (event.stage, event.artefact_id), []
            ).append({
                "action": event.action,
                "changedBy": event.changed_by,
                "changedAt": event.changed_at.isoformat(),
                "previousAtRisk": event.previous_at_risk,
                "atRisk": event.at_risk,
                "previousComment": event.previous_comment,
                "comment": event.comment,
            })

    stages = []
    for stage in TOLL_GATE_STAGES:
        gantt_stage_id = PHASE_TO_GANTT_STAGE[stage["id"]]
        gantt_stage_data = next((entry for entry in tree["stages"] if entry["id"] == gantt_stage_id), None)
        items = []
        for label, source in stage["items"]:
            if source.startswith("gantt:"):
                gantt_item_stage = source.split(":", 1)[1]
                items.append({
                    "label": label,
                    "source": "gantt",
                    "ganttStage": gantt_item_stage,
                    "status": _gantt_stage_status(tree, cohort_mode, gantt_item_stage),
                    "needsReview": False,
                    "openItems": 0,
                })
                continue
            state = states.get(SOURCE_PHASE_IDS[source], {})
            gantt_artefact_id = SOURCE_TO_GANTT_ARTEFACT[source]
            gantt_artefact = next(
                (entry for entry in gantt_stage_data["artefacts"] if entry["id"] == gantt_artefact_id),
                None,
            ) if gantt_stage_data else None
            risk = risk_by_key.get((gantt_stage_id, gantt_artefact_id))
            items.append({
                "label": label,
                "source": source,
                "status": state.get("status", NOT_STARTED),
                "ganttStatus": gantt_artefact["status"] if gantt_artefact else NOT_STARTED,
                "riskArtefactId": gantt_artefact_id,
                "manualAtRisk": bool(risk and risk.is_at_risk),
                "riskComment": risk.comment if risk and risk.is_at_risk else "",
                "riskHistory": risk_history_by_key.get((gantt_stage_id, gantt_artefact_id), []),
                "needsReview": bool(state.get("needsReview")),
                "openItems": state.get("openItems", 0) if source == "people_consultation" else 0,
            })
        secured = sum(1 for item in items if item["status"] == SECURED)
        stages.append({
            "id": stage["id"],
            "title": stage["title"],
            "items": items,
            "secured": secured,
            "total": len(items),
        })

    total = sum(stage["total"] for stage in stages)
    secured = sum(stage["secured"] for stage in stages)
    lifecycle = project_lifecycle_status(project, states=states)
    return {
        "stages": stages,
        "secured": secured,
        "total": total,
        "pct": int(secured * 100 / total + 0.5) if total else 0,
        # Same lifecycle stage and Health rule as Project Health Status.
        "phase": LIFECYCLE_TITLES[lifecycle["lifecycleStage"]],
        "rag": schedule_rag(project_stage_health(project, today, tree=tree), lifecycle),
    }
