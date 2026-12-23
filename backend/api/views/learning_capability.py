import json
import os
import re
from contextlib import ExitStack
from uuid import uuid4

from django.core.files.storage import default_storage
from django.db import transaction
from django.http import FileResponse
from rest_framework.decorators import api_view
from rest_framework.response import Response

from api.models import LearningCapabilityRecord, MigrationIntakeSubmission, MigrationTeam, ProjectPageEditLease, StakeholderRegistration
from api.permissions.attributes_access import build_access_snapshot, get_request_email, normalize_email
from api.services.learning_capability import validate_learning_state
from api.services.project_artefacts import project_permissions
from api.services import project_page_edit_lease as edit_leases


MAX_EVIDENCE_SIZE = 5 * 1024 * 1024
ALLOWED_EVIDENCE_EXTENSIONS = {".xlsx", ".xls", ".csv", ".pdf", ".msg", ".eml", ".docx"}
ATTACHMENT_EXTENSIONS = ALLOWED_EVIDENCE_EXTENSIONS | {".pptx", ".ppt", ".doc", ".png", ".jpg", ".jpeg"}


def _record_permissions(project, email):
    is_super_admin = bool(build_access_snapshot(email).get("is_super_admin"))
    registration = StakeholderRegistration.objects.filter(project=project).first()
    assignment = (registration.assignments or {}).get("migration_manager") if registration else None
    raw_assigned_ids = assignment.get("personIds", []) if isinstance(assignment, dict) else []
    assigned_ids = {str(value) for value in raw_assigned_ids} if isinstance(raw_assigned_ids, list) else set()
    assigned_manager_emails = {
        normalize_email(manager.email)
        for manager in MigrationTeam.objects.filter(role="Manager")
        if f"migration-team-{manager.pk}" in assigned_ids
    }
    can_edit = is_super_admin or email in assigned_manager_emails
    can_view = can_edit or project_permissions(project, email, "resources")["view"]
    return {"view": can_view, "edit": can_edit}


def _evidence_data(project, record):
    if not record or not record.evidence:
        return None
    return {
        "name": record.evidence_name,
        "size": record.evidence_size,
        "type": record.evidence_type,
        "url": f"/api/migration-dashboard/projects/{project.pk}/learning-capability/evidence/",
    }


def _response_data(project, record, permissions):
    state = dict(record.state) if record else {}
    attachments = state.pop("_attachments", [])
    return {
        "projectId": project.pk,
        "state": state,
        "attachments": [
            {
                "id": item["id"], "name": item["name"], "size": item["size"],
                "url": f"/api/migration-dashboard/projects/{project.pk}/learning-capability/attachments/{item['id']}/",
            }
            for item in attachments
        ],
        "saved": record is not None,
        "revision": record.revision if record else 0,
        "updatedAt": record.updated_at.isoformat() if record else "",
        "updatedBy": record.updated_by if record else "",
        "evidence": _evidence_data(project, record),
        "permissions": permissions,
    }


def _parse_revision(value):
    if value is None or isinstance(value, bool) or not re.fullmatch(r"\d+", str(value)):
        raise ValueError("A valid learning record revision is required.")
    return int(value)


@api_view(["GET", "PUT"])
def learning_capability(request, project_id):
    email = normalize_email(get_request_email(request))
    if not email:
        return Response({"error": "Sign in required. Missing SSO email."}, status=401)

    project = MigrationIntakeSubmission.objects.filter(pk=project_id).first()
    if not project:
        return Response({"error": "Project not found."}, status=404)
    permissions = _record_permissions(project, email)
    if not permissions["view"]:
        return Response({"error": "Only the project requestor, Project Team or users with project access can view L&D data."}, status=403)

    if request.method == "GET":
        record = LearningCapabilityRecord.objects.filter(project=project).first()
        return Response(_response_data(project, record, permissions))

    if not permissions["edit"]:
        return Response({"error": "Only the assigned Project Migration Manager or a Platform Super Admin can save L&D data."}, status=403)

    payload = request.data
    raw_state = payload.get("state") if hasattr(payload, "get") else None
    if isinstance(raw_state, str):
        try:
            raw_state = json.loads(raw_state)
        except json.JSONDecodeError:
            return Response({"error": "Learning state must contain valid JSON."}, status=400)
    try:
        state = validate_learning_state(raw_state)
        revision = _parse_revision(payload.get("revision"))
    except ValueError as exc:
        return Response({"error": str(exc)}, status=400)

    upload = request.FILES.get("evidence")
    remove_evidence = str(payload.get("removeEvidence", "")).lower() in {"true", "1"}
    if upload and remove_evidence:
        return Response({"error": "Choose either a new evidence file or remove the current file."}, status=400)
    if upload:
        extension = os.path.splitext(upload.name)[1].lower()
        if extension not in ALLOWED_EVIDENCE_EXTENSIONS:
            return Response({"error": "Evidence must be an Excel, CSV, PDF, MSG, EML or DOCX file."}, status=400)
        if upload.size > MAX_EVIDENCE_SIZE:
            return Response({"error": "Evidence files must be 5 MB or smaller."}, status=400)
        file_name = os.path.basename(upload.name.replace("\\", "/")).strip()
        if not file_name or len(file_name) > 255:
            return Response({"error": "Evidence file name must be 255 characters or fewer."}, status=400)

    attachments = request.FILES.getlist("attachments")
    for file in attachments:
        if os.path.splitext(file.name)[1].lower() not in ATTACHMENT_EXTENSIONS:
            return Response({"error": f"Unsupported attachment: {file.name}"}, status=400)
        if not 0 < file.size <= MAX_EVIDENCE_SIZE:
            return Response({"error": f"{file.name} must be non-empty and no larger than 5 MB."}, status=400)

    with transaction.atomic():
        project = MigrationIntakeSubmission.objects.select_for_update().filter(pk=project_id).first()
        if not project:
            return Response({"error": "Project not found."}, status=404)
        permissions = _record_permissions(project, email)
        if not permissions["edit"]:
            return Response({"error": "Only the assigned Project Migration Manager or a Platform Super Admin can save L&D data."}, status=403)
        lease = ProjectPageEditLease.objects.filter(project=project, page="learning-capability").first()
        if not edit_leases.verify(lease, email, payload.get("editToken")):
            return Response({"error": "Your edit session is not active. Reload and start editing again.", "code": "edit_lease_lost"}, status=409)
        record = LearningCapabilityRecord.objects.select_for_update().filter(project=project).first()
        current_revision = record.revision if record else 0
        if revision != current_revision:
            return Response({"error": "L&D data changed since it was loaded. Reload before saving; your inputs have been retained."}, status=409)

        if not edit_leases.verify(lease, email, payload.get("editToken")):
            return Response({"error": "Your edit session is not active. Reload and start editing again.", "code": "edit_lease_lost"}, status=409)
        if record is None:
            record = LearningCapabilityRecord(project=project)
        old_file_name = record.evidence.name if record.evidence else ""
        files = list(record.state.get("_attachments", []))
        record.state = state
        record.revision += 1
        record.updated_by = email
        if upload:
            record.evidence.save(file_name, upload, save=False)
            record.evidence_name = file_name
            record.evidence_size = upload.size
            record.evidence_type = (upload.content_type or "application/octet-stream")[:128]
        elif remove_evidence:
            record.evidence = None
            record.evidence_name = ""
            record.evidence_size = None
            record.evidence_type = ""
        # Only the locked record supplies existing storage keys, never client state.
        with ExitStack() as cleanup:
            for file in attachments:
                uid = str(uuid4())
                path = default_storage.save(f"learning_attachments/{project.pk}/{uid}", file)
                cleanup.callback(default_storage.delete, path)
                files.append({"id": uid, "path": path, "name": file.name, "size": file.size})
            if files:
                record.state["_attachments"] = files
            record.save()
            cleanup.pop_all()
        if old_file_name and old_file_name != (record.evidence.name if record.evidence else ""):
            transaction.on_commit(lambda name=old_file_name: default_storage.delete(name))

    return Response(_response_data(project, record, permissions))


@api_view(["GET"])
def download_learning_evidence(request, project_id, attachment_id=None):
    email = normalize_email(get_request_email(request))
    if not email:
        return Response({"error": "Sign in required. Missing SSO email."}, status=401)
    project = MigrationIntakeSubmission.objects.filter(pk=project_id).first()
    if not project:
        return Response({"error": "Project not found."}, status=404)
    if not _record_permissions(project, email)["view"]:
        return Response({"error": "You do not have permission to view this evidence."}, status=403)
    record = LearningCapabilityRecord.objects.filter(project=project).first()
    if attachment_id is not None:
        files = record.state.get("_attachments", []) if record else []
        item = next((f for f in files if f["id"] == str(attachment_id)), None)
        if not item or not default_storage.exists(item["path"]):
            return Response({"error": "Attachment not found."}, status=404)
        return FileResponse(default_storage.open(item["path"], "rb"), as_attachment=True,
                            filename=item["name"], content_type="application/octet-stream")
    if not record or not record.evidence:
        return Response({"error": "Evidence file not found."}, status=404)
    return FileResponse(
        record.evidence.open("rb"),
        as_attachment=True,
        filename=record.evidence_name or os.path.basename(record.evidence.name),
        content_type="application/octet-stream",
    )
