from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from rest_framework.test import APIClient
from api.models import ProjectAttributesAccess

from api.models import (
    MigrationIntakeSubmission,
    MigrationTeam,
    OpportunityAssessment,
    OpportunityAssessmentScope,
    StakeholderRegistration,
)
from api.test_page_edit_helpers import PageEditTestMixin
from api.views.opportunity_task_scope import _catalogue, opportunity_status
from api.views.project_gantt import _phase_tracker_states


class OpportunityTaskScopeTests(PageEditTestMixin, TestCase):
    edit_page = "opportunity-assessment"

    def setUp(self):
        self.project = MigrationIntakeSubmission.objects.create(
            migration_request_id="OA-SCOPE-TEST", requested_date="2026-11-02", requestor="owner@example.com",
            project_name="Scope test", migration_type="1:1 Transfer", migration_type_value="1:1-transfer",
            region="APA", areas=["SEA"], countries=["Singapore", "Malaysia"],
            function_name="CX", products=["LCL"], proposed_scope="Test", fte_number="1",
        )
        self.client = APIClient()
        self.client.credentials(HTTP_X_USER_EMAIL=self.project.requestor)
        self.url = f"/api/migration-dashboard/projects/{self.project.pk}/opportunity-assessment/task-scope/"

    def row(self, ref=0, row_id="t1"):
        item = _catalogue()[ref]
        return {"id": row_id, "ref": ref, "ctry": "Singapore; Malaysia",
                "p": item[0], "l1": item[1], "l2": item[2], "l3": item[3], "l4": item[4],
                "task": "Task", "desc": "Details", "cx": "High", "sop": "Y", "freq": "Daily",
                "uom": "Cases", "vol": "400", "tpu": "2", "hrs": 140, "mgsc": "Yes", "exc": "Language Barrier"}

    def save(self, state, revision=0, **extra):
        return self.edit_post(self.url, {
            "migration_request_id": self.project.migration_request_id,
            "state": state, "revision": revision, **extra,
        })

    def complete_as_admin(self, state, revision=0):
        self.client.credentials(HTTP_X_USER_EMAIL="admin@localhost")
        try:
            return self.save(state, revision=revision, action="lock")
        finally:
            self.client.credentials(HTTP_X_USER_EMAIL=self.project.requestor)

    def test_first_load_has_unlocked_permissions_without_creating_a_record(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["revision"], 0)
        self.assertEqual(response.data["lockedAt"], "")
        self.assertEqual(response.data["lockedBy"], "")
        self.assertEqual(response.data["unlockHistory"], [])
        self.assertTrue(response.data["permissions"]["edit"])
        self.assertFalse(response.data["permissions"]["lock"])
        self.assertFalse(response.data["permissions"]["unlock"])
        self.assertEqual(response.data["migrationManagerEmails"], [])
        self.assertFalse(OpportunityAssessmentScope.objects.exists())

    def test_round_trip_both_modes_and_sync_active_rows(self):
        state = {"cat": [self.row(0, "c0")], "task": [self.row(1)], "seq": 2, "mode": "task"}
        response = self.save(state)
        self.assertEqual(response.status_code, 200, response.data)
        row = OpportunityAssessment.objects.get()
        self.assertEqual(row.fte_calculation, "2.0000")
        self.assertEqual(row.business_criticality, "High")
        self.assertEqual(row.scope_details["exc"], "")
        self.assertEqual(row.scope_details["ctry"], "Singapore; Malaysia")
        loaded = self.client.get(self.url).data
        self.assertEqual(loaded["state"]["task"][0]["desc"], "Details")
        self.assertEqual(len(loaded["state"]["cat"]), 1)
        loaded["state"]["mode"] = "cat"
        response = self.save(loaded["state"], revision=1)
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(OpportunityAssessment.objects.count(), 1)
        self.assertEqual(OpportunityAssessment.objects.get().scope_details["method"], "cat")
        self.assertEqual(len(response.data["state"]["task"]), 1)

    def test_invalid_upload_is_atomic_and_wrong_project_is_rejected(self):
        state = {"cat": None, "task": [self.row()], "seq": 2, "mode": "task"}
        response = self.save(state, migration_request_id="ANOTHER-PROJECT")
        self.assertEqual(response.status_code, 400)
        state["task"][0]["vol"] = "NaN"
        self.assertEqual(self.save(state).status_code, 400)
        self.assertFalse(OpportunityAssessmentScope.objects.exists())
        self.assertFalse(OpportunityAssessment.objects.exists())

    def test_complete_catalogue_can_be_saved_without_truncation(self):
        rows = [self.row(index, f"c{index}") for index in range(len(_catalogue()))]
        state = {"cat": rows, "task": [], "seq": 1, "mode": "cat"}
        response = self.save(state)
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(OpportunityAssessment.objects.count(), len(_catalogue()))
        self.assertEqual(self.save(response.data["state"], revision=1).status_code, 200)
        self.assertEqual(OpportunityAssessment.objects.count(), len(_catalogue()))

    def test_intake_product_alias_preserves_display_name(self):
        self.project.products = ["General LCL"]
        self.project.save()
        intake = self.client.get(self.url).data["intake"]
        self.assertEqual(intake["product"], "General LCL")
        self.assertEqual(intake["catalogue_products"], ["LCL"])

    def test_scope_returns_the_project_area_fpo_email(self):
        StakeholderRegistration.objects.create(
            project=self.project,
            team_members=[
                {"id": "fpo-person", "fullName": "Area FPO", "email": "area-fpo@example.com"}
            ],
            assignments={"fpo": {"personIds": ["fpo-person"]}},
        )

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["fpo_approver_email"], "area-fpo@example.com")

    def test_scope_owner_tracks_saved_directory_manager_without_team_membership(self):
        manager = MigrationTeam.objects.create(role="Manager", email="manager@example.com")
        registration = StakeholderRegistration.objects.create(project=self.project, assignments={})
        self.assertEqual(self.client.get(self.url).data["intake"]["owner"], "")
        registration.assignments = {"migration_manager": {"personIds": [f"migration-team-{manager.pk}"]}}
        registration.save()
        self.assertEqual(self.client.get(self.url).data["intake"]["owner"], manager.email)
        response = self.save({"cat": [], "task": [self.row()], "seq": 2, "mode": "task"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(OpportunityAssessment.objects.get().owner, manager.email)

    def test_scope_returns_saved_assigned_migration_manager_emails(self):
        registration = StakeholderRegistration.objects.create(
            project=self.project,
            team_members=[
                {"id": "manager-1", "email": "Manager1@Example.com", "fullName": "First Manager"},
                {"id": "manager-2", "email": "manager2@example.com"},
                {"id": "other", "email": "other@example.com"},
            ],
            assignments={"migration_manager": {"personIds": ["manager-1", "manager-2", "manager-1"]}},
        )

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["migrationManagerEmails"], ["manager1@example.com", "manager2@example.com"])
        self.assertEqual(response.data["intake"]["owner"], "First Manager, manager2@example.com")
        self.client.credentials(HTTP_X_USER_EMAIL="manager1@example.com")
        self.assertEqual(self.client.get(self.url).data["migrationManagerEmails"], response.data["migrationManagerEmails"])

        registration.assignments = {"migration_manager": {"personIds": ["manager-2"]}}
        registration.save()
        self.client.credentials(HTTP_X_USER_EMAIL=self.project.requestor)
        self.assertEqual(self.client.get(self.url).data["migrationManagerEmails"], ["manager2@example.com"])

    def test_country_and_duplicate_validation(self):
        state = {"cat": None, "task": [self.row()], "seq": 2, "mode": "task"}
        state["task"][0]["ctry"] = "Denmark"
        self.assertEqual(self.save(state).status_code, 400)
        state["task"] = [self.row(), self.row()]
        self.assertEqual(self.save(state).status_code, 400)

    def test_catalogue_groups_keep_independent_country_sheets(self):
        groups = [
            {"id": "group_1", "label": "Group 1", "countries": ["Singapore"], "rows": [self.row(0, "g1_0")]},
            {"id": "group_2", "label": "Malaysia", "countries": ["Malaysia"], "rows": [self.row(1, "g2_1")]},
        ]
        state = {
            "cat": groups[0]["rows"],
            "catGroups": groups,
            "activeCatGroup": "group_1",
            "catGroupSeq": 2,
            "task": [],
            "seq": 1,
            "mode": "cat",
        }
        response = self.save(state)
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(OpportunityAssessment.objects.count(), 2)
        self.assertEqual(response.data["state"]["catGroups"][1]["rows"][0]["ctry"], "Malaysia")

        state = response.data["state"]
        state["catGroups"] = state["catGroups"][:1]
        state["activeCatGroup"] = "group_1"
        response = self.save(state, revision=1)
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(OpportunityAssessment.objects.count(), 1)
        self.assertEqual(OpportunityAssessment.objects.get().scope_details["row_id"], "g1_0")

    def test_catalogue_country_options_include_all_countries_for_selected_area(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertIn("Indonesia", response.data["intake"]["catalogue_countries"])
        self.assertNotIn("Indonesia", response.data["intake"]["countries"])

    def test_stale_save_cannot_overwrite_and_delete_is_persisted(self):
        state = {"cat": None, "task": [self.row()], "seq": 2, "mode": "task"}
        self.assertEqual(self.save(state).status_code, 200)
        state["task"] = []
        self.assertEqual(self.save(state).status_code, 409)
        self.assertEqual(OpportunityAssessment.objects.count(), 1)
        self.assertEqual(self.save(state, revision=1).status_code, 200)
        self.assertEqual(OpportunityAssessment.objects.count(), 0)
        self.assertEqual(self.client.get(self.url).data["state"]["task"], [])

    def test_legacy_rows_are_preserved_on_first_load(self):
        OpportunityAssessment.objects.create(migration_request_id=self.project.migration_request_id,
                                             product="Legacy", task_name="Existing task", l3="Legacy L3", upstream="Original upstream", sop_iop_exists="Yes")
        response = self.client.get(self.url)
        self.assertEqual(response.data["state"]["mode"], "task")
        self.assertEqual(response.data["state"]["task"][0]["sop"], "Y")
        state = response.data["state"]
        state["task"][0]["exc"] = "Legal Issues"
        self.assertEqual(self.save(state).status_code, 200)
        self.assertEqual(OpportunityAssessment.objects.get().task_name, "Existing task")
        state["cat"] = [self.row(0, "c0")]
        state["mode"] = "cat"
        self.assertEqual(self.save(state, revision=1).status_code, 200)
        state["mode"] = "task"
        self.assertEqual(self.save(state, revision=2).status_code, 200)
        self.assertEqual(OpportunityAssessment.objects.get().upstream, "Original upstream")

    def test_removed_location_is_ignored_and_project_site_is_retained(self):
        self.project.default_location_strategies = ["Manila"]
        self.project.save(update_fields=["default_location_strategies"])
        state = {"cat": None, "task": [self.row()], "seq": 2, "mode": "task"}
        state["task"][0]["loc"] = "Obsolete location"

        response = self.save(state)

        self.assertEqual(response.status_code, 200, response.data)
        self.assertNotIn("loc", response.data["state"]["task"][0])
        assessment = OpportunityAssessment.objects.get()
        self.assertEqual(assessment.gsc_site, "Manila")
        self.assertNotIn("loc", assessment.scope_details)
        self.assertNotIn("location", [field.name for field in assessment._meta.fields])

    def test_access_control_and_project_isolation(self):
        self.client.credentials(HTTP_X_USER_EMAIL="other@example.com")
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.assertEqual(self.save({}).status_code, 403)
        self.client.credentials()
        self.assertEqual(self.client.get(self.url).status_code, 401)
        self.client.credentials(HTTP_X_USER_EMAIL=self.project.requestor)
        OpportunityAssessment.objects.create(migration_request_id="OTHER", task_name="Other task")
        self.assertEqual(self.client.get(self.url).data["state"]["task"], [])

    def test_incomplete_draft_saves_but_lock_requires_all_fields(self):
        state = {"cat": None, "task": [self.row()], "seq": 2, "mode": "task"}
        state["task"][0].update({"desc": "", "vol": "0", "mgsc": "No", "exc": ""})
        saved = self.save(state)
        self.assertEqual(saved.status_code, 200)
        self.assertEqual(OpportunityAssessment.objects.count(), 1)
        message = saved.data["blockers"][0]["message"]
        for expected in ("Row 1", "Task Description", "Volume must be greater than 0", "Exceptions"):
            self.assertIn(expected, message)
        self.assertEqual(self.save(saved.data["state"], revision=1, action="lock").status_code, 403)
        rejected = self.complete_as_admin(saved.data["state"], revision=1)
        self.assertEqual(rejected.status_code, 400)
        self.assertEqual(rejected.data["blockers"], saved.data["blockers"])
        scope = OpportunityAssessmentScope.objects.get(project=self.project)
        self.assertIsNone(scope.locked_at)
        self.assertEqual(scope.revision, 1)

    def test_productive_hours_defaults_to_zero_and_controls_task_fte_and_lock(self):
        ref = next(index for index, item in enumerate(_catalogue()) if all(item[i] for i in (0, 1, 2, 3, 4, 6)))
        task = self.row(ref)
        task.pop("hrs")
        state = {"cat": None, "task": [task], "seq": 2, "mode": "task"}
        saved = self.save(state)
        self.assertEqual(saved.status_code, 200, saved.data)
        self.assertEqual(saved.data["state"]["task"][0]["hrs"], "0")
        self.assertEqual(OpportunityAssessment.objects.get().fte_calculation, "")
        rejected = self.complete_as_admin(saved.data["state"], revision=1)
        self.assertEqual(rejected.status_code, 400)
        self.assertIn("Productive hrs / FTE / month must be greater than 0", rejected.data["blockers"][0]["message"])

        task["hrs"] = "-1"
        self.assertEqual(self.save(state, revision=1).status_code, 400)
        task["hrs"] = "112.5"
        locked = self.complete_as_admin(state, revision=1)
        self.assertEqual(locked.status_code, 200, locked.data)
        self.assertTrue(locked.data["lockedAt"])
        row = OpportunityAssessment.objects.get()
        self.assertEqual(row.scope_details["hrs"], "112.5")
        self.assertEqual(row.fte_calculation, "2.4889")

    def test_lock_unlock_and_shared_phase_status(self):
        ref = next(index for index, item in enumerate(_catalogue()) if all(item[i] for i in (0, 1, 2, 3, 4, 6)))
        state = {"cat": None, "task": [self.row(ref)], "seq": 2, "mode": "task"}
        phase = lambda: _phase_tracker_states(self.project)["phase-opportunity-assessment"]["status"]
        self.assertEqual(phase(), "not_started")
        saved = self.save(state)
        self.assertEqual(saved.data["blockers"], [])
        self.assertEqual(phase(), "in_progress")
        locked = self.complete_as_admin(saved.data["state"], revision=1)
        self.assertEqual(locked.status_code, 200, locked.data)
        self.assertEqual(phase(), "secured")
        self.assertEqual(self.complete_as_admin(locked.data["state"], revision=2).status_code, 409)
        legacy = f"/api/migration-dashboard/projects/{self.project.pk}/opportunity-assessment/"
        row_id = OpportunityAssessment.objects.get().pk
        self.assertEqual(self.edit_post(f"{legacy}data/", {"uniqueData": [{"id": row_id}]}).status_code, 409)
        self.assertEqual(self.edit_request("delete", f"{legacy}data/delete/", {"removedIds": [row_id]}).status_code, 409)
        upload = SimpleUploadedFile("test.xlsx", b"test")
        with patch("api.views.opportunity_assessment.parse_opportunity_workbook", return_value={"rows": [{"migration_request_id": self.project.migration_request_id}], "errors": []}):
            self.assertEqual(self.edit_post(f"{legacy}upload/", {"file": upload}, format="multipart").status_code, 409)
        self.assertEqual(OpportunityAssessment.objects.count(), 1)
        self.client.credentials(HTTP_X_USER_EMAIL="admin@localhost")
        unlocked = self.edit_post(self.url, {
            "migration_request_id": self.project.migration_request_id, "revision": 2,
            "action": "unlock", "reason": "Correction",
        })
        self.assertEqual(unlocked.status_code, 200)
        self.assertEqual(phase(), "in_progress")
        self.assertEqual(OpportunityAssessment.objects.count(), 1)
        self.assertEqual(unlocked.data["unlockHistory"][-1]["reason"], "Correction")

    def test_catalogue_checks_every_country_group_and_empty_mode_cannot_lock(self):
        empty = self.complete_as_admin({"mode": "task", "task": [], "cat": None, "seq": 1})
        self.assertEqual(empty.status_code, 400)
        self.assertIn("at least one", empty.data["blockers"][0]["message"])
        groups = [
            {"id": "g1", "label": "Singapore", "countries": ["Singapore"], "rows": [self.row(0, "g1_0")]},
            {"id": "g2", "label": "Malaysia", "countries": ["Malaysia"], "rows": [self.row(1, "g2_1")]},
        ]
        groups[1]["rows"][0]["desc"] = ""
        groups[1]["rows"][0]["hrs"] = "0"
        state = {"mode": "cat", "cat": groups[0]["rows"], "catGroups": groups,
                 "activeCatGroup": "g1", "task": [], "seq": 1}
        response = self.complete_as_admin(state)
        self.assertEqual(response.status_code, 400)
        self.assertTrue(any("Malaysia - Row 1" in issue["message"] and "Task Description" in issue["message"] for issue in response.data["blockers"]))
        self.assertTrue(any("Malaysia - Row 1" in issue["message"] and "Productive hrs / FTE / month" in issue["message"] for issue in response.data["blockers"]))

    def test_assigned_manager_can_complete_saved_draft_but_cannot_change_it(self):
        email = "manager@example.com"
        StakeholderRegistration.objects.create(
            project=self.project,
            team_members=[{"id": "manager", "email": email, "fullName": "Manager"}],
            assignments={"migration_manager": {"personIds": ["manager"]}},
        )
        ref = next(index for index, item in enumerate(_catalogue()) if all(item[i] for i in (0, 1, 2, 3, 4, 6)))
        state = {"cat": None, "task": [self.row(ref)], "seq": 2, "mode": "task"}
        saved = self.save(state)
        self.assertEqual(saved.status_code, 200, saved.data)
        self.client.credentials(HTTP_X_USER_EMAIL=email)
        lease_url = f"/api/migration-dashboard/projects/{self.project.pk}/edit-lease/opportunity-assessment/"
        self.assertTrue(self.client.get(lease_url).data["canEdit"])
        permissions = self.client.get(self.url).data["permissions"]
        self.assertTrue(permissions["lock"])
        self.assertFalse(permissions["edit"])
        state["task"][0]["desc"] = "Unsaved manager change"
        self.assertEqual(self.save(state, revision=1).status_code, 403)
        completed = self.save(state, revision=1, action="lock")
        self.assertEqual(completed.status_code, 200, completed.data)
        self.assertEqual(completed.data["lockedBy"], email)
        self.assertEqual(completed.data["state"]["task"][0]["desc"], "Details")
        self.assertEqual(OpportunityAssessment.objects.get().task_description, "Details")

    def test_untouched_generated_catalogue_does_not_start_assessment(self):
        item = _catalogue()[0]
        row = {"ref": 0, "task": item[8] or "", "tpu": item[7] or ""}
        scope = OpportunityAssessmentScope(project=self.project, state={
            "mode": "cat", "catGroups": [{"label": "Singapore", "rows": [row]}],
        })
        self.assertEqual(opportunity_status(scope), "not_started")
        row["cx"] = "High"
        self.assertEqual(opportunity_status(scope), "in_progress")
        self.assertEqual(opportunity_status(None, has_legacy_rows=True), "in_progress")