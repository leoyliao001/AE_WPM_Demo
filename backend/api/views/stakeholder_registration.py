from __future__ import annotations

import copy
import re
from uuid import uuid4

from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from api.models import MigrationIntakeSubmission, MigrationTeam, StakeholderRegistration, UserNameList
from api.permissions.attributes_access import (
    can_access_table,
    get_request_email,
    is_super_admin,
    normalize_email,
    require_attributes_access,
)
from api.services.people_directory import search_people
from api.services.project_page_edit_lease import check_external_write, require_write
from api.services.migration_dashboard import serialize_assigned_managers, serialize_assigned_wpm_focals

STAKEHOLDER_GROUPS = [
    {
        "id": "leadership",
        "label": "Leadership",
        "roles": [
            {"code": "project_sponsor", "label": "Project Sponsor", "required": True, "multiple": False, "description": "Accountable executive sponsor for the migration."},
            {"code": "elt", "label": "ELT", "required": True, "multiple": False, "description": "Executive leadership team member accountable for the function."},
            {"code": "area_functional_leader", "label": "Area Functional Leader", "required": True, "multiple": False, "description": "Functional leader for the sending area."},
            {"code": "gpl", "label": "GPL", "required": True, "multiple": False, "description": "Global process lead for the in-scope activity."},
        ],
    },
    {
        "id": "area",
        "label": "Area",
        "roles": [
            {"code": "area_poc", "label": "Area POC (Migration Owner)", "required": True, "multiple": False, "description": "Area point of contact and migration owner."},
            {"code": "area_sme", "label": "Area SME", "required": True, "multiple": True, "description": "Area subject-matter experts supporting scope and knowledge transfer."},
            {"code": "fpo", "label": "FPO", "required": True, "multiple": False, "description": "Process owner for the in-scope activity."},
        ],
    },
    {
        "id": "gsc",
        "label": "GSC",
        "roles": [
            {"code": "gsc_leaders", "label": "GSC Leaders", "required": True, "multiple": True, "description": "Receiving-site leaders responsible for the transition."},
            {"code": "gsc_head_1", "label": "GSC Head-1", "required": True, "multiple": False, "description": "GSC site head for the receiving location."},
            {"code": "gsc_sme", "label": "GSC SME", "required": True, "multiple": True, "description": "Receiving-site subject-matter experts."},
            {"code": "gsc_fbp", "label": "GSC FBP", "required": True, "multiple": False, "description": "GSC finance business partner."},
            {"code": "gsc_bpm", "label": "GSC BPM", "required": True, "multiple": False, "description": "GSC business process manager."},
        ],
    },
    {
        "id": "project_team",
        "label": "Project Team",
        "roles": [
            {"code": "migration_manager", "label": "Migration Manager", "required": False, "multiple": True, "source": "migration_team", "description": "Defaulted from Migration Team records with Role=Manager; you can adjust the assignment for this project."},
            {"code": "wpm_focals", "label": "WPM Focals", "required": True, "multiple": True, "source": "migration_team", "description": "Defaulted from Migration Team records with Role=Wpm_Focal; WPM focal points assigned to this migration."},
            {"code": "business_resilience", "label": "Business Resilience", "required": False, "multiple": True, "description": "Business Resilience reviewers for the BCP questionnaire. Lock this assignment before joint review."},
            {"code": "msp_focals", "label": "MSP Focals", "required": True, "multiple": True, "description": "At least one MSP must be listed, with one manually selected project-team focal for each MSP."},
        ],
    },
]
ROLE_DEFINITIONS = {
    role["code"]: role
    for group in STAKEHOLDER_GROUPS
    for role in group["roles"]
}
ASSIGNMENT_RULES = {
    "project_sponsor": {
        "assignerRoleCodes": ["area_poc", "wpm_focals"],
        "assignmentRule": "Area POC or WPM Focal",
    },
    "area_sme": {
        "assignerRoleCodes": ["area_poc"],
        "assignmentRule": "Area POC",
    },
    "gsc_sme": {
        "assignerRoleCodes": ["gsc_head_1"],
        "assignmentRule": "GSC Head-1",
    },
}
for _role_code, _rule in ASSIGNMENT_RULES.items():
    ROLE_DEFINITIONS[_role_code].update(_rule)
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$|^[^@\s]+@localhost$", re.I)


def _empty_assignment(role_code):
    assignment = {
        "lockedAt": "",
        "lockedBy": "",
        "notes": "",
        "notApplicable": False,
    }
    if role_code == "msp_focals":
        assignment["mspRows"] = []
    else:
        assignment["personIds"] = []
    return assignment


def _migration_team_people(role=None):
    source_rows = list(MigrationTeam.objects.order_by("id"))
    people = []
    seen_emails = set()
    for row in source_rows:
        email = normalize_email(row.email)
        if not email or email in seen_emails or row.role not in ({"Manager", "Member"} if role is None else {role}):
            continue
        seen_emails.add(email)
        people.append({
            "id": f"migration-team-{row.id}",
            "email": email,
            "fullName": email,
            "title": "",
            "organization": "",
            "location": "",
        })

    if not people:
        return people

    query = Q()
    for person in people:
        query |= Q(mail__iexact=person["email"])
    names_by_email = {
        normalize_email(person["mail"]): person["display_name"]
        for person in UserNameList.objects.filter(query).values("mail", "display_name")
    }
    for person in people:
        person["fullName"] = names_by_email.get(person["email"]) or person["email"]
    return people


def _merge_default_team_members(raw_members, default_members):
    if not isinstance(raw_members, list):
        return raw_members
    members = copy.deepcopy(raw_members)
    existing_emails = {
        normalize_email(person.get("email"))
        for person in members
        if isinstance(person, dict)
    }
    for person in default_members:
        email = normalize_email(person.get("email"))
        if email and email not in existing_emails:
            members.append(copy.deepcopy(person))
            existing_emails.add(email)
    return members


def _get_project(project_id):
    try:
        return MigrationIntakeSubmission.objects.get(pk=project_id)
    except MigrationIntakeSubmission.DoesNotExist:
        return None


def _authorize(request, project):
    email = normalize_email(get_request_email(request))
    if not email:
        return None, Response(
            {"error": "Sign in required. Missing SSO email."},
            status=status.HTTP_401_UNAUTHORIZED,
        )
    return email, None


def _registration_permissions(registration, email):
    admin = is_super_admin(email)
    all_roles = admin or email in _assigned_role_emails(registration, "migration_manager")
    return {
        "edit": all_roles or email in _assigned_role_emails(registration, "wpm_focals"),
        "assignAllRoles": all_roles,
        "isSuperAdmin": admin,
    }


def _can_edit_registration(registration, email):
    return _registration_permissions(registration, email)["edit"]

def _can_assign_role(registration, email, role_code):
    if role_code == "migration_manager":
        return is_super_admin(email) or email in _assigned_role_emails(registration, "wpm_focals")
    rule = ASSIGNMENT_RULES.get(role_code)
    if rule is None:
        return True
    if registration is None:
        return False

    team_members_by_id = {
        person["id"]: normalize_email(person.get("email"))
        for person in (registration.team_members or [])
    }
    assignments = registration.assignments or {}
    for assigner_role_code in rule["assignerRoleCodes"]:
        assigner = assignments.get(assigner_role_code, {})
        if not assigner.get("lockedAt"):
            continue
        if any(
            team_members_by_id.get(person_id) == email
            for person_id in assigner.get("personIds", [])
        ):
            return True
    return False


def _serialize(project, registration, email):
    permissions = _registration_permissions(registration, email)
    assignments = copy.deepcopy(registration.assignments or {}) if registration else {}
    manager_options = _migration_team_people("Manager")
    wpm_focal_options = _migration_team_people("Wpm_Focal")
    member_defaults = _migration_team_people()
    if registration:
        team_members = copy.deepcopy(registration.team_members or [])
        team_members = _merge_default_team_members(team_members, wpm_focal_options)
        if not registration.migration_team_defaults_applied:
            team_members = _merge_default_team_members(team_members, member_defaults)
    else:
        team_members = _merge_default_team_members(member_defaults, wpm_focal_options)

    for role_code in ROLE_DEFINITIONS:
        if role_code == "migration_manager" and role_code not in assignments:
            assignment = _empty_assignment(role_code)
            assignment["personIds"] = [person["id"] for person in manager_options]
            assignments[role_code] = assignment
        elif role_code == "wpm_focals":
            assignment = assignments.setdefault(role_code, _empty_assignment(role_code))
            if not assignment.get("personIds") and not assignment.get("lockedAt") and not assignment.get("notApplicable"):
                assignment["personIds"] = [person["id"] for person in wpm_focal_options]
        else:
            assignments.setdefault(role_code, _empty_assignment(role_code))
    return {
        "projectId": project.id,
        "migrationRequestId": project.migration_request_id,
        "projectName": project.project_name,
        "requestor": project.requestor,
        "saved": bool(registration),
        "revision": registration.revision if registration else 0,
        "pageLockedAt": registration.page_locked_at.isoformat() if registration and registration.page_locked_at else "",
        "pageLockedBy": registration.page_locked_by if registration else "",
        "status": stakeholder_status(registration),
        "permissions": {"edit": permissions["edit"], "assignAllRoles": permissions["assignAllRoles"]},
        "updatedAt": registration.updated_at.isoformat() if registration else "",
        "updatedBy": registration.updated_by if registration else "",
        "groups": STAKEHOLDER_GROUPS,
        "assignmentPermissions": {
            role_code: permissions["assignAllRoles"] or (permissions["edit"] and _can_assign_role(registration, email, role_code))
            for role_code in ROLE_DEFINITIONS
        },
        "teamMembers": team_members,
        "migrationManagerOptions": manager_options,
        "wpmFocalOptions": wpm_focal_options,
        "migrationTeamMemberCount": len(member_defaults),
        "migrationTeamDefaultsPending": not registration or not registration.migration_team_defaults_applied,
        "isSuperAdmin": permissions["isSuperAdmin"],
        "assignments": assignments,
        "auditLog": registration.audit_log if registration else [],
    }


def _saved_migration_managers(registration):
    # Missing assignments otherwise resolve to the entire manager directory.
    if not registration or "migration_manager" not in (registration.assignments or {}):
        return []
    return serialize_assigned_managers(registration, _migration_team_people("Manager"))


def _assigned_role_emails(registration, role_code):
    if registration is None:
        return []
    assignment = (registration.assignments or {}).get(role_code, {})
    person_ids = assignment.get("personIds", []) if isinstance(assignment, dict) else []
    if not isinstance(person_ids, list) or not person_ids:
        return []
    if role_code == "migration_manager":
        return [person["email"] for person in _saved_migration_managers(registration)]
    members_by_id = {
        str(person.get("id") or ""): normalize_email(person.get("email"))
        for person in (registration.team_members or [])
        if isinstance(person, dict)
    }
    emails = []
    for person_id in person_ids:
        email = members_by_id.get(str(person_id), "")
        if email and email not in emails:
            emails.append(email)
    return emails


def _normalize_team_members(raw_members):
    if not isinstance(raw_members, list):
        raise ValueError("Project Team members must be a list.")
    if len(raw_members) > 100:
        raise ValueError("A project can have at most 100 Project Team members.")

    members = []
    seen_emails = set()
    seen_ids = set()
    for index, item in enumerate(raw_members):
        if not isinstance(item, dict):
            raise ValueError(f"Project Team member {index + 1} must be an object.")
        full_name = str(item.get("fullName") or "").strip()
        email = normalize_email(item.get("email"))
        if not full_name:
            raise ValueError(f"Project Team member {index + 1}: name is required.")
        if not email or not EMAIL_RE.match(email):
            raise ValueError(f"Project Team member {index + 1}: enter a valid email.")
        if email in seen_emails:
            raise ValueError(f"{email} is already in the Project Team.")
        member_id = str(item.get("id") or uuid4().hex)
        if member_id in seen_ids:
            raise ValueError("Project Team member IDs must be unique.")
        seen_ids.add(member_id)
        seen_emails.add(email)
        members.append({
            "id": member_id,
            "fullName": full_name[:120],
            "email": email[:254],
            "title": str(item.get("title") or "").strip()[:120],
            "organization": str(item.get("organization") or "").strip()[:120],
            "location": str(item.get("location") or "").strip()[:120],
        })
    return members


def _normalize_person_ids(raw_ids, valid_ids, role):
    if not isinstance(raw_ids, list):
        raise ValueError(f"{role['label']}: assigned people must be a list.")
    person_ids = list(dict.fromkeys(str(value) for value in raw_ids))
    if any(value not in valid_ids for value in person_ids):
        raise ValueError(f"{role['label']}: people must come from this project's Project Team.")
    if not role["multiple"] and len(person_ids) > 1:
        raise ValueError(f"{role['label']} accepts one person.")
    return person_ids


def _normalize_assignments(raw_assignments, team_members, manager_ids, wpm_focal_ids, super_admin, actor_email="", existing_manager_ids=(), existing_wpm_focal_ids=(), *, only_role=None):
    if not isinstance(raw_assignments, dict):
        raise ValueError("Role assignments must be an object.")
    valid_ids = {person["id"] for person in team_members}
    assignments = {}
    roles = ((only_role, ROLE_DEFINITIONS[only_role]),) if only_role else ROLE_DEFINITIONS.items()
    for role_code, role in roles:
        raw = raw_assignments.get(role_code, {})
        if not isinstance(raw, dict):
            raise ValueError(f"{role['label']}: assignment must be an object.")
        assignment = _empty_assignment(role_code)
        assignment["notes"] = str(raw.get("notes") or "").strip()[:1000]
        assignment["notApplicable"] = raw.get("notApplicable") is True
        if assignment["notApplicable"] and role["required"]:
            raise ValueError(f"{role['label']} is required and cannot be marked not applicable.")

        if role_code == "msp_focals":
            rows = raw.get("mspRows", [])
            if not isinstance(rows, list):
                raise ValueError("MSP Focals must be a list of MSP assignments.")
            seen_msps = set()
            for index, row in enumerate(rows):
                if not isinstance(row, dict):
                    raise ValueError(f"MSP row {index + 1} must be an object.")
                msp_name = str(row.get("mspName") or "").strip()
                if not msp_name:
                    raise ValueError(f"MSP row {index + 1}: MSP name is required.")
                if msp_name.casefold() in seen_msps:
                    raise ValueError(f"MSP '{msp_name}' is listed more than once.")
                seen_msps.add(msp_name.casefold())
                person_ids = _normalize_person_ids(row.get("personIds", []), valid_ids, role)
                if len(person_ids) > 1:
                    raise ValueError(f"{msp_name} accepts one focal person.")
                assignment["mspRows"].append({"mspName": msp_name[:120], "personIds": person_ids})
        else:
            if role_code == "migration_manager":
                assignment_ids = (
                    manager_ids | (set(existing_manager_ids) & valid_ids)
                )
            elif role_code == "wpm_focals":
                assignment_ids = wpm_focal_ids | valid_ids if super_admin else wpm_focal_ids | (set(existing_wpm_focal_ids) & valid_ids)
            else:
                assignment_ids = valid_ids
            assignment["personIds"] = _normalize_person_ids(raw.get("personIds", []), assignment_ids, role)
        assignment["lockedAt"] = str(raw.get("lockedAt") or "")
        assignment["lockedBy"] = str(raw.get("lockedBy") or "")
        assignments[role_code] = assignment
    return assignments


def _assignment_content(assignment):
    content = {
        "notApplicable": assignment.get("notApplicable", False),
        "notes": assignment.get("notes", ""),
    }
    if "mspRows" in assignment:
        content["mspRows"] = assignment.get("mspRows", [])
    else:
        content["personIds"] = assignment.get("personIds", [])
    return content


def _role_is_filled(role, assignment):
    if assignment.get("notApplicable"):
        return not role["required"]
    if role["code"] == "msp_focals":
        rows = assignment.get("mspRows", [])
        return bool(rows) and all(len(row.get("personIds", [])) == 1 for row in rows)
    return bool(assignment.get("personIds"))


def stakeholder_status(registration):
    if not registration:
        return "not_started"
    assignments = registration.assignments or {}
    required_complete = all(
        _role_is_filled(role, assignments.get(code, {}))
        and bool(assignments.get(code, {}).get("lockedAt"))
        for code, role in ROLE_DEFINITIONS.items() if role["required"]
    )
    if registration.page_locked_at and required_complete:
        return "secured"
    started = any(
        assignment.get("personIds") or assignment.get("mspRows")
        or assignment.get("notApplicable") or assignment.get("notes")
        for assignment in assignments.values() if isinstance(assignment, dict)
    )
    return "in_progress" if started or registration.page_locked_at else "not_started"


def _append_audit(registration, email, action, role_code="", details=""):
    registration.audit_log.append({
        "action": action,
        "roleCode": role_code,
        "details": details,
        "by": email,
        "at": timezone.now().isoformat(),
    })
    registration.updated_by = email
    registration.revision += 1
    registration.save()


@api_view(["GET"])
def get_stakeholder_registration(request, project_id):
    project = _get_project(project_id)
    if not project:
        return Response({"error": "Project not found."}, status=status.HTTP_404_NOT_FOUND)
    email, error = _authorize(request, project)
    if error:
        return error
    registration = StakeholderRegistration.objects.filter(project=project).first()
    return Response(_serialize(project, registration, email))


@api_view(["POST"])
def update_portfolio_managers(request, project_id):
    email = normalize_email(get_request_email(request))
    if not email:
        return Response({"error": "Sign in required. Missing SSO email."}, status=status.HTTP_401_UNAUTHORIZED)
    payload = request.data if isinstance(request.data, dict) else {}
    emails = payload.get("managerEmails")
    revision = payload.get("revision")
    if not isinstance(emails, list) or not all(isinstance(item, str) for item in emails) or type(revision) is not int:
        return Response({"error": "Manager emails and revision are required."}, status=status.HTTP_400_BAD_REQUEST)
    emails = list(dict.fromkeys(normalize_email(item) for item in emails))

    with transaction.atomic():
        project = MigrationIntakeSubmission.objects.select_for_update().filter(pk=project_id).first()
        if project is None:
            return Response({"error": "Project not found."}, status=status.HTTP_404_NOT_FOUND)
        registration = StakeholderRegistration.objects.select_for_update().filter(project=project).first()
        wpm_focal_options = _migration_team_people("Wpm_Focal")
        focal_emails = {
            person["email"]
            for person in serialize_assigned_wpm_focals(registration, wpm_focal_options)
        }
        if not (is_super_admin(email) or email in focal_emails):
            return Response({"error": "Only an assigned WPM Focal or Super Admin can change Migration Managers."}, status=status.HTTP_403_FORBIDDEN)
        if revision != (registration.revision if registration else 0):
            return Response({"error": "The stakeholder registration changed. Refresh the portfolio and try again."}, status=status.HTTP_409_CONFLICT)
        manager_options = _migration_team_people("Manager")
        options = {person["email"]: person for person in manager_options}
        before = [
            person["email"]
            for person in serialize_assigned_managers(registration, manager_options)
        ]
        defaults = _serialize(project, None, email) if registration is None else None
        members = copy.deepcopy(registration.team_members or []) if registration else copy.deepcopy(defaults["teamMembers"])
        by_email = {normalize_email(person.get("email")): person for person in members if isinstance(person, dict)}
        existing = {person["email"] for person in serialize_assigned_managers(registration, manager_options)}
        if any(address not in options and address not in existing for address in emails):
            return Response({"error": "Select Migration Managers from the Migration Team."}, status=status.HTTP_400_BAD_REQUEST)
        for address in emails:
            if address not in by_email:
                person = copy.deepcopy(options[address])
                members.append(person)
                by_email[address] = person
        try:
            members = _normalize_team_members(members)
        except ValueError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        if blocked := check_external_write(
            request, project, "stakeholder-registration", email, "portfolio_manager_update",
            can_override=is_super_admin(email),
        ):
            return blocked
        assignments = copy.deepcopy(registration.assignments or {}) if registration else copy.deepcopy(defaults["assignments"])
        assignment = assignments.setdefault("migration_manager", _empty_assignment("migration_manager"))
        assignment["personIds"] = [by_email[address]["id"] for address in emails]
        assignment["notApplicable"] = False
        if registration is None:
            registration = StakeholderRegistration.objects.create(
                project=project,
                team_members=members,
                migration_team_defaults_applied=True,
                assignments=assignments,
            )
        else:
            registration.team_members = members
            registration.assignments = assignments
        _append_audit(registration, email, "portfolio_manager_update", "migration_manager",
                      f"Migration Managers changed from {', '.join(before) or 'unassigned'} to {', '.join(emails) or 'unassigned'}; existing locks retained.")
    return Response({"revision": registration.revision})


@api_view(["GET"])
def search_stakeholder_people(request, project_id):
    project = _get_project(project_id)
    if not project:
        return Response({"error": "Project not found."}, status=status.HTTP_404_NOT_FOUND)
    email, error = _authorize(request, project)
    if error:
        return error

    registration = StakeholderRegistration.objects.filter(project=project).first()
    if not (_can_edit_registration(registration, email) or email == normalize_email(project.requestor)
            or can_access_table(email, "stakeholder_registration")):
        return Response({"error": "You do not have access to search the people directory."}, status=status.HTTP_403_FORBIDDEN)
    query = str(request.query_params.get("q") or "").strip()
    if len(query) < 2:
        return Response({"error": "Enter at least 2 characters to search."}, status=status.HTTP_400_BAD_REQUEST)

    existing_emails = {
        normalize_email(person.get("email"))
        for person in (registration.team_members if registration else [])
    }
    result = search_people(query)
    for person in result["rows"]:
        person["alreadyInTeam"] = normalize_email(person["mail"]) in existing_emails
    return Response(result)


@api_view(["POST"])
def save_stakeholder_registration(request, project_id):
    project = _get_project(project_id)
    if not project:
        return Response({"error": "Project not found."}, status=status.HTTP_404_NOT_FOUND)
    email, error = _authorize(request, project)
    if error:
        return error
    payload = request.data if isinstance(request.data, dict) else {}
    action = str(payload.get("action") or "save").strip().lower()
    if action not in {"save", "save_and_lock", "lock", "unlock", "lock_page", "unlock_page"}:
        return Response({"error": "Unsupported action."}, status=status.HTTP_400_BAD_REQUEST)
    single_role = action == "save_and_lock"
    role_code = str(payload.get("roleCode") or "")
    if single_role and (role_code not in ROLE_DEFINITIONS or not isinstance(payload.get("assignment"), dict)):
        return Response({"error": "Choose a valid role and supply its assignment."}, status=status.HTTP_400_BAD_REQUEST)

    with transaction.atomic():
        MigrationIntakeSubmission.objects.select_for_update().get(pk=project.pk)
        registration = StakeholderRegistration.objects.select_for_update().filter(project=project).first()
        permissions = _registration_permissions(registration, email)
        if not permissions["edit"]:
            return Response({"error": "Only an assigned Migration Manager, WPM Focal or Super Admin can edit this registration."}, status=status.HTTP_403_FORBIDDEN)
        changes_page_lock = action in {"lock_page", "unlock_page"} or (
            action == "unlock" and registration and registration.page_locked_at
            and ROLE_DEFINITIONS.get(str(payload.get("roleCode") or ""), {}).get("required")
        )
        if changes_page_lock and not permissions["assignAllRoles"]:
            return Response({"error": "Only an assigned Migration Manager or Super Admin can complete or unlock this page."}, status=status.HTTP_403_FORBIDDEN)
        if blocked := require_write(request, project, "stakeholder-registration", email):
            return blocked
        if single_role or "revision" in payload:
            revision = payload.get("revision")
            if type(revision) is not int or revision != (registration.revision if registration else 0):
                return Response({"error": "The stakeholder registration changed. Refresh the page and try again."}, status=status.HTTP_409_CONFLICT)
        if registration and registration.page_locked_at:
            is_required_unlock = (
                action == "unlock"
                and payload.get("roleCode") in ROLE_DEFINITIONS
                and ROLE_DEFINITIONS[payload["roleCode"]]["required"]
            )
            if action != "unlock_page" and not is_required_unlock:
                return Response({"error": "The page is locked. Unlock the page before making changes."}, status=status.HTTP_409_CONFLICT)
        if action == "save" or single_role:
            previous_assignments = (registration.assignments or {}) if registration else {}
            try:
                saved_members = registration.team_members if registration else []
                if single_role:
                    added_members = payload.get("addedTeamMembers", [])
                    if not isinstance(added_members, list):
                        raise ValueError("Added Project Team members must be a list.")
                    team_members_payload = saved_members + added_members
                    raw_assignments = {role_code: payload["assignment"]}
                else:
                    team_members_payload = payload.get("teamMembers", saved_members)
                    raw_assignments = payload.get("assignments", previous_assignments)
                if (single_role or "teamMembers" not in payload) and (
                    registration is None or not registration.migration_team_defaults_applied
                ):
                    team_members_payload = _merge_default_team_members(
                        team_members_payload,
                        _migration_team_people(),
                    )
                team_members_payload = _merge_default_team_members(
                    team_members_payload,
                    _migration_team_people("Wpm_Focal"),
                )
                team_members = _normalize_team_members(
                    team_members_payload
                )
                managers = _migration_team_people("Manager") if not single_role or role_code == "migration_manager" else []
                manager_emails = {person["email"] for person in managers}
                manager_ids = {person["id"] for person in managers} | {
                    person["id"] for person in team_members if normalize_email(person.get("email")) in manager_emails
                }
                directory_candidates = []
                if not single_role or role_code == "migration_manager":
                    selected = raw_assignments.get(role_code, {}).get("personIds", []) if single_role else None
                    directory_candidates = [
                        person for person in team_members
                        if person["id"] not in manager_ids
                        and (not single_role or (isinstance(selected, list) and person["id"] in selected))
                    ]
                if directory_candidates:
                    directory_query = Q()
                    for person in directory_candidates:
                        directory_query |= Q(mail__iexact=person["email"])
                    directory_emails = {
                        normalize_email(mail)
                        for mail in UserNameList.objects.filter(directory_query).values_list("mail", flat=True)
                    }
                    manager_ids.update(person["id"] for person in directory_candidates if person["email"] in directory_emails)
                wpm_focal_ids = {
                    person["id"] for person in _migration_team_people("Wpm_Focal")
                }
                new_assignments = _normalize_assignments(
                    raw_assignments,
                    team_members,
                    manager_ids,
                    wpm_focal_ids,
                    permissions["isSuperAdmin"],
                    email,
                    previous_assignments.get("migration_manager", {}).get("personIds", []),
                    previous_assignments.get("wpm_focals", {}).get("personIds", []),
                    only_role=role_code if single_role else None,
                )
            except ValueError as exc:
                return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

            for role_code, next_assignment in new_assignments.items():
                previous = previous_assignments.get(role_code, _empty_assignment(role_code))
                changed = _assignment_content(previous) != _assignment_content(next_assignment)
                if changed and not permissions["assignAllRoles"] and not _can_assign_role(registration, email, role_code):
                    assigners = ROLE_DEFINITIONS[role_code].get("assignmentRule", "the designated role owner")
                    return Response(
                        {"error": f"Assigning {ROLE_DEFINITIONS[role_code]['label']} requires a Migration Manager, Super Admin or locked {assigners}."},
                        status=status.HTTP_403_FORBIDDEN,
                    )
                if previous.get("lockedAt") and (single_role or changed):
                    return Response(
                        {"error": f"{ROLE_DEFINITIONS[role_code]['label']} is locked. Unlock it before editing."},
                        status=status.HTTP_409_CONFLICT,
                    )
                next_assignment["lockedAt"] = previous.get("lockedAt", "")
                next_assignment["lockedBy"] = previous.get("lockedBy", "")

            if single_role:
                assignment = new_assignments[role_code]
                if not _role_is_filled(ROLE_DEFINITIONS[role_code], assignment):
                    return Response({"error": f"Assign {ROLE_DEFINITIONS[role_code]['label']} before locking."}, status=status.HTTP_400_BAD_REQUEST)
                selected_ids = (
                    {person_id for row in assignment["mspRows"] for person_id in row["personIds"]}
                    if role_code == "msp_focals" else set(assignment["personIds"])
                )
                if any(str(member.get("id") or "") not in selected_ids for member in added_members):
                    return Response({"error": "New Project Team members must be assigned to this role."}, status=status.HTTP_400_BAD_REQUEST)
                assignment["lockedAt"] = timezone.now().isoformat()
                assignment["lockedBy"] = email
                new_assignments = {**previous_assignments, **new_assignments}

            if registration is None:
                registration = StakeholderRegistration(
                    project=project,
                    team_members=team_members,
                    migration_team_defaults_applied=True,
                    assignments=new_assignments,
                )
            else:
                registration.team_members = team_members
                registration.migration_team_defaults_applied = True
                registration.assignments = new_assignments
            if single_role:
                _append_audit(registration, email, "lock", role_code=role_code, details="Saved and locked stakeholder assignment.")
            else:
                _append_audit(registration, email, "save", details="Saved Project Team and stakeholder assignments.")
        else:
            if registration is None or not registration.assignments:
                return Response(
                    {"error": "Save the Project Team and assignments before locking."},
                    status=status.HTTP_409_CONFLICT,
                )
            assignments = copy.deepcopy(registration.assignments)
            if action == "lock_page":
                missing = [
                    role["label"] for role in ROLE_DEFINITIONS.values()
                    if (
                        not _role_is_filled(role, assignments.get(role["code"], {}))
                        or not assignments.get(role["code"], {}).get("lockedAt")
                    )
                ]
                if missing:
                    return Response(
                        {"error": f"Lock every role before completing this artefact: {', '.join(missing)}. Optional roles can be marked Not applicable before locking."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                if registration.page_locked_at:
                    return Response({"error": "The page is already locked."}, status=status.HTTP_409_CONFLICT)
                registration.page_locked_at = timezone.now()
                registration.page_locked_by = email
                role_codes = []
            elif action == "unlock_page":
                if not registration.page_locked_at:
                    return Response({"error": "The page is already unlocked."}, status=status.HTTP_409_CONFLICT)
                registration.page_locked_at = None
                registration.page_locked_by = ""
                role_codes = []
            else:
                role_code = str(payload.get("roleCode") or "")
                if role_code not in ROLE_DEFINITIONS:
                    return Response({"error": "Choose a valid role."}, status=status.HTTP_400_BAD_REQUEST)
                role_codes = [role_code]

            for role_code in role_codes:
                role = ROLE_DEFINITIONS[role_code]
                assignment = assignments.setdefault(role_code, _empty_assignment(role_code))
                if action == "lock":
                    if not _role_is_filled(role, assignment):
                        return Response({"error": f"Assign {role['label']} before locking."}, status=status.HTTP_400_BAD_REQUEST)
                    if not assignment.get("lockedAt"):
                        assignment["lockedAt"] = timezone.now().isoformat()
                        assignment["lockedBy"] = email
                else:
                    if not assignment.get("lockedAt"):
                        return Response({"error": f"{role['label']} is already unlocked."}, status=status.HTTP_409_CONFLICT)
                    assignment["lockedAt"] = ""
                    assignment["lockedBy"] = ""
                    if role["required"]:
                        registration.page_locked_at = None
                        registration.page_locked_by = ""
            registration.assignments = assignments
            registration.save(update_fields=["assignments", "page_locked_at", "page_locked_by", "updated_at"])
            _append_audit(
                registration,
                email,
                action,
                role_code=role_codes[0] if role_codes else "*",
                details=(
                    f"{action.replace('_', ' ').title()} stakeholder registration."
                    if action in {"lock_page", "unlock_page"}
                    else f"{action.title()} stakeholder assignment."
                ),
            )

    return Response(_serialize(project, registration, email))


@api_view(["GET"])
@require_attributes_access("stakeholder_registration")
def list_stakeholder_registrations(_request):
    registrations = (
        StakeholderRegistration.objects.select_related("project")
        .order_by("project__migration_request_id")
    )
    columns = [
        {"key": "migration_request_id", "label": "Migration Request ID"},
        {"key": "project_name", "label": "Project Name"},
        {"key": "requestor", "label": "Requestor"},
        {"key": "team_members", "label": "Project Team"},
        {"key": "roles_filled", "label": "Roles Filled"},
        {"key": "roles_locked", "label": "Roles Locked"},
        {"key": "revision", "label": "Revision"},
        {"key": "updated_by", "label": "Last Updated By"},
        {"key": "updated_at", "label": "Last Updated"},
    ]
    columns.extend(
        {"key": role_code, "label": ROLE_DEFINITIONS[role_code]["label"]}
        for role_code in ROLE_DEFINITIONS
    )

    rows = []
    for registration in registrations:
        members = registration.team_members or []
        by_id = {person["id"]: person for person in members}
        assignments = registration.assignments or {}
        filled_count = 0
        locked_count = 0
        row = {
            "registration_id": registration.id,
            "project_id": registration.project_id,
            "migration_request_id": registration.project.migration_request_id,
            "project_name": registration.project.project_name,
            "requestor": registration.project.requestor,
            "team_members": "; ".join(
                f"{person.get('fullName', '')} <{person.get('email', '')}>" for person in members
            ),
            "revision": registration.revision,
            "updated_by": registration.updated_by,
            "updated_at": registration.updated_at.isoformat(),
            "audit_log": registration.audit_log or [],
        }
        for role_code, role in ROLE_DEFINITIONS.items():
            assignment = assignments.get(role_code, _empty_assignment(role_code))
            is_filled = _role_is_filled(role, assignment)
            if role["required"] and is_filled:
                filled_count += 1
            if role["required"] and is_filled and assignment.get("lockedAt"):
                locked_count += 1
            if role_code == "msp_focals":
                value = "; ".join(
                    f"{item['mspName']}: {', '.join(by_id[person_id]['fullName'] for person_id in item['personIds'] if person_id in by_id) or 'To assign'}"
                    for item in assignment.get("mspRows", [])
                )
            elif assignment.get("notApplicable"):
                value = "Not applicable"
            else:
                value = ", ".join(
                    by_id[person_id]["fullName"]
                    for person_id in assignment.get("personIds", [])
                    if person_id in by_id
                )
            row[role_code] = value
        row["roles_filled"] = f"{filled_count} / {sum(role['required'] for role in ROLE_DEFINITIONS.values())}"
        row["roles_locked"] = f"{locked_count} / {sum(role['required'] for role in ROLE_DEFINITIONS.values())}"
        rows.append(row)
    return Response({"count": len(rows), "columns": columns, "rows": rows})