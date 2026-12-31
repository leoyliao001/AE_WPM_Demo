from unittest.mock import Mock, patch

from django.test import SimpleTestCase, TestCase

from api.services import llm_service


def _ok_response(payload):
    response = Mock(ok=True)
    response.json.return_value = payload
    return response


class LlmProviderTests(SimpleTestCase):
    def test_dify_provider_sends_system_as_instructions_and_history_in_query(self):
        env = {
            "LLM_PROVIDER": "dify",
            "PULSE_DIFY_API_URL": "https://dify.example/v1/",
            "PULSE_DIFY_API_KEY": "app-test",
            "LLM_SSL_VERIFY": "false",
        }
        messages = [
            {"role": "system", "content": "Rules"},
            {"role": "system", "content": "Records"},
            {"role": "user", "content": "First question"},
            {"role": "assistant", "content": "First answer"},
            {"role": "user", "content": "Follow-up"},
        ]
        with patch.object(llm_service, "_load_env", return_value=env), patch.object(
            llm_service.requests, "post", return_value=_ok_response({"answer": "Done"})
        ) as post:
            self.assertEqual(llm_service.chat_completion(messages, json_mode=True), "Done")

        self.assertEqual(post.call_args.args[0], "https://dify.example/v1/chat-messages")
        payload = post.call_args.kwargs["json"]
        self.assertEqual(
            payload["inputs"]["instructions"],
            "Rules\n\nRecords\n\n" + llm_service._JSON_ONLY_INSTRUCTION,
        )
        self.assertEqual(
            payload["query"],
            "Conversation so far:\nUser: First question\n\nAssistant: First answer"
            "\n\nCurrent user message:\nFollow-up",
        )
        self.assertNotIn("conversation_id", payload)
        self.assertEqual(post.call_args.kwargs["headers"]["Authorization"], "Bearer app-test")

    def test_unset_provider_keeps_legacy_openai_endpoint(self):
        env = {
            "LLM_API_URL": "https://legacy.example",
            "LLM_API_KEY": "legacy-key",
            "LLM_MODEL_NAME": "legacy-model",
            "LLM_SSL_VERIFY": "false",
        }
        reply = {"choices": [{"message": {"content": "Legacy"}}]}
        with patch.object(llm_service, "_load_env", return_value=env), patch.object(
            llm_service.requests, "post", return_value=_ok_response(reply)
        ) as post:
            self.assertEqual(llm_service.chat_completion([{"role": "user", "content": "Hi"}]), "Legacy")

        self.assertEqual(post.call_args.args[0], "https://legacy.example/chat/completions")
        self.assertEqual(post.call_args.kwargs["json"]["model"], "legacy-model")

    def test_dify_provider_requires_key(self):
        env = {"LLM_PROVIDER": "dify", "PULSE_DIFY_API_URL": "https://dify.example/v1"}
        with patch.object(llm_service, "_load_env", return_value=env), patch.object(
            llm_service.requests, "post"
        ) as post:
            with self.assertRaisesMessage(ValueError, "PULSE_DIFY_API_KEY"):
                llm_service.chat_completion([{"role": "user", "content": "Hi"}])
        post.assert_not_called()

    def test_disabled_provider_skips_data_and_external_calls(self):
        from api.services import chatbot_service

        with patch.object(llm_service, "_load_env", return_value={"LLM_PROVIDER": "disabled"}), patch.object(
            llm_service.requests, "post"
        ) as post, patch.object(chatbot_service, "fetch_data") as fetch:
            self.assertEqual(
                chatbot_service.answer_question("How many projects?", []),
                chatbot_service._MSG_PAUSED,
            )
            with self.assertRaises(llm_service.LlmDisabledError):
                llm_service.chat_completion([{"role": "user", "content": "Hi"}])
        post.assert_not_called()
        fetch.assert_not_called()


class ChatbotProjectScopeTests(TestCase):
    def setUp(self):
        from api.models import ApprovalWorkflow, MigrationIntakeSubmission, ProjectAttributesAccess

        def project(request_id, requestor):
            MigrationIntakeSubmission.objects.create(
                migration_request_id=request_id, requested_date="2026-12-01", requestor=requestor,
                project_name=f"Project {request_id}", migration_type="1:1 Transfer",
                migration_type_value="1:1-transfer", region="APA", function_name="CX",
                products=["General Ocean"], proposed_scope="Scope", fte_number="1",
            )
            ApprovalWorkflow.objects.create(migration_request_id=request_id)

        project("CHAT-MINE", "owner@example.com")
        project("CHAT-OTHER", "someone@example.com")
        ProjectAttributesAccess.objects.create(
            email="owner@example.com",
            migration_intake=True,
            approval_workflow=True,
            project_gantt=True,
            scope_statement=True,
            fpo_mapping=True,
        )
        ProjectAttributesAccess.objects.create(email="admin@example.com", is_super_admin=True)

    def _ids(self, data, key):
        return sorted(row["migration_request_id"] for row in data[key])

    def test_regular_user_only_receives_own_project_records(self):
        from api.services import chatbot_service

        allowed = chatbot_service.visible_request_ids("OWNER@example.com")
        data = chatbot_service.fetch_data(
            chatbot_service._FALLBACK_SPEC, allowed, email="owner@example.com"
        )
        self.assertEqual(self._ids(data, "migration_intake"), ["CHAT-MINE"])
        self.assertEqual(self._ids(data, "approval_workflow"), ["CHAT-MINE"])

        # An explicit filter for someone else's project must not widen the scope.
        spec = {**chatbot_service._FALLBACK_SPEC, "shared_filters": {"migration_request_id": "CHAT-OTHER"}}
        self.assertEqual(
            chatbot_service.fetch_data(spec, allowed, email="owner@example.com")["migration_intake"],
            [],
        )

        stranger = chatbot_service.visible_request_ids("stranger@example.com")
        self.assertEqual(
            chatbot_service.fetch_data(
                chatbot_service._FALLBACK_SPEC, stranger, email="stranger@example.com"
            )["migration_intake"],
            [],
        )

    def test_super_admin_sees_all_and_unknown_llm_lookups_are_ignored(self):
        from api.services import chatbot_service

        self.assertIsNone(chatbot_service.visible_request_ids("admin@example.com"))
        spec = {**chatbot_service._FALLBACK_SPEC, "intake_filters": {"requestor__startswith": "zzz", "id__gt": 0}}
        data = chatbot_service.fetch_data(spec, None, email="admin@example.com")
        self.assertEqual(self._ids(data, "migration_intake"), ["CHAT-MINE", "CHAT-OTHER"])

    def test_api_schema_catalog_is_complete_without_system_models(self):
        from django.apps import apps
        from api.services import chatbot_service

        catalog = chatbot_service._schema_catalog()
        model_names = {model.__name__ for model in apps.get_app_config("api").get_models()}
        self.assertEqual(len(model_names), 47)
        self.assertEqual(catalog.count("\n- ") + 1, len(model_names))
        self.assertIn("MigrationIntakeSubmission", catalog)
        self.assertIn("ProjectAttributesAccess", catalog)
        self.assertNotIn("django.contrib.auth", catalog)
        self.assertNotIn("django_session", catalog)
        self.assertNotIn("token_hash:", catalog)
        self.assertNotIn("task_description:", catalog)
        self.assertNotIn("requestor:", catalog)
        self.assertEqual(catalog.count("query-enabled"), len(chatbot_service._QUERY_REGISTRY))
        self.assertEqual(len(chatbot_service._QUERY_REGISTRY), 25)

    def test_schema_only_security_models_are_never_queried(self):
        from api.services import chatbot_service

        data = chatbot_service.fetch_data(
            {"tables": ["ProjectAttributesAccess", "MigrationIntakeAttachment", "not_a_model"]},
            email="admin@example.com",
        )
        self.assertEqual(data["metadata_only"], [
            "ProjectAttributesAccess", "MigrationIntakeAttachment", "not_a_model"
        ])
        self.assertEqual(data["restricted"], [])
        self.assertTrue(all(not data[key] for key in (
            "migration_intake", "opportunity_assessment", "approval_workflow", "project_gantt_plan"
        )))

    def test_reads_require_table_grant_and_project_scope_and_omit_sensitive_fields(self):
        from api.models import OpportunityAssessment
        from api.services import chatbot_service

        OpportunityAssessment.objects.create(
            migration_request_id="CHAT-MINE", product="Ocean", owner="private@example.com",
            task_name="Invoice review", task_description="private narrative",
            business_criticality="High", volume_monthly="10",
        )
        data = chatbot_service.fetch_data(
            {"tables": ["opportunity_assessment"]}, email="owner@example.com"
        )
        self.assertEqual(len(data["opportunity_assessment"]), 1)
        row = data["opportunity_assessment"][0]
        self.assertEqual(row["migration_request_id"], "CHAT-MINE")
        self.assertNotIn("owner", row)
        self.assertNotIn("task_description", row)

        denied = chatbot_service.fetch_data(
            {"tables": ["approval_workflow"]}, email="stranger@example.com"
        )
        self.assertEqual(denied["approval_workflow"], [])
        self.assertEqual(denied["restricted"], ["ApprovalWorkflow"])

    def test_project_visibility_alone_does_not_bypass_table_grant(self):
        from api.models import MigrationIntakeSubmission
        from api.services import chatbot_service

        MigrationIntakeSubmission.objects.create(
            migration_request_id="CHAT-NO-GRANT", requested_date="2026-12-01",
            requestor="project-only@example.com", project_name="Private",
            migration_type="1:1 Transfer", migration_type_value="1:1-transfer",
            region="APA", function_name="CX", products=[], proposed_scope="",
            fte_number="1",
        )
        self.assertEqual(
            chatbot_service.visible_request_ids("project-only@example.com"),
            {"CHAT-NO-GRANT"},
        )
        data = chatbot_service.fetch_data(
            {"tables": ["migration_intake_submission"]},
            email="project-only@example.com",
        )
        self.assertEqual(data["migration_intake"], [])
        self.assertEqual(data["restricted"], ["MigrationIntakeSubmission"])

    def test_gantt_json_is_reduced_to_safe_schedule_fields(self):
        from django.utils import timezone
        from api.models import MigrationIntakeSubmission, ProjectGanttPlan, ProjectMilestoneCompletion
        from api.services import chatbot_service

        project = MigrationIntakeSubmission.objects.get(migration_request_id="CHAT-MINE")
        ProjectGanttPlan.objects.create(
            project=project,
            migration_request_id="CHAT-MINE",
            tasks=[{
                "id": "task-1",
                "name": "Review plan user@example.com",
                "lifecycleStage": "Transition",
                "plan": {"startWeek": 1, "endWeek": 3},
                "actual": {"startWeek": 1, "email": "user@example.com"},
                "comments": [{"text": "private note"}],
                "owner": {"email": "private@example.com"},
            }],
            meta={"phase": "Transition", "fte": 2, "email": "private@example.com"},
        )
        ProjectMilestoneCompletion.objects.create(
            project=project,
            milestone_id="transition-handoff",
            cohort="Cohort 1",
            completed_at=timezone.now(),
            completed_by="private@example.com",
        )
        data = chatbot_service.fetch_data(
            {"tables": ["project_gantt_plan", "ProjectMilestoneCompletion"]},
            email="owner@example.com",
        )
        gantt = data["project_gantt_plan"][0]
        self.assertEqual(gantt["migration_request_id"], "CHAT-MINE")
        self.assertEqual(gantt["tasks"][0]["plan"], {"startWeek": 1, "endWeek": 3})
        self.assertEqual(gantt["tasks"][0]["actual"], {"startWeek": 1})
        self.assertEqual(gantt["tasks"][0]["name"], "Review plan [redacted]")
        self.assertEqual(gantt["meta"], {"phase": "Transition", "fte": 2})
        completion = data["project_milestone_completion"][0]
        self.assertEqual(completion["migration_request_id"], "CHAT-MINE")
        self.assertNotIn("completed_by", completion)

    def test_scope_statement_children_are_granted_and_project_scoped(self):
        from api.models import (
            MigrationIntakeSubmission,
            ScopeStatement,
            ScopeStatementLine,
            ScopeStatementLineAllocation,
        )
        from api.services import chatbot_service

        mine = MigrationIntakeSubmission.objects.get(migration_request_id="CHAT-MINE")
        other = MigrationIntakeSubmission.objects.get(migration_request_id="CHAT-OTHER")
        statement = ScopeStatement.objects.create(
            project=mine,
            status="submitted",
            assumptions="This free-form content must not leave the database.",
            review_required=True,
            revision=3,
            ambition_fte=12,
            migratable_fte=8,
            migratable_fte_confirmed=True,
        )
        other_statement = ScopeStatement.objects.create(project=other, status="draft")
        line = ScopeStatementLine.objects.create(
            statement=statement, job_level="JL1", migratable_fte=4, not_agreed_fte=1
        )
        ScopeStatementLine.objects.create(
            statement=other_statement, job_level="JL2", migratable_fte=9
        )
        ScopeStatementLineAllocation.objects.create(
            line=line, gsc="Manila", country="Philippines", migratable_fte=4
        )

        data = chatbot_service.fetch_data(
            {
                "tables": [
                    "ScopeStatement", "ScopeStatementLine",
                    "ScopeStatementLineAllocation",
                ],
            },
            email="owner@example.com",
        )
        self.assertEqual(data["scope_statement"][0]["migration_request_id"], "CHAT-MINE")
        self.assertNotIn("assumptions", data["scope_statement"][0])
        self.assertEqual(len(data["scope_statement_line"]), 1)
        self.assertEqual(data["scope_statement_line"][0]["job_level"], "JL1")
        self.assertEqual(len(data["scope_statement_line_allocation"]), 1)
        self.assertEqual(
            data["scope_statement_line_allocation"][0]["migration_request_id"],
            "CHAT-MINE",
        )

        denied = chatbot_service.fetch_data(
            {"tables": ["ScopeStatement"]}, email="stranger@example.com"
        )
        self.assertEqual(denied["scope_statement"], [])
        self.assertEqual(denied["restricted"], ["ScopeStatement"])

    def test_global_catalogue_reads_require_their_own_table_grant_and_safe_fields(self):
        from api.models import FpoMapping
        from api.services import chatbot_service

        FpoMapping.objects.create(l1="Finance", l2="Accounts", l3="Invoice handling",
                                  l4="Review invoices", fpo="Process owner",
                                  risk_link="private evidence url")
        allowed = chatbot_service.fetch_data(
            {"tables": ["fpo_mapping"]}, email="owner@example.com"
        )
        self.assertEqual(len(allowed["fpo_mapping"]), 1)
        self.assertEqual(allowed["fpo_mapping"][0]["l1"], "Finance")
        self.assertNotIn("risk_link", allowed["fpo_mapping"][0])

        denied = chatbot_service.fetch_data(
            {"tables": ["fpo_mapping"]}, email="stranger@example.com"
        )
        self.assertEqual(denied["fpo_mapping"], [])
        self.assertEqual(denied["restricted"], ["FpoMapping"])

    def test_invalid_query_plan_does_not_mutate_any_records(self):
        from api.models import MigrationIntakeSubmission
        from api.services import chatbot_service

        before = MigrationIntakeSubmission.objects.count()
        chatbot_service.fetch_data(
            {
                "tables": ["migration_intake_submission", "ProjectAttributesAccess"],
                "filters": {
                    "migration_intake_submission": {"status__icontains": "approved; delete"},
                    "ProjectAttributesAccess": {"email__icontains": "admin"},
                },
            },
            email="owner@example.com",
        )
        self.assertEqual(MigrationIntakeSubmission.objects.count(), before)

    def test_chat_endpoint_requires_sign_in_and_passes_user_scope(self):
        from rest_framework.test import APIClient
        from api.services import chatbot_service

        client = APIClient()
        response = client.post("/api/migration-chatbot/chat/", {"question": "hi"}, format="json")
        self.assertEqual(response.status_code, 401)

        client.credentials(HTTP_X_USER_EMAIL="owner@example.com")
        with patch.object(chatbot_service, "answer_question", return_value="ok") as answer:
            response = client.post(
                "/api/migration-chatbot/chat/",
                {"question": "hi", "history": [{"role": "system", "content": "x"}, {"role": "user", "content": "a"}]},
                format="json",
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(answer.call_args.args, ("hi", [{"role": "user", "content": "a"}], "owner@example.com"))
