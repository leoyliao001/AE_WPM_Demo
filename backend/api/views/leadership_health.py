from datetime import date

from django.db.models import Sum
from rest_framework.decorators import api_view
from rest_framework.response import Response

from api.models import MigrationIntakeSubmission, ProjectPhaseArtefactRisk, ScopeStatementLineAllocation
from api.permissions.attributes_access import get_request_email, normalize_email
from api.services.lifecycle_stage import project_lifecycle_status
from api.services.migration_dashboard import _parse_fte, _serialize_assigned_team_people
from api.services.project_stage_health import (
    AT_RISK,
    COMPLETED,
    NOT_PLANNED,
    ON_TRACK,
    apply_phase_artefact_risks,
    at_risk_days,
    project_stage_health,
)
from api.views.stakeholder_registration import _migration_team_people


ROLE_CODES = {
    "gpl": "gpl",
    "gscHead1": "gsc_head_1",
    "wpmFocal": "wpm_focals",
    "manager": "migration_manager",
}


def _role_people(registration, code, options):
    assignment = (registration.assignments or {}).get(code) if registration else None
    if not isinstance(assignment, dict) or assignment.get("notApplicable"):
        return []
    ids = assignment.get("personIds")
    if not isinstance(ids, list):
        return []
    return _serialize_assigned_team_people(registration, options, ids)


@api_view(["GET"])
def leadership_health(request):
    email = normalize_email(get_request_email(request))
    if not email:
        return Response({"error": "Sign in required."}, status=401)

    # The dashboard reports on every platform project; project pages keep their own access rules.
    projects = list(MigrationIntakeSubmission.objects.select_related(
        "stakeholder_registration", "gantt_plan"
    ).order_by("project_name", "pk"))
    risks_by_project = {}
    for risk in ProjectPhaseArtefactRisk.objects.filter(
        project_id__in=[project.pk for project in projects],
        is_at_risk=True,
    ):
        risks_by_project.setdefault(risk.project_id, []).append(risk)
    team_options = {
        "wpm_focals": _migration_team_people("Wpm_Focal"),
        "migration_manager": _migration_team_people("Manager"),
    }
    country_fte_by_project = _country_fte_by_project()
    today = date.today()
    return Response({
        "atRiskDays": at_risk_days(),
        "projects": [
            _project_payload(
                project,
                team_options,
                today,
                country_fte_by_project.get(project.pk, {}),
                risks_by_project.get(project.pk, []),
            )
            for project in projects
        ],
    })


def _country_fte_by_project():
    allocations = (
        ScopeStatementLineAllocation.objects
        .filter(line__statement__status="submitted", line__locked_at__isnull=False)
        .exclude(country="")
        .values("line__statement__project_id", "country")
        .annotate(fte=Sum("migratable_fte"))
    )
    country_fte_by_project = {}
    for allocation in allocations:
        country = allocation["country"].strip()
        if country:
            project_country_fte = country_fte_by_project.setdefault(
                allocation["line__statement__project_id"], {}
            )
            project_country_fte[country] = project_country_fte.get(country, 0) + (allocation["fte"] or 0)
    return country_fte_by_project


def _project_payload(project, team_options, today, country_fte=None, phase_risks=()):
    lifecycle = project_lifecycle_status(project)
    stages = project_stage_health(project, today)
    manual_at_risk = apply_phase_artefact_risks(stages, phase_risks)
    current = next((stage for stage in stages if stage["id"] == lifecycle["lifecycleStage"]), None)
    health = (
        AT_RISK if manual_at_risk
        else COMPLETED if lifecycle["lifecycleCompleted"]
        else current["health"] if current else NOT_PLANNED
    )
    if health == AT_RISK and not manual_at_risk:
        health = ON_TRACK
    return {
        "id": project.pk,
        "project": project.project_name,
        "program": (project.program or "").strip() or project.project_name,
        "products": project.products or [],
        "region": project.region,
        "areas": project.areas or [],
        "countries": project.countries or [],
        "fte": _parse_fte(project.fte_number),
        "countryFte": country_fte or {},
        **lifecycle,
        "health": health,
        "manualAtRisk": manual_at_risk,
        "stages": stages,
        "targetStartDate": project.target_start_date,
        "targetEndDate": project.target_end_date,
        **{
            key: _role_people(getattr(project, "stakeholder_registration", None), code, team_options.get(code, []))
            for key, code in ROLE_CODES.items()
        },
    }
