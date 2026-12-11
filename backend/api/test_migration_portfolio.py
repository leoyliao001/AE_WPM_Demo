from django.test import TestCase
from django.utils import timezone

from api.models import (
    MigrationIntakeSubmission,
    OpportunityAssessmentScope,
    ProductOwnership,
    ProjectGanttPlan,
    ProjectResources,
)
from api.services.migration_dashboard import build_dashboard_summary, serialize_project_overview


class MigrationPortfolioOverviewTests(TestCase):
    def test_dashboard_summary_handles_project_with_resource_record(self):
        project = MigrationIntakeSubmission.objects.create(
            migration_request_id="PORTFOLIO-RESOURCE-TEST",
            requestor="requestor@example.com",
            project_name="Resource tracking project",
            migration_type="1:1 Transfer",
            migration_type_value="1:1-transfer",
            region="APA",
            function_name="Operations",
            proposed_scope="Resource API test",
            fte_number="12",
        )
        ProjectResources.objects.create(project=project, rows=[], status="draft")

        summary = build_dashboard_summary([project])

        self.assertEqual(summary["totalProjects"], 1)
        self.assertIn("tg_summary", summary)

    def test_overview_exposes_intake_dates_and_resolves_manager_from_area_ownership(self):
        project = MigrationIntakeSubmission.objects.create(
            migration_request_id="PORTFOLIO-TEST",
            requested_date="20 Nov 2026",
            requestor="requestor@example.com",
            project_name="Portfolio project",
            migration_type="1:1 Transfer",
            migration_type_value="1:1-transfer",
            region="APA",
            areas=["SEA"],
            function_name="Operations",
            proposed_scope="Portfolio API test",
            fte_number="12",
            target_start_date="2026-12-01",
            target_end_date="2027-02-01",
        )
        ProductOwnership.objects.create(
            region="APA",
            area="SEA",
            migration_manager="Portfolio Manager",
        )

        result = serialize_project_overview(project)

        self.assertEqual(result["owner"], "Portfolio Manager")
        self.assertEqual(result["targetStartDate"], "2026-12-01")
        self.assertEqual(result["targetEndDate"], "2027-02-01")

    def test_dashboard_gate_summary_uses_live_phase_state(self):
        project = MigrationIntakeSubmission.objects.create(
            migration_request_id="PORTFOLIO-GANTT-TEST",
            requestor="requestor@example.com",
            project_name="Phase tracking project",
            migration_type="1:1 Transfer",
            migration_type_value="1:1-transfer",
            region="APA",
            function_name="Operations",
            proposed_scope="Gantt tracking",
            fte_number="12",
        )
        scope = OpportunityAssessmentScope.objects.create(
            project=project,
            state={},
            locked_at=timezone.now(),
        )
        ProjectGanttPlan.objects.create(
            project=project,
            tasks=[
                {
                    "id": "phase-opportunity-assessment",
                    "name": "Opportunity Assessment",
                    "lifecycleStage": "initiate",
                    "plan": {"startWeek": 1, "endWeek": 2},
                }
            ],
        )

        summary = build_dashboard_summary([project])["tg_summary"][0]
        self.assertEqual(summary["On Time"]["count"], 1)

        scope.locked_at = None
        scope.save(update_fields=["locked_at"])
        summary = build_dashboard_summary([project])["tg_summary"][0]
        self.assertEqual(summary["Update Pending"]["count"], 1)
