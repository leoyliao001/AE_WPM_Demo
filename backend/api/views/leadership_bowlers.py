from datetime import date

from rest_framework.decorators import api_view
from rest_framework.response import Response

from api.models import MigrationIntakeSubmission, ProjectResources
from api.permissions.attributes_access import get_request_email, normalize_email
from api.services.gantt_milestones import hypercare_exit_dates, resource_rows_with_planned_doj
from api.services.resource_cohorts import resource_cohort_rows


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


def _project_report(project, rows, year):
    cohorts = {}
    names = list(dict.fromkeys((row.get("cohort") or "").strip() for row in rows if (row.get("cohort") or "").strip()))
    exits = {
        name or None: (_saved_date(end), _saved_date(completed))
        for name, (end, completed) in hypercare_exit_dates(project, names).items()
    } if names else {}
    for row in rows:
        cohort = (row.get("cohort") or "").strip() or None
        exit_plan, exit_actual = exits.get(cohort, (None, None))
        planned = _saved_date(row.get("plannedDoj"))
        actual = _saved_date(row.get("actualDoj"))
        release = _saved_date(row.get("releaseDate"))
        has_deletion = release is not None and release.year == year and all(
            isinstance(row.get(field), str) and row[field].strip() for field in ("areaPid", "areaApmmId")
        )
        has_plan = planned is not None and planned.year == year
        has_actual = actual is not None and actual.year == year
        has_exit_plan = exit_plan is not None and exit_plan.year == year
        has_exit_actual = exit_actual is not None and exit_actual.year == year
        if not (has_plan or has_actual or has_deletion or has_exit_plan or has_exit_actual):
            continue
        bucket = cohorts.setdefault(cohort, {
            "cohort": cohort, "planned": [0] * 12,
            "actual": [0] * 12, "areaPidDeletion": [0] * 12,
            "hypercarePlanned": [0] * 12, "hypercareActual": [0] * 12,
        })
        if has_plan:
            bucket["planned"][planned.month - 1] += 1
        if has_actual:
            bucket["actual"][actual.month - 1] += 1
        if has_exit_plan:
            bucket["hypercarePlanned"][exit_plan.month - 1] += 1
        if has_exit_actual:
            bucket["hypercareActual"][exit_actual.month - 1] += 1
        if has_deletion:
            bucket["areaPidDeletion"][release.month - 1] += 1

    return {
        "id": project.pk,
        "name": project.project_name,
        "requestId": project.migration_request_id,
        "product": _dimension(project.products, "Multiple products", "No product"),
        "region": project.region or "No region",
        "area": _dimension(project.areas, "Multiple areas", "No area"),
        "countries": project.countries or [],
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

    projects = MigrationIntakeSubmission.objects.select_related("resources", "gantt_plan", "baseline_kpis").only(
        "project_name", "migration_request_id", "products", "region", "areas", "countries", "created_at",
        "resources__rows", "resources__use_custom_cohorts", "gantt_plan__milestones", "gantt_plan__tasks",
        "baseline_kpis__state",
    )

    reports = []
    for project in projects.order_by("project_name", "pk"):
        try:
            rows = resource_rows_with_planned_doj(
                resource_cohort_rows(project.resources), getattr(project, "gantt_plan", None)
            )
        except ProjectResources.DoesNotExist:
            rows = []
        reports.append(_project_report(project, rows, year))
    return Response({"projects": reports})
