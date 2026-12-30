import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from api.models import (
    MigrationIntakeSubmission,
    MigrationTeam,
    OpportunityAssessment,
    OpportunityAssessmentScope,
    ProjectAttributesAccess,
    ScopeStatement,
    ScopeStatementEvidence,
    ScopeStatementLine,
    StakeholderRegistration,
)
from api.test_page_edit_helpers import PageEditTestMixin


class ScopePageTests(PageEditTestMixin, TestCase):
    edit_page = "scope-statement"

    def setUp(self):
        self.media = tempfile.TemporaryDirectory()
        self.addCleanup(self.media.cleanup)
        settings = override_settings(MEDIA_ROOT=self.media.name)
        settings.enable()
        self.addCleanup(settings.disable)
        self.project = MigrationIntakeSubmission.objects.create(
            migration_request_id="SCOPE-PAGE-TEST", requestor="scope@example.com",
            project_name="Scope page test", fte_number="6",
            countries=["Singapore"], default_location_strategies=["GSC Singapore"],
        )
        ProjectAttributesAccess.objects.create(email="scope@example.com", is_super_admin=True)
        StakeholderRegistration.objects.create(
            project=self.project,
            team_members=[{"id": "scope-user", "fullName": "Scope User", "email": "scope@example.com"}],
            assignments={
                "area_poc": {"personIds": ["scope-user"], "lockedAt": "2026-11-12T00:00:00Z"},
                "gsc_leaders": {"personIds": ["scope-user"], "lockedAt": "2026-11-12T00:00:00Z"},
            },
        )
        self.client = APIClient()
        self.client.credentials(HTTP_X_USER_EMAIL="scope@example.com")
        self.url = f"/api/migration-dashboard/projects/{self.project.pk}/scope-statement/"
        self.statement = ScopeStatement.objects.create(project=self.project)
        for level in ("JL1", "JL2", "JL3", "JL4"):
            ScopeStatementLine.objects.create(statement=self.statement, job_level=level)

    def payload(self, action="save"):
        return {
            "action": action,
            "migratableFte": "6", "migratableFteConfirmed": True,
            "assumptions": "Systems remain available",
            "lines": [
                {"jobLevel": "JL1", "notAgreedFte": 0, "allocations": []},
                *[
                    {
                        "jobLevel": level, "notAgreedFte": 0,
                        "allocations": [{
                            "gsc": "GSC Singapore", "country": "Singapore",
                            "migratableFte": 2,
                        }],
                    }
                    for level in ("JL2", "JL3", "JL4")
                ],
            ],
        }

    def save(self, payload):
        return self.edit_post(self.url + "save/", payload)

    def test_save_draft_with_live_four_level_values(self):
        payload = {
            "action": "save",
            "revision": self.statement.revision,
            "migratableFte": "7",
            "migratableFteConfirmed": True,
            "assumptions": "Demo data: source procedures and sample records are available; Chengdu capacity is planned for a six-FTE pilot.",
            "lines": [
                {"jobLevel": "JL1", "notAgreedFte": 0, "allocations": [{
                    "gsc": "GSC Singapore", "country": "Singapore", "migratableFte": 1,
                }]},
                {"jobLevel": "JL2", "notAgreedFte": 0, "allocations": [{
                    "gsc": "GSC Singapore", "country": "Singapore", "migratableFte": 2,
                }]},
                {"jobLevel": "JL3", "notAgreedFte": 0, "allocations": [{
                    "gsc": "GSC Singapore", "country": "Singapore", "migratableFte": 2,
                }]},
                {"jobLevel": "JL4", "notAgreedFte": 0, "allocations": [{
                    "gsc": "GSC Singapore", "country": "Singapore", "migratableFte": 1,
                }]},
            ],
        }

        response = self.save(payload)

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["migratableFte"], "7.0000")
        self.assertTrue(response.data["migratableFteConfirmed"])
        self.assertNotIn("scopeText", response.data)
        self.assertNotIn("outOfScope", response.data)
        self.assertEqual(len(response.data["lines"]), 4)
        self.assertEqual(sum(float(line["migratableFte"]) for line in response.data["lines"]), 6)
        self.assertNotIn("waves", response.data)

    def test_save_round_trips_gsc_country_allocations(self):
        payload = self.payload()
        payload["lines"][1]["migratableFte"] = 99
        response = self.save(payload)

        self.assertEqual(response.status_code, 200, response.data)
        jl2 = next(line for line in response.data["lines"] if line["jobLevel"] == "JL2")
        self.assertEqual(jl2["migratableFte"], "2")
        self.assertEqual(
            [
                {key: allocation[key] for key in ("gsc", "country", "migratableFte")}
                for allocation in jl2["allocations"]
            ],
            [{
                "gsc": "GSC Singapore", "country": "Singapore",
                "migratableFte": 2,
            }],
        )

    def test_empty_gsc_country_details_calculate_to_zero_without_marking_scope_started(self):
        response = self.save({"lines": [{"jobLevel": "JL1", "allocations": []}]})

        self.assertEqual(response.status_code, 200, response.data)
        self.assertTrue(all(line["migratableFte"] == "0" for line in response.data["lines"]))
        self.assertEqual(response.data["completionStatus"], "not_started")
        self.assertTrue(all(line.migratable_fte is None for line in self.statement.lines.all()))

    def test_zero_fte_job_levels_can_be_locked_without_detail_rows(self):
        payload = self.payload("lock")
        payload["migratableFte"] = "0"
        payload["lines"] = [
            {"jobLevel": level, "allocations": []}
            for level in ("JL1", "JL2", "JL3", "JL4")
        ]

        response = self.save(payload)

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["migratableFte"], "0.0000")
        self.assertTrue(all(line["migratableFte"] == "0" for line in response.data["lines"]))

    def test_allocation_requires_valid_country_and_calculates_parent_totals(self):
        payload = self.payload()
        payload["lines"][1]["allocations"][0]["country"] = "Unknown"
        response = self.save(payload)
        self.assertEqual(response.status_code, 400, response.data)
        self.assertIn("select a valid Country", response.data["error"])

        payload = self.payload()
        payload["lines"][1]["allocations"][0]["migratableFte"] = 1
        response = self.save(payload)
        self.assertEqual(response.status_code, 200, response.data)
        jl2 = next(line for line in response.data["lines"] if line["jobLevel"] == "JL2")
        self.assertEqual(jl2["migratableFte"], "1")

    def test_completion_tracks_actual_input_not_empty_records_or_suggested_zero(self):
        from api.views.project_gantt import _phase_tracker_states

        response = self.client.get(self.url)
        self.assertEqual(response.data["completionStatus"], "not_started")
        self.assertEqual(_phase_tracker_states(self.project)["phase-scope-statement"]["status"], "not_started")
        response = self.save({"migratableFte": "0", "migratableFteConfirmed": False})
        self.assertEqual(response.data["completionStatus"], "not_started")
        response = self.save({"migratableFte": "0", "migratableFteConfirmed": False, "migratableFteManual": True})
        self.assertEqual(response.data["completionStatus"], "in_progress")
        response = self.save({"migratableFte": None, "migratableFteConfirmed": False, "migratableFteManual": False})
        self.assertEqual(response.data["completionStatus"], "not_started")
        response = self.save({"lines": [{
            "jobLevel": "JL1",
            "allocations": [{
                "gsc": "GSC Singapore", "country": "Singapore", "migratableFte": 1,
            }],
        }]})
        self.assertEqual(response.data["completionStatus"], "in_progress")
        self.assertEqual(_phase_tracker_states(self.project)["phase-scope-statement"]["status"], "in_progress")

    def test_first_invalid_save_or_lock_does_not_create_empty_scope(self):
        self.statement.delete()
        self.assertEqual(self.save({"lines": [{
            "jobLevel": "JL1",
            "allocations": [{
                "gsc": "GSC Singapore", "country": "Singapore", "migratableFte": -1,
            }],
        }]}).status_code, 400)
        self.assertFalse(ScopeStatement.objects.filter(project=self.project).exists())
        self.assertEqual(self.save({"action": "lock"}).status_code, 400)
        self.assertFalse(ScopeStatement.objects.filter(project=self.project).exists())

    def test_existing_scope_with_missing_level_rows_can_be_locked(self):
        self.statement.lines.filter(job_level="JL4").delete()
        response = self.save(self.payload("lock"))
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["completionStatus"], "secured")

    def test_oa_lock_notice_uses_lock_state_without_blocking_scope(self):
        self.assertFalse(self.client.get(self.url).data["opportunityAssessmentLocked"])
        self.assertEqual(self.save(self.payload("lock")).status_code, 200)
        OpportunityAssessmentScope.objects.create(project=self.project, locked_at=timezone.now(), state={})
        self.assertTrue(self.client.get(self.url).data["opportunityAssessmentLocked"])

    def test_lock_saves_current_values_and_legacy_submitted_unlock_preserves_history(self):
        from api.views.project_gantt import _phase_tracker_states

        self.assertEqual(self.save(self.payload()).status_code, 200)
        changed = self.payload("lock")
        changed["assumptions"] = "Current changes"
        changed["lines"][1]["allocations"][0]["migratableFte"] = 3
        response = self.save(changed)
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["assumptions"], "Current changes")
        self.assertEqual(response.data["migratableFte"], "6.0000")
        self.assertEqual(response.data["lines"][1]["migratableFte"], "3")
        self.assertEqual(_phase_tracker_states(self.project)["phase-scope-statement"]["status"], "secured")
        submitted_at = timezone.now()
        self.statement.refresh_from_db()
        self.statement.submitted_at = submitted_at
        self.statement.submitted_by = "previous@example.com"
        self.statement.save(update_fields=["submitted_at", "submitted_by"])
        response = self.save({"action": "unlock", "reason": "  Review scope  "})
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["submittedBy"], "previous@example.com")
        self.assertEqual(response.data["auditLog"][-1]["reason"], "Review scope")
        self.assertEqual(response.data["migratableFte"], "6.0000")
        self.assertEqual(_phase_tracker_states(self.project)["phase-scope-statement"]["status"], "in_progress")

    def test_legacy_fully_locked_draft_is_available_downstream_without_resubmission(self):
        from api.services.business_case import scope_ready, source_data
        from api.services.project_artefacts import scope_source

        self.assertEqual(self.save(self.payload("lock")).status_code, 200)
        self.statement.refresh_from_db()
        self.statement.status = "draft"
        self.statement.save(update_fields=["status"])
        self.assertEqual(self.client.get(self.url).data["completionStatus"], "secured")
        self.assertEqual(scope_source(self.project)["population"], 6)
        scope = source_data(self.project)[1]
        self.assertEqual(scope["migratableFte"], "6.0000")
        self.assertTrue(scope_ready(scope))

    def test_migratable_fte_lines_require_whole_numbers(self):
        payload = self.payload()
        payload["lines"][0]["allocations"] = [{
            "gsc": "GSC Singapore", "country": "Singapore", "migratableFte": "0.5",
        }]

        response = self.save(payload)

        self.assertEqual(response.status_code, 400, response.data)
        self.assertIn("whole number", response.data["error"])

    def test_migratable_fte_total_can_exceed_intake_ambition(self):
        payload = self.payload("lock")
        payload["lines"][0]["allocations"] = [{
            "gsc": "GSC Singapore", "country": "Singapore",
            "migratableFte": 1,
        }]

        response = self.save(payload)

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["lines"][0]["migratableFte"], "1")
        self.assertTrue(response.data["pageLocked"])

    def test_migratable_fte_total_uses_the_displayed_intake_ambition(self):
        self.statement.ambition_fte = "8"
        self.statement.save(update_fields=["ambition_fte"])
        payload = self.payload()
        payload["lines"][0]["allocations"] = [{
            "gsc": "GSC Singapore", "country": "Singapore",
            "migratableFte": 1,
        }]

        response = self.save(payload)

        self.assertEqual(response.status_code, 200, response.data)

    def test_migratable_detail_changes_sync_unconfirmed_top_level_fte(self):
        payload = self.payload()
        payload["migratableFte"] = "3"
        payload["migratableFteConfirmed"] = False

        response = self.save(payload)

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["migratableFte"], "6.0000")
        self.assertFalse(response.data["migratableFteConfirmed"])

    def test_migratable_detail_changes_preserve_confirmed_top_level_fte(self):
        payload = self.payload()
        payload["migratableFte"] = "5"
        payload["migratableFteConfirmed"] = True

        response = self.save(payload)

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["migratableFte"], "5.0000")
        self.assertTrue(response.data["migratableFteConfirmed"])

    def test_legacy_wave_payload_is_ignored(self):
        payload = self.payload()
        payload["waves"] = [{"name": "Legacy", "date": "invalid", "fte": -1}]

        response = self.save(payload)

        self.assertEqual(response.status_code, 200, response.data)
        self.assertNotIn("waves", response.data)

    def test_legacy_submitted_scope_exposes_assigned_editor_permission(self):
        self.statement.status = "submitted"
        self.statement.save(update_fields=["status"])

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200, response.data)
        self.assertTrue(response.data["canEdit"])

    def test_scope_summary_uses_opportunity_assessment_migratable_fte(self):
        self.project.countries = ["Singapore", "Malaysia", "Philippines"]
        self.project.save(update_fields=["countries"])
        OpportunityAssessmentScope.objects.create(
            project=self.project,
            state={
                "mode": "cat",
                "catGroups": [
                    {"countries": ["Singapore", "Malaysia"], "rows": [
                        {"vol": "120", "tpu": "8", "hrs": "80", "freq": "Monthly", "mgsc": "Yes"},
                        {"vol": "15", "tpu": "25", "hrs": "140", "freq": "Weekly", "mgsc": "Yes"},
                    ]},
                    {"countries": ["Philippines"], "rows": [
                        {"vol": "6", "tpu": "40", "hrs": "140", "freq": "Quarterly", "mgsc": "Yes"},
                        {"vol": "1000", "tpu": "60", "hrs": "140", "freq": "Daily", "mgsc": "No"},
                        {"vol": "1000", "tpu": "60", "hrs": "0", "freq": "Monthly", "mgsc": "Yes"},
                    ]},
                ],
                "task": [],
            },
        )

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["opportunityAssessmentFte"], "0.40")
        self.assertEqual(response.data["opportunityAssessmentCountryFte"], [
            {"country": "Malaysia, Singapore", "fte": "0.39"},
            {"country": "Philippines", "fte": "0.01"},
        ])

    def test_scope_summary_falls_back_to_legacy_opportunity_assessment_rows(self):
        OpportunityAssessment.objects.create(
            migration_request_id=self.project.migration_request_id,
            volume_monthly="400",
            task_time_per_unit_min="2",
            task_frequency="Daily",
        )

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["opportunityAssessmentFte"], "2.00")

    def test_scope_summary_matches_task_method_total(self):
        OpportunityAssessmentScope.objects.create(
            project=self.project,
            state={
                "mode": "task",
                "task": [
                    {"vol": "400", "tpu": "2", "hrs": "140", "freq": "Daily", "mgsc": "No", "exc": "Language Barrier"},
                    {"vol": "60", "tpu": "60", "hrs": "120", "freq": "Monthly", "mgsc": "", "exc": ""},
                ],
                "catGroups": [{"rows": [{"vol": "1000", "tpu": "60", "freq": "Daily", "mgsc": "Yes"}]}],
            },
        )

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["opportunityAssessmentFte"], "2.50")
        self.assertEqual(response.data["opportunityAssessmentCountryFte"], [
            {"country": "All countries", "fte": "2.50"},
        ])

    def test_scope_summary_labels_catalogue_all_country_selection(self):
        self.project.countries = ["Singapore", "Malaysia", "Philippines"]
        self.project.save(update_fields=["countries"])
        OpportunityAssessmentScope.objects.create(
            project=self.project,
            state={
                "mode": "cat",
                "catGroups": [{
                    "countries": self.project.countries,
                    "rows": [{
                        "vol": "120", "tpu": "8", "hrs": "80", "freq": "Monthly", "mgsc": "Yes",
                    }],
                }],
            },
        )

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["opportunityAssessmentCountryFte"], [
            {"country": "All countries", "fte": "0.20"},
        ])

    def test_scope_role_and_super_admin_have_separate_edit_permissions(self):
        StakeholderRegistration.objects.filter(project=self.project).update(
            team_members=[
                {"id": "scope-user", "fullName": "Scope User", "email": "scope@example.com"},
                {"id": "stakeholder-user", "fullName": "Stakeholder User", "email": "stakeholder@example.com"},
            ],
            assignments={
                "area_poc": {"personIds": ["scope-user"], "lockedAt": "2026-11-12T00:00:00Z"},
                "gsc_leaders": {"personIds": ["stakeholder-user"], "lockedAt": "2026-11-12T00:00:00Z"},
            },
        )
        self.client.credentials(HTTP_X_USER_EMAIL="stakeholder@example.com")
        permissions = self.client.get(self.url).data
        self.assertTrue(permissions["canEdit"])
        self.assertFalse(permissions["canEditMigratableFte"])
        self.assertEqual(self.save({"assumptions": "Updated by a GSC Leader."}).status_code, 200)
        self.assertEqual(self.save({"migratableFte": "6", "migratableFteConfirmed": True}).status_code, 403)

        ProjectAttributesAccess.objects.create(email="manager@example.com", is_super_admin=True)
        self.client.credentials(HTTP_X_USER_EMAIL="manager@example.com")
        permissions = self.client.get(self.url).data
        self.assertTrue(permissions["canEdit"])
        self.assertTrue(permissions["canEditMigratableFte"])
        self.assertEqual(self.save({"migratableFte": "6", "migratableFteConfirmed": True}).status_code, 200)
        self.assertEqual(self.save({"assumptions": "Updated by a Super Admin."}).status_code, 200)

    def test_assigned_migration_manager_can_only_edit_migratable_fte(self):
        manager = MigrationTeam.objects.create(email="mm@example.com", role="Manager")
        StakeholderRegistration.objects.filter(project=self.project).update(
            assignments={
                "gsc_leaders": {"personIds": ["scope-user"], "lockedAt": "2026-11-12T00:00:00Z"},
                "migration_manager": {"personIds": [f"migration-team-{manager.pk}"]},
            },
        )
        self.client.credentials(HTTP_X_USER_EMAIL="mm@example.com")
        permissions = self.client.get(self.url).data
        self.assertFalse(permissions["canEdit"])
        self.assertTrue(permissions["canEditMigratableFte"])
        self.assertEqual(self.save({"migratableFte": "6", "migratableFteConfirmed": True}).status_code, 200)
        self.assertEqual(self.save({"assumptions": "Unauthorized update."}).status_code, 403)

    def test_unlocked_stakeholder_assignment_does_not_grant_scope_editing(self):
        StakeholderRegistration.objects.filter(project=self.project).update(
            team_members=[{"id": "unlocked-user", "fullName": "Unlocked User", "email": "unlocked@example.com"}],
            assignments={"area_poc": {"personIds": ["unlocked-user"]}},
        )
        self.client.credentials(HTTP_X_USER_EMAIL="unlocked@example.com")
        permissions = self.client.get(self.url).data
        self.assertFalse(permissions["canEdit"])
        self.assertTrue(permissions["canEditMigratableFte"])
        self.assertEqual(self.save({"migratableFte": "6", "migratableFteConfirmed": True}).status_code, 200)
        self.assertEqual(self.save({"assumptions": "Unlocked role assignment."}).status_code, 403)

    def upload(self, suffix="attachments/"):
        return self.edit_post(self.url + suffix, {
            "file": SimpleUploadedFile("agreement.pdf", b"%PDF-1.4 test", content_type="application/pdf")
        }, format="multipart")

    def test_shared_upload_download_and_lock_all(self):
        response = self.upload()
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(len(response.data["attachments"]), 1)
        self.assertTrue(all(not line["evidence"] for line in response.data["lines"]))
        item = ScopeStatementEvidence.objects.get()
        self.assertEqual(item.statement, self.statement)
        self.assertIsNone(item.line)
        download = self.client.get(self.url + f"evidence/download/{item.pk}/")
        self.assertEqual(download.status_code, 200)
        self.assertEqual(b"".join(download.streaming_content), b"%PDF-1.4 test")
        download.close()
        response = self.save(self.payload("lock"))
        self.assertEqual(response.status_code, 200, response.data)
        self.assertTrue(response.data["pageLocked"])
        self.assertTrue(all(line["lockedAt"] for line in response.data["lines"]))
        self.assertEqual(len({line["lockedAt"] for line in response.data["lines"]}), 1)

    def test_lock_does_not_require_attachment_and_validates_all_values(self):
        response = self.save(self.payload("lock"))
        self.assertEqual(response.status_code, 200, response.data)
        self.assertTrue(response.data["pageLocked"])
        self.assertFalse(ScopeStatementEvidence.objects.exists())
        self.assertEqual(self.save({"action": "unlock", "reason": "Update values"}).status_code, 200)
        self.statement.refresh_from_db()
        saved_assumptions = self.statement.assumptions
        saved_lines = list(self.statement.lines.order_by("job_level").values_list(
            "job_level", "migratable_fte", "not_agreed_fte",
        ))
        payload = self.payload("lock")
        payload["lines"][2]["allocations"][0]["migratableFte"] = "0.5"
        self.assertEqual(self.save(payload).status_code, 400)
        self.statement.refresh_from_db()
        self.assertEqual(self.statement.assumptions, saved_assumptions)
        self.assertEqual(list(self.statement.lines.order_by("job_level").values_list(
            "job_level", "migratable_fte", "not_agreed_fte",
        )), saved_lines)
        payload = self.payload("lock")
        payload["waves"] = [{"name": "Legacy wave", "date": "2027-01-01", "fte": 5}]
        response = self.save(payload)
        self.assertEqual(response.status_code, 200, response.data)
        self.assertNotIn("waves", response.data)

    def test_missing_stored_file_returns_explicit_error_without_removing_record(self):
        self.upload()
        item = ScopeStatementEvidence.objects.get()
        item.file.storage.delete(item.file.name)
        response = self.client.get(self.url + f"evidence/download/{item.pk}/")
        self.assertEqual(response.status_code, 404)
        self.assertIn("missing from storage", str(response.data["detail"]))
        self.assertTrue(ScopeStatementEvidence.objects.filter(pk=item.pk).exists())

    def test_manual_whole_number_is_independent_and_confirmation_is_required(self):
        self.upload()
        payload = self.payload("lock")
        payload["migratableFte"] = "9"
        payload["migratableFteConfirmed"] = False
        response = self.save(payload)
        self.assertEqual(response.status_code, 400, response.data)
        self.assertIn("confirm", response.data["error"])
        self.statement.refresh_from_db()
        self.assertIsNone(self.statement.migratable_fte)
        payload["migratableFteConfirmed"] = True
        response = self.save(payload)
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["migratableFte"], "9.0000")
        self.assertTrue(response.data["migratableFteConfirmed"])
        from api.services.business_case import source_data
        from api.services.project_charter import build_charter_sources
        scope = source_data(self.project)[1]
        self.assertEqual(scope["migratableFte"], "9.0000")
        self.assertTrue(scope["migratableFteConfirmed"])
        sources = build_charter_sources(self.project)[0]
        fact = next(fact for fact in sources["facts"] if fact["label"].startswith("Migratable FTE"))
        self.assertEqual(fact["value"], 9)

    def test_manual_value_changes_clear_confirmation_and_jl_changes_do_not_override_it(self):
        self.assertEqual(self.save(self.payload()).status_code, 200)
        response = self.save({"migratableFte": "8", "migratableFteManual": True})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.data["migratableFteConfirmed"])
        self.assertEqual(response.data["migratableFte"], "8.0000")
        response = self.save({"lines": [{
            "jobLevel": "JL2",
            "allocations": [{
                "gsc": "GSC Singapore", "country": "Singapore", "migratableFte": 1,
            }],
        }]})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["migratableFte"], "8.0000")
        response = self.save({"migratableFteConfirmed": True})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["migratableFteConfirmed"])

    def test_invalid_manual_values_are_rejected_without_partial_saves(self):
        for value in (-1, True, "NaN", "Infinity", "0.5", "8.25", "0.00001", "100000000"):
            response = self.save({**self.payload(), "migratableFte": value})
            self.assertEqual(response.status_code, 400, response.data)
        self.assertEqual(self.save({"migratableFteConfirmed": "true"}).status_code, 400)
        self.assertEqual(self.save({"migratableFteConfirmed": True}).status_code, 400)
        self.statement.refresh_from_db()
        self.assertIsNone(self.statement.migratable_fte)
        self.assertFalse(self.statement.migratable_fte_confirmed)
        self.assertEqual(self.statement.assumptions, "")

    def test_legacy_value_is_not_silently_confirmed_or_exposed_as_manual_downstream(self):
        from api.services.business_case import source_data
        self.statement.lines.update(migratable_fte=2)
        response = self.client.get(self.url)
        self.assertIsNone(response.data["migratableFte"])
        self.assertFalse(response.data["migratableFteConfirmed"])
        self.assertIsNone(source_data(self.project)[1]["migratableFte"])

    def test_exception_fte_is_grouped_by_reason_from_non_migratable_rows(self):
        rows = [
            ("Order Management", "Create Order", "Create order", "0.5000", "Legal Issues", "No", "GSC", "group_1"),
            ("Order Management", "Create Order", "Create order", "1.2500", "Legal Issues", "No", "Area", "group_2"),
            ("Order Management", "Create Order", "Amend order", "0.2500", "Already in GSC", "No", "GSC", "group_2"),
            ("Billing & Invoicing", "Invoice Check", "Check invoice", "0.7500", "Language Barrier", "No", "GSC", "group_1"),
            ("Claims", "Claims Intake", "Review claim", "5.0000", "Legal Issues", "Yes", "No", "group_2"),
        ]
        for index, (l2, l3, task_name, fte, exception, is_migratable, catalogue_ownership, group_id) in enumerate(rows):
            OpportunityAssessment.objects.create(
                migration_request_id=self.project.migration_request_id,
                l2=l2,
                l3=l3,
                task_name=task_name,
                migratable_to_gsc=catalogue_ownership,
                fte_calculation=fte,
                scope_details={
                    "method": "cat",
                    "row_id": f"{group_id}_{index}",
                    "mgsc": is_migratable,
                    "exc": exception,
                },
            )

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["exceptionGroups"], [
            {
                "exception": "Already in GSC",
                "fteCalculation": "0.2500",
            },
            {
                "exception": "Language Barrier",
                "fteCalculation": "0.7500",
            },
            {
                "exception": "Legal Issues",
                "fteCalculation": "1.7500",
            },
        ])
        self.assertEqual(response.data["exceptionL2L3Groups"], [
            {
                "l2": "Billing & Invoicing",
                "l3": "Invoice Check",
                "tasks": 1,
                "exceptionFte": "0.7500",
            },
            {
                "l2": "Order Management",
                "l3": "Create Order",
                "tasks": 2,
                "exceptionFte": "2.0000",
            },
        ])

    def test_lock_does_not_require_manual_not_agreed_fte_values(self):
        payload = self.payload("lock")
        for line in payload["lines"]:
            line.pop("notAgreedFte")

        response = self.save(payload)

        self.assertEqual(response.status_code, 200, response.data)
        self.assertTrue(response.data["pageLocked"])

    def test_page_lock_blocks_narrative_fte_upload_and_admin_updates(self):
        self.upload()
        self.assertEqual(self.save(self.payload("lock")).status_code, 200)
        for payload in ({"assumptions": "Bypass"}, self.payload()):
            self.assertEqual(self.save(payload).status_code, 409)
        self.assertEqual(self.upload().status_code, 409)
        self.assertEqual(self.upload("evidence/JL3/").status_code, 409)
        self.client.credentials(HTTP_X_USER_EMAIL="local.dev@localhost")
        response = self.client.post("/api/migration-dashboard/scope-statements/data/", {
            "uniqueData": [{"statement_id": self.statement.pk, "assumptions": "Admin bypass"}],
        }, format="json")
        self.assertEqual(response.status_code, 400)
        self.statement.refresh_from_db()
        self.assertEqual(self.statement.assumptions, "Systems remain available")

    def test_super_admin_can_edit_scope_without_role_assignment(self):
        ProjectAttributesAccess.objects.create(email="manager@example.com", is_super_admin=True)
        self.client.credentials(HTTP_X_USER_EMAIL="manager@example.com")
        page = self.client.get(self.url)
        self.assertEqual(page.status_code, 200, page.data)
        self.assertTrue(page.data["canEdit"])
        response = self.save({"assumptions": "Super Admin update"})
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["assumptions"], "Super Admin update")
        response = self.client.post("/api/migration-dashboard/scope-statements/data/", {
            "uniqueData": [{"statement_id": self.statement.pk, "assumptions": "Super Admin database update"}],
        }, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["updated_count"], 1)
        self.statement.refresh_from_db()
        self.assertEqual(self.statement.assumptions, "Super Admin database update")

    def test_unlock_clears_legacy_partial_locks_and_preserves_files(self):
        self.upload()
        self.statement.lines.filter(job_level="JL2").update(locked_at=timezone.now(), locked_by="legacy")
        self.assertTrue(self.client.get(self.url).data["pageLocked"])
        response = self.save({"action": "unlock", "reason": "Review legacy values"})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.data["pageLocked"])
        self.assertFalse(self.statement.lines.filter(locked_at__isnull=False).exists())
        self.assertEqual(len(response.data["attachments"]), 1)
        self.assertEqual(self.save(self.payload()).status_code, 200)

    def test_lock_unlock_and_relock_preserve_values_and_files(self):
        self.upload()
        response = self.save(self.payload("lock"))
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["completionStatus"], "secured")
        self.assertEqual(response.data["migratableFte"], "6.0000")
        self.assertEqual(self.save({"action": "save", "assumptions": "Bypass lock"}).status_code, 409)
        self.assertEqual(self.save({"action": "unlock"}).status_code, 400)
        self.assertEqual(self.upload().status_code, 409)
        response = self.save({"action": "unlock", "reason": "Update planned scope"})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.data["pageLocked"])
        self.assertEqual(response.data["completionStatus"], "in_progress")
        self.assertEqual(response.data["auditLog"][-1]["reason"], "Update planned scope")
        self.assertEqual(response.data["assumptions"], "Systems remain available")
        self.assertEqual(len(response.data["attachments"]), 1)
        self.assertEqual(self.upload().status_code, 201)
        self.assertEqual(self.save(self.payload("lock")).data["completionStatus"], "secured")

    def test_stale_revision_and_invalid_line_do_not_change_saved_values(self):
        self.upload()
        self.assertEqual(self.save({**self.payload(), "revision": 0}).status_code, 409)
        payload = self.payload()
        payload["lines"][2]["allocations"][0]["migratableFte"] = -1
        self.assertEqual(self.save(payload).status_code, 400)
        self.assertTrue(all(line.migratable_fte is None for line in self.statement.lines.all()))
        self.assertEqual(self.edit_post(self.url + "attachments/", {
            "revision": "0", "file": SimpleUploadedFile("stale.pdf", b"pdf"),
        }, format="multipart").status_code, 409)
        self.assertEqual(ScopeStatementEvidence.objects.count(), 1)

    def test_legacy_endpoint_creates_shared_attachment_and_access_is_enforced(self):
        self.assertEqual(self.upload("evidence/JL2/").status_code, 201)
        self.assertIsNone(ScopeStatementEvidence.objects.get().line_id)
        self.client.credentials(HTTP_X_USER_EMAIL="other@example.com")
        self.assertEqual(self.upload().status_code, 403)
        item = ScopeStatementEvidence.objects.get()
        self.assertEqual(self.client.get(self.url + f"evidence/download/{item.pk}/").status_code, 403)
