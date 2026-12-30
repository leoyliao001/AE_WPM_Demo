from copy import deepcopy
from io import StringIO
from unittest.mock import patch

from django.core import mail
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from api.models import (
    AccessEnablement, BusinessCase, MigrationIntakeSubmission, MigrationTeam, ProjectAttributesAccess,
    ProjectGanttPlan, ProjectResources, ScopeStatement, ScopeStatementLine, StakeholderRegistration,
)
from api.services.business_case import build_business_case
from api.services.project_artefacts import IT_ITEMS
from api.test_page_edit_helpers import PageEditTestMixin


class ProjectArtefactTests(PageEditTestMixin, TestCase):
    def setUp(self):
        self.project = MigrationIntakeSubmission.objects.create(
            migration_request_id="ARTEFACT-TEST", requestor="owner@example.com",
            project_name="Artefact test", fte_number="1", region="EUR", areas=["EME"],
            countries=["Egypt"], products=["General Ocean"], default_location_strategies=["Pune"],
        )
        self.scope = ScopeStatement.objects.create(
            project=self.project, migratable_fte=1, migratable_fte_confirmed=True, status="submitted",
        )
        for level in ("JL1", "JL2", "JL3", "JL4"):
            ScopeStatementLine.objects.create(
                statement=self.scope, job_level=level, migratable_fte=1 if level == "JL2" else 0, locked_at=timezone.now(),
            )
        self.client = APIClient()
        self.client.credentials(HTTP_X_USER_EMAIL="owner@example.com")
        self.base = f"/api/migration-dashboard/projects/{self.project.pk}/"
        self.registry = StakeholderRegistration.objects.create(
            project=self.project,
            team_members=[
                {"id": "gsc", "fullName": "GSC", "email": "gsc@example.com"},
                {"id": "area", "fullName": "Area", "email": "area@example.com"},
                {"id": "viewer", "fullName": "Viewer", "email": "viewer@example.com"},
            ],
            assignments={
                "gsc_leaders": {"personIds": ["gsc"], "lockedAt": "2026-10-28"},
                "area_poc": {"personIds": ["area"], "lockedAt": "2026-10-28"},
            },
        )

    def get(self, kind):
        return self.client.get(self.base + kind + "/")

    def post(self, kind, action="save", **changes):
        current = self.get(kind)
        self.assertEqual(current.status_code, 200, current.data)
        data = current.data
        payload = {
            "revision": data["revision"], "sourceVersion": data["source"]["version"],
            "action": action,
        }
        for key in ("rows", "systems", "barriers", "itItems"):
            if key in data:
                payload[key] = deepcopy(data[key])
        payload.update(changes)
        return self.edit_post(self.base + kind + "/", payload, page=kind)

    def resource(self, efficiency=False):
        return {
            "id": "position-1", "cohort": "", "site": "Pune", "hiringType": "Efficiency" if efficiency else "External",
            "language": "English", "pidCreationDate": "2026-01-01", "gscPid": "P60068789",
            "deletedPid": "D201" if efficiency else "", "jobLevel": "", "region": "EUR", "area": "EME", "country": "Egypt",
            "areaPid": "A401", "areaApmmId": "ABC123", "releaseDate": "2027-01-01",
            "requisitionId": "R301", "hiringStatus": "Onboarded", "remarks": "Ready",
            "plannedDoj": "2027-01-01", "actualDoj": "2027-01-02", "apmmId": "ABC123",
        }

    def system(self, secured=True):
        return {"id": "system-1", "systemId": "salesforce", "accessType": "Ocean profile", "usersNeeded": 1, "isSecured": secured}

    def barrier(self):
        return {"id": "barrier-1", "systemLineId": "system-1", "type": "Licensing",
                "owner": "it@example.com", "targetDate": "2020-01-01", "description": "Licence required"}

    def ready_access(self):
        response = self.post("access-enablement", systems=[self.system()])
        self.assertEqual(response.status_code, 200, response.data)
        self.client.credentials(HTTP_X_USER_EMAIL="gsc@example.com")
        response = self.post("access-enablement", "confirm_it",
                             itItems=[{"id": item["id"], "qtyConfirmed": 1} for item in IT_ITEMS],
                             confirmationComment="All equipment ready")
        self.assertEqual(response.status_code, 200, response.data)
        self.client.credentials(HTTP_X_USER_EMAIL="owner@example.com")
        return response

    def test_get_is_read_only_and_population_uses_confirmed_migratable_fte(self):
        self.scope.migratable_fte = 9
        self.scope.migratable_fte_confirmed = True
        self.scope.save()
        for kind in ("resources", "access-enablement"):
            data = self.get(kind).data
            self.assertEqual(data["source"]["population"], 9)
            self.assertFalse(data["saved"])
        self.assertFalse(ProjectResources.objects.exists())
        self.assertFalse(AccessEnablement.objects.exists())

    def test_resources_site_options_match_selected_intake_location_strategy(self):
        self.project.default_location_strategies = ["Pune", "Pune", "Chennai"]
        self.project.custom_location_strategies = ["Shanghai"]
        self.project.location_strategy_custom = False
        self.project.save(update_fields=[
            "default_location_strategies", "custom_location_strategies", "location_strategy_custom",
        ])

        data = self.get("resources").data
        self.assertEqual(data["sites"], ["Pune", "Chennai"])
        self.assertEqual(data["siteOptions"], ["Pune", "Chennai"])
        self.assertEqual(
            self.post("resources", rows=[{**self.resource(), "site": "Shanghai"}]).status_code,
            400,
        )

        self.project.location_strategy_custom = True
        self.project.save(update_fields=["location_strategy_custom"])
        data = self.get("resources").data
        self.assertEqual(data["sites"], ["Shanghai"])
        self.assertEqual(data["siteOptions"], ["Shanghai"])
        self.assertEqual(
            self.post("resources", rows=[{**self.resource(), "site": "Shanghai"}]).status_code,
            200,
        )

    def test_acl_unsigned_outsider_viewer_and_permissions(self):
        self.client.credentials()
        self.assertEqual(self.get("resources").status_code, 401)
        self.client.credentials(HTTP_X_USER_EMAIL="outsider@example.com")
        self.assertEqual(self.get("resources").status_code, 403)
        self.client.credentials(HTTP_X_USER_EMAIL="viewer@example.com")
        self.assertEqual(self.get("resources").status_code, 200)
        self.assertEqual(self.post("resources", rows=[]).status_code, 403)
        self.assertEqual(self.post("access-enablement").status_code, 403)
        ProjectAttributesAccess.objects.create(email="admin@example.com", resources=True, access_enablement=True)
        self.client.credentials(HTTP_X_USER_EMAIL="admin@example.com")
        self.assertTrue(self.get("access-enablement").data["permissions"]["it"])
        self.assertEqual(self.post("resources", rows=[]).status_code, 200)

    def set_mobilization_dates(self, dates):
        items = {
            "resources-hr-joined" + (f"::{name}" if name else ""): {"plan": {"start": "2025-01-01", "end": end}}
            for name, end in dates.items()
        }
        ProjectGanttPlan.objects.update_or_create(project=self.project, defaults={"milestones": {"version": 1, "items": items}})

    def test_planned_doj_ignores_manual_dates_and_follows_gantt(self):
        row = {**self.resource(), "cohort": "Wave 1", "tentativeDoj": "2027-01-02"}
        response = self.post("resources", rows=[row])
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["rows"][0]["plannedDoj"], "")
        self.assertNotIn("tentativeDoj", response.data["rows"][0])
        self.set_mobilization_dates({"Wave 1": "2026-11-25"})
        response = self.post("resources", rows=[row])
        self.assertEqual(response.data["rows"][0]["plannedDoj"], "2026-11-25")
        self.set_mobilization_dates({})
        self.assertEqual(self.get("resources").data["rows"][0]["plannedDoj"], "")

    def test_resource_hiring_flow_confirm_freeze_reopen_and_history(self):
        manager = MigrationTeam.objects.create(role="Manager", email="manager@example.com")
        self.registry.assignments["migration_manager"] = {"personIds": [f"migration-team-{manager.id}"]}
        self.registry.save(update_fields=["assignments"])
        self.assertEqual(self.post("resources", rows=[self.resource()]).status_code, 200)
        response = self.post("resources", "submit_area")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertTrue(response.data["rows"][0]["areaLockedAt"])
        self.assertTrue(response.data["ready"])
        response = self.post("resources", "submit")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["status"], "confirmed")
        self.assertFalse(response.data["permissions"]["reopen"])
        self.assertEqual(response.data["migrationManagers"], ["manager@example.com"])
        self.assertEqual(self.post("resources").status_code, 409)
        self.assertEqual(self.post("resources", "reopen", reason="Change plan").status_code, 403)

        ProjectAttributesAccess.objects.create(email="admin@example.com", resources=True)
        self.client.credentials(HTTP_X_USER_EMAIL="admin@example.com")
        self.assertEqual(self.post("resources", "reopen", reason="Change plan").status_code, 403)

        ProjectAttributesAccess.objects.create(email="superadmin@example.com", is_super_admin=True)
        self.client.credentials(HTTP_X_USER_EMAIL="superadmin@example.com")
        super_admin_view = self.get("resources")
        self.assertEqual(super_admin_view.status_code, 200)
        self.assertTrue(super_admin_view.data["permissions"]["reopen"])
        response = self.post("resources", "reopen", reason="Admin unlock")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["auditLog"][-1]["reason"], "Admin unlock")
        self.assertEqual(self.post("resources", "submit").status_code, 200)

        self.client.credentials(HTTP_X_USER_EMAIL="manager@example.com")
        manager_view = self.get("resources")
        self.assertEqual(manager_view.status_code, 200)
        self.assertTrue(manager_view.data["permissions"]["reopen"])
        self.assertEqual(self.post("resources", "reopen", reason="").status_code, 400)
        response = self.post("resources", "reopen", reason="Change plan")
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.data["frozen"])
        self.assertEqual(response.data["auditLog"][-1]["reason"], "Change plan")

        self.client.credentials(HTTP_X_USER_EMAIL="owner@example.com")
        rows = response.data["rows"]
        rows[0]["remarks"] = "Updated after unlock"
        response = self.post("resources", rows=rows)
        self.assertEqual(response.status_code, 200, response.data)
        unlock_event = next(event for event in reversed(response.data["auditLog"]) if event["action"] == "reopen")
        self.assertEqual(unlock_event["reason"], "Change plan")
        self.assertEqual(unlock_event["unlockChanges"][-1]["changes"], [{
            "type": "field_updated", "positionId": "position-1", "position": "P60068789",
            "field": "Remarks", "from": "Ready", "to": "Updated after unlock",
        }])
        record = ProjectResources.objects.get(project=self.project)
        persisted_unlock = next(event for event in reversed(record.audit_log) if event["action"] == "reopen")
        self.assertEqual(persisted_unlock["unlockChanges"][-1]["changes"][0]["field"], "Remarks")

    def test_resource_cohort_and_job_level_persist_and_validate(self):
        row = {**self.resource(), "cohort": "Cohort A", "jobLevel": "JL2"}
        response = self.post("resources", rows=[row])
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["rows"][0]["cohort"], "Cohort A")
        self.assertEqual(response.data["rows"][0]["jobLevel"], "JL2")

        response = self.post("resources", rows=[{**row, "jobLevel": "JL5"}])
        self.assertEqual(response.status_code, 400)
        self.assertIn("JL1, JL2, JL3 or JL4", response.data["error"])

    def test_jl4_requires_positive_scope_migratable_fte(self):
        source = self.get("resources").data["source"]
        self.assertEqual(source["migratableFteByLevel"], {"JL1": 0, "JL2": 1, "JL3": 0, "JL4": 0})
        response = self.post("resources", rows=[{**self.resource(), "jobLevel": "JL4"}])
        self.assertEqual(response.status_code, 400)
        self.assertIn("JL4 is unavailable", response.data["error"])

        self.scope.lines.filter(job_level="JL2").update(migratable_fte=0)
        self.scope.lines.filter(job_level="JL4").update(migratable_fte=1)
        self.scope.revision += 1
        self.scope.save(update_fields=["revision"])
        response = self.post("resources", rows=[{**self.resource(), "jobLevel": "JL4"}])
        self.assertEqual(response.status_code, 200, response.data)

    def test_area_permissions_and_lock_cannot_be_bypassed(self):
        self.assertEqual(self.post("resources", rows=[self.resource()]).status_code, 200)
        self.client.credentials(HTTP_X_USER_EMAIL="area@example.com")
        response = self.post("resources", "submit_area")
        self.assertEqual(response.status_code, 200, response.data)
        row = response.data["rows"][0]
        self.assertEqual(self.post("resources", rows=[{**row, "areaPid": "A999"}]).status_code, 400)
        self.assertEqual(self.post("resources", rows=[{**row, "gscPid": "P60068799"}]).status_code, 403)
        self.assertEqual(self.post("resources", rows=[]).status_code, 403)
        response = self.post("resources", "reopen_area", reason="Correct area")
        self.assertEqual(response.status_code, 200)
        row = response.data["rows"][0]
        self.assertEqual(self.post("resources", rows=[{**row, "areaPid": "A999"}]).status_code, 200)

    def test_cohort_complete_per_tab_locks_fields_and_area_submits_per_cohort(self):
        first = {**self.resource(), "cohort": "Cohort 1", "jobLevel": "JL2", "pidCreationDate": ""}
        second = {**self.resource(), "id": "position-2", "cohort": "Cohort 2", "jobLevel": "JL2", "gscPid": "P60068788"}
        self.assertEqual(self.post("resources", rows=[first, second]).status_code, 200)
        response = self.post("resources", "complete_cohort", tab="execution", cohort="Cohort 1")
        self.assertEqual(response.status_code, 400)
        self.assertIn("PID Creation Date", response.data["error"])
        rows = [{**first, "pidCreationDate": "2026-01-01"}, second]
        self.assertEqual(self.post("resources", rows=rows).status_code, 200)
        response = self.post("resources", "complete_cohort", tab="execution", cohort="Cohort 1")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["cohortCompletion"]["execution"]["Cohort 1"]["by"], "owner@example.com")
        self.assertEqual(response.data["cohortCompletion"]["hr"], {})
        locked = self.post("resources", rows=[{**rows[0], "language": "French"}, second])
        self.assertEqual(locked.status_code, 400)
        self.assertIn("Reopen", locked.data["error"])
        self.assertEqual(self.post("resources", rows=[{**rows[0], "remarks": "HR note"}, second]).status_code, 200)
        self.assertEqual(self.post("resources", "reopen_cohort", tab="execution", cohort="Cohort 1", reason="Fix").status_code, 403)

        response = self.post("resources", "submit_area", cohort="Cohort 2")
        self.assertEqual(response.status_code, 200, response.data)
        locks = {row["cohort"]: bool(row["areaLockedAt"]) for row in response.data["rows"]}
        self.assertEqual(locks, {"Cohort 1": False, "Cohort 2": True})

    def test_cohort_tabs_feed_their_own_gantt_milestones_and_reopen_clears_only_that_cohort(self):
        from api.services.gantt_derived import derived_states

        manager = MigrationTeam.objects.create(role="Manager", email="manager@example.com")
        self.registry.assignments["migration_manager"] = {"personIds": [f"migration-team-{manager.id}"]}
        self.registry.save(update_fields=["assignments"])
        cohorts = ["Cohort 1", "Cohort 2"]
        rows = [
            {**self.resource(), "cohort": "Cohort 1", "jobLevel": "JL2"},
            {**self.resource(), "id": "position-2", "cohort": "Cohort 2", "jobLevel": "JL2", "gscPid": "P60068788"},
        ]
        self.assertEqual(self.post("resources", rows=rows).status_code, 200)
        gantt_url = self.base + "gantt/"

        def visible_cohorts(mode, names):
            data = self.client.get(gantt_url).data
            self.assertFalse(data["resources_ready"])
            self.assertEqual(data["cohort_mode"], mode)
            self.assertEqual(data["cohort_names"], names)
            tracked = {
                milestone["id"]: milestone["cohorts"]
                for stage in data["milestoneTree"]["stages"]
                for artefact in stage["artefacts"] for milestone in artefact["milestones"]
                if milestone["cohortTracked"]
            }
            if names:
                self.assertIn("resources-execution-complete", tracked)
                self.assertIn("resources-hr-joined", tracked)
                for leaves in tracked.values():
                    self.assertEqual([leaf["cohort"] for leaf in leaves], names)
            else:
                self.assertFalse(tracked)
            return tracked

        execution = visible_cohorts("cohorts", cohorts)["resources-execution-complete"]
        self.assertEqual([bool(leaf["completedAt"]) for leaf in execution], [False, False])

        def gantt():
            states = derived_states(self.project, cohorts)
            return {
                milestone: [states[f"{milestone}::{cohort}"]["complete"] for cohort in cohorts]
                for milestone in ("resources-execution-complete", "resources-hr-joined", "resources-area-pid-release")
            }

        self.assertEqual(self.post("resources", "complete_cohort", tab="execution", cohort="Cohort 1").status_code, 200)
        self.assertEqual(self.post("resources", "complete_cohort", tab="hr", cohort="Cohort 2").status_code, 200)
        execution = visible_cohorts("cohorts", cohorts)["resources-execution-complete"]
        self.assertEqual([bool(leaf["completedAt"]) for leaf in execution], [True, False])
        dates = {"start": "2027-01-04", "end": "2027-01-08"}
        first_item = {"resources-hr-joined::Cohort 1": {"plan": dates}}
        hidden_item = {"resources-hr-joined::Cohort 2": {"plan": dates}}
        self.assertEqual(self.edit_request("put", gantt_url, {"milestones": hidden_item}, page="gantt").status_code, 200)
        self.assertEqual(self.edit_request("put", gantt_url, {"milestones": first_item}, page="gantt").status_code, 200)
        self.assertEqual(self.post("resources", "submit_area", cohort="Cohort 1").status_code, 200)
        self.assertEqual(gantt(), {
            "resources-execution-complete": [True, False],
            "resources-hr-joined": [False, True],
            "resources-area-pid-release": [True, False],
        })
        self.assertEqual(derived_states(self.project, cohorts)["resources-execution-complete::Cohort 1"]["completedBy"], "owner@example.com")
        self.assertEqual(self.post("resources", "complete_cohort", tab="execution", cohort="Cohort 2").status_code, 200)
        self.assertEqual(visible_cohorts("cohorts", cohorts)["resources-hr-joined"][0]["plan"], dates)

        self.client.credentials(HTTP_X_USER_EMAIL="manager@example.com")
        self.assertEqual(self.post("resources", "reopen_cohort", tab="execution", cohort="Cohort 1").status_code, 400)
        self.assertEqual(self.post("resources", "reopen_cohort", tab="execution", cohort="Cohort 1", reason="Fix PID").status_code, 200)
        execution = visible_cohorts("cohorts", cohorts)["resources-execution-complete"]
        self.assertEqual([bool(leaf["completedAt"]) for leaf in execution], [False, True])
        self.assertEqual(self.edit_request("put", gantt_url, {"milestones": hidden_item}, page="gantt").status_code, 200)
        self.client.credentials(HTTP_X_USER_EMAIL="area@example.com")
        self.assertEqual(self.post("resources", "reopen_area", cohort="Cohort 1", reason="Correct area").status_code, 200)
        self.assertEqual(gantt(), {
            "resources-execution-complete": [False, True],
            "resources-hr-joined": [False, True],
            "resources-area-pid-release": [False, False],
        })
        self.client.credentials(HTTP_X_USER_EMAIL="owner@example.com")
        self.assertEqual(self.post("resources", "complete_cohort", tab="execution", cohort="Cohort 1").status_code, 200)
        self.assertEqual(visible_cohorts("cohorts", cohorts)["resources-hr-joined"][0]["plan"], dates)

    def test_efficiency_does_not_require_recruitment_and_preserves_actual_doj(self):
        response = self.post("resources", rows=[self.resource(True)])
        self.assertEqual(response.status_code, 200)
        row = response.data["rows"][0]
        self.assertEqual(row["hiringStatus"], "Not Applicable")
        self.assertEqual(row["requisitionId"], "")
        self.assertEqual(row["plannedDoj"], "")
        self.assertEqual(row["actualDoj"], "2027-01-02")
        self.assertEqual(self.post("resources", "submit_area").status_code, 200)
        self.assertEqual(self.post("resources", "submit").status_code, 200)

    def test_backfill_is_a_valid_hiring_type(self):
        response = self.post("resources", rows=[{**self.resource(), "hiringType": "Backfill"}])
        self.assertEqual(response.status_code, 200, response.data)
        row = response.data["rows"][0]
        self.assertEqual(row["hiringStatus"], "Not Applicable")
        self.assertEqual(row["requisitionId"], "")
        self.assertEqual(row["plannedDoj"], "")

    def test_empty_hiring_type_is_preserved_in_drafts_but_required_to_submit(self):
        row = {
            **self.resource(),
            "hiringType": "",
            "hiringStatus": "Pending",
            "requisitionId": "",
            "plannedDoj": "",
            "actualDoj": "",
            "apmmId": "",
        }
        response = self.post("resources", rows=[row])
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["rows"][0]["hiringType"], "")

        response = self.post("resources", "submit")
        self.assertEqual(response.status_code, 400, response.data)
        self.assertIn("Choose a Hiring Type", response.data["error"])

    def test_resources_language_options_match_intake_language_catalogue(self):
        data = self.get("resources").data
        self.assertIn("Mandarin Chinese", data["languages"])
        self.assertIn("Vietnamese", data["languages"])
        self.assertNotIn("Other", data["languages"])
        response = self.post(
            "resources",
            rows=[{**self.resource(), "language": "Mandarin Chinese"}],
        )
        self.assertEqual(response.status_code, 200, response.data)

    def test_intern_and_temporary_are_recruitment_hiring_types(self):
        self.project.default_location_strategies = ["Chengdu"]
        self.project.save(update_fields=["default_location_strategies"])
        for hiring_type in ("Intern", "Temporary"):
            response = self.post(
                "resources",
                rows=[{**self.resource(), "site": "Chengdu", "hiringType": hiring_type}],
            )
            self.assertEqual(response.status_code, 200, response.data)
            row = response.data["rows"][0]
            self.assertEqual(row["hiringStatus"], "Onboarded")
            self.assertEqual(row["requisitionId"], "R301")

    def test_temporary_is_unavailable_for_restricted_gsc_sites(self):
        for site in ("Mumbai", "Chennai", "Pune"):
            response = self.post(
                "resources",
                rows=[{**self.resource(), "site": site, "hiringType": "Temporary"}],
            )
            self.assertEqual(response.status_code, 400)
            self.assertIn("Temporary is unavailable", response.data["error"])

    def test_resource_identifier_format_validation(self):
        valid = self.resource()
        self.assertEqual(self.post("resources", rows=[valid]).status_code, 200)
        self.assertEqual(self.post("resources", rows=[{**valid, "gscPid": "g12345678"}]).status_code, 200)
        for value in ("GSC-001", "12G", "G101", "P6006878", "P600687890", "PP0068789"):
            response = self.post("resources", rows=[{**valid, "gscPid": value}])
            self.assertEqual(response.status_code, 400)
            self.assertIn("exactly 8 numbers", response.data["error"])
        for field, value in (
            ("deletedPid", "DEMO"),
            ("requisitionId", "R-301"),
        ):
            row = {**valid, field: value}
            if field == "deletedPid":
                row["hiringType"] = "Efficiency"
            response = self.post("resources", rows=[row])
            self.assertEqual(response.status_code, 400)
            self.assertIn("one alphabet followed only by numbers", response.data["error"])

    def test_unchanged_legacy_gsc_pid_does_not_block_saving_other_rows(self):
        from api.models import ProjectResources

        legacy = {**self.resource(), "id": "legacy", "gscPid": "G103"}
        self.assertEqual(self.post("resources", rows=[self.resource()]).status_code, 200)
        record = ProjectResources.objects.get(project=self.project)
        record.rows = [*record.rows, legacy]
        record.save()
        rows = ProjectResources.objects.get(project=self.project).rows
        edited = [{**rows[0], "gscPid": "P60068781"}, rows[1]]
        self.assertEqual(self.post("resources", rows=edited).status_code, 200, "legacy PID must not block saving")
        changed = self.post("resources", rows=[edited[0], {**rows[1], "gscPid": "G104"}])
        self.assertEqual(changed.status_code, 400)
        self.assertIn("exactly 8 numbers", changed.data["error"])

    def test_apmm_id_format_validation(self):
        valid = self.resource()
        self.assertEqual(self.post("resources", rows=[valid]).status_code, 200)
        for invalid in ("LYL18", "LYL118A", "LYL-118", "AB123", "123ABC", "A B123"):
            response = self.post(
                "resources",
                rows=[{**valid, "apmmId": invalid}],
            )
            self.assertEqual(response.status_code, 400)
            self.assertIn("3 letters followed by 3 numbers", response.data["error"])
        response = self.post(
            "resources",
            rows=[{**valid, "apmmId": "ABC123"}],
        )
        self.assertEqual(response.status_code, 200)

    def test_area_tab_field_format_validation(self):
        valid = self.resource()
        invalid_cases = (
            ("areaPid", "AREA-001"),
            ("areaApmmId", "A-001"),
            ("releaseDate", "2027/01/01"),
        )
        for field, value in invalid_cases:
            response = self.post(
                "resources",
                rows=[{**valid, field: value}],
            )
            self.assertEqual(response.status_code, 400)

        response = self.post(
            "resources",
            rows=[{
                **valid,
                "areaPid": "A401",
                "areaApmmId": "ABC123",
                "releaseDate": "2027-01-01",
            }],
        )
        self.assertEqual(response.status_code, 200)

    def test_resource_validation_is_atomic_and_scope_required(self):
        self.assertEqual(self.post("resources", rows=[self.resource()]).status_code, 200)
        for row in ({**self.resource(), "actualDoj": "bad"}, {**self.resource(), "hiringType": "invalid"},
                    {**self.resource(), "hiringStatus": "Onboarded", "apmmId": ""}):
            self.assertEqual(self.post("resources", rows=[row]).status_code, 400)
        self.assertEqual(ProjectResources.objects.get().revision, 1)
        self.scope.status = "draft"
        self.scope.save()
        self.scope.lines.update(locked_at=None)
        self.assertIsNone(self.get("resources").data["source"]["population"])
        self.assertEqual(self.post("resources", "submit").status_code, 400)

    def test_access_barrier_required_validation_and_resolution_history(self):
        self.assertEqual(self.post("access-enablement", systems=[self.system(False)]).status_code, 400)
        self.assertFalse(AccessEnablement.objects.exists())
        for change in ({"owner": "not-email"}, {"targetDate": "bad"}, {"description": "x" * 501}):
            self.assertEqual(self.post("access-enablement", systems=[self.system(False)], barriers=[{**self.barrier(), **change}]).status_code, 400)
        response = self.post("access-enablement", systems=[self.system(False)], barriers=[self.barrier()])
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["summary"]["overdueBarriers"], 1)
        self.assertEqual(response.data["status"], "at_risk")
        self.assertEqual(self.post("access-enablement", barriers=[]).status_code, 400)
        response = self.post("access-enablement", systems=[self.system()])
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["barriers"][0]["status"], "resolved")
        self.assertTrue(response.data["barriers"][0]["resolvedAt"])
        self.assertEqual(response.data["summary"]["openBarriers"], 0)
        barrier = response.data["barriers"][0]
        self.assertEqual(self.post("access-enablement", barriers=[{**barrier, "description": "tamper"}]).status_code, 400)

    def test_it_role_separation_ready_submit_and_freeze(self):
        self.assertEqual(self.post("access-enablement", "confirm_it").status_code, 403)
        response = self.ready_access()
        self.assertTrue(response.data["summary"]["ready"])
        self.assertEqual(response.data["itConfirmation"]["by"], "gsc@example.com")
        self.assertEqual(response.data["itItems"][0]["updatedBy"], "gsc@example.com")
        response = self.post("access-enablement", "submit")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["frozen"])
        self.assertEqual(self.post("access-enablement").status_code, 409)
        self.assertFalse(response.data["permissions"]["reopen"])
        self.assertEqual(self.post("access-enablement", "reopen", reason="Update equipment").status_code, 403)
        ProjectAttributesAccess.objects.create(email="admin@example.com", access_enablement=True)
        self.client.credentials(HTTP_X_USER_EMAIL="admin@example.com")
        self.assertEqual(self.post("access-enablement", "reopen", reason="Update equipment").status_code, 403)

        manager = MigrationTeam.objects.create(role="Manager", email="manager@example.com")
        self.registry.assignments["migration_manager"] = {"personIds": [f"migration-team-{manager.id}"]}
        self.registry.save(update_fields=["assignments"])
        self.client.credentials(HTTP_X_USER_EMAIL="manager@example.com")
        self.assertTrue(self.get("access-enablement").data["permissions"]["reopen"])
        self.assertEqual(self.post("access-enablement", "reopen", reason="").status_code, 400)
        response = self.post("access-enablement", "reopen", reason="Update equipment")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["itConfirmation"], {})
        self.assertEqual(response.data["auditLog"][-1]["reason"], "Update equipment")

    def test_access_gantt_completion_uses_confirm_action_time_and_user(self):
        from datetime import timedelta
        from django.utils.dateparse import parse_datetime
        from api.models import AccessEnablement
        from api.views.project_gantt import _phase_tracker_states

        self.ready_access()
        self.assertEqual(self.post("access-enablement", "submit").status_code, 200)
        record = AccessEnablement.objects.get(project=self.project)
        confirmed = [entry for entry in record.audit_log if entry["action"] == "submit"][-1]
        AccessEnablement.objects.filter(pk=record.pk).update(
            updated_at=timezone.now() + timedelta(days=3), updated_by="later@example.com"
        )
        state = _phase_tracker_states(self.project)["phase-access-enablement"]
        self.assertEqual(state["status"], "secured")
        self.assertEqual(state["completedBy"], "owner@example.com")
        self.assertEqual(state["completedAt"], parse_datetime(confirmed["at"]))

    def test_it_quantity_edit_reopens_confirmation(self):
        self.ready_access()
        self.client.credentials(HTTP_X_USER_EMAIL="gsc@example.com")
        items = [{"id": item["id"], "qtyConfirmed": 1} for item in IT_ITEMS]
        items[0]["qtyConfirmed"] = 0
        response = self.post("access-enablement", itItems=items)
        self.assertEqual(response.status_code, 200, response.data)
        self.assertFalse(response.data["summary"]["itConfirmed"])
        self.assertFalse(response.data["summary"]["ready"])
        self.assertEqual(response.data["itConfirmation"], {})
        self.assertEqual(self.post("access-enablement", "confirm_it").status_code, 400)
        self.assertEqual(self.post("access-enablement", systems=[self.system(False)], barriers=[self.barrier()]).status_code, 403)

    def test_source_change_invalidates_confirmation_and_secured_status(self):
        import hashlib
        import json
        from api.models import AccessEnablement
        from api.services.project_artefacts import scope_source
        from api.views.project_gantt import _phase_tracker_states

        self.ready_access()
        self.assertEqual(self.post("access-enablement", "submit").status_code, 200)
        # Versions stored before the revision was dropped from the hash stay valid.
        source = scope_source(self.project)
        legacy = hashlib.sha256(json.dumps({
            key: source[key] for key in ("scopeRevision", "status", "reviewRequired", "population", "migratableFteByLevel")
        }, sort_keys=True).encode()).hexdigest()
        record = AccessEnablement.objects.get(project=self.project)
        AccessEnablement.objects.filter(pk=record.pk).update(
            source_version=legacy, it_confirmation={**record.it_confirmation, "sourceVersion": legacy},
        )
        # Unlocking / re-completing Scope bumps the revision without changing population or FTE.
        self.scope.revision += 1
        self.scope.save()
        data = self.get("access-enablement").data
        self.assertEqual(data["status"], "confirmed")
        self.assertTrue(data["summary"]["itConfirmed"])
        state = _phase_tracker_states(self.project)["phase-access-enablement"]
        self.assertEqual(state["status"], "secured")
        self.assertFalse(state["needsReview"])

        self.scope.lines.filter(job_level="JL3").update(migratable_fte=1)
        data = self.get("access-enablement").data
        self.assertEqual(data["status"], "needs_review")
        self.assertFalse(data["summary"]["itConfirmed"])
        self.assertTrue(data["frozen"])
        state = _phase_tracker_states(self.project)["phase-access-enablement"]
        self.assertEqual(state["status"], "in_progress")
        self.assertTrue(state["needsReview"])
        ProjectAttributesAccess.objects.create(email="superadmin@example.com", is_super_admin=True)
        self.client.credentials(HTTP_X_USER_EMAIL="superadmin@example.com")
        self.assertEqual(self.post("access-enablement", "reopen", reason="Review new Scope").status_code, 200)

    def test_stale_revision_and_scope_versions_are_rejected(self):
        for kind in ("resources", "access-enablement"):
            data = self.get(kind).data
            response = self.edit_post(self.base + kind + "/", {
                "revision": 99, "sourceVersion": data["source"]["version"],
            }, page=kind)
            self.assertEqual(response.status_code, 409)
            response = self.edit_post(self.base + kind + "/", {"revision": 0, "sourceVersion": "stale"}, page=kind)
            self.assertEqual(response.status_code, 409)
        self.assertFalse(ProjectResources.objects.exists())
        self.assertFalse(AccessEnablement.objects.exists())

    def test_catalogue_and_quantities_are_validated(self):
        for system in ({**self.system(), "systemId": "not-catalogue"}, {**self.system(), "usersNeeded": True},
                       {**self.system(), "isSecured": "yes"}):
            self.assertEqual(self.post("access-enablement", systems=[system]).status_code, 400)
        self.client.credentials(HTTP_X_USER_EMAIL="local.dev@localhost")
        self.assertEqual(self.post("access-enablement", itItems=[{"id": item["id"], "qtyConfirmed": 2} for item in IT_ITEMS]).status_code, 400)

    def test_landing_only_shows_locked_business_case_capacity(self):
        response = self.client.get("/api/migration-dashboard/resources/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        self.assertIsNone(response.data["rows"][0]["pipelineFte"])
        self.assertEqual(response.data["rows"][0]["approvalStatus"], "Not locked")
        record = BusinessCase.objects.create(project=self.project, status="submitted")
        record.source_fingerprint = build_business_case(self.project, record)[3]
        record.save(update_fields=["source_fingerprint"])
        response = self.client.get("/api/migration-dashboard/resources/")
        self.assertEqual(response.data["rows"][0]["pipelineFte"], "1.0000")
        self.scope.status = "draft"
        self.scope.save()
        response = self.client.get("/api/migration-dashboard/resources/")
        self.assertIsNone(response.data["rows"][0]["pipelineFte"])
        self.client.credentials(HTTP_X_USER_EMAIL="outsider@example.com")
        self.assertEqual(self.client.get("/api/migration-dashboard/resources/").data["count"], 0)

    def test_bowler_counts_execution_dates_independently_across_years(self):
        self.set_mobilization_dates({"Wave 1": "2025-12-15", "Wave 2": "2026-02-01"})
        ProjectResources.objects.create(project=self.project, rows=[
            {"cohort": "Wave 1", "plannedDoj": "2025-12-15", "actualDoj": "2026-01-03", "apmmId": "PRIVATE-ID"},
            {"cohort": "Wave 2", "plannedDoj": "2026-02-01", "actualDoj": "2026-03-01", "apmmId": ""},
            {"cohort": "Wave 2", "actualDoj": "", "apmmId": "PRIVATE-ID"},
            {"cohort": "Wave 2", "actualDoj": None},
        ])
        url = "/api/migration-dashboard/bowlers/"
        response = self.client.get(url, {"year": 2026})
        self.assertEqual(response.status_code, 200)
        report, = response.data["projects"]
        self.assertEqual((report["product"], report["region"], report["area"]), ("General Ocean", "EUR", "EME"))
        self.assertEqual(report["countries"], ["Egypt"])
        wave_one, wave_two = report["cohorts"]
        self.assertEqual((wave_one["cohort"], sum(wave_one["planned"]), wave_one["actual"][0]), ("Wave 1", 0, 1))
        self.assertEqual(wave_two["cohort"], "Wave 2")
        self.assertEqual(wave_two["planned"], [0, 3] + [0] * 10)
        self.assertEqual(wave_two["actual"], [0, 0, 1] + [0] * 9)
        self.assertNotContains(response, "PRIVATE-ID")
        previous, = self.client.get(url, {"year": 2025}).data["projects"][0]["cohorts"]
        self.assertEqual((previous["planned"][11], sum(previous["actual"])), (1, 0))

    def test_bowler_hypercare_counts_positions_by_end_and_last_completed_kpi(self):
        from api.models import BaselineKpiRecord

        ProjectResources.objects.create(project=self.project, rows=[
            {"cohort": "A"}, {"cohort": "A", "hiringType": "Efficiency"}, {"cohort": "B"},
            {"cohort": "C"}, {"cohort": ""},
        ])
        ProjectGanttPlan.objects.create(project=self.project, milestones={"version": 1, "items": {
            "hypercare-performance-closed::A": {"plan": {"start": "2025-12-22", "end": "2026-01-30"}},
            "hypercare-performance-closed::B": {"plan": {"start": "2026-01-26", "end": "2026-02-01"}},
        }})
        closed = {"hypercareClosedAt": "2026-02-15T12:00:00"}
        BaselineKpiRecord.objects.create(project=self.project, state={"cohorts": {
            "A": {"setupSubmitted": True, "kpis": [{"hypercareClosedAt": "2026-03-02T10:00:00"}, closed]},
            "B": {"setupSubmitted": True, "kpis": [closed, {}]},
            "C": {"setupSubmitted": True, "kpis": [closed]},
        }})
        url = "/api/migration-dashboard/bowlers/"
        report, = self.client.get(url, {"year": 2026}).data["projects"]
        a, b, c = report["cohorts"]
        self.assertEqual(a["hypercarePlanned"], [2] + [0] * 11)
        self.assertEqual(a["hypercareActual"], [0, 0, 2] + [0] * 9)
        self.assertEqual(b["hypercarePlanned"], [0, 1] + [0] * 10)
        self.assertEqual(b["hypercareActual"], [0] * 12)
        self.assertEqual(c["hypercarePlanned"], [0] * 12)
        self.assertEqual(c["hypercareActual"], [0, 1] + [0] * 10)
        self.assertEqual(self.client.get(url, {"year": 2025}).data["projects"][0]["cohorts"], [])

    def test_bowler_deletion_requires_only_both_area_ids_and_valid_release_date(self):
        area = {
            "areaPid": "A401", "areaApmmId": "ABC123",
        }
        ProjectResources.objects.create(project=self.project, rows=[
            {**area, "cohort": "Wave 1", "releaseDate": "2026-01-31", "plannedDoj": "2025-12-05"},
            {**area, "cohort": "Wave 1", "releaseDate": "2026-02-01"},
            {**area, "cohort": "Wave 1", "releaseDate": "2026-02-04", "country": " "},
            {**area, "cohort": "Wave 1", "releaseDate": "2026-02-05", "areaPid": " "},
            {**area, "cohort": "Wave 1", "releaseDate": "2026-02-06", "areaApmmId": ""},
            {**area, "cohort": "Wave 1", "releaseDate": ""},
            {**area, "cohort": "Wave 1", "releaseDate": "2026-02-30"},
            {**area, "cohort": "Wave 1", "releaseDate": "2025-12-31"},
        ])
        url = "/api/migration-dashboard/bowlers/"
        response = self.client.get(url, {"year": 2026})
        cohort, = response.data["projects"][0]["cohorts"]
        self.assertEqual(cohort["areaPidDeletion"], [1, 2] + [0] * 10)
        self.assertEqual(sum(cohort["actual"]), 0)
        self.assertNotContains(response, "ABC123")
        previous, = self.client.get(url, {"year": 2025}).data["projects"][0]["cohorts"]
        self.assertEqual(previous["areaPidDeletion"], [0] * 11 + [1])

    def test_bowler_counts_all_positions_above_scope_capacity(self):
        self.set_mobilization_dates({"Default Cohort": "2026-01-05"})
        ProjectResources.objects.create(project=self.project, rows=[
            {"plannedDoj": "2026-01-05", "actualDoj": "2026-02-10", "apmmId": "ID-1"},
            {"plannedDoj": "2025-12-03"},
        ])
        report, = self.client.get("/api/migration-dashboard/bowlers/", {"year": 2026}).data["projects"]
        cohort, = report["cohorts"]
        self.assertEqual(cohort["cohort"], "Default Cohort")
        self.assertEqual(cohort["planned"], [2] + [0] * 11)
        self.assertEqual(cohort["actual"][1], 1)

    def test_bowler_reports_platform_totals_without_scope_or_project_membership(self):
        self.scope.delete()
        self.set_mobilization_dates({"Wave 1": "2026-01-05"})
        ProjectResources.objects.create(project=self.project, rows=[
            {"cohort": "Wave 1", "plannedDoj": "2026-01-05", "actualDoj": "2026-01-24", "apmmId": "ID-1"},
        ])
        url = "/api/migration-dashboard/bowlers/"
        self.client.credentials(HTTP_X_USER_EMAIL="viewer@example.com")
        report, = self.client.get(url, {"year": 2026}).data["projects"]
        self.assertEqual(report["cohorts"][0]["planned"][0], 1)
        self.assertEqual(report["cohorts"][0]["actual"][0], 1)
        self.client.credentials(HTTP_X_USER_EMAIL="outsider@example.com")
        self.assertEqual(self.client.get(url, {"year": 2026}).data["projects"], [report])
        self.assertEqual(self.client.get(url, {"year": "2026-01"}).status_code, 400)

    def test_resource_landing_returns_safe_project_date_and_hiring_aggregates(self):
        self.set_mobilization_dates({"Wave 1": "2027-01-01"})
        self.project.target_start_date = "2026-11-01"
        self.project.target_end_date = "2027-02-01"
        self.project.save(update_fields=["target_start_date", "target_end_date"])
        first_resource = self.resource()
        first_resource["cohort"] = "Wave 1"
        ProjectResources.objects.create(project=self.project, rows=[first_resource])

        response = self.client.get("/api/migration-dashboard/resources/")

        self.assertEqual(response.status_code, 200)
        row = response.data["rows"][0]
        self.assertEqual(row["targetStartDate"], "2026-11-01")
        self.assertEqual(row["targetEndDate"], "2027-02-01")
        self.assertEqual(row["resourceSummary"]["cohorts"], 1)
        self.assertEqual(row["resourceSummary"]["hiringStatusCounts"]["Onboarded"], 1)
        self.assertEqual(row["resourceSummary"]["pidCreated"], 1)
        self.assertEqual(row["resourceSummary"]["requisitionsRaised"], 1)
        self.assertEqual(row["resourceSummary"]["onboarded"], 1)
        self.assertEqual(row["resourceSummary"]["pidCreationMonths"], {"2026-01": 1})
        self.assertEqual(row["resourceSummary"]["plannedDojMonths"], {"2027-01": 1})
        self.assertNotIn("apmmId", row["resourceSummary"])
        self.assertNotIn("actualDoj", row["resourceSummary"])
        self.assertNotIn("remarks", row["resourceSummary"])

    def test_resource_landing_batches_non_approved_project_queries(self):
        for index in range(20):
            MigrationIntakeSubmission.objects.create(
                migration_request_id=f"PORTFOLIO-{index}", requestor="owner@example.com", project_name=f"Project {index}",
            )
        with self.assertNumQueries(6):
            response = self.client.get("/api/migration-dashboard/resources/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 21)

    def test_population_zero_can_be_explicitly_confirmed_without_fake_resource_rows(self):
        self.scope.migratable_fte = 0
        self.scope.migratable_fte_confirmed = True
        self.scope.save()
        self.scope.lines.update(migratable_fte=0)
        response = self.post("resources", "submit", rows=[])
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["status"], "confirmed")
        self.assertEqual(response.data["rows"], [])

    def test_legacy_confirmed_no_cohorts_moves_to_default_cohort(self):
        from importlib import import_module
        from django.apps import apps
        from api.models import ProjectMilestoneCompletion

        gantt = self.base + "gantt/"
        ProjectResources.objects.create(project=self.project, rows=[self.resource()],
                                        no_cohorts_required=True, status="confirmed")
        dates = {"start": "2027-01-04", "end": "2027-01-08"}
        ProjectGanttPlan.objects.create(project=self.project, milestones={"version": 1, "items": {
            "scope-finalized": {"plan": dates},
            "resources-hr-joined": {"plan": dates, "owner": {"email": "gsc@example.com", "name": "GSC"}},
        }})
        from django.utils import timezone
        ProjectMilestoneCompletion.objects.create(project=self.project, milestone_id="resources-hr-joined",
                                                  cohort="", completed_at=timezone.now(), completed_by="gsc@example.com")
        self.assertEqual(self.get("resources").data["cohortMode"], "default")
        self.assertEqual(self.get("resources").data["rows"][0]["cohort"], "Default Cohort")

        import_module("api.migrations.0105_resources_default_cohort_for_legacy") \
            .move_project_level_cohort_milestones(apps, None)

        self.assertFalse(ProjectResources.objects.get(project=self.project).no_cohorts_required)
        data = self.client.get(gantt).data
        self.assertEqual((data["cohort_mode"], data["cohort_names"]), ("default", ["Default Cohort"]))
        items = ProjectGanttPlan.objects.get(project=self.project).milestones["items"]
        self.assertEqual(items["scope-finalized"]["plan"], dates)
        self.assertNotIn("resources-hr-joined", items)
        self.assertEqual(items["resources-hr-joined::Default Cohort"]["plan"], dates)
        self.assertTrue(ProjectMilestoneCompletion.objects.filter(
            project=self.project, milestone_id="resources-hr-joined", cohort="Default Cohort").exists())
        self.assertEqual(self.get("resources").data["rows"][0]["plannedDoj"], "2027-01-08")

    def test_no_cohorts_choice_rejects_named_cohort_assignments(self):
        result = self.post("resources", rows=[{**self.resource(), "cohort": "Wave 1"}],
                           noCohortsRequired=True)
        self.assertEqual(result.status_code, 400)
        self.assertIn("at least one cohort", result.data["error"])

    def test_default_cohort_is_replaced_on_save_and_gantt_inherits_only_metadata(self):
        gantt = self.base + "gantt/"
        rows = [self.resource(), {**self.resource(), "id": "position-2", "gscPid": "P60068788"}]
        initial = self.client.get(gantt).data
        self.assertEqual((initial["cohort_mode"], initial["cohort_names"]), ("default", ["Default Cohort"]))
        draft = self.post("resources", rows=rows)
        self.assertEqual([row["cohort"] for row in draft.data["rows"]], ["Default Cohort"] * 2)

        dates = {"start": "2027-01-04", "end": "2027-01-08"}
        owner = {"email": "gsc@example.com", "name": "GSC"}
        response = self.edit_request("put", gantt, {"milestones": {
            "scope-finalized": {"plan": dates},
            "resources-hr-joined::Default Cohort": {
                "plan": dates, "owner": owner, "comments": [{"text": "Coordinate with HR"}],
            },
        }}, page="gantt")
        self.assertEqual(response.status_code, 200, response.data)

        draft = self.post("resources", rows=[{**rows[0], "cohort": "Wave 1"}, draft.data["rows"][1]])
        self.assertEqual(draft.status_code, 200, draft.data)
        self.assertEqual(draft.data["cohortMode"], "custom")
        self.assertEqual([row["cohort"] for row in draft.data["rows"]], ["Wave 1", ""])
        self.assertEqual([row["plannedDoj"] for row in draft.data["rows"]], ["", ""])
        self.assertEqual([row["actualDoj"] for row in draft.data["rows"]], ["2027-01-02"] * 2)
        self.assertEqual(self.client.get(gantt).data["cohort_names"], ["Wave 1"])
        items = ProjectGanttPlan.objects.get(project=self.project).milestones["items"]
        self.assertIsNone(items["resources-hr-joined::Wave 1"]["plan"])
        self.assertEqual(items["resources-hr-joined::Wave 1"]["owner"], owner)

        response = self.edit_request("put", gantt, {"milestones": {
            "resources-hr-joined::Wave 1": {"plan": dates, "owner": owner},
        }}, page="gantt")
        self.assertEqual(response.status_code, 200, response.data)
        result = self.post("resources", rows=[draft.data["rows"][0], {**rows[1], "cohort": "Wave 2"}])
        self.assertEqual(result.status_code, 200, result.data)
        data = self.client.get(gantt).data
        self.assertEqual(data["cohort_names"], ["Wave 1", "Wave 2"])
        items = ProjectGanttPlan.objects.get(project=self.project).milestones["items"]
        self.assertEqual(items["scope-finalized"]["plan"], dates)
        self.assertEqual(items["resources-hr-joined::Wave 1"]["plan"], dates)
        new_item = items["resources-hr-joined::Wave 2"]
        self.assertIsNone(new_item["plan"])
        self.assertEqual(new_item["owner"], owner)
        self.assertEqual([comment["text"] for comment in new_item["comments"]], ["Coordinate with HR"])

    def test_confirm_resources_rejects_an_empty_custom_cohort_draft(self):
        self.assertEqual(self.post("resources", rows=[{**self.resource(), "cohort": "Wave 1"}]).status_code, 200)
        self.assertEqual(self.post("resources", rows=[self.resource()]).status_code, 200)
        self.assertEqual(self.get("resources").data["cohortMode"], "custom")
        self.assertEqual(self.get("gantt").data["cohort_names"], [])
        response = self.post("resources", "submit")
        self.assertEqual(response.status_code, 400, response.data)
        self.assertIn("at least one cohort", response.data["error"])

    def test_resources_scope_change_invalidates_secured_status(self):
        self.assertEqual(self.post("resources", rows=[self.resource()]).status_code, 200)
        self.assertEqual(self.post("resources", "submit_area").status_code, 200)
        self.assertEqual(self.post("resources", "submit").status_code, 200)
        gantt = self.client.get(self.base + "gantt/").data
        self.assertTrue(gantt["resources_ready"])
        self.assertEqual(gantt["cohort_mode"], "default")
        self.scope.review_required = True
        self.scope.save()
        data = self.get("resources").data
        self.assertEqual(data["status"], "needs_review")
        self.assertTrue(data["frozen"])
        self.assertIsNone(data["source"]["population"])

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_overdue_reminders_are_real_emails_and_deduplicated_daily(self):
        self.assertEqual(self.post("access-enablement", systems=[self.system(False)], barriers=[self.barrier()]).status_code, 200)
        call_command("notify_enablement_barriers", stdout=StringIO())
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["it@example.com"])
        record = AccessEnablement.objects.get()
        self.assertTrue(record.barriers[0]["lastNotifiedAt"])
        self.assertEqual(record.audit_log[-1]["action"], "overdue_notification")
        call_command("notify_enablement_barriers", stdout=StringIO())
        self.assertEqual(len(mail.outbox), 1)

    def test_notification_failure_is_explicit_and_does_not_repeat_prior_success(self):
        response = self.post(
            "access-enablement",
            systems=[self.system(False), {**self.system(False), "id": "system-2", "systemId": "sap"}],
            barriers=[self.barrier(), {**self.barrier(), "id": "barrier-2", "systemLineId": "system-2"}],
        )
        self.assertEqual(response.status_code, 200, response.data)
        with patch("api.management.commands.notify_enablement_barriers.send_mail", side_effect=[1, OSError("SMTP unavailable")]):
            with self.assertLogs("api.management.commands.notify_enablement_barriers", level="ERROR"):
                with self.assertRaises(CommandError):
                    call_command("notify_enablement_barriers", stdout=StringIO())
        record = AccessEnablement.objects.get()
        self.assertTrue(record.barriers[0]["lastNotifiedAt"])
        self.assertFalse(record.barriers[1]["lastNotifiedAt"])
        with patch("api.management.commands.notify_enablement_barriers.send_mail", return_value=1) as send:
            call_command("notify_enablement_barriers", stdout=StringIO())
            self.assertEqual(send.call_count, 1)
