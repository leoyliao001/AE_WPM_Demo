"""
Approval Cycle — the live approval queue + decision endpoint that back the
Approval Cycle page (frontend/src/views/ApprovalCycle.vue).

Requests come straight from migration_intake_submission; approval progress is
persisted on approval_workflow (keyed by migration_request_id); who is allowed
to decide each stage is resolved from approval_input (function + product ->
approver email per role), except ELT / GSC Head, which come from the project's
locked Stakeholder Registration roles.
"""

from __future__ import annotations

import logging
import threading
from decimal import Decimal
from random import choices, randrange
from string import ascii_uppercase
from io import BytesIO
from zipfile import BadZipFile, ZipFile
from pathlib import Path
from email.parser import BytesHeaderParser

from django.utils import timezone
from django.http import HttpResponse
from django.utils.http import content_disposition_header
from django.db import transaction
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from api.models import (
    ApprovalWorkflow, BudgetTransferEvidence, BusinessCase, ManualEmailEvidence, MigrationIntakeSubmission,
    ScopeStatement, StakeholderRegistration,
)
from api.services.approval_summary import process_summary
from api.services.business_case import build_business_case, case_status, scope_ready, source_data
from api.services.project_artefacts import date_value, migration_manager_emails, resource_sites, text
from api.services.project_page_edit_lease import require_write
from api.services.migration_dashboard import serialize_assigned_wpm_focals, serialize_intake_attachments
from api.permissions.approval_access import (
    get_request_email,
    load_approval_input_rows,
    project_approval_rows,
    recipients_for_role,
    roles_for,
)
from api.permissions.attributes_access import is_super_admin, normalize_email
from api.services.approval_notifications import (
    send_next_stage_notification,
    send_return_notification,
)
from api.views.fpo_catalogue_requests import list_fpo_catalogue_requests
from api.views.gsc_site_requests import list_gsc_site_requests

logger = logging.getLogger(__name__)

SEQUENTIAL_ROLES = ["bpm"]
FINAL_ROLES = ["elt", "gsc_head"]
ACTIVE_ROLES = SEQUENTIAL_ROLES + FINAL_ROLES
VALID_ACTIONS = {"approved", "rejected", "returned", "delegated", "reassigned"}

ROLE_FIELD_MAP = {
    "area_head": {"status": "area_head_status", "comment": "area_head_comments", "date": "area_head_final_date", "approver": "area_head_approved_by"},
    "pmo": {"status": "pmo_status", "comment": "pmo_review_comment", "date": "pmo_review_date", "approver": "pmo_approved_by"},
    "bpm": {"status": "bpm_status", "comment": "bpm_comment", "date": "bpm_review_date", "approver": "bpm_approved_by"},
    "fbp": {"status": "fbp_status", "comment": "fbp_comment", "date": "fbp_review_date", "approver": "fbp_approved_by"},
    "wpm": {"status": "wpm_review_status", "comment": "wpm_review_comment", "date": "wpm_review_date", "approver": "wpm_approved_by"},
    "elt": {"status": "elt_status", "comment": "elt_comment", "date": "elt_date", "approver": "elt_approved_by"},
    "gsc_head": {"status": "gsc_head_status", "comment": "gsc_head_comment", "date": "gsc_head_date", "approver": "gsc_head_approved_by"},
}


class _EmptyWorkflow:
    """Stand-in for requests that have no approval_workflow row yet."""

    def __getattr__(self, _name):
        return ""


def _progress(workflow) -> dict:
    budget_status = (getattr(workflow, "bpm_budget_status", "") or "").strip().lower()
    if budget_status not in {"within", "beyond"}:
        budget_status = "pending"
    beyond_budget = budget_status == "beyond"
    seq_roles = SEQUENTIAL_ROLES
    seq_len = len(seq_roles)

    step = seq_len + 1
    for i, role in enumerate(seq_roles, start=1):
        if (getattr(workflow, ROLE_FIELD_MAP[role]["status"], "") or "") != "approved":
            step = i
            break

    # Retain the existing response keys for Business Case and the approval inbox.
    parallel = {
        role: (getattr(workflow, ROLE_FIELD_MAP[role]["status"], "") or "pending") for role in FINAL_ROLES
    }
    state = getattr(workflow, "project_approval", None) or {}
    first = state.get("first")
    manual = bool(state.get("manualApproval", {}).get("id"))
    if not first:
        # A decision from the former parallel workflow must not be requested twice.
        first = next((role for role in FINAL_ROLES if parallel[role] == "approved"), None)
    order = [first, *[role for role in FINAL_ROLES if role != first]] if first and not manual else []

    return {
        "step": step,
        "seqLen": seq_len,
        "budgetStatus": budget_status,
        "beyondBudget": beyond_budget,
        "seqRoles": seq_roles,
        "parallel": parallel,
        "finalOrder": order,
        "manual": manual,
        "completed": step > seq_len and (manual or all(value == "approved" for value in parallel.values())),
    }


def _current_role(progress: dict):
    if progress["step"] <= progress["seqLen"]:
        return progress["seqRoles"][progress["step"] - 1]
    return next((role for role in progress["finalOrder"] if progress["parallel"][role] != "approved"), None)


def _is_actionable(progress: dict, my_roles: set) -> bool:
    role = _current_role(progress)
    return role in my_roles and progress["parallel"].get(role, "pending") in {"pending", "returned"}


def _previous_role(progress: dict, role: str) -> str | None:
    seq_roles = progress["seqRoles"] + progress["finalOrder"]
    try:
        index = seq_roles.index(role)
    except ValueError:
        return None
    return seq_roles[index - 1] if index > 0 else None


def _notify_return_owner(submission, role: str, comment: str, approval_rows) -> None:
    def send():
        try:
            send_return_notification(submission, role, comment, approval_rows)
        except Exception:
            logger.exception("Failed to notify returned %s approver(s) for %s", role, submission.migration_request_id)

    threading.Thread(target=send, daemon=True).start()


def _notify_next_approvers(submission, progress: dict, approval_rows, completed_role: str) -> None:
    next_role = _current_role(progress)
    if next_role:
        next_roles = [next_role]
    else:
        next_roles = []

    for role in next_roles:
        def send(role_to_notify=role):
            try:
                send_next_stage_notification(submission, role_to_notify, approval_rows)
            except Exception:
                logger.exception(
                    "Failed to notify %s approver(s) for %s",
                    role_to_notify,
                    submission.migration_request_id,
                )

        threading.Thread(target=send, daemon=True).start()


def _join_list(values) -> list:
    return [str(v).strip() for v in values if str(v or "").strip()] if isinstance(values, list) else []


def _assigned_managers(project):
    registration = getattr(project, "stakeholder_registration", None)
    assignment = (registration.assignments or {}).get("migration_manager") if registration else None
    if not isinstance(assignment, dict) or not assignment.get("personIds") or assignment.get("notApplicable"):
        return []
    return migration_manager_emails(project, registration)


def _is_manager(project, email):
    return normalize_email(email) in _assigned_managers(project)


def _is_wpm_focal(project, email, options=None):
    from api.views.stakeholder_registration import _migration_team_people

    registration = getattr(project, "stakeholder_registration", None)
    assignment = (registration.assignments or {}).get("wpm_focals") if registration else None
    # Suggested team defaults are not a project assignment for approval routing.
    if not isinstance(assignment, dict) or not assignment.get("personIds"):
        return False
    if options is None:
        options = _migration_team_people("Wpm_Focal")
    return any(person["email"] == normalize_email(email)
               for person in serialize_assigned_wpm_focals(registration, options))


def _project_rows(project, workflow, rows):
    """Resolve project approvers; a server-provisioned test reviewer stays local to this workflow."""
    scoped = project_approval_rows(project, rows)
    state = getattr(workflow, "project_approval", None) or {}
    reviewer = state.get("testFinalReviewer")
    if not reviewer or not project.project_name.startswith("[TEST] "):
        return scoped
    for row in scoped:
        row.elt = row.gsc_head = reviewer
    return scoped


def _can_access_budget_review(email, shared_rows=None):
    if is_super_admin(email):
        return True

    shared_rows = load_approval_input_rows() if shared_rows is None else shared_rows
    for row in shared_rows:
        roles = roles_for(email, row.activity_function, [row.product], shared_rows)
        if {"bpm", "fbp"}.intersection(roles):
            return True

    submissions = MigrationIntakeSubmission.objects.select_related("stakeholder_registration")
    for project in submissions:
        approval_rows = project_approval_rows(project, shared_rows)
        roles = roles_for(email, project.function_name, project.products, approval_rows)
        if {"bpm", "fbp"}.intersection(roles):
            return True
    return False


@api_view(["GET"])
def budget_review_access(request):
    email = get_request_email(request)
    if not email:
        return Response(
            {"error": "Sign in required. Missing SSO email."}, status=status.HTTP_401_UNAUTHORIZED
        )
    if not _can_access_budget_review(email):
        return Response({"error": "Budget Review access is restricted to BPM, FBP, and Super Admin."},
                        status=status.HTTP_403_FORBIDDEN)
    return Response({"allowed": True})


def approval_lease_permissions(project, email):
    workflow = ApprovalWorkflow.objects.filter(migration_request_id=project.migration_request_id).first()
    rows = _project_rows(project, workflow, load_approval_input_rows())
    roles = roles_for(email, project.function_name, project.products, rows)
    editor = _is_manager(project, email) or "bpm" in roles or is_super_admin(email) or _is_wpm_focal(project, email)
    if editor or roles or normalize_email(project.requestor) == email:
        return True, editor
    return bool(workflow and any(
        normalize_email(getattr(workflow, fields["approver"])) == email
        for fields in ROLE_FIELD_MAP.values()
    )), False


def _scope_levels(project):
    _, scope = source_data(project)
    if not scope_ready(scope):
        return False, []
    return True, [line["jobLevel"] for line in sorted(scope["lines"], key=lambda item: item["jobLevel"])
                  for _ in range(int(line["migratableFte"]))]


def _levels(project):
    return _scope_levels(project)[1]


def _pid_sites(project):
    sites = project.custom_location_strategies if project.location_strategy_custom else project.default_location_strategies
    return list(dict.fromkeys(_join_list(sites)))


PID_SITE_CODES = {
    "bengaluru": "BLR", "bangalore": "BLR", "brazil": "BZL", "chengdu": "CGD",
    "chennai": "MAA", "chongqing": "CQG", "manila": "MNL", "mexico": "MEX",
    "mumbai": "MUM", "poland": "POL", "pune": "PNQ", "qingdao": "TAO", "vietnam": "VNM",
}


def _pid_request_number(site):
    name = site.strip().casefold().removeprefix("gsc ").strip()
    code = PID_SITE_CODES.get(name) or "".join(char for char in name.upper() if char.isalnum())
    if not code:
        raise ValueError("The destination GSC site must contain letters or digits to generate a request number.")
    letters = "".join(choices(ascii_uppercase, k=2))
    return f"REQ_{code}_{letters}{randrange(1_000):03d}_{randrange(1_000_000):06d}"


@api_view(["GET"])
def project_approval_summary(request, project_id):
    email = normalize_email(get_request_email(request))
    if not email:
        return Response({"error": "Sign in required. Missing SSO email."}, status=401)
    project = MigrationIntakeSubmission.objects.select_related("stakeholder_registration").filter(pk=project_id).first()
    if not project:
        return Response({"error": "Project not found."}, status=404)
    can_view, _ = approval_lease_permissions(project, email)
    if not can_view:
        return Response({"error": "You do not have access to this project summary."}, status=403)

    workflow = ApprovalWorkflow.objects.filter(migration_request_id=project.migration_request_id).first()
    record = BusinessCase.objects.filter(project=project).first()
    intake, scope, financials, fingerprint = build_business_case(project, record)
    case_state = case_status(record, fingerprint, _progress(workflow)) if record else None
    submitted = case_state in {"submitted", "approved"}
    snapshot = (record.saved_snapshot or {}) if submitted else {}
    if snapshot.get("sourceFingerprint") == fingerprint:
        intake = snapshot.get("intake") or intake
        scope = snapshot.get("scope") or scope
        financials = snapshot.get("financials") or financials
    managers = _assigned_managers(project)
    locked_scope = scope_ready(scope)
    from api.views.scope_statement import _opportunity_assessment_exception_summary

    try:
        exceptions = _opportunity_assessment_exception_summary(project)
    except ValueError:
        exceptions = {"byException": [], "byL2L3": []}
    statement = ScopeStatement.objects.filter(project=project).first()
    return Response({
        "caseStatus": case_state or ("legacy" if project.business_case_submission_date else "not_submitted"),
        "region": intake["region"], "areas": intake["areas"],
        "sourceCountries": intake["countries"],
        "sites": intake["custom_location_strategies"] if intake["location_strategy_custom"] else intake["default_location_strategies"],
        "businessOwner": intake["business_owner"],
        "migrationManagers": managers,
        "targetStart": intake["target_start_date"], "targetEnd": intake["target_end_date"],
        "inScope": scope["inScope"], "scopeAssumptions": scope["assumptions"],
        "migratableFte": scope["migratableFte"] if locked_scope else None,
        "levels": [{"level": line["jobLevel"], "fte": line["migratableFte"]} for line in scope["lines"]
                   if locked_scope and line["migratableFte"]],
        "migratableFte": scope.get("migratableFte") if scope.get("migratableFteConfirmed") else None,
        "metrics": financials["metrics"] if submitted else {},
        "details": {key: record.details.get(key, "") for key in ("rationale", "risks", "recommendation")} if submitted else {},
        **process_summary(project),
        "exceptionGroups": exceptions["byException"],
        "exceptionL2L3Groups": exceptions["byL2L3"],
        "ambitionFte": str(statement.ambition_fte) if statement and statement.ambition_fte is not None
        else str(project.fte_number or "0"),
        "scopeMigratableFte": str(statement.migratable_fte) if statement and statement.migratable_fte is not None else None,
    })


def pid_complete(project, workflow):
    pid = workflow.project_approval.get("pid", {})
    numbers = pid.get("numbers", [])
    return bool(numbers and all(numbers) and len(numbers) == len(pid["levels"])
                and pid["levels"] == _levels(project))


def _serialize_row(
    submission: MigrationIntakeSubmission, workflow, progress: dict, my_roles: set, approval_rows, email: str,
    *, focal_options=None
) -> dict:
    record = BusinessCase.objects.filter(project=submission).first()
    case_data = build_business_case(submission, record) if record else None
    online_status = case_status(record, case_data[3], progress) if record else None
    blocked = online_status not in {"submitted", "approved"} if record else not submission.business_case_submission_date
    manager = _is_manager(submission, email)
    state = workflow.project_approval or {}
    pid = state.get("pid", {})
    admin = is_super_admin(email)
    can_request = manager or admin
    can_update = can_request or "bpm" in my_roles
    current = _current_role(progress)
    scope_locked, levels = _scope_levels(submission)
    pid_sites = _pid_sites(submission)
    draft = state.get("pidDraft") or {}
    return {
        "request_kind": "project",
        "projectId": submission.pk,
        "transferEvidence": state.get("transferEvidence") if "bpm" in my_roles or "fbp" in my_roles or admin else None,
        "caseMetrics": case_data[2]["metrics"] if case_data and not blocked else {},
        "caseRationale": record.details.get("rationale", "") if record and not blocked else "",
        "finalOrder": progress["finalOrder"],
        "projectApproval": {
            "canRoute": manager or admin or _is_wpm_focal(submission, email, focal_options),
            "canCancelApproach": bool((manager or admin) and (progress["finalOrder"] or progress["manual"])
                                      and not (pid.get("request") or pid.get("rtm") or pid.get("numbers"))),
            "approachHistory": state.get("approachHistory", []) if manager or admin else [],
            "manualApproval": state.get("manualApproval"),
            "hasPidRequest": bool(pid.get("request") or pid.get("rtm")),
            "manager": manager, "canRequest": can_request, "canUpdate": can_update,
            "version": workflow.updated_at.isoformat() if workflow.updated_at else "",
            "sentAt": state.get("sentAt"), "sentBy": state.get("sentBy"),
            "levels": levels, "scopeLocked": scope_locked, "sites": resource_sites(submission) if levels else [],
            "pidSites": pid_sites,
            "pidDraft": draft if can_request and levels and not pid and pid_sites == [draft.get("site")]
            and draft.get("levels") == levels else None,
            "count": len(levels),
            "filled": sum(bool(number) for number in pid.get("numbers", [])),
            "pid": pid if can_update else {},
        },
        "migration_request_id": submission.migration_request_id,
        "project_name": submission.project_name,
        "migration_type": submission.migration_type,
        "migration_type_value": submission.migration_type_value,
        "requestor": submission.requestor,
        "region": submission.region,
        "areas": _join_list(submission.areas),
        "countries": _join_list(submission.countries),
        "function_name": submission.function_name,
        "products": _join_list(submission.products),
        "proposed_scope": submission.proposed_scope,
        "fte_number": submission.fte_number,
        "requested_date": submission.requested_date,
        "businessCaseSubmittedAt": (
            getattr(workflow, "business_case_submitted_date", None)
            or submission.business_case_submission_date
        ),
        "attachments": serialize_intake_attachments(submission),
        "status": submission.status,
        "step": progress["step"] + int(not progress["manual"] and (progress["completed"] or current in progress["finalOrder"][1:])),
        "totalSteps": progress["seqLen"] + (1 if progress["manual"] else len(FINAL_ROLES)),
        "budgetStatus": progress["budgetStatus"],
        "beyondBudget": progress["beyondBudget"],
        "currentRole": _current_role(progress),
        "parallel": {"elt": progress["parallel"]["elt"] or "pending", "gscHead": progress["parallel"]["gsc_head"] or "pending"},
        "completed": progress["completed"] and not blocked,
        "businessCaseStatus": online_status,
        "businessCaseBlocked": blocked,
        "submittedByMe": normalize_email(submission.requestor) == normalize_email(email),
        "approvedByMe": any(
            (getattr(workflow, ROLE_FIELD_MAP[role]["status"], "") or "") == "approved"
            and normalize_email(getattr(workflow, ROLE_FIELD_MAP[role]["approver"], "") or "")
            == normalize_email(email)
            for role in ROLE_FIELD_MAP
        ),
        "myRoles": sorted(set(my_roles).intersection(ACTIVE_ROLES)),
        "actionable": not blocked and _is_actionable(progress, my_roles),
        "responsibleApprovers": {
            role: recipients_for_role(role, submission.function_name, submission.products, approval_rows)
            for role in ACTIVE_ROLES
        },
        "decisions": {
            role: {
                "status": getattr(workflow, ROLE_FIELD_MAP[role]["status"], "") or "",
                "comment": getattr(workflow, ROLE_FIELD_MAP[role]["comment"], "") or "",
                "date": getattr(workflow, ROLE_FIELD_MAP[role]["date"], None),
                "approvedBy": getattr(workflow, ROLE_FIELD_MAP[role]["approver"], "") or "",
            }
            for role in ACTIVE_ROLES
        },
    }


def _tray_status(role, email, progress, my_roles, decisions, *, admin):
    if role not in progress["finalOrder"] or (not admin and role not in my_roles):
        return None
    if role == _current_role(progress) and progress["parallel"][role] in {"pending", "returned"}:
        return "pending"
    decision = decisions[role]
    if (decision["status"] in {"approved", "returned"}
            and (admin or normalize_email(decision["approvedBy"]) == normalize_email(email))):
        return decision["status"]
    return None


def _tray_fields(project, row, role, tray_status):
    from api.views.scope_statement import _opportunity_assessment_exception_summary

    order = row["finalOrder"]
    start = row["projectApproval"]["sentAt"] or row["decisions"]["bpm"]["date"]
    if role == order[1]:
        start = row["decisions"][order[0]]["date"] or start
    elif row["decisions"][order[1]]["status"] == "returned":
        start = row["decisions"][order[1]]["date"]
    try:
        groups = _opportunity_assessment_exception_summary(project)["byException"]
        exceptions = sum(Decimal(group["fteCalculation"]) for group in groups)
    except ValueError:
        logger.warning("Invalid exception FTE for project %s", project.pk)
        exceptions = None
    return {
        "trayStatus": tray_status, "waitingSince": start,
        "exceptionFte": exceptions, "migrationManagers": _assigned_managers(project),
    }


@api_view(["GET"])
def list_approval_queue(request):
    """Return the signed-in user's requests, or all history for Super Admins."""
    email = get_request_email(request)
    if not email:
        return Response(
            {"error": "Sign in required. Missing SSO email."}, status=status.HTTP_401_UNAUTHORIZED
        )

    scope = str(request.query_params.get("scope") or "mine").strip().lower()
    if scope not in {"mine", "all", "bpm", *FINAL_ROLES}:
        return Response({"error": "Invalid approval scope."}, status=status.HTTP_400_BAD_REQUEST)
    admin = is_super_admin(email)
    if scope == "all" and not admin:
        return Response({"error": "Super Admin access is required to view all approval history."}, status=status.HTTP_403_FORBIDDEN)
    shared_rows = load_approval_input_rows()
    if scope == "bpm" and not _can_access_budget_review(email, shared_rows):
        return Response({"error": "Budget Review access is restricted to BPM, FBP, and Super Admin."},
                        status=status.HTTP_403_FORBIDDEN)

    from api.views.stakeholder_registration import _migration_team_people

    focal_options = _migration_team_people("Wpm_Focal")
    request_id = str(request.query_params.get("migration_request_id") or "").strip()
    workflow_query = ApprovalWorkflow.objects.all()
    submissions = MigrationIntakeSubmission.objects.select_related("stakeholder_registration")
    if request_id:
        workflow_query = workflow_query.filter(migration_request_id=request_id)
        submissions = submissions.filter(migration_request_id=request_id)
    workflows = {w.migration_request_id: w for w in workflow_query}

    rows = []
    for submission in submissions.order_by("-created_at", "id"):
        workflow = workflows.get(submission.migration_request_id) or _EmptyWorkflow()
        approval_rows = _project_rows(submission, workflow, shared_rows)
        progress = _progress(workflow)
        my_roles = roles_for(email, submission.function_name, submission.products, approval_rows)
        if scope == "bpm" and not (admin or {"bpm", "fbp"}.intersection(my_roles)):
            continue
        decisions = {
            role: {
                "status": getattr(workflow, ROLE_FIELD_MAP[role]["status"], "") or "",
                "approvedBy": getattr(workflow, ROLE_FIELD_MAP[role]["approver"], "") or "",
            }
            for role in ROLE_FIELD_MAP
        }
        submitted_by_me = normalize_email(submission.requestor) == normalize_email(email)
        approved_by_me = any(
            decision["status"] == "approved"
            and normalize_email(decision["approvedBy"]) == normalize_email(email)
            for decision in decisions.values()
        )
        acted_by_me = any(
            normalize_email(decision["approvedBy"]) == normalize_email(email)
            for decision in decisions.values()
        )
        if scope == "mine" and not (submitted_by_me or set(my_roles).intersection(ACTIVE_ROLES)
                                    or acted_by_me or _is_manager(submission, email)
                                    or _is_wpm_focal(submission, email, focal_options)):
            continue

        if scope in FINAL_ROLES:
            tray_status = _tray_status(scope, email, progress, my_roles, decisions, admin=admin)
            if not tray_status:
                continue
        row = _serialize_row(submission, workflow, progress, my_roles, approval_rows, email,
                             focal_options=focal_options)
        if scope in FINAL_ROLES:
            if row["businessCaseBlocked"]:
                continue
            row.update(_tray_fields(submission, row, scope, tray_status))
        if scope == "bpm":
            from api.views.baseline_kpis import _assigned_people
            row["leaders"] = _assigned_people(getattr(submission, "stakeholder_registration", None), "gsc_leaders")
            row["sites"] = resource_sites(submission)
            row["targetStart"] = submission.target_start_date
            row["targetEnd"] = submission.target_end_date
            row["reviewFte"] = len(_levels(submission)) or None
        rows.append(row)
    if not request_id and scope in {"mine", "all"}:
        rows.extend(list_fpo_catalogue_requests(email, scope))
        rows.extend(list_gsc_site_requests(email, scope))

    return Response({"email": email, "scope": scope, "isSuperAdmin": admin, "count": len(rows), "rows": rows})


def _approval_file(upload, *, manual=False):
    if not upload or not 0 < upload.size <= 5 * 1024 * 1024:
        raise ValueError("Attach the approval evidence (maximum 5 MB).")
    content = upload.read()
    suffix = Path(upload.name).suffix.lower()
    if suffix == ".pdf" and content.startswith(b"%PDF-"):
        return content
    if suffix == ".msg" and content.startswith(bytes.fromhex("D0CF11E0A1B11AE1")):
        return content
    if suffix == ".eml" and BytesHeaderParser().parsebytes(content).get("From"):
        return content
    if manual:
        if suffix == ".jpg" and content.startswith(b"\xff\xd8\xff"):
            return content
        if suffix == ".png" and content.startswith(b"\x89PNG\r\n\x1a\n"):
            return content
        if suffix == ".docx":
            try:
                with ZipFile(BytesIO(content)) as doc:
                    if "word/document.xml" in doc.namelist():
                        return content
            except BadZipFile as exc:
                raise ValueError("Invalid Word document.") from exc
        raise ValueError("Use a valid PDF, MSG, EML, JPG, PNG or DOCX approval file.")
    raise ValueError("Use a valid .eml, .msg or .pdf transfer file.")


@api_view(["GET"])
def download_transfer(request, project_id, evidence_id, manual=False):
    email = get_request_email(request)
    if not email:
        return Response({"error": "Sign in required."}, status=401)
    project = MigrationIntakeSubmission.objects.filter(pk=project_id).first()
    if not project:
        return Response({"error": "Project not found."}, status=404)
    allowed = _is_manager(project, email) if manual else {"bpm", "fbp"}.intersection(roles_for(email, project.function_name, project.products))
    if not (is_super_admin(email) or allowed):
        return Response({"error": "Evidence access denied."}, status=403)
    model = ManualEmailEvidence if manual else BudgetTransferEvidence
    evidence = model.objects.filter(project=project, pk=evidence_id).first()
    if not evidence:
        return Response({"error": "Evidence not found."}, status=404)
    response = HttpResponse(bytes(evidence.content), content_type="application/octet-stream")
    response["Content-Disposition"] = content_disposition_header(True, evidence.filename)
    response["Cache-Control"] = "private, no-store"
    return response


def _pid_request_fields(project, data, levels, draft):
    required = not draft
    sites = _pid_sites(project)
    if len(sites) != 1:
        raise ValueError("PID creation requires exactly one destination GSC site in Migration Intake.")
    if data.get("site") != sites[0]:
        raise ValueError("The destination GSC site has changed. Reload the project before continuing.")
    details = data.get("fteDetails", [{"jobLevel": level} for level in levels])
    if not isinstance(details, list) or len(details) != len(levels) or any(
        not isinstance(row, dict) or row.get("jobLevel") != level for row, level in zip(details, levels)
    ):
        raise ValueError("Use one FTE row for each locked Scope Statement position, in job-level order.")
    organisation = {
        "subProcess": "Sub process", "activity": "Activity", "manager": "Manager",
        "nature": "Nature of business", "budgeted": "Budgeted", "confidential": "Confidentiality",
    }
    position = {
        "country": "Country", "jobRole": "Job role", "businessUnit": "Business unit",
        "l1Manager": "L1 manager name", "workerType": "Worker type", "costCenter": "Cost center",
        "company": "Company name", "postingTitle": "Job posting title", "jobProfile": "Job profile",
        "frontlinePid": "Frontline PID to be released",
    }
    return {
        "site": sites[0], "levels": levels,
        "customer": text(data.get("customer", ""), "Standard customer", 150, required=required),
        "unit": text(data.get("unit", ""), "Organisation unit", 150, required=required),
        "project": text(data.get("project", project.project_name), "Project name", 255, required=required),
        "function": text(data.get("function", project.function_name), "Function", 255, required=required),
        "products": [text(data.get("product", ""), "Product", required=required)]
        if required or "product" in data else project.products,
        "areas": [text(data.get("area", ""), "Area", required=required)]
        if required or "area" in data else project.areas,
        "migrationType": text(project.migration_type, "Project Migration Type", required=True) if required else project.migration_type,
        **{key: text(data.get(key, ""), label, 255, required=required) for key, label in organisation.items()},
        "releaseDate": date_value(data.get("releaseDate", ""), "Expected date of release", required=required),
        "comments": text(data.get("comments", ""), "Additional comments", 2000),
        "fteDetails": [
            {"jobLevel": level, **{
                key: text(row.get(key, ""), f"FTE {index}: {label}", 255, required=required)
                for key, label in position.items()
            }, "hireDate": date_value(row.get("hireDate", ""), f"FTE {index}: Earliest hire date", required=required)}
            for index, (row, level) in enumerate(zip(details, levels), 1)
        ],
    }


def _update_pid(project, state, data, email, action):
    levels = _levels(project)
    if not levels:
        raise ValueError("Confirm the final FTE and lock all job levels in Scope Statement first.")
    pid = state.get("pid")
    if pid and pid["levels"] != levels:
        raise ValueError("The approved positions changed. Review the Business Case before continuing.")
    now = timezone.now().isoformat()
    requesting = action in {"request", "request_draft"}
    values = data.get("numbers", [""] * len(levels) if requesting else None)
    if not isinstance(values, list) or len(values) != len(levels):
        raise ValueError("Provide one row for every approved position.")
    numbers = [
        text(value, f"FTE {index}: New GSC PID", 100, required=action == "request")
        for index, value in enumerate(values, 1)
    ]
    filled = [value.casefold() for value in numbers if value]
    if action != "request_draft" and len(set(filled)) != len(filled):
        raise ValueError("Use a different PID number for each position.")
    if requesting:
        if pid:
            raise ValueError("A request already exists for this project.")
        draft = action == "request_draft"
        request = {**_pid_request_fields(project, data, levels, draft), "numbers": numbers}
        if draft:
            state["pidDraft"] = {**request, "savedAt": now, "savedBy": email}
        else:
            state["pid"] = {**request, "request": _pid_request_number(request["site"]),
                            "requestedAt": now, "requestedBy": email}
            state.pop("pidDraft", None)
        return
    rtm = text(data.get("rtm", ""), "RTM request number", 100, required=not pid or not pid.get("request"))
    if not filled:
        raise ValueError("Enter at least one PID number.")
    state["pid"] = {**(pid or {}), "levels": levels, "numbers": numbers, "rtm": rtm,
                    "updatedAt": now, "updatedBy": email}
    state.pop("pidDraft", None)


@api_view(["POST"])
@transaction.atomic
def project_approval(request, project_id):
    email = normalize_email(get_request_email(request))
    if not email:
        return Response({"error": "Sign in required."}, status=401)
    data = request.data
    if not isinstance(data, dict) or data.get("action") not in ("send", "cancel_approach", "request", "request_draft", "update"):
        return Response({"error": "Select a valid approval action."}, status=400)
    project = MigrationIntakeSubmission.objects.select_for_update().filter(pk=project_id).first()
    if not project:
        return Response({"error": "Project not found."}, status=404)
    rows = load_approval_input_rows()
    roles = roles_for(email, project.function_name, project.products, rows)
    action = data["action"]
    if not (_is_manager(project, email) or is_super_admin(email) or (action == "update" and "bpm" in roles)
            or (action == "send" and _is_wpm_focal(project, email))):
        return Response({"error": "You cannot perform this action for this project."}, status=403)
    lease_error = require_write(request, project, "approvals", email)
    if lease_error is not None:
        return lease_error
    case = BusinessCase.objects.select_for_update().filter(project=project).first()
    workflow = ApprovalWorkflow.objects.select_for_update().filter(migration_request_id=project.migration_request_id).first()
    if not workflow and action == "request_draft" and data.get("version") == "":
        workflow = ApprovalWorkflow(migration_request_id=project.migration_request_id)
    elif not workflow or workflow.updated_at.isoformat() != data.get("version"):
        return Response({"error": "Approval details have changed. Reload before continuing."}, status=409)
    progress = _progress(workflow)
    valid = (case_status(case, build_business_case(project, case)[3], progress) in {"submitted", "approved"}
             if case else bool(project.business_case_submission_date))
    if action not in {"request_draft", "cancel_approach"} and (not valid or progress["step"] <= progress["seqLen"]):
        return Response({"error": "Submit the current Business Case and complete BPM Budget Review first."}, status=409)
    if action == "cancel_approach":
        state = dict(workflow.project_approval or {})
        pid = state.get("pid") or {}
        if pid.get("request") or pid.get("rtm") or pid.get("numbers"):
            return Response({"error": "An approval approach cannot be cancelled after a PID request or update."}, status=409)
        if not (progress["finalOrder"] or progress["manual"]):
            return Response({"error": "No confirmed approval approach to cancel."}, status=409)
        decisions = {}
        for role in FINAL_ROLES:
            fields = ROLE_FIELD_MAP[role]
            date = getattr(workflow, fields["date"])
            decisions[role] = {
                "status": getattr(workflow, fields["status"]) or "",
                "comment": getattr(workflow, fields["comment"]) or "",
                "by": getattr(workflow, fields["approver"]) or "",
                "at": date.isoformat() if date else None,
            }
            for key, field in fields.items():
                setattr(workflow, field, None if key == "date" else "")
        history = state.get("approachHistory", [])
        state["approachHistory"] = [*history, {
            "order": progress["finalOrder"], "manualApproval": state.get("manualApproval"),
            "sentAt": state.get("sentAt"), "sentBy": state.get("sentBy"),
            "decisions": decisions, "cancelledAt": timezone.now().isoformat(), "cancelledBy": email,
        }]
        for key in ("first", "sentAt", "sentBy", "manualApproval"):
            state.pop(key, None)
        workflow.project_approval = state
        progress = _progress(workflow)
    elif action == "send":
        first = data.get("first")
        state = workflow.project_approval or {}
        if progress["finalOrder"] or progress["manual"] or state.get("pid") or any(
            value != "pending" for value in progress["parallel"].values()
        ):
            return Response({"error": "The approval approach is already locked."}, status=409)
        if first == "manual":
            upload = request.FILES.get("evidence")
            try:
                content = _approval_file(upload, manual=True)
            except ValueError as exc:
                return Response({"error": str(exc)}, status=400)
            evidence = ManualEmailEvidence.objects.create(
                project=project, filename=upload.name, content=content, uploaded_by=email,
            )
            state["manualApproval"] = {"id": evidence.pk, "filename": evidence.filename,
                                       "by": email, "at": evidence.uploaded_at.isoformat()}
        elif first in FINAL_ROLES:
            state["first"] = first
        else:
            return Response({"error": "Choose an approval approach."}, status=400)
        workflow.project_approval = {**state, "sentAt": timezone.now().isoformat(), "sentBy": email}
        progress = _progress(workflow)
    else:
        if action != "request_draft" and not progress["completed"]:
            return Response({"error": "Complete final approval before PID creation."}, status=409)
        try:
            _update_pid(project, workflow.project_approval, data, email, action)
        except ValueError as exc:
            return Response({"error": str(exc)}, status=400)
    fields = ["project_approval", "updated_at"]
    if action == "cancel_approach":
        fields.extend(field for role in FINAL_ROLES for field in ROLE_FIELD_MAP[role].values())
    if workflow.pk:
        workflow.save(update_fields=fields)
    else:
        workflow.save()
    rows = _project_rows(project, workflow, rows)
    roles = roles_for(email, project.function_name, project.products, rows)
    return Response({"row": _serialize_row(project, workflow, progress, roles, rows, email)})


@api_view(["POST"])
@transaction.atomic
def submit_approval_decision(request):
    """Record a decision for one role/stage of one request, after checking access."""
    email = get_request_email(request)
    if not email:
        return Response(
            {"error": "Sign in required. Missing SSO email."}, status=status.HTTP_401_UNAUTHORIZED
        )

    migration_request_id = str(request.data.get("migration_request_id") or "").strip()
    role = str(request.data.get("role") or "").strip()
    action = str(request.data.get("action") or "").strip()
    comment = str(request.data.get("comment") or "").strip()
    budget_status = str(request.data.get("budget_status") or "").strip()

    if not migration_request_id or role not in ROLE_FIELD_MAP or action not in VALID_ACTIONS:
        return Response({"error": "migration_request_id, a valid role and action are required."}, status=status.HTTP_400_BAD_REQUEST)
    if role not in ACTIVE_ROLES:
        return Response({"error": "This approval stage has been retired."}, status=409)
    if action != "approved" and not comment:
        return Response({"error": "A comment is required for this action."}, status=status.HTTP_400_BAD_REQUEST)
    if role == "bpm" and action == "approved" and budget_status not in {"within", "beyond"}:
        return Response({"error": "budget_status must be 'within' or 'beyond'."}, status=status.HTTP_400_BAD_REQUEST)

    try:
        submission = MigrationIntakeSubmission.objects.select_for_update().get(migration_request_id=migration_request_id)
    except MigrationIntakeSubmission.DoesNotExist:
        return Response({"error": "Request not found."}, status=status.HTTP_404_NOT_FOUND)

    record = BusinessCase.objects.select_for_update().filter(project=submission).first()
    if not record and not submission.business_case_submission_date:
        return Response({"error": "Submit the Business Case before approval."}, status=409)
    if record:
        fingerprint = build_business_case(submission, record)[3]
        if case_status(record, fingerprint, None) != "submitted":
            return Response({"error": "The online Business Case must be current and submitted before approval. Unlock, review and resubmit changed sources."}, status=409)
    workflow, _created = ApprovalWorkflow.objects.get_or_create(migration_request_id=migration_request_id)
    if role in FINAL_ROLES and "version" in request.data and request.data["version"] != workflow.updated_at.isoformat():
        return Response({"error": "Approval changed. Refresh before reviewing."}, status=409)

    approval_rows = _project_rows(submission, workflow, load_approval_input_rows())
    my_roles = roles_for(email, submission.function_name, submission.products, approval_rows)
    progress = _progress(workflow)
    current_role = _current_role(progress)

    if role != current_role or progress["parallel"].get(role, "pending") not in {"pending", "returned"}:
        return Response({"error": f"'{role}' is not active for this request."}, status=409)

    if role not in my_roles:
        return Response(
            {"error": f"{email} is not an authorised '{role}' approver for this function/product."},
            status=status.HTTP_403_FORBIDDEN,
        )

    previous_role = _previous_role(progress, role) if action == "returned" else None
    if action == "returned" and not previous_role:
        return Response(
            {"error": "BPM is the first approval stage; there is no earlier approval stage."},
            status=status.HTTP_409_CONFLICT,
        )

    fields = ROLE_FIELD_MAP[role]
    setattr(workflow, fields["status"], action)
    setattr(workflow, fields["comment"], comment)
    setattr(workflow, fields["date"], timezone.now())
    setattr(workflow, fields["approver"], email)
    if role == "bpm" and action == "approved":
        if "version" in request.data and request.data["version"] != workflow.updated_at.isoformat():
            return Response({"error": "Approval changed. Refresh before reviewing."}, status=409)
        state = dict(workflow.project_approval or {})
        state.pop("transferEvidence", None)
        if budget_status == "beyond":
            upload = request.FILES.get("evidence")
            try:
                content = _approval_file(upload)
            except ValueError as error:
                return Response({"error": str(error)}, status=400)
            evidence = BudgetTransferEvidence.objects.create(
                project=submission, filename=upload.name, content=content, uploaded_by=email,
            )
            state["transferEvidence"] = {"id": evidence.pk, "filename": evidence.filename}
        workflow.project_approval = state
        workflow.bpm_budget_status = budget_status
    if action == "returned":
        if role in FINAL_ROLES:
            workflow.project_approval = {**workflow.project_approval, "first": progress["finalOrder"][0]}
        previous_fields = ROLE_FIELD_MAP[previous_role]
        setattr(workflow, previous_fields["status"], "")
        setattr(workflow, previous_fields["date"], None)
        setattr(workflow, previous_fields["approver"], "")
    workflow.save()

    updated_progress = _progress(workflow)
    if record:
        record.revision += 1
        record.audit_log = [*record.audit_log, {
            "action": action, "role": role, "comment": comment, "by": email,
            "at": timezone.now().isoformat(), "revision": record.revision,
        }]
        record.updated_by = email
        record.save()
    if action == "approved":
        transaction.on_commit(lambda: _notify_next_approvers(submission, updated_progress, approval_rows, role))
    elif action == "returned":
        _notify_return_owner(submission, previous_role, comment, approval_rows)
    return Response(
        {
            "status": "success",
            "migration_request_id": migration_request_id,
            "row": _serialize_row(submission, workflow, updated_progress, my_roles, approval_rows, email),
        }
    )
