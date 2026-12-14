from datetime import timedelta
from unittest.mock import patch

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from api.models import (
    BaselineKpiRecord, MigrationIntakeSubmission, ProjectAttributesAccess,
    ProjectPageEditLease, ProjectPageEditLeaseAudit, ScopeStatement, StakeholderRegistration,
)


class ProjectPageEditLeaseTests(TestCase):
    def setUp(self):
        self.project = MigrationIntakeSubmission.objects.create(
            migration_request_id="LEASE-TEST", requested_date="2026-01-01",
            requestor="owner@example.com", project_name="Lease test",
            migration_type="Full", migration_type_value="Full migration",
            region="EUR", areas=["CSE"], countries=["Croatia"],
            function_name="Finance", proposed_scope="Scope", fte_number="2",
        )
        StakeholderRegistration.objects.create(
            project=self.project,
            team_members=[
                {"id": "a", "email": "a@example.com", "fullName": "A"},
                {"id": "b", "email": "b@example.com", "fullName": "B"},
            ],
            assignments={"migration_manager": {"personIds": ["a", "b"], "lockedAt": "2026-01-01"}},
        )
        self.record = BaselineKpiRecord.objects.create(project=self.project, state={})
        self.lease_url = f"/api/migration-dashboard/projects/{self.project.pk}/edit-lease/baseline-kpis/"
        self.page_url = f"/api/migration-dashboard/projects/{self.project.pk}/baseline-kpis/"
        self.a, self.b = APIClient(), APIClient()
        self.a.credentials(HTTP_X_USER_EMAIL="a@example.com")
        self.b.credentials(HTTP_X_USER_EMAIL="b@example.com")

    def acquire(self, client):
        response = client.post(self.lease_url, {"action": "acquire"}, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        return response.data["token"]

    def test_acquisition_is_exclusive_and_writes_require_session_owner_and_token(self):
        token = self.acquire(self.a)
        self.assertEqual(self.b.get(self.lease_url).data["ownerEmail"], "a@example.com")
        self.assertNotIn("token", self.b.get(self.lease_url).data)
        self.assertEqual(self.b.post(self.lease_url, {"action": "acquire"}, format="json").status_code, 423)
        self.assertEqual(self.a.post(self.lease_url, {"action": "acquire"}, format="json").status_code, 423)
        payload = {"action": "mode", "revision": 0, "mode": "group"}
        self.assertEqual(self.a.put(self.page_url, payload, format="json").status_code, 409)
        self.assertEqual(self.b.put(self.page_url, {**payload, "editToken": token}, format="json").status_code, 409)
        self.assertEqual(self.a.put(self.page_url, {**payload, "editToken": "wrong"}, format="json").status_code, 409)
        saved = self.a.put(self.page_url, {**payload, "editToken": token}, format="json")
        self.assertEqual(saved.status_code, 200, saved.data)
        self.assertEqual(saved.data["mode"], "group")
        self.assertEqual(self.a.post(self.lease_url, {"action": "release", "token": token}, format="json").status_code, 200)
        new_token = self.acquire(self.b)
        self.assertEqual(self.a.post(self.lease_url, {"action": "release", "token": token}, format="json").status_code, 409)
        self.assertEqual(self.b.post(self.lease_url, {"action": "heartbeat", "token": new_token}, format="json").status_code, 200)

    def test_heartbeat_timeout_and_absolute_ten_minute_deadline(self):
        started = timezone.now()
        token = self.acquire(self.a)
        lease = ProjectPageEditLease.objects.get(project=self.project)
        deadline = lease.expires_at
        self.assertAlmostEqual((deadline - started).total_seconds(), 600, delta=1)
        self.assertAlmostEqual((lease.heartbeat_expires_at - started).total_seconds(), 75, delta=1)
        with patch("api.services.project_page_edit_lease.timezone.now", return_value=deadline - timedelta(seconds=30)):
            lease.heartbeat_expires_at = deadline - timedelta(seconds=10)
            lease.save(update_fields=["heartbeat_expires_at"])
            response = self.a.post(self.lease_url, {"action": "heartbeat", "token": token}, format="json")
            self.assertEqual(response.status_code, 200, response.data)
            lease.refresh_from_db()
            self.assertEqual(lease.expires_at, deadline)
            self.assertEqual(lease.heartbeat_expires_at, deadline)
        with patch("api.services.project_page_edit_lease.timezone.now", return_value=deadline):
            self.assertEqual(self.a.put(self.page_url, {
                "action": "mode", "revision": 0, "mode": "group", "editToken": token,
            }, format="json").status_code, 409)
            self.assertFalse(self.b.get(self.lease_url).data["locked"])
            replacement = self.acquire(self.b)
            self.assertNotEqual(token, replacement)

        lease.refresh_from_db()
        lease.heartbeat_expires_at = timezone.now() - timedelta(seconds=1)
        lease.save(update_fields=["heartbeat_expires_at"])
        self.assertFalse(self.a.get(self.lease_url).data["locked"])
        self.acquire(self.a)
        self.assertEqual(self.b.post(self.lease_url, {"action": "release", "token": replacement}, format="json").status_code, 409)

    def test_edit_permission_and_page_allowlist(self):
        outsider = APIClient()
        outsider.credentials(HTTP_X_USER_EMAIL="owner@example.com")
        self.assertEqual(outsider.get(self.lease_url).status_code, 200)
        self.assertEqual(outsider.post(self.lease_url, {"action": "acquire"}, format="json").status_code, 403)
        for excluded in ("approvals", "lessons-learnt", "not-a-page"):
            self.assertEqual(self.a.post(self.lease_url.replace("baseline-kpis", excluded), {"action": "acquire"}, format="json").status_code, 404)

    def test_project_pages_have_independent_sessions_and_audited_super_admin_override(self):
        prefix = f"/api/migration-dashboard/projects/{self.project.pk}"
        owner, admin = APIClient(), APIClient()
        owner.credentials(HTTP_X_USER_EMAIL="owner@example.com")
        admin.credentials(HTTP_X_USER_EMAIL="admin@example.com")
        ProjectAttributesAccess.objects.create(email="admin@example.com", is_super_admin=True)
        for page in (
            "stakeholder-registration", "opportunity-assessment", "scope-statement", "business-case",
            "project-charter", "people-consultation-compliance", "resources", "access-enablement",
            "business-impact-analysis", "gantt", "bau-controls",
        ):
            with self.subTest(page=page):
                response = admin.post(f"{prefix}/edit-lease/{page}/", {"action": "acquire"}, format="json")
                self.assertEqual(response.status_code, 200, response.data)
        url = f"{prefix}/edit-lease/bau-controls/"
        self.assertFalse(owner.get(url).data["canOverride"])
        self.assertEqual(owner.get(f"{prefix}/bau-controls/").status_code, 200)
        self.assertEqual(owner.post(url, {"action": "acquire"}, format="json").status_code, 423)
        self.assertEqual(owner.post(url, {"action": "override", "reason": "Not authorised"}, format="json").status_code, 403)
        self.assertEqual(admin.post(url, {"action": "override", "reason": " "}, format="json").status_code, 400)
        self.assertEqual(admin.post(url, {"action": "override", "reason": "Release a stalled editor"}, format="json").status_code, 200)
        audit = ProjectPageEditLeaseAudit.objects.get()
        self.assertEqual((audit.page, audit.actor_email, audit.previous_owner_email, audit.reason),
                         ("bau-controls", "admin@example.com", "admin@example.com", "Release a stalled editor"))
        self.assertTrue(admin.get(f"{prefix}/edit-lease/business-case/").data["locked"])

    def test_bau_write_rejects_missing_other_page_and_revoked_token(self):
        prefix = f"/api/migration-dashboard/projects/{self.project.pk}"
        owner = APIClient()
        owner.credentials(HTTP_X_USER_EMAIL="owner@example.com")
        url = f"{prefix}/edit-lease/bau-controls/"
        bau_url = f"{prefix}/bau-controls/"
        action = {"action": "acquire"}
        token = owner.post(url, action, format="json").data["token"]
        other_token = owner.post(f"{prefix}/edit-lease/gantt/", action, format="json").data["token"]
        for candidate in ("", other_token):
            rejected = owner.post(bau_url, {"action": "save"}, format="json", HTTP_X_PROJECT_EDIT_TOKEN=candidate)
            self.assertEqual((rejected.status_code, rejected.data["code"]), (409, "edit_lease_lost"))
        saved = owner.post(bau_url, {"migrationName": "Saved", "action": "save"}, format="json", HTTP_X_PROJECT_EDIT_TOKEN=token)
        self.assertEqual(saved.status_code, 201, saved.data)
        self.assertEqual(owner.post(url, {"action": "release", "token": token}, format="json").status_code, 200)
        self.assertEqual(owner.post(bau_url, {"migrationName": "Stale"}, format="json", HTTP_X_PROJECT_EDIT_TOKEN=token).status_code, 409)
        self.assertEqual(owner.get(bau_url).data["agreement"]["migrationName"], "Saved")

    def test_scope_bulk_delete_reports_only_blocked_rows_for_override_retry(self):
        project_two = MigrationIntakeSubmission.objects.create(
            migration_request_id="LEASE-TEST-2", requested_date="2026-01-02",
            requestor="owner@example.com", project_name="No active session",
        )
        busy_row = ScopeStatement.objects.create(project=self.project)
        idle_row = ScopeStatement.objects.create(project=project_two)
        admin, maintainer = APIClient(), APIClient()
        admin.credentials(HTTP_X_USER_EMAIL="admin@example.com")
        maintainer.credentials(HTTP_X_USER_EMAIL="maintainer@example.com")
        ProjectAttributesAccess.objects.create(email="admin@example.com", is_super_admin=True)
        ProjectAttributesAccess.objects.create(email="maintainer@example.com", scope_statement=True)
        url = f"/api/migration-dashboard/projects/{self.project.pk}/edit-lease/scope-statement/"
        self.assertEqual(admin.post(url, {"action": "acquire"}, format="json").status_code, 200)
        endpoint = "/api/migration-dashboard/scope-statements/data/delete/"
        rejected = maintainer.delete(endpoint, {"removedIds": [busy_row.pk], "overrideReason": "Not authorised"}, format="json")
        self.assertEqual(rejected.status_code, 423, rejected.data)
        self.assertFalse(rejected.data["errors"][0]["canOverride"])
        partial = admin.delete(endpoint, {"removedIds": [idle_row.pk, busy_row.pk]}, format="json")
        self.assertEqual(partial.status_code, 200, partial.data)
        self.assertEqual(partial.data["deleted_ids"], [idle_row.pk])
        blocked, = partial.data["errors"]
        self.assertEqual((blocked["index"], blocked["id"], blocked["code"]), (1, busy_row.pk, "edit_lease_active"))
        self.assertTrue(blocked["canOverride"])
        self.assertFalse(ProjectPageEditLeaseAudit.objects.exists())
        retried = admin.delete(endpoint, {"removedIds": [blocked["id"]], "overrideReason": "Remove duplicate record"}, format="json")
        self.assertEqual(retried.status_code, 200, retried.data)
        self.assertEqual(retried.data["deleted_ids"], [busy_row.pk])
        self.assertFalse(admin.get(url).data["locked"])
        self.assertEqual(ProjectPageEditLeaseAudit.objects.get().reason, "Remove duplicate record")

    def test_removed_edit_permission_releases_session(self):
        token = self.acquire(self.a)
        registration = StakeholderRegistration.objects.get(project=self.project)
        registration.assignments["migration_manager"]["personIds"] = ["b"]
        registration.save(update_fields=["assignments"])
        response = self.a.post(self.lease_url, {"action": "heartbeat", "token": token}, format="json")
        self.assertEqual(response.status_code, 403)
        self.assertFalse(self.b.get(self.lease_url).data["locked"])
        self.acquire(self.b)

    def test_expiry_during_validation_does_not_save(self):
        token = self.acquire(self.a)
        with patch("api.views.baseline_kpis.edit_leases.verify", side_effect=[True, False]):
            response = self.a.put(self.page_url, {
                "action": "mode", "revision": 0, "mode": "group", "editToken": token,
            }, format="json")
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data["code"], "edit_lease_lost")
        self.record.refresh_from_db()
        self.assertEqual(self.record.revision, 0)
        self.assertEqual(self.record.state, {})

    def test_admin_override_requires_reason_and_audits_atomically(self):
        token = self.acquire(self.a)
        ProjectAttributesAccess.objects.create(email="admin@example.com", baseline_kpis=True)
        admin = APIClient()
        admin.credentials(HTTP_X_USER_EMAIL="admin@example.com")
        url = f"/api/baseline-kpis-admin/{self.record.pk}/"
        payload = {"revision": 0, "state": {"mode": "individual"}}
        blocked = admin.put(url, payload, format="json")
        self.assertEqual(blocked.status_code, 423)
        self.assertEqual(blocked.data["ownerEmail"], "a@example.com")
        self.assertEqual(admin.put(url, {**payload, "overrideReason": "  "}, format="json").status_code, 400)
        self.assertEqual(admin.put(url, {**payload, "revision": 99, "overrideReason": "Stale"}, format="json").status_code, 409)
        self.assertFalse(ProjectPageEditLeaseAudit.objects.exists())
        self.assertTrue(self.b.get(self.lease_url).data["locked"])
        updated = admin.put(url, {**payload, "overrideReason": "Correct the record"}, format="json")
        self.assertEqual(updated.status_code, 200, updated.data)
        audit = ProjectPageEditLeaseAudit.objects.get()
        self.assertEqual((audit.action, audit.actor_email, audit.previous_owner_email, audit.reason),
                         ("admin_update", "admin@example.com", "a@example.com", "Correct the record"))
        self.assertEqual(self.a.post(self.lease_url, {"action": "heartbeat", "token": token}, format="json").status_code, 409)
        self.assertEqual(self.a.put(self.page_url, {
            "action": "mode", "revision": 0, "mode": "group", "editToken": token,
        }, format="json").status_code, 409)

        self.acquire(self.b)
        self.assertEqual(admin.delete(url).status_code, 423)
        deleted = admin.delete(url, {"overrideReason": "Remove obsolete record"}, format="json")
        self.assertEqual(deleted.status_code, 204)
        self.assertEqual(ProjectPageEditLeaseAudit.objects.filter(action="admin_delete").count(), 1)

    def test_admin_create_requires_override_when_uninitialized_project_is_locked(self):
        self.record.delete()
        token = self.acquire(self.a)
        ProjectAttributesAccess.objects.create(email="admin@example.com", baseline_kpis=True)
        admin = APIClient()
        admin.credentials(HTTP_X_USER_EMAIL="admin@example.com")
        payload = {"projectId": self.project.pk, "state": {}}
        url = "/api/baseline-kpis-admin/"
        self.assertEqual(admin.post(url, payload, format="json").status_code, 423)
        created = admin.post(url, {**payload, "overrideReason": "Initialize record"}, format="json")
        self.assertEqual(created.status_code, 201, created.data)
        self.assertEqual(ProjectPageEditLeaseAudit.objects.get().action, "admin_create")
        self.assertEqual(self.a.post(self.lease_url, {"action": "heartbeat", "token": token}, format="json").status_code, 409)

    def test_failed_admin_override_rolls_back_revocation_and_audit(self):
        token = self.acquire(self.a)
        ProjectAttributesAccess.objects.create(email="admin@example.com", baseline_kpis=True)
        admin = APIClient()
        admin.credentials(HTTP_X_USER_EMAIL="admin@example.com")
        with patch("api.views.baseline_kpis_admin.BaselineKpiRecord.save", side_effect=RuntimeError("Database failure")):
            with self.assertRaises(RuntimeError):
                admin.put(f"/api/baseline-kpis-admin/{self.record.pk}/", {
                    "revision": 0, "state": {}, "overrideReason": "Repair",
                }, format="json")
        self.assertFalse(ProjectPageEditLeaseAudit.objects.exists())
        self.assertEqual(self.a.post(self.lease_url, {"action": "heartbeat", "token": token}, format="json").status_code, 200)
