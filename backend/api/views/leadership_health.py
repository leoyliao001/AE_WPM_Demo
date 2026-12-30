from datetime import date

from rest_framework.decorators import api_view
from rest_framework.response import Response

from api.models import MigrationIntakeSubmission
from api.permissions.attributes_access import get_request_email, normalize_email
from api.services.lifecycle_stage import project_lifecycle_status
from api.services.migration_dashboard import _parse_fte, _serialize_assigned_team_people
from api.services.project_stage_health import COMPLETED, NOT_PLANNED, at_risk_days, project_stage_health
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
    projects = MigrationIntakeSubmission.objects.select_related("stakeholder_registration", "gantt_plan")
    team_options = {
        "wpm_focals": _migration_team_people("Wpm_Focal"),
        "migration_manager": _migration_team_people("Manager"),
    }
    today = date.today()
    return Response({
        "atRiskDays": at_risk_days(),
        "projects": [_project_payload(project, team_options, today) for project in projects.order_by("project_name", "pk")],
    })


def _project_payload(project, team_options, today):
    lifecycle = project_lifecycle_status(project)
    stages = project_stage_health(project, today)
    current = next((stage for stage in stages if stage["id"] == lifecycle["lifecycleStage"]), None)
    return {
        "id": project.pk,
        "project": project.project_name,
        "program": (project.program or "").strip() or project.project_name,
        "products": project.products or [],
        "region": project.region,
        "areas": project.areas or [],
        "countries": project.countries or [],
        "fte": _parse_fte(project.fte_number),
        **lifecycle,
        "health": COMPLETED if lifecycle["lifecycleCompleted"] else current["health"] if current else NOT_PLANNED,
        "stages": stages,
        "targetStartDate": project.target_start_date,
        "targetEndDate": project.target_end_date,
        **{
            key: _role_people(getattr(project, "stakeholder_registration", None), code, team_options.get(code, []))
            for key, code in ROLE_CODES.items()
        },
    }
