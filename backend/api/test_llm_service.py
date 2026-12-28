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
        ProjectAttributesAccess.objects.create(email="admin@example.com", is_super_admin=True)

    def _ids(self, data, key):
        return sorted(row["migration_request_id"] for row in data[key])

    def test_regular_user_only_receives_own_project_records(self):
        from api.services import chatbot_service

        allowed = chatbot_service.visible_request_ids("OWNER@example.com")
        data = chatbot_service.fetch_data(chatbot_service._FALLBACK_SPEC, allowed)
        self.assertEqual(self._ids(data, "migration_intake"), ["CHAT-MINE"])
        self.assertEqual(self._ids(data, "approval_workflow"), ["CHAT-MINE"])

        # An explicit filter for someone else's project must not widen the scope.
        spec = {**chatbot_service._FALLBACK_SPEC, "shared_filters": {"migration_request_id": "CHAT-OTHER"}}
        self.assertEqual(chatbot_service.fetch_data(spec, allowed)["migration_intake"], [])

        stranger = chatbot_service.visible_request_ids("stranger@example.com")
        self.assertEqual(chatbot_service.fetch_data(chatbot_service._FALLBACK_SPEC, stranger)["migration_intake"], [])

    def test_super_admin_sees_all_and_unknown_llm_lookups_are_ignored(self):
        from api.services import chatbot_service

        self.assertIsNone(chatbot_service.visible_request_ids("admin@example.com"))
        spec = {**chatbot_service._FALLBACK_SPEC, "intake_filters": {"requestor__startswith": "zzz", "id__gt": 0}}
        data = chatbot_service.fetch_data(spec, None)
        self.assertEqual(self._ids(data, "migration_intake"), ["CHAT-MINE", "CHAT-OTHER"])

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
