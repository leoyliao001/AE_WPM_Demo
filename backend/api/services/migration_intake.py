from django.db import transaction
from django.utils import timezone

from api.models import (
    MigrationIntakeAttachment,
    MigrationIntakeSubmission,
    MigrationTeam,
    StakeholderRegistration,
    UserNameList,
)
from api.permissions.attributes_access import normalize_email


def _as_list(value):
    return value if isinstance(value, list) else []


def _unique_strings(values):
    seen = set()
    result = []
    for value in values:
        text = str(value).strip()
        if not text or text in seen:
            continue
        seen.add(text)
        result.append(text)
    return result


def _normalize_pairs(pairs, keys):
    result = []
    seen = set()
    for pair in _as_list(pairs):
        if not isinstance(pair, dict):
            continue
        item = {key: str(pair.get(source, "")).strip() for key, source in keys.items()}
        if not all(item.values()):
            continue
        signature = tuple(item.values())
        if signature in seen:
            continue
        seen.add(signature)
        result.append(item)
    return result


@transaction.atomic
def create_submission_from_payload(payload: dict, files=None, approval_file=None) -> MigrationIntakeSubmission:
    approval_meta = payload.get("customApprovalFile") or {}
    project_name = payload.get("projectName", "")

    submission = MigrationIntakeSubmission.objects.create(
        migration_request_id=payload["migrationRequestId"],
        requested_date=payload.get("requestedDate", ""),
        requestor=payload.get("requestor", ""),
        status=payload.get("status", "new"),
        project_name=project_name,
        program=(payload.get("program") or "").strip() or project_name,
        migration_type=payload.get("migrationType", ""),
        migration_type_value=payload.get("migrationTypeValue", ""),
        region=payload.get("region", ""),
        areas=_unique_strings(_as_list(payload.get("areas"))),
        countries=_unique_strings(_as_list(payload.get("countries"))),
        area_country_pairs=_normalize_pairs(
            payload.get("areaCountryPairs"),
            {"area": "area", "country": "country"},
        ),
        default_location_strategies=_unique_strings(
            _as_list(payload.get("defaultLocationStrategies"))
        ),
        custom_location_strategies=_unique_strings(
            _as_list(payload.get("customLocationStrategies"))
        ),
        location_strategy_custom=bool(payload.get("locationStrategyCustom")),
        custom_location_strategy_justification=payload.get(
            "customLocationStrategyJustification", ""
        ),
        custom_approval_file_name=approval_meta.get("name", ""),
        custom_approval_file_size=approval_meta.get("size") or None,
        custom_approval_file_type=approval_meta.get("type", ""),
        function_name=payload.get("function", ""),
        products=_unique_strings(_as_list(payload.get("products"))),
        proposed_scope=payload.get("proposedScope", ""),
        language_dependencies=_unique_strings(
            _as_list(payload.get("languageDependencies"))
        ),
        fte_number=str(payload.get("fteNumber", "")),
    )

    requestor_email = normalize_email(payload.get("requestor"))
    migration_team_rows = list(MigrationTeam.objects.order_by("id"))
    names_by_email = {
        normalize_email(person["mail"]): person["display_name"]
        for person in UserNameList.objects.filter(
            mail__in=[row.email for row in migration_team_rows]
        ).values("mail", "display_name")
    }
    team_members = []
    seen_emails = set()
    for row in migration_team_rows:
        email = normalize_email(row.email)
        if not email or email in seen_emails:
            continue
        seen_emails.add(email)
        team_members.append({
            "id": f"migration-team-{row.id}",
            "fullName": names_by_email.get(email) or email,
            "email": email,
            "title": "",
            "organization": "",
            "location": "",
        })
    if requestor_email and requestor_email not in seen_emails:
        team_members.append({
            "id": f"intake-requestor-{submission.id}",
            "fullName": names_by_email.get(requestor_email) or requestor_email,
            "email": requestor_email,
            "title": "",
            "organization": "",
            "location": "",
        })

    manager_row = next(
        (row for row in migration_team_rows if row.role == "Manager" and normalize_email(row.email) == requestor_email),
        None,
    )
    wpm_by_email = {}
    for row in migration_team_rows:
        email = normalize_email(row.email)
        if row.role == "Wpm_Focal" and email:
            wpm_by_email.setdefault(email, f"migration-team-{row.id}")
    wpm_ids = list(wpm_by_email.values())
    locked_at = timezone.now().isoformat() if wpm_ids else ""

    requestor_id = (
        f"migration-team-{manager_row.id}"
        if manager_row
        else next(
            (person["id"] for person in team_members if person["email"] == requestor_email),
            "",
        )
    )
    assignments = {
        "migration_manager": {
            "lockedAt": "",
            "lockedBy": "",
            "notes": "",
            "notApplicable": False,
            "personIds": [requestor_id] if manager_row and requestor_id else [],
        },
        "area_poc": {
            "lockedAt": "",
            "lockedBy": "",
            "notes": "",
            "notApplicable": False,
            "personIds": [requestor_id] if not manager_row and requestor_id else [],
        },
        "wpm_focals": {
            "lockedAt": locked_at,
            "lockedBy": "System" if wpm_ids else "",
            "notes": "",
            "notApplicable": False,
            "personIds": wpm_ids,
        },
    }
    StakeholderRegistration.objects.create(
        project=submission,
        team_members=team_members,
        migration_team_defaults_applied=True,
        assignments=assignments,
        audit_log=[{
            "action": "lock",
            "roleCode": "wpm_focals",
            "details": "Automatically locked WPM Focals from Migration Team at intake.",
            "by": "System",
            "at": locked_at,
        }] if wpm_ids else [],
    )

    for uploaded_file in (files or []):
        MigrationIntakeAttachment.objects.create(
            submission=submission,
            file=uploaded_file,
            file_name=uploaded_file.name,
            file_size=uploaded_file.size,
            file_type=getattr(uploaded_file, "content_type", "") or "",
        )

    if approval_file is not None:
        MigrationIntakeAttachment.objects.create(
            submission=submission,
            file=approval_file,
            file_name=approval_file.name,
            file_size=approval_file.size,
            file_type=getattr(approval_file, "content_type", "") or "",
            is_custom_approval=True,
        )

    return submission
