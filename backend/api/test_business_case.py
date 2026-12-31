from copy import deepcopy
from unittest.mock import patch

from django.test import TestCase
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from rest_framework.test import APIClient

from api.models import (
    ApprovalInput, ApprovalWorkflow, BusinessCase, BusinessCaseCostRate,
    MigrationIntakeSubmission, MigrationTeam, OpportunityAssessment, ProjectAttributesAccess, ProjectGanttPlan, ScopeStatement, ScopeStatementLine,
    StakeholderRegistration, UserNameList,
)
from api.test_page_edit_helpers import PageEditTestMixin


def assign_final_approvers(project, elt=None, gsc_head=None, locked=True):
    registration, _ = StakeholderRegistration.objects.get_or_create(project=project)
    members = {person["id"]: person for person in registration.team_members}
    for code, email in (("elt", elt), ("gsc_head_1", gsc_head)):
        if email:
            members.setdefault(email, {"id": email, "fullName": email, "email": email})
            registration.assignments[code] = {
                "personIds": [email], **({"lockedAt": timezone.now().isoformat()} if locked else {}),
            }
    registration.team_members = list(members.values())
    registration.save()


class OnlineBusinessCaseTests(PageEditTestMixin, TestCase):
    edit_page = "business-case"

    def setUp(self):
        self.project = MigrationIntakeSubmission.objects.create(
            migration_request_id="BC-ONLINE-TEST", requested_date="27 Oct 2026",
            requestor="owner@example.com", project_name="Online BC",
            migration_type="1:1 migration", migration_type_value="one_to_one",
            region="EUR", function_name="Ocean", products=["Documentation"],
            proposed_scope="Transfer documentation", fte_number="98",
            countries=["Denmark"], default_location_strategies=["GSC Mumbai"],
            business_owner="Business Owner", target_start_date="2027-02-01", target_end_date="2027-06-30",
        )
        self.client = APIClient()
        self.client.credentials(HTTP_X_USER_EMAIL="owner@example.com")
        self.url = f"/api/migration-dashboard/projects/{self.project.pk}/business-case/"
        self.scope = ScopeStatement.objects.create(
            project=self.project, status="submitted", migratable_fte=98, migratable_fte_confirmed=True,
        )
        for level, count in (("JL1", 0), ("JL2", 58), ("JL3", 30), ("JL4", 10)):
            ScopeStatementLine.objects.create(statement=self.scope, job_level=level, migratable_fte=count, locked_at=timezone.now())
        StakeholderRegistration.objects.create(
            project=self.project,
            team_members=[{"id": "owner", "fullName": "Owner", "email": "owner@example.com"}],
            assignments={"area_poc": {"personIds": ["owner"], "lockedAt": timezone.now().isoformat()}},
        )
        ProjectGanttPlan.objects.create(project=self.project, milestones={"version": 1, "items": {
            "business-case-submitted": {
                "plan": None, "owner": {"email": "owner@example.com", "name": "Business Owner"}, "comments": [],
            },
        }})

    def rates(self):
        for level in ("JL2", "JL3", "JL4", "JL1"):
            for location, annual in (("Denmark", "100000"), ("GSC Mumbai", "25000")):
                BusinessCaseCostRate.objects.create(
                    location=location, job_level=level, annual_cost=annual,
                    currency="USD", usd_rate=1, year=2027, version="FY2027 v1",
                )

    def complete_pid_request(self, site="GSC Mumbai", levels=None):
        if levels is None:
            levels = ["JL2"] * 58 + ["JL3"] * 30 + ["JL4"] * 10
        return {
            "site": site, "customer": "Maersk Line", "unit": "HQ",
            "product": "Documentation", "area": "NEU", "subProcess": "Booking",
            "activity": "Process bookings", "manager": "Test manager", "releaseDate": "2027-02-01",
            "nature": "Permanent", "budgeted": "Yes", "confidential": "No",
            "numbers": [f"{i:03d}" for i in range(1, len(levels) + 1)],
            "fteDetails": [
                {"jobLevel": level, "country": "India", "jobRole": "Analyst", "businessUnit": "Operations",
                 "hireDate": "2027-03-01", "l1Manager": "Test manager", "workerType": "Permanent",
                 "costCenter": "CC1", "company": "Test company", "postingTitle": "Analyst",
                 "jobProfile": "Operations analyst", "frontlinePid": f"FL-{i}"}
                for i, level in enumerate(levels, 1)
            ],
        }

    def save(self, **overrides):
        self.project.refresh_from_db()
        record = BusinessCase.objects.filter(project=self.project).first()
        data = {
            "revision": record.revision if record else 0,
            "intakeVersion": self.project.updated_at.isoformat(),
            "sourceVersion": self.client.get(self.url).data.get("sourceVersion"),
            "details": {"rationale": "Consolidate operations", "expectedBenefits": "Standardization",
                        "risks": "KT capacity", "dependencies": "System access", "recommendation": "Proceed"},
            "financialInputs": {"oneTimeCost": "1850000", "adjustment": "150000", "adjustmentReason": "Extra KT travel"},
        }
        data.update(overrides)
        return self.edit_post(self.url + "save/", data)

    def test_budget_review_requires_transfer_before_final_routing_not_fbp(self):
        self.project.business_case_submission_date = timezone.now()
        self.project.save()
        ApprovalInput.objects.create(
            activity_function="Ocean", product="Documentation",
            bpm="review@example.com", fbp="fbp@example.com",
        )
        workflow = ApprovalWorkflow.objects.create(migration_request_id=self.project.migration_request_id)
        queue = "/api/approval-cycle/queue/?scope=bpm"
        access = "/api/approval-cycle/budget-review-access/"
        self.assertEqual(self.client.get(access).status_code, 403)
        self.assertEqual(self.client.get(queue).status_code, 403)
        self.client.credentials(HTTP_X_USER_EMAIL="fbp@example.com")
        self.assertEqual(self.client.get(access).status_code, 200)
        fbp_rows = self.client.get(queue).data["rows"]
        self.assertEqual(len(fbp_rows), 1)
        self.assertFalse(fbp_rows[0]["actionable"])
        ProjectAttributesAccess.objects.create(email="admin@example.com", is_super_admin=True)
        self.client.credentials(HTTP_X_USER_EMAIL="admin@example.com")
        self.assertEqual(self.client.get(access).status_code, 200)
        self.client.credentials(HTTP_X_USER_EMAIL="review@example.com")
        self.assertEqual(self.client.get(access).status_code, 200)
        row, = self.client.get(queue).data["rows"]
        self.assertEqual(row["reviewFte"], 98)
        decision = "/api/approval-cycle/decision/"
        payload = {"migration_request_id": workflow.migration_request_id, "role": "bpm", "action": "approved",
                   "budget_status": "beyond", "version": row["projectApproval"]["version"]}
        self.assertEqual(self.client.post(decision, payload, format="json").status_code, 400)
        self.assertEqual(self.client.post(decision, {**payload, "version": "old"}, format="json").status_code, 409)
        payload["evidence"] = SimpleUploadedFile("transfer.pdf", b"invalid")
        self.assertEqual(self.client.post(decision, payload, format="multipart").status_code, 400)
        payload["evidence"] = SimpleUploadedFile("transfer.eml", b"From: finance@example.com\r\n\r\nConfirmed")
        result = self.client.post(decision, payload, format="multipart")
        self.assertEqual(result.status_code, 200, result.data)
        self.assertIsNone(result.data["row"]["currentRole"])
        self.assertFalse(result.data["row"]["completed"])
        evidence = result.data["row"]["transferEvidence"]
        url = f"/api/approval-cycle/projects/{self.project.pk}/transfer/{evidence['id']}/"
        self.assertIn(b"Confirmed", self.client.get(url).content)
        self.client.credentials(HTTP_X_USER_EMAIL="owner@example.com")
        self.assertEqual(self.client.get(url).status_code, 403)

    def test_get_is_read_only_and_missing_rates_are_not_sample_values(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.data["saved"])
        self.assertFalse(response.data["financials"]["ready"])
        self.assertIsNone(response.data["financials"]["metrics"]["currentAnnualCost"])
        self.assertFalse(BusinessCase.objects.exists())
        self.assertEqual(response.data["savedSnapshot"], {})

    def test_manual_migratable_fte_flows_to_snapshot_without_changing_cost_basis(self):
        self.rates()
        baseline_response = self.save()
        self.assertEqual(baseline_response.status_code, 200, baseline_response.data)
        baseline = baseline_response.data
        self.scope.migratable_fte = "123.5"
        self.scope.migratable_fte_confirmed = True
        self.scope.save()
        response = self.save(action="submit")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["scope"]["migratableFte"], "123.5000")
        self.assertTrue(response.data["scope"]["migratableFteConfirmed"])
        self.assertEqual(response.data["financials"]["metrics"], baseline["financials"]["metrics"])
        snapshot = deepcopy(response.data["savedSnapshot"])
        self.assertEqual(snapshot["scope"]["migratableFte"], "123.5000")
        self.scope.migratable_fte = "124"
        self.scope.save()
        record = BusinessCase.objects.get()
        self.assertTrue(record.review_required)
        self.assertEqual(record.saved_snapshot, snapshot)
        current = self.client.get(self.url).data
        self.assertEqual(current["scope"]["migratableFte"], "124.0000")
        self.assertEqual(current["status"], "needs_review")

    def test_complete_snapshot_is_persisted_and_sources_do_not_overwrite_it(self):
        response = self.save()
        self.assertEqual(response.status_code, 200, response.data)
        snapshot = deepcopy(response.data["savedSnapshot"])
        self.assertEqual(snapshot["revision"], 1)
        for field in ("intake", "scope", "details", "financialInputs", "financials", "approval"):
            self.assertEqual(snapshot[field], response.data[field])
        self.assertFalse(snapshot["financials"]["ready"])
        self.assertEqual(snapshot["savedBy"], "owner@example.com")
        record = BusinessCase.objects.get()
        self.assertEqual(record.saved_snapshot, snapshot)
        self.assertEqual(record.financial_history[-1]["pageSnapshot"], snapshot)
        self.project.project_name = "Upstream changed"
        self.project.save()
        self.project.proposed_scope = "Changed scope"
        self.project.save()
        self.scope.save()
        current = self.client.get(self.url).data
        self.assertEqual(current["projectName"], "Upstream changed")
        self.assertEqual(current["savedSnapshot"], snapshot)
        response = self.save(action="refresh", details={"rationale": "New rationale"})
        self.assertEqual(response.status_code, 200, response.data)
        record.refresh_from_db()
        self.assertEqual(record.financial_history[0]["pageSnapshot"], snapshot)
        self.assertEqual(record.saved_snapshot["projectName"], "Upstream changed")
        self.assertEqual(record.saved_snapshot["details"]["rationale"], "New rationale")
        self.assertEqual(record.saved_snapshot["scope"]["inScope"], "Changed scope")
        self.assertEqual(record.saved_snapshot["revision"], 2)

    def test_failed_or_conflicting_save_does_not_replace_snapshot(self):
        self.save()
        record = BusinessCase.objects.get()
        snapshot = deepcopy(record.saved_snapshot)
        self.assertEqual(self.save(revision=0).status_code, 409)
        self.assertEqual(self.save(action="submit").status_code, 400)
        record.refresh_from_db()
        self.assertEqual(record.saved_snapshot, snapshot)
        self.assertEqual(len(record.financial_history), 1)

    def test_legacy_record_does_not_invent_complete_snapshots(self):
        BusinessCase.objects.create(project=self.project, revision=1)
        self.assertEqual(self.client.get(self.url).data["savedSnapshot"], {})
        self.assertEqual(self.save().status_code, 200)
        self.assertEqual(BusinessCase.objects.get().saved_snapshot["revision"], 2)

    def test_legacy_payback_values_are_hidden_from_business_case_snapshots(self):
        BusinessCase.objects.create(
            project=self.project,
            saved_snapshot={"financials": {"metrics": {"paybackMonths": "3.27", "annualGrossBenefit": "100.00"}}},
            financial_history=[{"financials": {"metrics": {"paybackMonths": "3.27", "annualGrossBenefit": "100.00"}}}],
        )
        response = self.client.get(self.url)
        self.assertNotIn("paybackMonths", response.data["savedSnapshot"]["financials"]["metrics"])
        self.assertNotIn("paybackMonths", response.data["financialHistory"][0]["financials"]["metrics"])
        self.assertEqual(response.data["savedSnapshot"]["financials"]["metrics"]["annualGrossBenefit"], "100.00")

    def test_exact_financial_formula_and_adjustment_audit(self):
        self.rates()
        response = self.save()
        self.assertEqual(response.status_code, 200, response.data)
        metrics = response.data["financials"]["metrics"]
        self.assertEqual(metrics, {
            "currentAnnualCost": "9800000.00", "futureAnnualCost": "2450000.00",
            "annualGrossBenefit": "7350000.00", "benefitPercent": "75.00",
            "netFirstYearBenefit": "5350000.00", "recurringAnnualBenefit": "7350000.00",
            "adjustedOneTimeCost": "2000000.00",
        })
        record = BusinessCase.objects.get()
        self.assertEqual(record.financial_history[0]["inputs"]["adjustmentReason"], "Extra KT travel")
        self.assertEqual(self.client.get(self.url).data["details"]["risks"], "KT capacity")

    def test_currency_conversion_and_zero_fte_levels(self):
        self.rates()
        BusinessCaseCostRate.objects.filter(location="Denmark").update(currency="EUR", usd_rate="1.08")
        response = self.save()
        self.assertEqual(response.data["financials"]["metrics"]["currentAnnualCost"], "10584000.00")
        self.assertEqual(response.data["financials"]["metrics"]["futureAnnualCost"], "2450000.00")

    def test_source_data_is_not_duplicated_or_overwritten(self):
        self.rates()
        response = self.save(scope={"migratableFte": 1})
        self.assertEqual(response.status_code, 200)
        self.scope.refresh_from_db()
        self.assertEqual(self.scope.migratable_fte, 98)
        record = BusinessCase.objects.get()
        self.assertNotIn("scope", record.details)

    def test_intake_edit_writes_same_record_and_audits_changes(self):
        response = self.save(intake={"project_name": "Updated original", "initial_rationale": "Rationale"})
        self.assertEqual(response.status_code, 200, response.data)
        self.project.refresh_from_db()
        self.assertEqual(self.project.project_name, "Updated original")
        self.assertEqual(MigrationIntakeSubmission.objects.count(), 1)
        self.assertEqual(self.project.intake_audit_log[-1]["changes"]["project_name"]["old"], "Online BC")

    def test_target_dates_are_read_only_in_business_case_intake(self):
        response = self.save(intake={
            "target_start_date": self.project.target_start_date,
            "target_end_date": self.project.target_end_date,
            "initial_rationale": "Dates unchanged",
        })
        self.assertEqual(response.status_code, 200, response.data)

        response = self.save(intake={"target_start_date": "2027-03-01"})
        self.assertEqual(response.status_code, 400, response.data)
        self.project.refresh_from_db()
        self.assertEqual(self.project.target_start_date, "2027-02-01")

    def test_business_owner_is_read_from_business_case_gantt_milestone(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["intake"]["business_owner"], "Business Owner")
        initial_source_version = response.data["sourceVersion"]

        plan = ProjectGanttPlan.objects.get(project=self.project)
        plan.milestones["items"]["business-case-submitted"]["owner"] = {
            "email": "alex@example.com", "name": "Alex Kim",
        }
        plan.save(update_fields=["milestones", "updated_at"])
        response = self.client.get(self.url)
        self.assertEqual(response.data["intake"]["business_owner"], "Alex Kim")
        self.assertNotEqual(response.data["sourceVersion"], initial_source_version)

        response = self.save(intake={"business_owner": "Manual Business Case Owner"})
        self.assertEqual(response.status_code, 400, response.data)
        self.project.refresh_from_db()
        self.assertEqual(self.project.business_owner, "Business Owner")

    def test_business_owner_is_blank_when_gantt_milestone_has_no_owner(self):
        plan = ProjectGanttPlan.objects.get(project=self.project)
        plan.milestones["items"]["business-case-submitted"]["owner"] = None
        plan.save(update_fields=["milestones", "updated_at"])

        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["intake"]["business_owner"], "")

    def test_business_owner_directory_search_access_and_matching(self):
        UserNameList.objects.create(display_name="Alex Kim", mail="alex@example.com")
        UserNameList.objects.create(display_name="Jordan Lee", mail="jordan.alex@example.com")
        url = self.url + "people/"

        response = self.client.get(url, {"q": " alex "})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 2)
        self.assertEqual([row["displayName"] for row in response.data["rows"]], ["Alex Kim", "Jordan Lee"])
        self.assertEqual(self.client.get(url, {"q": "jordan.alex@"}).data["rows"][0]["displayName"], "Jordan Lee")
        self.assertEqual(self.client.get(url, {"q": "a"}).status_code, 400)
        ProjectAttributesAccess.objects.create(email="maintainer@example.com", business_case=True)
        self.client.credentials(HTTP_X_USER_EMAIL="maintainer@example.com")
        self.assertEqual(self.client.get(url, {"q": "alex"}).status_code, 200)
        self.assertEqual(self.client.get(
            f"/api/migration-dashboard/projects/{self.project.pk}/stakeholder-registration/people/",
            {"q": "alex"},
        ).status_code, 403)
        self.client.credentials(HTTP_X_USER_EMAIL="stranger@example.com")
        self.assertEqual(self.client.get(url, {"q": "alex"}).status_code, 403)
        self.client.credentials()
        self.assertEqual(self.client.get(url, {"q": "alex"}).status_code, 401)

    def test_business_owner_directory_search_limits_results(self):
        for index in range(21):
            UserNameList.objects.create(display_name=f"Person {index:02}", mail=f"person{index}@example.com")
        response = self.client.get(self.url + "people/", {"q": "person"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 21)
        self.assertEqual(len(response.data["rows"]), 20)
        self.assertTrue(response.data["hasMore"])
        self.assertEqual(response.data["rows"][-1]["displayName"], "Person 19")

    def test_invalid_submit_rolls_back_intake_and_record(self):
        response = self.save(action="submit", intake={"project_name": "Must rollback"})
        self.assertEqual(response.status_code, 400)
        self.project.refresh_from_db()
        self.assertEqual(self.project.project_name, "Online BC")
        self.assertFalse(BusinessCase.objects.exists())
        self.assertIsNone(self.project.business_case_submission_date)

    def test_controlled_intake_choices_and_derived_values(self):
        response = self.save(intake={
            "migration_type": "Co-Location", "region": "EUR", "areas": ["NDC"],
            "countries": ["Denmark"], "default_location_strategies": ["Chennai"],
            "function_name": "Customer Experience", "products": ["General Ocean"],
        })
        self.assertEqual(response.status_code, 200, response.data)
        self.project.refresh_from_db()
        self.assertEqual(self.project.migration_type_value, "co-location")
        self.assertEqual(self.project.area_country_pairs, [{"area": "NDC", "country": "Denmark"}])

    def test_invalid_intake_selections_roll_back(self):
        for intake in (
            {"migration_type": "Made up"},
            {"region": "Unknown"},
            {"areas": ["NDC"], "countries": ["India"]},
            {"function_name": "Customer Experience", "products": ["Made up"]},
            {"areas": ["NDC"], "default_location_strategies": ["Mumbai"]},
            {"location_strategy_custom": True, "custom_location_strategies": ["Pune"]},
            {"target_start_date": "2027-07-01", "target_end_date": "2027-06-01"},
        ):
            with self.subTest(intake=intake):
                response = self.save(intake=intake)
                self.assertEqual(response.status_code, 400, response.data)
                self.assertFalse(BusinessCase.objects.exists())
        self.project.refresh_from_db()
        self.assertEqual(self.project.areas, [])

    def test_parent_change_requires_review_of_legacy_child_values(self):
        response = self.save(intake={"region": "APA", "areas": ["NDC"]})
        self.assertEqual(response.status_code, 400, response.data)
        response = self.save(intake={"business_owner": "Updated Owner"})
        self.assertEqual(response.status_code, 400, response.data)

    def test_multiple_valid_choices_remain_supported_for_drafts(self):
        response = self.save(intake={
            "areas": ["NDC"], "countries": ["Denmark", "Sweden"],
            "default_location_strategies": ["Chennai", "Poland"],
        })
        self.assertEqual(response.status_code, 200, response.data)
        self.assertFalse(response.data["financials"]["ready"])

    def test_invalid_numbers_and_request_shapes_are_rejected(self):
        for value in ("NaN", "Infinity", True, "-1", "100000000000000"):
            with self.subTest(value=value):
                self.assertEqual(self.save(financialInputs={"oneTimeCost": value}).status_code, 400)
        for payload in ([], "bad"):
            self.assertEqual(self.edit_post(self.url + "save/", payload).status_code, 400)
        self.assertEqual(self.save(action=[]).status_code, 400)
        self.assertFalse(BusinessCase.objects.exists())

    def test_adjustment_requires_reason_and_nonnegative_adjusted_value(self):
        self.assertEqual(self.save(financialInputs={"oneTimeCost": "10", "adjustment": "2"}).status_code, 400)
        self.assertEqual(self.save(financialInputs={"oneTimeCost": "10", "adjustment": "-11", "adjustmentReason": "Invalid"}).status_code, 400)

    def test_revision_and_intake_version_conflicts(self):
        self.save()
        self.assertEqual(self.save(revision=0).status_code, 409)
        self.assertEqual(self.save(revision=True).status_code, 409)
        self.assertEqual(self.save(intakeVersion="old").status_code, 409)
        self.assertEqual(self.save(sourceVersion="old").status_code, 409)

    def test_access_and_admin_permissions(self):
        self.client.credentials()
        self.assertEqual(self.client.get(self.url).status_code, 401)
        self.client.credentials(HTTP_X_USER_EMAIL="stranger@example.com")
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.assertEqual(self.save().status_code, 403)
        self.client.credentials(HTTP_X_USER_EMAIL="owner@example.com")
        self.assertEqual(self.client.get("/api/migration-dashboard/business-cases/").status_code, 403)
        ProjectAttributesAccess.objects.create(email="maintainer@example.com", business_case=True)
        self.client.credentials(HTTP_X_USER_EMAIL="maintainer@example.com")
        self.assertEqual(self.save().status_code, 200)
        self.assertEqual(self.save(action="submit").status_code, 403)
        self.assertEqual(self.client.get("/api/migration-dashboard/business-cases/").status_code, 200)

    @patch("api.views.approval_cycle._notify_next_approvers")
    def test_super_admin_must_revise_submitted_case_and_cannot_submit_for_owner(self, notify):
        self.rates()
        response = self.save(action="submit")
        self.assertEqual(response.status_code, 200, response.data)
        ProjectAttributesAccess.objects.create(email="admin@example.com", is_super_admin=True)
        self.client.credentials(HTTP_X_USER_EMAIL="admin@example.com")
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200, response.data)
        self.assertFalse(response.data["canEdit"])
        self.assertEqual(self.save().status_code, 409)
        self.assertEqual(self.save(action="revise", reason="").status_code, 400)
        response = self.save(action="revise", reason="Admin correction")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertTrue(response.data["canEdit"])
        response = self.save(details={"rationale": "Admin corrected rationale"})
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["updatedBy"], "admin@example.com")
        self.assertEqual(response.data["history"][-2]["reason"], "Admin correction")
        self.assertEqual(self.save(action="submit").status_code, 403)

    @patch("api.views.approval_cycle._notify_next_approvers")
    def test_online_submit_starts_existing_workflow_without_file(self, notify):
        self.rates()
        plan = ProjectGanttPlan.objects.get(project=self.project)
        plan.milestones["items"]["business-case-submitted"]["owner"] = None
        plan.save(update_fields=["milestones", "updated_at"])
        with self.captureOnCommitCallbacks(execute=True):
            response = self.save(action="submit")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["status"], "submitted")
        self.assertFalse(response.data["canEdit"])
        self.assertTrue(ApprovalWorkflow.objects.filter(migration_request_id=self.project.migration_request_id).exists())
        self.assertEqual(response.data["savedSnapshot"]["status"], "submitted")
        self.assertEqual(response.data["savedSnapshot"]["approval"], response.data["approval"])
        self.project.refresh_from_db()
        self.assertIsNotNone(self.project.business_case_submission_date)
        self.assertFalse(self.project.business_case_file)
        notify.assert_called_once()
        self.assertEqual(self.save().status_code, 409)
        self.assertEqual(self.edit_post(self.url + "submit/", {}).status_code, 409)

    def test_request_details_summary_uses_submitted_case_and_assessed_processes(self):
        url = f"/api/approval-cycle/projects/{self.project.pk}/summary/"
        self.assertEqual(self.client.get(url).data["exceptionFte"], None)
        self.rates()
        self.assertEqual(self.save(action="submit").status_code, 200)
        for task, eligible, fte in (("Booking", "Yes", "3.5"), ("Escalation", "No", "1.25")):
            OpportunityAssessment.objects.create(
                migration_request_id=self.project.migration_request_id, l2="Orders", l3="Booking",
                task_name=task, fte_calculation=fte, scope_details={"mgsc": eligible, "exc": "Language Barrier"},
            )
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        data = response.data
        self.assertEqual(data["caseStatus"], "submitted")
        self.assertEqual(data["details"]["recommendation"], "Proceed")
        self.assertEqual(data["metrics"]["annualGrossBenefit"], "7350000.00")
        self.assertEqual(data["migratableFte"], "98.0000")
        self.assertEqual(data["exceptionFte"], "1.25")
        process, = data["processes"]
        self.assertEqual((process["l3"], process["tasks"], process["migratableFte"], process["exceptions"]),
                         ("Booking", 2, "3.5", ["Language Barrier"]))
        self.assertEqual([(g["exception"], g["fteCalculation"]) for g in data["exceptionGroups"]],
                         [("Language Barrier", "1.25")])
        self.assertEqual([(g["l3"], g["tasks"]) for g in data["exceptionL2L3Groups"]], [("Booking", 1)])
        self.assertEqual(data["ambitionFte"], "98")

        self.project.proposed_scope = "Changed scope"
        self.project.save(update_fields=["proposed_scope"])
        stale = self.client.get(url).data
        self.assertEqual(stale["caseStatus"], "needs_review")
        self.assertEqual(stale["metrics"], {})
        self.assertEqual(stale["details"], {})

        self.client.credentials(HTTP_X_USER_EMAIL="unrelated@example.com")
        self.assertEqual(self.client.get(url).status_code, 403)

    def test_cost_change_flags_review_and_blocks_approval(self):
        self.rates()
        self.save(action="submit")
        rate = BusinessCaseCostRate.objects.filter(job_level="JL2").first()
        rate.annual_cost += 100
        rate.save()
        record = BusinessCase.objects.get()
        self.assertTrue(record.review_required)
        self.assertEqual(self.client.get(self.url).data["status"], "needs_review")
        self.assertEqual(record.audit_log[-1]["action"], "source_changed")
        response = self.client.post("/api/approval-cycle/decision/", {
            "migration_request_id": self.project.migration_request_id, "role": "area_head", "action": "approved",
        }, format="json")
        self.assertEqual(response.status_code, 409)

    def test_intake_change_flags_review_preserves_submitted_calculation(self):
        self.rates()
        self.save(action="submit")
        record = BusinessCase.objects.get()
        historical = record.financial_history[-1]["financials"]["metrics"]
        self.project.project_name = "Upstream update"
        self.project.save()
        data = self.client.get(self.url).data
        self.assertTrue(data["reviewRequired"])
        self.assertEqual(data["details"]["rationale"], "Consolidate operations")
        self.assertEqual(data["financialHistory"][-1]["financials"]["metrics"], historical)

    def test_scope_change_requires_reapproval(self):
        self.rates()
        self.save(action="submit")
        line = self.scope.lines.get(job_level="JL2")
        line.migratable_fte = 59
        line.save()
        self.assertEqual(self.client.get(self.url).data["status"], "needs_review")
        self.assertFalse(self.client.get(self.url).data["financials"]["ready"])

    def test_scope_review_error_explains_changed_intake_source(self):
        self.scope.review_required = True
        self.scope.save(update_fields=["review_required"])

        response = self.save()

        self.assertIn(
            "The locked Scope Statement is out of date because the Intake source data changed. "
            "Review the updated information and lock Scope again before submitting the Business Case.",
            response.data["financials"]["errors"],
        )

    def test_revise_requires_reason_resets_workflow_and_preserves_history(self):
        self.rates()
        self.save(action="submit")
        workflow = ApprovalWorkflow.objects.get()
        workflow.area_head_status = "approved"
        workflow.save()
        ProjectAttributesAccess.objects.create(email="admin@example.com", is_super_admin=True)
        self.client.credentials(HTTP_X_USER_EMAIL="admin@example.com")
        self.assertEqual(self.save(action="unlock").status_code, 400)
        response = self.save(action="unlock", reason="Update costs")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["status"], "returned")
        workflow.refresh_from_db()
        self.assertEqual(workflow.area_head_status, "")
        self.assertIsNone(workflow.business_case_submitted_date)
        record = BusinessCase.objects.get()
        self.assertEqual(record.audit_log[-1]["old"]["approval"]["area_head_status"], "approved")

    @patch("api.views.approval_cycle._notify_next_approvers")
    def test_unlock_is_restricted_to_assigned_manager_or_super_admin(self, notify):
        self.rates()
        self.assertEqual(self.save(action="submit").status_code, 200)
        manager = MigrationTeam.objects.create(role="Manager", email="manager@example.com")
        MigrationTeam.objects.create(role="Manager", email="other@example.com")
        registration = StakeholderRegistration.objects.get(project=self.project)
        registration.assignments["migration_manager"] = {"personIds": [f"migration-team-{manager.pk}"]}
        registration.save()
        ProjectAttributesAccess.objects.create(email="maintainer@example.com", business_case=True)

        for email in ("owner@example.com", "maintainer@example.com", "other@example.com"):
            self.client.credentials(HTTP_X_USER_EMAIL=email)
            for action in ("unlock", "revise"):
                with self.subTest(email=email, action=action):
                    self.assertEqual(self.save(action=action, reason="Change").status_code, 403)

        self.client.credentials(HTTP_X_USER_EMAIL="manager@example.com")
        data = self.client.get(self.url).data
        self.assertTrue(data["locked"])
        self.assertTrue(data["canUnlock"])
        self.assertFalse(data["canEdit"])
        self.assertEqual(self.save(action="unlock", reason=" ").status_code, 400)
        self.assertEqual(self.save(action="save").status_code, 403)
        response = self.save(action="unlock", reason="Update costs")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertFalse(response.data["locked"])
        self.assertFalse(response.data["canUnlock"])
        self.assertFalse(response.data["canEdit"])
        self.assertIsNone(response.data["submittedAt"])
        self.assertEqual(response.data["history"][-1]["reason"], "Update costs")
        self.client.credentials(HTTP_X_USER_EMAIL="owner@example.com")
        self.assertTrue(self.client.get(self.url).data["canEdit"])
        self.assertEqual(self.save(action="submit").status_code, 200)

    @patch("api.views.approval_cycle._notify_next_approvers")
    def test_unassigned_manager_cannot_unlock_and_submitted_history_cannot_be_deleted(self, notify):
        self.rates()
        self.assertEqual(self.save(action="submit").status_code, 200)
        MigrationTeam.objects.create(role="Manager", email="manager@example.com")
        self.client.credentials(HTTP_X_USER_EMAIL="manager@example.com")
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.assertEqual(self.save(action="unlock", reason="Change").status_code, 403)
        self.client.credentials(HTTP_X_USER_EMAIL="admin@localhost")
        self.assertEqual(self.save(action="unlock", reason="Change").status_code, 200)
        record = BusinessCase.objects.get(project=self.project)
        response = self.client.post(self.url + "delete/", {"revision": record.revision}, format="json")
        self.assertEqual(response.status_code, 409)
        self.assertTrue(BusinessCase.objects.filter(pk=record.pk).exists())

    @patch("api.views.approval_cycle._notify_next_approvers")
    def test_phase_completion_tracks_content_lock_and_review(self, notify):
        from api.services.migration_dashboard import serialize_project_detail
        from api.views.project_gantt import _phase_tracker_states, merge_gantt_tasks_with_template

        def assert_completion(expected):
            self.project.refresh_from_db()
            self.assertEqual(serialize_project_detail(self.project)["businessCaseCompletionStatus"], expected)
            self.assertEqual(_phase_tracker_states(self.project)["phase-business-case"]["status"], expected)

        def resource_row():
            response = self.client.get("/api/migration-dashboard/resources/")
            self.assertEqual(response.status_code, 200, response.data)
            return next(row for row in response.data["rows"] if row["projectId"] == self.project.pk)

        assert_completion("not_started")
        self.assertEqual(self.save(details={}, financialInputs={"oneTimeCost": ""}).status_code, 200)
        self.assertFalse(ApprovalWorkflow.objects.filter(migration_request_id=self.project.migration_request_id).exists())
        assert_completion("not_started")
        self.assertEqual(self.save(details={}, financialInputs={"oneTimeCost": ""}, intake={"initial_rationale": "Test"}).status_code, 200)
        assert_completion("in_progress")
        self.assertEqual(self.save(details={}, financialInputs={"oneTimeCost": ""}, intake={"initial_rationale": ""}).status_code, 200)
        assert_completion("not_started")
        self.assertEqual(self.save(details={}, financialInputs={"oneTimeCost": "0"}).status_code, 200)
        assert_completion("in_progress")
        self.rates()
        submitted = self.save(action="submit")
        self.assertEqual(submitted.status_code, 200, submitted.data)
        self.assertTrue(submitted.data["locked"])
        self.assertEqual(submitted.data["approval"]["seqRoles"], ["bpm"])
        self.assertEqual(submitted.data["approval"]["statuses"]["bpm"], "pending")
        assert_completion("secured")
        row = resource_row()
        self.assertEqual(row["approvalStatus"], "Pipeline")
        self.assertEqual(row["pipelineFte"], "98.0000")
        rate = BusinessCaseCostRate.objects.filter(job_level="JL2").first()
        rate.annual_cost += 1
        rate.save()
        current = self.client.get(self.url).data
        self.assertEqual(current["status"], "needs_review")
        self.assertTrue(current["locked"])
        self.assertFalse(current["canUnlock"])
        assert_completion("secured")
        self.assertTrue(serialize_project_detail(self.project)["businessCaseNeedsReview"])
        tasks, _ = merge_gantt_tasks_with_template(phase_states=_phase_tracker_states(self.project))
        task = next(item for item in tasks if item["id"] == "phase-business-case")
        self.assertEqual(task["phaseStatus"], "secured")
        self.assertTrue(task["phaseNeedsReview"])
        row = resource_row()
        self.assertTrue(row["businessCase"]["locked"])
        self.assertEqual(row["approvalStatus"], "Needs review")
        self.assertIsNone(row["pipelineFte"])
        self.assertIsNone(row["approvedFte"])
        self.client.credentials(HTTP_X_USER_EMAIL="admin@localhost")
        self.assertTrue(self.client.get(self.url).data["canUnlock"])
        self.assertEqual(self.save(action="unlock", reason="Review sources").status_code, 200)
        assert_completion("in_progress")
        self.assertEqual(resource_row()["approvalStatus"], "Not locked")

    def test_negative_benefit_is_reported_without_payback_metric(self):
        self.rates()
        BusinessCaseCostRate.objects.filter(location="GSC Mumbai").update(annual_cost="200000")
        response = self.save()
        self.assertNotIn("paybackMonths", response.data["financials"]["metrics"])
        self.assertEqual(response.data["financials"]["metrics"]["annualGrossBenefit"], "-9800000.00")

    def test_zero_denominators_are_explicit_and_never_divide_by_zero(self):
        self.rates()
        BusinessCaseCostRate.objects.all().update(annual_cost=0)
        response = self.save()
        self.assertTrue(response.data["financials"]["ready"])
        self.assertIsNone(response.data["financials"]["metrics"]["benefitPercent"])
        self.assertNotIn("paybackMonths", response.data["financials"]["metrics"])
        self.assertEqual(response.data["financials"]["metrics"]["annualGrossBenefit"], "0.00")
        self.assertGreaterEqual(len(response.data["financials"]["warnings"]), 2)

    def test_multiple_locations_are_blocked_without_allocation(self):
        self.project.countries = ["Denmark", "Sweden"]
        self.project.save()
        response = self.save()
        self.assertFalse(response.data["financials"]["ready"])
        self.assertIn("Multi-location", " ".join(response.data["financials"]["errors"]))
        self.assertEqual(self.save(action="submit").status_code, 400)

    def test_admin_delete_keeps_sources_and_rejects_stale_revision(self):
        self.save()
        self.client.credentials(HTTP_X_USER_EMAIL="admin@localhost")
        self.assertEqual(self.client.post(self.url + "delete/", {"revision": 0}, format="json").status_code, 409)
        self.assertEqual(self.client.post(self.url + "delete/", {"revision": 1}, format="json").status_code, 200)
        self.assertTrue(ScopeStatement.objects.filter(pk=self.scope.pk).exists())
        self.assertTrue(MigrationIntakeSubmission.objects.filter(pk=self.project.pk).exists())

    def test_cost_rate_crud_validation_and_stale_write_protection(self):
        url = "/api/migration-dashboard/cost-rates/"
        self.assertEqual(self.client.get(url).status_code, 403)
        self.client.credentials(HTTP_X_USER_EMAIL="admin@localhost")
        payload = {"location": "Denmark", "jobLevel": "JL2", "year": 2027, "annualCost": "100000", "currency": "USD", "usdRate": "1", "version": "FY2027"}
        response = self.client.post(url, payload, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        item = response.data
        self.assertEqual(self.client.post(url, payload, format="json").status_code, 400)
        payload.update(id=item["id"], updatedAt="old")
        self.assertEqual(self.client.post(url, payload, format="json").status_code, 409)
        payload["updatedAt"] = item["updatedAt"]
        payload["annualCost"] = "120000"
        updated = self.client.post(url, payload, format="json")
        self.assertEqual(updated.status_code, 200, updated.data)
        self.assertEqual(self.client.delete(url + str(item["id"]) + "/", {"updatedAt": item["updatedAt"]}, format="json").status_code, 409)
        self.assertEqual(self.client.delete(url + str(item["id"]) + "/", {"updatedAt": updated.data["updatedAt"]}, format="json").status_code, 200)

    def test_project_cost_rates_are_location_scoped_and_migration_manager_can_manage(self):
        self.rates()
        unrelated = BusinessCaseCostRate.objects.create(
            location="Sweden", job_level="JL2", annual_cost="90000",
            currency="SEK", usd_rate="0.1", year=2027, version="FY2027",
        )
        self.assign_approval_manager()
        url = f"/api/migration-dashboard/projects/{self.project.pk}/business-case/cost-rates/"

        response = self.client.get(url)
        self.assertEqual(response.status_code, 200, response.data)
        self.assertFalse(response.data["canManage"])
        self.assertEqual(set(response.data["locations"]), {"Denmark", "GSC Mumbai"})
        self.assertTrue(all(row["location"] in {"Denmark", "GSC Mumbai"} for row in response.data["rows"]))

        self.client.credentials(HTTP_X_USER_EMAIL="manager@example.com")
        manager_view = self.client.get(self.url)
        self.assertEqual(manager_view.status_code, 200, manager_view.data)
        self.assertTrue(manager_view.data["canManageProjectRates"])
        scoped_rates = self.client.get(url)
        self.assertTrue(scoped_rates.data["canManage"])

        payload = {
            "location": "Denmark", "jobLevel": "JL1", "year": 2028,
            "annualCost": "110000", "currency": "USD", "usdRate": "1", "version": "FY2028",
        }
        created = self.client.post(url, payload, format="json")
        self.assertEqual(created.status_code, 200, created.data)
        self.assertEqual(created.data["location"], "Denmark")

        payload["location"] = "Sweden"
        self.assertEqual(self.client.post(url, payload, format="json").status_code, 403)
        payload.update(id=unrelated.pk, updatedAt=unrelated.updated_at.isoformat(), location="Denmark")
        self.assertEqual(self.client.post(url, payload, format="json").status_code, 403)

        payload.update(id=created.data["id"], updatedAt="stale")
        self.assertEqual(self.client.post(url, payload, format="json").status_code, 409)
        payload.update(updatedAt=created.data["updatedAt"], annualCost="120000")
        updated = self.client.post(url, payload, format="json")
        self.assertEqual(updated.status_code, 200, updated.data)
        self.assertEqual(
            self.client.delete(f"{url}{updated.data['id']}/", {"updatedAt": created.data["updatedAt"]}, format="json").status_code,
            409,
        )
        self.assertEqual(
            self.client.delete(f"{url}{updated.data['id']}/", {"updatedAt": updated.data["updatedAt"]}, format="json").status_code,
            200,
        )

    def test_cost_rate_search_filters_by_multiple_conditions(self):
        url = "/api/migration-dashboard/cost-rates/"
        self.client.credentials(HTTP_X_USER_EMAIL="admin@localhost")
        payloads = [
            {"location": "United States", "jobLevel": "JL2", "year": 2027, "annualCost": "70749", "currency": "USD", "usdRate": "1", "version": "test version"},
            {"location": "United States", "jobLevel": "JL3", "year": 2027, "annualCost": "110184", "currency": "USD", "usdRate": "1", "version": "test"},
            {"location": "United Kingdom", "jobLevel": "JL2", "year": 2027, "annualCost": "80000", "currency": "GBP", "usdRate": "1.2", "version": "test version"},
        ]
        created = [self.client.post(url, payload, format="json") for payload in payloads]
        self.assertTrue(all(response.status_code == 200 for response in created))

        response = self.client.get(url, {
            "location": ["United States", "United Kingdom"], "jobLevel": ["JL2"],
            "year": ["2027"], "currency": ["usd", "gbp"], "version": ["test version"],
        })
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(
            {row["id"] for row in response.data["rows"]},
            {created[0].data["id"], created[2].data["id"]},
        )
        self.assertEqual(self.client.get(url, {"year": "20x7"}).status_code, 400)

    def assign_approval_manager(self):
        manager = MigrationTeam.objects.create(role="Manager", email="manager@example.com")
        registration = StakeholderRegistration.objects.get(project=self.project)
        registration.assignments["migration_manager"] = {"personIds": [f"migration-team-{manager.pk}"]}
        registration.save()

    def approval_action(self, action, **fields):
        workflow = ApprovalWorkflow.objects.get(migration_request_id=self.project.migration_request_id)
        return self.edit_post(f"/api/approval-cycle/projects/{self.project.pk}/", {
            "action": action, "version": workflow.updated_at.isoformat(), **fields,
        }, page="approvals")

    @patch("api.views.approval_cycle._notify_next_approvers")
    def test_project_approval_lease_excludes_other_sessions_but_not_decisions(self, notify):
        self.assign_approval_manager()
        self.project.business_case_submission_date = timezone.now()
        self.project.save()
        ApprovalInput.objects.create(activity_function="Ocean", product="Documentation", bpm="bpm@example.com")
        assign_final_approvers(self.project, elt="review@example.com")
        workflow = ApprovalWorkflow.objects.create(
            migration_request_id=self.project.migration_request_id, area_head_status="approved",
            pmo_status="approved", bpm_status="approved", bpm_budget_status="within", wpm_review_status="approved",
        )
        url = f"/api/migration-dashboard/projects/{self.project.pk}/edit-lease/approvals/"
        write_url = f"/api/approval-cycle/projects/{self.project.pk}/"
        self.assertFalse(self.client.get(url).data["canEdit"])
        self.assertEqual(self.client.post(url, {"action": "acquire"}, format="json").status_code, 403)
        self.client.credentials(HTTP_X_USER_EMAIL="manager@example.com")
        payload = {"action": "send", "first": "elt", "version": workflow.updated_at.isoformat()}
        token = self.client.post(url, {"action": "acquire"}, format="json").data["token"]
        for action in ("send", "request", "update"):
            result = self.client.post(write_url, {**payload, "action": action}, format="json")
            self.assertEqual(result.data["code"], "edit_lease_lost")
        other = APIClient()
        other.credentials(HTTP_X_USER_EMAIL="bpm@example.com")
        self.assertEqual(other.post(url, {"action": "acquire"}, format="json").status_code, 423)
        self.assertEqual(other.post(write_url, {"action": "update"}, format="json",
                                    HTTP_X_PROJECT_EDIT_TOKEN=token).data["code"], "edit_lease_lost")
        sent = self.client.post(write_url, payload, format="json", HTTP_X_PROJECT_EDIT_TOKEN=token)
        self.assertEqual(sent.status_code, 200, sent.data)
        other.credentials(HTTP_X_USER_EMAIL="review@example.com")
        decision = other.post("/api/approval-cycle/decision/", {
            "migration_request_id": workflow.migration_request_id, "role": "elt", "action": "approved",
        }, format="json")
        self.assertEqual(decision.status_code, 200, decision.data)
        self.assertEqual(self.client.post(url, {"action": "release", "token": token}, format="json").status_code, 200)
        other.credentials(HTTP_X_USER_EMAIL="bpm@example.com")
        self.assertEqual(other.post(url, {"action": "acquire"}, format="json").status_code, 200)
        stale = self.client.post(write_url, payload, format="json", HTTP_X_PROJECT_EDIT_TOKEN=token)
        self.assertEqual(stale.data["code"], "edit_lease_lost")

    @patch("api.views.approval_cycle._notify_next_approvers")
    def test_bpm_and_ordered_final_reviews_approve_the_online_record_and_charter(self, notify):
        self.rates()
        self.save(action="submit")
        self.assign_approval_manager()
        ApprovalInput.objects.create(
            activity_function="Ocean", product="Documentation", area_head="approver@example.com",
            pmo="approver@example.com", bpm="approver@example.com", wpm="approver@example.com",
            elt="stale@example.com", gsc_head="stale@example.com",
        )
        assign_final_approvers(self.project, elt="approver@example.com", gsc_head="approver@example.com")
        registration = StakeholderRegistration.objects.get(project=self.project)
        registration.team_members.append({
            "id": "gsc-fbp", "fullName": "GSC FBP", "email": "gsc-fbp@example.com",
        })
        registration.assignments["gsc_fbp"] = {"personIds": ["gsc-fbp"]}
        registration.save(update_fields=["team_members", "assignments"])
        self.client.credentials(HTTP_X_USER_EMAIL="stale@example.com")
        self.assertEqual(self.client.get(self.url).status_code, 403)

        queue_url = (
            f"/api/approval-cycle/queue/?scope=bpm"
            f"&migration_request_id={self.project.migration_request_id}"
        )
        self.client.credentials(HTTP_X_USER_EMAIL="gsc-fbp@example.com")
        self.assertEqual(self.client.get(queue_url).status_code, 403)
        registration.assignments["gsc_fbp"]["lockedAt"] = timezone.now().isoformat()
        registration.save(update_fields=["assignments"])
        fbp_queue = self.client.get(queue_url).data["rows"]
        self.assertEqual(len(fbp_queue), 1)
        self.assertIn("bpm", fbp_queue[0]["myRoles"])
        self.assertTrue(fbp_queue[0]["actionable"])

        self.client.credentials(HTTP_X_USER_EMAIL="approver@example.com")
        bpm_queue = self.client.get(queue_url).data["rows"]
        self.assertEqual(len(bpm_queue), 1)
        self.assertTrue(bpm_queue[0]["actionable"])
        for retired_role in ("area_head", "pmo", "fbp", "wpm"):
            result = self.client.post("/api/approval-cycle/decision/", {
                "migration_request_id": self.project.migration_request_id, "role": retired_role, "action": "approved",
            }, format="json")
            self.assertEqual(result.status_code, 409)
        for role in ("bpm", "elt", "gsc_head"):
            with self.subTest(role=role):
                if role == "elt":
                    self.assertEqual(self.approval_action("send", first="elt").status_code, 403)
                    self.client.credentials(HTTP_X_USER_EMAIL="manager@example.com")
                    notify.reset_mock()
                    with self.captureOnCommitCallbacks(execute=True):
                        sent = self.approval_action("send", first="elt")
                    self.assertEqual(sent.status_code, 200, sent.data)
                    self.assertEqual(sent.data["row"]["currentRole"], "elt")
                    notify.assert_not_called()
                    self.assertEqual(self.approval_action("request").status_code, 409)
                    self.client.credentials(HTTP_X_USER_EMAIL="approver@example.com")
                    early = self.client.post("/api/approval-cycle/decision/", {
                        "migration_request_id": self.project.migration_request_id,
                        "role": "gsc_head", "action": "approved",
                    }, format="json")
                    self.assertEqual(early.status_code, 409)
                elif role == "bpm":
                    self.client.credentials(HTTP_X_USER_EMAIL="gsc-fbp@example.com")
                with self.captureOnCommitCallbacks(execute=True):
                    response = self.client.post("/api/approval-cycle/decision/", {
                        "migration_request_id": self.project.migration_request_id, "role": role,
                        "action": "approved", "budget_status": "within",
                    }, format="json")
                self.assertEqual(response.status_code, 200, response.data)
                if role == "bpm":
                    self.assertEqual(
                        response.data["row"]["decisions"]["bpm"]["approvedBy"],
                        "gsc-fbp@example.com",
                    )
                if role == "elt":
                    self.assertEqual(response.data["row"]["currentRole"], "gsc_head")
                    notify.assert_called_once()
        self.assertEqual(self.client.get(self.url).data["status"], "approved")
        from api.views.project_gantt import _phase_tracker_states
        self.project.refresh_from_db()
        self.client.credentials(HTTP_X_USER_EMAIL="manager@example.com")
        request_fields = {**self.complete_pid_request(), "project": "PID project"}
        self.assertEqual(self.approval_action("request", **{**request_fields, "numbers": ["1"] * 98}).status_code, 400)
        requested = self.approval_action("request", **request_fields)
        self.assertEqual(requested.status_code, 200, requested.data)
        self.assertEqual(requested.data["row"]["projectApproval"]["pid"]["numbers"][0], "001")
        self.assertEqual(requested.data["row"]["projectApproval"]["pid"]["project"], "PID project")
        self.assertEqual(requested.data["row"]["projectApproval"]["filled"], 98)
        self.assertEqual(requested.data["row"]["projectApproval"]["pid"]["levels"].count("JL2"), 58)
        numbers = [str(i) for i in range(98)]
        self.assertEqual(self.approval_action("update", numbers=["1"] * 98).status_code, 400)
        self.assertEqual(self.approval_action("update", numbers=numbers[:-1] + [""]).status_code, 200)
        self.assertEqual(_phase_tracker_states(self.project)["phase-approvals"]["status"], "in_progress")
        self.assertEqual(self.approval_action("update", numbers=numbers).status_code, 200)
        self.assertEqual(_phase_tracker_states(self.project)["phase-approvals"]["status"], "secured")
        self.client.credentials(HTTP_X_USER_EMAIL="owner@example.com")
        charter = self.client.get(f"/api/migration-dashboard/projects/{self.project.pk}/project-charter/").data
        self.assertTrue(charter["sources"]["completeness"][1]["complete"])
        self.assertEqual(charter["sources"]["risks"], "KT capacity")
        rate = BusinessCaseCostRate.objects.filter(job_level="JL2").first()
        rate.delete()
        charter = self.client.get(f"/api/migration-dashboard/projects/{self.project.pk}/project-charter/").data
        self.assertFalse(charter["sources"]["completeness"][1]["complete"])
        self.assertEqual(self.client.get(self.url).data["status"], "needs_review")
        self.client.credentials(HTTP_X_USER_EMAIL="admin@localhost")
        unlocked = self.save(action="unlock", reason="Reassess approved case")
        self.assertEqual(unlocked.status_code, 200, unlocked.data)
        self.assertEqual(unlocked.data["history"][-1]["old"]["approval"]["gsc_head_status"], "approved")
        workflow = ApprovalWorkflow.objects.get(migration_request_id=self.project.migration_request_id)
        self.assertEqual(workflow.elt_status, "")
        self.assertEqual(workflow.gsc_head_status, "")
        charter = self.client.get(f"/api/migration-dashboard/projects/{self.project.pk}/project-charter/").data
        self.assertFalse(charter["sources"]["completeness"][1]["complete"])

    @patch("api.views.approval_cycle._notify_next_approvers")
    def test_test_reviewer_is_scoped_and_sequential(self, notify):
        self.project.business_case_submission_date = timezone.now()
        self.project.save()
        regular = ApprovalInput.objects.create(activity_function="Ocean", product="Documentation",
                                               elt="regular@example.com", gsc_head="regular@example.com")
        reviewer = "tester@example.com"
        ApprovalWorkflow.objects.create(
            migration_request_id=self.project.migration_request_id, bpm_status="approved",
            project_approval={"first": "elt", "testFinalReviewer": reviewer},
        )
        self.client.credentials(HTTP_X_USER_EMAIL=reviewer)

        def tray(role):
            return self.client.get(f"/api/approval-cycle/queue/?scope={role}").data["rows"]

        self.assertEqual(tray("elt"), [])
        self.project.project_name = "[TEST] Sequential"
        self.project.save()
        first = tray("elt")[0]
        for role in ("elt", "gsc_head"):
            self.assertEqual(first["responsibleApprovers"][role], [reviewer])
        self.assertEqual(tray("gsc_head"), [])
        response = self.client.post("/api/approval-cycle/decision/", {
            "migration_request_id": self.project.migration_request_id, "role": "elt",
            "action": "approved", "version": first["projectApproval"]["version"],
        }, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(tray("gsc_head")[0]["trayStatus"], "pending")
        url = "/api/approval-cycle/queue/?scope=mine&migration_request_id="
        self.assertEqual(self.client.get(url + "different-request").data["rows"], [])
        detail = self.client.get(url + self.project.migration_request_id).data["rows"][0]
        self.assertEqual(detail["decisions"]["elt"]["status"], "approved")
        self.assertEqual(detail["currentRole"], "gsc_head")
        self.assertNotEqual(detail["projectApproval"]["version"], first["projectApproval"]["version"])
        regular.refresh_from_db()
        self.assertEqual(regular.elt, "regular@example.com")
        self.assertEqual(regular.gsc_head, "regular@example.com")

    @patch("api.views.approval_cycle._notify_return_owner")
    def test_focal_routes_sequential_trays_without_pid_access(self, notify):
        focal = MigrationTeam.objects.create(role="Wpm_Focal", email="focal@example.com")
        MigrationTeam.objects.create(role="Wpm_Focal", email="other@example.com")
        self.client.credentials(HTTP_X_USER_EMAIL="focal@example.com")
        self.assertEqual(self.client.get("/api/approval-cycle/queue/?scope=mine").data["rows"], [])
        registration = StakeholderRegistration.objects.get(project=self.project)
        registration.assignments["wpm_focals"] = {"personIds": [f"migration-team-{focal.pk}"]}
        registration.save()
        self.project.business_case_submission_date = timezone.now()
        self.project.save()
        ApprovalWorkflow.objects.create(migration_request_id=self.project.migration_request_id,
                                        bpm_status="approved", bpm_budget_status="within")
        assign_final_approvers(self.project, elt="elt@example.com", gsc_head="head@example.com", locked=False)
        self.client.credentials(HTTP_X_USER_EMAIL="head@example.com")
        self.assertEqual(self.client.get("/api/approval-cycle/queue/?scope=mine").data["rows"], [])
        assign_final_approvers(self.project, elt="elt@example.com", gsc_head="head@example.com")

        def tray(user, role):
            self.client.credentials(HTTP_X_USER_EMAIL=f"{user}@example.com")
            return self.client.get(f"/api/approval-cycle/queue/?scope={role}").data["rows"]

        def decide(role, action, version):
            return self.client.post("/api/approval-cycle/decision/", {
                "migration_request_id": self.project.migration_request_id, "role": role,
                "action": action, "comment": "Review scope", "version": version,
            }, format="json")

        self.assertEqual(tray("other", "mine"), [])
        self.assertEqual(self.approval_action("send", first="gsc_head").status_code, 403)
        state = tray("focal", "mine")[0]["projectApproval"]
        self.assertTrue(state["canRoute"])
        self.assertFalse(state["canRequest"])
        self.assertFalse(state["canUpdate"])
        self.assertEqual(self.approval_action("request_draft").status_code, 403)
        self.assertEqual(self.approval_action("send", first="gsc_head").status_code, 200)
        self.assertEqual(tray("elt", "elt"), [])
        self.assertEqual(tray("elt", "gsc_head"), [])
        first = tray("head", "gsc_head")[0]
        self.assertEqual(first["trayStatus"], "pending")
        self.assertEqual(first["waitingSince"], first["projectApproval"]["sentAt"])
        self.assertEqual(decide("gsc_head", "approved", "obsolete").status_code, 409)
        self.assertEqual(decide("gsc_head", "approved", first["projectApproval"]["version"]).status_code, 200)
        self.assertEqual(tray("head", "gsc_head")[0]["trayStatus"], "approved")
        second = tray("elt", "elt")[0]
        self.assertEqual(second["waitingSince"], second["decisions"]["gsc_head"]["date"])
        self.assertEqual(decide("elt", "returned", second["projectApproval"]["version"]).status_code, 200)
        self.assertEqual(tray("elt", "elt")[0]["trayStatus"], "returned")
        self.assertEqual(tray("head", "gsc_head")[0]["trayStatus"], "pending")

    @patch("api.views.approval_cycle._notify_next_approvers")
    def test_manual_approval_requires_evidence_and_locks_route(self, notify):
        self.assign_approval_manager()
        self.project.business_case_submission_date = timezone.now()
        self.project.save()
        self.client.credentials(HTTP_X_USER_EMAIL="manager@example.com")
        workflow = ApprovalWorkflow.objects.create(migration_request_id=self.project.migration_request_id)
        self.assertEqual(self.approval_action("send", first="manual").status_code, 409)
        workflow.bpm_status = "approved"
        workflow.bpm_budget_status = "within"
        workflow.save()
        self.assertEqual(self.approval_action("send", first="manual").status_code, 400)
        url = f"/api/approval-cycle/projects/{self.project.pk}/"
        content = b"From: approvals@example.com\r\n\r\nApproved"
        with self.captureOnCommitCallbacks(execute=True):
            result = self.edit_post(url, {
                "action": "send", "first": "manual", "version": workflow.updated_at.isoformat(),
                "evidence": SimpleUploadedFile("approval.eml", content),
            }, page="approvals", format="multipart")
        self.assertEqual(result.status_code, 200, result.data)
        notify.assert_not_called()
        row = result.data["row"]
        self.assertTrue(row["completed"])
        self.assertEqual(row["finalOrder"], [])
        self.assertIsNone(row["currentRole"])
        self.assertEqual(row["step"], row["totalSteps"])
        for role in ("elt", "gsc_head"):
            self.assertFalse(row["decisions"][role]["status"])
        evidence = row["projectApproval"]["manualApproval"]
        download = f"{url}manual/{evidence['id']}/"
        self.assertEqual(self.client.get(download).content, content)
        self.assertEqual(self.approval_action("send", first="elt").status_code, 409)
        self.assertEqual(self.approval_action("request", **self.complete_pid_request()).status_code, 200)
        self.client.credentials(HTTP_X_USER_EMAIL="owner@example.com")
        self.assertEqual(self.client.get(download).status_code, 403)

    @patch("api.views.approval_cycle._notify_next_approvers")
    def test_admin_pid_edit_requires_final_approval_and_lease_without_manager_rights(self, notify):
        ProjectAttributesAccess.objects.create(email="admin@example.com", is_super_admin=True)
        self.client.credentials(HTTP_X_USER_EMAIL="admin@example.com")
        self.project.business_case_submission_date = timezone.now()
        self.project.save()
        workflow = ApprovalWorkflow.objects.create(
            migration_request_id=self.project.migration_request_id, area_head_status="approved",
            pmo_status="approved", bpm_status="approved", bpm_budget_status="within", wpm_review_status="approved",
        )
        fields = self.complete_pid_request()
        self.assertEqual(self.approval_action("send", first="elt").status_code, 200)
        self.assertEqual(self.approval_action("send", first="manual").status_code, 409)
        workflow.refresh_from_db()
        self.assertEqual(self.approval_action("request", **fields).status_code, 409)
        self.assertEqual(self.approval_action("update", numbers=["1"] * 98).status_code, 409)
        workflow.elt_status = workflow.gsc_head_status = "approved"
        workflow.save()
        row = self.client.get("/api/approval-cycle/queue/?scope=all").data["rows"][0]["projectApproval"]
        self.assertFalse(row["manager"])
        self.assertTrue(row["canRequest"] and row["canUpdate"])
        missing = self.client.post(f"/api/approval-cycle/projects/{self.project.pk}/", {
            "action": "request", "version": row["version"], **fields,
        }, format="json")
        self.assertEqual(missing.data["code"], "edit_lease_lost")
        self.assertEqual(self.approval_action("request", **fields).status_code, 200)
        result = self.approval_action("update", numbers=[str(i) for i in range(98)])
        self.assertEqual(result.status_code, 200, result.data)
        pid = result.data["row"]["projectApproval"]["pid"]
        self.assertEqual(pid["requestedBy"], "admin@example.com")
        self.assertEqual(pid["updatedBy"], "admin@example.com")

    def test_single_site_pid_request_drafts_and_validates_locked_scope_rows(self):
        self.assign_approval_manager()
        self.project.business_case_submission_date = timezone.now()
        self.project.location_strategy_custom = True
        self.project.custom_location_strategies = ["Manila"]
        self.project.save()
        self.scope.migratable_fte = 3
        self.scope.migratable_fte_confirmed = True
        self.scope.save()
        for line in self.scope.lines.all():
            line.migratable_fte = {"JL2": 2, "JL3": 1}.get(line.job_level, 0)
            line.save()
        ApprovalWorkflow.objects.create(
            migration_request_id=self.project.migration_request_id, area_head_status="approved",
            pmo_status="approved", bpm_status="approved", bpm_budget_status="within", wpm_review_status="approved",
            elt_status="approved", gsc_head_status="approved", project_approval={"first": "gsc_head"},
        )
        self.client.credentials(HTTP_X_USER_EMAIL="manager@example.com")
        details = [{"jobLevel": "JL2", "jobRole": "Analyst", "frontlinePid": "00001"},
                   {"jobLevel": "JL2"}, {"jobLevel": "JL3", "hireDate": "2027-03-01"}]
        fields = {"site": "Manila", "subProcess": "Booking", "fteDetails": details, "migrationType": "Other"}
        saved = self.approval_action("request_draft", **fields)
        self.assertEqual(saved.status_code, 200, saved.data)
        approval = saved.data["row"]["projectApproval"]
        self.assertFalse(approval["hasPidRequest"])
        self.assertEqual(approval["pidSites"], ["Manila"])
        self.assertEqual(approval["pidDraft"]["fteDetails"][0]["frontlinePid"], "00001")
        self.assertEqual(approval["pidDraft"]["migrationType"], self.project.migration_type)
        self.assertEqual(approval["pidDraft"]["levels"], ["JL2", "JL2", "JL3"])
        reloaded = self.client.get("/api/approval-cycle/queue/?scope=mine").data["rows"][0]["projectApproval"]
        self.assertEqual(reloaded["pidDraft"], approval["pidDraft"])
        self.client.credentials(HTTP_X_USER_EMAIL="owner@example.com")
        self.assertIsNone(self.client.get("/api/approval-cycle/queue/?scope=mine").data["rows"][0]["projectApproval"]["pidDraft"])
        self.client.credentials(HTTP_X_USER_EMAIL="manager@example.com")
        self.assertEqual(self.approval_action("request", **fields).status_code, 400)
        fields = self.complete_pid_request(site="Manila", levels=["JL2", "JL2", "JL3"])
        self.assertEqual(self.approval_action("request", **{**fields, "site": "GSC Mumbai"}).status_code, 400)
        complete_rows = fields["fteDetails"]
        for wrong in (complete_rows[:2], list(reversed(complete_rows))):
            self.assertEqual(self.approval_action("request", **{**fields, "fteDetails": wrong}).status_code, 400)
        # Simulate legacy Intake data with no corresponding Scope invalidation.
        intake = MigrationIntakeSubmission.objects.filter(pk=self.project.pk)
        for sites in ([], ["Manila", "Pune"]):
            intake.update(custom_location_strategies=sites)
            invalid = self.approval_action("request", **fields)
            self.assertEqual(invalid.status_code, 400)
            self.assertIn("exactly one destination GSC site", invalid.data["error"])
            self.assertEqual(self.approval_action("request_draft", **fields).status_code, 400)
        intake.update(custom_location_strategies=["Manila"])
        incomplete = [
            ({**fields, "confidential": " "}, "Confidentiality"),
            ({**fields, "releaseDate": ""}, "Expected date of release"),
            ({**fields, "fteDetails": [*fields["fteDetails"][:2], {**fields["fteDetails"][2], "jobProfile": ""}]},
             "FTE 3: Job profile"),
            ({**fields, "numbers": ["001", "002", ""]}, "FTE 3: New GSC PID"),
        ]
        for payload, label in incomplete:
            with self.subTest(field=label):
                rejected = self.approval_action("request", **payload)
                self.assertEqual(rejected.status_code, 400, rejected.data)
                self.assertIn(label, rejected.data["error"])
                partial = self.approval_action("request_draft", **payload)
                self.assertEqual(partial.status_code, 200, partial.data)
                self.assertFalse(partial.data["row"]["projectApproval"]["hasPidRequest"])
        submitted = self.approval_action("request", **fields)
        self.assertEqual(submitted.status_code, 200, submitted.data)
        approval = submitted.data["row"]["projectApproval"]
        self.assertTrue(approval["hasPidRequest"])
        self.assertIsNone(approval["pidDraft"])
        request_number = approval["pid"]["request"]
        self.assertRegex(request_number, r"^REQ_MNL_[A-Z]{2}[0-9]{3}_[0-9]{6}$")
        self.assertEqual(approval["pid"]["site"], "Manila")
        self.assertEqual(approval["pid"]["subProcess"], "Booking")
        self.assertEqual(approval["pid"]["migrationType"], self.project.migration_type)
        self.assertEqual(approval["pid"]["numbers"], ["001", "002", "003"])
        self.assertEqual(approval["filled"], 3)
        self.assertEqual(approval["pid"]["fteDetails"][2]["hireDate"], "2027-03-01")
        self.assertEqual(self.approval_action("request", **fields).status_code, 400)
        self.assertEqual(self.approval_action("request_draft", **fields).status_code, 400)
        reloaded = self.client.get("/api/approval-cycle/queue/?scope=mine").data["rows"][0]["projectApproval"]
        self.assertEqual(reloaded["pid"]["request"], request_number)

    def test_locked_scope_fte_and_pid_draft_before_business_case_and_final_approval(self):
        self.assign_approval_manager()
        self.client.credentials(HTTP_X_USER_EMAIL="manager@example.com")
        url = f"/api/approval-cycle/projects/{self.project.pk}/"
        row = self.client.get("/api/approval-cycle/queue/?scope=mine").data["rows"][0]
        self.assertTrue(row["businessCaseBlocked"])
        self.assertEqual(row["projectApproval"]["count"], 98)
        self.assertTrue(row["projectApproval"]["scopeLocked"])
        draft = {"action": "request_draft", "version": "", "site": "GSC Mumbai", "customer": "Demo"}
        invalid = self.edit_post(url, {**draft, "site": "Other"}, page="approvals")
        self.assertEqual(invalid.status_code, 400)
        self.assertFalse(ApprovalWorkflow.objects.filter(migration_request_id=self.project.migration_request_id).exists())
        saved = self.edit_post(url, draft, page="approvals")
        self.assertEqual(saved.status_code, 200, saved.data)
        approval = saved.data["row"]["projectApproval"]
        self.assertEqual(approval["count"], 98)
        self.assertEqual(approval["pidDraft"]["customer"], "Demo")
        self.assertFalse(approval["hasPidRequest"])
        self.assertEqual(self.client.post(url, {
            **draft, "version": approval["version"],
        }, format="json").data["code"], "edit_lease_lost")
        stale = self.edit_post(url, draft, page="approvals")
        self.assertEqual(stale.status_code, 409)
        self.assertEqual(self.approval_action("request", site="GSC Mumbai", customer="Demo", unit="HQ").status_code, 409)
        self.assertEqual(self.approval_action("update", numbers=["1"] * 98).status_code, 409)
        self.scope.lines.filter(job_level="JL2").update(locked_at=None)
        row = self.client.get("/api/approval-cycle/queue/?scope=mine").data["rows"][0]["projectApproval"]
        self.assertFalse(row["scopeLocked"])
        self.assertEqual(row["count"], 0)
        self.assertIsNone(row["pidDraft"])
        self.assertEqual(self.approval_action("request_draft", site="GSC Mumbai").status_code, 400)

    @patch("api.views.approval_cycle._notify_next_approvers")
    def test_authorized_approach_cancellation_archives_decisions_and_manual_evidence(self, notify):
        self.assign_approval_manager()
        self.project.business_case_submission_date = timezone.now()
        self.project.save()
        now = timezone.now()
        workflow = ApprovalWorkflow.objects.create(
            migration_request_id=self.project.migration_request_id, area_head_status="approved",
            pmo_status="approved", bpm_status="approved", bpm_budget_status="within", wpm_review_status="approved",
            elt_status="approved", elt_comment="ELT signed", elt_approved_by="elt@example.com", elt_date=now,
            gsc_head_status="approved", gsc_head_approved_by="gsc@example.com", gsc_head_date=now,
            project_approval={"first": "elt", "sentBy": "manager@example.com", "pidDraft": {"site": "GSC Mumbai"}},
        )
        self.client.credentials(HTTP_X_USER_EMAIL="owner@example.com")
        denied = self.client.post(f"/api/approval-cycle/projects/{self.project.pk}/", {
            "action": "cancel_approach", "version": workflow.updated_at.isoformat(),
        }, format="json")
        self.assertEqual(denied.status_code, 403)
        self.client.credentials(HTTP_X_USER_EMAIL="manager@example.com")
        with self.captureOnCommitCallbacks(execute=True):
            cancelled = self.approval_action("cancel_approach")
        self.assertEqual(cancelled.status_code, 200, cancelled.data)
        notify.assert_not_called()
        workflow.refresh_from_db()
        self.assertEqual(workflow.elt_status, "")
        self.assertEqual(workflow.gsc_head_status, "")
        self.assertEqual(workflow.wpm_review_status, "approved")
        self.assertEqual(workflow.project_approval["pidDraft"]["site"], "GSC Mumbai")
        history = workflow.project_approval["approachHistory"][0]
        self.assertEqual(history["order"], ["elt", "gsc_head"])
        self.assertEqual(history["decisions"]["elt"]["comment"], "ELT signed")
        self.assertEqual(history["decisions"]["gsc_head"]["by"], "gsc@example.com")
        self.assertEqual(history["cancelledBy"], "manager@example.com")
        self.assertEqual(cancelled.data["row"]["finalOrder"], [])
        self.assertFalse(cancelled.data["row"]["completed"])
        self.assertEqual(self.approval_action("cancel_approach").status_code, 409)
        upload = SimpleUploadedFile("approval.eml", b"From: reviewer@example.com\r\n\r\nApproved")
        result = self.edit_post(f"/api/approval-cycle/projects/{self.project.pk}/", {
            "action": "send", "first": "manual", "version": workflow.updated_at.isoformat(), "evidence": upload,
        }, page="approvals", format="multipart")
        self.assertEqual(result.status_code, 200, result.data)
        evidence = result.data["row"]["projectApproval"]["manualApproval"]
        ProjectAttributesAccess.objects.create(email="admin@example.com", is_super_admin=True)
        self.client.credentials(HTTP_X_USER_EMAIL="admin@example.com")
        cancelled = self.approval_action("cancel_approach")
        self.assertEqual(cancelled.status_code, 200, cancelled.data)
        history = cancelled.data["row"]["projectApproval"]["approachHistory"]
        self.assertEqual(history[-1]["manualApproval"], evidence)
        self.assertEqual(history[-1]["cancelledBy"], "admin@example.com")
        download = f"/api/approval-cycle/projects/{self.project.pk}/manual/{evidence['id']}/"
        self.assertEqual(self.client.get(download).content, b"From: reviewer@example.com\r\n\r\nApproved")
        self.assertEqual(self.approval_action("send", first="gsc_head").status_code, 200)
        workflow.refresh_from_db()
        workflow.elt_status = workflow.gsc_head_status = "approved"
        workflow.save()
        self.assertEqual(self.approval_action("request", **self.complete_pid_request()).status_code, 200)
        self.assertEqual(self.approval_action("cancel_approach").status_code, 409)
        self.client.credentials(HTTP_X_USER_EMAIL="owner@example.com")
        viewer = self.client.get("/api/approval-cycle/queue/?scope=mine").data["rows"][0]["projectApproval"]
        self.assertFalse(viewer["canCancelApproach"])
        self.assertEqual(viewer["approachHistory"], [])
        notify.assert_not_called()
        from api.views.business_case import _reset_workflow
        _reset_workflow(self.project)
        workflow.refresh_from_db()
        self.assertEqual(workflow.project_approval["approachHistory"], history)

    def test_external_pid_update_prevents_approach_cancellation(self):
        self.assign_approval_manager()
        self.project.business_case_submission_date = timezone.now()
        self.project.save()
        ApprovalWorkflow.objects.create(
            migration_request_id=self.project.migration_request_id, area_head_status="approved",
            pmo_status="approved", bpm_status="approved", bpm_budget_status="within", wpm_review_status="approved",
            elt_status="approved", gsc_head_status="approved", project_approval={"first": "elt"},
        )
        self.client.credentials(HTTP_X_USER_EMAIL="manager@example.com")
        update = self.approval_action("update", rtm="RTM-123", numbers=["P001"] + [""] * 97)
        self.assertEqual(update.status_code, 200, update.data)
        self.assertFalse(update.data["row"]["projectApproval"]["canCancelApproach"])
        self.assertEqual(self.approval_action("cancel_approach").status_code, 409)

    def test_scope_boundaries_persist_only_in_scope_and_only_real_edits_flag_review(self):
        self.rates()
        self.save(action="submit")
        scope_url = f"/api/migration-dashboard/projects/{self.project.pk}/scope-statement/"
        response = self.edit_post(
            scope_url + "save/", {"action": "unlock", "reason": "Add wave detail"}, page="scope-statement",
        )
        self.assertEqual(response.status_code, 200, response.data)
        # Open Scope blocks the case transiently, without a sticky review flag.
        self.assertEqual(self.client.get(self.url).data["status"], "needs_review")
        self.assertFalse(BusinessCase.objects.get().review_required)
        # Re-lock with unchanged values (new timestamps only).
        for line in self.scope.lines.all():
            line.locked_at = timezone.now()
            line.save()
        self.scope.refresh_from_db()
        self.scope.status = "submitted"
        self.scope.save()
        self.assertEqual(self.client.get(self.url).data["status"], "submitted")
        self.assertFalse(BusinessCase.objects.get().review_required)
        self.edit_post(scope_url + "save/", {"action": "unlock", "reason": "Edit assumptions"}, page="scope-statement")
        response = self.edit_post(scope_url + "save/", {
            "assumptions": "English only",
            "waves": [{"name": "Legacy wave", "date": "2027-02-01", "fte": 98}],
        }, page="scope-statement")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertTrue(BusinessCase.objects.get().review_required)
        scope_data = self.client.get(self.url).data["scope"]
        self.assertEqual(scope_data["assumptions"], "English only")
        self.assertNotIn("outOfScope", scope_data)
        self.assertNotIn("scopeText", scope_data)

    def test_scope_input_edits_flag_submitted_scope_for_review(self):
        response = self.save(intake={"proposed_scope": "Updated transfer scope"})
        self.assertEqual(response.status_code, 200, response.data)
        self.scope.refresh_from_db()
        self.assertTrue(self.scope.review_required)
        self.assertTrue(response.data["scope"]["reviewRequired"])
        self.assertFalse(response.data["financials"]["ready"])
        self.assertEqual(self.scope.audit_log[-1]["action"], "intake_changed")

    def test_stale_scope_or_rate_snapshot_cannot_be_submitted(self):
        self.rates()
        source_version = self.client.get(self.url).data["sourceVersion"]
        rate = BusinessCaseCostRate.objects.filter(job_level="JL2").first()
        rate.annual_cost += 1
        rate.save()
        response = self.save(action="submit", sourceVersion=source_version)
        self.assertEqual(response.status_code, 409)
        self.assertFalse(BusinessCase.objects.exists())

    def test_queue_disables_approval_for_changed_sources(self):
        self.rates()
        self.save(action="submit")
        self.project.project_name = "Review-required project"
        self.project.save()
        ApprovalInput.objects.create(activity_function="Ocean", product="Documentation", bpm="approver@example.com")
        self.client.credentials(HTTP_X_USER_EMAIL="approver@example.com")
        response = self.client.get("/api/approval-cycle/queue/")
        self.assertEqual(response.status_code, 200)
        row = next(item for item in response.data["rows"] if item["migration_request_id"] == self.project.migration_request_id)
        self.assertEqual(row["businessCaseStatus"], "needs_review")
        self.assertTrue(row["businessCaseBlocked"])
        self.assertFalse(row["completed"])
        self.assertFalse(row["actionable"])

    @patch("api.views.approval_cycle._notify_next_approvers")
    def test_approval_queue_scopes_personal_requests_and_protects_all_history(self, notify):
        unrelated = MigrationIntakeSubmission.objects.get(pk=self.project.pk)
        unrelated.pk = None
        unrelated.migration_request_id = "BC-UNRELATED-TEST"
        unrelated.requestor = "stranger@example.com"
        unrelated.function_name = "Backoffice"
        unrelated.save()

        ApprovalInput.objects.create(
            activity_function="Ocean", product="Documentation", area_head="approver@example.com",
            pmo="approver@example.com",
        )
        ApprovalWorkflow.objects.create(
            migration_request_id=self.project.migration_request_id,
            area_head_status="approved",
            area_head_approved_by="approver@example.com",
        )

        response = self.client.get("/api/approval-cycle/queue/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual([row["migration_request_id"] for row in response.data["rows"]], [self.project.migration_request_id])
        self.assertTrue(response.data["rows"][0]["submittedByMe"])
        self.assertEqual(self.client.get("/api/approval-cycle/queue/?scope=all").status_code, 403)

        self.client.credentials(HTTP_X_USER_EMAIL="approver@example.com")
        response = self.client.get("/api/approval-cycle/queue/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data["rows"]), 1)
        self.assertTrue(response.data["rows"][0]["approvedByMe"])
        self.assertFalse(response.data["rows"][0]["submittedByMe"])
        self.assertTrue(response.data["rows"][0]["businessCaseBlocked"])
        self.assertEqual(self.client.post("/api/approval-cycle/decision/", {
            "migration_request_id": self.project.migration_request_id,
            "role": "pmo", "action": "approved",
        }, format="json").status_code, 409)
        self.project.business_case_submission_date = timezone.now()
        self.project.save()
        response = self.client.post("/api/approval-cycle/decision/", {
            "migration_request_id": self.project.migration_request_id,
            "role": "pmo",
            "action": "approved",
        }, format="json")
        self.assertEqual(response.status_code, 409, response.data)
        row, = self.client.get("/api/approval-cycle/queue/").data["rows"]
        self.assertTrue(row["approvedByMe"])
        self.assertFalse(row["actionable"])
        self.assertEqual(row["currentRole"], "bpm")

        ProjectAttributesAccess.objects.create(email="admin@example.com", is_super_admin=True)
        self.client.credentials(HTTP_X_USER_EMAIL="admin@example.com")
        response = self.client.get("/api/approval-cycle/queue/?scope=all")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["scope"], "all")
        self.assertEqual(response.data["count"], 2)

    @patch("api.views.approval_cycle._notify_next_approvers")
    @patch("api.views.approval_cycle._notify_return_owner")
    def test_gsc_first_return_and_external_rtm(self, notify, notify_next):
        self.assign_approval_manager()
        self.project.business_case_submission_date = timezone.now()
        self.project.save()
        assign_final_approvers(self.project, elt="review@example.com", gsc_head="review@example.com")
        workflow = ApprovalWorkflow.objects.create(
            migration_request_id=self.project.migration_request_id,
            area_head_status="approved", pmo_status="approved", bpm_status="approved",
            bpm_budget_status="within", wpm_review_status="approved",
        )
        self.client.credentials(HTTP_X_USER_EMAIL="manager@example.com")
        self.assertEqual(self.client.get("/api/approval-cycle/queue/").data["rows"][0]["currentRole"], None)
        with self.captureOnCommitCallbacks(execute=True):
            sent = self.approval_action("send", first="gsc_head")
        self.assertEqual(sent.status_code, 200, sent.data)
        self.assertEqual(sent.data["row"]["currentRole"], "gsc_head")
        notify_next.assert_not_called()
        self.assertEqual(self.approval_action("send", first="elt").status_code, 409)
        self.client.credentials(HTTP_X_USER_EMAIL="review@example.com")

        def decide(role, action="approved"):
            result = self.client.post("/api/approval-cycle/decision/", {
                "migration_request_id": workflow.migration_request_id, "role": role,
                "action": action, "comment": "Review",
            }, format="json")
            self.assertEqual(result.status_code, 200, result.data)
            return result.data["row"]

        self.assertEqual(decide("gsc_head")["currentRole"], "elt")
        self.assertEqual(decide("elt", "returned")["currentRole"], "gsc_head")
        self.assertEqual(notify.call_args.args[1], "gsc_head")
        self.assertEqual(decide("gsc_head")["currentRole"], "elt")
        self.assertTrue(decide("elt")["completed"])
        self.client.credentials(HTTP_X_USER_EMAIL="manager@example.com")
        numbers = [str(i) for i in range(98)]
        self.assertEqual(self.approval_action("update", numbers=numbers).status_code, 400)
        saved = self.approval_action("update", numbers=numbers, rtm="RTM-1")
        self.assertEqual(saved.data["row"]["projectApproval"]["filled"], 98)
        self.assertEqual(self.approval_action("update", numbers=numbers, rtm="RTM-1",
                                              version=sent.data["row"]["projectApproval"]["version"]).status_code, 409)


class FinalApprovalTrayVisibilityTests(TestCase):
    client_class = APIClient

    @classmethod
    def setUpTestData(cls):
        cls.reviewer = "reviewer@example.com"
        cls.other = "other@example.com"
        cls.admin = "admin@example.com"
        cls.approvers = {"Documentation": (cls.reviewer, cls.other), "Booking": (cls.other, cls.reviewer)}
        ProjectAttributesAccess.objects.create(email=cls.reviewer, approval_workflow=True)
        ProjectAttributesAccess.objects.create(email=cls.admin, is_super_admin=True)

    def add_review(self, request_id, product, first, **decisions):
        project = MigrationIntakeSubmission.objects.create(
            migration_request_id=request_id, project_name=request_id, requestor=self.reviewer,
            function_name="Ocean", products=[product], fte_number="10",
            business_case_submission_date=timezone.now(),
        )
        elt, head = self.approvers[product]
        assign_final_approvers(project, elt=elt, gsc_head=head)
        ApprovalWorkflow.objects.create(
            migration_request_id=request_id, bpm_status="approved",
            project_approval={"first": first} if first else {}, **decisions,
        )

    def queue(self, scope, **params):
        response = self.client.get("/api/approval-cycle/queue/", {"scope": scope, **params})
        self.assertEqual(response.status_code, 200, response.data)
        return response.data

    def test_regular_reviewer_only_sees_projects_assigned_for_that_tray_role(self):
        self.add_review("MY-ELT", "Documentation", "elt")
        self.add_review("MY-HEAD", "Booking", "gsc_head")
        self.add_review("OTHER-ELT", "Booking", "elt")
        self.add_review("OTHER-HEAD", "Documentation", "gsc_head")
        self.add_review("ELT-REASSIGNED", "Booking", "elt",
                        elt_status="approved", elt_approved_by=self.reviewer)
        self.add_review("HEAD-REASSIGNED", "Documentation", "elt",
                        gsc_head_status="returned", gsc_head_approved_by=self.reviewer)
        self.client.credentials(HTTP_X_USER_EMAIL=self.reviewer)

        for role, allowed, excluded, other_role_project in (
            ("elt", "MY-ELT", "ELT-REASSIGNED", "HEAD-REASSIGNED"),
            ("gsc_head", "MY-HEAD", "HEAD-REASSIGNED", "ELT-REASSIGNED"),
        ):
            with self.subTest(role=role):
                queue = self.queue(role)
                self.assertFalse(queue["isSuperAdmin"])
                self.assertEqual({(row["migration_request_id"], row["trayStatus"]) for row in queue["rows"]},
                                 {(allowed, "pending"), (other_role_project, "pending")})
                self.assertEqual(self.queue(role, migration_request_id=excluded)["rows"], [])

    def test_super_admin_sees_other_reviewers_projects_without_decision_rights(self):
        self.client.credentials(HTTP_X_USER_EMAIL=self.admin)
        for role, other_role in (("elt", "gsc_head"), ("gsc_head", "elt")):
            self.add_review(f"{role}-pending", "Documentation", role)
            self.add_review(f"{role}-approved", "Booking", role,
                            **{f"{role}_status": "approved", f"{role}_approved_by": self.other})
            self.add_review(f"{role}-returned", "Booking", other_role,
                            **{f"{role}_status": "returned", f"{role}_approved_by": self.other})
        self.add_review("NOT-ROUTED", "Documentation", None)

        for role, other_role in (("elt", "gsc_head"), ("gsc_head", "elt")):
            with self.subTest(role=role):
                queue = self.queue(role)
                self.assertTrue(queue["isSuperAdmin"])
                self.assertEqual({(row["migration_request_id"], row["trayStatus"]) for row in queue["rows"]}, {
                    (f"{role}-pending", "pending"), (f"{role}-approved", "approved"),
                    (f"{role}-returned", "returned"), (f"{other_role}-approved", "pending"),
                    (f"{other_role}-returned", "pending"),
                })
                self.assertTrue(all(not row["actionable"] for row in queue["rows"]))
                response = self.client.post("/api/approval-cycle/decision/", {
                    "migration_request_id": f"{role}-pending", "role": role, "action": "approved",
                }, format="json")
                self.assertEqual(response.status_code, 403)
