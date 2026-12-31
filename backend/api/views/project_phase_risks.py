from django.db import transaction
from rest_framework.decorators import api_view
from rest_framework.response import Response

from api.models import (
    MigrationIntakeSubmission,
    ProjectPhaseArtefactRisk,
    ProjectPhaseArtefactRiskEvent,
)
from api.permissions.attributes_access import get_request_email, normalize_email
from api.services.project_progress import (
    PHASE_TO_GANTT_STAGE,
    SOURCE_TO_GANTT_ARTEFACT,
    TOLL_GATE_STAGES,
)
from api.services.project_phase_risks import can_manage_phase_risk


PHASE_ARTEFACTS = {
    stage["id"]: {
        source for _label, source in stage["items"] if not source.startswith("gantt:")
    }
    for stage in TOLL_GATE_STAGES
}


@api_view(["POST"])
@transaction.atomic
def project_phase_artefact_risk(request, project_id: int):
    email = normalize_email(get_request_email(request))
    if not email:
        return Response({"error": "Sign in required."}, status=401)

    project = MigrationIntakeSubmission.objects.select_for_update().filter(pk=project_id).first()
    if not project:
        return Response({"error": "Project not found."}, status=404)
    if not can_manage_phase_risk(project, email):
        return Response({"error": "Only this project's Migration Manager or a Super Admin can update risk."}, status=403)

    stage = request.data.get("stage")
    artefact = request.data.get("artefact")
    at_risk = request.data.get("atRisk")
    if (
        not isinstance(stage, str)
        or not isinstance(artefact, str)
        or stage not in PHASE_ARTEFACTS
        or artefact not in PHASE_ARTEFACTS[stage]
    ):
        return Response({"error": "Choose a non-Gantt artefact in a valid project phase."}, status=400)
    if type(at_risk) is not bool:
        return Response({"error": "At Risk must be true or false."}, status=400)

    comment = request.data.get("comment", "")
    if at_risk:
        if not isinstance(comment, str) or not comment.strip() or len(comment.strip()) > 2000:
            return Response({"error": "A comment of up to 2,000 characters is required when marking At Risk."}, status=400)

    gantt_stage = PHASE_TO_GANTT_STAGE[stage]
    gantt_artefact = SOURCE_TO_GANTT_ARTEFACT[artefact]
    risk = ProjectPhaseArtefactRisk.objects.select_for_update().filter(
        project=project,
        stage=gantt_stage,
        artefact_id=gantt_artefact,
    ).first()
    previous_at_risk = bool(risk and risk.is_at_risk)
    previous_comment = risk.comment if risk else ""
    action = None

    if at_risk:
        new_comment = comment.strip()
        if risk is None:
            risk = ProjectPhaseArtefactRisk.objects.create(
                project=project,
                stage=gantt_stage,
                artefact_id=gantt_artefact,
                is_at_risk=True,
                comment=new_comment,
                updated_by=email,
            )
            action = ProjectPhaseArtefactRiskEvent.MARKED
        else:
            if not risk.is_at_risk:
                action = ProjectPhaseArtefactRiskEvent.MARKED
            elif risk.comment != new_comment:
                action = ProjectPhaseArtefactRiskEvent.COMMENT_UPDATED
            if action:
                risk.is_at_risk = True
                risk.comment = new_comment
                risk.updated_by = email
                risk.save(update_fields=["is_at_risk", "comment", "updated_by", "updated_at"])
    elif risk and risk.is_at_risk:
        risk.is_at_risk = False
        risk.updated_by = email
        risk.save(update_fields=["is_at_risk", "updated_by", "updated_at"])
        action = ProjectPhaseArtefactRiskEvent.CLEARED

    if action:
        ProjectPhaseArtefactRiskEvent.objects.create(
            project=project,
            stage=gantt_stage,
            artefact_id=gantt_artefact,
            action=action,
            previous_at_risk=previous_at_risk,
            at_risk=bool(risk and risk.is_at_risk),
            previous_comment=previous_comment,
            comment=risk.comment if risk else "",
            changed_by=email,
        )

    return Response({
        "stage": stage,
        "artefact": artefact,
        "manualAtRisk": bool(risk and risk.is_at_risk),
        "comment": risk.comment if risk else "",
    })
