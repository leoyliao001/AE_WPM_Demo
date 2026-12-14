from django.db.models import Q

from api.models import (
    BusinessCase,
    MigrationIntakeSubmission,
    OpportunityAssessment,
    ProductOwnership,
    ProjectCharter,
)


def _join_preview(values, limit=3):
    items = [str(value).strip() for value in (values or []) if str(value).strip()]
    if not items:
        return "—"
    preview = ", ".join(items[:limit])
    if len(items) > limit:
        preview += f" (+{len(items) - limit} more)"
    return preview


def _serialize_approval_file(submission):
    if not submission.custom_approval_file_name:
        return None
    return {
        "name": submission.custom_approval_file_name,
        "size": submission.custom_approval_file_size,
        "type": submission.custom_approval_file_type,
    }


def serialize_business_case_file(submission):
    if not submission.business_case_file:
        return None
    return {
        "name": submission.business_case_file_name or submission.business_case_file.name.rsplit("/", 1)[-1],
        "size": submission.business_case_file_size,
        "url": f"/api/migration-dashboard/projects/{submission.pk}/business-case/file/",
    }


def serialize_intake_attachments(submission: MigrationIntakeSubmission) -> list[dict]:
    return [
        {
            "id": att.id,
            "name": att.file_name,
            "size": att.file_size,
            "type": att.file_type,
            "url": f"/api/migration-intake/attachments/{att.id}/download/",
        }
        for att in submission.attachments.all()
    ]


def _primary_site(submission):
    sites = (submission.default_location_strategies or []) + (submission.custom_location_strategies or [])
    for site in sites:
        value = str(site).strip()
        if value:
            return value
    return ""


def serialize_project_overview(submission: MigrationIntakeSubmission) -> dict:
    owner = ""
    try:
        owner = (
            OpportunityAssessment.objects.filter(migration_request_id=submission.migration_request_id)
            .values_list("owner", flat=True)
            .first()
            or ""
        )
    except Exception:
        owner = ""
    if not owner:
        ownership = ProductOwnership.objects.filter(region=submission.region)
        areas = submission.areas or []
        if areas:
            ownership = ownership.filter(Q(area__in=areas) | Q(area=""))
        owner = ownership.exclude(migration_manager="").order_by("id").values_list("migration_manager", flat=True).first() or ""
    site = _primary_site(submission)

    return {
        "id": submission.id,
        "migrationRequestId": submission.migration_request_id,
        "projectName": submission.project_name,
        "requestor": submission.requestor,
        "owner": owner,
        "requestedDate": submission.requested_date,
        "targetStartDate": submission.target_start_date,
        "targetEndDate": submission.target_end_date,
        "status": submission.status,
        "region": submission.region,
        "migrationType": submission.migration_type,
        "migrationTypeValue": submission.migration_type_value,
        "function": submission.function_name,
        "fteNumber": submission.fte_number,
        "areasCount": len(submission.areas or []),
        "countriesCount": len(submission.countries or []),
        "gscSite": site,
        "site": site,
        "productsPreview": _join_preview(submission.products),
        "products": submission.products or [],
        "areasPreview": _join_preview(submission.areas),
        "createdAt": submission.created_at.isoformat() if submission.created_at else "",
    }


def serialize_assigned_managers(registration, manager_options) -> list[dict]:
    assignments = registration.assignments or {} if registration else {}
    assignment = assignments.get("migration_manager")
    if not registration or "migration_manager" not in assignments:
        person_ids = [person.get("id") for person in manager_options if isinstance(person, dict)]
    else:
        person_ids = assignment.get("personIds", []) if isinstance(assignment, dict) else []
    if isinstance(assignment, dict) and assignment.get("notApplicable"):
        return []
    if not isinstance(person_ids, list):
        return []

    return _serialize_assigned_team_people(registration, manager_options, person_ids)


def serialize_assigned_wpm_focals(registration, focal_options) -> list[dict]:
    assignments = registration.assignments or {} if registration else {}
    assignment = assignments.get("wpm_focals")
    if not registration or "wpm_focals" not in assignments:
        person_ids = [person.get("id") for person in focal_options if isinstance(person, dict)]
    elif not isinstance(assignment, dict):
        return []
    elif assignment.get("notApplicable"):
        return []
    elif not assignment.get("personIds") and not assignment.get("lockedAt"):
        person_ids = [person.get("id") for person in focal_options if isinstance(person, dict)]
    else:
        person_ids = assignment.get("personIds", [])
    if not isinstance(person_ids, list):
        return []

    return _serialize_assigned_team_people(registration, focal_options, person_ids)


def _serialize_assigned_team_people(registration, options, person_ids):
    team_members_by_id = {
        str(person.get("id") or ""): person
        for person in (registration.team_members or [])
        if isinstance(person, dict)
    } if registration else {}
    options_by_id = {
        str(person.get("id") or ""): person
        for person in options
        if isinstance(person, dict)
    }
    results = []
    seen_emails = set()
    for person_id in person_ids:
        person_id = str(person_id)
        person = team_members_by_id.get(person_id) or options_by_id.get(person_id)
        if not person:
            continue
        email = str(person.get("email") or "").strip().lower()
        if not email or email in seen_emails:
            continue
        seen_emails.add(email)
        results.append({"email": email, "name": person.get("fullName") or email})
    return results


def serialize_project_detail(submission: MigrationIntakeSubmission) -> dict:
    from api.services.business_case import approval_progress, build_business_case, business_case_completion, case_status
    online = BusinessCase.objects.filter(project=submission).first()
    charter = ProjectCharter.objects.filter(project=submission).first()
    charter_review = False
    if charter and charter.locked_at:
        from api.services.project_charter import build_charter_sources
        charter_review = charter.source_fingerprint != build_charter_sources(submission)[1]
    online_status = case_status(online, build_business_case(submission, online)[3], approval_progress(submission)) if online else None
    overview = serialize_project_overview(submission)
    overview.update(
        {
            "areas": submission.areas or [],
            "countries": submission.countries or [],
            "areaCountryPairs": submission.area_country_pairs or [],
            "defaultLocationStrategies": submission.default_location_strategies or [],
            "customLocationStrategies": submission.custom_location_strategies or [],
            "locationStrategyCustom": submission.location_strategy_custom,
            "customLocationStrategyJustification": submission.custom_location_strategy_justification,
            "customApprovalFile": _serialize_approval_file(submission),
            "products": submission.products or [],
            "proposedScope": submission.proposed_scope,
            "projectCharterSaved": charter is not None,
            "projectCharterCompletionStatus": "secured" if charter and charter.locked_at else "in_progress" if charter else "not_started",
            "projectCharterNeedsReview": charter_review,
            "languageDependencies": submission.language_dependencies or [],
            "businessCaseSubmissionDate": (
                submission.business_case_submission_date.isoformat()
                if submission.business_case_submission_date
                else ""
            ),
            "businessCaseFile": serialize_business_case_file(submission),
            "businessCaseOnlineStatus": online_status,
            "businessCaseCompletionStatus": business_case_completion(online) if online else (
                "secured" if submission.business_case_submission_date else "not_started"
            ),
            "businessCaseNeedsReview": online_status == "needs_review",
            "attachments": serialize_intake_attachments(submission),
            "updatedAt": submission.updated_at.isoformat() if submission.updated_at else "",
        }
    )
    return overview


def _parse_fte(value) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def _add_bucket(bucket: dict, key: str, fte: int) -> None:
    if not key:
        return
    entry = bucket.get(key, {"count": 0, "fte": 0})
    entry["count"] += 1
    entry["fte"] += fte
    bucket[key] = entry


def build_dashboard_summary(submissions) -> dict:
    total_fte = 0
    by_status = {}
    by_region = {}
    by_product = {}
    unique_areas = set()
    unique_countries = set()

    for submission in submissions:
        fte = _parse_fte(submission.fte_number)
        total_fte += fte
        _add_bucket(by_status, submission.status, fte)
        _add_bucket(by_region, submission.region, fte)
        for area in submission.areas or []:
            area_name = str(area).strip()
            if area_name:
                unique_areas.add(area_name)
        for country in submission.countries or []:
            country_name = str(country).strip()
            if country_name:
                unique_countries.add(country_name)
        for product in submission.products or []:
            product_name = str(product).strip()
            if product_name:
                _add_bucket(by_product, product_name, fte)

    result = {
        "totalProjects": len(submissions),
        "totalFte": total_fte,
        "byStatus": by_status,
        "byRegion": by_region,
        "byProduct": by_product,
        "uniqueAreas": sorted(unique_areas),
        "uniqueCountries": sorted(unique_countries),
    }

    # TG-level status summary (counts + fte per TG per RAG-like bucket)
    try:
        from api.models import ProjectGanttPlan
        from api.views import project_gantt as _pg
    except Exception:
        # If imports fail, return result without tg_summary
        return result

    # TG labels follow canonical template order
    TG_LABELS = [
        "TG1 - Assessment",
        "TG2 - Business Case",
        "TG3 - Mobilization",
        "TG4 - Training & KT",
        "TG5 - Ramp Up",
        "TG6 - Hypercare",
        "TG7 - Closure",
    ]
    TG_TASK_IDS = [
        ("phase-opportunity-assessment",),
        ("phase-business-case",),
        ("phase-resources", "phase-access-enablement"),
        ("phase-knowledge-transfer",),
        ("phase-baseline-kpis",),
        ("phase-safety-resilience",),
        ("phase-lessons-learnt", "phase-decisions-agreements"),
    ]

    # Initialize buckets
    tg_summary = []
    for label in TG_LABELS:
        tg_summary.append({
            "label": label,
            "Delayed": {"count": 0, "fte": 0},
            "Delayed < 30 Days": {"count": 0, "fte": 0},
            "On Time": {"count": 0, "fte": 0},
            "Update Pending": {"count": 0, "fte": 0},
        })

    def _parse_int(v):
        try:
            return int(v or 0)
        except Exception:
            return 0

    for submission in submissions:
        fte = _parse_int(submission.fte_number)
        plan = ProjectGanttPlan.objects.filter(project=submission).first()
        created_at = getattr(submission, "created_at", None)
        tasks, _ = _pg.merge_gantt_tasks_with_template(
            plan.tasks if plan else None,
            created_at=created_at,
            phase_states=_pg._phase_tracker_states(submission, plan),
        )
        tasks_by_id = {task["id"]: task for task in tasks}

        for idx, task_ids in enumerate(TG_TASK_IDS):
            gate_tasks = [tasks_by_id[task_id] for task_id in task_ids]
            if not all(task["phaseStatus"] == "secured" for task in gate_tasks):
                bucket = "Update Pending"
            else:
                actual_ends = [
                    task["actual"]["endWeek"]
                    for task in gate_tasks
                    if task.get("actual")
                ]
                plan_ends = [
                    task["plan"]["endWeek"]
                    for task in gate_tasks
                    if task.get("plan")
                ]
                if actual_ends and plan_ends:
                    delta_weeks = max(actual_ends) - max(plan_ends)
                    bucket = (
                        "On Time"
                        if delta_weeks <= 0
                        else "Delayed < 30 Days"
                        if delta_weeks * 7 < 30
                        else "Delayed"
                    )
                else:
                    bucket = "On Time"

            tg_entry = tg_summary[idx]
            tg_entry[bucket]["count"] += 1
            tg_entry[bucket]["fte"] += fte

    result["tg_summary"] = tg_summary
    return result
