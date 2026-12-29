import json
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from api.models import (
    LearningCapabilityRecord,
    MigrationIntakeSubmission,
    MigrationTeam,
    ProjectAttributesAccess,
    ProjectPageEditLeaseAudit,
    StakeholderRegistration,
)


class LearningCapabilityTests(TestCase):
    def setUp(self):
        self.project = MigrationIntakeSubmission.objects.create(
            migration_request_id="LD-TEST",
            requested_date="2026-01-01",
            requestor="owner@example.com",
            project_name="L&D test project",
            migration_type="Full",
            migration_type_value="Full migration",
            region="EUR",
            function_name="Finance",
            proposed_scope="Project scope",
            fte_number="1",
        )
        self.manager = MigrationTeam.objects.create(role="Manager", email="manager@example.com")
        StakeholderRegistration.objects.create(
            project=self.project,
            team_members=[{"id": "member-1", "email": "member@example.com"}],
            assignments={
                "migration_manager": {
                    "personIds": [f"migration-team-{self.manager.pk}"],
                    "lockedAt": "2026-01-01",
                },
            },
        )
        self.client = APIClient()
        self.url = f"/api/migration-dashboard/projects/{self.project.pk}/learning-capability/"
        self.lease_url = f"/api/migration-dashboard/projects/{self.project.pk}/edit-lease/learning-capability/"

    def acquire(self):
        response = self.client.post(self.lease_url, {"action": "acquire"}, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        return response.data["token"]

    def state(self):
        return {
            "plans": {"Wave 1": {"start": "2026-01-01", "fdays": "2", "trainer": "Trainer"}},
            "kt": {"Wave 1": {"Order|Create": {"deliveredBy": "Area", "material": "Ready"}}},
            "scores": {"Wave 1": [{"name": "FTE 1", "kt": "90", "foundation": "90"}]},
            "processCount": 1,
        }

    def test_only_assigned_migration_manager_and_super_admin_can_save(self):
        self.client.credentials(HTTP_X_USER_EMAIL="owner@example.com")
        self.assertEqual(self.client.get(self.url).status_code, 200)
        denied = self.client.put(
            self.url,
            {"revision": 0, "state": self.state()},
            format="json",
        )
        self.assertEqual(denied.status_code, 403)

        MigrationTeam.objects.create(role="Manager", email="unassigned@example.com")
        self.client.credentials(HTTP_X_USER_EMAIL="unassigned@example.com")
        unassigned = self.client.put(
            self.url,
            {"revision": 0, "state": self.state()},
            format="json",
        )
        self.assertEqual(unassigned.status_code, 403)

        self.client.credentials(HTTP_X_USER_EMAIL="manager@example.com")
        token = self.acquire()
        saved = self.client.put(
            self.url,
            {"revision": 0, "state": self.state(), "editToken": token},
            format="json",
        )
        self.assertEqual(saved.status_code, 200, saved.data)
        self.assertEqual(saved.data["revision"], 1)
        self.assertEqual(saved.data["state"], self.state())
        self.assertEqual(LearningCapabilityRecord.objects.get(project=self.project).updated_by, "manager@example.com")

    def test_stale_revision_is_rejected_without_overwriting_saved_state(self):
        self.client.credentials(HTTP_X_USER_EMAIL="manager@example.com")
        token = self.acquire()
        first = self.client.put(self.url, {"revision": 0, "state": self.state(), "editToken": token}, format="json")
        self.assertEqual(first.status_code, 200, first.data)
        stale_state = {**self.state(), "plans": {"Wave 2": {}}}
        stale = self.client.put(self.url, {"revision": 0, "state": stale_state, "editToken": token}, format="json")
        self.assertEqual(stale.status_code, 409)
        self.assertEqual(
            LearningCapabilityRecord.objects.get(project=self.project).state,
            self.state(),
        )

    def test_evidence_is_stored_in_media_and_downloaded_through_project_access(self):
        with tempfile.TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root):
                self.client.credentials(HTTP_X_USER_EMAIL="manager@example.com")
                token = self.acquire()
                uploaded = SimpleUploadedFile("training.pdf", b"evidence bytes", content_type="application/pdf")
                response = self.client.put(
                    self.url,
                    {
                        "revision": "0",
                        "state": json.dumps(self.state()),
                        "editToken": token,
                        "evidence": uploaded,
                    },
                    format="multipart",
                )
                self.assertEqual(response.status_code, 200, response.data)
                self.assertEqual(response.data["evidence"]["name"], "training.pdf")
                evidence_url = response.data["evidence"]["url"]
                download = self.client.get(evidence_url)
                self.assertEqual(download.status_code, 200)
                self.assertEqual(b"".join(download.streaming_content), b"evidence bytes")

    def test_shared_attachments_survive_plan_saves_and_download_independently(self):
        self.client.credentials(HTTP_X_USER_EMAIL="manager@example.com")
        token = self.acquire()
        with tempfile.TemporaryDirectory() as media, override_settings(MEDIA_ROOT=media):
            payload = {"state": json.dumps(self.state()), "revision": 0, "editToken": token}
            payload["attachments"] = [SimpleUploadedFile("plan.pdf", body) for body in (b"one", b"two")]
            saved = self.client.put(self.url, payload, format="multipart")
            self.assertEqual(saved.status_code, 200, saved.data)
            self.assertIsNone(saved.data["evidence"])
            self.assertEqual(len(saved.data["attachments"]), 2)
            updated = self.client.put(self.url, {"state": self.state(), "revision": 1, "editToken": token}, format="json")
            self.assertEqual(updated.status_code, 200)
            self.client.credentials(HTTP_X_USER_EMAIL="owner@example.com")
            files = self.client.get(self.url).data["attachments"]
            self.assertEqual(files, saved.data["attachments"])
            for file, body in zip(files, (b"one", b"two")):
                response = self.client.get(file["url"])
                self.assertEqual(b"".join(response.streaming_content), body)
            self.client.credentials(HTTP_X_USER_EMAIL="unassigned@example.com")
            self.assertEqual(self.client.get(files[0]["url"]).status_code, 403)

    def test_invalid_attachment_rejects_entire_batch(self):
        self.client.credentials(HTTP_X_USER_EMAIL="manager@example.com")
        result = self.client.put(self.url, {
            "state": json.dumps(self.state()), "revision": 0, "editToken": self.acquire(),
            "attachments": [SimpleUploadedFile("a.pdf", b"a"), SimpleUploadedFile("b.exe", b"b")],
        }, format="multipart")
        self.assertEqual(result.status_code, 400)
        self.assertFalse(LearningCapabilityRecord.objects.exists())

    def test_invalid_learning_state_is_rejected(self):
        self.client.credentials(HTTP_X_USER_EMAIL="manager@example.com")
        response = self.client.put(
            self.url,
            {"revision": 0, "state": {"plans": []}},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(LearningCapabilityRecord.objects.exists())

    def test_portfolio_readiness_is_derived_from_database_record(self):
        LearningCapabilityRecord.objects.create(project=self.project, state=self.state())
        self.client.credentials(HTTP_X_USER_EMAIL="owner@example.com")
        response = self.client.get("/api/migration-dashboard/resources/")
        self.assertEqual(response.status_code, 200, response.data)
        summary = response.data["rows"][0]["learningSummary"]
        self.assertEqual(summary["stages"], [100, 100, 100, 100, 0])
        self.assertEqual(summary["cohorts"], 1)

    def test_super_admin_can_save(self):
        ProjectAttributesAccess.objects.create(email="admin@example.com", is_super_admin=True)
        self.client.credentials(HTTP_X_USER_EMAIL="admin@example.com")
        token = self.acquire()
        response = self.client.put(
            self.url,
            {"revision": 0, "state": self.state(), "editToken": token},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)

    def test_edit_session_is_exclusive_and_required_for_save(self):
        self.client.credentials(HTTP_X_USER_EMAIL="manager@example.com")
        payload = {"revision": 0, "state": self.state()}
        self.assertEqual(self.client.put(self.url, payload, format="json").status_code, 409)
        token = self.acquire()
        other = APIClient()
        ProjectAttributesAccess.objects.create(email="admin@example.com", is_super_admin=True)
        other.credentials(HTTP_X_USER_EMAIL="admin@example.com")
        self.assertEqual(other.post(self.lease_url, {"action": "acquire"}, format="json").status_code, 423)
        self.assertEqual(other.put(self.url, {**payload, "editToken": token}, format="json").status_code, 409)
        self.assertEqual(self.client.put(self.url, {**payload, "editToken": token}, format="json").status_code, 200)
        self.assertEqual(self.client.post(self.lease_url, {"action": "release", "token": token}, format="json").status_code, 200)
        self.assertEqual(self.client.put(self.url, {**payload, "editToken": token}, format="json").status_code, 409)
        self.assertEqual(other.post(self.lease_url, {"action": "acquire"}, format="json").status_code, 200)

    def test_super_admin_override_requires_reason_and_audits(self):
        self.client.credentials(HTTP_X_USER_EMAIL="manager@example.com")
        token = self.acquire()
        self.assertEqual(self.client.post(self.lease_url, {"action": "override", "reason": "test"}, format="json").status_code, 403)
        ProjectAttributesAccess.objects.create(email="admin@example.com", is_super_admin=True)
        admin = APIClient()
        admin.credentials(HTTP_X_USER_EMAIL="admin@example.com")
        self.assertTrue(admin.get(self.lease_url).data["canOverride"])
        self.assertEqual(admin.post(self.lease_url, {"action": "override", "reason": " "}, format="json").status_code, 400)
        self.assertFalse(ProjectPageEditLeaseAudit.objects.exists())
        self.assertEqual(admin.post(self.lease_url, {"action": "override", "reason": "Resolve conflict"}, format="json").status_code, 200)
        audit = ProjectPageEditLeaseAudit.objects.get()
        self.assertEqual((audit.page, audit.actor_email, audit.previous_owner_email, audit.reason),
                         ("learning-capability", "admin@example.com", "manager@example.com", "Resolve conflict"))
        self.assertEqual(self.client.post(self.lease_url, {"action": "heartbeat", "token": token}, format="json").status_code, 409)
    def test_cohort_plan_completion_per_tab_feeds_gantt_and_locks_cohort(self):
        from api.models import ProjectMilestoneCompletion, ProjectResources
        from api.services.gantt_derived import derived_states

        ProjectResources.objects.create(project=self.project, rows=[
            {"id": "r1", "cohort": "Wave 1"}, {"id": "r2", "cohort": "Wave 2"},
        ])
        self.client.credentials(HTTP_X_USER_EMAIL="manager@example.com")
        token = self.acquire()
        incomplete = {**self.state(), "plans": {"Wave 1": {"start": "2026-01-01", "fdays": "", "trainer": "T"}}}
        self.assertEqual(self.client.put(self.url, {"revision": 0, "state": incomplete, "editToken": token}, format="json").status_code, 200)
        blocked = self.client.put(self.url, {"action": "complete_cohort", "tab": "foundation", "cohort": "Wave 1", "editToken": token}, format="json")
        self.assertEqual(blocked.status_code, 400)
        self.assertIn("Foundational (days)", blocked.data["error"])

        self.assertEqual(self.client.put(self.url, {"revision": 1, "state": self.state(), "editToken": token}, format="json").status_code, 200)
        done = self.client.put(self.url, {"action": "complete_cohort", "tab": "foundation", "cohort": "Wave 1", "editToken": token}, format="json")
        self.assertEqual(done.status_code, 200, done.data)
        self.assertEqual(done.data["completion"]["foundation"]["Wave 1"]["by"], "manager@example.com")
        self.assertEqual(done.data["completion"]["area"], {})

        states = derived_states(self.project, ["Wave 1", "Wave 2"])
        self.assertTrue(states["kt-gsc-training-plan::Wave 1"]["complete"])
        self.assertFalse(states["kt-gsc-training-plan::Wave 2"]["complete"])
        self.assertFalse(states["kt-area-transfer-plan::Wave 1"]["complete"])

        changed = {**self.state(), "plans": {"Wave 1": {"start": "2027-01-01", "fdays": "9", "trainer": "Other"}}}
        saved = self.client.put(self.url, {"revision": done.data["revision"], "state": changed, "editToken": token}, format="json")
        self.assertEqual(saved.status_code, 200, saved.data)
        self.assertEqual(saved.data["state"]["plans"]["Wave 1"]["trainer"], "Trainer")

        area = self.client.put(self.url, {"action": "complete_cohort", "tab": "area", "cohort": "Wave 1", "editToken": token}, format="json")
        self.assertEqual(area.status_code, 200, area.data)
        no_reason = self.client.put(self.url, {"action": "reopen_cohort", "tab": "foundation", "cohort": "Wave 1", "editToken": token}, format="json")
        self.assertEqual(no_reason.status_code, 400)
        reopened = self.client.put(self.url, {"action": "reopen_cohort", "tab": "foundation", "cohort": "Wave 1", "reason": "Trainer changed", "editToken": token}, format="json")
        self.assertEqual(reopened.status_code, 200, reopened.data)
        self.assertNotIn("Wave 1", reopened.data["completion"]["foundation"])
        self.assertIn("Wave 1", reopened.data["completion"]["area"])
        self.assertEqual(reopened.data["completionHistory"][-1]["reason"], "Trainer changed")
        self.assertNotIn("_completionHistory", reopened.data["state"])
        self.assertFalse(ProjectMilestoneCompletion.objects.filter(milestone_id="kt-gsc-training-plan").exists())

    def test_artefact_requires_all_current_cohorts_and_locks_writes_until_unlocked(self):
        from api.models import ProjectResources
        from api.services.gantt_derived import KT_TAB_MILESTONES
        from api.views.project_gantt import _phase_tracker_states

        resources = ProjectResources.objects.create(project=self.project, rows=[{"id": "r1", "cohort": "Wave 1"}])
        self.client.credentials(HTTP_X_USER_EMAIL="manager@example.com")
        token = self.acquire()

        def update(**payload):
            return self.client.put(self.url, {**payload, "editToken": token}, format="json")

        def phase():
            return _phase_tracker_states(self.project)["phase-knowledge-transfer"]

        saved = update(revision=0, state=self.state())
        self.assertEqual(saved.status_code, 200, saved.data)
        revision = saved.data["revision"]
        blocked = update(action="complete_artefact", revision=revision)
        self.assertEqual(blocked.status_code, 400)
        self.assertEqual(len(blocked.data["blockers"]), 4)
        self.assertIn("Wave 1", blocked.data["blockers"][0])
        for tab in KT_TAB_MILESTONES:
            completion = update(action="complete_cohort", tab=tab, cohort="Wave 1")
            self.assertEqual(completion.status_code, 200, completion.data)
        self.assertEqual(phase()["status"], "in_progress")
        revision = completion.data["revision"]
        locked = update(action="complete_artefact", revision=revision)
        self.assertEqual(locked.status_code, 200, locked.data)
        self.assertEqual(locked.data["artefactCompletion"]["by"], "manager@example.com")
        self.assertEqual(phase()["status"], "secured")
        revision = locked.data["revision"]
        self.assertEqual(update(revision=revision, state=self.state()).status_code, 409)
        self.assertEqual(update(action="reopen_cohort", tab="area", cohort="Wave 1", reason="Revise").status_code, 409)

        resources.rows.append({"id": "r2", "cohort": "Wave 2"})
        resources.save(update_fields=["rows"])
        self.assertTrue(phase()["needsReview"])
        self.assertEqual(phase()["status"], "in_progress")
        self.assertEqual(update(action="unlock_artefact", revision=revision).status_code, 400)
        unlocked = update(action="unlock_artefact", revision=revision, reason="New cohort")
        self.assertEqual(unlocked.status_code, 200, unlocked.data)
        self.assertIsNone(unlocked.data["artefactCompletion"])
        self.assertEqual(unlocked.data["completion"], locked.data["completion"])
        self.assertEqual(unlocked.data["completionHistory"][-1]["reason"], "New cohort")
        blocked = update(action="complete_artefact", revision=unlocked.data["revision"])
        self.assertEqual(blocked.status_code, 400)
        self.assertTrue(all(message.startswith("Wave 2:") for message in blocked.data["blockers"]))

    def test_training_scores_complete_per_cohort_and_score_type(self):
        from api.models import ProjectResources
        from api.services.gantt_derived import derived_states

        ProjectResources.objects.create(project=self.project, rows=[
            {"id": "r1", "cohort": "Wave 1"}, {"id": "r2", "cohort": "Wave 1"}, {"id": "r3", "cohort": "Wave 2"},
        ])
        self.client.credentials(HTTP_X_USER_EMAIL="manager@example.com")
        token = self.acquire()
        state = {**self.state(), "scores": {"Wave 1": [{"name": "A", "foundation": "85", "kt": "90"}, {"name": "B", "foundation": "70", "kt": ""}]}}
        self.assertEqual(self.client.put(self.url, {"revision": 0, "state": state, "editToken": token}, format="json").status_code, 200)

        blocked = self.client.put(self.url, {"action": "complete_cohort", "tab": "area-scores", "cohort": "Wave 1", "editToken": token}, format="json")
        self.assertEqual(blocked.status_code, 400)
        self.assertIn("1 / 2 scored", blocked.data["error"])
        gsc = self.client.put(self.url, {"action": "complete_cohort", "tab": "gsc-scores", "cohort": "Wave 1", "editToken": token}, format="json")
        self.assertEqual(gsc.status_code, 200, gsc.data)
        states = derived_states(self.project, ["Wave 1", "Wave 2"])
        self.assertTrue(states["kt-gsc-training-scores::Wave 1"]["complete"])
        self.assertFalse(states["kt-gsc-training-scores::Wave 2"]["complete"])
        self.assertFalse(states["kt-area-training-scores::Wave 1"]["complete"])
        self.assertTrue(states["kt-area-training-scores::Wave 1"]["started"])

        # Completed Foundational scores are locked while KT scores stay editable.
        edited = {**self.state(), "scores": {"Wave 1": [{"name": "A", "foundation": "10", "kt": "90"}, {"name": "B", "foundation": "10", "kt": "88"}]}}
        saved = self.client.put(self.url, {"revision": gsc.data["revision"], "state": edited, "editToken": token}, format="json")
        self.assertEqual(saved.status_code, 200, saved.data)
        self.assertEqual([row["foundation"] for row in saved.data["state"]["scores"]["Wave 1"]], ["85", "70"])
        self.assertEqual(saved.data["state"]["scores"]["Wave 1"][1]["kt"], "88")
        area = self.client.put(self.url, {"action": "complete_cohort", "tab": "area-scores", "cohort": "Wave 1", "editToken": token}, format="json")
        self.assertEqual(area.status_code, 200, area.data)
        self.assertTrue(derived_states(self.project, ["Wave 1"])["kt-area-training-scores::Wave 1"]["complete"])

        reopened = self.client.put(self.url, {"action": "reopen_cohort", "tab": "gsc-scores", "cohort": "Wave 1", "reason": "Rescore", "editToken": token}, format="json")
        self.assertEqual(reopened.status_code, 200, reopened.data)
        states = derived_states(self.project, ["Wave 1"])
        self.assertFalse(states["kt-gsc-training-scores::Wave 1"]["complete"])
        self.assertTrue(states["kt-area-training-scores::Wave 1"]["complete"])

    def test_gsc_scores_can_complete_when_cohort_goes_straight_to_kt(self):
        from api.models import ProjectResources

        ProjectResources.objects.create(project=self.project, rows=[{"id": "r1", "cohort": "Wave 1"}])
        self.client.credentials(HTTP_X_USER_EMAIL="manager@example.com")
        token = self.acquire()
        state = {**self.state(), "plans": {"Wave 1": {"start": "2026-01-01", "fdays": "0", "trainer": "T"}}, "scores": {"Wave 1": [{"name": "A", "foundation": "", "kt": ""}]}}
        self.assertEqual(self.client.put(self.url, {"revision": 0, "state": state, "editToken": token}, format="json").status_code, 200)
        done = self.client.put(self.url, {"action": "complete_cohort", "tab": "gsc-scores", "cohort": "Wave 1", "editToken": token}, format="json")
        self.assertEqual(done.status_code, 200, done.data)