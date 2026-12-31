"""
Migration dashboard API views.

Frontend pages: /migration-dashboard, /migration-dashboard/:id
Also used by /project-dashboard with ?mine=1 (personal scope unless access administrator).
"""

import logging
import threading

from rest_framework import status
from rest_framework.decorators import api_view, parser_classes
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from django.http import FileResponse, Http404
from django.db import transaction
from django.utils import timezone

from api.models import ApprovalWorkflow, MigrationIntakeSubmission, StakeholderRegistration
from api.permissions.attributes_access import can_access_table, get_request_email, is_super_admin, normalize_email
from api.services.migration_dashboard import (
    build_dashboard_summary,
    serialize_assigned_managers,
    serialize_assigned_wpm_focals,
    serialize_business_case_file,
    serialize_project_detail,
    serialize_project_overview,
)
from api.services.approval_notifications import send_next_stage_notification
from api.services.project_page_edit_lease import require_write
from api.services.project_phase_risks import can_manage_phase_risk
from api.services.project_progress import project_progress

logger = logging.getLogger(__name__)

MAX_BUSINESS_CASE_BYTES = 20 * 1024 * 1024


def _wants_mine_only(request) -> bool:
    raw = (request.query_params.get("mine") or "").strip().lower()
    return raw in {"1", "true", "yes"}


def _portfolio_mine_project_ids(email, manager_options, focal_options):
    project_ids = set(
        MigrationIntakeSubmission.objects.filter(requestor__iexact=email).values_list("pk", flat=True)
    )
    default_manager_emails = {
        person["email"] for person in serialize_assigned_managers(None, manager_options)
    }
    default_focal_emails = {
        person["email"] for person in serialize_assigned_wpm_focals(None, focal_options)
    }
    if email in default_manager_emails or email in default_focal_emails:
        project_ids.update(
            MigrationIntakeSubmission.objects.filter(
                stakeholder_registration__isnull=True
            ).values_list("pk", flat=True)
        )

    registrations = StakeholderRegistration.objects.only(
        "project_id", "assignments", "team_members"
    ).iterator()
    for registration in registrations:
        manager_emails = {
            person["email"]
            for person in serialize_assigned_managers(registration, manager_options)
        }
        focal_emails = {
            person["email"]
            for person in serialize_assigned_wpm_focals(registration, focal_options)
        }
        if email in manager_emails or email in focal_emails:
            project_ids.add(registration.project_id)
    return project_ids


@api_view(["GET"])
def list_projects(request):
    """GET /api/migration-dashboard/projects/ — submitted migration intake overview.

    Query params:
    mine=1 — current user's projects, or all projects for Access Control administrators
    portfolio=1&portfolioScope=mine — projects assigned to the current user
    portfolio=1&portfolioScope=all — all portfolio projects
    """
    qs = MigrationIntakeSubmission.objects.all()
    mine_only = _wants_mine_only(request)

    if mine_only:
        email = get_request_email(request)
        if not email:
            return Response(
                {"error": "Sign in required. Missing SSO email."},
                status=status.HTTP_401_UNAUTHORIZED,
            )
        if can_access_table(email, "access_control"):
            mine_only = False
        else:
            qs = qs.filter(requestor__iexact=normalize_email(email))

    portfolio = request.query_params.get("portfolio") == "1"
    portfolio_scope = (request.query_params.get("portfolioScope") or "all").strip().lower()
    if portfolio and portfolio_scope not in {"mine", "all"}:
        return Response(
            {"error": "Portfolio scope must be 'mine' or 'all'."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    portfolio_email = None
    managers = []
    wpm_focals = []
    is_focal = False
    if portfolio:
        from api.views.stakeholder_registration import _migration_team_people

        portfolio_email = normalize_email(get_request_email(request))
        if not portfolio_email:
            return Response({"error": "Sign in required. Missing SSO email."}, status=status.HTTP_401_UNAUTHORIZED)
        managers = _migration_team_people("Manager")
        wpm_focals = _migration_team_people("Wpm_Focal")
        is_focal = any(person["email"] == portfolio_email for person in wpm_focals)
        if portfolio_scope == "mine":
            project_ids = _portfolio_mine_project_ids(portfolio_email, managers, wpm_focals)
            qs = qs.filter(pk__in=project_ids)
        qs = qs.select_related("stakeholder_registration", "gantt_plan").prefetch_related(
            "phase_artefact_risks"
        )
    submissions = list(qs)
    rows = [serialize_project_overview(item) for item in submissions]

    portfolio_metadata = {}
    if portfolio:
        admin = is_super_admin(portfolio_email)
        for project, row in zip(submissions, rows):
            registration = getattr(project, "stakeholder_registration", None)
            assigned_managers = serialize_assigned_managers(registration, managers)
            manager_emails = [person["email"] for person in assigned_managers]
            focal_emails = [
                person["email"]
                for person in serialize_assigned_wpm_focals(registration, wpm_focals)
            ]
            is_focal = is_focal or portfolio_email in focal_emails
            row["migrationManagers"] = assigned_managers
            row["isMine"] = portfolio_email == normalize_email(project.requestor) or portfolio_email in manager_emails or portfolio_email in focal_emails
            row["canEditManagers"] = admin or portfolio_email in focal_emails
            row["stakeholderRevision"] = registration.revision if registration else 0
        portfolio_metadata = {"managerOptions": managers, "isWpmFocal": is_focal}
        if portfolio_scope == "mine":
            scoped_rows = [(project, row) for project, row in zip(submissions, rows) if row["isMine"]]
            submissions = [project for project, _ in scoped_rows]
            rows = [row for _, row in scoped_rows]
        for project, row in zip(submissions, rows):
            row["progress"] = _safe_project_progress(project)

    try:
        summary = build_dashboard_summary(submissions)
    except Exception:
        logger.exception("Failed to build dashboard summary for migration project list.")
        summary = {
            "totalProjects": len(submissions),
            "totalFte": 0,
            "byStatus": {},
            "byRegion": {},
            "byProduct": {},
            "uniqueAreas": [],
            "uniqueCountries": [],
        }

    return Response(
        {
            "count": len(rows),
            "scope": portfolio_scope if portfolio else ("mine" if mine_only else "all"),
            "summary": summary,
            "rows": rows,
            **portfolio_metadata,
        }
    )


@api_view(["GET"])
def project_detail(request, project_id: int):
    """GET /api/migration-dashboard/projects/<id>/ — full project detail."""
    try:
        submission = MigrationIntakeSubmission.objects.get(pk=project_id)
    except MigrationIntakeSubmission.DoesNotExist:
        return Response({"error": "Project not found."}, status=status.HTTP_404_NOT_FOUND)

    return Response(serialize_project_detail(submission))


@api_view(["GET"])
def project_progress_detail(request, project_id: int):
    """GET /api/migration-dashboard/projects/<id>/progress/ — Toll Gates artefact progress."""
    try:
        submission = MigrationIntakeSubmission.objects.get(pk=project_id)
    except MigrationIntakeSubmission.DoesNotExist:
        return Response({"error": "Project not found."}, status=status.HTTP_404_NOT_FOUND)

    data = project_progress(submission, include_risk_history=True)
    email = normalize_email(get_request_email(request))
    can_manage_risk = can_manage_phase_risk(submission, email)
    return Response({**data, "canManageRisk": can_manage_risk})


def _safe_project_progress(project):
    try:
        return project_progress(project)
    except Exception:
        logger.exception("Failed to compute Toll Gates progress for project %s.", project.pk)
        return None


@api_view(["POST"])
@parser_classes([MultiPartParser, FormParser, JSONParser])
@transaction.atomic
def submit_business_case(request, project_id: int):
    """Record final Business Case submission and begin the approval timeline."""
    from api.models import BusinessCase
    try:
        submission = MigrationIntakeSubmission.objects.select_for_update().get(pk=project_id)
    except MigrationIntakeSubmission.DoesNotExist:
        return Response({"error": "Project not found."}, status=status.HTTP_404_NOT_FOUND)

    email = normalize_email(get_request_email(request))
    if not email:
        return Response({"error": "Sign in required. Missing SSO email."}, status=status.HTTP_401_UNAUTHORIZED)
    if email != normalize_email(submission.requestor):
        return Response({"error": "Only the project requestor can submit the final Business Case."}, status=status.HTTP_403_FORBIDDEN)
    if BusinessCase.objects.filter(project_id=project_id).exists():
        return Response({"error": "This project uses online Business Case submission. Complete and submit the online record instead."}, status=409)
    if blocked := require_write(request, submission, "business-case", email):
        return blocked

    submitted_at = timezone.now()
    upload = request.FILES.get("file")
    if upload is not None:
        allowed = (".doc", ".docx", ".pdf")
        if not upload.name.lower().endswith(allowed):
            return Response(
                {"error": "Only .doc, .docx or .pdf files are accepted."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if upload.size > MAX_BUSINESS_CASE_BYTES:
            return Response(
                {"error": "File is larger than the 20 MB limit."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        submission.business_case_file.save(upload.name, upload, save=False)
        submission.business_case_file_name = upload.name
        submission.business_case_file_size = upload.size

    submission.business_case_submission_date = submitted_at
    update_fields = [
        "business_case_submission_date",
        "business_case_file",
        "business_case_file_name",
        "business_case_file_size",
        "updated_at",
    ]
    # Move the dashboard milestone stepper forward now that the business
    # case is in; never downgrade a status that has already progressed further.
    if submission.status == "new":
        submission.status = "in_review"
        update_fields.append("status")
    submission.save(update_fields=update_fields)
    workflow, _created = ApprovalWorkflow.objects.get_or_create(
        migration_request_id=submission.migration_request_id
    )
    workflow.business_case_submitted_date = submitted_at
    workflow.save(update_fields=["business_case_submitted_date", "updated_at"])

    def notify_bpm():
        try:
            send_next_stage_notification(submission, "bpm")
        except Exception:
            logger.exception("Failed to notify BPM for %s", submission.migration_request_id)

    transaction.on_commit(lambda: threading.Thread(target=notify_bpm, daemon=True).start())
    return Response(
        {
            "status": "success",
            "submitted_at": submitted_at,
            "project_status": submission.status,
            "file": serialize_business_case_file(submission),
        }
    )


@api_view(["GET"])
def download_business_case(request, project_id: int):
    """Serve the uploaded final Business Case attachment."""
    try:
        submission = MigrationIntakeSubmission.objects.get(pk=project_id)
    except MigrationIntakeSubmission.DoesNotExist:
        return Response({"error": "Project not found."}, status=status.HTTP_404_NOT_FOUND)

    if not submission.business_case_file:
        return Response({"error": "No Business Case attachment on file."}, status=status.HTTP_404_NOT_FOUND)

    try:
        handle = submission.business_case_file.open("rb")
    except (FileNotFoundError, OSError):
        raise Http404("Business Case attachment is missing from storage.")

    filename = submission.business_case_file_name or submission.business_case_file.name.rsplit("/", 1)[-1]
    return FileResponse(handle, as_attachment=True, filename=filename)
