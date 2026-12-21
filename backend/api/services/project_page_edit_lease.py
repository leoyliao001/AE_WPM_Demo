import hashlib
import hmac
import secrets
from datetime import timedelta

from django.utils import timezone
from rest_framework.response import Response

from api.models import ProjectPageEditLease, ProjectPageEditLeaseAudit
from api.permissions.attributes_access import is_super_admin


MAX_DURATION = timedelta(minutes=10)
HEARTBEAT_TIMEOUT = timedelta(seconds=75)


def active(lease, now=None):
    now = now or timezone.now()
    return bool(
        lease and lease.token_hash and lease.expires_at and lease.heartbeat_expires_at
        and lease.expires_at > now and lease.heartbeat_expires_at > now
    )


def status(lease, now=None):
    now = now or timezone.now()
    if not active(lease, now):
        return {"locked": False, "serverTime": now.isoformat()}
    return {
        "locked": True,
        "ownerEmail": lease.owner_email,
        "expiresAt": lease.expires_at.isoformat(),
        "heartbeatExpiresAt": lease.heartbeat_expires_at.isoformat(),
        "serverTime": now.isoformat(),
    }


def verify(lease, email, token, now=None):
    if not isinstance(token, str) or not token or len(token) > 128 or not active(lease, now):
        return False
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    return lease.owner_email == email and hmac.compare_digest(lease.token_hash, token_hash)


def require_write(request, project, page, email):
    """Call inside the transaction holding the project row lock."""
    lease = ProjectPageEditLease.objects.filter(project=project, page=page).first()
    if not verify(lease, email, request.headers.get("X-Project-Edit-Token")):
        return Response({
            "error": "Your edit session is not active. Reload and start editing again.",
            "code": "edit_lease_lost",
        }, status=409)


def check_external_write(request, project, page, email, action, *, can_override=None, reason=None):
    """Protect maintenance writes without reserving the page when it is idle."""
    lease = ProjectPageEditLease.objects.filter(project=project, page=page).first()
    if not active(lease):
        return None
    if can_override is None:
        can_override = is_super_admin(email)
    if reason is None and hasattr(request.data, "get"):
        reason = request.data.get("overrideReason")
    if not can_override or reason is None:
        return Response({
            "error": ("This page is being edited. Provide a reason to override the active edit session."
                      if can_override else "This page is being edited. Wait for the session to finish."),
            "code": "edit_lease_active", "canOverride": can_override, **status(lease),
        }, status=423)
    error = override(project, page, lease, email, action, reason)
    if error:
        return Response({"error": error}, status=400)


def acquire(project, page, email, now=None):
    now = now or timezone.now()
    lease, _ = ProjectPageEditLease.objects.get_or_create(project=project, page=page)
    if active(lease, now):
        return lease, None
    token = secrets.token_urlsafe(32)
    lease.owner_email = email
    lease.token_hash = hashlib.sha256(token.encode()).hexdigest()
    lease.expires_at = now + MAX_DURATION
    lease.heartbeat_expires_at = min(now + HEARTBEAT_TIMEOUT, lease.expires_at)
    lease.save()
    return lease, token


def heartbeat(lease, now=None):
    now = now or timezone.now()
    lease.heartbeat_expires_at = min(now + HEARTBEAT_TIMEOUT, lease.expires_at)
    lease.save(update_fields=["heartbeat_expires_at"])


def release(lease):
    lease.owner_email = ""
    lease.token_hash = ""
    lease.expires_at = None
    lease.heartbeat_expires_at = None
    lease.save(update_fields=["owner_email", "token_hash", "expires_at", "heartbeat_expires_at"])


def override(project, page, lease, actor, action, reason):
    if not active(lease):
        return None
    if not isinstance(reason, str) or not reason.strip() or len(reason.strip()) > 2000:
        return "A reason of up to 2,000 characters is required to override the active edit session."
    ProjectPageEditLeaseAudit.objects.create(
        project=project, page=page, action=action, actor_email=actor,
        previous_owner_email=lease.owner_email, reason=reason.strip(),
    )
    release(lease)
    return None
