import hashlib
import json
from datetime import date

from django.db.models import Q

from api.models import MigrationTeam, ScopeStatement, StakeholderRegistration
from api.permissions.attributes_access import build_access_snapshot, normalize_email
from api.services.intake_options import get_intake_options

SYSTEM_CATALOGUE = [
    {"id": "salesforce", "label": "Salesforce"},
    {"id": "sap", "label": "SAP ECC (FI-AR)"},
    {"id": "servicenow", "label": "ServiceNow"},
    {"id": "sharepoint", "label": "SharePoint"},
    {"id": "booking", "label": "Local booking tool"},
    {"id": "other", "label": "Other system (specify access / licence type)"},
]
IT_ITEMS = [
    {"id": "laptop", "label": "Laptops (standard build)"},
    {"id": "headset", "label": "Headsets"},
    {"id": "monitor", "label": "Second monitors"},
    {"id": "vpn", "label": "VPN & network access"},
    {"id": "mfa", "label": "MFA token / authenticator"},
]
BARRIER_TYPES = ["Licensing", "Permissions", "Hardware", "Network", "Security", "Other"]
HIRING_TYPES = ["Efficiency", "Backfill", "External", "IJP", "Intern", "Temporary"]
HR_HIRING_TYPES = {"External", "IJP", "Intern", "Temporary"}
TEMPORARY_RESTRICTED_SITES = {"Mumbai", "Chennai", "Pune"}


def hiring_types_for_site(site):
    if str(site).strip() in TEMPORARY_RESTRICTED_SITES:
        return [value for value in HIRING_TYPES if value != "Temporary"]
    return list(HIRING_TYPES)
HIRING_STATUSES = ["Pending", "In Progress", "At Risk", "Onboarded"]
JOB_LEVELS = ["JL1", "JL2", "JL3", "JL4"]
EXECUTION_FIELDS = ["cohort", "site", "hiringType", "language", "pidCreationDate", "gscPid", "deletedPid", "jobLevel"]
AREA_FIELDS = ["region", "area", "country", "areaPid", "areaApmmId", "releaseDate"]
HR_FIELDS = ["requisitionId", "hiringStatus", "remarks", "actualDoj", "apmmId"]
RESOURCE_FIELD_LABELS = {
    "cohort": "Cohort", "site": "GSC Site", "hiringType": "Hiring Type", "language": "Language",
    "pidCreationDate": "PID Creation Date", "gscPid": "GSC PID", "deletedPid": "Deleted PID for Efficiency",
    "requisitionId": "Requisition ID", "jobLevel": "JL", "hiringStatus": "Hiring Status",
    "remarks": "Remarks", "plannedDoj": "Planned DOJ", "actualDoj": "Actual DOJ", "apmmId": "APMM ID",
    "region": "Region", "area": "Area", "country": "Country", "areaPid": "Area PID",
    "areaApmmId": "Area APMM ID", "releaseDate": "Release Date",
}


def resource_audit_changes(old, new):
    old = old if isinstance(old, dict) else {}
    new = new if isinstance(new, dict) else {}
    changes = []
    if old.get("status") != new.get("status") and (old.get("status") or new.get("status")):
        changes.append({
            "type": "status", "label": "Resources status",
            "from": old.get("status", ""), "to": new.get("status", ""),
        })

    old_rows = {row["id"]: row for row in old.get("rows", []) if isinstance(row, dict) and row.get("id")}
    new_rows = {row["id"]: row for row in new.get("rows", []) if isinstance(row, dict) and row.get("id")}
    for row_id in dict.fromkeys([*old_rows, *new_rows]):
        old_row = old_rows.get(row_id)
        new_row = new_rows.get(row_id)
        row = new_row or old_row
        position = row.get("gscPid") or row_id
        if old_row is None:
            changes.append({"type": "position_added", "positionId": row_id, "position": position})
            continue
        if new_row is None:
            changes.append({"type": "position_removed", "positionId": row_id, "position": position})
            continue
        for field, label in RESOURCE_FIELD_LABELS.items():
            before = old_row.get(field, "")
            after = new_row.get(field, "")
            if before != after:
                changes.append({
                    "type": "field_updated", "positionId": row_id, "position": position,
                    "field": label, "from": before, "to": after,
                })
    return changes


def resource_sites(project):
    selected = (
        project.custom_location_strategies
        if project.location_strategy_custom
        else project.default_location_strategies
    )
    from api.views.gsc_site_requests import approved_project_gsc_sites

    return list(dict.fromkeys(
        site.strip()
        for site in [*(selected or []), *approved_project_gsc_sites(project)]
        if isinstance(site, str) and site.strip()
    ))


def migration_manager_emails(project, registration=None):
    if registration is None:
        registration = StakeholderRegistration.objects.filter(project=project).first()
    assignment = (registration.assignments or {}).get("migration_manager") if registration else None
    assigned_ids = None
    if isinstance(assignment, dict):
        person_ids = assignment.get("personIds", [])
        assigned_ids = {str(person_id) for person_id in person_ids} if isinstance(person_ids, list) else set()

    emails = []
    for manager in MigrationTeam.objects.filter(role="Manager").order_by("id"):
        if assigned_ids is not None and f"migration-team-{manager.id}" not in assigned_ids:
            continue
        email = normalize_email(manager.email)
        if email and email not in emails:
            emails.append(email)
    return emails


def project_permissions(project, email, key):
    access = build_access_snapshot(email)
    admin = bool(access["tables"].get(key))
    registration = StakeholderRegistration.objects.filter(project=project).first()
    members = registration.team_members if registration else []
    own_ids = {person["id"] for person in members if normalize_email(person.get("email")) == email}
    roles = {
        code for code, assignment in (registration.assignments if registration else {}).items()
        if assignment.get("lockedAt") and own_ids.intersection(assignment.get("personIds", []))
    }
    # Unlocking a confirmed Resources / Access & Enablement record is limited to these two roles.
    can_reopen = key in {"resources", "access_enablement"} and (
        bool(access.get("is_super_admin")) or email in migration_manager_emails(project, registration)
    )
    lead = admin or email == normalize_email(project.requestor) or "wpm_focals" in roles
    return {
        "view": admin or lead or bool(own_ids) or can_reopen,
        "edit": lead,
        "area": lead or "area_poc" in roles,
        "it": admin or bool(roles.intersection({"gsc_leaders", "gsc_head_1"})),
        "reopen": can_reopen,
    }


def visible_resource_projects(projects, email):
    if build_access_snapshot(email)["tables"]["resources"]:
        return projects
    member_projects = [
        registration.project_id
        for registration in StakeholderRegistration.objects.only("project_id", "team_members")
        if any(normalize_email(person.get("email")) == email for person in registration.team_members)
    ]
    return projects.filter(Q(requestor__iexact=email) | Q(pk__in=member_projects))


def scope_source(project):
    from api.services.scope_status import locked_migratable_fte

    try:
        scope = project.scope_statement
    except ScopeStatement.DoesNotExist:
        scope = None
    lines = list(scope.lines.all()) if scope else []
    migratable_fte_by_level = {
        level: next((int(line.migratable_fte) if line.migratable_fte is not None else None
                     for line in lines if line.job_level == level), None)
        for level in JOB_LEVELS
    }
    migratable_fte = locked_migratable_fte(scope, lines)
    ready = bool(scope and not scope.review_required and migratable_fte is not None)
    basis = {
        "status": scope.status if scope else "missing",
        "reviewRequired": scope.review_required if scope else False,
        "population": migratable_fte if ready else None,
        "migratableFteByLevel": migratable_fte_by_level,
    }
    # The revision is exposed (BIA fingerprints it) but excluded from the version, so
    # unlocking and re-completing Scope with unchanged FTE does not invalidate dependants.
    return {**basis, "scopeRevision": scope.revision if scope else 0, "ready": ready, "version": _scope_hash(basis)}


def _scope_hash(basis):
    return hashlib.sha256(json.dumps(basis, sort_keys=True).encode()).hexdigest()


def scope_version_matches(stored, source):
    if not stored:
        return False
    if stored == source["version"]:
        return True
    # Versions stored before the revision was dropped also hashed scopeRevision; accept
    # them when every other Scope input is unchanged.
    basis = {key: source[key] for key in ("status", "reviewRequired", "population", "migratableFteByLevel")}
    return any(
        _scope_hash({**basis, "scopeRevision": revision}) == stored
        for revision in range(source["scopeRevision"] + 1)
    )


def text(value, label, limit=500, required=False):
    if not isinstance(value, str) or len(value) > limit or (required and not value.strip()):
        raise ValueError(f"{label} must be {'non-empty ' if required else ''}text of at most {limit} characters.")
    return value.strip()


def integer(value, label):
    if type(value) is not int or not 0 <= value <= 100000:
        raise ValueError(f"{label} must be a whole number between 0 and 100000.")
    return value


def date_value(value, label, required=False):
    value = text(value, label, 10, required)
    if value:
        try:
            if date.fromisoformat(value).isoformat() != value:
                raise ValueError
        except ValueError:
            raise ValueError(f"{label} must be a valid YYYY-MM-DD date.")
    return value


def rows_list(value, label, limit=1000):
    if not isinstance(value, list) or len(value) > limit or any(not isinstance(row, dict) for row in value):
        raise ValueError(f"{label} must be a list of at most {limit} records.")
    ids = [row.get("id") for row in value]
    if any(not isinstance(key, str) or not key or len(key) > 80 for key in ids) or len(set(ids)) != len(ids):
        raise ValueError(f"{label} must have unique non-empty IDs.")
    return value


def resource_ready(rows, source):
    return bool(source["ready"] and len(rows) == source["population"] and all(
        row.get("site") and row.get("language") and row.get("gscPid") and row.get("pidCreationDate")
        and row.get("areaLockedAt") and row.get("actualDoj") and row.get("apmmId")
        and not (row.get("hiringType") == "Temporary" and row.get("site") in TEMPORARY_RESTRICTED_SITES)
        and (row.get("hiringType") == "Efficiency" and row.get("deletedPid")
             or row.get("hiringType") == "Backfill"
             or row.get("hiringType") in HR_HIRING_TYPES and row.get("hiringStatus") == "Onboarded" and row.get("requisitionId"))
        for row in rows
    ))


def access_summary(systems, barriers, items, confirmation, source):
    secured = sum(line["isSecured"] for line in systems)
    complete = sum(item["qtyConfirmed"] == source["population"] for item in items) if source["ready"] else 0
    all_secured = bool(systems) and secured == len(systems)
    it_confirmed = bool(confirmation.get("at") and scope_version_matches(confirmation.get("sourceVersion"), source) and complete == len(IT_ITEMS))
    return {
        "secured": secured, "systems": len(systems), "allAccessSecured": all_secured,
        "openBarriers": sum(barrier["status"] == "open" for barrier in barriers),
        "overdueBarriers": sum(barrier["status"] == "open" and barrier["targetDate"] < date.today().isoformat() for barrier in barriers),
        "itComplete": complete, "itConfirmed": it_confirmed,
        "ready": source["ready"] and all_secured and it_confirmed,
    }
