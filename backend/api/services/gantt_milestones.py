"""Gantt Stage -> Artefact -> Milestone (-> Cohort) structure, Plans and completion.

Single-milestone artefacts are Completed when their page is locked/confirmed (the
existing Project Phases state). Other milestones are Completed only by a manual
Complete recorded in ProjectMilestoneCompletion.
"""
import re
from datetime import date, datetime, timedelta

from django.utils import timezone

from api.models import ProjectMilestoneCompletion, StakeholderRegistration

STAGES = [
    {"id": "initiate", "name": "Initiate"},
    {"id": "plan", "name": "Plan"},
    {"id": "execute", "name": "Execute"},
    {"id": "monitor_control", "name": "Monitor & Control"},
    {"id": "close_realize_value", "name": "Close & Realise Value"},
]

ARTEFACTS = {
    "stakeholder-registration": ("Stakeholder Registration", "phase-stakeholder-registration"),
    "opportunity-assessment": ("Opportunity Assessment", "phase-opportunity-assessment"),
    "scope-statement": ("Scope Statement", "phase-scope-statement"),
    "business-case": ("Business Case", "phase-business-case"),
    "project-charter": ("Project Charter", "phase-project-charter"),
    "people-consultation": ("People Consultation & Compliance", "phase-people-consultation"),
    "resources": ("Resources / FTE", "phase-resources"),
    "safety-resilience": ("Safety & Resilience", "phase-safety-resilience"),
    "approvals": ("Approvals", "phase-approvals"),
    "knowledge-transfer": ("Knowledge Transfer", "phase-knowledge-transfer"),
    "baseline-kpis": ("Baseline & KPIs", "phase-baseline-kpis"),
    "access-enablement": ("Access & Enablement", "phase-access-enablement"),
    "lessons-learnt": ("Lessons Learnt", "phase-lessons-learnt"),
    "decisions-agreements": ("Decisions & Agreements", "phase-decisions-agreements"),
}

# completion: "page" = page lock of a single-milestone artefact; "manual" = Complete record.
MILESTONES = [
    {"id": "stakeholder-registration-complete", "stage": "initiate", "artefact": "stakeholder-registration", "name": "Registration complete", "completion": "page"},
    {"id": "oa-finalized", "stage": "initiate", "artefact": "opportunity-assessment", "name": "OA finalized", "completion": "page"},
    {"id": "scope-finalized", "stage": "initiate", "artefact": "scope-statement", "name": "Scope finalized", "completion": "page"},
    {"id": "business-case-submitted", "stage": "initiate", "artefact": "business-case", "name": "Business Case submitted", "completion": "page"},
    {"id": "charter-finalized", "stage": "initiate", "artefact": "project-charter", "name": "Charter finalized", "completion": "page"},
    {"id": "checklist-confirmed", "stage": "initiate", "artefact": "people-consultation", "name": "Checklist confirmed and completed", "completion": "page"},
    {"id": "resources-execution-complete", "stage": "initiate", "artefact": "resources", "name": "Execution hiring details provided & Requisition created", "completion": "derived", "cohort": True},
    {"id": "safety-area-questionnaire", "stage": "initiate", "artefact": "safety-resilience", "name": "Area questionnaire submitted", "completion": "derived"},
    {"id": "approvals-pid-complete", "stage": "initiate", "artefact": "approvals", "name": "Approvals and PID creation complete", "completion": "page"},
    {"id": "resources-hr-joined", "stage": "plan", "artefact": "resources", "name": "HR/TAA: Resources mobilization", "completion": "derived", "cohort": True},
    {"id": "kt-gsc-training-plan", "stage": "plan", "artefact": "knowledge-transfer", "name": "GSC foundational training plan ready for delivery", "completion": "derived", "cohort": True},
    {"id": "kt-area-transfer-plan", "stage": "plan", "artefact": "knowledge-transfer", "name": "Area training plan ready for delivery", "completion": "derived", "cohort": True},
    {"id": "baseline-kpi-definition", "stage": "plan", "artefact": "baseline-kpis", "name": "KPI and baseline definition", "completion": "derived", "cohort": True},
    {"id": "access-enablement-completed", "stage": "execute", "artefact": "access-enablement", "name": "Systems access and GSC IT enablement confirmed", "completion": "page"},
    {"id": "kt-gsc-training-scores", "stage": "execute", "artefact": "knowledge-transfer", "name": "GSC training delivered and scores provided", "completion": "derived", "cohort": True},
    {"id": "kt-area-training-scores", "stage": "execute", "artefact": "knowledge-transfer", "name": "Area training delivered and scores provided", "completion": "derived", "cohort": True},
    {"id": "hypercare-performance-closed", "stage": "monitor_control", "artefact": "baseline-kpis", "name": "Hypercare performance closed", "completion": "derived", "cohort": True},
    {"id": "safety-bcp-signoff", "stage": "monitor_control", "artefact": "safety-resilience", "name": "BCP review and sign-off", "completion": "derived"},
    {"id": "resources-area-pid-release", "stage": "close_realize_value", "artefact": "resources", "name": "Area PIDs provided", "completion": "derived", "cohort": True},
    {"id": "lessons-learnt-closed", "stage": "close_realize_value", "artefact": "lessons-learnt", "name": "Lessons Learnt closed", "completion": "derived"},
    {"id": "bau-control-agreement-finalized", "stage": "close_realize_value", "artefact": "decisions-agreements", "name": "BAU Control Agreement finalized", "completion": "page"},
]
MILESTONES_BY_ID = {item["id"]: item for item in MILESTONES}

# How "derived" milestones are completed on their artefact page (shown in the Gantt drawer).
DERIVED_RULES = {
    "resources-execution-complete": "Completed when this cohort is marked Complete in the Resources Execution tab.",
    "resources-hr-joined": "Completed when this cohort is marked Complete in the Resources HR / TAA tab.",
    "kt-gsc-training-plan": "Completed when this cohort is marked Complete in the Knowledge Transfer GSC L&D — Foundational Training tab.",
    "kt-area-transfer-plan": "Completed when this cohort is marked Complete in the Knowledge Transfer Area — Knowledge Transfer tab.",
    "kt-gsc-training-scores": "Completed when this cohort's GSC (Foundational) scores are marked Complete in the Knowledge Transfer Training Scores tab.",
    "kt-area-training-scores": "Completed when this cohort's Area (KT) scores are marked Complete in the Knowledge Transfer Training Scores tab.",
    "lessons-learnt-closed": "Completed when the project's lesson is submitted on Lessons Learnt.",
    "resources-area-pid-release": "Completed when Area details of every position in this cohort are submitted in the Resources Area tab.",
    "baseline-kpi-definition": "Completed when this cohort's KPI setup is saved and locked on Baseline & KPIs (weekly results are not required).",
    "hypercare-performance-closed": "Completed when Hypercare is confirmed closed for every KPI of this cohort on Baseline & KPIs.",
    "safety-area-questionnaire": "Completed when every Safety & Resilience questionnaire (10 questions) is submitted.",
    "safety-bcp-signoff": "Completed when every Safety & Resilience questionnaire is marked Reviewed in Assess / Mitigate / Review.",
}
COHORT_SEPARATOR = "::"
MAX_COMMENTS = 100
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def item_id(milestone_id, cohort=""):
    return f"{milestone_id}{COHORT_SEPARATOR}{cohort}" if cohort else milestone_id


def _iso(value):
    if value is None:
        return None
    if isinstance(value, datetime):
        return (timezone.localtime(value) if timezone.is_aware(value) else value).isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return str(value)


def _parse_date(value):
    if not isinstance(value, str) or not DATE_RE.match(value):
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def normalize_plan(raw):
    """Return {start, end} ISO dates, or None. Raises ValueError for invalid input."""
    if raw is None:
        return None
    if not isinstance(raw, dict):
        raise ValueError("Plan must be an object with start and end dates.")
    start, end = raw.get("start"), raw.get("end")
    if start in (None, "") and end in (None, ""):
        return None
    start_date, end_date = _parse_date(start), _parse_date(end)
    if not start_date or not end_date:
        raise ValueError("Plan start and end must be valid dates (YYYY-MM-DD).")
    if end_date < start_date:
        raise ValueError("Plan end date must be on or after the start date.")
    return {"start": start_date.isoformat(), "end": end_date.isoformat()}


def _safe_plan(raw):
    try:
        return normalize_plan(raw)
    except ValueError:
        return None


def normalize_owner(raw):
    if raw in (None, ""):
        return None
    if not isinstance(raw, dict):
        raise ValueError("Owner must be an object.")
    email = str(raw.get("email") or "").strip().lower()
    if not email:
        return None
    if not EMAIL_RE.match(email) or len(email) > 254:
        raise ValueError("Responsible Owner must be a valid email address.")
    return {"email": email, "name": str(raw.get("name") or "").strip()[:120] or None}


def normalize_comments(raw):
    if not isinstance(raw, list):
        return []
    comments = []
    for entry in raw:
        if not isinstance(entry, dict):
            continue
        text = str(entry.get("text") or "").strip()
        if not text:
            continue
        comments.append({
            "id": str(entry.get("id") or "").strip()[:64] or None,
            "at": str(entry.get("at") or "").strip()[:40] or None,
            "text": text[:500],
            "updatedBy": str(entry.get("updatedBy") or "").strip()[:200] or None,
            "fromPlan": _safe_plan(entry.get("fromPlan")),
            "toPlan": _safe_plan(entry.get("toPlan")),
        })
    return comments[-MAX_COMMENTS:]


def _comment_key(entry):
    if entry.get("id"):
        return f"id:{entry['id']}"
    return f"{entry.get('at')}|{entry.get('text')}|{entry.get('fromPlan')}|{entry.get('toPlan')}"


def merge_comments(existing, incoming):
    merged, seen = [], set()
    for entry in list(existing or []) + list(incoming or []):
        key = _comment_key(entry)
        if key in seen:
            continue
        seen.add(key)
        merged.append(entry)
    return merged[-MAX_COMMENTS:]


def expected_item_ids(cohort_names):
    ids = []
    for milestone in MILESTONES:
        if milestone.get("cohort"):
            ids.extend(item_id(milestone["id"], name) for name in cohort_names)
        else:
            ids.append(milestone["id"])
    return ids


# --- Legacy week Plans -> dates -------------------------------------------------

def _timeline_start_monday(created_at):
    from api.views.project_gantt import DEFAULT_CALENDAR_START_WEEK, _as_local_date

    local_date = _as_local_date(created_at)
    if local_date:
        year, week, _ = local_date.isocalendar()
        return date.fromisocalendar(year, week, 1) + timedelta(weeks=1)
    return date.fromisocalendar(date.today().year, DEFAULT_CALENDAR_START_WEEK, 1)


def week_plan_to_dates(plan, created_at):
    if not isinstance(plan, dict):
        return None
    try:
        start_week, end_week = int(plan["startWeek"]), int(plan["endWeek"])
    except (KeyError, TypeError, ValueError):
        return None
    monday = _timeline_start_monday(created_at)
    return {
        "start": (monday + timedelta(weeks=start_week - 1)).isoformat(),
        "end": (monday + timedelta(weeks=end_week - 1, days=6)).isoformat(),
    }


def date_plan_to_weeks(plan, created_at):
    from api.views.project_gantt import _range_dict

    if not plan:
        return None
    monday = _timeline_start_monday(created_at)
    start = (date.fromisoformat(plan["start"]) - monday).days // 7 + 1
    end = (date.fromisoformat(plan["end"]) - monday).days // 7 + 1
    return _range_dict(start, end)


def convert_legacy_tasks(tasks, cohort_names, created_at):
    """Copy saved artefact/cohort week Plans onto every milestone (and cohort) they cover."""
    from api.views.project_gantt import _cohort_task_id

    if not isinstance(tasks, list):
        return {}
    by_id = {str(task.get("id")): task for task in tasks if isinstance(task, dict)}

    def convert_comments(task):
        converted = []
        for entry in normalize_comments_legacy(task.get("comments")):
            converted.append({
                **entry,
                "fromPlan": week_plan_to_dates(entry.get("fromPlan"), created_at),
                "toPlan": week_plan_to_dates(entry.get("toPlan"), created_at),
            })
        return converted

    items = {}
    commented = set()
    for milestone in MILESTONES:
        artefact_task = by_id.get(ARTEFACTS[milestone["artefact"]][1]) or {}
        artefact_plan = week_plan_to_dates(artefact_task.get("plan"), created_at)
        cohorts = cohort_names if milestone.get("cohort") else [""]
        for cohort in cohorts:
            plan, comments = artefact_plan, []
            if cohort:
                cohort_task = by_id.get(_cohort_task_id(milestone["stage"], cohort)) or {}
                plan = week_plan_to_dates(cohort_task.get("plan"), created_at) or plan
                key = ("cohort", milestone["stage"], cohort)
                if cohort_task.get("comments") and key not in commented:
                    commented.add(key)
                    comments = convert_comments(cohort_task)
            key = ("artefact", milestone["artefact"])
            if artefact_task.get("comments") and key not in commented:
                commented.add(key)
                comments = convert_comments(artefact_task) + comments
            if plan or comments:
                items[item_id(milestone["id"], cohort)] = {"plan": plan, "owner": None, "comments": comments}
    return items


def normalize_comments_legacy(raw):
    if not isinstance(raw, list):
        return []
    return [
        {
            "id": str(entry.get("id") or "").strip() or None,
            "at": str(entry.get("at") or "").strip() or None,
            "text": str(entry.get("text") or "").strip()[:500],
            "updatedBy": str(entry.get("updatedBy") or "").strip() or None,
            "fromPlan": entry.get("fromPlan"),
            "toPlan": entry.get("toPlan"),
        }
        for entry in raw
        if isinstance(entry, dict) and str(entry.get("text") or "").strip()
    ]


def saved_items(plan_record, cohort_names, created_at):
    milestones = getattr(plan_record, "milestones", None) if plan_record else None
    milestones = milestones if isinstance(milestones, dict) else {}
    items = milestones.get("items")
    if isinstance(items, dict) and milestones.get("version"):
        return items
    return convert_legacy_tasks(getattr(plan_record, "tasks", None), cohort_names, created_at)


def hypercare_exit_dates(project, cohorts):
    from api.services.gantt_derived import hypercare_state

    record = getattr(project, "gantt_plan", None)
    items = saved_items(record, cohorts, project.created_at) if record else {}
    baseline = getattr(project, "baseline_kpis", None)
    state = baseline.state if baseline and isinstance(baseline.state, dict) else {}
    data = state.get("cohorts") if isinstance(state.get("cohorts"), dict) else {}
    dates = {}
    for cohort in cohorts:
        item = items.get(item_id("hypercare-performance-closed", cohort)) or {}
        plan = _safe_plan(item.get("plan"))
        actual = None
        if cohort and isinstance(data.get(cohort), dict):
            actual = _iso(hypercare_state(data[cohort])["completedAt"])
        dates[cohort] = (plan["end"] if plan else None, actual[:10] if actual else None)
    return dates


def resource_rows_with_planned_doj(rows, plan_record, no_cohorts_required=False):
    if not rows:
        return []
    cohorts = {str(row.get("cohort") or "").strip() for row in rows}
    if not no_cohorts_required:
        cohorts.discard("")
    items = saved_items(plan_record, sorted(cohorts), plan_record.project.created_at) if plan_record else {}
    dates = {}
    for cohort in cohorts:
        item = items.get(item_id("resources-hr-joined", cohort)) or {}
        plan = _safe_plan(item.get("plan"))
        if plan:
            dates[cohort] = plan["end"]
    return [
        {**row, "plannedDoj": dates.get(str(row.get("cohort") or "").strip(), "")}
        for row in rows
    ]


# --- Completion ------------------------------------------------------------------

def _status(complete, started):
    return "completed" if complete else "in_progress" if started else "not_started"


def milestone_states(project, phase_states, cohort_names):
    records = {
        (record.milestone_id, record.cohort): record
        for record in ProjectMilestoneCompletion.objects.filter(project=project)
    }
    from api.services.gantt_derived import derived_states

    derived = derived_states(project, [name for name in cohort_names if name])
    states = {}
    for milestone in MILESTONES:
        phase = phase_states.get(ARTEFACTS[milestone["artefact"]][1], {})
        started = phase.get("status") in ("in_progress", "secured")
        if milestone["completion"] == "derived":
            for cohort in (cohort_names if milestone.get("cohort") else [""]):
                key = item_id(milestone["id"], cohort)
                state = derived.get(key) or {}
                complete = bool(state.get("complete"))
                states[key] = {
                    "status": _status(complete, state.get("started")),
                    "completedAt": _iso(state.get("completedAt")) if complete else None,
                    "completedBy": (state.get("completedBy") or None) if complete else None,
                }
            continue
        if milestone["completion"] == "page":
            complete = phase.get("status") == "secured"
            states[milestone["id"]] = {
                "status": _status(complete, started),
                "completedAt": _iso(phase.get("completedAt")) if complete else None,
                "completedBy": phase.get("completedBy") if complete else None,
            }
            continue
        for cohort in (cohort_names if milestone.get("cohort") else [""]):
            record = records.get((milestone["id"], cohort))
            states[item_id(milestone["id"], cohort)] = {
                "status": _status(bool(record), started),
                "completedAt": _iso(record.completed_at) if record else None,
                "completedBy": (record.completed_by or None) if record else None,
            }
    return states


def set_manual_completion(project, milestone_id, cohort, complete, email, cohort_names):
    milestone = MILESTONES_BY_ID.get(milestone_id)
    if not milestone:
        raise ValueError("Unknown milestone.")
    if milestone["completion"] != "manual":
        raise ValueError("This milestone is completed automatically from its artefact page (locking its artefact page or its own Complete action).")
    cohort = str(cohort or "").strip()
    if milestone.get("cohort"):
        if cohort not in cohort_names:
            raise ValueError("Select a current Resource Cohort.")
    elif cohort:
        raise ValueError("This milestone is not tracked per Cohort.")
    if complete:
        ProjectMilestoneCompletion.objects.get_or_create(
            project=project,
            milestone_id=milestone_id,
            cohort=cohort,
            defaults={"completed_at": timezone.now(), "completed_by": email},
        )
    else:
        ProjectMilestoneCompletion.objects.filter(
            project=project, milestone_id=milestone_id, cohort=cohort
        ).delete()


# --- Payload -----------------------------------------------------------------------

def owner_options(project):
    registration = StakeholderRegistration.objects.filter(project=project).only("team_members").first()
    options, seen = [], set()
    for person in (registration.team_members if registration and isinstance(registration.team_members, list) else []):
        if not isinstance(person, dict):
            continue
        email = str(person.get("email") or "").strip().lower()
        if not email or email in seen:
            continue
        seen.add(email)
        options.append({
            "email": email,
            "name": str(person.get("fullName") or "").strip() or email,
            "title": str(person.get("title") or "").strip(),
        })
    return options


def _span(plans):
    plans = [plan for plan in plans if plan]
    if not plans:
        return None
    return {"start": min(p["start"] for p in plans), "end": max(p["end"] for p in plans)}


def _actual_span(states):
    dates = [state["completedAt"][:10] for state in states if state.get("completedAt")]
    return {"start": min(dates), "end": max(dates)} if dates else None


def _rollup_status(states):
    if states and all(state["status"] == "completed" for state in states):
        return "completed"
    if any(state["status"] != "not_started" for state in states):
        return "in_progress"
    return "not_started"


def _row(row_id, state, saved, cohort=None):
    plan = _safe_plan(saved.get("plan"))
    completed_at = state.get("completedAt")
    return {
        "id": row_id,
        "cohort": cohort,
        "plan": plan,
        "owner": saved.get("owner") if isinstance(saved.get("owner"), dict) else None,
        "comments": saved.get("comments") if isinstance(saved.get("comments"), list) else [],
        "status": state["status"],
        "completedAt": completed_at,
        "completedBy": state.get("completedBy"),
        "late": bool(plan and completed_at and completed_at[:10] > plan["end"]),
        "overdue": bool(plan and not completed_at and date.today().isoformat() > plan["end"]),
    }


def build_milestone_tree(project, plan_record, phase_states, cohort_names):
    items = saved_items(plan_record, cohort_names, project.created_at)
    states = milestone_states(project, phase_states, cohort_names)
    stages = []
    all_rows = []
    for stage in STAGES:
        artefacts = []
        for milestone in (m for m in MILESTONES if m["stage"] == stage["id"]):
            if milestone.get("cohort") and not cohort_names:
                continue
            artefact = next((a for a in artefacts if a["id"] == milestone["artefact"]), None)
            if not artefact:
                artefact = {
                    "id": milestone["artefact"],
                    "key": f"{stage['id']}:{milestone['artefact']}",
                    "name": ARTEFACTS[milestone["artefact"]][0],
                    "milestones": [],
                }
                artefacts.append(artefact)
            # An empty-string scope is the project-level item ID, never a real cohort.
            if milestone.get("cohort") and cohort_names != [""]:
                rows = []
                for cohort in cohort_names:
                    row_id = item_id(milestone["id"], cohort)
                    rows.append(_row(row_id, states[row_id], items.get(row_id) or {}, cohort))
                entry = {
                    "id": milestone["id"],
                    "name": milestone["name"],
                    "completion": milestone["completion"], "completionRule": DERIVED_RULES.get(milestone["id"], ""),
                    "cohortTracked": True,
                    "cohorts": rows,
                    "plan": _span(row["plan"] for row in rows),
                    "actual": _actual_span(rows),
                    "status": _rollup_status(rows),
                }
            else:
                row = _row(milestone["id"], states[milestone["id"]], items.get(milestone["id"]) or {})
                rows = [row]
                entry = {
                    **row,
                    "name": milestone["name"],
                    "completion": milestone["completion"], "completionRule": DERIVED_RULES.get(milestone["id"], ""),
                    "cohortTracked": False,
                    "cohorts": [],
                    "actual": _actual_span(rows),
                }
            all_rows.extend(rows)
            artefact["milestones"].append(entry)
        for artefact in artefacts:
            rows = [r for m in artefact["milestones"] for r in (m["cohorts"] if m["cohortTracked"] else [m])]
            artefact.update({
                "plan": _span(r["plan"] for r in rows),
                "actual": _actual_span(rows),
                "status": _rollup_status(rows),
            })
        stage_rows = [r for a in artefacts for m in a["milestones"] for r in (m["cohorts"] if m["cohortTracked"] else [m])]
        stages.append({
            **stage,
            "artefacts": artefacts,
            "plan": _span(r["plan"] for r in stage_rows),
            "actual": _actual_span(stage_rows),
            "status": _rollup_status(stage_rows),
            "total": len(stage_rows),
            "planned": sum(bool(r["plan"]) for r in stage_rows),
            "completed": sum(r["status"] == "completed" for r in stage_rows),
        })
    return {
        "stages": stages,
        "summary": {
            "total": len(all_rows),
            "planned": sum(bool(r["plan"]) for r in all_rows),
            "completed": sum(r["status"] == "completed" for r in all_rows),
        },
        "ownerOptions": owner_options(project),
        "saved": bool(isinstance(getattr(plan_record, "milestones", None), dict) and plan_record.milestones.get("version")),
    }


def normalize_milestone_payload(raw_items, existing_items, cohort_names):
    """Validate incoming {itemId: {plan, owner, comments}}; changing a saved Plan needs a comment."""
    if not isinstance(raw_items, dict):
        raise ValueError("milestones must be an object keyed by milestone id.")
    allowed = set(expected_item_ids(cohort_names))
    existing_items = existing_items if isinstance(existing_items, dict) else {}
    normalized = {}
    for key, raw in raw_items.items():
        if key not in allowed:
            raise ValueError(f"Unknown milestone: {key}.")
        if not isinstance(raw, dict):
            raise ValueError("Each milestone must be an object.")
        previous = existing_items.get(key) or {}
        prior_comments = normalize_comments(previous.get("comments"))
        incoming_comments = normalize_comments(raw.get("comments"))
        known = {_comment_key(entry) for entry in prior_comments}
        added = [entry for entry in incoming_comments if _comment_key(entry) not in known]
        plan = normalize_plan(raw.get("plan"))
        prior_plan = _safe_plan(previous.get("plan"))
        if prior_plan and plan != prior_plan and not added:
            raise ValueError(f"A comment is required to change the saved Plan for {key.replace(COHORT_SEPARATOR, ' / ')}.")
        normalized[key] = {
            "plan": plan,
            "owner": normalize_owner(raw.get("owner")),
            "comments": merge_comments(prior_comments, added),
        }
    # A cohort can be temporarily hidden when Execution is reopened.
    for key, value in existing_items.items():
        normalized.setdefault(key, value)
    return normalized


def legacy_tasks_from_items(items, cohort_names, created_at, existing_tasks):
    """Project milestone Plans back onto artefact/cohort week rows for older consumers."""
    from api.views.project_gantt import _cohort_task_id, _normalize_tasks

    by_task = {}
    for milestone in MILESTONES:
        for cohort in (cohort_names if milestone.get("cohort") else [""]):
            plan = _safe_plan((items.get(item_id(milestone["id"], cohort)) or {}).get("plan"))
            by_task.setdefault(ARTEFACTS[milestone["artefact"]][1], []).append(plan)
            if cohort:
                by_task.setdefault(_cohort_task_id(milestone["stage"], cohort), []).append(plan)
    existing_by_id = {
        str(task.get("id")): task for task in (existing_tasks if isinstance(existing_tasks, list) else [])
        if isinstance(task, dict)
    }
    tasks = []
    for task in _normalize_tasks([], cohort_names=[name for name in cohort_names if name]):
        prior = existing_by_id.get(task["id"], {})
        if task["id"] in by_task:
            plan = date_plan_to_weeks(_span(by_task[task["id"]]), created_at)
        else:
            plan = prior.get("plan")
        tasks.append({**task, "plan": plan, "comments": prior.get("comments") or []})
    return tasks
