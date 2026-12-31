from django.db import transaction
from django.utils import timezone
from rest_framework.decorators import api_view
from rest_framework.response import Response

from api.models import MigrationIntakeSubmission, ProjectCharter, ProjectCharterAuditArchive, StakeholderRegistration
from api.permissions.attributes_access import can_access_table, get_request_email, is_super_admin, normalize_email, require_attributes_access
from api.services.project_artefacts import migration_manager_emails
from api.services.project_charter import DELIVERABLES, SIGNOFF_ROLES, build_charter_sources
from api.services.project_page_edit_lease import check_external_write, require_write


def _permissions(project, email):
    registration = StakeholderRegistration.objects.filter(project=project).first()
    assignment = (registration.assignments or {}).get("migration_manager") if registration else None
    manager = bool(
        isinstance(assignment, dict) and assignment.get("personIds")
        and email in migration_manager_emails(project, registration)
    )
    owner = email == normalize_email(project.requestor)
    editor = owner or manager or can_access_table(email, "project_charter")
    assigned = set()
    if registration:
        for role in SIGNOFF_ROLES:
            role_assignment = (registration.assignments or {}).get(role, {})
            if isinstance(role_assignment, dict) and not role_assignment.get("notApplicable"):
                assigned.update(str(value) for value in role_assignment.get("personIds", []))
    signatory = bool(registration and any(
        str(person.get("id")) in assigned and normalize_email(person.get("email")) == email
        for person in (registration.team_members or []) if isinstance(person, dict)
    ))
    return {"view": editor or signatory, "edit": editor, "submit": owner,
            "unlock": manager or is_super_admin(email)}


def _authorize(request, project):
    email = normalize_email(get_request_email(request))
    if not email:
        return "", {}, Response({"error": "Sign in required. Missing SSO email."}, status=401)
    permissions = _permissions(project, email)
    if not permissions["view"]:
        return "", {}, Response({"error": "You do not have permission to view this charter."}, status=403)
    return email, permissions, None


def _serialize(project, charter, permissions):
    live_sources, fingerprint = build_charter_sources(project)
    locked = bool(charter and charter.locked_at)
    snapshot = charter.locked_snapshot if locked else {}
    sources = snapshot["sources"] if locked else live_sources
    if locked:
        sources = {
            **sources,
            "facts": [
                fact for fact in sources.get("facts", [])
                if not isinstance(fact, dict) or "payback" not in str(fact.get("label", "")).casefold()
            ],
        }
    archive = ProjectCharterAuditArchive.objects.filter(project=project).first() if not charter else None
    return {
        "projectId": project.id, "projectName": snapshot.get("projectName", project.project_name),
        "migrationRequestId": project.migration_request_id,
        "saved": charter is not None, "status": "locked" if locked else "draft",
        "locked": locked, "lockedAt": charter.locked_at.isoformat() if locked else None,
        "lockedBy": charter.locked_by if locked else "",
        "canEdit": permissions["edit"] and not locked,
        "canSubmit": permissions["submit"] and not locked,
        "canUnlock": permissions["unlock"] and locked,
        "revision": charter.revision if charter else 0,
        "vision": snapshot["vision"] if locked else charter.vision if charter else sources["draftVision"],
        "deliverableNotes": snapshot["deliverableNotes"] if locked else charter.deliverable_notes if charter else {},
        "extraSuccessCriteria": snapshot["extraSuccessCriteria"] if locked else charter.extra_success_criteria if charter else [],
        "updatedAt": charter.updated_at.isoformat() if charter else "",
        "updatedBy": charter.updated_by if charter else "",
        "auditLog": charter.audit_log if charter else archive.audit_log if archive else [],
        "sourceUpdated": bool(charter and charter.source_fingerprint != fingerprint),
        "sourceVersion": fingerprint,
        "sources": sources,
    }


@api_view(["GET"])
def get_project_charter(request, project_id):
    project = MigrationIntakeSubmission.objects.filter(pk=project_id).first()
    if project is None:
        return Response({"error": "Project not found."}, status=404)
    _, permissions, denied = _authorize(request, project)
    if denied is not None:
        return denied
    return Response(_serialize(project, ProjectCharter.objects.filter(project=project).first(), permissions))


def _text(value, label, limit):
    if not isinstance(value, str) or len(value) > limit:
        raise ValueError(f"{label} must be text of at most {limit} characters.")
    return value.strip()


@api_view(["POST"])
def save_project_charter(request, project_id):
    if not isinstance(request.data, dict):
        return Response({"error": "Request body must be an object."}, status=400)
    with transaction.atomic():
        project = MigrationIntakeSubmission.objects.select_for_update().filter(pk=project_id).first()
        if project is None:
            return Response({"error": "Project not found."}, status=404)
        email, permissions, denied = _authorize(request, project)
        if denied is not None:
            return denied
        charter = ProjectCharter.objects.select_for_update().filter(project=project).first()
        revision = request.data.get("revision")
        if type(revision) is not int or revision != (charter.revision if charter else 0):
            return Response({"error": "This charter has changed. Reload before saving."}, status=409)
        action = request.data.get("action", "save")
        if not isinstance(action, str) or action not in {"save", "submit", "unlock"}:
            return Response({"error": "Unsupported Project Charter action."}, status=400)
        if action == "unlock":
            if not permissions["unlock"]:
                return Response({"error": "Only the assigned Migration Manager or a Super Admin can unlock this charter."}, status=403)
            if not charter or not charter.locked_at:
                return Response({"error": "This charter is already unlocked."}, status=409)
            try:
                reason = _text(request.data.get("reason", ""), "Unlock reason", 2000)
                if not reason:
                    raise ValueError("An unlock reason is required.")
            except ValueError as exc:
                return Response({"error": str(exc)}, status=400)
            if blocked := require_write(request, project, "project-charter", email):
                return blocked
            charter.locked_at = None
            charter.locked_by = ""
            charter.locked_snapshot = {}
            charter.revision += 1
            charter.updated_by = email
            charter.audit_log = [*charter.audit_log, {
                "revision": charter.revision, "action": "unlock",
                "at": timezone.now().isoformat(), "by": email, "reason": reason,
            }]
            charter.save()
            return Response(_serialize(project, charter, permissions))
        if charter and charter.locked_at:
            return Response({"error": "This charter is locked. Unlock it before editing."}, status=409)
        if not permissions["edit"]:
            return Response({"error": "You do not have permission to edit this charter."}, status=403)
        if action == "submit" and not permissions["submit"]:
            return Response({"error": "Only the original requestor can submit this charter."}, status=403)
        if blocked := require_write(request, project, "project-charter", email):
            return blocked
        sources, fingerprint = build_charter_sources(project)
        if request.data.get("sourceVersion") != fingerprint:
            return Response({"error": "Source data has changed. Reload and review it before saving or submitting."}, status=409)
        try:
            vision = _text(request.data.get("vision"), "Vision", 10000)
            notes = request.data.get("deliverableNotes", {})
            valid_phases = {phase[0] for phase in DELIVERABLES}
            if not isinstance(notes, dict) or set(notes) - valid_phases:
                raise ValueError("Deliverable notes must be keyed by a valid phase.")
            notes = {key: _text(value, "Deliverable note", 2000) for key, value in notes.items()}
            criteria = request.data.get("extraSuccessCriteria", [])
            if not isinstance(criteria, list) or len(criteria) > 50:
                raise ValueError("At most 50 additional success criteria are allowed.")
            criteria = [_text(value, "Success criterion", 1000) for value in criteria]
            if any(not value for value in criteria) or len(set(criteria)) != len(criteria):
                raise ValueError("Success criteria must be non-empty and unique.")
        except ValueError as exc:
            return Response({"error": str(exc)}, status=400)
        if action == "submit":
            if not charter:
                return Response({"error": "Save the draft before submitting."}, status=409)
            if charter.source_fingerprint != fingerprint:
                return Response({"error": "Source data changed since the last save. Review and save before submitting."}, status=409)
            if (vision != charter.vision or notes != charter.deliverable_notes
                    or criteria != charter.extra_success_criteria):
                return Response({"error": "Save your changes before submitting."}, status=409)
            blockers = [check["label"] for check in sources["completeness"] if not check["complete"]]
            if not vision:
                blockers.append("Vision")
            if not criteria:
                blockers.append("At least one additional success criterion")
            if blockers:
                return Response({"error": "Complete the missing information before submitting.", "blockers": blockers}, status=400)
            charter.locked_at = timezone.now()
            charter.locked_by = email
            charter.locked_snapshot = {
                "projectName": project.project_name, "sources": sources, "vision": vision,
                "deliverableNotes": notes, "extraSuccessCriteria": criteria,
            }
        if charter is None:
            archive = ProjectCharterAuditArchive.objects.filter(project=project).first()
            charter = ProjectCharter(
                project=project,
                audit_log=archive.audit_log if archive else [],
                revision=archive.last_revision if archive else 0,
            )
        charter.vision = vision
        charter.deliverable_notes = notes
        charter.extra_success_criteria = criteria
        charter.source_fingerprint = fingerprint
        charter.revision += 1
        charter.updated_by = email
        charter.audit_log = [*charter.audit_log, {
            "revision": charter.revision, "action": action,
            "at": timezone.now().isoformat(), "by": email,
        }]
        charter.save()
    return Response(_serialize(project, charter, permissions))


@api_view(["GET"])
@require_attributes_access("project_charter")
def list_project_charters(_request):
    rows = [
        {
            "id": charter.id, "projectId": charter.project_id,
            "migrationRequestId": charter.project.migration_request_id,
            "projectName": charter.project.project_name, "requestor": charter.project.requestor,
            "vision": charter.vision, "revision": charter.revision,
            "locked": bool(charter.locked_at),
            "deliverableNotes": charter.deliverable_notes,
            "extraSuccessCriteria": charter.extra_success_criteria,
            "updatedAt": charter.updated_at.isoformat(), "updatedBy": charter.updated_by,
        }
        for charter in ProjectCharter.objects.select_related("project").order_by("-updated_at")
    ]
    return Response({"rows": rows, "count": len(rows)})


@api_view(["POST"])
@require_attributes_access("project_charter")
def delete_project_charter(request, project_id):
    if not isinstance(request.data, dict):
        return Response({"error": "Request body must be an object."}, status=400)
    with transaction.atomic():
        project = MigrationIntakeSubmission.objects.select_for_update().filter(pk=project_id).first()
        if project is None:
            return Response({"error": "Project not found."}, status=404)
        charter = ProjectCharter.objects.select_for_update().filter(project=project).first()
        if charter is None:
            return Response({"error": "Saved charter not found."}, status=404)
        revision = request.data.get("revision")
        if type(revision) is not int or revision != charter.revision:
            return Response({"error": "This charter has changed. Reload before deleting."}, status=409)
        if charter.locked_at:
            return Response({"error": "Unlock this charter before deleting it."}, status=409)
        if blocked := check_external_write(request, project, "project-charter", request.attributes_email, "admin_delete"):
            return blocked
        ProjectCharterAuditArchive.objects.update_or_create(
            project=project,
            defaults={"audit_log": charter.audit_log, "last_revision": charter.revision},
        )
        charter.delete()
    return Response({"deleted": True})
