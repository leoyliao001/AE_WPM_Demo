"""
Migration intake API views.

Frontend page: /migration-intake
"""

import json
import logging
from pathlib import Path
import threading

from django.db import IntegrityError
from django.http import FileResponse, Http404
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from api.models import MigrationIntakeAttachment
from api.permissions.attributes_access import get_request_email
from api.services.migration_intake import create_submission_from_payload
from api.services.migration_intake_notifications import send_migration_intake_notification
from api.services.intake_options import validate_intake_payload

logger = logging.getLogger(__name__)

ALLOWED_ATTACHMENT_EXTENSIONS = (
    ".pdf",
    ".doc",
    ".docx",
    ".xls",
    ".xlsx",
    ".xlsm",
    ".ppt",
    ".pptx",
    ".csv",
    ".txt",
    ".zip",
    ".png",
    ".jpg",
    ".jpeg",
)
MAX_ATTACHMENT_BYTES = 50 * 1024 * 1024

# Mirrors APPROVAL_FILE_ACCEPT / MAX_APPROVAL_FILE_BYTES in frontend/src/data/areaLocationStrategyMapping.js.
ALLOWED_APPROVAL_FILE_EXTENSIONS = (
    ".eml",
    ".msg",
    ".mbox",
    ".doc",
    ".docx",
    ".pdf",
    ".jpg",
    ".jpeg",
    ".png",
    ".gif",
    ".webp",
    ".bmp",
)
MAX_APPROVAL_FILE_BYTES = 4 * 1024 * 1024

REQUIRED_FIELDS = [
    "migrationRequestId",
    "projectName",
    "migrationType",
    "region",
    "function",
    "proposedScope",
    "fteNumber",
]


def _validate_payload(payload: dict) -> str | None:
    if not isinstance(payload, dict):
        return "Request body must be a JSON object."

    for field in REQUIRED_FIELDS:
        value = payload.get(field)
        if value is None or (isinstance(value, str) and not value.strip()):
            return f"{field} is required."

    program = payload.get("program")
    if program is not None and (not isinstance(program, str) or len(program.strip()) > 255):
        return "Program must be text with up to 255 characters."

    list_fields = {
        "areas": "At least one area is required.",
        "countries": "At least one country is required.",
        "products": "At least one product is required.",
        "languageDependencies": "At least one language is required.",
    }
    for field, message in list_fields.items():
        if not payload.get(field):
            return message

    if payload.get("locationStrategyCustom"):
        if not payload.get("customLocationStrategies"):
            return "Custom location strategy is required."
        if not str(payload.get("customLocationStrategyJustification", "")).strip():
            return "Custom location strategy justification is required."
        if not (payload.get("customApprovalFile") or {}).get("name"):
            return "Custom location strategy approval attachment is required."
    elif not payload.get("defaultLocationStrategies"):
        return "At least one location strategy is required."

    return None


@api_view(["POST"])
def submit_intake(request):
    """POST /api/migration-intake/submit/ — persist a reviewed migration request."""
    if request.content_type and "multipart/form-data" in request.content_type:
        raw_payload = request.data.get("payload")
        if isinstance(raw_payload, str):
            try:
                payload = json.loads(raw_payload)
            except Exception:
                return Response(
                    {"error": "Invalid payload JSON format."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
        elif isinstance(raw_payload, dict):
            payload = raw_payload
        else:
            payload = request.data
        files = request.FILES.getlist("attachments") or request.FILES.getlist("files")
    else:
        payload = request.data
        files = request.FILES.getlist("attachments") or request.FILES.getlist("files")

    approval_file = request.FILES.get("customApprovalFile")
    if isinstance(payload, dict) and payload.get("locationStrategyCustom"):
        if approval_file is None:
            return Response(
                {"error": "Custom location strategy approval attachment file is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        ext = Path(approval_file.name).suffix.lower()
        if ext not in ALLOWED_APPROVAL_FILE_EXTENSIONS:
            return Response(
                {
                    "error": (
                        f"Approval attachment '{approval_file.name}' has unsupported format ({ext}). "
                        f"Allowed formats: {', '.join(ALLOWED_APPROVAL_FILE_EXTENSIONS)}"
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        if approval_file.size > MAX_APPROVAL_FILE_BYTES:
            return Response(
                {"error": f"Approval attachment '{approval_file.name}' exceeds the maximum allowed size of 4MB."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        # Metadata always comes from the uploaded file, never from client-supplied JSON.
        payload = {
            **payload,
            "customApprovalFile": {
                "name": approval_file.name,
                "size": approval_file.size,
                "type": getattr(approval_file, "content_type", "") or "",
            },
        }
    else:
        approval_file = None

    error = _validate_payload(payload)
    if error:
        return Response({"error": error}, status=status.HTTP_400_BAD_REQUEST)
    try:
        validate_intake_payload(payload)
    except ValueError as exc:
        return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

    for f in files:
        ext = Path(f.name).suffix.lower()
        if ext not in ALLOWED_ATTACHMENT_EXTENSIONS:
            return Response(
                {
                    "error": (
                        f"File '{f.name}' has unsupported format ({ext}). "
                        f"Allowed formats: {', '.join(ALLOWED_ATTACHMENT_EXTENSIONS)}"
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        if f.size > MAX_ATTACHMENT_BYTES:
            return Response(
                {"error": f"File '{f.name}' exceeds the maximum allowed size of 50MB."},
                status=status.HTTP_400_BAD_REQUEST,
            )

    try:
        submission = create_submission_from_payload(payload, files=files, approval_file=approval_file)
    except IntegrityError:
        return Response(
            {
                "error": (
                    f"Migration request {payload.get('migrationRequestId')} "
                    "already exists."
                )
            },
            status=status.HTTP_409_CONFLICT,
        )

    signed_in_email = get_request_email(request)

    def _send_notification():
        try:
            send_migration_intake_notification(
                submission,
                signed_in_email=signed_in_email,
            )
        except Exception:
            logger.exception(
                "Failed to send migration intake notification for %s",
                submission.migration_request_id,
            )

    thread = threading.Thread(target=_send_notification, daemon=True)
    thread.start()

    return Response(
        {
            "ok": True,
            "id": submission.id,
            "migrationRequestId": submission.migration_request_id,
            "emailSent": "queued",
            "message": (
                f"Migration request {submission.migration_request_id} "
                "has been saved to the database. "
                "Email notification is being sent in the background."
            ),
        },
        status=status.HTTP_201_CREATED,
    )


@api_view(["GET"])
def download_attachment(request, attachment_id: int):
    """GET /api/migration-intake/attachments/<id>/download/ — serve uploaded attachment."""
    try:
        att = MigrationIntakeAttachment.objects.get(pk=attachment_id)
    except MigrationIntakeAttachment.DoesNotExist:
        raise Http404("Attachment not found.")

    if not att.file:
        raise Http404("Attachment file is missing.")

    try:
        handle = att.file.open("rb")
    except Exception:
        raise Http404("Attachment file is missing from storage.")

    filename = att.file_name or att.file.name.rsplit("/", 1)[-1]
    return FileResponse(handle, as_attachment=True, filename=filename)
