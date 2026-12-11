from datetime import datetime
from types import SimpleNamespace
from unittest.mock import Mock, patch

from django.test import SimpleTestCase, TestCase
from django.utils import timezone
from rest_framework.test import APIRequestFactory

from api.models import MigrationIntakeSubmission, ScopeStatement, ScopeStatementLine
from api.views.project_gantt import (
    DEFAULT_LIFECYCLE_STAGE_BY_TASK_ID,
    TEMPLATE_TASKS,
    _normalize_tasks,
    _phase_tracker_states,
    _cohort_task_id,
    _serialize_plan,
    build_template_tasks,
    merge_gantt_tasks_with_template,
    project_gantt,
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

    def test_gantt_response_only_initializes_cohorts_after_resources_are_confirmed(self):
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
                return_value={"phase-resources": {"status": "secured"}},
            ),
            patch(
                "api.views.project_gantt._resource_cohort_names",
                return_value=["Wave 1"],
            ),
        ):
            response = _serialize_plan(plan, project)

        self.assertTrue(response["resources_ready"])
        self.assertEqual(response["cohort_names"], ["Wave 1"])
        self.assertEqual(len(response["tasks"]), 15 + 4)
        self.assertEqual(
            len([task for task in response["tasks"] if task.get("cohortTracked")]),
            4,
        )

    def test_gantt_cannot_be_saved_before_resources_are_confirmed_and_locked(self):
        project = SimpleNamespace(pk=5)
        request = APIRequestFactory().put(
            "/api/migration-dashboard/projects/5/gantt/",
            {"tasks": []},
            format="json",
        )
        with (
            patch("api.views.project_gantt._get_project", return_value=project),
            patch("api.views.project_gantt._phase_tracker_states", return_value={}),
        ):
            response = project_gantt(request, project.pk)

        self.assertEqual(response.status_code, 409)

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
            synchronize_gantt_cohort_rows(SimpleNamespace(pk=6), ["Wave 1"])

        self.assertEqual(plan.tasks, normalized_tasks)
        plan.save.assert_called_once_with(update_fields=["tasks", "updated_at"])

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

        with patch("api.views.project_gantt._phase_tracker_states", return_value={}):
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


class ProjectGanttPhaseStateTests(TestCase):
    def setUp(self):
        self.project = MigrationIntakeSubmission.objects.create(
            migration_request_id="GANTT-PHASE-TEST",
            requestor="owner@example.com",
            project_name="Gantt phase test",
            function_name="Order to cash",
            products=["Ocean"],
            region="EUR",
            fte_number="1",
        )

    def test_scope_statement_unlock_clears_live_actual(self):
        scope = ScopeStatement.objects.create(
            project=self.project,
            status="submitted",
            final_project_fte=1,
            submitted_at=timezone.now(),
        )
        for level, fte in (("JL1", 0), ("JL2", 1), ("JL3", 0), ("JL4", 0)):
            ScopeStatementLine.objects.create(
                statement=scope,
                job_level=level,
                final_fte=fte,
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
