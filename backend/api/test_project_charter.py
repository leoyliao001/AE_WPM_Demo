from datetime import datetime, timezone as datetime_timezone
from unittest.mock import patch

from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from api.models import (
    ApprovalWorkflow,
    BusinessCase,
    MigrationIntakeSubmission,
    MigrationTeam,
    ProjectAttributesAccess,
    ProjectCharter,
    ProjectGanttPlan,
    ProjectResources,
    ScopeStatement,
    ScopeStatementLine,
    StakeholderRegistration,
)
from api.test_page_edit_helpers import PageEditTestMixin


class ProjectCharterTests(PageEditTestMixin, TestCase):
    edit_page = "project-charter"

    def setUp(self):
        self.project = MigrationIntakeSubmission.objects.create(
            migration_request_id="CHARTER_TEST",
            requested_date="27 Oct 2026",
            requestor="owner@example.com",
            project_name="Charter test",
            migration_type="1:1 migration",
            migration_type_value="one_to_one",
            region="EUR",
            function_name="Ocean",
            proposed_scope="Transfer documentation",
            fte_number="12",
        )
        self.client = APIClient()
        self.client.credentials(HTTP_X_USER_EMAIL="owner@example.com")
        self.url = f"/api/migration-dashboard/projects/{self.project.id}/project-charter/"

    def save(self, **overrides):
        payload = {
            "revision": 0, "vision": "Charter-owned wording",
            "deliverableNotes": {"initiating": "Review with sponsor"},
            "extraSuccessCriteria": ["No disruption"],
            "sourceVersion": self.client.get(self.url).data.get("sourceVersion"),
        }
        payload.update(overrides)
        return self.edit_post(self.url + "save/", payload)

    def test_get_is_read_only_and_marks_missing_sources(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.data["saved"])
        self.assertEqual(ProjectCharter.objects.count(), 0)
        self.assertIsNone(response.data["sources"]["facts"][3]["value"])
        self.assertIsNone(response.data["sources"]["facts"][5]["value"])
        self.assertNotIn("fteTimeline", response.data["sources"])
        self.assertEqual(len(response.data["sources"]["deliverables"]), 5)
        self.assertTrue(all(not item["complete"] for item in response.data["sources"]["completeness"]))

    def test_locked_legacy_snapshot_hides_payback_fact(self):
        ProjectCharter.objects.create(
            project=self.project,
            revision=1,
            locked_at=timezone.now(),
            locked_snapshot={
                "projectName": self.project.project_name,
                "vision": "Legacy charter",
                "deliverableNotes": {},
                "extraSuccessCriteria": [],
                "sources": {"facts": [
                    {"label": "Migration type", "value": "1:1 migration"},
                    {"label": "Recurring benefit / payback", "value": "USD 100 / 3 months"},
                ]},
            },
        )
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual([fact["label"] for fact in response.data["sources"]["facts"]], ["Migration type"])

    def test_save_reload_and_audit(self):
        response = self.save()
        self.assertEqual(response.status_code, 200)
        data = self.client.get(self.url).data
        self.assertEqual(data["vision"], "Charter-owned wording")
        self.assertEqual(data["deliverableNotes"], {"initiating": "Review with sponsor"})
        self.assertEqual(data["extraSuccessCriteria"], ["No disruption"])
        self.assertEqual(data["revision"], 1)
        self.assertEqual(data["auditLog"][0]["by"], "owner@example.com")
        self.assertFalse(data["sourceUpdated"])
        self.assertEqual(self.project.project_charter.pk, ProjectCharter.objects.get().pk)

    def test_source_data_is_live_but_does_not_replace_vision(self):
        self.save()
        self.project.project_name = "Changed upstream"
        self.project.proposed_scope = "Live scope"
        self.project.save()
        scope = ScopeStatement.objects.create(
            project=self.project, assumptions="Assume source procedures remain current.",
            status="submitted", migratable_fte=12, migratable_fte_confirmed=True
        )
        for level in ("JL1", "JL2", "JL3", "JL4"):
            ScopeStatementLine.objects.create(
                statement=scope, job_level=level,
                migratable_fte=0 if level == "JL1" else 4, locked_at=timezone.now(),
            )
        data = self.client.get(self.url).data
        self.assertTrue(data["sourceUpdated"])
        self.assertEqual(data["vision"], "Charter-owned wording")
        self.assertEqual(data["sources"]["scope"]["inScope"], "Live scope")
        self.assertEqual(data["sources"]["scope"]["assumptions"], "Assume source procedures remain current.")
        self.assertNotIn("outOfScope", data["sources"]["scope"])
        self.assertEqual(data["sources"]["facts"][3]["value"], 12)
        self.assertIn("12 FTE", data["sources"]["autoCriteria"][0])

    def test_scope_decimal_fte_values_can_be_read_and_tracked(self):
        scope = ScopeStatement.objects.create(project=self.project)
        line = ScopeStatementLine.objects.create(
            statement=scope, job_level="JL1", migratable_fte="1.2500", not_agreed_fte="0.5000",
        )
        self.assertEqual(self.client.get(self.url).status_code, 200)
        self.assertEqual(self.save().status_code, 200)
        line.migratable_fte = "1.5000"
        line.save()
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["sourceUpdated"])

    def test_regeneration_does_not_save_via_server_action(self):
        self.save()
        response = self.save(action="regenerate", revision=1)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(ProjectCharter.objects.get().revision, 1)

    def test_stale_writes_and_delete_are_rejected(self):
        self.save()
        self.assertEqual(self.save().status_code, 409)
        self.client.credentials(HTTP_X_USER_EMAIL="admin@localhost")
        response = self.client.post(self.url + "delete/", {"revision": 0}, format="json")
        self.assertEqual(response.status_code, 409)
        self.assertEqual(ProjectCharter.objects.get().revision, 1)

    def test_only_owned_fields_are_written(self):
        response = self.save(status="approved", sources={"scope": {"inScope": "Forged"}})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["status"], "draft")
        self.assertNotEqual(response.data["sources"]["scope"]["inScope"], "Forged")
        self.assertFalse(ScopeStatement.objects.exists())

    def test_criteria_can_be_edited_and_removed_in_draft(self):
        self.save()
        response = self.save(revision=1, extraSuccessCriteria=["Changed"])
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["extraSuccessCriteria"], ["Changed"])
        self.assertEqual(self.save(revision=2, extraSuccessCriteria=[]).status_code, 200)

    def test_invalid_inputs_do_not_create_records(self):
        for overrides in (
            {"vision": 4}, {"vision": "a" * 10001}, {"deliverableNotes": []},
            {"deliverableNotes": {"invalid": "x"}}, {"extraSuccessCriteria": [""]},
            {"extraSuccessCriteria": ["x", "x"]}, {"action": []},
        ):
            with self.subTest(overrides=overrides):
                self.assertEqual(self.save(**overrides).status_code, 400)
                self.assertFalse(ProjectCharter.objects.exists())
        self.assertEqual(self.save(action="submit").status_code, 409)
        self.assertFalse(ProjectCharter.objects.exists())

    def test_non_object_request_bodies_return_validation_errors(self):
        self.assertEqual(self.edit_post(self.url + "save/", []).status_code, 400)
        self.save()
        self.client.credentials(HTTP_X_USER_EMAIL="admin@localhost")
        self.assertEqual(self.client.post(self.url + "delete/", [], format="json").status_code, 400)
        self.assertTrue(ProjectCharter.objects.exists())

    def test_exact_input_length_and_count_limits(self):
        response = self.save(
            vision="v" * 10000, deliverableNotes={"initiating": "n" * 2000},
            extraSuccessCriteria=["c" * 1000] + [f"Criterion {index}" for index in range(49)],
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data["vision"]), 10000)
        for overrides in (
            {"vision": "v" * 10001},
            {"deliverableNotes": {"initiating": "n" * 2001}},
            {"extraSuccessCriteria": ["c" * 1001]},
            {"extraSuccessCriteria": [f"Criterion {index}" for index in range(51)]},
        ):
            with self.subTest(field=next(iter(overrides))):
                self.assertEqual(self.save(revision=1, **overrides).status_code, 400)
                self.assertEqual(ProjectCharter.objects.get().revision, 1)

    def test_permissions_for_project_and_database(self):
        self.client.credentials()
        self.assertEqual(self.client.get(self.url).status_code, 401)
        self.client.credentials(HTTP_X_USER_EMAIL="stranger@example.com")
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.assertEqual(self.save().status_code, 403)
        self.client.credentials(HTTP_X_USER_EMAIL="owner@example.com")
        self.assertEqual(self.client.get("/api/migration-dashboard/project-charters/").status_code, 403)
        self.assertEqual(self.client.post(self.url + "delete/", {}, format="json").status_code, 403)
        ProjectAttributesAccess.objects.create(email="maintainer@example.com", project_charter=True)
        self.client.credentials(HTTP_X_USER_EMAIL="maintainer@example.com")
        self.assertEqual(self.client.get(self.url).status_code, 200)
        self.assertEqual(self.save().status_code, 200)
        listing = self.client.get("/api/migration-dashboard/project-charters/")
        self.assertEqual(listing.status_code, 200)
        self.assertEqual(listing.data["rows"][0]["projectId"], self.project.id)
        self.assertTrue(self.client.get("/api/project-attributes-access/me/").data["tables"]["project_charter"])

    def test_admin_delete_keeps_sources(self):
        self.save()
        ScopeStatement.objects.create(project=self.project, assumptions="Keep these assumptions")
        self.client.credentials(HTTP_X_USER_EMAIL="admin@localhost")
        response = self.client.post(self.url + "delete/", {"revision": 1}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertFalse(ProjectCharter.objects.exists())
        self.assertTrue(MigrationIntakeSubmission.objects.filter(pk=self.project.id).exists())
        self.assertEqual(ScopeStatement.objects.get().assumptions, "Keep these assumptions")

    def test_deleting_unlocked_charter_retains_audit_without_snapshot(self):
        self.ready_sources()
        notes = self.complete_draft()
        self.assertEqual(self.save(action="submit", revision=1, deliverableNotes=notes).status_code, 200)
        self.client.credentials(HTTP_X_USER_EMAIL="admin@localhost")
        self.assertEqual(self.save(action="unlock", revision=2, reason="Review").status_code, 200)
        self.assertEqual(self.client.post(self.url + "delete/", {"revision": 3}, format="json").status_code, 200)
        self.assertFalse(ProjectCharter.objects.exists())
        data = self.client.get(self.url).data
        self.assertFalse(data["saved"])
        self.assertEqual(data["auditLog"][-1]["reason"], "Review")
        recreated = self.save()
        self.assertEqual(recreated.status_code, 200, recreated.data)
        self.assertEqual(recreated.data["revision"], 4)
        self.assertEqual([entry["action"] for entry in recreated.data["auditLog"]],
                         ["save", "submit", "unlock", "save"])
        self.assertEqual(ProjectCharter.objects.get().locked_snapshot, {})

    def test_locked_roles_and_business_approval_gate(self):
        now = timezone.now()
        scope = ScopeStatement.objects.create(
            project=self.project, status="submitted", migratable_fte=0, migratable_fte_confirmed=True,
        )
        for level in ("JL1", "JL2", "JL3", "JL4"):
            ScopeStatementLine.objects.create(statement=scope, job_level=level, migratable_fte=0, locked_at=now)
        roles = ("project_sponsor", "elt", "area_functional_leader", "gsc_head_1")
        StakeholderRegistration.objects.create(
            project=self.project,
            team_members=[{"id": "p1", "fullName": "Sponsor", "email": "sponsor@example.com"}],
            assignments={role: {"personIds": ["p1"], "lockedAt": now.isoformat()} for role in roles},
        )
        self.project.business_case_submission_date = now
        self.project.save()
        ApprovalWorkflow.objects.create(
            migration_request_id=self.project.migration_request_id,
            area_head_status="approved", pmo_status="approved", bpm_status="approved",
            wpm_review_status="approved", elt_status="approved", gsc_head_status="approved",
        )
        data = self.client.get(self.url).data
        self.assertTrue(all(item["complete"] for item in data["sources"]["completeness"]))
        self.assertEqual(data["sources"]["facts"][3]["value"], 0)
        self.assertEqual(data["sources"]["leadership"][0]["people"][0]["name"], "Sponsor")

    def test_gantt_stage_dates_and_progress_are_real(self):
        ProjectGanttPlan.objects.create(project=self.project, tasks=[], milestones={
            "version": 1,
            "items": {
                "access-enablement-completed": {
                    "plan": {"start": "2026-12-07", "end": "2026-12-18"},
                },
            },
        })
        data = self.client.get(self.url).data
        executing = next(row for row in data["sources"]["deliverables"] if row["id"] == "executing")
        self.assertEqual(executing["status"], "not_started")
        self.assertEqual(executing["timeline"], "2026-12-07 - 2026-12-18")
        self.assertFalse(any(row["status"] == "complete" for row in data["sources"]["deliverables"]))

    @patch("api.services.project_charter._phase_tracker_states")
    def test_deliverables_use_whole_gantt_stage_plan_and_status(self, phase_states):
        phase_states.return_value = {
            task_id: {"status": "secured"}
            for task_id in (
                "phase-opportunity-assessment",
                "phase-scope-statement",
                "phase-business-case",
                "phase-approvals",
                "phase-gantt",
            )
        }
        ProjectGanttPlan.objects.create(
            project=self.project,
            tasks=[],
            milestones={
                "version": 1,
                "items": {
                    "charter-finalized": {
                        "plan": {"start": "2026-12-01", "end": "2027-02-15"},
                    },
                    "oa-finalized": {
                        "plan": {"start": "2026-12-14", "end": "2027-01-08"},
                    },
                    "scope-finalized": {
                        "plan": {"start": "2026-12-07", "end": "2027-01-22"},
                    },
                },
            },
        )

        data = self.client.get(self.url).data
        initiating = next(
            row for row in data["sources"]["deliverables"] if row["id"] == "initiating"
        )
        self.assertEqual(initiating["timeline"], "2026-12-01 - 2027-02-15")
        self.assertEqual(initiating["status"], "in_progress")

    @override_settings(TIME_ZONE="Asia/Shanghai")
    def test_gantt_dates_follow_the_same_local_week_as_the_source(self):
        MigrationIntakeSubmission.objects.filter(pk=self.project.pk).update(
            created_at=datetime(2026, 1, 4, 23, tzinfo=datetime_timezone.utc)
        )
        ProjectGanttPlan.objects.create(project=self.project, tasks=[
            {"id": "phase-resources", "name": "Resources (FTE)", "plan": {"startWeek": 1, "endWeek": 2}},
        ])
        data = self.client.get(self.url).data
        self.assertEqual(data["sources"]["facts"][4]["value"], "2026-01-12 - 2026-01-25")

    def test_empty_saved_gantt_does_not_invent_dates(self):
        ProjectGanttPlan.objects.create(project=self.project, tasks=[])
        data = self.client.get(self.url).data
        self.assertEqual(data["sources"]["facts"][4]["value"], "")
        self.assertTrue(all(not row["timeline"] for row in data["sources"]["deliverables"]))

    def test_saved_draft_is_not_a_completed_dashboard_artefact(self):
        self.save()
        data = self.client.get(f"/api/migration-dashboard/projects/{self.project.id}/").data
        self.assertTrue(data["projectCharterSaved"])

    def ready_sources(self):
        now = timezone.now()
        scope = ScopeStatement.objects.create(
            project=self.project, status="submitted", migratable_fte=0, migratable_fte_confirmed=True,
        )
        for level in ("JL1", "JL2", "JL3", "JL4"):
            ScopeStatementLine.objects.create(statement=scope, job_level=level, migratable_fte=0, locked_at=now)
        roles = ("project_sponsor", "elt", "area_functional_leader", "gsc_head_1")
        registration = StakeholderRegistration.objects.create(
            project=self.project,
            team_members=[{"id": "p1", "fullName": "Sponsor", "email": "sponsor@example.com"}],
            assignments={role: {"personIds": ["p1"], "lockedAt": now.isoformat()} for role in roles},
        )
        self.project.business_case_submission_date = now
        self.project.save()
        ApprovalWorkflow.objects.create(
            migration_request_id=self.project.migration_request_id,
            area_head_status="approved", pmo_status="approved", bpm_status="approved",
            wpm_review_status="approved", elt_status="approved", gsc_head_status="approved",
        )
        return registration

    def complete_draft(self):
        notes = {key: f"Note for {key}" for key in ("initiating", "planning", "executing", "monitor-control", "closing")}
        response = self.save(deliverableNotes=notes)
        self.assertEqual(response.status_code, 200, response.data)
        return notes

    def test_submit_checks_missing_saved_changes_and_stale_sources(self):
        self.ready_sources()
        self.assertEqual(self.save(vision="", extraSuccessCriteria=[]).status_code, 200)
        response = self.save(action="submit", revision=1, vision="", extraSuccessCriteria=[])
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["blockers"], ["Vision", "At least one additional success criterion"])
        self.assertIsNone(ProjectCharter.objects.get().locked_at)
        notes = {key: f"Note for {key}" for key in ("initiating", "planning", "executing", "monitor-control", "closing")}
        self.assertEqual(self.save(action="submit", revision=1, deliverableNotes=notes).status_code, 409)
        self.assertEqual(self.save(revision=1, deliverableNotes=notes).status_code, 200)
        self.project.project_name = "Changed source"
        self.project.save()
        self.assertEqual(self.save(action="submit", revision=2, deliverableNotes=notes).status_code, 409)
        self.assertIsNone(ProjectCharter.objects.get().locked_at)

    def test_submit_locks_charter_without_phase_notes(self):
        self.ready_sources()
        notes = {"initiating": ""}
        draft = self.save(deliverableNotes=notes)
        self.assertEqual(draft.status_code, 200, draft.data)
        response = self.save(action="submit", revision=draft.data["revision"], deliverableNotes=notes)
        self.assertEqual(response.status_code, 200, response.data)
        self.assertTrue(response.data["locked"])
        self.assertEqual(ProjectCharter.objects.get().locked_snapshot["deliverableNotes"], notes)

    def test_submit_requires_all_upstream_conditions(self):
        notes = self.complete_draft()
        response = self.save(action="submit", revision=1, deliverableNotes=notes)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(len(response.data["blockers"]), 3)
        self.assertIsNone(ProjectCharter.objects.get().locked_at)

    def test_gantt_fingerprint_tracks_dates_not_format_or_progress(self):
        plan = ProjectGanttPlan.objects.create(project=self.project, tasks=[
            {"id": "phase-resources", "startWeek": 1, "endWeek": 2},
        ])
        self.save()
        plan.tasks = [{"id": "phase-resources", "plan": {"startWeek": 1, "endWeek": 2},
                       "actual": {"startWeek": 1, "endWeek": 1}, "comments": ["updated"]}]
        plan.save()
        self.assertFalse(self.client.get(self.url).data["sourceUpdated"])
        plan.tasks[0]["plan"]["endWeek"] = 3
        plan.save()
        self.assertTrue(self.client.get(self.url).data["sourceUpdated"])

    def test_scope_stakeholders_and_business_case_changes_need_review(self):
        registration = self.ready_sources()
        case = BusinessCase.objects.create(project=self.project, details={"risks": "Initial risk"})
        self.save()
        scope = ScopeStatement.objects.get(project=self.project)
        scope.assumptions = "Changed assumption"
        scope.save()
        self.assertTrue(self.client.get(self.url).data["sourceUpdated"])
        scope.assumptions = ""
        scope.save()
        self.assertFalse(self.client.get(self.url).data["sourceUpdated"])
        registration.team_members[0]["fullName"] = "Updated sponsor"
        registration.save()
        self.assertTrue(self.client.get(self.url).data["sourceUpdated"])
        registration.team_members[0]["fullName"] = "Sponsor"
        registration.save()
        self.assertFalse(self.client.get(self.url).data["sourceUpdated"])
        case.details["risks"] = "Changed risk"
        case.save()
        self.assertTrue(self.client.get(self.url).data["sourceUpdated"])

    def test_relocking_same_stakeholders_does_not_need_review(self):
        registration = self.ready_sources()
        self.save()
        for assignment in registration.assignments.values():
            assignment["lockedAt"] = "2030-01-01T00:00:00+00:00"
            assignment["lockedBy"] = "someone@example.com"
        registration.save()
        self.assertFalse(self.client.get(self.url).data["sourceUpdated"])

    def test_locked_snapshot_review_unlock_and_phase_states(self):
        from api.services.migration_dashboard import serialize_project_detail
        from api.views.project_gantt import _phase_tracker_states, merge_gantt_tasks_with_template

        self.ready_sources()
        notes = self.complete_draft()
        response = self.save(action="submit", revision=1, deliverableNotes=notes)
        self.assertEqual(response.status_code, 200, response.data)
        self.assertTrue(response.data["locked"])
        self.assertFalse(response.data["sourceUpdated"])
        self.assertEqual(serialize_project_detail(self.project)["projectCharterCompletionStatus"], "secured")
        self.assertEqual(_phase_tracker_states(self.project)["phase-project-charter"]["status"], "secured")
        snapshot = response.data["sources"]

        ProjectResources.objects.create(project=self.project, rows=[], status="draft")
        self.assertFalse(self.client.get(self.url).data["sourceUpdated"])
        self.project.project_name = "Changed after submit"
        self.project.save()
        response = self.client.get(self.url)
        self.assertTrue(response.data["sourceUpdated"])
        self.assertEqual(response.data["projectName"], "Charter test")
        self.assertEqual(response.data["sources"], snapshot)
        detail = serialize_project_detail(self.project)
        self.assertEqual(detail["projectCharterCompletionStatus"], "secured")
        self.assertTrue(detail["projectCharterNeedsReview"])
        tasks, _ = merge_gantt_tasks_with_template(phase_states=_phase_tracker_states(self.project))
        task = next(item for item in tasks if item["id"] == "phase-project-charter")
        self.assertEqual(task["phaseStatus"], "secured")
        self.assertTrue(task["phaseNeedsReview"])
        self.assertEqual(self.save(revision=2, deliverableNotes=notes).status_code, 409)

        self.client.credentials(HTTP_X_USER_EMAIL="admin@localhost")
        self.assertEqual(self.client.post(self.url + "delete/", {"revision": 2}, format="json").status_code, 409)
        self.assertEqual(self.save(action="unlock", revision=2, reason="").status_code, 400)
        response = self.save(action="unlock", revision=2, reason="Review updated project")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertFalse(response.data["locked"])
        self.assertEqual(response.data["projectName"], "Changed after submit")
        record = ProjectCharter.objects.get()
        self.assertEqual(record.locked_snapshot, {})
        self.assertEqual(record.audit_log[-1]["reason"], "Review updated project")
        self.assertEqual(serialize_project_detail(self.project)["projectCharterCompletionStatus"], "in_progress")
        self.client.credentials(HTTP_X_USER_EMAIL="owner@example.com")
        self.assertEqual(self.save(action="submit", revision=3, deliverableNotes=notes).status_code, 409)
        self.assertEqual(self.save(revision=3, deliverableNotes=notes).status_code, 200)
        resubmitted = self.save(action="submit", revision=4, deliverableNotes=notes)
        self.assertEqual(resubmitted.status_code, 200, resubmitted.data)
        self.assertEqual(resubmitted.data["projectName"], "Changed after submit")
        self.assertEqual([entry["action"] for entry in resubmitted.data["auditLog"]],
                         ["save", "submit", "unlock", "save", "submit"])

    def test_assigned_manager_and_unlocked_signatory_access(self):
        registration = self.ready_sources()
        manager = MigrationTeam.objects.create(role="Manager", email="manager@example.com")
        MigrationTeam.objects.create(role="Manager", email="other@example.com")
        registration.assignments["migration_manager"] = {"personIds": [f"migration-team-{manager.pk}"]}
        registration.assignments["project_sponsor"]["lockedAt"] = None
        registration.save()
        self.client.credentials(HTTP_X_USER_EMAIL="sponsor@example.com")
        data = self.client.get(self.url).data
        self.assertFalse(data["canEdit"])
        self.assertFalse(data["canSubmit"])
        self.assertEqual(self.save().status_code, 403)
        self.client.credentials(HTTP_X_USER_EMAIL="other@example.com")
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.client.credentials(HTTP_X_USER_EMAIL="manager@example.com")
        data = self.client.get(self.url).data
        self.assertTrue(data["canEdit"])
        self.assertFalse(data["canSubmit"])
        self.assertEqual(self.save().status_code, 200)
        self.assertEqual(self.save(action="submit", revision=1).status_code, 403)

    def test_only_assigned_manager_or_super_admin_can_unlock(self):
        registration = self.ready_sources()
        manager = MigrationTeam.objects.create(role="Manager", email="manager@example.com")
        MigrationTeam.objects.create(role="Manager", email="other@example.com")
        registration.assignments["migration_manager"] = {"personIds": [f"migration-team-{manager.pk}"]}
        registration.save()
        notes = self.complete_draft()
        self.assertEqual(self.save(action="submit", revision=1, deliverableNotes=notes).status_code, 200)
        self.assertEqual(self.save(action="unlock", revision=2, reason="Review").status_code, 403)
        self.client.credentials(HTTP_X_USER_EMAIL="other@example.com")
        self.assertEqual(self.save(action="unlock", revision=2, reason="Review").status_code, 403)
        self.client.credentials(HTTP_X_USER_EMAIL="manager@example.com")
        self.assertTrue(self.client.get(self.url).data["canUnlock"])
        response = self.save(action="unlock", revision=2, reason="Review")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertTrue(response.data["canEdit"])
        self.assertFalse(response.data["canSubmit"])

    def test_missing_project(self):
        self.assertEqual(self.client.get("/api/migration-dashboard/projects/999999/project-charter/").status_code, 404)
