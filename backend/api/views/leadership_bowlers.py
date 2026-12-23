from datetime import date

from rest_framework.decorators import api_view
from rest_framework.response import Response

from api.models import MigrationIntakeSubmission, ProjectResources
from api.permissions.attributes_access import get_request_email, normalize_email
from api.services.project_artefacts import AREA_FIELDS, scope_source, visible_resource_projects
from api.views.scope_statement import _has_scope_statement_access


def _saved_date(value):
    if not isinstance(value, str) or len(value) != 10:
        return None
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        return None
    return parsed if parsed.isoformat() == value else None


def _dimension(values, multiple, missing):
    labels = {value.strip() for value in (values or []) if isinstance(value, str) and value.strip()}
    if len(labels) == 1:
        return next(iter(labels))
    return multiple if labels else missing


def _project_report(project, rows, capacity, year):
    positions = [
        (row, _saved_date(row.get("tentativeDoj")), _saved_date(row.get("actualDoj")))
        for row in rows
    ]
    scheduled = sum(tentative is not None for _, tentative, _ in positions)
    overbooked = capacity is not None and scheduled > capacity
    plan_available = capacity is not None and not overbooked
    cohorts = {}
    for row, tentative, actual in positions:
        cohort = (row.get("cohort") or "").strip() or None
        has_actual = actual is not None and bool((row.get("apmmId") or "").strip())
        release = _saved_date(row.get("releaseDate"))
        has_deletion = release is not None and release.year == year and all(
            isinstance(row.get(field), str) and row[field].strip() for field in AREA_FIELDS
        )
        in_year = (tentative and tentative.year == year) or (has_actual and actual.year == year) or has_deletion
        if not in_year and tentative is not None:
            continue
        bucket = cohorts.setdefault(cohort, {
            "cohort": cohort, "planned": [0] * 12 if plan_available else None,
            "actual": [0] * 12, "areaPidDeletion": [0] * 12,
        })
        if plan_available and tentative and tentative.year == year:
            bucket["planned"][tentative.month - 1] += 1
        if has_actual and actual.year == year:
            bucket["actual"][actual.month - 1] += 1
        if has_deletion:
            bucket["areaPidDeletion"][release.month - 1] += 1

    return {
        "id": project.pk,
        "name": project.project_name,
        "requestId": project.migration_request_id,
        "product": _dimension(project.products, "Multiple products", "No product"),
        "region": project.region or "No region",
        "area": _dimension(project.areas, "Multiple areas", "No area"),
        "planStatus": "overbooked" if overbooked else "ready" if plan_available else "unavailable",
        "unscheduled": capacity - scheduled if plan_available else None,
        "excessScheduled": scheduled - capacity if overbooked else None,
        "cohorts": sorted(cohorts.values(), key=lambda item: (item["cohort"] is None, (item["cohort"] or "").casefold())),
    }


@api_view(["GET"])
def leadership_bowlers(request):
    email = normalize_email(get_request_email(request))
    if not email:
        return Response({"error": "Sign in required."}, status=401)

    raw_year = request.query_params.get("year", "")
    if len(raw_year) != 4 or not raw_year.isascii() or not raw_year.isdecimal() or not int(raw_year):
        return Response({"error": "Provide a valid four-digit reporting year."}, status=400)
    year = int(raw_year)

    projects = MigrationIntakeSubmission.objects.select_related("resources", "scope_statement").prefetch_related("scope_statement__lines")
    projects = visible_resource_projects(projects, email)

    reports = []
    for project in projects.order_by("project_name", "pk"):
        try:
            rows = project.resources.rows
        except ProjectResources.DoesNotExist:
            rows = []
        capacity = scope_source(project)["population"] if _has_scope_statement_access(project, email) else None
        if not rows and capacity is None:
            continue
        report = _project_report(project, rows, capacity, year)
        if report["cohorts"] or report["unscheduled"] or report["excessScheduled"]:
            reports.append(report)
    return Response({"projects": reports})
