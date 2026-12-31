import json
from datetime import date, timedelta
from unittest.mock import patch

from django.test import TestCase

from api.models import (
    MigrationIntakeSubmission,
    MigrationTeam,
    ProjectGanttPlan,
    ProjectPhaseArtefactRisk,
    ProjectPhaseArtefactRiskEvent,
    StakeholderRegistration,
)


class ProjectPhaseRiskTests(TestCase):
    def setUp(self):
        self.project = MigrationIntakeSubmission.objects.create(
            migration_request_id="PHASE-RISK-1",
            requestor="requestor@example.com",
            project_name="Phase Risk",
        )
        self.manager = MigrationTeam.objects.create(role="Manager", email="manager@example.com")
        StakeholderRegistration.objects.create(
            project=self.project,
            assignments={
                "migration_manager": {"personIds": [f"migration-team-{self.manager.pk}"]},
            },
        )
        self.url = f"/api/migration-dashboard/projects/{self.project.pk}/phase-artefact-risk/"
        self.progress_url = f"/api/migration-dashboard/projects/{self.project.pk}/progress/"

    def post_risk(self, payload, email="manager@example.com"):
        return self.client.post(
            self.url,
            data=json.dumps(payload),
            content_type="application/json",
            HTTP_X_USER_EMAIL=email,
        )

    def test_assigned_manager_marks_and_clears_risk_for_only_selected_stage(self):
        response = self.post_risk({
            "stage": "initiating",
            "artefact": "resources",
            "atRisk": True,
            "comment": "Hiring dependencies need escalation.",
        })
        self.assertEqual(response.status_code, 200)

        progress = self.client.get(self.progress_url, HTTP_X_USER_EMAIL="manager@example.com").json()
        items = {
            (stage["id"], item["source"]): item
            for stage in progress["stages"]
            for item in stage["items"]
        }
        self.assertTrue(progress["canManageRisk"])
        self.assertTrue(items[("initiating", "resources")]["manualAtRisk"])
        self.assertEqual(items[("initiating", "resources")]["riskComment"], "Hiring dependencies need escalation.")
        self.assertFalse(items[("closing", "resources")]["manualAtRisk"])
        marked_event = items[("initiating", "resources")]["riskHistory"][0]
        self.assertEqual(marked_event["action"], ProjectPhaseArtefactRiskEvent.MARKED)
        self.assertEqual(marked_event["changedBy"], "manager@example.com")

        viewer_progress = self.client.get(
            self.progress_url,
            HTTP_X_USER_EMAIL="requestor@example.com",
        ).json()
        self.assertFalse(viewer_progress["canManageRisk"])
        viewer_resources = next(
            item
            for stage in viewer_progress["stages"]
            if stage["id"] == "initiating"
            for item in stage["items"]
            if item["source"] == "resources"
        )
        self.assertEqual(viewer_resources["riskHistory"][0]["comment"], "Hiring dependencies need escalation.")

        cleared = self.post_risk({
            "stage": "initiating",
            "artefact": "resources",
            "atRisk": False,
        })
        self.assertEqual(cleared.status_code, 200)
        risk = ProjectPhaseArtefactRisk.objects.get(
            project=self.project,
            stage="initiate",
            artefact_id="resources",
        )
        self.assertFalse(risk.is_at_risk)
        self.assertEqual(risk.comment, "Hiring dependencies need escalation.")
        cleared_progress = self.client.get(
            self.progress_url,
            HTTP_X_USER_EMAIL="requestor@example.com",
        ).json()
        cleared_resources = next(
            item
            for stage in cleared_progress["stages"]
            if stage["id"] == "initiating"
            for item in stage["items"]
            if item["source"] == "resources"
        )
        self.assertFalse(cleared_resources["manualAtRisk"])
        self.assertEqual(cleared_resources["ganttStatus"], "not_started")
        self.assertEqual(
            [entry["action"] for entry in cleared_resources["riskHistory"]],
            [ProjectPhaseArtefactRiskEvent.CLEARED, ProjectPhaseArtefactRiskEvent.MARKED],
        )

    def test_updating_an_active_risk_comment_is_audited(self):
        marked = self.post_risk({
            "stage": "initiating",
            "artefact": "resources",
            "atRisk": True,
            "comment": "Original note.",
        })
        updated = self.post_risk({
            "stage": "initiating",
            "artefact": "resources",
            "atRisk": True,
            "comment": "Revised note.",
        })
        self.assertEqual(marked.status_code, 200)
        self.assertEqual(updated.status_code, 200)
        events = list(ProjectPhaseArtefactRiskEvent.objects.order_by("changed_at", "pk"))
        self.assertEqual(
            [event.action for event in events],
            [ProjectPhaseArtefactRiskEvent.MARKED, ProjectPhaseArtefactRiskEvent.COMMENT_UPDATED],
        )
        self.assertEqual((events[-1].previous_comment, events[-1].comment), ("Original note.", "Revised note."))

    def test_marking_requires_a_comment_and_rejects_gantt(self):
        missing_comment = self.post_risk({
            "stage": "initiating",
            "artefact": "resources",
            "atRisk": True,
            "comment": "   ",
        })
        gantt = self.post_risk({
            "stage": "initiating",
            "artefact": "gantt",
            "atRisk": True,
            "comment": "Not allowed.",
        })
        self.assertEqual(missing_comment.status_code, 400)
        self.assertEqual(gantt.status_code, 400)
        self.assertFalse(ProjectPhaseArtefactRisk.objects.exists())

    def test_unassigned_manager_cannot_edit_but_super_admin_can(self):
        denied = self.post_risk({
            "stage": "initiating",
            "artefact": "resources",
            "atRisk": True,
            "comment": "Unauthorized attempt.",
        }, email="other-manager@example.com")
        self.assertEqual(denied.status_code, 403)
        unassigned_progress = self.client.get(
            self.progress_url,
            HTTP_X_USER_EMAIL="other-manager@example.com",
        ).json()
        self.assertFalse(unassigned_progress["canManageRisk"])

        with patch("api.services.project_phase_risks.is_super_admin", return_value=True):
            allowed = self.post_risk({
                "stage": "initiating",
                "artefact": "resources",
                "atRisk": True,
                "comment": "Admin review.",
            }, email="admin@example.com")
        self.assertEqual(allowed.status_code, 200)

    def test_dashboard_suppresses_date_derived_at_risk_without_manual_mark(self):
        soon = (date.today() + timedelta(days=2)).isoformat()
        ProjectGanttPlan.objects.create(project=self.project, milestones={
            "version": 1,
            "items": {"scope-finalized": {"plan": {"start": date.today().isoformat(), "end": soon}}},
        })
        response = self.client.get(
            "/api/migration-dashboard/health/",
            HTTP_X_USER_EMAIL="requestor@example.com",
        )
        self.assertEqual(response.status_code, 200)
        project = next(row for row in response.json()["projects"] if row["id"] == self.project.pk)
        initiate = next(stage for stage in project["stages"] if stage["id"] == "initiate")
        self.assertEqual(project["health"], "on_track")
        self.assertEqual(initiate["health"], "on_track")
        self.assertFalse(project["manualAtRisk"])

    def test_manual_risk_in_any_stage_overrides_delayed_project_health(self):
        yesterday = (date.today() - timedelta(days=1)).isoformat()
        ProjectGanttPlan.objects.create(project=self.project, milestones={
            "version": 1,
            "items": {"scope-finalized": {"plan": {"start": yesterday, "end": yesterday}}},
        })
        ProjectPhaseArtefactRisk.objects.create(
            project=self.project,
            stage="close_realize_value",
            artefact_id="resources",
            is_at_risk=True,
            comment="Outstanding final resource release.",
        )
        response = self.client.get(
            "/api/migration-dashboard/health/",
            HTTP_X_USER_EMAIL="requestor@example.com",
        )
        self.assertEqual(response.status_code, 200)
        project = next(row for row in response.json()["projects"] if row["id"] == self.project.pk)
        closing = next(stage for stage in project["stages"] if stage["id"] == "close_realize_value")
        self.assertEqual(project["health"], "at_risk")
        self.assertEqual(closing["health"], "at_risk")
        self.assertEqual(closing["manualRisks"][0]["comment"], "Outstanding final resource release.")

