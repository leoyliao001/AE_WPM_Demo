import hashlib
import json
from datetime import timedelta

from django.utils import timezone

from api.models import ApprovalWorkflow, ProjectGanttPlan, ScopeStatement, StakeholderRegistration
from api.views.project_gantt import (
    _gantt_cohort_configuration,
    _phase_tracker_states,
    _resource_cohort_names,
    merge_gantt_tasks_with_template,
)

LEADERSHIP_ROLES = (
    ("project_sponsor", "Project Sponsor"),
    ("elt", "ELT Sponsor"),
    ("area_poc", "Area POC (Lead)"),
    ("gsc_head_1", "GSC Lead (GSC Head-1)"),
    ("gpl", "GPL"),
    ("wpm_focals", "WPM Focal"),
)
SIGNOFF_ROLES = ("project_sponsor", "elt", "area_functional_leader", "gsc_head_1")
DELIVERABLES = (
    ("initiating", "1 Initiate > TG1",
     "Opportunity assessment, scope, business case, approvals and integrated plan",
     "initiate"),
    ("planning", "2 Plan > TG2",
     "Knowledge transfer and baseline KPIs",
     "plan"),
    ("executing", "3 Execute > TG3",
     "Resources, access enablement and safety readiness",
     "execute"),
    ("monitor-control", "4 Monitor & Control > TG4",
     "Baseline KPIs and safety & resilience monitoring",
     "monitor_control"),
    ("closing", "5 Closure > TG5",
     "Lessons learnt and decisions & agreements",
     "close_realize_value"),
)


def build_charter_sources(project, legacy=False):
    """legacy=True reproduces the pre-0107 fingerprint; only the data migration uses it."""
    from api.views.approval_cycle import _progress
    from api.models import BusinessCase
    from api.services.business_case import INTAKE_FIELDS, build_business_case, online_case_is_approved
    from api.services.scope_status import locked_migratable_fte

    scope = ScopeStatement.objects.filter(project=project).prefetch_related("lines").first()
    registry = StakeholderRegistration.objects.filter(project=project).first()
    plan = ProjectGanttPlan.objects.filter(project=project).first()
    workflow = ApprovalWorkflow.objects.filter(migration_request_id=project.migration_request_id).first()
    members = {person["id"]: person for person in (registry.team_members if registry else [])}
    assignments = registry.assignments if registry else {}

    def assigned_people(code):
        assignment = assignments.get(code, {})
        if not assignment.get("lockedAt") or assignment.get("notApplicable"):
            return []
        return [
            {"name": members[person_id]["fullName"], "email": members[person_id]["email"]}
            for person_id in assignment.get("personIds", [])
            if person_id in members
        ]

    leadership = [
        {"role": code, "label": label, "people": assigned_people(code)}
        for code, label in LEADERSHIP_ROLES
    ]
    signatories = [
        {"role": code, "people": assigned_people(code)}
        for code in SIGNOFF_ROLES
    ]
    lines = list(scope.lines.all()) if scope else []
    locked_migratable = locked_migratable_fte(scope, lines)
    scope_locked = bool(scope and not scope.review_required and locked_migratable is not None)
    migratable_fte = locked_migratable if scope_locked else None
    approval_progress = _progress(workflow) if workflow else None
    business_approved = bool(
        project.business_case_submission_date and approval_progress
        and approval_progress["step"] > approval_progress["seqLen"]
        and approval_progress["completed"]
    )
    online = BusinessCase.objects.filter(project=project).first()
    online_financials = build_business_case(project, online)[2] if online else None
    if online:
        business_approved = online_case_is_approved(project)
    phase_states = _phase_tracker_states(project, plan, include_charter_review=False)
    resources_ready = phase_states.get("phase-resources", {}).get("status") == "secured"
    _, cohort_names = _gantt_cohort_configuration(project, resources_ready)
    from api.services.gantt_milestones import build_milestone_tree
    milestone_tree = build_milestone_tree(project, plan, phase_states, cohort_names)
    stages_by_id = {stage["id"]: stage for stage in milestone_tree["stages"]}
    tasks, _ = merge_gantt_tasks_with_template(
        plan.tasks if plan else None,
        project.created_at,
        phase_states=phase_states,
    )
    planned_tasks, _ = merge_gantt_tasks_with_template(
        plan.tasks if plan else None,
        project.created_at,
        phase_states=phase_states,
        cohort_names=_resource_cohort_names(project),
    )

    deliverables = []
    for phase_id, label, text, stage_id in DELIVERABLES:
        stage = stages_by_id[stage_id]
        stage_plan = stage.get("plan")
        status_value = stage["status"]
        deliverables.append({
            "id": phase_id, "phase": label, "description": text,
            "timeline": f"{stage_plan['start']} - {stage_plan['end']}" if stage_plan else "",
            "status": "complete" if status_value == "completed" else status_value,
        })

    created_date = timezone.localtime(project.created_at).date()
    start_monday = created_date - timedelta(days=created_date.weekday()) + timedelta(weeks=1)

    def task_date_range(selected):
        ranges = [task["plan"] for task in selected if task.get("plan")]
        if not ranges:
            return ""
        start = start_monday + timedelta(weeks=min(item["startWeek"] for item in ranges) - 1)
        end = start_monday + timedelta(weeks=max(item["endWeek"] for item in ranges) - 1, days=6)
        return f"{start.isoformat()} - {end.isoformat()}"

    sites = (project.default_location_strategies or []) + (project.custom_location_strategies or [])
    route = f"{', '.join(project.areas or []) or 'Source not provided'} > {', '.join(sites) or 'Destination not provided'}"
    proposed_scope = project.proposed_scope or ""
    vision = f"Deliver {project.project_name}: {proposed_scope}"
    if migratable_fte is not None:
        vision += f" Transition {migratable_fte} locked Migratable FTE."
    criteria = []
    if migratable_fte is not None:
        criteria.append(f"{migratable_fte} FTE transitioned (locked Migratable FTE in Scope Statement).")
    sources = {
        "leadership": leadership,
        "signatories": signatories,
        "facts": [
            {"label": "Migration type", "value": project.migration_type, "source": "Intake"},
            {"label": "Function / Process", "value": " / ".join([project.function_name, ", ".join(project.products or [])]), "source": "Intake"},
            {"label": "Route", "value": route, "source": "Intake"},
            {"label": "Migratable FTE (locked)", "value": migratable_fte, "source": "Scope Statement"},
            {"label": "Timeline", "value": task_date_range(tasks), "source": "Saved Gantt plan"},
            {"label": "Recurring annual benefit",
             "value": (
                 f"USD {online_financials['metrics']['recurringAnnualBenefit']}"
                 if online_financials and online_financials["ready"] else None
             ), "source": "Business Case"},
        ],
        "scope": {"inScope": proposed_scope, "assumptions": scope.assumptions if scope else None},
        "deliverables": deliverables,
        "risks": online.details.get("risks") if online else None,
        "dependencies": online.details.get("dependencies") if online else None,
        "autoCriteria": criteria,
        "draftVision": vision[:10000],
        "completeness": [
            {"label": "Scope locked and Migratable FTE confirmed", "complete": scope_locked, "source": "scope-statement"},
            {"label": "Business Case approved", "complete": business_approved, "source": "business-case"},
            {"label": "All four sign-off roles locked in Stakeholder Registration", "complete": all(item["people"] for item in signatories), "source": "stakeholder-registration"},
        ],
    }
    if scope and scope.migratable_fte is not None:
        sources["scope"]["migratableFte"] = str(scope.migratable_fte)
        sources["scope"]["migratableFteConfirmed"] = scope.migratable_fte_confirmed
        sources["facts"].append({
            "label": "Migratable FTE (manually confirmed)",
            "value": str(scope.migratable_fte) if scope.migratable_fte_confirmed else None,
            "source": "Scope Statement" if scope.migratable_fte_confirmed else "Scope Statement - confirmation pending",
        })
    material = {
        "intake": {field: getattr(project, field) for field in INTAKE_FIELDS},
        "scope": {
            "assumptions": scope.assumptions if scope else None,
            "reviewRequired": scope.review_required if scope else False,
            "migratableFte": str(scope.migratable_fte) if scope and scope.migratable_fte is not None else None,
            "migratableFteConfirmed": scope.migratable_fte_confirmed if scope else False,
            "lines": sorted(
                ({"jobLevel": line.job_level,
                  "notAgreedFte": str(line.not_agreed_fte) if line.not_agreed_fte is not None else None,
                  "migratableFte": str(line.migratable_fte) if line.migratable_fte is not None else None,
                  "locked": bool(line.locked_at)}
                 for line in lines), key=lambda item: item["jobLevel"],
            ),
        },
        "stakeholders": {
            # Resolved people per role, as shown on the charter; lock timestamps are not material.
            "leadership": leadership, "signatories": signatories,
        } if not legacy else {
            "assignments": assignments,
            "members": sorted(
                ({"id": person.get("id"), "name": person.get("fullName"), "email": person.get("email")}
                 for person in (registry.team_members if registry else [])),
                key=lambda person: str(person["id"]),
            ),
        },
        "businessCase": {
            "approved": business_approved,
            "inputs": online.financial_inputs if online else None,
            "risks": sources["risks"], "dependencies": sources["dependencies"],
            "financials": online_financials,
        },
        "plans": sorted(
            ({"id": task["id"], "plan": task["plan"]} for task in planned_tasks if task.get("plan")),
            key=lambda task: str(task["id"]),
        ),
    }
    fingerprint = hashlib.sha256(json.dumps(material, sort_keys=True).encode()).hexdigest()
    return sources, fingerprint
