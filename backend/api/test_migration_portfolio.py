from django.test import TestCase
from django.utils import timezone

from api.models import (
    MigrationIntakeSubmission,
    MigrationTeam,
    OpportunityAssessmentScope,
    ProductOwnership,
    ProjectGanttPlan,
    ProjectResources,
    StakeholderRegistration,
)
from api.services.migration_dashboard import build_dashboard_summary, serialize_project_overview


class LeadershipHealthTests(TestCase):
    url = "/api/migration-dashboard/health/"

    def test_requires_sign_in(self):
        self.assertEqual(self.client.get(self.url).status_code, 401)

    def test_returns_visible_intake_projects_and_saved_stakeholder_roles(self):
        project = MigrationIntakeSubmission.objects.create(
            migration_request_id="HEALTH-VISIBLE",
            requestor="requestor@example.com",
            project_name="Migration One",
            program="  Shared Program  ",
            products=["Ocean", "Air"],
            region="APA",
            areas=["SEA", "NEA"],
            fte_number="12",
            target_start_date="2027-01-01",
            target_end_date="2027-10-31",
        )
        MigrationIntakeSubmission.objects.create(
            migration_request_id="HEALTH-HIDDEN",
            requestor="someone-else@example.com",
            project_name="Hidden project",
            program="Hidden Program",
        )
        MigrationIntakeSubmission.objects.create(
            migration_request_id="HEALTH-LEGACY",
            requestor=project.requestor,
            project_name="Legacy Project",
            program=" ",
        )
        manager = MigrationTeam.objects.create(role="Manager", email="manager@example.com")
        focal = MigrationTeam.objects.create(role="Wpm_Focal", email="focal@example.com")
        StakeholderRegistration.objects.create(
            project=project,
            team_members=[
                {"id": "gpl", "email": "gpl@example.com", "fullName": "Project GPL"},
                {"id": "gsc1", "email": "gsc1@example.com", "fullName": "GSC Lead One"},
                {"id": "gsc2", "email": "gsc2@example.com", "fullName": "GSC Lead Two"},
            ],
            assignments={
                "gpl": {"personIds": ["gpl"]},
                "gsc_leaders": {"personIds": ["gsc1", "gsc2"]},
                "wpm_focals": {"personIds": [f"migration-team-{focal.pk}"]},
                "migration_manager": {"personIds": [f"migration-team-{manager.pk}"]},
            },
        )

        response = self.client.get(self.url, HTTP_X_USER_EMAIL=project.requestor)
        self.assertEqual(response.status_code, 200)
        projects = {row["program"]: row for row in response.json()["projects"]}
        self.assertEqual(set(projects), {"Shared Program", "Legacy Project"})
        self.assertEqual(projects["Legacy Project"]["manager"], [])
        row = projects["Shared Program"]
        self.assertEqual((row["products"], row["region"], row["areas"]), (["Ocean", "Air"], "APA", ["SEA", "NEA"]))
        self.assertEqual((row["fte"], row["targetStartDate"], row["targetEndDate"]), (12, "2027-01-01", "2027-10-31"))
        self.assertEqual(row["gpl"], [{"email": "gpl@example.com", "name": "Project GPL"}])
        self.assertEqual([person["email"] for person in row["gscLead"]], ["gsc1@example.com", "gsc2@example.com"])
        self.assertEqual(row["wpmFocal"][0]["email"], focal.email)
        self.assertEqual(row["manager"][0]["email"], manager.email)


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


class PortfolioAssignmentsTests(TestCase):
    def setUp(self):
        self.focal = MigrationTeam.objects.create(role="Wpm_Focal", email="focal@example.com")
        self.manager = MigrationTeam.objects.create(role="Manager", email="manager@example.com")
        self.project = MigrationIntakeSubmission.objects.create(
            migration_request_id="PORTFOLIO-ASSIGNMENT",
            requestor="requestor@example.com",
            project_name="Assigned project",
            fte_number="8",
        )
        self.registration = StakeholderRegistration.objects.create(
            project=self.project,
            team_members=[{"id": "focal", "fullName": "Focal", "email": self.focal.email}],
            assignments={
                "wpm_focals": {"personIds": ["focal"]},
                "migration_manager": {"personIds": [], "lockedAt": "2026-01-01", "lockedBy": "focal@example.com"},
            },
            page_locked_at=timezone.now(),
        )
        self.url = f"/api/migration-dashboard/projects/{self.project.id}/stakeholder-registration/portfolio-managers/"

    def test_portfolio_uses_saved_assignments_and_personal_scope(self):
        other = MigrationIntakeSubmission.objects.create(
            migration_request_id="PORTFOLIO-UNASSIGNED", requestor="other@example.com",
            project_name="Unassigned project", fte_number="3",
        )
        response = self.client.get("/api/migration-dashboard/projects/?portfolio=1", HTTP_X_USER_EMAIL=self.focal.email)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["isWpmFocal"])
        rows = {row["id"]: row for row in response.data["rows"]}
        self.assertTrue(rows[self.project.id]["isMine"])
        self.assertTrue(rows[self.project.id]["canEditManagers"])
        self.assertTrue(rows[other.id]["isMine"])
        self.assertTrue(rows[other.id]["canEditManagers"])
        self.assertEqual(
            rows[other.id]["migrationManagers"],
            [{"email": self.manager.email, "name": self.manager.email}],
        )
        self.assertEqual(rows[self.project.id]["migrationManagers"], [])
        requestor_view = self.client.get("/api/migration-dashboard/projects/?portfolio=1", HTTP_X_USER_EMAIL="requestor@example.com")
        requestor_row = next(row for row in requestor_view.data["rows"] if row["id"] == self.project.id)
        self.assertTrue(requestor_row["isMine"])
        self.assertFalse(requestor_row["canEditManagers"])

    def test_unsaved_project_defaults_are_visible_and_focal_edits_create_registration(self):
        project = MigrationIntakeSubmission.objects.create(
            migration_request_id="PORTFOLIO-UNSAVED-EDIT",
            requestor="other-requestor@example.com",
            project_name="Unsaved assignment project",
            fte_number="4",
        )
        url = f"/api/migration-dashboard/projects/{project.id}/stakeholder-registration/portfolio-managers/"
        before = self.client.get(
            "/api/migration-dashboard/projects/?portfolio=1",
            HTTP_X_USER_EMAIL=self.focal.email,
        )
        row = next(item for item in before.data["rows"] if item["id"] == project.id)
        self.assertEqual(row["migrationManagers"][0]["email"], self.manager.email)
        self.assertTrue(row["canEditManagers"])
        self.assertEqual(row["stakeholderRevision"], 0)

        updated = self.client.post(
            url,
            {"managerEmails": [self.manager.email], "revision": 0},
            content_type="application/json",
            HTTP_X_USER_EMAIL=self.focal.email,
        )
        self.assertEqual(updated.status_code, 200)
        registration = StakeholderRegistration.objects.get(project=project)
        self.assertIn(f"migration-team-{self.manager.id}", registration.assignments["migration_manager"]["personIds"])
        self.assertIn(f"migration-team-{self.focal.id}", registration.assignments["wpm_focals"]["personIds"])
        self.assertEqual(registration.audit_log[-1]["action"], "portfolio_manager_update")
        stakeholder_view = self.client.get(
            f"/api/migration-dashboard/projects/{project.id}/stakeholder-registration/",
            HTTP_X_USER_EMAIL=self.focal.email,
        )
        self.assertTrue(stakeholder_view.data["saved"])
        self.assertIn(
            f"migration-team-{self.manager.id}",
            stakeholder_view.data["assignments"]["migration_manager"]["personIds"],
        )

    def test_invalid_manager_does_not_create_unsaved_registration(self):
        project = MigrationIntakeSubmission.objects.create(
            migration_request_id="PORTFOLIO-INVALID-UNSAVED",
            requestor="other-requestor@example.com",
            project_name="Invalid assignment project",
        )
        response = self.client.post(
            f"/api/migration-dashboard/projects/{project.id}/stakeholder-registration/portfolio-managers/",
            {"managerEmails": ["unknown@example.com"], "revision": 0},
            content_type="application/json",
            HTTP_X_USER_EMAIL=self.focal.email,
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(StakeholderRegistration.objects.filter(project=project).exists())

    def test_not_applicable_manager_is_not_counted_as_assigned(self):
        self.registration.team_members.append({"id": "manager", "fullName": "Manager", "email": self.manager.email})
        self.registration.assignments["migration_manager"].update({"personIds": ["manager"], "notApplicable": True})
        self.registration.save()
        response = self.client.get("/api/migration-dashboard/projects/?portfolio=1", HTTP_X_USER_EMAIL=self.manager.email)
        row = next(item for item in response.data["rows"] if item["id"] == self.project.id)
        self.assertEqual(row["migrationManagers"], [])
        self.assertFalse(row["isMine"])

    def test_manager_assignment_resolves_from_migration_team_when_not_in_project_members(self):
        self.registration.assignments["migration_manager"]["personIds"] = [f"migration-team-{self.manager.id}"]
        self.registration.save()
        response = self.client.get(
            "/api/migration-dashboard/projects/?portfolio=1",
            HTTP_X_USER_EMAIL=self.manager.email,
        )
        self.assertEqual(response.status_code, 200)
        row = next(item for item in response.data["rows"] if item["id"] == self.project.id)
        self.assertEqual(
            row["migrationManagers"],
            [{"email": self.manager.email, "name": self.manager.email}],
        )
        self.assertTrue(row["isMine"])

        updated = self.client.post(
            self.url,
            {"managerEmails": [], "revision": self.registration.revision},
            content_type="application/json",
            HTTP_X_USER_EMAIL=self.focal.email,
        )
        self.assertEqual(updated.status_code, 200)
        self.registration.refresh_from_db()
        self.assertIn(self.manager.email, self.registration.audit_log[-1]["details"])
        self.assertNotIn("changed from unassigned", self.registration.audit_log[-1]["details"])

    def test_focal_updates_locked_assignment_and_conflicts_are_detected(self):
        response = self.client.post(
            self.url, {"managerEmails": [self.manager.email], "revision": 0},
            content_type="application/json", HTTP_X_USER_EMAIL=self.focal.email,
        )
        self.assertEqual(response.status_code, 200)
        self.registration.refresh_from_db()
        self.assertEqual(self.registration.assignments["migration_manager"]["lockedAt"], "2026-01-01")
        self.assertIsNotNone(self.registration.page_locked_at)
        self.assertEqual(self.registration.revision, 1)
        self.assertEqual(self.registration.audit_log[-1]["action"], "portfolio_manager_update")
        response = self.client.get("/api/migration-dashboard/projects/?portfolio=1", HTTP_X_USER_EMAIL=self.manager.email)
        row = next(item for item in response.data["rows"] if item["id"] == self.project.id)
        self.assertTrue(row["isMine"])
        self.assertEqual(row["migrationManagers"][0]["email"], self.manager.email)
        stale = self.client.post(
            self.url, {"managerEmails": [], "revision": 0},
            content_type="application/json", HTTP_X_USER_EMAIL=self.focal.email,
        )
        self.assertEqual(stale.status_code, 409)
        stale_registration = self.client.post(
            f"/api/migration-dashboard/projects/{self.project.id}/stakeholder-registration/save/",
            {"action": "unlock_page", "revision": 0},
            content_type="application/json", HTTP_X_USER_EMAIL=self.focal.email,
        )
        self.assertEqual(stale_registration.status_code, 409)

    def test_only_assigned_focal_can_change_manager_and_options_are_validated(self):
        payload = {"managerEmails": [self.manager.email], "revision": 0}
        denied = self.client.post(self.url, payload, content_type="application/json", HTTP_X_USER_EMAIL="other@example.com")
        self.assertEqual(denied.status_code, 403)
        invalid = self.client.post(
            self.url, {"managerEmails": ["outsider@example.com"], "revision": 0},
            content_type="application/json", HTTP_X_USER_EMAIL=self.focal.email,
        )
        self.assertEqual(invalid.status_code, 400)
        self.registration.refresh_from_db()
        self.assertEqual(self.registration.revision, 0)
