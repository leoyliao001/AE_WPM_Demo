"""
Approval Cycle role resolution — who can act as Area Head / PMO / BPM / FBP /
ELT / GSC Head for a given function + product, per the approval_input table.
For a project, GSC FBP is an additional BPM approver; ELT and GSC Head come
from their locked Stakeholder Registration roles.
"""

import re
from copy import copy

from api.models import ApprovalInput
from api.permissions.attributes_access import get_request_email, normalize_email

ROLE_FIELDS = ("area_head", "pmo", "bpm", "fbp", "wpm", "elt", "gsc_head")
STAKEHOLDER_APPROVER_ROLES = {"elt": "elt", "gsc_head": "gsc_head_1"}

EMAIL_SPLIT_RE = re.compile(r"[;,]")


def _split_emails(value: str) -> set:
    if not value:
        return set()
    return {normalize_email(part) for part in EMAIL_SPLIT_RE.split(value) if part.strip()}


def load_approval_input_rows():
    """Fetch the whole approval_input table once (small reference table)."""
    return list(ApprovalInput.objects.all())


def roles_for(email: str, function_name: str, products, rows=None) -> set:
    """Roles `email` holds for `function_name` + any of `products` (case-insensitive)."""
    email = normalize_email(email)
    if not email:
        return set()

    function_key = (function_name or "").strip().lower()
    product_keys = {str(p).strip().lower() for p in (products or []) if str(p).strip()}
    if rows is None:
        rows = load_approval_input_rows()

    roles = set()
    for row in rows:
        if (row.activity_function or "").strip().lower() != function_key:
            continue
        if product_keys and (row.product or "").strip().lower() not in product_keys:
            continue
        for field in ROLE_FIELDS:
            if email in _split_emails(getattr(row, field, "")):
                roles.add(field)
    return roles


def recipients_for_role(role: str, function_name: str, products, rows=None) -> list[str]:
    """Return unique configured approver emails for one function/product role."""
    if role not in ROLE_FIELDS:
        return []
    function_key = (function_name or "").strip().lower()
    product_keys = {str(product).strip().lower() for product in (products or []) if str(product).strip()}
    rows = load_approval_input_rows() if rows is None else rows
    recipients = set()
    for row in rows:
        if (row.activity_function or "").strip().lower() != function_key:
            continue
        if product_keys and (row.product or "").strip().lower() not in product_keys:
            continue
        recipients.update(_split_emails(getattr(row, role, "")))
    return sorted(recipients)


def stakeholder_approver_emails(registration, role_code: str) -> list[str]:
    """Emails assigned to a locked, applicable Stakeholder Registration role."""
    assignment = (registration.assignments or {}).get(role_code) if registration else None
    if not isinstance(assignment, dict) or not assignment.get("lockedAt") or assignment.get("notApplicable"):
        return []
    person_ids = assignment.get("personIds")
    person_ids = {str(value) for value in person_ids} if isinstance(person_ids, list) else set()
    return sorted({
        normalize_email(person.get("email"))
        for person in (registration.team_members or [])
        if isinstance(person, dict) and str(person.get("id") or "") in person_ids
    } - {""})


def project_approval_rows(project, rows=None) -> list:
    """Resolve project-specific approvers from locked Stakeholder Registration roles."""
    rows = load_approval_input_rows() if rows is None else rows
    scoped = []
    for row in rows:
        row = copy(row)
        for role in STAKEHOLDER_APPROVER_ROLES:
            setattr(row, role, "")
        scoped.append(row)
    registration = getattr(project, "stakeholder_registration", None)
    products = [str(product).strip() for product in (project.products or []) if str(product).strip()]
    scoped.append(ApprovalInput(
        activity_function=project.function_name or "",
        product=products[0] if products else "",
        bpm="; ".join(stakeholder_approver_emails(registration, "gsc_fbp")),
        **{
            role: "; ".join(stakeholder_approver_emails(registration, code))
            for role, code in STAKEHOLDER_APPROVER_ROLES.items()
        },
    ))
    return scoped


__all__ = [
    "ROLE_FIELDS",
    "STAKEHOLDER_APPROVER_ROLES",
    "get_request_email",
    "load_approval_input_rows",
    "project_approval_rows",
    "stakeholder_approver_emails",
    "recipients_for_role",
    "roles_for",
]
