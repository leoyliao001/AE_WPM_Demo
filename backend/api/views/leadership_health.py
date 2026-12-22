from rest_framework.decorators import api_view
from rest_framework.response import Response

from api.models import MigrationIntakeSubmission
from api.permissions.attributes_access import get_request_email, normalize_email
from api.services.lifecycle_stage import project_lifecycle_status
from api.services.migration_dashboard import _parse_fte, _serialize_assigned_team_people
from api.services.project_artefacts import visible_resource_projects
from api.views.stakeholder_registration import _migration_team_people


ROLE_CODES = {
    "gpl": "gpl",
    "gscLead": "gsc_leaders",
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

    projects = visible_resource_projects(
        MigrationIntakeSubmission.objects.select_related("stakeholder_registration"), email
    )
    team_options = {
        "wpm_focals": _migration_team_people("Wpm_Focal"),
        "migration_manager": _migration_team_people("Manager"),
    }
    return Response({
        "projects": [
            {
                "id": project.pk,
                "project": project.project_name,
                "program": (project.program or "").strip() or project.project_name,
                "products": project.products or [],
                "region": project.region,
                "areas": project.areas or [],
                "fte": _parse_fte(project.fte_number),
                **project_lifecycle_status(project),
                "targetStartDate": project.target_start_date,
                "targetEndDate": project.target_end_date,
                **{
                    key: _role_people(getattr(project, "stakeholder_registration", None), code, team_options.get(code, []))
                    for key, code in ROLE_CODES.items()
                },
            }
            for project in projects.order_by("project_name", "pk")
        ],
    })
