from django.db import transaction
from rest_framework.decorators import api_view
from rest_framework.response import Response

from api.models import MigrationIntakeSubmission, ProjectPageEditLease
from api.permissions.attributes_access import get_request_email, normalize_email
from api.services import project_page_edit_lease as leases
from api.views.baseline_kpis import _permissions


@api_view(["GET", "POST"])
def project_page_edit_lease(request, project_id, page):
    if page != "baseline-kpis":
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
        permissions = _permissions(project, email)
        if not permissions["view"]:
            return Response({"error": "You do not have permission to view this page."}, status=403)
        lease = ProjectPageEditLease.objects.filter(project=project, page=page).first()
        if request.method == "GET":
            return Response(leases.status(lease))

        action = request.data.get("action")
        if action == "acquire":
            if not any(permissions[key] for key in ("setup", "weekly", "unlock", "extend")):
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
            if not any(permissions[key] for key in ("setup", "weekly", "unlock", "extend")):
                leases.release(lease)
                return Response({"error": "Your permission to edit this page has changed."}, status=403)
            leases.heartbeat(lease)
            return Response(leases.status(lease))
        leases.release(lease)
        return Response(leases.status(lease))
