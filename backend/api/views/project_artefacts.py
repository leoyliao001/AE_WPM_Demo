from copy import deepcopy
import re

from django.core.validators import validate_email
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from rest_framework.decorators import api_view
from rest_framework.response import Response

from api.models import AccessEnablement, ApprovalWorkflow, BusinessCase, LearningCapabilityRecord, MigrationIntakeSubmission, MigrationTeam, ProjectMilestoneCompletion, ProjectResources, StakeholderRegistration
from api.permissions.attributes_access import get_request_email, normalize_email
from api.services.business_case import approval_progress, build_business_case, case_status, online_case_is_approved
from api.services.project_artefacts import (
    AREA_FIELDS, BARRIER_TYPES, EXECUTION_FIELDS, HIRING_STATUSES, HIRING_TYPES, HR_HIRING_TYPES, JOB_LEVELS,
    HR_FIELDS, IT_ITEMS, SYSTEM_CATALOGUE, access_summary, date_value,
    integer, hiring_types_for_site, migration_manager_emails, project_permissions, resource_audit_changes, resource_ready, resource_sites,
    rows_list, scope_source, scope_version_matches, text, visible_resource_projects,
)
from api.views.gsc_site_requests import project_gsc_site_requests
from api.services.intake_options import all_location_strategy_options, get_intake_options
from api.services.gantt_milestones import resource_rows_with_planned_doj
from api.services.resource_cohorts import (
    DEFAULT_COHORT, cohort_names, planning_cohort_names,
    resource_cohort_rows, uses_custom_cohorts,
)
from api.services.learning_capability import learning_progress_summary
from api.services.project_page_edit_lease import check_external_write, require_write


def _resource_audit_history(audit_log):
    history = deepcopy(audit_log or [])
    active_unlock = None
    for entry in history:
        old = entry.get("old") if isinstance(entry.get("old"), dict) else {}
        new = entry.get("new") if isinstance(entry.get("new"), dict) else {}
        entry["changes"] = resource_audit_changes(old, new)
        if entry.get("action") == "reopen":
            entry["unlockChanges"] = []
            active_unlock = entry
            continue
        if active_unlock and entry["changes"]:
            active_unlock["unlockChanges"].append({
                "revision": entry.get("revision"),
                "action": entry.get("action", ""),
                "by": entry.get("by", ""),
                "at": entry.get("at", ""),
                "changes": deepcopy(entry["changes"]),
            })
        if entry.get("action") == "submit":
            active_unlock = None
    return history


def _completed_cohort_tabs(project):
    from api.services.gantt_derived import resource_tab_completions

    return set(resource_tab_completions(project))


def _cohort_completion_payload(project):
    from api.services.gantt_derived import resource_tab_completions

    payload = {"execution": {}, "hr": {}}
    for (tab, cohort), item in resource_tab_completions(project).items():
        payload[tab][cohort] = {"at": timezone.localtime(item.completed_at).isoformat(), "by": item.completed_by}
    return payload


def _serialize(project, record, kind, email):
    source = scope_source(project)
    business_case = BusinessCase.objects.filter(project=project).first()
    business_case_source = {"locked": False, "status": "not_started", "population": None}
    if business_case:
        _, business_case_scope, _, fingerprint = build_business_case(project, business_case)
        business_case_status = case_status(business_case, fingerprint, approval_progress(project))
        locked = business_case.status == "submitted"
        current = business_case_status in {"submitted", "approved"}
        business_case_source = {
            "locked": locked,
            "status": business_case_status,
            "population": business_case_scope["migratableFte"] if current else None,
        }
    permissions = project_permissions(project, email, kind)
    changed = bool(record and not scope_version_matches(record.source_version, source))
    result = {
        "projectId": project.pk, "projectName": project.project_name,
        "migrationRequestId": project.migration_request_id, "requestor": project.requestor,
        "region": project.region, "areas": project.areas, "countries": project.countries,
        "products": project.products,
        "sites": resource_sites(project),
        "businessCase": business_case_source,
        "source": source, "sourceChanged": changed, "permissions": permissions,
        "saved": record is not None, "revision": record.revision if record else 0,
        "updatedAt": record.updated_at.isoformat() if record else "",
        "updatedBy": record.updated_by if record else "",
        "auditLog": _resource_audit_history(record.audit_log) if kind == "resources" and record else record.audit_log if record else [],
        "frozen": bool(record and record.status == "confirmed"),
    }
    if kind == "resources":
        rows = resource_rows_with_planned_doj(resource_cohort_rows(record), getattr(project, "gantt_plan", None))
        ready = resource_ready(rows, source)
        registration = StakeholderRegistration.objects.filter(project=project).first()
        manager_details = []
        if registration:
            members_by_id = {
                str(person.get("id") or ""): person
                for person in (registration.team_members or [])
                if isinstance(person, dict)
            }
            manager_directory = {
                f"migration-team-{manager.pk}": {
                    "fullName": normalize_email(manager.email).split("@", 1)[0].replace(".", " ").title(),
                    "email": normalize_email(manager.email),
                }
                for manager in MigrationTeam.objects.filter(role="Manager")
            }
            assignment = (registration.assignments or {}).get("migration_manager", {})
            if isinstance(assignment, dict):
                assignment_locked = bool(assignment.get("lockedAt"))
                for person_id in assignment.get("personIds", []) if isinstance(assignment.get("personIds"), list) else []:
                    person = members_by_id.get(str(person_id)) or manager_directory.get(str(person_id))
                    if person:
                        manager_details.append({
                            "name": str(person.get("fullName") or "").strip(),
                            "email": normalize_email(person.get("email")),
                            "locked": assignment_locked,
                        })
        result.update({
            "rows": rows, "ready": ready, "hiringTypes": HIRING_TYPES,
            "cohortMode": "custom" if uses_custom_cohorts(record) else "default",
            "defaultCohortName": DEFAULT_COHORT,
            "cohortCompletion": _cohort_completion_payload(project),
            "hiringStatuses": HIRING_STATUSES, "languages": get_intake_options()["languageOptions"],
            "siteOptions": resource_sites(project),
            "gscSiteOptions": resource_sites(project),
            "gscSiteRequestOptions": all_location_strategy_options(),
            "gscSiteRequests": project_gsc_site_requests(project),
            "migrationManagers": migration_manager_emails(project),
            "migrationManagerDetails": manager_details,
            "status": "needs_review" if changed and result["frozen"] else "confirmed" if result["frozen"] else "ready" if ready else "draft",
        })
    else:
        systems = record.systems if record else []
        barriers = record.barriers if record else []
        items = record.it_items if record and record.it_items else [{"id": item["id"], "qtyConfirmed": 0} for item in IT_ITEMS]
        confirmation = record.it_confirmation if record else {}
        summary = access_summary(systems, barriers, items, confirmation, source)
        result.update({
            "systems": systems, "barriers": barriers, "itItems": items,
            "itConfirmation": confirmation, "summary": summary,
            "savedBarrierIds": [barrier["id"] for barrier in barriers],
            "catalogue": SYSTEM_CATALOGUE, "standardItems": IT_ITEMS, "barrierTypes": BARRIER_TYPES,
            "status": "needs_review" if changed and result["frozen"] else "confirmed" if result["frozen"] else
                      "ready" if summary["ready"] else "at_risk" if record and not summary["ready"] else "draft",
        })
        registration = StakeholderRegistration.objects.filter(project=project).first()
        people = {person["id"]: person["email"] for person in registration.team_members} if registration else {}
        result["itContacts"] = sorted({
            people[person_id] for code, assignment in (registration.assignments if registration else {}).items()
            if code in {"gsc_leaders", "gsc_head_1"} and assignment.get("lockedAt")
            for person_id in assignment.get("personIds", []) if person_id in people
        })
    return result


RESOURCE_IDENTIFIER_PATTERN = re.compile(r"^[A-Za-z][0-9]+$")
APMM_ID_PATTERN = re.compile(r"^[A-Za-z]{3}[0-9]{3}$")
GSC_PID_PATTERN = re.compile(r"^[A-Za-z][0-9]{8}$")


def _validate_gsc_pid(value):
    if not value:
        raise ValueError("GSC PID is required.")
    if not GSC_PID_PATTERN.fullmatch(value):
        raise ValueError("GSC PID must be one alphabet followed by exactly 8 numbers (for example P60068789).")


def _validate_resource_identifier(field, value, required=False):
    if not value:
        if required:
            raise ValueError(f"{field} is required.")
        return
    if not RESOURCE_IDENTIFIER_PATTERN.fullmatch(value):
        raise ValueError(f"{field} must start with one alphabet followed only by numbers (for example G101).")


def _validate_apmm_id(value, required=False):
    if not value:
        if required:
            raise ValueError("APMM ID is required.")
        return
    if not APMM_ID_PATTERN.fullmatch(value):
        raise ValueError("APMM ID must contain exactly 3 letters followed by 3 numbers (for example ABC123).")


def _resource_rows(payload, record, permissions, action, email, source, completed=None):
    completed = completed or {}
    old_rows = resource_cohort_rows(record)
    raw = rows_list(payload.get("rows", old_rows), "Resources")
    was_custom = uses_custom_cohorts(record)
    custom = was_custom or any(name != DEFAULT_COHORT for name in cohort_names(raw))
    previous = {row["id"]: row for row in old_rows}
    if not permissions["edit"] and set(previous) != {row["id"] for row in raw}:
        raise PermissionError("Only a project lead or Resources administrator can add or remove resources.")
    if any(row.get("areaLockedAt") and row["id"] not in {item["id"] for item in raw} for row in previous.values()):
        raise ValueError("Reopen Area details before removing a submitted resource.")
    raw_ids = {item["id"] for item in raw}
    for row in previous.values():
        cohort = str(row.get("cohort") or "").strip()
        if row["id"] not in raw_ids and any((tab, cohort) in completed for tab in COHORT_TAB_FIELDS):
            raise ValueError(f"{cohort} is marked Complete. Reopen it before removing its positions.")
    area_cohort = str(payload.get("cohort") or "").strip() if action in {"submit_area", "reopen_area"} else ""
    result = []
    allowed_languages = set(get_intake_options()["languageOptions"])
    for row in raw:
        old = previous.get(row["id"], {})
        normalized = {"id": row["id"]}
        for field in EXECUTION_FIELDS + AREA_FIELDS + HR_FIELDS:
            value = row.get(field, "")
            normalized[field] = date_value(value, field) if field.endswith("Date") or field.endswith("Doj") else text(value, field)
        if not custom:
            normalized["cohort"] = DEFAULT_COHORT
        elif normalized["cohort"].casefold() == DEFAULT_COHORT.casefold():
            if was_custom or normalized["cohort"] != DEFAULT_COHORT:
                raise ValueError(f"{DEFAULT_COHORT} is reserved for automatic grouping.")
            normalized["cohort"] = ""
        # Unchanged PIDs saved before the 8-digit rule are kept so locked cohorts never block a save.
        if not (old and normalized["gscPid"] and normalized["gscPid"] == old.get("gscPid")):
            _validate_gsc_pid(normalized["gscPid"])
        _validate_resource_identifier("Deleted PID for Efficiency", normalized["deletedPid"])
        _validate_resource_identifier("Requisition ID", normalized["requisitionId"])
        _validate_resource_identifier("Area PID", normalized["areaPid"])
        if normalized["areaApmmId"] and not APMM_ID_PATTERN.fullmatch(normalized["areaApmmId"]):
            raise ValueError("Area APMM ID must contain exactly 3 letters followed by 3 numbers (for example ABC123).")
        _validate_apmm_id(
            normalized["apmmId"],
            required=normalized["hiringStatus"] == "Onboarded",
        )
        if normalized["jobLevel"] and normalized["jobLevel"] not in JOB_LEVELS:
            raise ValueError("Choose JL1, JL2, JL3 or JL4 for each resource.")
        if normalized["jobLevel"] == "JL4" and not source["migratableFteByLevel"].get("JL4") and old.get("jobLevel") != "JL4":
            raise ValueError("JL4 is unavailable because Scope has no positive JL4 Migratable FTE.")
        if normalized["hiringType"] and normalized["hiringType"] not in HIRING_TYPES:
            raise ValueError("Choose Efficiency, Backfill, External, IJP, Intern or Temporary for each resource.")
        if action == "submit" and not normalized["hiringType"]:
            raise ValueError("Choose a Hiring Type for each resource before submitting Resources.")
        if normalized["hiringType"] == "Temporary" and normalized["site"].strip() in {"Mumbai", "Chennai", "Pune"}:
            raise ValueError("Temporary is unavailable for Mumbai, Chennai and Pune.")
        if normalized["language"] and normalized["language"] not in allowed_languages:
            raise ValueError("Choose a language from the catalogue.")
        if normalized["hiringStatus"] not in HIRING_STATUSES + ["Not Applicable"]:
            raise ValueError("Choose a valid hiring status.")
        if not permissions["edit"] and any(normalized[field] != old.get(field, "") for field in EXECUTION_FIELDS + HR_FIELDS):
            raise PermissionError("Execution and HR / TAA details require project lead or Resources access.")
        if not permissions["area"] and any(normalized[field] != old.get(field, "") for field in AREA_FIELDS):
            raise PermissionError("Area details require a locked Area POC assignment or Resources access.")
        if old.get("areaLockedAt") and any(normalized[field] != old[field] for field in AREA_FIELDS):
            raise ValueError("Reopen Area details before changing submitted Area fields.")
        for key in ("areaLockedAt", "areaLockedBy"):
            normalized[key] = old.get(key, "")
        if normalized["hiringType"] in {"Efficiency", "Backfill"}:
            normalized.update({"hiringStatus": "Not Applicable", "requisitionId": ""})
        elif normalized["hiringStatus"] == "Not Applicable":
            raise ValueError("Not Applicable is reserved for Efficiency resources.")
        if normalized["actualDoj"] and normalized["pidCreationDate"] and normalized["actualDoj"] < normalized["pidCreationDate"]:
            raise ValueError("Actual DOJ cannot be earlier than PID creation.")
        if normalized["hiringStatus"] == "Onboarded" and not all(normalized[field] for field in ("actualDoj", "apmmId", "requisitionId")):
            raise ValueError("Onboarded resources require Actual DOJ, APMM ID and Requisition ID.")
        if action == "submit_area" and (not area_cohort or normalized["cohort"] == area_cohort):
            if not normalized["areaPid"]:
                raise ValueError("Area PID is required for every row before submitting Area details.")
            if not normalized["areaLockedAt"]:
                normalized.update({"areaLockedAt": timezone.now().isoformat(), "areaLockedBy": email})
        if action == "reopen_area" and (not area_cohort or normalized["cohort"] == area_cohort):
            normalized.update({"areaLockedAt": "", "areaLockedBy": ""})
        for tab, fields in COHORT_TAB_FIELDS.items():
            for cohort in {str(old.get("cohort") or "").strip(), normalized["cohort"].strip()}:
                if (tab, cohort) in completed and (
                    not old or normalized["cohort"] != old.get("cohort", "")
                    or any(normalized[field] != old.get(field, "") for field in fields)
                ):
                    raise ValueError(f"{COHORT_TAB_LABELS[tab]} for {cohort} is marked Complete. Reopen it before changing its positions.")
        result.append(normalized)
    if action == "submit_area" and not [row for row in result if not area_cohort or row["cohort"] == area_cohort]:
        raise ValueError("Add at least one resource before submitting Area details.")
    return result, custom


COHORT_TAB_FIELDS = {"execution": EXECUTION_FIELDS, "hr": HR_FIELDS}
COHORT_TAB_LABELS = {"execution": "Execution", "hr": "HR / TAA"}
EXECUTION_REQUIRED = (
    ("site", "GSC Site"), ("hiringType", "Hiring Type"), ("language", "Language"),
    ("pidCreationDate", "PID Creation Date"), ("gscPid", "GSC PID"), ("jobLevel", "Job Level"),
)


def cohort_completion_blockers(tab, rows):
    """Readiness of one cohort's positions before its Execution / HR-TAA tab can be marked Complete."""
    blockers = []
    for index, row in enumerate(rows, 1):
        label = row.get("gscPid") or f"Position {index}"
        if tab == "execution":
            missing = [name for field, name in EXECUTION_REQUIRED if not row.get(field)]
            if row.get("hiringType") == "Efficiency" and not row.get("deletedPid"):
                missing.append("Deleted PID for Efficiency")
        else:
            missing = [name for field, name in (("actualDoj", "Actual DOJ"), ("apmmId", "APMM ID")) if not row.get(field)]
            if row.get("hiringType") in HR_HIRING_TYPES:
                if row.get("hiringStatus") != "Onboarded":
                    missing.append("Hiring Status Onboarded")
                if not row.get("requisitionId"):
                    missing.append("Requisition ID")
        if missing:
            blockers.append(f"{label}: {', '.join(missing)}")
    return blockers


def _resource_cohort_completion(request, project, record, permissions, payload, action, email):
    from api.services.gantt_derived import RESOURCE_TAB_MILESTONES, cohort_rows

    tab = payload.get("tab")
    cohort = str(payload.get("cohort") or "").strip()
    if tab not in RESOURCE_TAB_MILESTONES:
        return Response({"error": "Choose the Execution or HR / TAA tab."}, status=400)
    if action == "complete_cohort" and not permissions["edit"]:
        return Response({"error": "Only a project lead or Resources administrator can mark a cohort Complete."}, status=403)
    if action == "reopen_cohort" and not permissions["reopen"]:
        return Response({"error": "Only the assigned Migration Manager or a Platform Super Admin can reopen a completed cohort."}, status=403)
    rows = cohort_rows(resource_cohort_rows(record), cohort)
    if not cohort or not rows:
        return Response({"error": "Select a saved cohort with positions."}, status=400)
    if blocked := require_write(request, project, "resources", email):
        return blocked
    milestone = RESOURCE_TAB_MILESTONES[tab]
    existing = ProjectMilestoneCompletion.objects.filter(project=project, milestone_id=milestone, cohort=cohort)
    reason = ""
    try:
        if action == "complete_cohort":
            if existing.exists():
                raise ValueError(f"{COHORT_TAB_LABELS[tab]} for {cohort} is already Complete.")
            if blockers := cohort_completion_blockers(tab, rows):
                raise ValueError(f"Complete {COHORT_TAB_LABELS[tab]} details for {cohort} first. " + "; ".join(blockers[:5]))
            ProjectMilestoneCompletion.objects.create(
                project=project, milestone_id=milestone, cohort=cohort,
                completed_at=timezone.now(), completed_by=email,
            )
        else:
            if not existing.exists():
                raise ValueError(f"{COHORT_TAB_LABELS[tab]} for {cohort} is not Complete.")
            reason = text(payload.get("reason"), "Reopen reason", 2000, True)
            existing.delete()
    except ValueError as exc:
        return Response({"error": str(exc)}, status=400)
    record.audit_log = [*record.audit_log, {
        "action": action, "by": email, "at": timezone.now().isoformat(),
        "revision": record.revision, "reason": reason, "tab": tab, "cohort": cohort,
    }]
    record.save(update_fields=["audit_log", "updated_at"])
    return Response(_serialize(project, record, "resources", email))


def _access_data(payload, record, permissions, source, email):
    systems = []
    raw = rows_list(payload.get("systems", record.systems if record else []), "Systems", 100)
    for row in raw:
        system = text(row.get("systemId"), "System", required=True)
        if system not in {item["id"] for item in SYSTEM_CATALOGUE}:
            raise ValueError("Choose a system from the catalogue.")
        if type(row.get("isSecured")) is not bool:
            raise ValueError("Each system must have a Yes / No secured status.")
        systems.append({
            "id": row["id"], "systemId": system,
            "accessType": text(row.get("accessType", ""), "Access / licence type"),
            "usersNeeded": integer(row.get("usersNeeded"), "Users needed"),
            "isSecured": row["isSecured"],
        })
    if len({row["systemId"] for row in systems}) != len(systems):
        raise ValueError("Each catalogue system can only be recorded once.")
    old_systems = record.systems if record else []
    if not permissions["edit"] and systems != old_systems:
        raise PermissionError("Only the project lead or Access & Enablement administrator can change systems.")
    raw_barriers = rows_list(payload.get("barriers", []), "Barriers", 500)
    old_barriers = {row["id"]: row for row in (record.barriers if record else [])}
    if not set(old_barriers).issubset({row["id"] for row in raw_barriers}):
        raise ValueError("Barrier history cannot be deleted. Resolve a barrier by securing its system.")
    barriers = []
    systems_by_id = {row["id"]: row for row in systems}
    for row in raw_barriers:
        old = old_barriers.get(row["id"], {})
        if old.get("status") == "resolved":
            if any(row.get(key) != value for key, value in old.items()):
                raise ValueError("Resolved barriers are immutable history.")
            barriers.append(old)
            continue
        system_id = text(row.get("systemLineId"), "Affected system", required=True)
        kind = text(row.get("type"), "Barrier type", required=True)
        if kind not in BARRIER_TYPES:
            raise ValueError("Choose a valid barrier type.")
        owner = text(row.get("owner"), "Barrier owner email", 254, True)
        try:
            validate_email(owner)
        except ValidationError:
            raise ValueError("Barrier owner must be a valid email address for reminders.")
        normalized = {
            "id": row["id"], "systemLineId": system_id, "type": kind, "owner": owner,
            "targetDate": date_value(row.get("targetDate"), "Target date", True),
            "description": text(row.get("description"), "Barrier description", 500, True),
            "status": "open", "resolvedAt": "",
            "systemName": next(
                (item["label"] for item in SYSTEM_CATALOGUE if item["id"] == systems_by_id.get(system_id, {}).get("systemId")), old.get("systemName", "Removed system")
            ),
            "lastNotifiedAt": old.get("lastNotifiedAt", ""),
        }
        if system_id not in systems_by_id or systems_by_id[system_id]["isSecured"]:
            if not old:
                raise ValueError("A new barrier must refer to an unsecured system.")
            normalized.update({"status": "resolved", "resolvedAt": timezone.now().isoformat()})
        barriers.append(normalized)
    if not permissions["edit"] and barriers != (record.barriers if record else []):
        raise PermissionError("Only the project lead or Access & Enablement administrator can change barriers.")
    for system in systems:
        if not system["isSecured"] and not any(row["systemLineId"] == system["id"] and row["status"] == "open" for row in barriers):
            raise ValueError("Every unsecured system requires a barrier record with owner, target date and description.")
    items = rows_list(payload.get("itItems"), "IT requirements", 5)
    if {item["id"] for item in items} != {item["id"] for item in IT_ITEMS}:
        raise ValueError("All five standard IT requirement items must be present.")
    items = [{"id": item["id"], "qtyConfirmed": integer(item.get("qtyConfirmed"), "Quantity confirmed")} for item in items]
    items.sort(key=lambda item: next(index for index, standard in enumerate(IT_ITEMS) if standard["id"] == item["id"]))
    previous_items = record.it_items if record and record.it_items else [{"id": item["id"], "qtyConfirmed": 0} for item in IT_ITEMS]
    old_quantities = {item["id"]: item["qtyConfirmed"] for item in previous_items}
    changed = any(item["qtyConfirmed"] != old_quantities.get(item["id"], 0) for item in items)
    if changed and not permissions["it"]:
        raise PermissionError("Only a locked GSC Leader / GSC Head-1 or Access & Enablement administrator can update IT quantities.")
    if source["ready"] and any(item["qtyConfirmed"] > source["population"] for item in items):
        raise ValueError("Confirmed quantities cannot exceed the locked Scope population.")
    previous_by_id = {item["id"]: item for item in previous_items}
    items = [
        {**item,
         "updatedBy": email if item["qtyConfirmed"] != old_quantities.get(item["id"], 0) else previous_by_id[item["id"]].get("updatedBy", ""),
         "updatedAt": timezone.now().isoformat() if item["qtyConfirmed"] != old_quantities.get(item["id"], 0) else previous_by_id[item["id"]].get("updatedAt", "")}
        for item in items
    ]
    confirmation = deepcopy(record.it_confirmation) if record else {}
    if changed or (confirmation and not scope_version_matches(confirmation.get("sourceVersion"), source)):
        confirmation = {}
    if payload.get("action") == "confirm_it":
        if not permissions["it"]:
            raise PermissionError("IT confirmation requires a locked GSC Leader / GSC Head-1 or Access & Enablement administrator.")
        if not source["ready"] or any(item["qtyConfirmed"] != source["population"] for item in items):
            raise ValueError("Every IT item must match the locked Scope population before confirmation.")
        confirmation = {
            "by": email, "at": timezone.now().isoformat(),
            "comment": text(payload.get("confirmationComment", ""), "IT confirmation comment", 2000),
            "sourceVersion": source["version"],
        }
    return systems, barriers, items, confirmation


@api_view(["GET", "POST"])
def project_artefact(request, project_id, kind):
    model = ProjectResources if kind == "resources" else AccessEnablement
    email = normalize_email(get_request_email(request))
    if not email:
        return Response({"error": "Sign in required."}, status=401)
    with transaction.atomic():
        projects = MigrationIntakeSubmission.objects
        if request.method == "POST":
            projects = projects.select_for_update()
        project = projects.filter(pk=project_id).first()
        if not project:
            return Response({"error": "Project not found."}, status=404)
        permissions = project_permissions(project, email, kind)
        if not permissions["view"]:
            return Response({"error": "Only the project requestor, Project Team or users with this artefact's access can view it."}, status=403)
        record = model.objects.filter(project=project).first()
        if request.method == "GET":
            return Response(_serialize(project, record, kind, email))
        payload = request.data
        if not isinstance(payload, dict):
            return Response({"error": "Request body must be an object."}, status=400)
        revision = payload.get("revision")
        source = scope_source(project)
        if type(revision) is not int or revision != (record.revision if record else 0) or payload.get("sourceVersion") != source["version"]:
            return Response({"error": "Project or Scope data changed. Reload before saving; your inputs have been retained."}, status=409)
        action = payload.get("action", "save")
        allowed = {"save", "submit", "reopen", "submit_area", "reopen_area", "complete_cohort", "reopen_cohort"} if kind == "resources" else {"save", "submit", "reopen", "confirm_it"}
        if not isinstance(action, str) or action not in allowed:
            return Response({"error": "Unsupported artefact action."}, status=400)
        if action in {"complete_cohort", "reopen_cohort"}:
            return _resource_cohort_completion(request, project, record, permissions, payload, action, email)
        previous_cohorts = planning_cohort_names(record) if kind == "resources" else []
        if action == "reopen" and not permissions["reopen"]:
            label = "Resources" if kind == "resources" else "Access & Enablement"
            return Response({"error": f"Only the assigned Migration Manager or a Platform Super Admin can unlock {label}."}, status=403)
        if action != "reopen" and not permissions["edit"] and not (kind == "access_enablement" and permissions["it"] and action in {"save", "confirm_it"}) and not (
            kind == "resources" and permissions["area"] and action in {"save", "submit_area", "reopen_area"}
        ):
            return Response({"error": "You do not have permission for this action."}, status=403)
        if record and record.status == "confirmed" and action != "reopen":
            return Response({"error": "Confirmed records are frozen. Reopen with a reason before editing."}, status=409)
        if blocked := require_write(request, project, kind.replace("_", "-"), email):
            return blocked
        if kind == "resources" and action in {"submit", "reopen"}:
            if blocked := check_external_write(request, project, "gantt", email, "resources_change", can_override=False):
                return blocked
        previous = {"status": record.status, "sourceVersion": record.source_version} if record else {}
        if record:
            fields = ("rows",) if kind == "resources" else ("systems", "barriers", "it_items", "it_confirmation")
            previous.update({key: deepcopy(getattr(record, key)) for key in fields})
            if kind == "resources":
                previous["noCohortsRequired"] = record.no_cohorts_required
        reason = ""
        try:
            if action in {"reopen", "reopen_area"}:
                reason = text(payload.get("reason"), "Revision reason", 2000, True)
            if action == "reopen":
                if not record or record.status != "confirmed":
                    raise ValueError("Only a confirmed record can be reopened.")
                record.status = "draft"
                if kind == "resources":
                    record.rows = resource_cohort_rows(record)
                    record.no_cohorts_required = False
                else:
                    record.it_confirmation = {}
            elif kind == "resources":
                rows, custom = _resource_rows(payload, record, permissions, action, email, source, _completed_cohort_tabs(project))
                if payload.get("noCohortsRequired", False) is not False:
                    raise ValueError("Resources must use at least one cohort.")
                if any(row["site"] and row["site"] not in resource_sites(project) for row in rows):
                    raise ValueError("Choose a GSC site from the project or site catalogue.")
                if action == "submit" and custom and not cohort_names(rows):
                    raise ValueError("Assign positions to at least one cohort before confirming Resources.")
                if action == "submit" and not resource_ready(rows, source):
                    raise ValueError("Match locked Scope FTE, submit Area PIDs and complete onboarding / Efficiency details before confirming Resources.")
                if record is None:
                    record = model(project=project)
                record.rows = rows
                record.use_custom_cohorts = custom
                record.no_cohorts_required = False
                record.status = "confirmed" if action == "submit" else "draft"
            else:
                systems, barriers, items, confirmation = _access_data(payload, record, permissions, source, email)
                if action == "submit" and (
                    not access_summary(systems, barriers, items, confirmation, source)["ready"]
                    or any(not row["accessType"] or row["usersNeeded"] == 0 for row in systems)
                ):
                    raise ValueError("Record access types and users, secure all systems and confirm all IT items before submitting.")
                if record is None:
                    record = model(project=project)
                record.systems, record.barriers, record.it_items, record.it_confirmation = systems, barriers, items, confirmation
                record.status = "confirmed" if action == "submit" else "draft"
        except PermissionError as exc:
            return Response({"error": str(exc)}, status=403)
        except ValueError as exc:
            return Response({"error": str(exc)}, status=400)
        if kind == "resources":
            current_cohorts = planning_cohort_names(record)
            if set(previous_cohorts) != set(current_cohorts):
                if action not in {"submit", "reopen"}:
                    if blocked := check_external_write(request, project, "gantt", email, "resources_change", can_override=False):
                        return blocked
                from api.views.project_gantt import synchronize_gantt_cohort_rows

                synchronize_gantt_cohort_rows(project, previous_cohorts, current_cohorts)
                project.refresh_from_db()
            record.rows = resource_rows_with_planned_doj(record.rows, getattr(project, "gantt_plan", None))
        record.source_version = source["version"]
        record.revision += 1
        record.updated_by = email
        current = {"rows": record.rows} if kind == "resources" else {
            "systems": record.systems, "barriers": record.barriers,
            "it_items": record.it_items, "it_confirmation": record.it_confirmation,
        }
        current.update({"status": record.status, "sourceVersion": record.source_version})
        if kind == "resources":
            current["noCohortsRequired"] = record.no_cohorts_required
        record.audit_log = [*record.audit_log, {
            "action": action, "by": email, "at": timezone.now().isoformat(),
            "revision": record.revision, "reason": reason, "old": previous, "new": current,
        }]
        if kind == "resources":
            record.audit_log = _resource_audit_history(record.audit_log)
        record.save()
        return Response(_serialize(project, record, kind, email))


@api_view(["GET"])
def resource_projects(request):
    email = normalize_email(get_request_email(request))
    if not email:
        return Response({"error": "Sign in required."}, status=401)
    projects = MigrationIntakeSubmission.objects.select_related(
        "resources", "scope_statement", "learning_capability", "gantt_plan",
    ).prefetch_related("scope_statement__lines")
    projects = visible_resource_projects(projects, email)
    online = {case.project_id: case for case in BusinessCase.objects.select_related("project")}
    from api.views.approval_cycle import _progress
    legacy_progress = {
        workflow.migration_request_id: _progress(workflow)
        for workflow in ApprovalWorkflow.objects.all()
    }
    rows = []
    for project in projects.order_by("-id"):
        source = scope_source(project)
        case = online.get(project.pk)
        business_case = {"locked": False, "status": "not_started", "population": None}
        if case:
            _, business_case_scope, _, fingerprint = build_business_case(project, case)
            business_case_status = case_status(case, fingerprint, approval_progress(project))
            business_case["locked"] = case.status == "submitted"
            business_case["status"] = business_case_status
            current = business_case_status in {"submitted", "approved"}
            business_case["population"] = business_case_scope["migratableFte"] if current else None
            approved = business_case["status"] == "approved"
        else:
            progress = legacy_progress.get(project.migration_request_id)
            approved = bool(project.business_case_submission_date and progress and progress["step"] > progress["seqLen"] and progress["completed"])
        try:
            resource = project.resources
        except ProjectResources.DoesNotExist:
            resource = None
        try:
            learning_record = project.learning_capability
        except LearningCapabilityRecord.DoesNotExist:
            learning_record = None
        resource_rows = resource_rows_with_planned_doj(
            resource_cohort_rows(resource), getattr(project, "gantt_plan", None)
        ) if resource else []
        hiring_status_counts = {status: 0 for status in HIRING_STATUSES + ["Not Applicable"]}
        pid_creation_months = {}
        planned_doj_months = {}
        for resource_row in resource_rows:
            hiring_status = resource_row.get("hiringStatus")
            if hiring_status in hiring_status_counts:
                hiring_status_counts[hiring_status] += 1
            for field, counts in (("pidCreationDate", pid_creation_months), ("plannedDoj", planned_doj_months)):
                value = resource_row.get(field, "")
                if isinstance(value, str) and len(value) >= 7 and value[4:5] == "-":
                    month = value[:7]
                    counts[month] = counts.get(month, 0) + 1
        population = business_case["population"]
        rows.append({
            "projectId": project.pk, "projectName": project.project_name,
            "migrationRequestId": project.migration_request_id, "products": project.products,
            "region": project.region, "areas": project.areas,
            "sites": list(dict.fromkeys(project.default_location_strategies or []))
            + list(
                site
                for site in (project.custom_location_strategies or [])
                if site not in (project.default_location_strategies or [])
            )
            if not project.location_strategy_custom
            else list(dict.fromkeys(project.custom_location_strategies or [])),
            "targetStartDate": project.target_start_date,
            "targetEndDate": project.target_end_date,
            "approvedFte": population if approved else None,
            "pipelineFte": population if business_case["status"] == "submitted" else None,
            "approvalStatus": "Approved" if approved else "Needs review" if business_case["status"] == "needs_review" else "Pipeline" if business_case["status"] == "submitted" else "Not locked",
            "businessCase": business_case,
            "resourceSummary": {
                "total": len(resource_rows),
                "cohorts": len({str(row.get("cohort") or "").strip() for row in resource_rows if str(row.get("cohort") or "").strip()}),
                "hiringStatusCounts": hiring_status_counts,
                "pidCreated": sum(bool(row.get("gscPid")) for row in resource_rows),
                "requisitionsRaised": sum(bool(row.get("requisitionId")) for row in resource_rows),
                "onboarded": sum(
                    row.get("hiringStatus") == "Onboarded" and bool(row.get("actualDoj")) and bool(row.get("apmmId"))
                    for row in resource_rows
                ),
                "pidCreationMonths": pid_creation_months,
                "plannedDojMonths": planned_doj_months,
            },
            "learningSummary": learning_progress_summary(
                learning_record.state if learning_record else {},
                bool(learning_record and learning_record.evidence),
            ),
            "saved": bool(resource),
            "status": ("confirmed" if scope_version_matches(resource.source_version, source) else "needs_review")
                      if resource and resource.status == "confirmed" else "draft" if resource else "not_started",
        })
    return Response({"rows": rows, "count": len(rows)})
