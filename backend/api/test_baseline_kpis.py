from django.test import TestCase
from rest_framework.test import APIClient

from api.models import (
    BaselineKpiRecord,
    MigrationIntakeSubmission,
    MigrationTeam,
    OpportunityAssessment,
    OpportunityAssessmentScope,
    ProjectResources,
    StakeholderRegistration,
)


class LeaseAwareAPIClient(APIClient):
    def credentials(self, **kwargs):
        if getattr(self, "edit_token", ""):
            super().post(self.lease_url, {"action": "release", "token": self.edit_token}, format="json")
            self.edit_token = ""
        super().credentials(**kwargs)

    def put(self, path, data=None, format=None, **extra):
        if path == self.baseline_url:
            if not getattr(self, "edit_token", ""):
                response = super().post(self.lease_url, {"action": "acquire"}, format="json")
                if response.status_code == 200:
                    self.edit_token = response.data["token"]
            if isinstance(data, dict):
                data = {**data, "editToken": getattr(self, "edit_token", "")}
        return super().put(path, data, format=format, **extra)


class BaselineKpiTests(TestCase):
    def setUp(self):
        self.project = MigrationIntakeSubmission.objects.create(
            migration_request_id="KPI-TEST",
            requested_date="2026-01-01",
            requestor="owner@example.com",
            project_name="KPI test project",
            migration_type="Full",
            migration_type_value="Full migration",
            region="EUR",
            areas=["CSE"],
            countries=["Croatia"],
            target_start_date="2026-02-01",
            function_name="Finance",
            proposed_scope="Project scope",
            fte_number="2",
        )
        self.manager = MigrationTeam.objects.create(role="Manager", email="manager@example.com")
        StakeholderRegistration.objects.create(
            project=self.project,
            team_members=[
                {"id": "area-poc", "email": "area-poc@example.com", "fullName": "Area POC"},
                {"id": "area-sme", "email": "area-sme@example.com", "fullName": "Area SME"},
                {"id": "gsc-sme", "email": "gsc-sme@example.com", "fullName": "GSC SME"},
                {"id": "gsc-leader", "email": "gsc-leader@example.com", "fullName": "GSC Leader"},
            ],
            assignments={
                "area_poc": {"personIds": ["area-poc"], "lockedAt": "2026-01-01"},
                "area_sme": {"personIds": ["area-sme"], "lockedAt": "2026-01-01"},
                "gsc_sme": {"personIds": ["gsc-sme"], "lockedAt": "2026-01-01"},
                "gsc_leaders": {"personIds": ["gsc-leader"], "lockedAt": "2026-01-01"},
                "migration_manager": {
                    "personIds": [f"migration-team-{self.manager.pk}"],
                    "lockedAt": "2026-01-01",
                },
            },
        )
        ProjectResources.objects.create(
            project=self.project,
            rows=[
                {"id": "r1", "cohort": "Cohort A"},
                {"id": "r2", "cohort": "Cohort A"},
                {"id": "r3", "cohort": "Cohort B"},
                {"id": "r4", "cohort": ""},
            ],
        )
        OpportunityAssessmentScope.objects.create(
            project=self.project,
            state={
                "mode": "cat",
                "catGroups": [
                    {
                        "id": "group-1",
                        "rows": [
                            {"id": "oa-1", "l2": "Order Management", "l3": "Create Order", "l4": "Create Sales Order"},
                            {"id": "oa-2", "l2": "Billing & Invoicing", "l3": "Invoice Check", "l4": "Validate Invoice"},
                        ],
                    },
                ],
            },
        )
        self.client = LeaseAwareAPIClient()
        self.url = f"/api/migration-dashboard/projects/{self.project.pk}/baseline-kpis/"
        self.client.baseline_url = self.url
        self.client.lease_url = f"/api/migration-dashboard/projects/{self.project.pk}/edit-lease/baseline-kpis/"

    def kpi(self, **overrides):
        return {
            "id": "kpi-1",
            "process": ["Create Order"],
            "dimension": "Service",
            "kpi": "Invoice processing SLA",
            "definition": "Invoices processed within target time",
            "frequency": "Weekly",
            "globalTarget": "97",
            "areaBaseline": "95",
            "measure": ">=",
            "targetBaseline": "Area",
            "weeklyValues": [None, None, None, None],
            **overrides,
        }

    def save_setup(self, cohort_name="Cohort A", countries=None, **kpi_overrides):
        self.client.credentials(HTTP_X_USER_EMAIL="area-poc@example.com")
        response = self.client.put(
            self.url,
            {
                "action": "setup",
                "revision": 0,
                "cohort": {
                    "name": cohort_name,
                    "countries": countries or ["Croatia"],
                    "startDate": "2026-02-01",
                    "kpis": [self.kpi(**kpi_overrides)],
                },
            },
            format="json",
        )
        return response

    def gantt(self, milestone):
        from api.services.gantt_derived import derived_states

        states = derived_states(self.project, ["Cohort A", "Cohort B"])
        return [states[f"{milestone}::{cohort}"]["complete"] for cohort in ("Cohort A", "Cohort B")]

    def test_get_uses_resource_cohorts_and_intake_region_area_countries(self):
        self.client.credentials(HTTP_X_USER_EMAIL="owner@example.com")
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual([cohort["name"] for cohort in response.data["cohorts"]], ["Cohort A", "Cohort B"])
        self.assertIn("Croatia", response.data["countries"])
        self.assertNotIn("Canada", response.data["countries"])
        self.assertEqual(response.data["processOptions"], ["Create Order", "Invoice Check"])
        self.assertEqual(response.data["permissions"]["people"]["areaPoc"], ["Area POC"])

    def test_process_options_follow_l3_values_from_the_active_task_method(self):
        scope = OpportunityAssessmentScope.objects.get(project=self.project)
        scope.state = {
            "mode": "task",
            "task": [
                {"id": "task-1", "l2": "Order Management", "l3": "Amend Order", "l4": "Update Existing Order"},
                {"id": "task-2", "l2": "Billing & Invoicing", "l3": "Invoice Reconciliation", "l4": "Reconcile Invoice"},
            ],
            "catGroups": [
                {"id": "stale", "rows": [{"l2": "Old Process", "l3": "Inactive L3", "l4": "Inactive L4"}]},
            ],
        }
        scope.save(update_fields=["state"])

        self.client.credentials(HTTP_X_USER_EMAIL="owner@example.com")
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(
            response.data["processOptions"],
            ["Amend Order", "Invoice Reconciliation"],
        )

    def test_process_options_fall_back_to_legacy_assessment_l3_values(self):
        OpportunityAssessmentScope.objects.filter(project=self.project).delete()
        OpportunityAssessment.objects.create(
            migration_request_id=self.project.migration_request_id,
            l2="Order Management",
            l3="Order Release",
            l4="Release Sales Order",
        )
        OpportunityAssessment.objects.create(
            migration_request_id=self.project.migration_request_id,
            l2="Order Management",
            l3="",
            l4="Should Not Be Used",
        )

        self.client.credentials(HTTP_X_USER_EMAIL="owner@example.com")
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["processOptions"], ["Order Release"])

    def test_setup_rejects_process_not_selected_in_opportunity_assessment(self):
        response = self.save_setup(process=["Order-to-Cash"])
        self.assertEqual(response.status_code, 400)
        self.assertIn("valid Process values", response.data["error"])

    def test_setup_accepts_multiple_selected_l3_processes(self):
        response = self.save_setup(process=["Create Order", "Invoice Check"])

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(
            response.data["cohorts"][0]["kpis"][0]["process"],
            ["Create Order", "Invoice Check"],
        )

    def test_existing_single_process_value_is_returned_as_a_selection_list(self):
        legacy_kpi = self.kpi(process="Order Management")
        BaselineKpiRecord.objects.create(
            project=self.project,
            state={
                "cohorts": {
                    "Cohort A": {
                        "setupSubmitted": True,
                        "kpis": [legacy_kpi],
                    },
                },
            },
        )

        self.client.credentials(HTTP_X_USER_EMAIL="owner@example.com")
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(
            response.data["cohorts"][0]["kpis"][0]["process"],
            ["Order Management"],
        )

    def test_weekly_results_are_rejected_until_kpi_setup_is_saved(self):
        self.client.credentials(HTTP_X_USER_EMAIL="gsc-sme@example.com")
        response = self.client.put(
            self.url,
            {
                "action": "weekly",
                "revision": 0,
                "cohortName": "Cohort A",
                "kpis": [{"id": "kpi-1", "weeklyValues": [None, None, None, None]}],
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("Save the KPI setup", response.data["error"])

    def test_setup_and_weekly_saves_are_separated_by_assigned_roles(self):
        self.client.credentials(HTTP_X_USER_EMAIL="owner@example.com")
        denied = self.client.put(
            self.url,
            {"action": "setup", "revision": 0, "cohort": {}},
            format="json",
        )
        self.assertEqual(denied.status_code, 403)

        setup = self.save_setup()
        self.assertEqual(setup.status_code, 200, setup.data)
        self.assertTrue(setup.data["cohorts"][0]["setupSubmitted"])
        self.assertTrue(setup.data["cohorts"][0]["setupLocked"])
        self.assertEqual(setup.data["revision"], 1)
        self.assertNotIn("comments", setup.data["cohorts"][0]["kpis"][0])

        record = BaselineKpiRecord.objects.get(project=self.project)
        record.state["cohorts"]["Cohort A"]["kpis"][0]["comments"] = ["legacy"] * 4
        record.save(update_fields=["state"])

        self.client.credentials(HTTP_X_USER_EMAIL="gsc-sme@example.com")
        weekly = self.client.put(
            self.url,
            {
                "action": "weekly",
                "revision": 1,
                "cohortName": "Cohort A",
                "kpis": [{
                    "id": "kpi-1",
                    "weeklyValues": ["90", None, None, None],
                }],
            },
            format="json",
        )
        self.assertEqual(weekly.status_code, 200, weekly.data)
        self.assertEqual(weekly.data["revision"], 2)
        stored_kpi = BaselineKpiRecord.objects.get(project=self.project).state["cohorts"]["Cohort A"]["kpis"][0]
        self.assertEqual(stored_kpi["weeklyValues"][0], "90")
        self.assertNotIn("comments", stored_kpi)

    def test_setup_lock_requires_manager_unlock_reason_and_relocks_on_save(self):
        setup = self.save_setup()
        self.assertEqual(setup.status_code, 200, setup.data)
        self.assertEqual(self.gantt("baseline-kpi-definition"), [True, False])

        self.client.credentials(HTTP_X_USER_EMAIL="area-poc@example.com")
        locked_edit = self.client.put(
            self.url,
            {
                "action": "setup",
                "revision": 1,
                "cohort": {
                    "name": "Cohort A",
                    "countries": ["Croatia"],
                    "startDate": "2026-02-01",
                    "kpis": [self.kpi(kpi="Updated KPI")],
                },
            },
            format="json",
        )
        self.assertEqual(locked_edit.status_code, 400)
        self.assertIn("setup is locked", locked_edit.data["error"])

        denied = self.client.put(
            self.url,
            {
                "action": "unlock",
                "revision": 1,
                "cohortName": "Cohort A",
                "reason": "Approved change.",
            },
            format="json",
        )
        self.assertEqual(denied.status_code, 403)

        self.client.credentials(HTTP_X_USER_EMAIL="manager@example.com")
        missing_reason = self.client.put(
            self.url,
            {"action": "unlock", "revision": 1, "cohortName": "Cohort A", "reason": " "},
            format="json",
        )
        self.assertEqual(missing_reason.status_code, 400)

        unlocked = self.client.put(
            self.url,
            {
                "action": "unlock",
                "revision": 1,
                "cohortName": "Cohort A",
                "reason": "Approved KPI definition change.",
            },
            format="json",
        )
        self.assertEqual(unlocked.status_code, 200, unlocked.data)
        cohort = unlocked.data["cohorts"][0]
        self.assertFalse(cohort["setupLocked"])
        self.assertEqual(self.gantt("baseline-kpi-definition"), [False, False])
        self.assertEqual(cohort["setupUnlockHistory"][-1]["by"], "manager@example.com")
        self.assertEqual(
            cohort["setupUnlockHistory"][-1]["reason"],
            "Approved KPI definition change.",
        )

        relocked = self.client.put(
            self.url,
            {
                "action": "setup",
                "revision": 2,
                "cohort": {
                    "name": "Cohort A",
                    "countries": ["Croatia"],
                    "startDate": "2026-02-01",
                    "kpis": [self.kpi(kpi="Updated KPI")],
                },
            },
            format="json",
        )
        self.assertEqual(relocked.status_code, 200, relocked.data)
        self.assertTrue(relocked.data["cohorts"][0]["setupLocked"])
        self.assertEqual(self.gantt("baseline-kpi-definition"), [True, False])
        stored = BaselineKpiRecord.objects.get(project=self.project).state["cohorts"]["Cohort A"]
        self.assertEqual(stored["setupUnlockHistory"][-1]["reason"], "Approved KPI definition change.")

    def test_additional_comments_are_persisted_and_limited_to_500_characters(self):
        too_long = self.save_setup(additionalComments="x" * 501)
        self.assertEqual(too_long.status_code, 400)
        self.assertIn("at most 500 characters", too_long.data["error"])
        self.assertFalse(BaselineKpiRecord.objects.exists())

        comments = "x" * 500
        setup = self.save_setup(additionalComments=comments)
        self.assertEqual(setup.status_code, 200, setup.data)
        self.assertEqual(setup.data["cohorts"][0]["kpis"][0]["additionalComments"], comments)
        stored_kpi = BaselineKpiRecord.objects.get(project=self.project).state["cohorts"]["Cohort A"]["kpis"][0]
        self.assertEqual(stored_kpi["additionalComments"], comments)

    def test_details_and_comments_can_be_saved_without_unlocking_kpi_definitions(self):
        setup = self.save_setup()
        self.assertEqual(setup.status_code, 200, setup.data)

        details = self.client.put(
            self.url,
            {
                "action": "details",
                "revision": 1,
                "cohort": {
                    "name": "Cohort A",
                    "countries": ["Croatia"],
                    "startDate": "2026-03-01",
                    "kpis": [{
                        "id": "kpi-1",
                        "additionalComments": "Review with the regional team.",
                        "kpi": "Attempt to change a locked definition",
                    }],
                },
            },
            format="json",
        )
        self.assertEqual(details.status_code, 200, details.data)
        cohort = details.data["cohorts"][0]
        self.assertTrue(cohort["setupLocked"])
        self.assertEqual(cohort["startDate"], "2026-03-01")
        self.assertEqual(cohort["kpis"][0]["kpi"], "Invoice processing SLA")
        self.assertEqual(
            cohort["kpis"][0]["additionalComments"],
            "Review with the regional team.",
        )

    def test_country_cannot_be_assigned_to_multiple_cohorts(self):
        first = self.save_setup()
        self.assertEqual(first.status_code, 200, first.data)
        self.client.credentials(HTTP_X_USER_EMAIL="area-poc@example.com")
        duplicate = self.client.put(
            self.url,
            {
                "action": "setup",
                "revision": 1,
                "cohort": {
                    "name": "Cohort B",
                    "countries": ["Croatia"],
                    "startDate": "2026-02-01",
                    "kpis": [self.kpi(id="kpi-2")],
                },
            },
            format="json",
        )
        self.assertEqual(duplicate.status_code, 400)
        self.assertIn("only be assigned to one Cohort", duplicate.data["error"])

    def test_setup_rejects_non_integer_baseline_targets(self):
        response = self.save_setup(globalTarget="97.5")
        self.assertEqual(response.status_code, 400)
        self.assertIn("whole number", response.data["error"])
        self.assertFalse(BaselineKpiRecord.objects.exists())

    def test_extension_requires_week_role_reason_and_stays_within_ten_weeks(self):
        setup = self.save_setup()
        self.assertEqual(setup.status_code, 200, setup.data)
        self.client.credentials(HTTP_X_USER_EMAIL="gsc-sme@example.com")
        no_reason = self.client.put(
            self.url,
            {
                "action": "extend",
                "revision": 1,
                "cohortName": "Cohort A",
                "additionalWeeks": 1,
                "reason": " ",
            },
            format="json",
        )
        self.assertEqual(no_reason.status_code, 400)

        extension = self.client.put(
            self.url,
            {
                "action": "extend",
                "revision": 1,
                "cohortName": "Cohort A",
                "additionalWeeks": 6,
                "reason": "Additional transition monitoring required.",
            },
            format="json",
        )
        self.assertEqual(extension.status_code, 200, extension.data)
        self.assertEqual(extension.data["cohorts"][0]["weeks"], 10)

        too_many = self.client.put(
            self.url,
            {
                "action": "extend",
                "revision": 2,
                "cohortName": "Cohort A",
                "additionalWeeks": 1,
                "reason": "One more week.",
            },
            format="json",
        )
        self.assertEqual(too_many.status_code, 400)
        self.assertIn("must not exceed 10", too_many.data["error"])

    def test_setup_records_definition_time_and_hypercare_closes_per_kpi(self):
        setup = self.save_setup()
        self.assertEqual(setup.status_code, 200, setup.data)
        cohort = setup.data["cohorts"][0]
        self.assertEqual(cohort["setupSubmittedBy"], "area-poc@example.com")
        self.assertTrue(cohort["setupSubmittedAt"])

        self.client.credentials(HTTP_X_USER_EMAIL="area-poc@example.com")
        denied = self.client.put(self.url, {"action": "close_hypercare", "revision": 1, "cohortName": "Cohort A", "kpiId": "kpi-1"}, format="json")
        self.assertEqual(denied.status_code, 403)
        self.client.credentials(HTTP_X_USER_EMAIL="gsc-sme@example.com")
        closed = self.client.put(self.url, {"action": "close_hypercare", "revision": 1, "cohortName": "Cohort A", "kpiId": "kpi-1"}, format="json")
        self.assertEqual(closed.status_code, 200, closed.data)
        kpi = closed.data["cohorts"][0]["kpis"][0]
        self.assertEqual(kpi["hypercareClosedBy"], "gsc-sme@example.com")
        self.assertEqual(self.gantt("hypercare-performance-closed"), [True, False])
        frozen = self.client.put(self.url, {
            "action": "weekly", "revision": 2, "cohortName": "Cohort A",
            "kpis": [{"id": "kpi-1", "weeklyValues": ["90", None, None, None]}],
        }, format="json")
        self.assertEqual(frozen.status_code, 200, frozen.data)
        self.assertEqual(frozen.data["cohorts"][0]["kpis"][0]["weeklyValues"], [None] * 4)
        extend = self.client.put(self.url, {
            "action": "extend", "revision": 3, "cohortName": "Cohort A", "additionalWeeks": 1, "reason": "More",
        }, format="json")
        self.assertEqual(extend.status_code, 400)

        self.client.credentials(HTTP_X_USER_EMAIL="manager@example.com")
        reopened = self.client.put(self.url, {
            "action": "reopen_hypercare", "revision": 3, "cohortName": "Cohort A", "kpiId": "kpi-1", "reason": "KPI regressed",
        }, format="json")
        self.assertEqual(reopened.status_code, 200, reopened.data)
        self.assertNotIn("hypercareClosedAt", reopened.data["cohorts"][0]["kpis"][0])
        self.assertEqual(self.gantt("hypercare-performance-closed"), [False, False])
        self.assertEqual(reopened.data["cohorts"][0]["hypercareHistory"][-1]["reason"], "KPI regressed")

    def test_group_overwrite_requires_manager_reason_and_keeps_countries(self):
        self.client.credentials(HTTP_X_USER_EMAIL="owner@example.com")
        other_country = next(country for country in self.client.get(self.url).data["countries"] if country != "Croatia")
        BaselineKpiRecord.objects.create(project=self.project, state={"cohorts": {
            "Cohort A": {"countries": ["Croatia"], "setupSubmitted": True, "kpis": [self.kpi(weeklyValues=["90", None, None, None])]},
            "Cohort B": {"countries": [other_country], "setupSubmitted": True, "kpis": [self.kpi(kpi="Different KPI")]},
        }})
        self.client.credentials(HTTP_X_USER_EMAIL="manager@example.com")
        mode = self.client.put(self.url, {"action": "mode", "revision": 0, "mode": "group"}, format="json")
        self.assertEqual(mode.status_code, 200, mode.data)
        payload = {
            "action": "group", "revision": 1, "groupId": "group-1", "name": "Shared",
            "members": ["Cohort A", "Cohort B"], "source": "Cohort A", "reason": "",
        }
        self.client.credentials(HTTP_X_USER_EMAIL="area-poc@example.com")
        self.assertEqual(self.client.put(self.url, payload, format="json").status_code, 403)
        self.client.credentials(HTTP_X_USER_EMAIL="manager@example.com")
        self.assertEqual(self.client.put(self.url, payload, format="json").status_code, 400)
        payload["reason"] = "Align the two Cohorts."
        grouped = self.client.put(self.url, payload, format="json")
        self.assertEqual(grouped.status_code, 200, grouped.data)
        first, second = grouped.data["cohorts"]
        self.assertEqual(first["kpis"], second["kpis"])
        self.assertEqual(first["countries"], ["Croatia"])
        self.assertEqual(second["countries"], [other_country])
        history = BaselineKpiRecord.objects.get(project=self.project).state["groupHistory"]
        self.assertEqual(history[-1]["reason"], "Align the two Cohorts.")
        self.assertEqual(history[-1]["by"], "manager@example.com")

        self.client.credentials(HTTP_X_USER_EMAIL="gsc-sme@example.com")
        weekly = self.client.put(self.url, {
            "action": "weekly", "revision": 2, "cohortName": "Cohort A",
            "kpis": [{"id": "kpi-1", "weeklyValues": ["80", None, None, None]}],
        }, format="json")
        self.assertEqual(weekly.status_code, 200, weekly.data)
        self.assertEqual([item["kpis"][0]["weeklyValues"][0] for item in weekly.data["cohorts"]], ["80", "80"])

        self.client.credentials(HTTP_X_USER_EMAIL="area-poc@example.com")
        details = self.client.put(self.url, {
            "action": "details", "revision": 3,
            "cohort": {"name": "Cohort A", "countries": ["Croatia"], "startDate": "2026-03-01",
                       "kpis": [{"id": "kpi-1", "additionalComments": "Shared note"}]},
        }, format="json")
        self.assertEqual(details.status_code, 200, details.data)
        self.assertTrue(all(cohort["startDate"] == "2026-03-01" for cohort in details.data["cohorts"]))
        self.assertTrue(all(cohort["kpis"][0]["additionalComments"] == "Shared note" for cohort in details.data["cohorts"]))

        self.client.credentials(HTTP_X_USER_EMAIL="manager@example.com")
        individual = self.client.put(self.url, {"action": "mode", "revision": 4, "mode": "individual"}, format="json")
        self.assertEqual(individual.status_code, 200, individual.data)
        self.assertEqual(individual.data["groups"], [])
        self.assertEqual(individual.data["cohorts"][1]["kpis"][0]["weeklyValues"][0], "80")
        self.client.credentials(HTTP_X_USER_EMAIL="gsc-sme@example.com")
        independent = self.client.put(self.url, {
            "action": "weekly", "revision": 5, "cohortName": "Cohort B",
            "kpis": [{"id": "kpi-1", "weeklyValues": ["75", None, None, None]}],
        }, format="json")
        self.assertEqual(independent.status_code, 200, independent.data)
        self.assertEqual([item["kpis"][0]["weeklyValues"][0] for item in independent.data["cohorts"]], ["80", "75"])
        self.client.credentials(HTTP_X_USER_EMAIL="manager@example.com")
        back = self.client.put(self.url, {"action": "mode", "revision": 6, "mode": "group"}, format="json")
        self.assertEqual(back.status_code, 200, back.data)
        self.assertEqual(back.data["groups"], [])

    def test_group_setup_requires_individual_countries_and_synchronizes_atomically(self):
        self.client.credentials(HTTP_X_USER_EMAIL="manager@example.com")
        self.assertEqual(self.client.put(self.url, {"action": "mode", "revision": 0, "mode": "group"}, format="json").status_code, 200)
        grouped = self.client.put(self.url, {
            "action": "group", "revision": 1, "groupId": "group-1", "name": "Shared",
            "members": ["Cohort A", "Cohort B"], "source": "Cohort A", "reason": "Shared plan",
        }, format="json")
        self.assertEqual(grouped.status_code, 200, grouped.data)
        self.client.credentials(HTTP_X_USER_EMAIL="area-poc@example.com")
        country = self.client.put(self.url, {
            "action": "country", "revision": 2, "cohortName": "Cohort A", "countries": ["Croatia"],
        }, format="json")
        self.assertEqual(country.status_code, 200, country.data)
        payload = {
            "action": "setup", "revision": 3, "cohort": {
                "name": "Cohort A", "countries": ["Croatia"], "startDate": "2026-03-01", "kpis": [self.kpi()],
            },
        }
        missing = self.client.put(self.url, payload, format="json")
        self.assertEqual(missing.status_code, 400)
        self.assertIn("Cohort B", missing.data["error"])
        self.assertEqual(BaselineKpiRecord.objects.get(project=self.project).revision, 3)
        countries = self.client.get(self.url).data["countries"]
        other = next(country for country in countries if country != "Croatia")
        country = self.client.put(self.url, {
            "action": "country", "revision": 3, "cohortName": "Cohort B", "countries": [other],
        }, format="json")
        self.assertEqual(country.status_code, 200, country.data)
        payload["revision"] = 4
        setup = self.client.put(self.url, payload, format="json")
        self.assertEqual(setup.status_code, 200, setup.data)
        first, second = setup.data["cohorts"]
        self.assertTrue(first["setupLocked"] and second["setupLocked"])
        self.assertEqual(self.gantt("baseline-kpi-definition"), [True, True])
        self.assertEqual(first["kpis"], second["kpis"])
        self.assertEqual(second["countries"], [other])
        self.assertEqual(second["startDate"], "2026-03-01")

        self.client.credentials(HTTP_X_USER_EMAIL="manager@example.com")
        unlocked = self.client.put(self.url, {
            "action": "unlock", "revision": 5, "cohortName": "Cohort A", "reason": "Update definitions",
        }, format="json")
        self.assertEqual(unlocked.status_code, 200, unlocked.data)
        self.assertTrue(all(not cohort["setupLocked"] for cohort in unlocked.data["cohorts"]))
        self.assertEqual(self.gantt("baseline-kpi-definition"), [False, False])
        self.assertTrue(all(cohort["setupUnlockHistory"][-1]["reason"] == "Update definitions" for cohort in unlocked.data["cohorts"]))

        self.client.credentials(HTTP_X_USER_EMAIL="area-poc@example.com")
        payload["revision"] = 6
        payload["cohort"]["kpis"] = [self.kpi(kpi="Revised KPI")]
        updated = self.client.put(self.url, payload, format="json")
        self.assertEqual(updated.status_code, 200, updated.data)
        self.assertTrue(all(cohort["kpis"][0]["kpi"] == "Revised KPI" for cohort in updated.data["cohorts"]))
        self.assertTrue(all(cohort["setupLocked"] for cohort in updated.data["cohorts"]))

        self.client.credentials(HTTP_X_USER_EMAIL="gsc-sme@example.com")
        extended = self.client.put(self.url, {
            "action": "extend", "revision": 7, "cohortName": "Cohort A",
            "additionalWeeks": 2, "reason": "Longer monitoring",
        }, format="json")
        self.assertEqual(extended.status_code, 200, extended.data)
        self.assertTrue(all(cohort["weeks"] == 6 for cohort in extended.data["cohorts"]))
        self.assertTrue(all(cohort["extensionReasons"][-1]["reason"] == "Longer monitoring" for cohort in extended.data["cohorts"]))

    def test_group_only_source_can_edit_but_other_countries_remain_editable(self):
        self.client.credentials(HTTP_X_USER_EMAIL="manager@example.com")
        countries = self.client.get(self.url).data["countries"]
        other = next(country for country in countries if country != "Croatia")
        third = next(country for country in countries if country not in {"Croatia", other})
        record = BaselineKpiRecord.objects.create(project=self.project, state={
            "mode": "group",
            "groups": [{"id": "group-1", "name": "Shared", "members": ["Cohort A", "Cohort B"]}],
            "groupHistory": [{"groupId": "group-1", "source": "Cohort B"}],
            "cohorts": {
                "Cohort A": {"countries": ["Croatia"], "setupSubmitted": True, "kpis": [self.kpi()]},
                "Cohort B": {"countries": [other], "setupSubmitted": True, "kpis": [self.kpi()]},
            },
        })
        self.assertEqual(self.client.get(self.url).data["groups"][0]["source"], "Cohort B")
        for action in ("setup", "details", "unlock", "weekly", "extend"):
            payload = {
                "action": action, "revision": 0, "cohortName": "Cohort A",
                "cohort": {"name": "Cohort A"}, "reason": "Test",
            }
            response = self.client.put(self.url, payload, format="json")
            self.assertEqual(response.status_code, 403, (action, response.data))
        record.refresh_from_db()
        self.assertEqual(record.revision, 0)

        country = self.client.put(self.url, {
            "action": "country", "revision": 0, "cohortName": "Cohort A", "countries": [third],
        }, format="json")
        self.assertEqual(country.status_code, 200, country.data)
        self.assertEqual(country.data["cohorts"][0]["countries"], [third])
        self.assertEqual(country.data["groups"][0]["source"], "Cohort B")
        weekly = self.client.put(self.url, {
            "action": "weekly", "revision": 1, "cohortName": "Cohort B",
            "kpis": [{"id": "kpi-1", "weeklyValues": ["80", None, None, None]}],
        }, format="json")
        self.assertEqual(weekly.status_code, 200, weekly.data)
        self.assertEqual([cohort["kpis"][0]["weeklyValues"][0] for cohort in weekly.data["cohorts"]], ["80", "80"])
        self.assertEqual(weekly.data["cohorts"][0]["countries"], [third])

        changed = self.client.put(self.url, {
            "action": "group", "revision": 2, "groupId": "group-1", "name": "Shared",
            "members": ["Cohort A", "Cohort B"], "source": "Cohort A", "reason": "Change editor",
        }, format="json")
        self.assertEqual(changed.status_code, 200, changed.data)
        self.assertEqual(changed.data["groups"][0]["source"], "Cohort A")
        self.assertEqual(BaselineKpiRecord.objects.get(project=self.project).state["groups"][0]["source"], "Cohort A")
        denied = self.client.put(self.url, {
            "action": "weekly", "revision": 3, "cohortName": "Cohort B",
            "kpis": [{"id": "kpi-1", "weeklyValues": ["90", None, None, None]}],
        }, format="json")
        self.assertEqual(denied.status_code, 403)

    def test_group_without_available_source_requires_manager_to_choose_one(self):
        self.client.credentials(HTTP_X_USER_EMAIL="manager@example.com")
        BaselineKpiRecord.objects.create(project=self.project, state={
            "mode": "group",
            "groups": [{"id": "group-1", "name": "Shared", "members": ["Cohort A", "Cohort B"], "source": "Removed"}],
        })
        self.assertEqual(self.client.get(self.url).data["groups"][0]["source"], "")
        response = self.client.put(self.url, {
            "action": "setup", "revision": 0, "cohort": {"name": "Cohort A"},
        }, format="json")
        self.assertEqual(response.status_code, 409)
        self.assertIn("no available source", response.data["error"])

    def test_group_rejects_duplicate_members_and_stale_revisions(self):
        self.client.credentials(HTTP_X_USER_EMAIL="manager@example.com")
        self.assertEqual(self.client.put(self.url, {"action": "mode", "revision": 0, "mode": "group"}, format="json").status_code, 200)
        group = {
            "action": "group", "revision": 1, "groupId": "group-1", "name": "First",
            "members": ["Cohort A"], "source": "Cohort A", "reason": "Create group",
        }
        self.assertEqual(self.client.put(self.url, group, format="json").status_code, 200)
        self.assertEqual(self.client.put(self.url, group, format="json").status_code, 409)
        group.update({"revision": 2, "groupId": "group-2", "name": "Second"})
        conflict = self.client.put(self.url, group, format="json")
        self.assertEqual(conflict.status_code, 400)
        self.assertIn("only belong to one group", conflict.data["error"])
        self.assertEqual(BaselineKpiRecord.objects.get(project=self.project).revision, 2)

    def test_draft_saves_incomplete_setup_by_role_without_locking(self):
        self.client.credentials(HTTP_X_USER_EMAIL="area-poc@example.com")
        draft = self.client.put(self.url, {"action": "draft", "revision": 0, "cohorts": [{
            "name": "Cohort A", "countries": ["Croatia"], "startDate": "",
            "kpis": [{"id": "kpi-1", "process": [], "kpi": "Half done", "globalTarget": "", "weeklyValues": ["1"] * 4}],
        }]}, format="json")
        self.assertEqual(draft.status_code, 200, draft.data)
        cohort = draft.data["cohorts"][0]
        self.assertFalse(cohort["setupSubmitted"])
        self.assertEqual((cohort["countries"], cohort["kpis"][0]["kpi"]), (["Croatia"], "Half done"))
        self.assertEqual(cohort["kpis"][0]["weeklyValues"], [None] * 4)

        conflict = self.client.put(self.url, {"action": "draft", "revision": 1, "cohorts": [
            {"name": "Cohort B", "countries": ["Croatia"], "startDate": "", "kpis": []},
        ]}, format="json")
        self.assertEqual(conflict.status_code, 400)
        self.assertIn("only be assigned to one Cohort", conflict.data["error"])

        self.client.credentials(HTTP_X_USER_EMAIL="gsc-sme@example.com")
        weekly = self.client.put(self.url, {"action": "draft", "revision": 1, "cohorts": [{
            "name": "Cohort A", "countries": [], "startDate": "",
            "kpis": [{"id": "kpi-1", "kpi": "Changed", "weeklyValues": ["1"] * 4}],
        }]}, format="json")
        self.assertEqual(weekly.status_code, 200, weekly.data)
        self.assertEqual(weekly.data["cohorts"][0]["countries"], ["Croatia"])
        self.assertEqual(weekly.data["cohorts"][0]["kpis"][0]["kpi"], "Half done")

    def test_complete_artefact_requires_locked_setup_and_closed_hypercare(self):
        from api.views.project_gantt import _phase_tracker_states

        self.assertEqual(self.save_setup().status_code, 200)
        self.client.credentials(HTTP_X_USER_EMAIL="area-poc@example.com")
        other_country = next(c for c in self.client.get(self.url).data["countries"] if c != "Croatia")
        second = self.client.put(self.url, {"action": "setup", "revision": 1, "cohort": {
            "name": "Cohort B", "countries": [other_country], "startDate": "2026-02-01", "kpis": [self.kpi()],
        }}, format="json")
        self.assertEqual(second.status_code, 200, second.data)
        self.client.credentials(HTTP_X_USER_EMAIL="gsc-sme@example.com")
        self.assertEqual(self.client.put(self.url, {
            "action": "close_hypercare", "revision": 2, "cohortName": "Cohort A", "kpiId": "kpi-1",
        }, format="json").status_code, 200)

        blocked = self.client.put(self.url, {"action": "complete_artefact", "revision": 3}, format="json")
        self.assertEqual(blocked.status_code, 400)
        self.assertEqual(blocked.data["blockers"], ["Cohort B: close Hypercare for 1 of 1 KPI."])

        self.assertEqual(self.client.put(self.url, {
            "action": "close_hypercare", "revision": 3, "cohortName": "Cohort B", "kpiId": "kpi-1",
        }, format="json").status_code, 200)
        completed = self.client.put(self.url, {"action": "complete_artefact", "revision": 4}, format="json")
        self.assertEqual(completed.status_code, 200, completed.data)
        self.assertEqual(completed.data["artefactCompletion"]["by"], "gsc-sme@example.com")
        phase = _phase_tracker_states(self.project, include_charter_review=False)["phase-baseline-kpis"]
        self.assertEqual((phase["status"], phase["completedBy"]), ("secured", "gsc-sme@example.com"))

        locked = self.client.put(self.url, {"action": "draft", "revision": 5, "cohorts": []}, format="json")
        self.assertEqual(locked.status_code, 409)
        self.assertEqual(self.client.put(self.url, {"action": "unlock_artefact", "revision": 5, "reason": "x"}, format="json").status_code, 403)

        self.client.credentials(HTTP_X_USER_EMAIL="manager@example.com")
        self.assertEqual(self.client.put(self.url, {"action": "unlock_artefact", "revision": 5}, format="json").status_code, 400)
        unlocked = self.client.put(self.url, {"action": "unlock_artefact", "revision": 5, "reason": "Fix KPI"}, format="json")
        self.assertEqual(unlocked.status_code, 200, unlocked.data)
        self.assertIsNone(unlocked.data["artefactCompletion"])
        self.assertEqual(unlocked.data["artefactHistory"][-1]["reason"], "Fix KPI")
