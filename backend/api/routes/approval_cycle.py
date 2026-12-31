from django.urls import path

from api.views.approval_cycle import (
    budget_review_access, download_transfer, list_approval_queue, project_approval, project_approval_summary,
    submit_approval_decision,
)
from api.views.fpo_catalogue_requests import decide_fpo_catalogue_batch, decide_fpo_catalogue_request
from api.views.gsc_site_requests import decide_gsc_site_request

urlpatterns = [
    path("budget-review-access/", budget_review_access, name="budget-review-access"),
    path("queue/", list_approval_queue, name="approval-cycle-queue"),
    path("projects/<int:project_id>/transfer/<int:evidence_id>/", download_transfer, name="budget-transfer"),
    path("projects/<int:project_id>/manual/<int:evidence_id>/", download_transfer, {"manual": True}, name="manual-approval"),
    path("projects/<int:project_id>/summary/", project_approval_summary, name="project-approval-summary"),
    path("projects/<int:project_id>/", project_approval, name="project-approval"),
    path("decision/", submit_approval_decision, name="approval-cycle-decision"),
    path("fpo-requests/batch-decision/", decide_fpo_catalogue_batch, name="fpo-catalogue-batch-decision"),
    path("fpo-requests/<int:request_id>/decision/", decide_fpo_catalogue_request, name="fpo-catalogue-request-decision"),
    path("gsc-site-requests/<int:request_id>/decision/", decide_gsc_site_request, name="gsc-site-request-decision"),
]
