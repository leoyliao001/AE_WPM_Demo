import copy
import json
import re
from functools import lru_cache

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from rest_framework.decorators import api_view
from rest_framework.response import Response

from api.models import MigrationIntakeSubmission, OpportunityAssessment, OpportunityAssessmentScope, ServiceCatalogue, StakeholderRegistration
from api.permissions.attributes_access import get_request_email, is_super_admin, normalize_email
from api.services.opportunity_assessment_fte import FREQUENCIES, LEGACY_PRODUCTIVE_HOURS, calculate_task_fte
from api.services.intake_options import INTAKE_OPTIONS
from api.services.project_page_edit_lease import require_write
from api.views.opportunity_assessment import _build_setup_context, _deny_unless_requestor, _get_project, _parse_number
from api.views.fpo_catalogue_requests import catalogue_request_reminders
from api.views.stakeholder_registration import _assigned_role_emails, _saved_migration_managers


FIELD_MAP = {
    "p": "product", "loc": "location", "l1": "l1", "l2": "l2", "l3": "l3", "l4": "l4",
    "task": "task_name", "desc": "task_description", "mig": "migratable_to_gsc",
    "cx": "business_criticality", "sop": "sop_iop_exists", "freq": "task_frequency",
    "uom": "unit_of_measure", "vol": "volume_monthly", "tpu": "task_time_per_unit_min",
}
LEGACY_FIELDS = ("upstream", "downstream", "risks_related", "training_time_needed", "recommended_handoff_duration")
OPTIONS = {
    "cx": {"", "Low", "Medium", "High"}, "sop": {"", "Y", "N"},
    "freq": {"", *FREQUENCIES}, "mgsc": {"", "Yes", "No"},
    "exc": {"", "Language Barrier", "Legal Issues", "Already in GSC"},
}


def _migration_manager_emails(project, registration):
    if registration is None:
        return []
    return _assigned_role_emails(registration, "migration_manager")


def _catalogue_countries(project):
    mapping = INTAKE_OPTIONS["areaCountryMapping"]
    return list(dict.fromkeys(
        country
        for area in (project.areas or [])
        for country in mapping.get(area, [])
    ))


@lru_cache(maxsize=1)
def _base_catalogue():
    source = (settings.BASE_DIR.parent / "refer doc" / "WPM_Pulse_OA_Task_Scoping.html").read_text(encoding="utf-8")
    return json.JSONDecoder().raw_decode(source.split("const CAT=", 1)[1])[0]


@lru_cache(maxsize=1)
def _catalogue_additions():
    catalogue = _base_catalogue()
    keys = {tuple(str(value).strip().casefold() for value in row[:5]) for row in catalogue}
    additions = []
    for row in ServiceCatalogue.objects.all().values("product", "l1", "l2", "l3", "l4", "current_ownership"):
        hierarchy = tuple(str(row[field] or "").strip() for field in ("product", "l1", "l2", "l3", "l4"))
        key = tuple(value.casefold() for value in hierarchy)
        if not all(hierarchy) or key in keys:
            continue
        additions.append([*hierarchy, "", row["current_ownership"] or "", "", hierarchy[4]])
        keys.add(key)
    return additions


@lru_cache(maxsize=1)
def _catalogue():
    return _base_catalogue() + _catalogue_additions()


def _initial_state(project):
    tasks = []
    catalogue = _catalogue()
    refs = {tuple(item[:5]): index for index, item in enumerate(catalogue)}
    for item in OpportunityAssessment.objects.filter(migration_request_id=project.migration_request_id):
        row = {key: getattr(item, field) for key, field in FIELD_MAP.items()}
        row["sop"] = {"yes": "Y", "no": "N", "y": "Y", "n": "N"}.get(row["sop"].strip().lower(), row["sop"])
        row.update({"id": f"legacy{item.pk}", "ref": refs.get(tuple(row[key] for key in ("p", "l1", "l2", "l3", "l4"))),
                    "ctry": "All", "dir": "", "mgsc": "", "exc": "", "legacy_id": item.pk,
                    "hrs": item.scope_details.get("hrs", LEGACY_PRODUCTIVE_HOURS),
                    "legacy_fields": {field: getattr(item, field) for field in LEGACY_FIELDS}})
        tasks.append(row)
    return {"cat": None, "task": tasks, "seq": 1, "mode": "task" if tasks else ""}


def _validate_state(raw, project):
    if not isinstance(raw, dict) or raw.get("mode", "") not in ("", "cat", "task"):
        raise ValueError("Invalid scoping method.")
    state = copy.deepcopy(raw)
    if not isinstance(state.get("seq"), int) or isinstance(state["seq"], bool) or state["seq"] < 1:
        raise ValueError("Invalid task sequence.")
    catalogue = _catalogue()
    countries = set(_catalogue_countries(project)) | set(project.countries or [])
    all_ids = set()

    def validate_rows(rows, allow_shared_refs=False):
        ids = set()
        refs = set()
        if not isinstance(rows, list) or len(rows) > 20000:
            raise ValueError("Invalid scope rows.")
        for row in rows:
            row_id = row.get("id") if isinstance(row, dict) else None
            if not isinstance(row_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", row_id) or row_id in all_ids:
                raise ValueError("Missing or duplicate row ID.")
            all_ids.add(row_id)
            ids.add(row_id)
            legacy = row.get("legacy_fields", {})
            if not isinstance(legacy, dict):
                raise ValueError("Invalid legacy task details.")
            for field in LEGACY_FIELDS:
                value = legacy.get(field, "")
                limit = OpportunityAssessment._meta.get_field(field).max_length
                if not isinstance(value, str) or (limit and len(value) > limit):
                    raise ValueError(f"Invalid legacy {field}.")
            ref = row.get("ref")
            if ref is not None:
                if not isinstance(ref, int) or isinstance(ref, bool) or ref < 0 or ref >= len(catalogue) or (ref in refs and not allow_shared_refs):
                    raise ValueError("Invalid or duplicate catalogue reference.")
                refs.add(ref)
                item = catalogue[ref]
                row.update(dict(zip(("p", "l1", "l2", "l3", "l4", "dir", "mig"), item[:7])))
            elif not row.get("legacy_id"):
                raise ValueError("Task must reference the service catalogue.")
            for key, field in FIELD_MAP.items():
                value = row.get(key, "")
                if not isinstance(value, (str, int, float)) or isinstance(value, bool):
                    raise ValueError(f"Invalid {field}.")
                row[key] = str(value).strip()
                max_length = OpportunityAssessment._meta.get_field(field).max_length
                if max_length and len(row[key]) > max_length:
                    raise ValueError(f"{field} exceeds {max_length} characters.")
            for key, choices in OPTIONS.items():
                if row.get(key, "") not in choices:
                    raise ValueError(f"Invalid {key} value.")
            if row.get("mgsc") == "Yes":
                row["exc"] = ""
            country = row.get("ctry") or "All"
            if not isinstance(country, str) or (country != "All" and not set(country.split("; ")).issubset(countries)):
                raise ValueError("Country must belong to this project's intake.")
            row["ctry"] = country
            for key in ("vol", "tpu"):
                if row[key] and (_parse_number(row[key]) is None or _parse_number(row[key]) < 0):
                    raise ValueError("Volume and task time must be finite non-negative numbers.")
            raw_hours = row.get("hrs", "")
            if not isinstance(raw_hours, (str, int, float)) or isinstance(raw_hours, bool):
                raise ValueError("Productive hrs / FTE / month must be a finite non-negative number.")
            hours = str(raw_hours).strip() or "0"
            number = _parse_number(hours)
            if len(hours) > 64 or number is None or number < 0:
                raise ValueError("Productive hrs / FTE / month must be a finite non-negative number.")
            row["hrs"] = hours.replace(",", "")
            row_fte = calculate_task_fte(row)
            row["fte"] = f"{row_fte:.4f}" if row_fte is not None else ""

    task_rows = state.get("task")
    if task_rows is None:
        task_rows = []
        state["task"] = task_rows
    validate_rows(task_rows)

    groups = state.get("catGroups")
    if groups is not None:
        if not isinstance(groups, list) or len(groups) > len(countries):
            raise ValueError("Invalid catalogue country groups.")
        group_ids = set()
        grouped_countries = set()
        for group in groups:
            if not isinstance(group, dict):
                raise ValueError("Invalid catalogue country group.")
            group_id = group.get("id")
            label = group.get("label")
            selected = group.get("countries")
            group_rows = group.get("rows")
            if (not isinstance(group_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", group_id)
                    or group_id in group_ids or not isinstance(label, str) or not label.strip()
                    or len(label) > 200 or not isinstance(selected, list) or not selected
                    or any(not isinstance(country, str) or country not in countries for country in selected)
                    or len(set(selected)) != len(selected) or grouped_countries.intersection(selected)):
                raise ValueError("Invalid catalogue country group.")
            group_ids.add(group_id)
            grouped_countries.update(selected)
            validate_rows(group_rows)
            country_value = "; ".join(selected)
            for row in group_rows:
                row["ctry"] = country_value
        active_id = state.get("activeCatGroup") or ""
        if active_id and active_id not in group_ids:
            raise ValueError("Invalid active catalogue country group.")
        active = next((group for group in groups if group["id"] == active_id), groups[0] if groups else None)
        state["cat"] = active["rows"] if active else []
    elif state.get("cat") is not None:
        validate_rows(state["cat"])
    if state.get("mode") == "cat" and state.get("cat") is None:
        raise ValueError("Catalogue data is missing.")
    return state


def _active_scope_rows(state):
    mode = state.get("mode")
    if mode == "cat" and isinstance(state.get("catGroups"), list):
        return [
            (group.get("label") or "Catalogue", index, row)
            for group in state["catGroups"] if isinstance(group, dict)
            for index, row in enumerate(group.get("rows") or [], 1)
            if isinstance(row, dict)
        ]
    rows = state.get(mode) if mode in {"cat", "task"} else []
    return [("", index, row) for index, row in enumerate(rows or [], 1) if isinstance(row, dict)]


def _lock_blockers(state):
    if not state.get("mode"):
        return [{"key": "method", "message": "Select a scoping method."}]
    rows = _active_scope_rows(state)
    if not rows:
        return [{"key": "rows", "message": "Add at least one complete task."}]
    required = (
        ("p", "Product"), ("ctry", "Country"), ("loc", "Location"),
        ("l1", "L1"), ("l2", "L2"), ("l3", "L3"), ("l4", "L4"),
        ("task", "Task Name"), ("desc", "Task Description"),
        ("mig", "Migratable to GSC as per service catalogue"),
        ("cx", "Business Criticality"), ("sop", "SOP/IOP Exists"),
        ("freq", "Task Frequency"), ("uom", "Unit of measure"),
        ("vol", "Volume"), ("tpu", "Task time per unit"),
        ("mgsc", "Migratable to GSC"),
    )
    blockers = []
    for sequence, (group, index, row) in enumerate(rows):
        missing = [label for key, label in required if not str(row.get(key) or "").strip()]
        for key, label in (("vol", "Volume"), ("tpu", "Task time per unit")):
            if str(row.get(key) or "").strip():
                value = _parse_number(row[key])
                if value is None or value <= 0:
                    missing.append(f"{label} must be greater than 0")
        hours = _parse_number(row.get("hrs"))
        if hours is None or hours <= 0:
            missing.append("Productive hrs / FTE / month must be greater than 0")
        if row.get("mgsc") == "No" and not str(row.get("exc") or "").strip():
            missing.append("Exceptions")
        if missing:
            prefix = f"{group} - " if group else ""
            task = str(row.get("task") or row.get("l4") or "").strip()
            label = f" ({task})" if task else ""
            blockers.append({
                "key": f"row:{sequence}",
                "message": f"{prefix}Row {index}{label}: {', '.join(missing)}.",
            })
    return blockers


def opportunity_status(scope, has_legacy_rows=False, default_location="Manila"):
    if scope and scope.locked_at:
        return "secured"
    if not scope:
        return "in_progress" if has_legacy_rows else "not_started"
    state = scope.state if isinstance(scope.state, dict) else {}
    rows = _active_scope_rows(state)
    if state.get("mode") == "task":
        return "in_progress" if rows else "not_started"
    if state.get("mode") == "cat":
        catalogue = _catalogue()
        for _, _, row in rows:
            if any(str(row.get(key) or "").strip() for key in ("desc", "cx", "sop", "freq", "uom", "vol", "mgsc", "exc")):
                return "in_progress"
            ref = row.get("ref")
            item = catalogue[ref] if isinstance(ref, int) and not isinstance(ref, bool) and 0 <= ref < len(catalogue) else None
            if item is None:
                return "in_progress"
            if (str(row.get("task") or "").strip() != str(item[8] or "").strip()
                    or str(row.get("tpu") or "").strip() != str(item[7] or "").strip()
                    or str(row.get("loc") or "").strip() != str(default_location or "").strip()):
                return "in_progress"
    return "not_started"


def _sync_rows(project, state, setup, owner):
    existing = list(OpportunityAssessment.objects.filter(migration_request_id=project.migration_request_id))
    by_key = {(item.scope_details.get("method"), item.scope_details.get("row_id")): item for item in existing if item.scope_details}
    by_id = {item.pk: item for item in existing}
    keep = []
    updates = []
    creates = []
    mode = state.get("mode")
    if mode == "cat" and isinstance(state.get("catGroups"), list):
        active_rows = [row for group in state["catGroups"] for row in (group.get("rows") or [])]
    else:
        active_rows = (state.get(mode) or []) if mode else []
    for row in active_rows:
        item = by_key.get((mode, row["id"])) or by_id.get(row.get("legacy_id"))
        if item is None:
            item = OpportunityAssessment(migration_request_id=project.migration_request_id)
        for key, field in FIELD_MAP.items():
            setattr(item, field, row.get(key, ""))
        for field in LEGACY_FIELDS:
            if field in row.get("legacy_fields", {}):
                setattr(item, field, row["legacy_fields"][field])
        item.owner = owner[:OpportunityAssessment._meta.get_field("owner").max_length]
        item.area = setup["default_area"]
        item.gsc_site = row.get("loc", "")
        item.fte_calculation = row.get("fte", "")
        item.task_found_in_service_catalog = "Y" if row.get("ref") is not None else "N"
        item.scope_details = {**row, "method": mode, "row_id": row["id"]}
        item.updated_at = timezone.now()
        if item.pk:
            keep.append(item.pk)
            updates.append(item)
        else:
            creates.append(item)
    OpportunityAssessment.objects.filter(migration_request_id=project.migration_request_id).exclude(pk__in=keep).delete()
    if updates:
        OpportunityAssessment.objects.bulk_update(updates, [*FIELD_MAP.values(), *LEGACY_FIELDS, "owner", "area", "gsc_site", "fte_calculation", "task_found_in_service_catalog", "scope_details", "updated_at"], batch_size=50)
    if creates:
        OpportunityAssessment.objects.bulk_create(creates, batch_size=50)


@api_view(["GET", "POST"])
def opportunity_task_scope(request, project_id):
    project = _get_project(project_id)
    if project is None:
        return Response({"error": "Project not found."}, status=404)
    email = normalize_email(get_request_email(request))
    if not email:
        return Response({"error": "Sign in required. Missing SSO email."}, status=401)
    super_admin = is_super_admin(email)
    registration_for_access = StakeholderRegistration.objects.filter(project=project).first()
    migration_managers = set(_migration_manager_emails(project, registration_for_access))
    if normalize_email(project.requestor) != email and not super_admin and email not in migration_managers:
        return Response({"error": "Only the original requestor, assigned Migration Manager, or a Super Admin can open this assessment."}, status=403)
    setup = _build_setup_context(project)
    if request.method == "POST":
        if request.data.get("migration_request_id") != project.migration_request_id:
            return Response({"error": "migration_request_id does not match this project."}, status=400)
        action = str(request.data.get("action") or "save").strip().lower()
        if action not in {"save", "lock", "unlock"}:
            return Response({"error": "Unsupported opportunity assessment action."}, status=400)
        if action == "save" and normalize_email(project.requestor) != email and not super_admin:
            return Response({"error": "Only the original requestor or a Super Admin can save a draft."}, status=403)
        if action == "lock" and not (super_admin or email in migration_managers):
            return Response({"error": "Only an assigned Migration Manager or a Platform Super Admin can complete this assessment."}, status=403)
        with transaction.atomic():
            MigrationIntakeSubmission.objects.select_for_update().get(pk=project.pk)
            if blocked := require_write(request, project, "opportunity-assessment", email):
                return blocked
            registration = StakeholderRegistration.objects.filter(project=project).first()
            super_admin = is_super_admin(email)
            managers = _saved_migration_managers(registration)
            migration_managers = {person["email"] for person in managers}
            can_manage_lock = super_admin or email in migration_managers
            if action in {"lock", "unlock"} and not can_manage_lock:
                return Response({"error": "Only an assigned Migration Manager or a Platform Super Admin can complete or unlock this assessment."}, status=403)
            scope = OpportunityAssessmentScope.objects.filter(project=project).first() or OpportunityAssessmentScope(project=project)
            if request.data.get("revision") != scope.revision:
                return Response({"error": "This assessment was changed by another user. Reload before saving."}, status=409)
            if action == "unlock":
                if not scope.locked_at:
                    return Response({"error": "Opportunity Assessment is already unlocked."}, status=409)
                reason = str(request.data.get("reason") or "").strip()
                if not reason:
                    return Response({"error": "An unlock reason is required."}, status=400)
                if len(reason) > 2000:
                    return Response({"error": "The unlock reason must be 2000 characters or fewer."}, status=400)
                unlock_history = list(scope.unlock_history or [])
                unlock_history.append({
                    "reason": reason,
                    "unlockedAt": timezone.now().isoformat(),
                    "by": email,
                })
                scope.locked_at = None
                scope.locked_by = ""
                scope.unlock_history = unlock_history
                scope.revision += 1
                scope.updated_by = email
                scope.save(update_fields=["locked_at", "locked_by", "unlock_history", "revision", "updated_by", "updated_at"])
                state = scope.state if isinstance(scope.state, dict) else _initial_state(project)
            else:
                if scope.locked_at:
                    return Response({"error": "Opportunity Assessment is locked. Unlock it before editing."}, status=409)
                try:
                    if action == "lock" and not (super_admin or normalize_email(project.requestor) == email):
                        state = scope.state if scope.pk else _initial_state(project)
                    else:
                        state = _validate_state(request.data.get("state"), project)
                except (ValueError, TypeError) as error:
                    return Response({"error": str(error)}, status=400)
                if action == "lock":
                    blockers = _lock_blockers(state)
                    if blockers:
                        return Response({"error": "Complete the missing information before locking.", "blockers": blockers}, status=400)
                _sync_rows(project, state, setup, ", ".join(person["name"] for person in managers))
                scope.state = state
                scope.revision += 1
                scope.updated_by = email
                if action == "lock":
                    scope.locked_at = timezone.now()
                    scope.locked_by = email
                scope.save()
    else:
        scope = OpportunityAssessmentScope.objects.filter(project=project).first()
        state = scope.state if scope else _initial_state(project)
    registration = StakeholderRegistration.objects.filter(project=project).only(
        "team_members", "assignments"
    ).first()
    fpo_approvers = _assigned_role_emails(registration, "fpo")
    super_admin = is_super_admin(email)
    managers = _saved_migration_managers(registration)
    migration_managers = [person["email"] for person in managers]
    can_manage_lock = super_admin or email in migration_managers
    locked = bool(scope and scope.locked_at)
    permissions = {
        "edit": not locked and (normalize_email(project.requestor) == email or super_admin),
        "lock": not locked and can_manage_lock,
        "unlock": locked and can_manage_lock,
        "migrationManager": email in migration_managers,
        "superAdmin": super_admin,
    }
    return Response({
        "migration_request_id": project.migration_request_id,
        "state": state, "revision": scope.revision if scope else 0,
        "blockers": _lock_blockers(state) if scope and not locked else [],
        "lockedAt": scope.locked_at.isoformat() if locked else "",
        "lockedBy": scope.locked_by if scope else "",
        "unlockHistory": (scope.unlock_history or []) if scope else [],
        "permissions": permissions,
        "migrationManagerEmails": migration_managers,
        "fpo_approver_email": fpo_approvers[0] if len(fpo_approvers) == 1 else "",
        "catalogue_requests": catalogue_request_reminders(project),
        "catalogue_additions": _catalogue_additions(),
        "intake": {"region": project.region, "area": ", ".join(project.areas or []),
                   "product": ", ".join(project.products or []), "products": project.products or [],
                   "catalogue_products": [re.sub(r"^General\s+", "", product, flags=re.IGNORECASE).strip() for product in (project.products or [])],
                   "owner": ", ".join(person["name"] for person in managers), "countries": project.countries or [],
                   "catalogue_countries": _catalogue_countries(project)},
        "locations": list(dict.fromkeys([*setup["location_options"], "Manila", "Pune", "Mumbai", "Chengdu", "Ho Chi Minh City"])),
        "default_location": setup["location_options"][0] if setup["location_options"] else "Manila",
    })