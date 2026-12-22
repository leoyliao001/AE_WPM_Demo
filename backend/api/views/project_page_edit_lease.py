from django.db import transaction
from rest_framework.decorators import api_view
from rest_framework.response import Response

from api.models import MigrationIntakeSubmission, OpportunityAssessmentScope, ProjectPageEditLease, StakeholderRegistration
from api.permissions.attributes_access import get_request_email, is_super_admin, normalize_email
from api.services.business_impact_analysis import context as impact_context
from api.services.project_artefacts import project_permissions
from api.services import project_page_edit_lease as leases
from api.views.approval_cycle import approval_lease_permissions
from api.views.baseline_kpis import _permissions as baseline_permissions
from api.views.business_case import _permissions as case_permissions
from api.views.learning_capability import _record_permissions
from api.views.opportunity_task_scope import _migration_manager_emails
from api.views.people_consultation import _authorize as authorize_consultation
from api.views.project_charter import _permissions as charter_permissions
from api.views.scope_statement import _can_edit_migratable_fte, _can_edit_scope_details, _has_scope_statement_access
from api.views.stakeholder_registration import _can_edit_registration


def _permission_flags(request, project, page, email):
    if page == "approvals":
        return approval_lease_permissions(project, email)
    if page == "baseline-kpis":
        permissions = baseline_permissions(project, email)
        return permissions["view"], any(permissions[key] for key in ("setup", "weekly", "unlock", "extend"))
    if page == "learning-capability":
        permissions = _record_permissions(project, email)
        return permissions["view"], permissions["edit"]
    if page == "business-case":
        editor, viewer, _, unlocker = case_permissions(project, email)
        return viewer, editor or unlocker
    if page == "project-charter":
        permissions = charter_permissions(project, email)
        return permissions["view"], permissions["edit"] or permissions["unlock"]
    if page == "scope-statement":
        return _has_scope_statement_access(project, email), _can_edit_scope_details(project, email) or _can_edit_migratable_fte(email)
    if page == "stakeholder-registration":
        registration = StakeholderRegistration.objects.filter(project=project).first()
        return True, _can_edit_registration(registration, email)
    if page == "opportunity-assessment":
        registration = StakeholderRegistration.objects.filter(project=project).first()
        is_requestor = email == normalize_email(project.requestor)
        admin = is_super_admin(email)
        manager = email in _migration_manager_emails(project, registration)
        can_unlock = manager and OpportunityAssessmentScope.objects.filter(project=project, locked_at__isnull=False).exists()
        return is_requestor or admin or manager, is_requestor or admin or can_unlock
    if page == "people-consultation-compliance":
        _, error = authorize_consultation(request, project)
        return error is None, error is None
    if page == "business-impact-analysis":
        _, permissions = impact_context(project, email)
        return permissions["view"], permissions["view"]  # Viewers may save comments.
    if page in {"resources", "access-enablement", "bau-controls"}:
        kind = "access_enablement" if page == "access-enablement" else "resources"
        permissions = project_permissions(project, email, kind)
        can_edit = (
            permissions["view"] if page == "bau-controls" else
            permissions["edit"] or (permissions["area"] or permissions["reopen"] if page == "resources" else permissions["it"])
        )
        return permissions["view"], can_edit
    return True, True  # Gantt has no project-role restriction.


PAGES = {
    "baseline-kpis", "learning-capability", "stakeholder-registration", "opportunity-assessment",
    "scope-statement", "business-case", "project-charter", "people-consultation-compliance",
    "resources", "access-enablement", "business-impact-analysis", "gantt", "bau-controls", "approvals",
}


@api_view(["GET", "POST"])
def project_page_edit_lease(request, project_id, page):
    if page not in PAGES:
        return Response({"error": "Unsupported editable page."}, status=404)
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
        can_view, can_edit = _permission_flags(request, project, page, email)
        if not can_view and (page == "baseline-kpis" or request.method == "GET" or request.data.get("action") != "release"):
            return Response({"error": "You do not have permission to view this page."}, status=403)
        lease = ProjectPageEditLease.objects.filter(project=project, page=page).first()
        if request.method == "GET":
            return Response({
                **leases.status(lease),
                **({"canOverride": is_super_admin(email), "canEdit": can_edit} if page != "baseline-kpis" else {}),
            })

        action = request.data.get("action")
        if page != "baseline-kpis" and action == "override":
            if not is_super_admin(email):
                return Response({"error": "Only a Super Admin can override an edit session."}, status=403)
            if not leases.active(lease):
                return Response({"error": "There is no active edit session to override."}, status=409)
            error = leases.override(project, page, lease, email, "admin_override", request.data.get("reason"))
            if error:
                return Response({"error": error}, status=400)
            return Response({**leases.status(lease), "canOverride": True})
        if action == "acquire":
            if not can_edit:
                return Response({"error": "You do not have permission to edit this page."}, status=403)
            lease, token = leases.acquire(project, page, email)
            if not token:
                return Response({"error": "This page is being edited by another session.", **leases.status(lease)}, status=423)
            return Response({**leases.status(lease), "token": token})
        if action not in {"heartbeat", "release"}:
            return Response({"error": "Choose a valid edit session action."}, status=400)
        if not leases.verify(lease, email, request.data.get("token")):
            return Response({"error": "Your edit session has expired or was released. Reload before editing.", **leases.status(lease)}, status=409)
        if action == "heartbeat":
            if not can_edit:
                leases.release(lease)
                return Response({"error": "Your permission to edit this page has changed."}, status=403)
            leases.heartbeat(lease)
            return Response(leases.status(lease))
        leases.release(lease)
        return Response(leases.status(lease))
