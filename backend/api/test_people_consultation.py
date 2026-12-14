from copy import deepcopy
from tempfile import TemporaryDirectory

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from api.models import (
    MigrationIntakeSubmission,
    MigrationTeam,
    PeopleConsultationChecklist,
    StakeholderRegistration,
    UserNameList,
)
from api.test_page_edit_helpers import PageEditTestMixin


class PeopleConsultationTests(PageEditTestMixin, TestCase):
    edit_page = "people-consultation-compliance"

    def setUp(self):
        self.project = MigrationIntakeSubmission.objects.create(
            migration_request_id="PEOPLE-TEST",
            requested_date="2026-01-01",
            requestor="owner@example.com",
            project_name="People consultation test",
            migration_type="Functional",
            migration_type_value="functional",
            region="EUR",
            function_name="Finance",
            proposed_scope="Test scope",
            fte_number="1",
        )
        self.client = APIClient()
        self.client.credentials(HTTP_X_USER_EMAIL="owner@example.com")
        self.url = (
            f"/api/migration-dashboard/projects/{self.project.pk}/"
            "people-consultation-compliance/"
        )

    def get_checklist(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200, response.data)
        return response.data

    def post_checklist(self, data):
        return self.edit_post(self.url, data)

    def test_initial_catalogue_and_project_access(self):
        data = self.get_checklist()
        self.assertEqual(len(data["items"]), 8)
        self.assertEqual(data["items"][0]["label"], "HR team informed")
        self.client.credentials(HTTP_X_USER_EMAIL="outsider@example.com")
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.client.credentials()
        self.assertEqual(self.client.get(self.url).status_code, 401)

    def test_save_confirm_freeze_and_reopen_are_audited(self):
        data = self.get_checklist()
        items = deepcopy(data["items"])
        items[0].update({
            "ownerRole": "HR Business Partner",
            "status": "confirmed",
            "statusDate": "2026-10-08",
            "outcomeNote": "HR team briefed.",
        })
        response = self.post_checklist({
            "revision": data["revision"], "action": "confirm", "items": items, "openItemsAcknowledged": True,
        })
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["version"], 1)
        self.assertTrue(response.data["checklistConfirmed"])
        confirmed = response.data["items"][0]
        self.assertEqual(confirmed["status"], "confirmed")
        self.assertTrue(confirmed["confirmedAt"])
        self.assertTrue(any(entry["field"] == "owner_role" for entry in confirmed["audit"]))

        updated_items = deepcopy(response.data["items"])
        updated_items[0]["label"] = "Changed after confirmation"
        frozen = self.post_checklist({
            "revision": response.data["revision"], "action": "save", "items": updated_items,
        })
        self.assertEqual(frozen.status_code, 409)

        self.client.credentials(HTTP_X_USER_EMAIL="admin@localhost")
        unlocked = self.post_checklist({
            "revision": response.data["revision"], "action": "unlock", "reason": "Update evidence",
        })
        self.assertEqual(unlocked.status_code, 200, unlocked.data)
        self.assertTrue(unlocked.data["items"][0]["confirmedAt"])

        reopened = self.post_checklist({
            "revision": unlocked.data["revision"],
            "action": "reopen",
            "id": confirmed["id"],
            "reason": "Update the consultation evidence",
        })
        self.assertEqual(reopened.status_code, 200, reopened.data)
        self.assertEqual(reopened.data["items"][0]["status"], "in_progress")
        self.assertFalse(reopened.data["checklistConfirmed"])
        self.assertEqual(reopened.data["auditLog"][0]["reason"], "Update the consultation evidence")

    def test_not_applicable_requires_reason_and_confirmation_requires_evidence(self):
        data = self.get_checklist()
        items = deepcopy(data["items"])
        items[0].update({"applicable": False, "status": "not_applicable"})
        response = self.post_checklist({
            "revision": data["revision"], "action": "save", "items": items,
        })
        self.assertEqual(response.status_code, 400)
        items[0]["naReason"] = "No critical roles are leaving the area."
        items[0].update({"applicable": True, "status": "confirmed", "statusDate": "2026-10-08"})
        response = self.post_checklist({
            "revision": data["revision"], "action": "confirm", "items": items, "openItemsAcknowledged": True,
        })
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.get_checklist()["version"], 0)

    def test_confirmed_status_requires_date_and_evidence_or_outcome(self):
        data = self.get_checklist()
        items = deepcopy(data["items"])
        items[0].update({"status": "confirmed", "statusDate": "2026-10-08"})
        response = self.post_checklist({
            "revision": data["revision"], "action": "save", "items": items,
        })
        self.assertEqual(response.status_code, 400)

        items[0]["outcomeNote"] = "HR team briefed."
        response = self.post_checklist({
            "revision": data["revision"], "action": "save", "items": items,
        })
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["items"][0]["status"], "confirmed")
        self.assertTrue(response.data["items"][0]["confirmedAt"])
        changed = deepcopy(response.data["items"])
        changed[0]["outcomeNote"] = "Changed"
        self.assertEqual(self.post_checklist({"revision": response.data["revision"], "action": "save", "items": changed}).status_code, 400)
        reopened = self.post_checklist({
            "revision": response.data["revision"], "action": "reopen",
            "id": changed[0]["id"], "reason": "Update outcome",
        })
        self.assertEqual(reopened.status_code, 200, reopened.data)
        self.assertFalse(reopened.data["items"][0]["confirmedAt"])

    def test_assigned_migration_manager_controls_owner_updates(self):
        manager = MigrationTeam.objects.create(role="Manager", email="manager@example.com")
        StakeholderRegistration.objects.create(
            project=self.project,
            team_members=[
                {
                    "id": f"migration-team-{manager.pk}",
                    "fullName": "Project Migration Manager",
                    "email": "manager@example.com",
                },
                {"id": "member-1", "fullName": "Team Member", "email": "member@example.com"},
            ],
            assignments={
                "migration_manager": {
                    "personIds": [f"migration-team-{manager.pk}"],
                    "lockedAt": "",
                    "lockedBy": "",
                }
            },
        )
        data = self.get_checklist()
        self.assertTrue(data["canManageOwners"])
        items = deepcopy(data["items"])
        items[0]["ownerRole"] = "HR Business Partner"

        self.client.credentials(HTTP_X_USER_EMAIL="member@example.com")
        member_data = self.get_checklist()
        self.assertFalse(member_data["canManageOwners"])
        denied = self.post_checklist({
            "revision": member_data["revision"], "action": "save", "items": items,
        })
        self.assertEqual(denied.status_code, 403)

        self.client.credentials(HTTP_X_USER_EMAIL="manager@example.com")
        manager_data = self.get_checklist()
        self.assertTrue(manager_data["canManageOwners"])
        items = deepcopy(manager_data["items"])
        items[0]["ownerRole"] = "HR Business Partner"
        allowed = self.post_checklist({
            "revision": manager_data["revision"], "action": "save", "items": items,
        })
        self.assertEqual(allowed.status_code, 200, allowed.data)
        self.assertEqual(allowed.data["items"][0]["ownerRole"], "HR Business Partner")

    def test_owner_autocomplete_searches_directory_by_name_and_email(self):
        person = UserNameList.objects.create(
            display_name="Jordan Example",
            mail="jordan@example.com",
        )
        endpoint = f"{self.url}people/"

        by_name = self.client.get(endpoint, {"q": "Jordan"})
        self.assertEqual(by_name.status_code, 200, by_name.data)
        self.assertEqual(by_name.data["rows"][0]["id"], str(person.pk))

        by_email = self.client.get(endpoint, {"q": "example.com"})
        self.assertEqual(by_email.status_code, 200, by_email.data)
        self.assertEqual(by_email.data["rows"][0]["email"], "jordan@example.com")

    def test_evidence_file_upload_and_download(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        settings_override = override_settings(MEDIA_ROOT=temporary.name)
        settings_override.enable()
        self.addCleanup(settings_override.disable)
        item = self.get_checklist()["items"][0]
        upload_url = f"{self.url}evidence/{item['pk']}/"
        response = self.edit_post(
            upload_url,
            {"file": SimpleUploadedFile(
                "notice.pdf", b"%PDF-1.4 evidence", content_type="application/pdf"
            ), "revision": 0},
            format="multipart",
        )
        self.assertEqual(response.status_code, 200, response.data)
        uploaded = response.data["items"][0]
        self.assertEqual(uploaded["evidenceFileName"], "notice.pdf")
        download = self.client.get(uploaded["evidenceUrlForDownload"])
        self.assertEqual(download.status_code, 200)
        download.close()

    def test_confirm_requires_acknowledgement_and_locks_every_write_path(self):
        data = self.get_checklist()
        payload = {"revision": data["revision"], "action": "confirm", "items": data["items"]}
        self.assertEqual(self.post_checklist(payload).status_code, 400)
        payload["openItemsAcknowledged"] = True
        response = self.post_checklist(payload)
        self.assertEqual(response.status_code, 200, response.data)
        self.assertTrue(response.data["locked"])
        revision = response.data["revision"]
        for action in ("save", "confirm", "add_item", "reopen"):
            result = self.post_checklist({"revision": revision, "action": action, "items": data["items"]})
            self.assertEqual(result.status_code, 409, action)
        item = response.data["items"][0]
        result = self.edit_post(
            f"{self.url}evidence/{item['pk']}/",
            {"revision": revision, "file": SimpleUploadedFile("file.pdf", b"evidence")},
            format="multipart",
        )
        self.assertEqual(result.status_code, 409)

    def test_unlock_is_restricted_audited_and_requires_reason(self):
        manager = MigrationTeam.objects.create(role="Manager", email="manager@example.com")
        MigrationTeam.objects.create(role="Manager", email="other@example.com")
        registration = StakeholderRegistration.objects.create(
            project=self.project,
            assignments={"migration_manager": {"personIds": [f"migration-team-{manager.pk}"]}},
        )
        data = self.get_checklist()
        locked = self.post_checklist({"revision": data["revision"], "action": "confirm",
                                      "items": data["items"], "openItemsAcknowledged": True}).data
        self.assertEqual(self.post_checklist({"revision": locked["revision"], "action": "unlock", "reason": "test"}).status_code, 403)
        self.client.credentials(HTTP_X_USER_EMAIL="other@example.com")
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.client.credentials(HTTP_X_USER_EMAIL="manager@example.com")
        self.assertTrue(self.get_checklist()["canUnlock"])
        self.assertEqual(self.post_checklist({"revision": locked["revision"], "action": "unlock", "reason": " "}).status_code, 400)
        result = self.post_checklist({"revision": locked["revision"], "action": "unlock", "reason": "Review changes"})
        self.assertEqual(result.status_code, 200, result.data)
        self.assertFalse(result.data["locked"])
        self.assertEqual(result.data["auditLog"][0]["reason"], "Review changes")
        self.assertEqual(result.data["auditLog"][1]["field"], "locked")
        registration.assignments = {}
        registration.save()
        self.assertTrue(self.get_checklist()["isMigrationManager"])
        locked_again = self.post_checklist({"revision": result.data["revision"], "action": "confirm",
                                           "items": result.data["items"], "openItemsAcknowledged": True}).data
        self.assertFalse(locked_again["canUnlock"])
        self.assertEqual(self.post_checklist({"revision": locked_again["revision"], "action": "unlock", "reason": "test"}).status_code, 403)

    def test_phase_status_tracks_content_lock_and_legacy_confirmation(self):
        from api.views.project_gantt import _phase_tracker_states, merge_gantt_tasks_with_template

        def phase():
            return _phase_tracker_states(self.project)["phase-people-consultation"]

        self.assertEqual(phase()["status"], "not_started")
        data = self.get_checklist()
        self.assertFalse(data["started"])
        self.assertEqual(phase()["status"], "not_started")
        saved = self.post_checklist({"revision": data["revision"], "action": "save", "items": data["items"]}).data
        self.assertFalse(saved["started"])
        self.assertEqual(phase()["status"], "not_started")
        saved["items"][0]["outcomeNote"] = "Discussion started"
        saved = self.post_checklist({"revision": saved["revision"], "action": "save", "items": saved["items"]}).data
        self.assertTrue(saved["started"])
        self.assertEqual(phase()["status"], "in_progress")
        locked = self.post_checklist({"revision": saved["revision"], "action": "confirm",
                                      "items": saved["items"], "openItemsAcknowledged": True}).data
        self.assertEqual(phase()["status"], "secured")
        tasks, _ = merge_gantt_tasks_with_template(phase_states=_phase_tracker_states(self.project))
        task = next(item for item in tasks if item["id"] == "phase-people-consultation")
        self.assertEqual(task["phaseOpenItems"], 8)
        self.client.credentials(HTTP_X_USER_EMAIL="admin@localhost")
        self.post_checklist({"revision": locked["revision"], "action": "unlock", "reason": "Review"})
        self.assertEqual(phase()["status"], "in_progress")
        PeopleConsultationChecklist.objects.filter(project=self.project).update(confirmed_revision=locked["revision"])
        self.assertFalse(self.get_checklist()["locked"])
        self.assertEqual(phase()["status"], "in_progress")
