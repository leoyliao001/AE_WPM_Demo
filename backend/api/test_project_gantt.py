from datetime import datetime
from types import SimpleNamespace
from unittest.mock import Mock, patch

from django.test import SimpleTestCase, TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from api.models import MigrationIntakeSubmission, ProjectGanttPlan, ScopeStatement, ScopeStatementLine
from api.test_page_edit_helpers import PageEditTestMixin
from api.views.project_gantt import (
    DEFAULT_LIFECYCLE_STAGE_BY_TASK_ID,
    TEMPLATE_TASKS,
    _normalize_tasks,
    _phase_tracker_states,
    _cohort_task_id,
    _serialize_plan,
    build_template_tasks,
    merge_gantt_tasks_with_template,
    synchronize_gantt_cohort_rows,
)
from api.views.project_gantt_attributes import _normalize_task_rows
from api.views.stakeholder_registration import _assigned_role_emails


class ProjectGanttTaskSchemaTests(SimpleTestCase):
    def test_assigned_role_emails_resolve_team_member_email(self):
        registration = SimpleNamespace(
            team_members=[
                {"id": "person-1", "email": "FPO@example.com"},
                {"id": "person-2", "email": "other@example.com"},
            ],
            assignments={"fpo": {"personIds": ["person-1"]}},
        )

        self.assertEqual(_assigned_role_emails(registration, "fpo"), ["fpo@example.com"])

    def test_template_tasks_have_lifecycle_stages_and_no_standard_ranges(self):
        tasks = build_template_tasks()

        self.assertEqual(len(tasks), len(TEMPLATE_TASKS))
        tracked = [task for task in tasks if task.get("phaseTracked")]
        self.assertEqual(len(tracked), 15)
        self.assertEqual(
            [task["name"] for task in tracked if task["lifecycleStage"] == "initiate"],
            [
                "Stakeholder Registration",
                "Opportunity Assessment",
                "Scope Statement",
                "Business Case",
                "Project Charter",
                "People Consultation & Compliance",
                "Resources (FTE)",
                "Access & Enablement Requirements",
                "Safety & Resilience",
                "Approvals",
                "Gantt",
            ],
        )
        self.assertEqual(
            [task["name"] for task in tracked if task["lifecycleStage"] == "plan"],
            ["Knowledge Transfer", "Baseline & KPIs"],
        )
        self.assertTrue(all(task["lifecycleStage"] for task in tasks))
        self.assertTrue(all("standard" not in task for task in tasks))
        self.assertTrue(all("completedAt" not in task for task in tasks))
        self.assertTrue(all(task["plan"] is None for task in tasks))

    def test_resource_cohorts_add_rows_to_each_non_initiate_phase(self):
        tasks = build_template_tasks(cohort_names=["Wave 1", "Wave 2"])
        cohort_tasks = [task for task in tasks if task.get("cohortTracked")]

        self.assertEqual(len(tasks), 15 + 2 * 4)
        self.assertEqual(
            [task["lifecycleStage"] for task in cohort_tasks],
            [
                "plan", "plan",
                "execute", "execute",
                "monitor_control", "monitor_control",
                "close_realize_value", "close_realize_value",
            ],
        )
        self.assertEqual(
            [task["name"] for task in cohort_tasks],
            ["Wave 1", "Wave 2"] * 4,
        )
        self.assertFalse(any(
            task.get("cohortTracked") and task["lifecycleStage"] == "initiate"
            for task in tasks
        ))

    def test_cohort_rows_preserve_matching_plans_and_rebuild_removed_rows(self):
        tasks, _ = merge_gantt_tasks_with_template(
            [
                {
                    "id": _cohort_task_id("execute", "Wave 1"),
                    "plan": {"startWeek": 3, "endWeek": 5},
                },
                {
                    "id": _cohort_task_id("execute", "Removed Wave"),
                    "plan": {"startWeek": 6, "endWeek": 8},
                },
            ],
            cohort_names=["Wave 1", "Wave 2"],
        )
        by_id = {task["id"]: task for task in tasks}

        self.assertEqual(
            by_id[_cohort_task_id("execute", "Wave 1")]["plan"],
            {"startWeek": 3, "endWeek": 5},
        )
        self.assertIsNone(by_id[_cohort_task_id("execute", "Wave 2")]["plan"])
        self.assertNotIn(_cohort_task_id("execute", "Removed Wave"), by_id)

    def test_task_normalization_accepts_only_current_resource_cohorts(self):
        cohort_task_id = _cohort_task_id("plan", "Wave 1")
        tasks = _normalize_tasks(
            [{"id": cohort_task_id, "plan": {"startWeek": 2, "endWeek": 4}}],
            cohort_names=["Wave 1"],
        )
        cohort_task = next(task for task in tasks if task["id"] == cohort_task_id)

        self.assertTrue(cohort_task["cohortTracked"])
        self.assertEqual(cohort_task["cohortName"], "Wave 1")
        with self.assertRaisesRegex(ValueError, "Unknown Project Phase task"):
            _normalize_tasks([{"id": _cohort_task_id("plan", "Unknown")}], cohort_names=["Wave 1"])

    def test_gantt_response_initializes_saved_cohorts_in_draft(self):
        project = SimpleNamespace(
            id=5,
            migration_request_id="WPM_TEST",
            created_at=datetime(2026, 1, 5),
            business_case_submission_date=None,
        )
        plan = SimpleNamespace(tasks=[], updated_at=None)

        with (
            patch(
                "api.views.project_gantt._phase_tracker_states",
                return_value={"phase-resources": {"status": "in_progress"}},
            ),
            patch(
                "api.views.project_gantt.ProjectResources.objects.filter",
                **{"return_value.first.return_value": SimpleNamespace(
                    rows=[{"cohort": "Wave 1"}, {"cohort": "Wave 2"}],
                    use_custom_cohorts=True, no_cohorts_required=False,
                )},
            ),
            patch("api.services.gantt_milestones.build_milestone_tree", return_value={}),
        ):
            response = _serialize_plan(plan, project)

        self.assertFalse(response["resources_ready"])
        self.assertEqual(response["cohort_mode"], "cohorts")
        self.assertEqual(response["cohort_names"], ["Wave 1", "Wave 2"])
        self.assertEqual(len(response["tasks"]), 15 + 8)
        self.assertEqual(
            len([task for task in response["tasks"] if task.get("cohortTracked")]),
            8,
        )

    def test_confirmed_resource_changes_rebuild_persisted_gantt_cohort_rows(self):
        plan = SimpleNamespace(tasks=[{"id": "stale-cohort-row"}], save=Mock())
        normalized_tasks = [{"id": "current-cohort-row"}]
        with (
            patch("api.views.project_gantt.ProjectGanttPlan.objects.filter") as find_plan,
            patch(
                "api.views.project_gantt._normalize_tasks",
                return_value=normalized_tasks,
            ),
        ):
            find_plan.return_value.first.return_value = plan
            synchronize_gantt_cohort_rows(SimpleNamespace(pk=6, created_at=None), ["Stale"], ["Wave 1"])

        self.assertEqual(plan.tasks[0]["id"], normalized_tasks[0]["id"])
        plan.save.assert_called_once_with(update_fields=["tasks", "milestones", "updated_at"])

    def test_tracker_rows_are_restored_and_live_actual_clears_after_reopen(self):
        created_at = datetime(2026, 1, 5)
        secured_at = datetime(2026, 1, 20)
        saved = [
            {
                "id": "phase-scope-statement",
                "name": "Renamed",
                "lifecycleStage": "execute",
                "plan": {"startWeek": 1, "endWeek": 4},
                "actual": {"startWeek": 1, "endWeek": 3},
            }
        ]

        secured, _ = merge_gantt_tasks_with_template(
            saved,
            created_at=created_at,
            phase_states={
                "phase-scope-statement": {
                    "status": "secured",
                    "completedAt": secured_at,
                }
            },
        )
        scope_task = next(task for task in secured if task["id"] == "phase-scope-statement")
        self.assertEqual(scope_task["name"], "Scope Statement")
        self.assertEqual(scope_task["lifecycleStage"], "initiate")
        self.assertEqual(scope_task["phaseStatus"], "secured")
        self.assertIsNotNone(scope_task["actual"])
        self.assertEqual(
            len([task for task in secured if task.get("phaseTracked")]),
            15,
        )

        reopened, _ = merge_gantt_tasks_with_template(
            saved,
            created_at=created_at,
            phase_states={"phase-scope-statement": {"status": "in_progress"}},
        )
        scope_task = next(task for task in reopened if task["id"] == "phase-scope-statement")
        self.assertEqual(scope_task["phaseStatus"], "in_progress")
        self.assertIsNone(scope_task["actual"])

    def test_tracker_task_normalization_ignores_client_status_and_actual(self):
        tasks = _normalize_tasks(
            [
                {
                    "id": "phase-scope-statement",
                    "name": "Changed name",
                    "lifecycleStage": "execute",
                    "actual": {"startWeek": 1, "endWeek": 2},
                    "phaseStatus": "secured",
                }
            ]
        )
        task = next(task for task in tasks if task["id"] == "phase-scope-statement")

        self.assertEqual(task["name"], "Scope Statement")
        self.assertEqual(task["lifecycleStage"], "initiate")
        self.assertIsNone(task["actual"])
        self.assertNotIn("phaseStatus", task)

    def test_existing_plans_keep_matching_steps_and_drop_removed_tasks(self):
        tasks, _ = merge_gantt_tasks_with_template(
            [
                {
                    "id": "business-case",
                    "plan": {"startWeek": 2, "endWeek": 4},
                },
                {
                    "id": "opportunity-assessment",
                    "plan": {"startWeek": 1, "endWeek": 3},
                },
                {
                    "id": "knowledge-transfer",
                    "plan": {"startWeek": 5, "endWeek": 7},
                },
                {
                    "id": "hypercare",
                    "name": "Hypercare stage",
                    "plan": {"startWeek": 8, "endWeek": 9},
                },
            ],
        )

        by_id = {task["id"]: task for task in tasks}
        self.assertEqual(len(tasks), 15)
        self.assertEqual(by_id["phase-business-case"]["plan"], {"startWeek": 2, "endWeek": 4})
        self.assertEqual(by_id["phase-opportunity-assessment"]["plan"], {"startWeek": 1, "endWeek": 3})
        self.assertEqual(by_id["phase-knowledge-transfer"]["plan"], {"startWeek": 5, "endWeek": 7})
        self.assertNotIn("hypercare", by_id)

    def test_old_standard_data_is_not_returned_and_template_stage_is_added(self):
        tasks, _template = merge_gantt_tasks_with_template(
            [
                {
                    "id": "business-case",
                    "name": "Business Case (Memo)",
                    "standard": {"startWeek": 1, "endWeek": 2},
                    "plan": None,
                }
            ]
        )

        task = next(task for task in tasks if task["id"] == "phase-business-case")
        self.assertEqual(task["lifecycleStage"], "initiate")
        self.assertEqual(task["name"], "Business Case")
        self.assertIsNone(task["plan"])
        self.assertNotIn("standard", task)
        self.assertNotIn("completedAt", task)

    def test_task_normalization_persists_lifecycle_stage_without_standard(self):
        tasks = _normalize_tasks(
            [
                {
                    "id": "knowledge-transfer",
                    "name": "Knowledge Transfer",
                    "standard": {"startWeek": 3, "endWeek": 4},
                    "plan": None,
                }
            ]
        )
        task = next(task for task in tasks if task["id"] == "phase-knowledge-transfer")

        self.assertEqual(
            task["lifecycleStage"],
            DEFAULT_LIFECYCLE_STAGE_BY_TASK_ID["phase-knowledge-transfer"],
        )
        self.assertNotIn("standard", task)
        self.assertNotIn("completedAt", task)

    def test_task_normalization_rejects_steps_outside_project_phases(self):
        with self.assertRaisesRegex(ValueError, "Unknown Project Phase task"):
            _normalize_tasks(
                [
                    {
                        "id": "custom-task",
                        "name": "Custom task",
                    }
                ]
            )

    def test_attributes_task_normalization_preserves_lifecycle_stage(self):
        tasks = _normalize_task_rows(
            [
                {
                    "task_id": "phase-decisions-agreements",
                    "name": "Changed name",
                    "lifecycleStage": "initiate",
                }
            ]
        )
        task = next(task for task in tasks if task["id"] == "phase-decisions-agreements")

        self.assertEqual(task["lifecycleStage"], "close_realize_value")
        self.assertEqual(task["name"], "Decisions & Agreements")
        self.assertEqual(len(tasks), 15)
        self.assertNotIn("standard", task)

    def test_attributes_reject_task_rows_outside_project_phases(self):
        with self.assertRaisesRegex(ValueError, "Unknown Project Phase task"):
            _normalize_task_rows(
                [{"task_id": "custom-close-task", "name": "Custom close task"}]
            )

    def test_gantt_response_does_not_expose_removed_summary_fields(self):
        project = SimpleNamespace(
            id=5,
            migration_request_id="WPM_TEST",
            created_at=datetime(2026, 1, 5),
            business_case_submission_date=None,
        )
        plan = SimpleNamespace(tasks=[], updated_at=None)

        with patch("api.views.project_gantt._phase_tracker_states", return_value={}), \
                patch("api.views.project_gantt._gantt_cohort_configuration", return_value=("pending", [])), \
                patch("api.services.gantt_milestones.build_milestone_tree", return_value={}):
            response = _serialize_plan(plan, project)

        self.assertEqual(len(response["tasks"]), 15)
        self.assertFalse(response["resources_ready"])
        self.assertEqual(response["cohort_names"], [])
        self.assertTrue(all(task["phaseTracked"] for task in response["tasks"]))
        self.assertNotIn("region", response)
        self.assertNotIn("areas", response)
        self.assertNotIn("meta", response)
        self.assertEqual(
            [bar_type["id"] for bar_type in response["barTypes"]],
            ["plan", "actual"],
        )


class ProjectGanttPhaseStateTests(PageEditTestMixin, TestCase):
    edit_page = "gantt"

    def setUp(self):
        self.client = APIClient()
        self.client.credentials(HTTP_X_USER_EMAIL="owner@example.com")
        self.project = MigrationIntakeSubmission.objects.create(
            migration_request_id="GANTT-PHASE-TEST",
            requestor="owner@example.com",
            project_name="Gantt phase test",
            function_name="Order to cash",
            products=["Ocean"],
            region="EUR",
            fte_number="1",
        )

    def test_business_case_milestone_plan_syncs_target_dates_to_intake(self):
        self.project.target_start_date = "2027-02-01"
        self.project.target_end_date = "2027-06-30"
        self.project.save(update_fields=["target_start_date", "target_end_date"])
        url = f"/api/migration-dashboard/projects/{self.project.pk}/gantt/"

        response = self.edit_request("put", url, {"milestones": {
            "business-case-submitted": {
                "plan": {"start": "2027-03-01", "end": "2027-07-31"},
            },
        }})

        self.assertEqual(response.status_code, 200, response.data)
        self.project.refresh_from_db()
        self.assertEqual(self.project.target_start_date, "2027-03-01")
        self.assertEqual(self.project.target_end_date, "2027-07-31")
        audit = self.project.intake_audit_log[-1]
        self.assertEqual(audit["from"], "gantt_business_case_milestone")
        self.assertEqual(audit["changes"]["target_start_date"], {
            "old": "2027-02-01", "new": "2027-03-01",
        })

    @patch("api.views.project_gantt._phase_tracker_states", return_value={"phase-resources": {"status": "secured"}})
    def test_mobilization_end_syncs_all_hiring_types_and_clears_only_its_cohort(self, _states):
        from api.models import ProjectMilestoneCompletion, ProjectResources

        resources = ProjectResources.objects.create(project=self.project, status="confirmed", rows=[
            {"id": str(i), "cohort": cohort, "hiringType": kind, "actualDoj": "2026-02-02"}
            for i, (cohort, kind) in enumerate([
                ("A", "External"), ("A", "Efficiency"), ("A", "Backfill"), ("B", "IJP"),
            ])
        ])
        for cohort in ("A", "B"):
            ProjectMilestoneCompletion.objects.create(
                project=self.project, milestone_id="resources-execution-complete",
                cohort=cohort, completed_at=timezone.now(), completed_by=self.project.requestor,
            )
        self.client = APIClient()
        self.client.credentials(HTTP_X_USER_EMAIL=self.project.requestor)
        url = f"/api/migration-dashboard/projects/{self.project.pk}/gantt/"
        for end, expected in [("2026-01-10", "2026-01-10"), ("2026-01-20", "2026-01-20"), (None, "")]:
            items = {
                "resources-hr-joined::A": {
                    "plan": {"start": "2026-01-01", "end": end} if end else None,
                    "comments": [{"id": str(end), "text": f"Change to {end}"}],
                },
                "resources-hr-joined::B": {"plan": {"start": "2026-02-01", "end": "2026-02-15"}},
            }
            response = self.edit_request("put", url, {"milestones": items})
            self.assertEqual(response.status_code, 200, response.data)
            resources.refresh_from_db()
            self.assertEqual([r["plannedDoj"] for r in resources.rows], [expected] * 3 + ["2026-02-15"])
            self.assertEqual([r["actualDoj"] for r in resources.rows], ["2026-02-02"] * 4)

    def test_project_milestones_can_be_saved_before_resources_exist(self):
        self.client = APIClient()
        self.client.credentials(HTTP_X_USER_EMAIL=self.project.requestor)
        url = f"/api/migration-dashboard/projects/{self.project.pk}/gantt/"
        plan = {"start": "2026-01-05", "end": "2026-01-09"}
        items = {"scope-finalized": {"plan": plan}}
        self.assertEqual(self.client.put(url, {"milestones": items}, format="json").status_code, 409)
        response = self.edit_request(
            "put", url, {"milestones": items},
        )

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["cohort_mode"], "default")
        self.assertEqual(response.data["cohort_names"], ["Default Cohort"])
        self.assertFalse(response.data["resources_ready"])
        self.assertEqual(ProjectGanttPlan.objects.get(project=self.project).milestones["items"]["scope-finalized"]["plan"], plan)
        self.assertTrue(any(
            milestone["cohortTracked"]
            for stage in response.data["milestoneTree"]["stages"]
            for artefact in stage["artefacts"] for milestone in artefact["milestones"]
        ))

    def test_owner_people_search_requires_gantt_lease_and_flags_stakeholders(self):
        from api.models import StakeholderRegistration, UserNameList

        UserNameList.objects.create(display_name="Ada Lovelace", mail="ada@example.com")
        UserNameList.objects.create(display_name="Ada Byron", mail="byron@example.com")
        StakeholderRegistration.objects.create(
            project=self.project, team_members=[{"email": "ada@example.com", "fullName": "Ada Lovelace"}],
        )
        self.client = APIClient()
        self.client.credentials(HTTP_X_USER_EMAIL=self.project.requestor)
        url = f"/api/migration-dashboard/projects/{self.project.pk}/gantt/people/?q=ada"

        self.assertEqual(self.client.get(url).status_code, 409)
        response = self.edit_request("get", url, None)

        self.assertEqual(response.status_code, 200)
        flags = {row["mail"]: row["inStakeholders"] for row in response.data["rows"]}
        self.assertEqual(flags, {"ada@example.com": True, "byron@example.com": False})
    def test_scope_statement_unlock_clears_live_actual(self):
        scope = ScopeStatement.objects.create(
            project=self.project,
            status="submitted",
            migratable_fte=1, migratable_fte_confirmed=True,
            submitted_at=timezone.now(),
        )
        for level, fte in (("JL1", 0), ("JL2", 1), ("JL3", 0), ("JL4", 0)):
            ScopeStatementLine.objects.create(
                statement=scope,
                job_level=level,
                migratable_fte=fte,
                locked_at=timezone.now(),
            )

        secured_state = _phase_tracker_states(self.project)
        secured, _ = merge_gantt_tasks_with_template(
            created_at=self.project.created_at,
            phase_states=secured_state,
        )
        scope_task = next(task for task in secured if task["id"] == "phase-scope-statement")
        self.assertEqual(scope_task["phaseStatus"], "secured")
        self.assertIsNotNone(scope_task["actual"])

        scope.review_required = True
        scope.save(update_fields=["review_required"])
        self.assertEqual(_phase_tracker_states(self.project)["phase-scope-statement"]["status"], "secured")
        scope.lines.update(locked_at=None)
        reopened_state = _phase_tracker_states(self.project)
        reopened, _ = merge_gantt_tasks_with_template(
            created_at=self.project.created_at,
            phase_states=reopened_state,
        )
        scope_task = next(task for task in reopened if task["id"] == "phase-scope-statement")
        self.assertEqual(scope_task["phaseStatus"], "in_progress")
        self.assertIsNone(scope_task["actual"])


class GanttMilestoneTests(TestCase):
    def setUp(self):
        self.project = MigrationIntakeSubmission.objects.create(
            migration_request_id="GANTT-MILESTONE-TEST",
            requestor="owner@example.com",
            project_name="Gantt milestone test",
            function_name="Order to cash",
            products=["Ocean"],
            region="EUR",
            fte_number="1",
        )
        self.cohorts = ["Cohort 1", "Cohort 2"]

    def _tree(self, plan=None, states=None):
        from api.services.gantt_milestones import build_milestone_tree

        return build_milestone_tree(self.project, plan, states or {}, self.cohorts)

    @staticmethod
    def _milestone(tree, milestone_id):
        return next(
            milestone
            for stage in tree["stages"]
            for artefact in stage["artefacts"]
            for milestone in artefact["milestones"]
            if milestone["id"] == milestone_id
        )

    def test_tree_has_stage_artefact_milestone_cohort_structure(self):
        tree = self._tree()

        self.assertEqual([stage["id"] for stage in tree["stages"]],
                         ["initiate", "plan", "execute", "monitor_control", "close_realize_value"])
        initiate = [a["id"] for a in tree["stages"][0]["artefacts"]]
        self.assertNotIn("access-enablement", initiate)
        self.assertIn("access-enablement", [a["id"] for a in tree["stages"][2]["artefacts"]])
        self.assertEqual(len(self._milestone(tree, "kt-area-training-scores")["cohorts"]), 2)
        # 9 cohort milestones x 2 cohorts + 12 project-level milestones.
        self.assertEqual(tree["summary"], {"total": 30, "planned": 0, "completed": 0})

    def test_single_milestone_artefact_completes_when_page_is_locked(self):
        locked_at = timezone.now()
        tree = self._tree(states={
            "phase-project-charter": {"status": "secured", "completedAt": locked_at, "completedBy": "pm@example.com"},
            "phase-knowledge-transfer": {"status": "in_progress"},
        })

        charter = self._milestone(tree, "charter-finalized")
        self.assertEqual(charter["status"], "completed")
        self.assertEqual(charter["completedBy"], "pm@example.com")
        # Training scores follow their own Training Scores Complete action, not the KT page phase.
        self.assertEqual(self._milestone(tree, "kt-gsc-training-scores")["cohorts"][0]["status"], "not_started")

    def test_gantt_cannot_complete_milestones_owned_by_source_pages(self):
        from api.services.gantt_milestones import set_manual_completion

        for milestone in ("kt-gsc-training-scores", "lessons-learnt-closed", "charter-finalized"):
            with self.assertRaisesRegex(ValueError, "artefact page"):
                set_manual_completion(self.project, milestone, "Cohort 1" if milestone.startswith("kt") else "", True, "a@example.com", self.cohorts)

    def test_derived_milestones_follow_resources_baseline_and_safety_pages(self):
        from unittest.mock import patch

        from api.models import BaselineKpiRecord, BusinessImpactAnalysis, ProjectMilestoneCompletion, ProjectResources
        from api.services.gantt_milestones import set_manual_completion

        ProjectResources.objects.create(project=self.project, rows=[
            {"id": "r1", "cohort": "Cohort 1", "areaPid": "A1", "areaLockedAt": "2026-12-01T09:00:00+08:00", "areaLockedBy": "area@example.com"},
            {"id": "r2", "cohort": "Cohort 1", "areaPid": "A2", "areaLockedAt": "2026-12-02T09:00:00+08:00", "areaLockedBy": "area2@example.com"},
            {"id": "r3", "cohort": "Cohort 2", "areaPid": "A3", "areaLockedAt": "", "hiringStatus": "In Progress"},
        ])
        ProjectMilestoneCompletion.objects.create(
            project=self.project, milestone_id="resources-execution-complete", cohort="Cohort 2",
            completed_at=timezone.now(), completed_by="pm@example.com",
        )
        BaselineKpiRecord.objects.create(project=self.project, state={"cohorts": {
            "Cohort 1": {"setupSubmitted": True, "setupLocked": True, "setupSubmittedAt": "2026-12-03T10:00:00+08:00",
                         "setupSubmittedBy": "poc@example.com", "kpis": [
                             {"id": "kpi-1", "weeklyValues": [None] * 4, "hypercareClosedAt": "2026-12-20T10:00:00+08:00", "hypercareClosedBy": "sme@example.com"},
                         ]},
            "Cohort 2": {"setupSubmitted": True, "setupLocked": False, "kpis": [
                {"id": "kpi-1", "weeklyValues": ["1", None], "hypercareClosedAt": "2026-12-20T10:00:00+08:00"},
                {"id": "kpi-2", "weeklyValues": [None, None]},
            ]},
        }})
        BusinessImpactAnalysis.objects.create(project=self.project)
        questionnaires = [
            {"status": "signed_off", "submittedAt": "2026-12-04T10:00:00+08:00", "submittedBy": "poc@example.com",
             "reviews": {"resilience": {"at": "2026-12-05T10:00:00+08:00", "by": "br@example.com"}}},
            {"status": "submitted", "submittedAt": "2026-12-06T10:00:00+08:00", "submittedBy": "sme@example.com", "reviews": {}},
        ]
        with patch("api.services.gantt_derived.impact_questionnaires", return_value=questionnaires):
            tree = self._tree()

        def statuses(milestone_id):
            return [row["status"] for row in self._milestone(tree, milestone_id)["cohorts"]]

        self.assertEqual(statuses("resources-execution-complete"), ["in_progress", "completed"])
        self.assertEqual(statuses("resources-hr-joined"), ["not_started", "in_progress"])
        area = self._milestone(tree, "resources-area-pid-release")["cohorts"]
        self.assertEqual([row["status"] for row in area], ["completed", "in_progress"])
        self.assertEqual(area[0]["completedBy"], "area2@example.com")
        self.assertTrue(area[0]["completedAt"].startswith("2026-12-02"))
        definition = self._milestone(tree, "baseline-kpi-definition")["cohorts"]
        self.assertEqual([row["status"] for row in definition], ["completed", "in_progress"])
        self.assertEqual(definition[0]["completedBy"], "poc@example.com")
        self.assertEqual(statuses("hypercare-performance-closed"), ["completed", "in_progress"])
        questionnaire = self._milestone(tree, "safety-area-questionnaire")
        self.assertEqual((questionnaire["status"], questionnaire["completedBy"]), ("completed", "sme@example.com"))
        self.assertEqual(self._milestone(tree, "safety-bcp-signoff")["status"], "in_progress")
        with self.assertRaisesRegex(ValueError, "automatically"):
            set_manual_completion(self.project, "resources-hr-joined", "Cohort 1", True, "a@example.com", self.cohorts)

    def test_legacy_week_plans_convert_to_milestone_dates(self):
        from api.models import ProjectGanttPlan

        plan = ProjectGanttPlan.objects.create(project=self.project, tasks=[
            {"id": "phase-knowledge-transfer", "plan": {"startWeek": 1, "endWeek": 2},
             "comments": [{"id": "c1", "text": "moved", "fromPlan": {"startWeek": 1, "endWeek": 1},
                           "toPlan": {"startWeek": 1, "endWeek": 2}}]},
            {"id": _cohort_task_id("execute", "Cohort 2"), "plan": {"startWeek": 3, "endWeek": 3}},
        ])
        tree = self._tree(plan)
        start = self.project.created_at.date()
        monday = start - timezone.timedelta(days=start.weekday()) + timezone.timedelta(weeks=1)

        plan_rows = self._milestone(tree, "kt-gsc-training-plan")["cohorts"]
        self.assertEqual(plan_rows[0]["plan"], {"start": monday.isoformat(),
                                                "end": (monday + timezone.timedelta(days=13)).isoformat()})
        self.assertEqual(plan_rows[0]["comments"][0]["text"], "moved")
        score_rows = self._milestone(tree, "kt-gsc-training-scores")["cohorts"]
        self.assertEqual(score_rows[1]["plan"]["start"], (monday + timezone.timedelta(weeks=2)).isoformat())

    def test_changing_saved_plan_requires_comment(self):
        from api.services.gantt_milestones import normalize_milestone_payload

        saved = {"oa-finalized": {"plan": {"start": "2026-01-05", "end": "2026-01-09"}, "comments": []}}
        changed = {"oa-finalized": {"plan": {"start": "2026-01-05", "end": "2026-01-16"}, "comments": []}}
        with self.assertRaisesRegex(ValueError, "comment is required"):
            normalize_milestone_payload(changed, saved, self.cohorts)
        changed["oa-finalized"]["comments"] = [{"id": "x", "text": "Vendor delay"}]
        changed["oa-finalized"]["owner"] = {"email": "Owner@Example.com", "name": "Owner"}
        items = normalize_milestone_payload(changed, saved, self.cohorts)
        self.assertEqual(items["oa-finalized"]["owner"]["email"], "owner@example.com")
        with self.assertRaisesRegex(ValueError, "Unknown milestone"):
            normalize_milestone_payload({"resources-hr-joined::Ghost": {}}, {}, self.cohorts)
