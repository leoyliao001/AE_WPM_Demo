from datetime import date
from unittest.mock import patch

from django.test import TestCase
from django.utils import timezone

from api.models import (
    BaselineKpiRecord,
    LearningCapabilityRecord,
    MigrationIntakeSubmission,
    MigrationTeam,
    OpportunityAssessmentScope,
    ProjectGanttPlan,
    ProjectResources,
    ScopeStatement,
    ScopeStatementLine,
    ScopeStatementLineAllocation,
    StakeholderRegistration,
)
from api.services.lifecycle_stage import INITIATE_PHASES, project_lifecycle_status
from api.services.migration_dashboard import build_dashboard_summary, serialize_project_overview
from api.services.project_progress import project_progress, schedule_rag
from api.services.project_stage_health import health_status, project_stage_health


class LeadershipHealthTests(TestCase):
    url = "/api/migration-dashboard/health/"

    def test_requires_sign_in(self):
        self.assertEqual(self.client.get(self.url).status_code, 401)

    def test_returns_all_platform_projects_and_saved_stakeholder_roles(self):
        project = MigrationIntakeSubmission.objects.create(
            migration_request_id="HEALTH-VISIBLE",
            requestor="requestor@example.com",
            project_name="Migration One",
            program="  Shared Program  ",
            products=["Ocean", "Air"],
            region="APA",
            areas=["SEA", "NEA"],
            countries=["Singapore", "Malaysia"],
            fte_number="12",
            target_start_date="2027-01-01",
            target_end_date="2027-10-31",
        )
        MigrationIntakeSubmission.objects.create(
            migration_request_id="HEALTH-HIDDEN",
            requestor="someone-else@example.com",
            project_name="Hidden project",
            program="Hidden Program",
        )
        MigrationIntakeSubmission.objects.create(
            migration_request_id="HEALTH-LEGACY",
            requestor=project.requestor,
            project_name="Legacy Project",
            program=" ",
        )
        manager = MigrationTeam.objects.create(role="Manager", email="manager@example.com")
        focal = MigrationTeam.objects.create(role="Wpm_Focal", email="focal@example.com")
        StakeholderRegistration.objects.create(
            project=project,
            team_members=[
                {"id": "gpl", "email": "gpl@example.com", "fullName": "Project GPL"},
                {"id": "gsc1", "email": "gsc1@example.com", "fullName": "GSC Head One"},
                {"id": "gsc2", "email": "gsc2@example.com", "fullName": "GSC Lead Two"},
            ],
            assignments={
                "gpl": {"personIds": ["gpl"]},
                "gsc_leaders": {"personIds": ["gsc1", "gsc2"]},
                "gsc_head_1": {"personIds": ["gsc1"]},
                "wpm_focals": {"personIds": [f"migration-team-{focal.pk}"]},
                "migration_manager": {"personIds": [f"migration-team-{manager.pk}"]},
            },
        )

        response = self.client.get(self.url, HTTP_X_USER_EMAIL=project.requestor)
        self.assertEqual(response.status_code, 200)
        projects = {row["program"]: row for row in response.json()["projects"]}
        self.assertEqual(set(projects), {"Shared Program", "Hidden Program", "Legacy Project"})
        self.assertEqual(projects["Legacy Project"]["manager"], [])
        row = projects["Shared Program"]
        self.assertEqual((row["products"], row["region"], row["areas"]), (["Ocean", "Air"], "APA", ["SEA", "NEA"]))
        self.assertEqual(row["countries"], ["Singapore", "Malaysia"])
        self.assertEqual((row["fte"], row["targetStartDate"], row["targetEndDate"]), (12, "2027-01-01", "2027-10-31"))
        self.assertEqual(row["gpl"], [{"email": "gpl@example.com", "name": "Project GPL"}])
        self.assertEqual(row["gscHead1"], [{"email": "gsc1@example.com", "name": "GSC Head One"}])
        self.assertEqual(row["wpmFocal"][0]["email"], focal.email)
        self.assertEqual(row["manager"][0]["email"], manager.email)
        self.assertEqual(row["lifecycleStage"], "initiate")
        self.assertIs(row["lifecycleCompleted"], False)
        self.assertEqual(row["health"], "not_planned")
        self.assertEqual([stage["id"] for stage in row["stages"]],
                         ["initiate", "plan", "execute", "monitor_control", "close_realize_value"])

    def test_returns_country_fte_only_for_submitted_locked_scope_allocations(self):
        project = MigrationIntakeSubmission.objects.create(
            migration_request_id="HEALTH-COUNTRY-FTE",
            requestor="requestor@example.com",
            project_name="Country FTE",
            fte_number="12",
        )
        statement = ScopeStatement.objects.create(project=project, status="submitted")
        locked_line = ScopeStatementLine.objects.create(
            statement=statement, job_level="JL1", locked_at=timezone.now()
        )
        another_locked_line = ScopeStatementLine.objects.create(
            statement=statement, job_level="JL3", locked_at=timezone.now()
        )
        unlocked_line = ScopeStatementLine.objects.create(
            statement=statement, job_level="JL2"
        )
        ScopeStatementLineAllocation.objects.create(
            line=locked_line, gsc="GSC Singapore", country="Singapore", migratable_fte=2
        )
        ScopeStatementLineAllocation.objects.create(
            line=locked_line, gsc="GSC Malaysia", country="Malaysia", migratable_fte=3
        )
        ScopeStatementLineAllocation.objects.create(
            line=another_locked_line, gsc="GSC Singapore", country="Singapore", migratable_fte=4
        )
        ScopeStatementLineAllocation.objects.create(
            line=unlocked_line, gsc="GSC Singapore", country="Singapore", migratable_fte=8
        )
        draft = ScopeStatement.objects.create(
            project=MigrationIntakeSubmission.objects.create(
                migration_request_id="HEALTH-COUNTRY-DRAFT",
                requestor="requestor@example.com",
                project_name="Draft Country FTE",
            ),
            status="draft",
        )
        draft_line = ScopeStatementLine.objects.create(statement=draft, job_level="JL1")
        ScopeStatementLineAllocation.objects.create(
            line=draft_line, gsc="GSC Singapore", country="Singapore", migratable_fte=9
        )

        response = self.client.get(self.url, HTTP_X_USER_EMAIL="requestor@example.com")

        self.assertEqual(response.status_code, 200)
        projects = {row["id"]: row for row in response.json()["projects"]}
        self.assertEqual(projects[project.pk]["countryFte"], {"Singapore": 6, "Malaysia": 3})
        self.assertEqual(projects[draft.project_id]["countryFte"], {})


class StageHealthTests(TestCase):
    def test_threshold_boundaries(self):
        today = date(2026, 12, 26)
        self.assertEqual(health_status("2027-01-02", False, today), "at_risk")
        self.assertEqual(health_status("2027-01-03", False, today), "on_track")
        self.assertEqual(health_status("2026-12-26", False, today), "at_risk")
        self.assertEqual(health_status("2026-12-25", False, today), "delayed")
        self.assertEqual(health_status("2026-12-25", True, today), "completed")
        self.assertEqual(health_status(None, False, today), "not_planned")

    def test_stage_uses_collapsed_planned_end_and_lists_item_issues(self):
        project = MigrationIntakeSubmission.objects.create(migration_request_id="HEALTH-STAGE", project_name="Stage")
        plan = lambda start, end: {"plan": {"start": start, "end": end}}
        ProjectGanttPlan.objects.create(project=project, milestones={"version": 1, "items": {
            "resources-hr-joined::C1": plan("2026-12-01", "2026-12-31"),
            "access-enablement-completed": plan("2026-12-01", "2026-12-10"),
            "kt-gsc-training-scores::C1": plan("2026-12-14", "2026-12-31"),
            "kt-gsc-training-scores::C2": plan("2027-01-04", "2027-02-28"),
            "kt-gsc-training-scores::C3": plan("2026-12-01", "2026-12-25"),
            "kt-area-training-scores::C2": plan("2026-12-01", "2026-12-20"),
        }})
        completed_late = {"complete": True, "completedAt": "2026-12-23T09:00:00+08:00"}
        with patch("api.views.project_gantt._gantt_cohort_configuration", return_value=("cohorts", ["C1", "C2", "C3"])), \
                patch("api.services.gantt_derived.derived_states", return_value={"kt-area-training-scores::C2": completed_late}):
            stages = {s["id"]: s for s in project_stage_health(project, date(2026, 12, 26))}

        self.assertEqual(stages["initiate"]["health"], "not_planned")
        self.assertEqual((stages["plan"]["plannedEnd"], stages["plan"]["health"]), ("2026-12-31", "at_risk"))
        execute = stages["execute"]
        # One overdue milestone does not make the stage late while the collapsed end is still ahead.
        self.assertEqual((execute["plannedStart"], execute["plannedEnd"], execute["health"]),
                         ("2026-12-01", "2027-02-28", "on_track"))
        self.assertEqual(execute["actualEnd"], "2026-12-23")
        issues = [item for item in execute["items"] if item["health"] in ("at_risk", "delayed")]
        self.assertEqual(
            [(i["artefactId"], i["milestoneId"], i["cohort"], i["health"], i["daysUntilPlannedEnd"])
             for i in issues],
            [("access-enablement", "access-enablement-completed", "", "delayed", -16),
             ("knowledge-transfer", "kt-gsc-training-scores", "C1", "at_risk", 5),
             ("knowledge-transfer", "kt-gsc-training-scores", "C3", "delayed", -1)],
        )
        issue = issues[1]
        self.assertEqual((issue["plannedStart"], issue["plannedEnd"], issue["actualEnd"]),
                         ("2026-12-14", "2026-12-31", None))
        completed = next(i for i in execute["items"] if i["milestoneId"] == "kt-area-training-scores" and i["cohort"] == "C2")
        self.assertEqual((completed["health"], completed["plannedEnd"], completed["actualEnd"]),
                         ("completed", "2026-12-20", "2026-12-23"))
        on_track = next(i for i in execute["items"] if i["milestoneId"] == "kt-gsc-training-scores" and i["cohort"] == "C2")
        self.assertEqual(on_track["health"], "on_track")


class ProjectProgressTests(TestCase):
    def setUp(self):
        self.project = MigrationIntakeSubmission.objects.create(
            migration_request_id="PROGRESS-1", requestor="requestor@example.com", project_name="Progress",
        )

    def test_new_project_has_no_secured_artefacts_and_is_not_planned(self):
        response = self.client.get(f"/api/migration-dashboard/projects/{self.project.id}/progress/")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual([(s["title"], s["total"]) for s in data["stages"]], [
            ("Initiate", 11), ("Plan", 4), ("Execute", 3), ("Monitor & Control", 3), ("Close & Realise Value", 4),
        ])
        self.assertEqual((data["secured"], data["total"], data["pct"]), (0, 25, 0))
        self.assertEqual((data["phase"], data["rag"]), ("Initiate", "not_planned"))

        portfolio = self.client.get("/api/migration-dashboard/projects/?portfolio=1", HTTP_X_USER_EMAIL="requestor@example.com")
        row = next(row for row in portfolio.data["rows"] if row["id"] == self.project.id)
        self.assertEqual((row["progress"]["pct"], row["progress"]["rag"]), (0, "not_planned"))

    def test_progress_uses_phase_tracker_and_stage_health(self):
        ProjectGanttPlan.objects.create(project=self.project, milestones={"version": 1, "items": {
            "scope-finalized": {"plan": {"start": "2026-12-01", "end": "2026-12-10"}},
            "access-enablement-completed": {"plan": {"start": "2027-01-01", "end": "2027-02-10"}},
        }})
        states = {
            "phase-stakeholder-registration": {"status": "secured"},
            "phase-resources": {"status": "secured"},
            "phase-knowledge-transfer": {"status": "in_progress"},
            "phase-business-case": {"status": "in_progress", "needsReview": True},
        }
        with patch("api.views.project_gantt._phase_tracker_states", return_value=states), \
                patch("api.views.project_gantt._gantt_cohort_configuration", return_value=("project", [])):
            data = project_progress(self.project, date(2026, 12, 26))

        items = {(stage["id"], item["source"]): item for stage in data["stages"] for item in stage["items"]}
        self.assertEqual(items[("initiating", "stakeholders")]["status"], "secured")
        self.assertTrue(items[("initiating", "business_case")]["needsReview"])
        # Resources is secured in both Initiate and Plan, so it counts twice.
        self.assertEqual(data["secured"], 4)
        self.assertEqual(data["pct"], 16)
        self.assertEqual(items[("planning", "knowledge-transfer")]["status"], "in_progress")
        self.assertEqual(items[("closing", "resources")]["status"], "secured")
        self.assertEqual(items[("executing", "gantt")]["status"], "in_progress")
        # Current stage is Initiate and its collapsed Planned End has passed.
        self.assertEqual((data["phase"], data["rag"]), ("Initiate", "off_track"))

    def test_closing_resources_uses_its_own_gantt_stage_milestone_status(self):
        states = {"phase-resources": {"status": "in_progress"}}
        tree = {
            "stages": [
                {
                    "id": gantt_stage,
                    "artefacts": (
                        [{"id": "resources", "status": "completed", "milestones": []}]
                        if gantt_stage == "close_realize_value" else []
                    ),
                    "plan": None,
                    "actual": None,
                    "status": "not_started",
                }
                for gantt_stage in ("initiate", "plan", "execute", "monitor_control", "close_realize_value")
            ]
        }
        with patch("api.services.project_progress.project_gantt_context", return_value=(states, "cohorts", tree)), \
                patch("api.services.project_progress.project_lifecycle_status",
                      return_value={"lifecycleStage": "initiate", "lifecycleCompleted": False}), \
                patch("api.services.project_progress.project_stage_health", return_value=[]):
            data = project_progress(self.project, date(2026, 12, 26))

        closing = next(stage for stage in data["stages"] if stage["id"] == "closing")
        resources = next(item for item in closing["items"] if item["source"] == "resources")
        self.assertEqual((resources["status"], resources["ganttStatus"]), ("in_progress", "completed"))

    def test_schedule_rag_uses_current_stage_like_health(self):
        stages = [{"id": "initiate", "health": "on_track"}, {"id": "plan", "health": "delayed"},
                  {"id": "execute", "health": "not_planned"}, {"id": "monitor_control", "health": "completed"}]
        rag = lambda stage, completed=False: schedule_rag(
            stages, {"lifecycleStage": stage, "lifecycleCompleted": completed})
        self.assertEqual(rag("initiate"), "on_track")
        self.assertEqual(rag("plan"), "off_track")
        self.assertEqual(rag("execute"), "not_planned")
        self.assertEqual(rag("monitor_control"), "on_track")
        self.assertEqual(rag("close_realize_value"), "not_planned")
        self.assertEqual(rag("plan", completed=True), "on_track")


class LifecycleStageTests(TestCase):
    def setUp(self):
        self.project = MigrationIntakeSubmission.objects.create(
            migration_request_id="STAGE-1", requestor="requestor@example.com", project_name="Stage", program="Stage",
        )
        self.source = {
            "ready": True, "population": 2, "version": "v1", "scopeRevision": 0, "status": "submitted",
            "reviewRequired": False, "migratableFteByLevel": {},
        }
        self.rows = [
            {"hiringType": "External", "hiringStatus": "Onboarded", "requisitionId": "R1", "cohort": "Cohort A"},
            {"hiringType": "Internal", "hiringStatus": "", "requisitionId": "", "cohort": "Cohort A"},
        ]
        ProjectResources.objects.create(project=self.project, rows=self.rows, status="confirmed", source_version="v1")
        # People Consultation and Access & Enablement are intentionally left incomplete.
        self.states = {phase: {"status": "secured"} for phase in INITIATE_PHASES}

    def lifecycle(self, learning_stages=(100, 100, 100, 0, 0)):
        with patch("api.views.project_gantt._phase_tracker_states", return_value=self.states), \
                patch("api.services.lifecycle_stage.scope_source", return_value=self.source), \
                patch("api.services.lifecycle_stage.learning_progress_summary",
                      return_value={"stages": list(learning_stages)}):
            return project_lifecycle_status(self.project)

    def stage(self, *args, **kwargs):
        return self.lifecycle(*args, **kwargs)["lifecycleStage"]

    def complete_plan(self):
        ProjectGanttPlan.objects.create(project=self.project, tasks=[])
        LearningCapabilityRecord.objects.create(project=self.project, state={})
        BaselineKpiRecord.objects.create(project=self.project, state={"cohorts": {"Cohort A": {"setupSubmitted": True}}})

    def test_initiate_requires_core_items_and_submitted_resources(self):
        self.assertEqual(self.stage(), "plan")
        self.states["phase-approvals"] = {"status": "in_progress"}
        self.assertEqual(self.stage(), "initiate")
        self.states["phase-approvals"] = {"status": "secured"}
        ProjectResources.objects.filter(project=self.project).update(source_version="old")
        self.assertEqual(self.stage(), "initiate")

    def test_execute_requires_access_and_all_training_scores_with_evidence(self):
        self.complete_plan()
        learning = LearningCapabilityRecord.objects.get(project=self.project)
        rows = [{"name": "A", "apmm": "1", "kt": 90, "foundation": 85}]
        learning.state = {"plans": {"Cohort A": {"fdays": 2}}, "scores": {"Cohort A": rows}}
        learning.evidence = "evidence.pdf"
        learning.save()
        self.states["phase-access-enablement"] = {"status": "secured"}
        self.assertEqual(self.stage(), "execute")
        rows.append({"name": "B", "apmm": "2", "kt": 0, "foundation": ""})
        learning.save()
        self.assertEqual(self.stage(), "execute")
        rows[1]["foundation"] = 75
        learning.save()
        self.assertEqual(self.stage(), "monitor_control")
        self.assertEqual(self.stage((100, 90, 100, 100, 100)), "plan")
        self.states["phase-access-enablement"]["status"] = "in_progress"
        self.assertEqual(self.stage(), "execute")
        self.states["phase-access-enablement"]["status"] = "secured"
        learning.evidence = ""
        learning.save()
        self.assertEqual(self.stage(), "execute")

    def complete_monitor(self):
        self.complete_plan()
        self.states["phase-access-enablement"] = {"status": "secured"}
        self.states["phase-safety-resilience"] = {"status": "in_progress"}
        self.rows[1]["cohort"] = "Cohort B"
        ProjectResources.objects.filter(project=self.project).update(rows=self.rows)
        LearningCapabilityRecord.objects.filter(project=self.project).update(
            evidence="scores.pdf",
            state={
                "plans": {"Cohort A": {"fdays": 0}, "Cohort B": {"fdays": 0}},
                "scores": {
                    "Cohort A": [{"name": "A", "apmm": "1", "kt": 88}],
                    "Cohort B": [{"name": "B", "apmm": "2", "kt": 90}],
                },
            },
        )
        baseline = BaselineKpiRecord.objects.get(project=self.project)
        extended = [90] * 9
        baseline.state = {"cohorts": {
            "Cohort A": {"setupSubmitted": True, "weeks": 4, "kpis": [{"weeklyValues": [0, 1, 2, 3]}]},
            "Cohort B": {"setupSubmitted": True, "weeks": 9, "kpis": [
                {"weeklyValues": [80] * 9}, {"weeklyValues": extended},
            ]},
        }}
        baseline.save()
        self.states["phase-safety-resilience"]["status"] = "secured"
        return baseline

    def test_close_requires_both_items_and_stays_in_phase_five(self):
        self.complete_monitor()
        for lesson, agreement, completed in [
            ("not_started", "not_started", False),
            ("secured", "in_progress", False),
            ("not_started", "secured", False),
            ("secured", "secured", True),
        ]:
            with self.subTest(lesson=lesson, agreement=agreement):
                self.states["phase-lessons-learnt"] = {"status": lesson}
                self.states["phase-decisions-agreements"] = {"status": agreement}
                self.assertEqual(self.lifecycle(), {
                    "lifecycleStage": "close_realize_value", "lifecycleCompleted": completed,
                })
        self.states["phase-safety-resilience"]["status"] = "in_progress"
        self.assertEqual(self.lifecycle(), {"lifecycleStage": "monitor_control", "lifecycleCompleted": False})

    def test_monitor_requires_safety_and_every_week_of_each_kpi(self):
        baseline = self.complete_monitor()
        extended = baseline.state["cohorts"]["Cohort B"]["kpis"][1]["weeklyValues"]
        self.assertEqual(self.stage(), "close_realize_value")
        extended.pop()
        baseline.save()
        self.assertEqual(self.stage(), "monitor_control")
        extended.append(None)
        baseline.save()
        self.assertEqual(self.stage(), "monitor_control")

    def test_training_scores_apply_foundation_exemption_per_cohort(self):
        from api.services.learning_capability import training_scores_complete

        state = {
            "plans": {"A": {"fdays": 1}, "B": {"fdays": 0}},
            "scores": {
                "A": [{"name": "A", "apmm": "1", "kt": 85, "foundation": 90}],
                "B": [{"name": "B", "apmm": "2", "kt": 80}],
            },
        }
        self.assertTrue(training_scores_complete(state, {"A": 1, "B": 1}))
        for field in ("name", "apmm", "kt"):
            with self.subTest(field=field), patch.dict(state["scores"]["B"][0], {field: " "}):
                self.assertFalse(training_scores_complete(state, {"A": 1, "B": 1}))

    def test_plan_completes_with_hr_taa_kt_and_kpi_definitions(self):
        self.complete_plan()
        self.assertEqual(self.stage(), "execute")
        self.assertEqual(self.stage(learning_stages=(100, 100, 90, 0, 0)), "plan")
        self.rows[0]["hiringStatus"] = "Offer"
        ProjectResources.objects.filter(project=self.project).update(rows=self.rows)
        self.assertEqual(self.stage(), "plan")


class MigrationPortfolioOverviewTests(TestCase):
    def test_dashboard_summary_handles_project_with_resource_record(self):
        project = MigrationIntakeSubmission.objects.create(
            migration_request_id="PORTFOLIO-RESOURCE-TEST",
            requestor="requestor@example.com",
            project_name="Resource tracking project",
            migration_type="1:1 Transfer",
            migration_type_value="1:1-transfer",
            region="APA",
            function_name="Operations",
            proposed_scope="Resource API test",
            fte_number="12",
        )
        ProjectResources.objects.create(project=project, rows=[], status="draft")

        summary = build_dashboard_summary([project])

        self.assertEqual(summary["totalProjects"], 1)
        self.assertIn("tg_summary", summary)

    def test_overview_exposes_intake_dates_without_unused_owner(self):
        project = MigrationIntakeSubmission.objects.create(
            migration_request_id="PORTFOLIO-TEST",
            requested_date="20 Nov 2026",
            requestor="requestor@example.com",
            project_name="Portfolio project",
            migration_type="1:1 Transfer",
            migration_type_value="1:1-transfer",
            region="APA",
            areas=["SEA"],
            function_name="Operations",
            proposed_scope="Portfolio API test",
            fte_number="12",
            target_start_date="2026-12-01",
            target_end_date="2027-02-01",
        )

        result = serialize_project_overview(project)

        self.assertNotIn("owner", result)
        self.assertEqual(result["targetStartDate"], "2026-12-01")
        self.assertEqual(result["targetEndDate"], "2027-02-01")

    def test_dashboard_gate_summary_uses_live_phase_state(self):
        project = MigrationIntakeSubmission.objects.create(
            migration_request_id="PORTFOLIO-GANTT-TEST",
            requestor="requestor@example.com",
            project_name="Phase tracking project",
            migration_type="1:1 Transfer",
            migration_type_value="1:1-transfer",
            region="APA",
            function_name="Operations",
            proposed_scope="Gantt tracking",
            fte_number="12",
        )
        scope = OpportunityAssessmentScope.objects.create(
            project=project,
            state={},
            locked_at=timezone.now(),
        )
        ProjectGanttPlan.objects.create(
            project=project,
            tasks=[
                {
                    "id": "phase-opportunity-assessment",
                    "name": "Opportunity Assessment",
                    "lifecycleStage": "initiate",
                    "plan": {"startWeek": 1, "endWeek": 2},
                }
            ],
        )

        summary = build_dashboard_summary([project])["tg_summary"][0]
        self.assertEqual(summary["On Time"]["count"], 1)

        scope.locked_at = None
        scope.save(update_fields=["locked_at"])
        summary = build_dashboard_summary([project])["tg_summary"][0]
        self.assertEqual(summary["Update Pending"]["count"], 1)


class PortfolioAssignmentsTests(TestCase):
    def setUp(self):
        self.focal = MigrationTeam.objects.create(role="Wpm_Focal", email="focal@example.com")
        self.manager = MigrationTeam.objects.create(role="Manager", email="manager@example.com")
        self.project = MigrationIntakeSubmission.objects.create(
            migration_request_id="PORTFOLIO-ASSIGNMENT",
            requestor="requestor@example.com",
            project_name="Assigned project",
            fte_number="8",
        )
        self.registration = StakeholderRegistration.objects.create(
            project=self.project,
            team_members=[{"id": "focal", "fullName": "Focal", "email": self.focal.email}],
            assignments={
                "wpm_focals": {"personIds": ["focal"]},
                "migration_manager": {"personIds": [], "lockedAt": "2026-01-01", "lockedBy": "focal@example.com"},
            },
            page_locked_at=timezone.now(),
        )
        self.url = f"/api/migration-dashboard/projects/{self.project.id}/stakeholder-registration/portfolio-managers/"

    def test_portfolio_uses_saved_assignments_and_personal_scope(self):
        other = MigrationIntakeSubmission.objects.create(
            migration_request_id="PORTFOLIO-UNASSIGNED", requestor="other@example.com",
            project_name="Unassigned project", fte_number="3",
        )
        response = self.client.get("/api/migration-dashboard/projects/?portfolio=1", HTTP_X_USER_EMAIL=self.focal.email)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["isWpmFocal"])
        rows = {row["id"]: row for row in response.data["rows"]}
        self.assertTrue(rows[self.project.id]["isMine"])
        self.assertTrue(rows[self.project.id]["canEditManagers"])
        self.assertTrue(rows[other.id]["isMine"])
        self.assertTrue(rows[other.id]["canEditManagers"])
        self.assertEqual(
            rows[other.id]["migrationManagers"],
            [{"email": self.manager.email, "name": self.manager.email}],
        )
        self.assertEqual(rows[self.project.id]["migrationManagers"], [])
        requestor_view = self.client.get("/api/migration-dashboard/projects/?portfolio=1", HTTP_X_USER_EMAIL="requestor@example.com")
        requestor_row = next(row for row in requestor_view.data["rows"] if row["id"] == self.project.id)
        self.assertTrue(requestor_row["isMine"])
        self.assertFalse(requestor_row["canEditManagers"])
        requestor_mine = self.client.get(
            "/api/migration-dashboard/projects/?portfolio=1&portfolioScope=mine",
            HTTP_X_USER_EMAIL="requestor@example.com",
        )
        self.assertEqual([row["id"] for row in requestor_mine.data["rows"]], [self.project.id])
        requestor_all = self.client.get(
            "/api/migration-dashboard/projects/?portfolio=1&portfolioScope=all",
            HTTP_X_USER_EMAIL="requestor@example.com",
        )
        self.assertEqual({row["id"] for row in requestor_all.data["rows"]}, {self.project.id, other.id})

    def test_unsaved_project_defaults_are_visible_and_focal_edits_create_registration(self):
        project = MigrationIntakeSubmission.objects.create(
            migration_request_id="PORTFOLIO-UNSAVED-EDIT",
            requestor="other-requestor@example.com",
            project_name="Unsaved assignment project",
            fte_number="4",
        )
        url = f"/api/migration-dashboard/projects/{project.id}/stakeholder-registration/portfolio-managers/"
        before = self.client.get(
            "/api/migration-dashboard/projects/?portfolio=1",
            HTTP_X_USER_EMAIL=self.focal.email,
        )
        row = next(item for item in before.data["rows"] if item["id"] == project.id)
        self.assertEqual(row["migrationManagers"][0]["email"], self.manager.email)
        self.assertTrue(row["canEditManagers"])
        self.assertEqual(row["stakeholderRevision"], 0)

        updated = self.client.post(
            url,
            {"managerEmails": [self.manager.email], "revision": 0},
            content_type="application/json",
            HTTP_X_USER_EMAIL=self.focal.email,
        )
        self.assertEqual(updated.status_code, 200)
        registration = StakeholderRegistration.objects.get(project=project)
        self.assertIn(f"migration-team-{self.manager.id}", registration.assignments["migration_manager"]["personIds"])
        self.assertIn(f"migration-team-{self.focal.id}", registration.assignments["wpm_focals"]["personIds"])
        self.assertEqual(registration.audit_log[-1]["action"], "portfolio_manager_update")
        stakeholder_view = self.client.get(
            f"/api/migration-dashboard/projects/{project.id}/stakeholder-registration/",
            HTTP_X_USER_EMAIL=self.focal.email,
        )
        self.assertTrue(stakeholder_view.data["saved"])
        self.assertIn(
            f"migration-team-{self.manager.id}",
            stakeholder_view.data["assignments"]["migration_manager"]["personIds"],
        )

    def test_invalid_manager_does_not_create_unsaved_registration(self):
        project = MigrationIntakeSubmission.objects.create(
            migration_request_id="PORTFOLIO-INVALID-UNSAVED",
            requestor="other-requestor@example.com",
            project_name="Invalid assignment project",
        )
        response = self.client.post(
            f"/api/migration-dashboard/projects/{project.id}/stakeholder-registration/portfolio-managers/",
            {"managerEmails": ["unknown@example.com"], "revision": 0},
            content_type="application/json",
            HTTP_X_USER_EMAIL=self.focal.email,
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(StakeholderRegistration.objects.filter(project=project).exists())

    def test_not_applicable_manager_is_not_counted_as_assigned(self):
        self.registration.team_members.append({"id": "manager", "fullName": "Manager", "email": self.manager.email})
        self.registration.assignments["migration_manager"].update({"personIds": ["manager"], "notApplicable": True})
        self.registration.save()
        response = self.client.get("/api/migration-dashboard/projects/?portfolio=1", HTTP_X_USER_EMAIL=self.manager.email)
        row = next(item for item in response.data["rows"] if item["id"] == self.project.id)
        self.assertEqual(row["migrationManagers"], [])
        self.assertFalse(row["isMine"])

    def test_manager_assignment_resolves_from_migration_team_when_not_in_project_members(self):
        self.registration.assignments["migration_manager"]["personIds"] = [f"migration-team-{self.manager.id}"]
        self.registration.save()
        response = self.client.get(
            "/api/migration-dashboard/projects/?portfolio=1",
            HTTP_X_USER_EMAIL=self.manager.email,
        )
        self.assertEqual(response.status_code, 200)
        row = next(item for item in response.data["rows"] if item["id"] == self.project.id)
        self.assertEqual(
            row["migrationManagers"],
            [{"email": self.manager.email, "name": self.manager.email}],
        )
        self.assertTrue(row["isMine"])

        updated = self.client.post(
            self.url,
            {"managerEmails": [], "revision": self.registration.revision},
            content_type="application/json",
            HTTP_X_USER_EMAIL=self.focal.email,
        )
        self.assertEqual(updated.status_code, 200)
        self.registration.refresh_from_db()
        self.assertIn(self.manager.email, self.registration.audit_log[-1]["details"])
        self.assertNotIn("changed from unassigned", self.registration.audit_log[-1]["details"])

    def test_focal_updates_locked_assignment_and_conflicts_are_detected(self):
        response = self.client.post(
            self.url, {"managerEmails": [self.manager.email], "revision": 0},
            content_type="application/json", HTTP_X_USER_EMAIL=self.focal.email,
        )
        self.assertEqual(response.status_code, 200)
        self.registration.refresh_from_db()
        self.assertEqual(self.registration.assignments["migration_manager"]["lockedAt"], "2026-01-01")
        self.assertIsNotNone(self.registration.page_locked_at)
        self.assertEqual(self.registration.revision, 1)
        self.assertEqual(self.registration.audit_log[-1]["action"], "portfolio_manager_update")
        response = self.client.get("/api/migration-dashboard/projects/?portfolio=1", HTTP_X_USER_EMAIL=self.manager.email)
        row = next(item for item in response.data["rows"] if item["id"] == self.project.id)
        self.assertTrue(row["isMine"])
        self.assertEqual(row["migrationManagers"][0]["email"], self.manager.email)
        stale = self.client.post(
            self.url, {"managerEmails": [], "revision": 0},
            content_type="application/json", HTTP_X_USER_EMAIL=self.focal.email,
        )
        self.assertEqual(stale.status_code, 409)
        stale_registration = self.client.post(
            f"/api/migration-dashboard/projects/{self.project.id}/stakeholder-registration/save/",
            {"action": "unlock_page", "revision": 0},
            content_type="application/json", HTTP_X_USER_EMAIL=self.manager.email,
        )
        self.assertEqual(stale_registration.status_code, 409)

    def test_only_assigned_focal_can_change_manager_and_options_are_validated(self):
        payload = {"managerEmails": [self.manager.email], "revision": 0}
        denied = self.client.post(self.url, payload, content_type="application/json", HTTP_X_USER_EMAIL="other@example.com")
        self.assertEqual(denied.status_code, 403)
        invalid = self.client.post(
            self.url, {"managerEmails": ["outsider@example.com"], "revision": 0},
            content_type="application/json", HTTP_X_USER_EMAIL=self.focal.email,
        )
        self.assertEqual(invalid.status_code, 400)
        self.registration.refresh_from_db()
        self.assertEqual(self.registration.revision, 0)
