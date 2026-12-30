"""
Project Gantt API — tracked Project Phases steps, Resource cohort rows, and Plans.

Fixed task rows follow Project Phases; cohort rows follow the current Resources
grouping. Saved Plans retain editable week spans and comments for current rows.

GET  /api/migration-dashboard/projects/<id>/gantt/
PUT  /api/migration-dashboard/projects/<id>/gantt/
"""

from typing import Optional
from datetime import date, datetime, timedelta
from urllib.parse import quote

from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from api.models import (
    AccessEnablement,
    ApprovalWorkflow,
    BaselineKpiRecord,
    BauControlAgreement,
    BusinessCase,
    BusinessImpactAnalysis,
    LearningCapabilityRecord,
    LessonLearnt,
    MigrationIntakeSubmission,
    OpportunityAssessment,
    OpportunityAssessmentScope,
    PeopleConsultationChecklist,
    ProjectCharter,
    ProjectGanttPlan,
    ProjectResources,
    ScopeStatement,
    StakeholderRegistration,
)
from api.services.business_case import approval_progress, build_business_case, business_case_completion, case_status
from api.services.gantt_derived import KT_ARTEFACT_COMPLETION_KEY, baseline_artefact_blockers, kt_artefact_blockers
from api.services.resource_cohorts import (
    DEFAULT_COHORT,
    cohort_names as _cohort_names,
    planning_cohort_names,
    resource_cohort_rows,
    uses_custom_cohorts,
)
from api.services.business_impact_analysis import (
    context as business_impact_context,
    effective_questionnaire,
)
from api.services.project_artefacts import access_summary, resource_ready, scope_source, scope_version_matches
from api.permissions.attributes_access import get_request_email, normalize_email
from api.services.people_directory import search_people
from api.services.project_page_edit_lease import require_write
from api.views.stakeholder_registration import stakeholder_status
from api.views.opportunity_task_scope import opportunity_status

MAX_WEEK = 44
MIN_WEEK = 1
TIMELINE_WEEK_COUNT = 44
DEFAULT_CALENDAR_START_WEEK = 9
# Append-only Plan change log per stage (kept in tasks JSON).
MAX_PLAN_COMMENTS_PER_TASK = 100

BAR_TYPE_META = [
    {
        "id": "plan",
        "label": "Plan",
        "hint": "Editable plan",
        "color": "#1E8BB5",
    },
    {
        "id": "actual",
        "label": "Actual",
        "hint": "Recorded progress · green if within Plan, pink if beyond",
        "color": "#6DBF80",
        "lateColor": "#E57F90",
    },
]

META_TEXT_KEYS = ()
META_NUMBER_KEYS = ("total",)
OBSOLETE_META_KEYS = frozenset(
    {
        "projectPhase",
        "scope",
        "migratableFte",
        "learningCurve",
        "tlTmHc",
        "mngrHc",
        "totalWoBuffer",
    }
)
PHASE_TRACKED_TASKS = [
    {"id": "phase-stakeholder-registration", "name": "Stakeholder Registration", "lifecycleStage": "initiate", "phaseTracked": True},
    {"id": "phase-opportunity-assessment", "name": "Opportunity Assessment", "lifecycleStage": "initiate", "phaseTracked": True},
    {"id": "phase-scope-statement", "name": "Scope Statement", "lifecycleStage": "initiate", "phaseTracked": True},
    {"id": "phase-business-case", "name": "Business Case", "lifecycleStage": "initiate", "phaseTracked": True},
    {"id": "phase-project-charter", "name": "Project Charter", "lifecycleStage": "initiate", "phaseTracked": True},
    {"id": "phase-people-consultation", "name": "People Consultation & Compliance", "lifecycleStage": "initiate", "phaseTracked": True},
    {"id": "phase-resources", "name": "Resources (FTE)", "lifecycleStage": "initiate", "phaseTracked": True},
    {"id": "phase-access-enablement", "name": "Access & Enablement Requirements", "lifecycleStage": "initiate", "phaseTracked": True},
    {"id": "phase-safety-resilience", "name": "Safety & Resilience", "lifecycleStage": "initiate", "phaseTracked": True},
    {"id": "phase-approvals", "name": "Approvals", "lifecycleStage": "initiate", "phaseTracked": True},
    {"id": "phase-gantt", "name": "Gantt", "lifecycleStage": "initiate", "phaseTracked": True},
    {"id": "phase-knowledge-transfer", "name": "Knowledge Transfer", "lifecycleStage": "plan", "phaseTracked": True},
    {"id": "phase-baseline-kpis", "name": "Baseline & KPIs", "lifecycleStage": "plan", "phaseTracked": True},
    {"id": "phase-lessons-learnt", "name": "Lessons Learnt", "lifecycleStage": "close_realize_value", "phaseTracked": True},
    {"id": "phase-decisions-agreements", "name": "Decisions & Agreements", "lifecycleStage": "close_realize_value", "phaseTracked": True},
]
TEMPLATE_TASKS = PHASE_TRACKED_TASKS
COHORT_LIFECYCLE_STAGES = (
    "plan",
    "execute",
    "monitor_control",
    "close_realize_value",
)
PHASE_LIFECYCLE_STAGES = (
    "initiate",
    "plan",
    "execute",
    "monitor_control",
    "close_realize_value",
)
DEFAULT_LIFECYCLE_STAGE_BY_TASK_ID = {
    task["id"]: task["lifecycleStage"] for task in PHASE_TRACKED_TASKS
}
LEGACY_PHASE_TASK_ID_MAP = {
    "business-case": "phase-business-case",
    "opportunity-assessment": "phase-opportunity-assessment",
    "knowledge-transfer": "phase-knowledge-transfer",
}


def _resource_cohort_names(project):
    return [name for name in planning_cohort_names(ProjectResources.objects.filter(project=project).first()) if name]


def _gantt_cohort_configuration(project, resources_ready):
    resources = ProjectResources.objects.filter(project=project).first()
    names = planning_cohort_names(resources)
    if uses_custom_cohorts(resources):
        return ("cohorts" if names else "pending"), names
    return "default", names


def _cohort_task_id(stage, cohort_name):
    return f"resource-cohort-{stage}-{quote(cohort_name, safe='')}"


def _phase_tracker_states(project, plan=None, include_charter_review=True):
    states = {}

    def set_state(task_id, complete=False, started=False, completed_at=None, completed_by=""):
        state = "secured" if complete else "in_progress" if started else "not_started"
        states[task_id] = {
            "status": state,
            "completedAt": completed_at if complete else None,
            "completedBy": (completed_by or None) if complete else None,
        }

    registration = StakeholderRegistration.objects.filter(project=project).first()
    registration_status = stakeholder_status(registration)
    set_state(
        "phase-stakeholder-registration",
        complete=registration_status == "secured",
        started=registration_status == "in_progress",
        completed_at=registration.page_locked_at if registration else None,
        completed_by=registration.page_locked_by if registration else "",
    )

    opportunity_scope = OpportunityAssessmentScope.objects.filter(project=project).first()
    has_assessments = OpportunityAssessment.objects.filter(
        migration_request_id=project.migration_request_id
    ).exists()
    oa_status = opportunity_status(opportunity_scope, has_assessments)
    set_state(
        "phase-opportunity-assessment",
        complete=oa_status == "secured",
        started=oa_status == "in_progress",
        completed_at=opportunity_scope.locked_at if opportunity_scope else None,
        completed_by=opportunity_scope.locked_by if opportunity_scope else "",
    )

    scope = ScopeStatement.objects.filter(project=project).first()
    from api.services.scope_status import scope_status
    scope_state = scope_status(scope)
    set_state(
        "phase-scope-statement",
        complete=scope_state == "secured",
        started=scope_state == "in_progress",
        completed_at=max((line.locked_at for line in scope.lines.all() if line.locked_at), default=None) if scope else None,
    )

    business_case = BusinessCase.objects.filter(project=project).first()
    if business_case:
        *_, fingerprint = build_business_case(project, business_case)
        business_case_state = case_status(
            business_case, fingerprint, approval_progress(project)
        )
        completion = business_case_completion(business_case)
        business_case_complete = completion == "secured"
        business_case_started = completion == "in_progress"
        business_case_date = business_case.submitted_at or business_case.updated_at
    else:
        business_case_complete = bool(project.business_case_submission_date)
        business_case_started = False
        business_case_date = project.business_case_submission_date
    set_state(
        "phase-business-case",
        complete=business_case_complete,
        started=business_case_started,
        completed_at=business_case_date,
    )
    states["phase-business-case"]["needsReview"] = bool(
        business_case and business_case_state == "needs_review"
    )

    charter = ProjectCharter.objects.filter(project=project).first()
    set_state(
        "phase-project-charter",
        complete=bool(charter and charter.locked_at),
        started=bool(charter and not charter.locked_at),
        completed_at=charter.locked_at if charter else None,
        completed_by=charter.locked_by if charter else "",
    )
    if charter and charter.locked_at and include_charter_review:
        from api.services.project_charter import build_charter_sources
        states["phase-project-charter"]["needsReview"] = (
            charter.source_fingerprint != build_charter_sources(project)[1]
        )

    from api.services.people_consultation import checklist_started
    checklist = PeopleConsultationChecklist.objects.filter(project=project).prefetch_related("items").first()
    set_state(
        "phase-people-consultation",
        complete=bool(checklist and checklist.locked_at),
        started=checklist_started(checklist),
        completed_at=checklist.locked_at if checklist else None,
        completed_by=checklist.locked_by if checklist else "",
    )
    if checklist and checklist.locked_at:
        states["phase-people-consultation"]["openItems"] = checklist.items.filter(applicable=True).exclude(status="confirmed").count()

    resources = ProjectResources.objects.filter(project=project).first()
    scope_data = scope_source(project)
    resources_current = bool(resources and scope_version_matches(resources.source_version, scope_data))
    set_state(
        "phase-resources",
        complete=bool(
            resources
            and resources.status == "confirmed"
            and resources_current
            and resource_ready(resources.rows, scope_data)
        ),
        started=bool(resources),
        completed_at=resources.updated_at if resources else None,
    )
    # Confirmed against Scope population / FTE that has since changed.
    states["phase-resources"]["needsReview"] = bool(
        resources and resources.status == "confirmed" and not resources_current
    )

    access = AccessEnablement.objects.filter(project=project).first()
    access_current = bool(access and scope_version_matches(access.source_version, scope_data))
    access_is_ready = bool(
        access
        and access.status == "confirmed"
        and access_current
        and access_summary(
            access.systems, access.barriers, access.it_items, access.it_confirmation, scope_data
        )["ready"]
    )
    access_confirmation = next(
        (
            entry for entry in reversed(access.audit_log if access and isinstance(access.audit_log, list) else [])
            if isinstance(entry, dict) and entry.get("action") == "submit"
        ),
        None,
    )
    set_state(
        "phase-access-enablement",
        complete=access_is_ready,
        started=bool(access),
        completed_at=(
            parse_datetime(access_confirmation["at"])
            if access_confirmation and isinstance(access_confirmation.get("at"), str) and parse_datetime(access_confirmation["at"])
            else access.updated_at if access else None
        ),
        completed_by=(access_confirmation or {}).get("by") or (access.updated_by if access else ""),
    )
    states["phase-access-enablement"]["needsReview"] = bool(
        access and access.status == "confirmed" and not access_current
    )

    impact = BusinessImpactAnalysis.objects.filter(project=project).first()
    impact_source, _ = business_impact_context(project, "")
    impact_changed = bool(impact and impact.source_version != impact_source["version"])
    impact_questionnaires_data = (
        impact.questionnaires
        if impact and isinstance(impact.questionnaires, dict)
        else {}
    )
    impact_questionnaires = [
        effective_questionnaire(
            impact_questionnaires_data.get(process["id"]),
            process,
            impact_source,
            impact_changed,
        )
        for process in impact_source["processes"]
    ]
    safety_complete = bool(impact and impact_questionnaires) and all(
        item["status"] == "signed_off" for item in impact_questionnaires
    )
    set_state(
        "phase-safety-resilience",
        complete=safety_complete,
        started=bool(impact),
        completed_at=impact.updated_at if impact else None,
    )

    workflow = ApprovalWorkflow.objects.filter(
        migration_request_id=project.migration_request_id
    ).first()
    from api.views.approval_cycle import pid_complete
    workflow_progress = approval_progress(project)
    approvals_complete = bool(
        workflow and workflow_progress
        and workflow_progress["completed"]
        and (business_case_state == "approved" if business_case else business_case_complete)
        and pid_complete(project, workflow)
    )
    set_state(
        "phase-approvals",
        complete=approvals_complete,
        started=bool(workflow and (workflow.business_case_submitted_date or workflow.area_head_status)),
        completed_at=getattr(workflow, "updated_at", None) if workflow else None,
    )

    set_state(
        "phase-gantt",
        complete=bool(plan),
        started=bool(plan),
        completed_at=plan.updated_at if plan else None,
    )

    learning = LearningCapabilityRecord.objects.filter(project=project).first()
    learning_completion = (learning.state.get(KT_ARTEFACT_COMPLETION_KEY) or {}) if learning else {}
    learning_complete = bool(learning_completion) and not kt_artefact_blockers(
        project, learning.state, resources.rows if resources and isinstance(resources.rows, list) else [],
    )
    set_state(
        "phase-knowledge-transfer",
        complete=learning_complete,
        started=bool(learning),
        completed_at=parse_datetime(learning_completion["at"]) if learning_complete else None,
        completed_by=learning_completion.get("by"),
    )
    states["phase-knowledge-transfer"]["needsReview"] = bool(learning_completion and not learning_complete)

    baseline = BaselineKpiRecord.objects.filter(project=project).first()
    baseline_state = baseline.state if baseline and isinstance(baseline.state, dict) else {}
    cohort_names = _cohort_names(
        resources.rows if resources and isinstance(resources.rows, list) else []
    )
    baseline_completion = baseline_state.get(KT_ARTEFACT_COMPLETION_KEY) or {}
    baseline_complete = bool(baseline_completion) and not baseline_artefact_blockers(baseline_state, cohort_names)
    set_state(
        "phase-baseline-kpis",
        complete=baseline_complete,
        started=bool(baseline_state),
        completed_at=parse_datetime(baseline_completion["at"]) if baseline_complete else None,
        completed_by=baseline_completion.get("by"),
    )
    states["phase-baseline-kpis"]["needsReview"] = bool(baseline_completion and not baseline_complete)

    lessons = LessonLearnt.objects.filter(project=project).first()
    set_state(
        "phase-lessons-learnt",
        complete=bool(lessons),
        started=bool(lessons),
        completed_at=lessons.created_at if lessons else None,
    )

    agreement = BauControlAgreement.objects.filter(project=project).first()
    set_state(
        "phase-decisions-agreements",
        complete=bool(agreement and agreement.status == "confirmed"),
        started=bool(agreement),
        completed_at=agreement.confirmed_at if agreement else None,
        completed_by=agreement.confirmed_by if agreement else "",
    )
    return states


def _get_project(project_id: int):
    try:
        return MigrationIntakeSubmission.objects.get(pk=project_id)
    except MigrationIntakeSubmission.DoesNotExist:
        return None


def _as_local_date(value) -> Optional[date]:
    if value is None:
        return None
    if isinstance(value, datetime):
        if timezone.is_aware(value):
            return timezone.localtime(value).date()
        return value.date()
    if isinstance(value, date):
        return value
    return None


def calendar_start_week_from_intake(created_at) -> int:
    """
    Calendar weeks start at (ISO work week of intake submission) + 1.
    Wraps correctly across year boundaries (including 53-week years).
    """
    local_date = _as_local_date(created_at)
    if not local_date:
        return DEFAULT_CALENDAR_START_WEEK

    year, week, _weekday = local_date.isocalendar()
    start_monday = date.fromisocalendar(year, week, 1) + timedelta(weeks=1)
    return start_monday.isocalendar()[1]


def build_gantt_weeks(created_at=None, count: int = TIMELINE_WEEK_COUNT) -> list[dict]:
    """
    Build timeline + calendar week columns for the Gantt header.
    Calendar labels start at intake work-week + 1.
    """
    local_date = _as_local_date(created_at)
    if local_date:
        year, week, _weekday = local_date.isocalendar()
        start_monday = date.fromisocalendar(year, week, 1) + timedelta(weeks=1)
    else:
        # Fallback aligned to legacy Excel demo (Wk9 …).
        start_monday = date.fromisocalendar(date.today().year, DEFAULT_CALENDAR_START_WEEK, 1)

    weeks: list[dict] = []
    for index in range(count):
        day = start_monday + timedelta(weeks=index)
        _iy, iso_week, _id = day.isocalendar()
        weeks.append(
            {
                "index": index + 1,
                "timelineWeek": f"wk{index + 1:02d}",
                "calendarWeek": f"Wk{iso_week}",
                "calendarWeekNumber": iso_week,
                "calendarYear": day.isocalendar()[0],
            }
        )
    return weeks


def _clamp_week_range(start: int, end: int) -> tuple[int, int]:
    if start > end:
        start, end = end, start
    start = max(MIN_WEEK, min(MAX_WEEK, start))
    end = max(MIN_WEEK, min(MAX_WEEK, end))
    if start > end:
        start, end = end, start
    return start, end


def _range_dict(start: int, end: int) -> dict:
    start_i, end_i = _clamp_week_range(int(start), int(end))
    return {"startWeek": start_i, "endWeek": end_i}


def _parse_range(raw, fallback: dict | None = None) -> dict | None:
    """Parse {startWeek,endWeek} or legacy flat start/end. None if empty and no fallback."""
    if isinstance(raw, dict):
        start = raw.get("startWeek")
        end = raw.get("endWeek")
        if start in (None, "") and end in (None, ""):
            return dict(fallback) if fallback else None
        try:
            return _range_dict(int(start), int(end))
        except (TypeError, ValueError):
            return dict(fallback) if fallback else None
    return dict(fallback) if fallback else None


def _week_index_for_date(created_at, target) -> Optional[int]:
    """
    Map a calendar date to timeline week index (1..N).
    Dates outside the chart are clamped to the nearest week.
    """
    target_date = _as_local_date(target)
    if not target_date:
        return None
    weeks = build_gantt_weeks(created_at)
    if not weeks:
        return None
    local_date = _as_local_date(created_at)
    if local_date:
        year, week, _weekday = local_date.isocalendar()
        start_monday = date.fromisocalendar(year, week, 1) + timedelta(weeks=1)
    else:
        start_monday = date.fromisocalendar(date.today().year, DEFAULT_CALENDAR_START_WEEK, 1)

    delta_days = (target_date - start_monday).days
    index = delta_days // 7 + 1
    return max(MIN_WEEK, min(len(weeks), index))


def _actual_status(plan: dict | None, actual: dict | None) -> Optional[str]:
    """Return 'on_time' | 'late' | None for Actual bar coloring."""
    if not plan or not actual:
        return None
    try:
        if int(actual["endWeek"]) <= int(plan["endWeek"]):
            return "on_time"
        return "late"
    except (TypeError, ValueError, KeyError):
        return None


def _actual_from_date(plan: dict | None, actual_date, created_at) -> dict | None:
    """Map a completion date recorded outside Gantt to its Actual week range."""
    completed_week = _week_index_for_date(created_at, actual_date)
    if completed_week is None:
        return None
    start = min(int(plan["startWeek"]), completed_week) if plan else completed_week
    return _range_dict(start, completed_week)


def build_template_tasks(
    created_at=None, phase_states=None, cohort_names=None
) -> list[dict]:
    """Return fixed Project Phases steps and current Resource cohort rows."""
    phase_states = phase_states or {}
    cohort_names = list(dict.fromkeys(
        str(name).strip() for name in (cohort_names or []) if str(name).strip()
    ))
    tasks = []
    for stage in PHASE_LIFECYCLE_STAGES:
        for task in TEMPLATE_TASKS:
            if task["lifecycleStage"] != stage:
                continue
            phase_state = phase_states.get(task["id"], {"status": "not_started"})
            phase_status = phase_state["status"]
            actual = (
                _actual_from_date(None, phase_state.get("completedAt"), created_at)
                if phase_status == "secured"
                else None
            )
            tasks.append({
                "id": task["id"],
                "name": task["name"],
                "lifecycleStage": task["lifecycleStage"],
                "plan": None,
                "actual": actual,
                "actualStatus": None,
                "comments": [],
                "phaseTracked": True,
                "phaseStatus": phase_status,
                "phaseNeedsReview": bool(phase_state.get("needsReview")),
                "phaseOpenItems": phase_state.get("openItems", 0),
            })
        if stage in COHORT_LIFECYCLE_STAGES:
            for cohort_name in cohort_names:
                tasks.append({
                    "id": _cohort_task_id(stage, cohort_name),
                    "name": cohort_name,
                    "lifecycleStage": stage,
                    "plan": None,
                    "actual": None,
                    "actualStatus": None,
                    "comments": [],
                    "cohortTracked": True,
                    "cohortName": cohort_name,
                })
    return tasks


def merge_gantt_tasks_with_template(
    saved_tasks=None, created_at=None, phase_states=None, cohort_names=None
) -> tuple[list[dict], list[dict]]:
    """Return current Project Phases and Resource cohort rows with saved Plans."""
    baseline = build_template_tasks(
        created_at=created_at,
        phase_states=phase_states,
        cohort_names=cohort_names,
    )
    template_by_id = {task["id"]: task for task in baseline}

    if not isinstance(saved_tasks, list):
        return baseline, baseline

    saved_by_id = {}
    for saved in saved_tasks:
        if not isinstance(saved, dict):
            continue
        original_id = str(saved.get("id") or "").strip()
        task_id = LEGACY_PHASE_TASK_ID_MAP.get(original_id, original_id)
        if task_id not in template_by_id:
            continue
        if task_id in saved_by_id and original_id != task_id:
            continue
        if "plan" in saved:
            if "plan" in saved and saved.get("plan") is None:
                plan = None
            else:
                plan = _parse_range(saved.get("plan"), fallback=None)
        elif "startWeek" in saved or "endWeek" in saved:
            plan = _parse_range(
                {"startWeek": saved.get("startWeek"), "endWeek": saved.get("endWeek")},
                fallback=None,
            )
        else:
            plan = None
        saved_by_id[task_id] = {
            "plan": plan,
            "comments": _normalize_comments(saved.get("comments")),
        }

    merged = []
    for base in baseline:
        saved = saved_by_id.get(base["id"], {})
        plan = saved.get("plan")
        actual = (
            _range_dict(
                min(plan["startWeek"], base["actual"]["startWeek"])
                if plan
                else base["actual"]["startWeek"],
                base["actual"]["endWeek"],
            )
            if base["actual"]
            else None
        )
        merged.append(
            {
                **base,
                "plan": plan,
                "actual": actual,
                "actualStatus": _actual_status(plan, actual),
                "comments": saved.get("comments", []),
            }
        )
    return merged, baseline


# Backwards-compatible alias for older imports.
def merge_gantt_tasks_with_oa(migration_request_id: str, saved_tasks=None):
    return merge_gantt_tasks_with_template(saved_tasks)


def _normalize_tasks(raw_tasks, cohort_names=None):
    if not isinstance(raw_tasks, list):
        raise ValueError("tasks must be a list.")

    template_tasks = build_template_tasks(cohort_names=cohort_names)
    template_by_id = {task["id"]: task for task in template_tasks}
    normalized_by_id = {}
    seen = set()
    for item in raw_tasks:
        if not isinstance(item, dict):
            raise ValueError("Each task must be an object.")
        original_id = str(item.get("id") or "").strip()
        if not original_id:
            raise ValueError("Each task requires an id.")
        task_id = LEGACY_PHASE_TASK_ID_MAP.get(original_id, original_id)
        template_task = template_by_id.get(task_id)
        if not template_task:
            raise ValueError(f"Unknown Project Phase task: {original_id}.")
        if task_id in seen:
            raise ValueError(f"Duplicate task id: {task_id}")
        seen.add(task_id)

        # Plan is editable and may be empty (null) for duplicated stages.
        if "plan" in item and item.get("plan") is None:
            plan = None
        elif isinstance(item.get("plan"), dict):
            plan = _parse_range(item.get("plan"))
        elif "startWeek" in item or "endWeek" in item:
            plan = _parse_range(
                {"startWeek": item.get("startWeek"), "endWeek": item.get("endWeek")}
            )
        else:
            plan = None

        comments = _normalize_comments(item.get("comments"))

        payload = {
            "id": task_id,
            "name": template_task["name"],
            "lifecycleStage": template_task["lifecycleStage"],
            "plan": plan,
            "actual": None,
            "comments": comments,
        }
        if template_task.get("cohortTracked"):
            payload.update({
                "cohortTracked": True,
                "cohortName": template_task["cohortName"],
            })
        normalized_by_id[task_id] = payload

    return [
        normalized_by_id.get(
            task["id"],
            {
                "id": task["id"],
                "name": task["name"],
                "lifecycleStage": task["lifecycleStage"],
                "plan": None,
                "actual": None,
                "comments": [],
                **(
                    {
                        "cohortTracked": True,
                        "cohortName": task["cohortName"],
                    }
                    if task.get("cohortTracked")
                    else {}
                ),
            },
        )
        for task in template_tasks
    ]


def synchronize_gantt_cohort_rows(project, previous_cohorts, current_cohorts):
    """Keep unchanged plans and carry default metadata, but not dates, to new cohorts."""
    from api.services import gantt_milestones as gm

    plan = ProjectGanttPlan.objects.filter(project=project).first()
    if not plan:
        return
    saved = gm.saved_items(plan, previous_cohorts, project.created_at)
    retained_ids = set(gm.expected_item_ids([name for name in previous_cohorts if name in current_cohorts]))
    items = {
        key: value for key, value in saved.items()
        if key in retained_ids
    }
    if DEFAULT_COHORT not in current_cohorts:
        for milestone in gm.MILESTONES:
            if not milestone.get("cohort"):
                continue
            default_id = gm.item_id(milestone["id"], DEFAULT_COHORT)
            default = saved.get(default_id) or {}
            if not (default.get("owner") or default.get("comments")):
                continue
            metadata = {"plan": None, "owner": default.get("owner"), "comments": default.get("comments") or []}
            # Retain this template for cohorts added in later saves.
            items[default_id] = metadata
            for name in current_cohorts:
                if name and name not in previous_cohorts:
                    items[gm.item_id(milestone["id"], name)] = metadata
    plan.milestones = {"version": 1, "items": items}
    plan.tasks = gm.legacy_tasks_from_items(
        items, current_cohorts, project.created_at, plan.tasks,
    )
    plan.save(update_fields=["tasks", "milestones", "updated_at"])


def _normalize_comments(raw_comments) -> list[dict]:
    """Normalize Plan-change comment history (append-only log per stage)."""
    if not isinstance(raw_comments, list):
        return []
    normalized = []
    for entry in raw_comments:
        if not isinstance(entry, dict):
            continue
        text = str(entry.get("text") or "").strip()
        if not text:
            continue
        comment_id = str(entry.get("id") or "").strip() or None
        at = str(entry.get("at") or "").strip() or None
        normalized.append(
            {
                "id": comment_id,
                "at": at,
                "text": text[:500],
                "updatedBy": (
                    str(entry.get("updatedBy") or entry.get("updated_by") or "").strip()[:200]
                    or None
                ),
                "fromPlan": _parse_range(entry.get("fromPlan"), fallback=None),
                "toPlan": _parse_range(entry.get("toPlan"), fallback=None),
            }
        )
    return normalized


def _comment_identity(entry: dict) -> str:
    """Stable key so merge can dedupe without dropping legitimate repeats of same text."""
    comment_id = str(entry.get("id") or "").strip()
    if comment_id:
        return f"id:{comment_id}"
    at = str(entry.get("at") or "").strip()
    text = str(entry.get("text") or "").strip()
    from_plan = entry.get("fromPlan") or {}
    to_plan = entry.get("toPlan") or {}
    return (
        f"fp:{at}|{text}|"
        f"{from_plan.get('startWeek')}-{from_plan.get('endWeek')}|"
        f"{to_plan.get('startWeek')}-{to_plan.get('endWeek')}"
    )


def _merge_comments(existing_comments, incoming_comments) -> list[dict]:
    """
    Append-only merge: keep prior history, add new entries, never replace with a shorter list.
    Caps length to MAX_PLAN_COMMENTS_PER_TASK (keeps newest).
    """
    merged: list[dict] = []
    seen: set[str] = set()
    for entry in list(existing_comments or []) + list(incoming_comments or []):
        if not isinstance(entry, dict):
            continue
        key = _comment_identity(entry)
        if key in seen:
            continue
        seen.add(key)
        merged.append(entry)
    if len(merged) > MAX_PLAN_COMMENTS_PER_TASK:
        merged = merged[-MAX_PLAN_COMMENTS_PER_TASK:]
    return merged


def _merge_saved_task_comments(existing_tasks, incoming_tasks) -> list[dict]:
    """Preserve per-stage comment history across saves (by task id)."""
    if not isinstance(existing_tasks, list):
        return incoming_tasks
    existing_by_id = {}
    for item in existing_tasks:
        if not isinstance(item, dict):
            continue
        task_id = str(item.get("id") or "").strip()
        if task_id:
            existing_by_id[task_id] = _normalize_comments(item.get("comments"))

    merged_tasks = []
    for task in incoming_tasks:
        task_id = task.get("id")
        prior = existing_by_id.get(task_id, [])
        incoming = task.get("comments") or []
        merged_tasks.append(
            {
                **task,
                "comments": _merge_comments(prior, incoming),
            }
        )
    return merged_tasks


def _normalize_meta(raw_meta):
    if raw_meta is None:
        return {}
    if not isinstance(raw_meta, dict):
        raise ValueError("meta must be an object.")

    normalized = {}
    for key in META_TEXT_KEYS:
        if key in raw_meta:
            normalized[key] = str(raw_meta.get(key) or "").strip()
    for key in META_NUMBER_KEYS:
        if key not in raw_meta:
            continue
        value = raw_meta[key]
        if value is None or value == "":
            normalized[key] = ""
            continue
        try:
            number = float(value)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Invalid number for meta.{key}.") from exc
        normalized[key] = int(number) if number.is_integer() else number
    return normalized


def _serialize_plan(
    plan: Optional[ProjectGanttPlan],
    project: MigrationIntakeSubmission,
) -> dict:
    mid = (project.migration_request_id or "").strip()
    saved_tasks = plan.tasks if plan else None
    phase_states = _phase_tracker_states(project, plan)
    resources_ready = (
        phase_states.get("phase-resources", {}).get("status") == "secured"
    )
    cohort_mode, cohort_names = _gantt_cohort_configuration(project, resources_ready)
    planning_cohorts = cohort_names
    tasks, template_tasks = merge_gantt_tasks_with_template(
        saved_tasks,
        created_at=project.created_at,
        phase_states=phase_states,
        cohort_names=cohort_names,
    )
    weeks = build_gantt_weeks(project.created_at)
    start_week = weeks[0]["calendarWeekNumber"] if weeks else DEFAULT_CALENDAR_START_WEEK
    from api.services.gantt_milestones import build_milestone_tree
    return {
        "project_id": project.id,
        "migration_request_id": mid or None,
        "saved": bool(plan),
        "resources_ready": resources_ready,
        "cohort_mode": cohort_mode,
        "cohort_names": cohort_names,
        "tasks": tasks,
        "template_tasks": template_tasks,
        "milestoneTree": build_milestone_tree(project, plan, phase_states, planning_cohorts),
        "weeks": weeks,
        "calendar_start_week": start_week,
        "intake_created_at": project.created_at.isoformat() if project.created_at else None,
        "barTypes": BAR_TYPE_META,
        "updated_at": plan.updated_at.isoformat() if plan and plan.updated_at else None,
    }


@api_view(["GET", "PUT"])
def project_gantt(request, project_id: int):
    project = _get_project(project_id)
    if not project:
        return Response({"error": "Project not found."}, status=status.HTTP_404_NOT_FOUND)

    if request.method == "GET":
        plan = ProjectGanttPlan.objects.filter(project=project).first()
        return Response(_serialize_plan(plan, project))

    return _save_project_gantt(request, project_id)


@transaction.atomic
def _save_project_gantt(request, project_id):
    email = normalize_email(get_request_email(request))
    if not email:
        return Response({"error": "Sign in required."}, status=401)
    project = MigrationIntakeSubmission.objects.select_for_update().filter(pk=project_id).first()
    if not project:
        return Response({"error": "Project not found."}, status=404)
    try:
        if blocked := require_write(request, project, "gantt", email):
            return blocked
        phase_states = _phase_tracker_states(project)
        resources_ready = phase_states.get("phase-resources", {}).get("status") == "secured"
        cohort_mode, cohort_names = _gantt_cohort_configuration(project, resources_ready)
        planning_cohorts = cohort_names
        existing = ProjectGanttPlan.objects.filter(project=project).first()
        milestones = None
        previous_milestone_items = {}
        if "milestones" in request.data:
            from api.services import gantt_milestones as gm
            previous_milestone_items = gm.saved_items(existing, planning_cohorts, project.created_at)
            items = gm.normalize_milestone_payload(
                request.data.get("milestones"),
                previous_milestone_items,
                planning_cohorts,
            )
            milestones = {"version": 1, "items": items}
            tasks = gm.legacy_tasks_from_items(
                items, planning_cohorts, project.created_at, existing.tasks if existing else None
            )
        else:
            tasks = _normalize_tasks(request.data.get("tasks"), cohort_names=cohort_names)
            if existing:
                # Keep full Plan-comment history on legacy saves.
                tasks = _merge_saved_task_comments(existing.tasks, tasks)
                submitted_ids = {task["id"] for task in tasks}
                current_cohorts = set(_resource_cohort_names(project))
                tasks.extend(
                    task for task in (existing.tasks if isinstance(existing.tasks, list) else [])
                    if isinstance(task, dict) and task.get("cohortName") in current_cohorts
                    and task.get("id") and task["id"] not in submitted_ids
                )
    except ValueError as exc:
        return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

    defaults = {
        "tasks": tasks,
        "migration_request_id": project.migration_request_id or "",
    }
    if milestones is not None:
        defaults["milestones"] = milestones
    plan, _created = ProjectGanttPlan.objects.update_or_create(project=project, defaults=defaults)
    if milestones is not None:
        milestone_id = "business-case-submitted"
        previous_plan = (previous_milestone_items.get(milestone_id) or {}).get("plan")
        planned = (milestones["items"].get(milestone_id) or {}).get("plan")
        if planned or previous_plan:
            target_dates = {
                "target_start_date": planned["start"] if planned else "",
                "target_end_date": planned["end"] if planned else "",
            }
            changes = {
                key: {"old": getattr(project, key), "new": value}
                for key, value in target_dates.items()
                if getattr(project, key) != value
            }
            if changes:
                for key, value in target_dates.items():
                    setattr(project, key, value)
                project.intake_audit_log = [*project.intake_audit_log, {
                    "by": email,
                    "at": timezone.now().isoformat(),
                    "from": "gantt_business_case_milestone",
                    "changes": changes,
                }]
                project.save(update_fields=[
                    "target_start_date", "target_end_date", "intake_audit_log", "updated_at",
                ])
    from api.services.gantt_milestones import resource_rows_with_planned_doj
    resources = ProjectResources.objects.select_for_update().filter(project=project).first()
    if resources:
        rows = resource_rows_with_planned_doj(resource_cohort_rows(resources), plan)
        if rows != resources.rows:
            resources.rows = rows
            resources.save(update_fields=["rows"])
    return Response(_serialize_plan(plan, project))


MILESTONE_EDIT_PAGES = {
    "resources": "resources",
    "knowledge-transfer": "learning-capability",
    "baseline-kpis": "baseline-kpis",
    "safety-resilience": "business-impact-analysis",
}


@api_view(["POST"])
@transaction.atomic
def project_gantt_milestone_completion(request, project_id: int, milestone_id: str):
    """Manual Complete / Reopen of a milestone (per cohort when cohort-tracked)."""
    from api.services import gantt_milestones as gm

    email = normalize_email(get_request_email(request))
    if not email:
        return Response({"error": "Sign in required."}, status=401)
    project = MigrationIntakeSubmission.objects.select_for_update().filter(pk=project_id).first()
    if not project:
        return Response({"error": "Project not found."}, status=404)
    milestone = gm.MILESTONES_BY_ID.get(milestone_id)
    if not milestone:
        return Response({"error": "Unknown milestone."}, status=404)
    page = MILESTONE_EDIT_PAGES.get(milestone["artefact"])
    if page and (blocked := require_write(request, project, page, email)):
        return blocked
    try:
        gm.set_manual_completion(
            project,
            milestone_id,
            request.data.get("cohort"),
            request.data.get("complete", True) is not False,
            email,
            _resource_cohort_names(project),
        )
    except ValueError as exc:
        return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
    plan = ProjectGanttPlan.objects.filter(project=project).first()
    return Response(_serialize_plan(plan, project))

@api_view(["GET"])
def project_gantt_people(request, project_id: int):
    """Responsible Owner search: the Stakeholder people directory, for the active Gantt editor."""
    from api.services.gantt_milestones import owner_options

    email = normalize_email(get_request_email(request))
    if not email:
        return Response({"error": "Sign in required."}, status=401)
    project = _get_project(project_id)
    if not project:
        return Response({"error": "Project not found."}, status=404)
    if blocked := require_write(request, project, "gantt", email):
        return blocked
    query = str(request.query_params.get("q") or "").strip()
    if len(query) < 2:
        return Response({"error": "Enter at least 2 characters to search."}, status=status.HTTP_400_BAD_REQUEST)
    stakeholders = {person["email"] for person in owner_options(project)}
    result = search_people(query)
    for person in result["rows"]:
        person["inStakeholders"] = normalize_email(person.get("mail")) in stakeholders
    return Response(result)
