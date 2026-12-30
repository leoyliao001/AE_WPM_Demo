import json
from collections import defaultdict
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from uuid import uuid4

from django.db import transaction
from django.http import FileResponse, Http404
from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import api_view, parser_classes
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response

from api.models import (
    MigrationIntakeSubmission,
    MigrationTeam,
    OpportunityAssessment,
    OpportunityAssessmentScope,
    ScopeStatement,
    ScopeStatementEvidence,
    ScopeStatementLine,
    ScopeStatementLineAllocation,
    StakeholderRegistration,
)
from api.services.intake_options import get_intake_options
from api.services.opportunity_assessment_fte import (
    LEGACY_PRODUCTIVE_HOURS,
    calculate_migratable_fte,
    calculate_task_fte,
)
from api.services.project_page_edit_lease import check_external_write, require_write
from api.services.scope_status import JOB_LEVELS, scope_status
from api.permissions.attributes_access import (
    can_access_table,
    get_request_email,
    is_super_admin,
    normalize_email,
    require_attributes_access,
)

MAX_EVIDENCE_BYTES = 20 * 1024 * 1024
EVIDENCE_EXTENSIONS = {".pdf", ".docx", ".msg", ".xlsx"}
MAX_FTE = Decimal("99999999.9999")


def _resolve_user_email(request):
    email = normalize_email(get_request_email(request))
    if not email:
        return None
    return email


def _has_scope_statement_access(project, email):
    return (
        normalize_email(email) == normalize_email(project.requestor)
        or can_access_table(email, "scope_statement")
        or _can_edit_scope_details(project, email)
        or _can_edit_migratable_fte(project, email)
    )


def _assigned_role_emails(project, role_codes, require_locked=True):
    registration = StakeholderRegistration.objects.filter(project=project).first()
    if registration is None:
        return set()

    members_by_id = {
        str(person.get("id") or ""): normalize_email(person.get("email"))
        for person in registration.team_members or []
        if isinstance(person, dict)
    }
    emails = set()
    assignments = registration.assignments or {}
    for role_code in role_codes:
        assignment = assignments.get(role_code, {})
        if not isinstance(assignment, dict) or (require_locked and not assignment.get("lockedAt")):
            continue
        person_ids = assignment.get("personIds", [])
        if isinstance(person_ids, list):
            emails.update(
                members_by_id[person_id]
                for person_id in map(str, person_ids)
                if members_by_id.get(person_id)
            )
            if role_code == "migration_manager":
                ids = set(map(str, person_ids))
                emails.update(
                    normalize_email(manager.email)
                    for manager in MigrationTeam.objects.filter(role="Manager")
                    if f"migration-team-{manager.pk}" in ids
                )
    return {email for email in emails if email}


def _can_edit_scope_details(project, email):
    return is_super_admin(email) or normalize_email(email) in _assigned_role_emails(
        project, {"gsc_leaders", "area_poc"},
    )


def _can_edit_migratable_fte(project, email):
    return is_super_admin(email) or normalize_email(email) in _assigned_role_emails(
        project, {"migration_manager", "area_poc"}, require_locked=False,
    )


def _scope_statement_access_denied():
    return Response(
        {"error": "Access denied. Only the project requestor or users with Access Control access can view this Scope Statement."},
        status=status.HTTP_403_FORBIDDEN,
    )


def _get_project(project_id):
    try:
        return MigrationIntakeSubmission.objects.get(pk=project_id)
    except MigrationIntakeSubmission.DoesNotExist:
        return None


def _statement_for_project(project, *, for_update=False):
    statements = ScopeStatement.objects.filter(project=project)
    if for_update:
        statements = statements.select_for_update()
    return statements.prefetch_related("lines__evidence", "lines__allocations", "attachments").first()


def _allocation_options(project):
    sites = (
        project.custom_location_strategies
        if project.location_strategy_custom
        else project.default_location_strategies
    )
    gsc_options = list(dict.fromkeys(
        str(value).strip() for value in (sites or []) if str(value).strip()
    ))
    country_options = list(dict.fromkeys(
        str(value).strip() for value in (project.countries or []) if str(value).strip()
    ))
    return gsc_options, country_options


def _parse_line_allocations(project, job_level, raw_allocations):
    if not isinstance(raw_allocations, list) or len(raw_allocations) > 2000:
        raise ValueError(f"{job_level}: GSC/Country allocations must be a list of at most 2,000 rows.")
    gsc_options, country_options = _allocation_options(project)
    valid_gscs = set(gsc_options)
    valid_countries = set(country_options)
    seen = set()
    parsed = []
    for allocation in raw_allocations:
        if not isinstance(allocation, dict):
            raise ValueError(f"{job_level}: each GSC/Country allocation must be an object.")
        gsc = allocation.get("gsc")
        country = allocation.get("country")
        if not isinstance(gsc, str) or gsc not in valid_gscs:
            raise ValueError(f"{job_level}: select a valid GSC for every allocation.")
        if not isinstance(country, str) or country not in valid_countries:
            raise ValueError(f"{job_level}: select a valid Country for every allocation.")
        pair = (gsc.casefold(), country.casefold())
        if pair in seen:
            raise ValueError(f"{job_level}: each GSC/Country combination can only be allocated once.")
        seen.add(pair)
        migratable_fte = _number(
            allocation.get("migratableFte"), f"{job_level} allocated Migratable FTE",
            allow_none=True, whole=True,
        ) or 0
        if migratable_fte == 0:
            raise ValueError(f"{job_level}: each GSC/Country row must allocate at least 1 Migratable FTE.")
        parsed.append({
            "gsc": gsc,
            "country": country,
            "migratable_fte": migratable_fte,
        })
    return parsed


def _allocation_totals(allocations):
    migratable_total = 0
    for allocation in allocations:
        if isinstance(allocation, dict):
            migratable_total += allocation["migratable_fte"]
        else:
            migratable_total += allocation.migratable_fte
    return migratable_total


def _opportunity_assessment_state(project, scope):
    if scope:
        return scope.state if isinstance(scope.state, dict) else {}

    legacy_rows = OpportunityAssessment.objects.filter(
        migration_request_id=project.migration_request_id
    ).only("volume_monthly", "task_time_per_unit_min", "task_frequency", "scope_details")
    task_rows = []
    for row in legacy_rows:
        details = row.scope_details if isinstance(row.scope_details, dict) else {}
        task_rows.append({
            "vol": row.volume_monthly,
            "tpu": row.task_time_per_unit_min,
            "freq": row.task_frequency,
            "hrs": details.get("hrs", LEGACY_PRODUCTIVE_HOURS),
            "ctry": details.get("ctry") or "All",
        })
    return {"mode": "task", "task": task_rows}


def _opportunity_assessment_country_fte(state, project):
    if not isinstance(state, dict):
        return []

    area_mapping = get_intake_options()["areaCountryMapping"]
    all_countries = list(dict.fromkeys(
        country
        for area in (project.areas or [])
        for country in area_mapping.get(area, [])
    )) or list(dict.fromkeys(project.countries or []))
    all_country_set = {country.casefold() for country in all_countries}
    totals = defaultdict(Decimal)
    labels = {}
    mode = state.get("mode")

    def country_group(value):
        if isinstance(value, (list, tuple)):
            selected = [str(country).strip() for country in value if str(country).strip()]
        else:
            text = str(value or "").strip()
            selected = [] if text.casefold() in {"", "all", "all countries"} else [
                country.strip() for country in text.split(";") if country.strip()
            ]
        if not selected or (all_country_set and {country.casefold() for country in selected} == all_country_set):
            return ("__all_countries__",), "All countries"
        normalized = sorted(set(selected), key=str.casefold)
        return tuple(country.casefold() for country in normalized), ", ".join(normalized)

    def add_rows(rows, inherited_countries=None):
        for row in rows:
            if not isinstance(row, dict) or (mode == "cat" and row.get("mgsc") != "Yes"):
                continue
            fte = calculate_task_fte(row)
            if fte is None:
                continue
            country_value = row.get("ctry") or inherited_countries or "All"
            key, label = country_group(country_value)
            totals[key] += fte
            labels[key] = label

    if mode == "task":
        add_rows(state.get("task") or [])
    elif mode == "cat":
        groups = state.get("catGroups")
        if isinstance(groups, list):
            for group in groups:
                if isinstance(group, dict):
                    add_rows(group.get("rows") or [], group.get("countries"))
        else:
            add_rows(state.get("cat") or [])

    return [
        {
            "country": labels[key],
            "fte": format(total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP), "f"),
        }
        for key, total in sorted(totals.items(), key=lambda item: labels[item[0]].casefold())
    ]


def _opportunity_assessment_exception_summary(project):
    rows = OpportunityAssessment.objects.filter(
        migration_request_id=project.migration_request_id
    ).only("l2", "l3", "task_name", "fte_calculation", "scope_details").order_by("l2", "l3", "pk")
    groups_by_exception = {}
    groups_by_l2_l3 = {}
    for row in rows:
        details = row.scope_details if isinstance(row.scope_details, dict) else {}
        if str(details.get("mgsc") or "").strip().casefold() != "no":
            continue

        fte_value = (row.fte_calculation or "").strip()
        fte = Decimal("0")
        if fte_value:
            try:
                fte = Decimal(fte_value)
            except InvalidOperation as exc:
                raise ValueError(f"Opportunity Assessment row {row.pk} has an invalid FTE Calculation value.") from exc
            if not fte.is_finite():
                raise ValueError(f"Opportunity Assessment row {row.pk} has an invalid FTE Calculation value.")

        exception = details.get("exc")
        exception = exception.strip() if isinstance(exception, str) else ""
        exception = exception or "Not specified"
        reason_group = groups_by_exception.setdefault(
            exception.casefold(), {"exception": exception, "fteCalculation": Decimal("0")}
        )
        reason_group["fteCalculation"] += fte

        l2 = (row.l2 or "").strip()
        l3 = (row.l3 or "").strip()
        process_group = groups_by_l2_l3.setdefault(
            (l2, l3), {"l2": l2, "l3": l3, "taskNames": set(), "exceptionFte": Decimal("0")}
        )
        task_name = (row.task_name or "").strip()
        if task_name:
            process_group["taskNames"].add(task_name.casefold())
        process_group["exceptionFte"] += fte

    return {
        "byException": [
            {"exception": group["exception"], "fteCalculation": format(group["fteCalculation"], "f")}
            for group in sorted(groups_by_exception.values(), key=lambda item: item["exception"].casefold())
        ],
        "byL2L3": [
            {
                "l2": group["l2"],
                "l3": group["l3"],
                "tasks": len(group["taskNames"]),
                "exceptionFte": format(group["exceptionFte"], "f"),
            }
            for group in sorted(
                groups_by_l2_l3.values(),
                key=lambda item: (item["l2"].casefold(), item["l3"].casefold()),
            )
        ],
    }


def _number(value, label, *, allow_none=False, whole=False):
    if value in (None, ""):
        if allow_none:
            return None
        raise ValueError(f"{label} is required.")
    if isinstance(value, bool):
        raise ValueError(f"{label} must be a number.")
    try:
        number = Decimal(str(value))
    except InvalidOperation:
        raise ValueError(f"{label} must be a number.")
    if not number.is_finite() or number < 0 or number > MAX_FTE:
        raise ValueError(f"{label} must be between 0 and {MAX_FTE}.")
    if whole and number != number.to_integral_value():
        raise ValueError(f"{label} must be a whole number.")
    return int(number) if whole else number


def _serialize_statement(project, statement, email):
    exception_summary = _opportunity_assessment_exception_summary(project)
    lines = {line.job_level: line for line in (statement.lines.all() if statement else [])}
    gsc_options, country_options = _allocation_options(project)
    opportunity_scope = OpportunityAssessmentScope.objects.filter(project=project).only("locked_at", "state").first()
    opportunity_assessment_state = _opportunity_assessment_state(project, opportunity_scope)
    items = []
    for job_level in JOB_LEVELS:
        line = lines.get(job_level)
        allocations = list(line.allocations.all()) if line else []
        migratable_total = _allocation_totals(allocations)
        items.append({
            "jobLevel": job_level,
            "migratableFte": str(migratable_total),
            "notAgreedFte": str(line.not_agreed_fte) if line and line.not_agreed_fte is not None else None,
            "lockedAt": line.locked_at.isoformat() if line and line.locked_at else None,
            "lockedBy": line.locked_by if line else "",
            "allocations": [
                {
                    "id": allocation.id,
                    "gsc": allocation.gsc,
                    "country": allocation.country,
                    "migratableFte": allocation.migratable_fte,
                }
                for allocation in allocations
            ],
            "evidence": [
                {
                    "id": item.id,
                    "name": item.file_name,
                    "size": item.file_size,
                    "uploadedBy": item.uploaded_by,
                    "uploadedAt": item.uploaded_at.isoformat(),
                }
                for item in (line.evidence.all() if line else [])
            ],
        })

    return {
        "projectId": project.id,
        "migrationRequestId": project.migration_request_id,
        "projectName": project.project_name,
        "requestor": project.requestor,
        "status": statement.status if statement else "draft",
        "completionStatus": scope_status(statement, lines.values()),
        "reviewRequired": statement.review_required if statement else False,
        "opportunityAssessmentLocked": bool(opportunity_scope and opportunity_scope.locked_at),
        "saved": bool(statement),
        "canEdit": bool(email and _can_edit_scope_details(project, email)),
        "canReopen": bool(email and _can_edit_scope_details(project, email)) and bool(statement and statement.status == "submitted"),
        "canEditMigratableFte": bool(email and _can_edit_migratable_fte(project, email)),
        "revision": statement.revision if statement else 0,
        "assumptions": statement.assumptions if statement else "",
        "ambitionFte": str(statement.ambition_fte) if statement and statement.ambition_fte is not None else str(project.fte_number or "0"),
        "opportunityAssessmentFte": str(calculate_migratable_fte(opportunity_assessment_state)),
        "opportunityAssessmentCountryFte": _opportunity_assessment_country_fte(opportunity_assessment_state, project),
        "exceptionGroups": exception_summary["byException"],
        "exceptionL2L3Groups": exception_summary["byL2L3"],
        "migratableFte": str(statement.migratable_fte) if statement and statement.migratable_fte is not None else None,
        "migratableFteConfirmed": statement.migratable_fte_confirmed if statement else False,
        "submittedAt": statement.submitted_at.isoformat() if statement and statement.submitted_at else None,
        "submittedBy": statement.submitted_by if statement else "",
        "auditLog": statement.audit_log if statement else [],
        "lines": items,
        "gscOptions": gsc_options,
        "countryOptions": country_options,
        "pageLocked": any(line.locked_at for line in lines.values()),
        "attachments": [
            {"id": item.id, "name": item.file_name, "size": item.file_size,
             "uploadedBy": item.uploaded_by, "uploadedAt": item.uploaded_at.isoformat()}
            for item in (statement.attachments.all() if statement else [])
        ],
    }


SCOPE_STATEMENT_DATABASE_COLUMNS = [
    {"key": "migration_request_id", "label": "Migration Request ID", "editable": "new"},
    {"key": "project_name", "label": "Project Name"},
    {"key": "requestor", "label": "Requestor"},
    {"key": "intake_fte", "label": "Intake FTE"},
    {"key": "assumptions", "label": "Assumptions", "editable": True},
    {"key": "scope_status", "label": "Scope Status"},
    {"key": "revision", "label": "Revision"},
    {"key": "ambition_fte", "label": "Ambition FTE"},
    {"key": "migratable_fte", "label": "Migratable FTE (manual)"},
    {"key": "migratable_fte_confirmed", "label": "Migratable FTE Confirmed"},
    {"key": "submitted_at", "label": "Submitted At"},
    {"key": "submitted_by", "label": "Submitted By"},
    {"key": "updated_at", "label": "Last Updated"},
    {"key": "audit_log", "label": "Audit Log"},
    {"key": "attachments", "label": "Attachement"},
    *[
            {
                "key": f"{level.lower()}_{field}",
                "label": f"{level} {label}",
                "editable": field in {"migratable_fte", "not_agreed_fte"},
            }
        for level in JOB_LEVELS
        for field, label in (
            ("migratable_fte", "Migratable FTE"),
            ("not_agreed_fte", "Not Agreed FTE"),
            ("locked_at", "Locked At"),
            ("locked_by", "Locked By"),
        )
    ],
]


@api_view(["GET"])
@require_attributes_access("scope_statement")
def list_scope_statement_database(_request):
    statements = (
        ScopeStatement.objects.select_related("project")
        .prefetch_related("lines__evidence", "attachments")
        .order_by("project__migration_request_id")
    )
    rows = []
    for statement in statements:
        project = statement.project
        lines = {line.job_level: line for line in statement.lines.all()}
        row = {
            "statement_id": statement.id,
            "project_id": project.id,
            "migration_request_id": project.migration_request_id,
            "project_name": project.project_name,
            "requestor": project.requestor,
            "intake_fte": project.fte_number,
            "assumptions": statement.assumptions,
            "scope_status": scope_status(statement, lines.values()),
            "revision": statement.revision,
            "ambition_fte": str(statement.ambition_fte) if statement.ambition_fte is not None else str(project.fte_number or "0"),
            "migratable_fte": str(statement.migratable_fte) if statement.migratable_fte is not None else "",
            "migratable_fte_confirmed": statement.migratable_fte_confirmed,
            "submitted_at": statement.submitted_at.isoformat() if statement.submitted_at else "",
            "submitted_by": statement.submitted_by,
            "updated_at": statement.updated_at.isoformat(),
            "audit_log": json.dumps(statement.audit_log or [], ensure_ascii=False),
            "attachments": json.dumps([
                {"name": item.file_name, "size": item.file_size,
                 "uploadedBy": item.uploaded_by, "uploadedAt": item.uploaded_at.isoformat()}
                for item in statement.attachments.all()
            ], ensure_ascii=False),
        }
        for job_level in JOB_LEVELS:
            prefix = job_level.lower()
            line = lines.get(job_level)
            evidence = list(line.evidence.all()) if line else []
            row.update({
                f"{prefix}_migratable_fte": str(line.migratable_fte) if line and line.migratable_fte is not None else "",
                f"{prefix}_not_agreed_fte": str(line.not_agreed_fte) if line and line.not_agreed_fte is not None else "",
                f"{prefix}_locked_at": line.locked_at.isoformat() if line and line.locked_at else "",
                f"{prefix}_locked_by": line.locked_by if line else "",
                f"{prefix}_evidence": json.dumps([
                    {
                        "name": item.file_name,
                        "size": item.file_size,
                        "uploadedBy": item.uploaded_by,
                        "uploadedAt": item.uploaded_at.isoformat(),
                    }
                    for item in evidence
                ], ensure_ascii=False),
            })
        rows.append(row)

    return Response({"count": len(rows), "columns": SCOPE_STATEMENT_DATABASE_COLUMNS, "rows": rows})


@api_view(["POST"])
@require_attributes_access("scope_statement")
def save_scope_statement_database(request):
    unique_data = request.data.get("uniqueData")
    if not isinstance(unique_data, list) or not unique_data:
        return Response({"error": "uniqueData must be a non-empty list."}, status=status.HTTP_400_BAD_REQUEST)

    created_ids = []
    updated_ids = []
    errors = []
    email = request.attributes_email

    for index, item in enumerate(unique_data):
        if not isinstance(item, dict):
            errors.append({"index": index, "error": "Row must be an object."})
            continue
        record_id = item.get("statement_id")
        identity = {"index": index, "id": record_id}
        try:
            with transaction.atomic():
                if record_id not in (None, ""):
                    project_id = ScopeStatement.objects.values_list("project_id", flat=True).get(pk=int(record_id))
                    project = MigrationIntakeSubmission.objects.select_for_update().get(pk=project_id)
                    statement = ScopeStatement.objects.select_for_update().get(pk=int(record_id))
                    is_new = False
                else:
                    migration_request_id = str(item.get("migration_request_id") or "").strip()
                    if not migration_request_id:
                        raise ValueError("Migration Request ID is required for a new row.")
                    project = MigrationIntakeSubmission.objects.select_for_update().filter(
                        migration_request_id__iexact=migration_request_id
                    ).first()
                    if project is None:
                        raise ValueError(f"Migration Request ID '{migration_request_id}' was not found.")
                    statement = ScopeStatement.objects.filter(project=project).first()
                    is_new = statement is None

                if not _can_edit_scope_details(project, email):
                    raise ValueError("Only assigned GSC Leaders, the Area POC or a Super Admin can edit Scope details.")
                if statement and statement.lines.filter(locked_at__isnull=False).exists():
                    raise ValueError("Scope Statement is locked. Unlock the page before editing.")
                if blocked := check_external_write(request, project, "scope-statement", email, "admin_save"):
                    errors.append({**identity, **blocked.data})
                    continue
                if is_new:
                    statement = ScopeStatement.objects.create(
                        project=project, ambition_fte=_number(project.fte_number, "Intake FTE", allow_none=True),
                    )

                _apply_scope_extensions(statement, item)

                for job_level in JOB_LEVELS:
                    prefix = job_level.lower()
                    line, _ = ScopeStatementLine.objects.get_or_create(
                        statement=statement,
                        job_level=job_level,
                    )
                    values = {
                        "migratable_fte": _number(
                            item.get(f"{prefix}_migratable_fte", line.migratable_fte),
                            f"{job_level} Migratable FTE",
                            allow_none=True,
                        ),
                        "not_agreed_fte": _number(
                            item.get(f"{prefix}_not_agreed_fte", line.not_agreed_fte),
                            f"{job_level} exception FTE",
                            allow_none=True,
                        ),
                    }
                    if line.locked_at and any(
                        getattr(line, field) != value for field, value in values.items()
                    ):
                        raise ValueError(f"{job_level} is locked. Unlock it on the Scope Statement page before editing.")
                    for field, value in values.items():
                        setattr(line, field, value)
                    line.save(update_fields=list(values))

                if statement.ambition_fte is None:
                    statement.ambition_fte = _number(project.fte_number, "Intake FTE", allow_none=True)
                statement.revision += 1
                statement.audit_log.append({
                    "action": "admin_save",
                    "by": email,
                    "at": timezone.now().isoformat(),
                })
                statement.save()
                (created_ids if is_new else updated_ids).append(statement.id)
        except ScopeStatement.DoesNotExist:
            errors.append({**identity, "error": "Scope Statement not found."})
        except (TypeError, ValueError, InvalidOperation) as exc:
            errors.append({**identity, "error": str(exc)})
        except Exception as exc:  # noqa: BLE001
            errors.append({**identity, "error": str(exc)})

    success_count = len(created_ids) + len(updated_ids)
    result_status = "success" if not errors else ("partial_success" if success_count else "error")
    http_status = _bulk_status(success_count, errors)
    return Response({
        "status": result_status,
        "created_count": len(created_ids),
        "updated_count": len(updated_ids),
        "created_ids": created_ids,
        "updated_ids": updated_ids,
        "error_count": len(errors),
        "errors": errors,
    }, status=http_status)


@api_view(["DELETE"])
@require_attributes_access("scope_statement")
def delete_scope_statement_database(request):
    removed_ids = request.data.get("removedIds")
    if not isinstance(removed_ids, list) or not removed_ids:
        return Response({"error": "removedIds must be a non-empty list."}, status=status.HTTP_400_BAD_REQUEST)

    deleted_ids = []
    errors = []
    email = request.attributes_email
    for index, record_id in enumerate(removed_ids):
        try:
            with transaction.atomic():
                pk = int(record_id)
                project_id = ScopeStatement.objects.values_list("project_id", flat=True).get(pk=pk)
                project = MigrationIntakeSubmission.objects.select_for_update().get(pk=project_id)
                statement = ScopeStatement.objects.select_for_update().get(pk=pk)
                if blocked := check_external_write(request, project, "scope-statement", email, "admin_delete"):
                    errors.append({"id": record_id, "index": index, **blocked.data})
                    continue
                evidence = list(statement.attachments.all())
                statement.delete()
                for item in evidence:
                    if item.file and item.file.name:
                        storage = item.file.storage
                        file_name = item.file.name
                        transaction.on_commit(lambda storage=storage, file_name=file_name: storage.delete(file_name))
            deleted_ids.append(int(record_id))
        except (TypeError, ValueError) as exc:
            errors.append({"id": record_id, "error": f"Invalid id: {exc}"})
        except ScopeStatement.DoesNotExist:
            errors.append({"id": record_id, "error": "Scope Statement not found."})
        except Exception as exc:  # noqa: BLE001
            errors.append({"id": record_id, "error": str(exc)})

    success_count = len(deleted_ids)
    result_status = "success" if not errors else ("partial_success" if success_count else "error")
    http_status = _bulk_status(success_count, errors)
    return Response({
        "status": result_status,
        "deleted_count": success_count,
        "deleted_ids": deleted_ids,
        "error_count": len(errors),
        "errors": errors,
    }, status=http_status)


def _bulk_status(success_count, errors):
    if success_count:
        return status.HTTP_200_OK
    if errors and all(error.get("code") == "edit_lease_active" for error in errors):
        return status.HTTP_423_LOCKED
    return status.HTTP_400_BAD_REQUEST


@api_view(["GET"])
def get_scope_statement(request, project_id):
    project = _get_project(project_id)
    if not project:
        return Response({"error": "Project not found."}, status=status.HTTP_404_NOT_FOUND)
    email = _resolve_user_email(request)
    if not email:
        return Response({"error": "Sign in required. Missing SSO email."}, status=status.HTTP_401_UNAUTHORIZED)
    if not _has_scope_statement_access(project, email):
        return _scope_statement_access_denied()

    statement = _statement_for_project(project)
    return Response(_serialize_statement(project, statement, email))


@api_view(["POST"])
@parser_classes([FormParser, MultiPartParser, JSONParser])
def save_scope_statement(request, project_id):
    project = _get_project(project_id)
    if not project:
        return Response({"error": "Project not found."}, status=status.HTTP_404_NOT_FOUND)

    email = _resolve_user_email(request)
    if not email:
        return Response({"error": "Sign in required. Missing SSO email."}, status=status.HTTP_401_UNAUTHORIZED)
    if not _has_scope_statement_access(project, email):
        return _scope_statement_access_denied()

    payload = request.data
    if not isinstance(payload, dict):
        return Response({"error": "Expected JSON object payload."}, status=status.HTTP_400_BAD_REQUEST)

    action = (payload.get("action") or "save").strip().lower()
    if action not in {"save", "lock", "unlock"}:
        return Response({"error": "Unsupported action."}, status=status.HTTP_400_BAD_REQUEST)

    can_edit_details = _can_edit_scope_details(project, email)
    can_edit_fte = _can_edit_migratable_fte(project, email)
    if not can_edit_details and action != "save":
        return Response({"error": "Only assigned GSC Leaders, the Area POC or a Super Admin can manage Scope details."}, status=403)
    if not can_edit_details and any(key in payload for key in ("assumptions", "lines")):
        return Response({"error": "Only assigned GSC Leaders, the Area POC or a Super Admin can edit Scope details."}, status=403)
    if not can_edit_fte and any(key in payload for key in ("migratableFte", "migratableFteConfirmed", "migratableFteManual")):
        return Response({"error": "Only the assigned Migration Manager, Area POC or a Super Admin can enter or confirm Migratable FTE."}, status=403)
    if "migratableFteManual" in payload and not isinstance(payload["migratableFteManual"], bool):
        return Response({"error": "Invalid Migratable FTE input marker."}, status=400)
    if not can_edit_details and not can_edit_fte:
        return Response({"error": "You do not have permission to edit this Scope Statement."}, status=403)

    try:
        _apply_scope_extensions(ScopeStatement(), payload)
    except ValueError as exc:
        return Response({"error": str(exc)}, status=400)
    with transaction.atomic():
        def reject(message, code=400):
            transaction.set_rollback(True)
            return Response({"error": message}, status=code)

        MigrationIntakeSubmission.objects.select_for_update().get(pk=project.pk)
        if blocked := require_write(request, project, "scope-statement", email):
            return blocked
        statement = _statement_for_project(project, for_update=True)
        if statement is None:
            if action == "unlock":
                return reject("Scope Statement is already unlocked.", 409)
            statement = ScopeStatement.objects.create(project=project, revision=0)
        if "revision" in payload and payload["revision"] != statement.revision:
            return reject("Scope Statement changed. Reload before saving.", 409)

        for level in JOB_LEVELS:
            ScopeStatementLine.objects.get_or_create(statement=statement, job_level=level)
        all_lines = list(ScopeStatementLine.objects.filter(statement=statement).order_by("job_level"))
        page_locked = any(line.locked_at for line in all_lines)
        if action == "unlock":
            reason = payload.get("reason", "")
            if not isinstance(reason, str) or not reason.strip() or len(reason) > 2000:
                return reject("An unlock reason of at most 2000 characters is required.")
            if not page_locked:
                return reject("Scope Statement is already unlocked.", 409)
            for line in all_lines:
                line.locked_at = None
                line.locked_by = ""
                line.save(update_fields=["locked_at", "locked_by"])
            statement.revision += 1
            statement.status = "draft"
            statement.audit_log = [*statement.audit_log, {
                "action": "unlock", "by": email, "at": timezone.now().isoformat(),
                "scope": "page", "reason": reason.strip(),
            }]
            statement.save()
            return Response(_serialize_statement(project, _statement_for_project(project), email))
        if page_locked:
            return reject("Scope Statement is locked. Unlock the page before editing.", 409)
        _apply_scope_extensions(statement, payload)
        try:
            _apply_migratable_fte(statement, payload)
        except ValueError as exc:
            return reject(str(exc))

        lines_payload = payload.get("lines")
        changed_lines = []
        allocation_updates = {}
        if isinstance(lines_payload, list):
            seen = set()
            for row in lines_payload:
                if not isinstance(row, dict) or row.get("jobLevel") not in JOB_LEVELS or row["jobLevel"] in seen:
                    return reject("Each line must specify a unique valid job level.")
                job_level = row.get("jobLevel")
                seen.add(job_level)
                line = next(line for line in all_lines if line.job_level == job_level)
                if "allocations" not in row:
                    return reject(
                        f"{job_level}: provide GSC/Country rows; JL FTE totals are calculated automatically."
                    )
                try:
                    if "notAgreedFte" in row:
                        line.not_agreed_fte = _number(row["notAgreedFte"], f"{job_level} exception FTE", allow_none=True)
                    allocation_updates[line.pk] = _parse_line_allocations(
                        project, job_level, row["allocations"],
                    )
                except ValueError as exc:
                    return reject(str(exc))
        elif lines_payload is not None:
            return reject("Lines must be a list.")

        recalculate_lines = lines_payload is not None or action == "lock"
        for line in all_lines:
            allocations = allocation_updates.get(line.pk)
            if allocations is None:
                allocations = list(line.allocations.all())
            migratable_total = _allocation_totals(allocations)
            if recalculate_lines:
                previous_migratable_fte = line.migratable_fte
                line.migratable_fte = (
                    Decimal(migratable_total)
                    if allocations or previous_migratable_fte is not None or action == "lock"
                    else None
                )
                if lines_payload is not None or line.migratable_fte != previous_migratable_fte:
                    changed_lines.append(line)

        manual_migratable_fte = next(
            (entry["migratableFteManual"] for entry in reversed(statement.audit_log or [])
             if isinstance(entry, dict) and "migratableFteManual" in entry),
            False,
        )
        manual_migratable_fte = payload.get("migratableFteManual", manual_migratable_fte)
        if lines_payload is not None and not statement.migratable_fte_confirmed and not manual_migratable_fte:
            statement.migratable_fte = Decimal(sum(int(line.migratable_fte or 0) for line in all_lines))

        if action == "lock":
            if statement.migratable_fte is None or not statement.migratable_fte_confirmed:
                return reject("Manually confirm Migratable FTE before locking the page.")
            confirmed_migratable_fte = Decimal(str(statement.migratable_fte))
            if confirmed_migratable_fte != confirmed_migratable_fte.to_integral_value():
                return reject("Migratable FTE must be a whole number before locking the page.")
            now = timezone.now()
            for line in all_lines:
                line.locked_at = now
                line.locked_by = email
            changed_lines = all_lines
            statement.ambition_fte = Decimal(str(project.fte_number or 0))
            statement.status = "submitted"
            statement.review_required = False
        else:
            statement.status = "draft"
        for line in changed_lines:
            line.save()
        for line_id, allocations in allocation_updates.items():
            ScopeStatementLineAllocation.objects.filter(line_id=line_id).delete()
            ScopeStatementLineAllocation.objects.bulk_create([
                ScopeStatementLineAllocation(line_id=line_id, **allocation)
                for allocation in allocations
            ])
        statement.revision += 1
        audit_entry = {
            "action": action,
            "by": email,
            "at": timezone.now().isoformat(),
            "scope": "page",
            "migratableFte": str(statement.migratable_fte) if statement.migratable_fte is not None else None,
            "migratableFteConfirmed": statement.migratable_fte_confirmed,
        }
        if "migratableFteManual" in payload:
            audit_entry["migratableFteManual"] = payload["migratableFteManual"]
        statement.audit_log.append(audit_entry)
        statement.save()
        statement = _statement_for_project(project)

        return Response(_serialize_statement(project, statement, email))


def _apply_migratable_fte(statement, payload):
    if "migratableFte" in payload:
        value = _number(payload["migratableFte"], "Migratable FTE", allow_none=True, whole=True)
        if value != statement.migratable_fte:
            statement.migratable_fte_confirmed = False
        statement.migratable_fte = value
    if "migratableFteConfirmed" in payload:
        confirmed = payload["migratableFteConfirmed"]
        if not isinstance(confirmed, bool):
            raise ValueError("Migratable FTE confirmation must be true or false.")
        if confirmed and statement.migratable_fte is None:
            raise ValueError("Enter Migratable FTE before confirming.")
        statement.migratable_fte_confirmed = confirmed


def _apply_scope_extensions(statement, payload):
    if "assumptions" in payload:
        value = payload["assumptions"]
        if not isinstance(value, str) or len(value) > 10000:
            raise ValueError("assumptions must be text of at most 10000 characters.")
        statement.assumptions = value.strip()


@api_view(["POST"])
@parser_classes([MultiPartParser, FormParser])
def upload_scope_evidence(request, project_id, job_level=None):
    project = _get_project(project_id)
    if not project:
        return Response({"error": "Project not found."}, status=status.HTTP_404_NOT_FOUND)

    email = _resolve_user_email(request)
    if not email:
        return Response({"error": "Sign in required. Missing SSO email."}, status=status.HTTP_401_UNAUTHORIZED)
    if not _has_scope_statement_access(project, email):
        return _scope_statement_access_denied()
    if not _can_edit_scope_details(project, email):
        return Response({"error": "Only assigned GSC Leaders, the Area POC or a Super Admin can upload Scope evidence."}, status=403)

    if job_level is not None and job_level not in JOB_LEVELS:
        return Response({"error": "Unknown job level."}, status=status.HTTP_404_NOT_FOUND)

    uploaded = request.FILES.get("file")
    if uploaded is None:
        return Response({"error": "No file uploaded."}, status=status.HTTP_400_BAD_REQUEST)
    suffix = Path(uploaded.name).suffix.lower()
    if suffix not in EVIDENCE_EXTENSIONS:
        return Response({"error": "Only PDF, DOCX, MSG and XLSX files are accepted."}, status=status.HTTP_400_BAD_REQUEST)
    if uploaded.size <= 0 or uploaded.size > MAX_EVIDENCE_BYTES:
        return Response({"error": "Evidence file must be between 1 byte and 20 MB."}, status=status.HTTP_400_BAD_REQUEST)

    with transaction.atomic():
        MigrationIntakeSubmission.objects.select_for_update().get(pk=project.pk)
        if blocked := require_write(request, project, "scope-statement", email):
            return blocked
        statement = _statement_for_project(project, for_update=True)
        if statement is None:
            statement = ScopeStatement.objects.create(project=project)
        for level in JOB_LEVELS:
            ScopeStatementLine.objects.get_or_create(statement=statement, job_level=level)
        if "revision" in request.data and str(statement.revision) != str(request.data["revision"]):
            return Response({"error": "Scope Statement changed. Reload before uploading."}, status=409)
        if statement.lines.filter(locked_at__isnull=False).exists():
            return Response({"error": "Unlock the Scope Statement before uploading attachments."}, status=409)

        storage_name = f"{uuid4().hex}{suffix}"
        file_entry = ScopeStatementEvidence(
            statement=statement,
            file_name=uploaded.name,
            file_size=uploaded.size,
            uploaded_by=email,
        )
        file_entry.file.save(storage_name, uploaded, save=False)
        file_entry.save()
        statement.revision += 1
        statement.audit_log.append({
            "action": "attach_attachment",
            "by": email,
            "at": timezone.now().isoformat(),
            "file": uploaded.name,
        })
        statement.save()
        statement = _statement_for_project(project)

    return Response(_serialize_statement(project, statement, email), status=status.HTTP_201_CREATED)


@api_view(["GET"])
def download_scope_evidence(request, project_id, evidence_id):
    email = _resolve_user_email(request)
    if not email:
        return Response({"error": "Sign in required. Missing SSO email."}, status=status.HTTP_401_UNAUTHORIZED)
    project = _get_project(project_id)
    if not project:
        return Response({"error": "Project not found."}, status=status.HTTP_404_NOT_FOUND)
    if not _has_scope_statement_access(project, email):
        return _scope_statement_access_denied()

    try:
        evidence = ScopeStatementEvidence.objects.get(
            pk=evidence_id,
            statement__project=project,
        )
    except ScopeStatementEvidence.DoesNotExist:
        return Response({"error": "Evidence not found."}, status=status.HTTP_404_NOT_FOUND)

    try:
        handle = evidence.file.open("rb")
    except (FileNotFoundError, OSError):
        raise Http404("Evidence file is missing from storage.")
    return FileResponse(handle, as_attachment=True, filename=evidence.file_name)
