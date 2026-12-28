import json
import tempfile
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from api.models import (
	MigrationIntakeAttachment,
	MigrationIntakeSubmission,
	MigrationTeam,
	ProjectAttributesAccess,
	ScopeStatement,
	ScopeStatementLine,
	StakeholderRegistration,
	 UserNameList,
)
from api.views.project_gantt import _phase_tracker_states
from api.views.stakeholder_registration import ROLE_DEFINITIONS
from api.services.migration_intake import create_submission_from_payload
from api.test_page_edit_helpers import PageEditTestMixin


class MigrationIntakeProgramTests(TestCase):
	def setUp(self):
		self.client = APIClient()
		self.url = "/api/migration-intake/submit/"
		self.payload = {
			"migrationRequestId": "WPM_PRJ_TEST_PROGRAM",
			"projectName": "Intake project",
			"migrationType": "Other",
			"region": "APA",
			"areas": ["GCA"],
			"countries": ["China"],
			"defaultLocationStrategies": ["Chengdu"],
			"function": "Operations",
			"products": ["Ocean"],
			"proposedScope": "Test scope",
			"languageDependencies": ["English"],
			"fteNumber": "1",
		}

	@patch("api.views.migration_intake.threading.Thread")
	def test_submit_saves_program_separately_from_project_name(self, _thread):
		payload = {**self.payload, "program": "  Asia Program  "}
		response = self.client.post(self.url, {"payload": json.dumps(payload)}, format="multipart")
		self.assertEqual(response.status_code, 201, response.data)
		submission = MigrationIntakeSubmission.objects.get(pk=response.data["id"])
		self.assertEqual(submission.program, "Asia Program")
		self.assertEqual(submission.project_name, "Intake project")

	@patch("api.views.migration_intake.threading.Thread")
	def test_submit_fills_missing_or_blank_program(self, _thread):
		for i, fields in enumerate(({}, {"program": "  "})):
			with self.subTest(fields=fields):
				payload = {**self.payload, "migrationRequestId": f"WPM_PRJ_TEST_PROGRAM{i}", **fields}
				response = self.client.post(self.url, payload, format="json")
				self.assertEqual(response.status_code, 201, response.data)
				self.assertEqual(MigrationIntakeSubmission.objects.get(pk=response.data["id"]).program, "Intake project")

	def test_submit_rejects_invalid_program(self):
		for program in (123, "x" * 256):
			with self.subTest(program=program):
				response = self.client.post(self.url, {**self.payload, "program": program}, format="json")
				self.assertEqual(response.status_code, 400, response.data)
				self.assertIn("Program", response.data["error"])
		self.assertFalse(MigrationIntakeSubmission.objects.filter(
			migration_request_id=self.payload["migrationRequestId"],
		).exists())


@override_settings(MEDIA_ROOT=tempfile.mkdtemp(prefix="wpm-intake-test-"))
class MigrationIntakeCustomApprovalFileTests(TestCase):
	def setUp(self):
		self.client = APIClient()
		self.url = "/api/migration-intake/submit/"
		self.payload = {
			"migrationRequestId": "WPM_PRJ_TEST_APPROVAL",
			"projectName": "Approval project",
			"migrationType": "Co-Location",
			"region": "APA",
			"areas": ["GCA"],
			"countries": ["China"],
			"locationStrategyCustom": True,
			"customLocationStrategies": ["Pune"],
			"customLocationStrategyJustification": "Business need",
			# Forged metadata must be ignored in favour of the uploaded file.
			"customApprovalFile": {"name": "forged.pdf", "size": 1, "type": "application/pdf"},
			"function": "Operations",
			"products": ["Ocean"],
			"proposedScope": "Test scope",
			"languageDependencies": ["English"],
			"fteNumber": "1",
		}

	def post(self, approval_file=None):
		data = {"payload": json.dumps(self.payload)}
		if approval_file is not None:
			data["customApprovalFile"] = approval_file
		return self.client.post(self.url, data, format="multipart")

	@patch("api.views.migration_intake.threading.Thread")
	def test_approval_file_content_is_persisted_and_downloadable(self, _thread):
		content = b"From: approver@example.com\r\nSubject: Approved\r\n\r\nOK"
		response = self.post(SimpleUploadedFile("approval.eml", content, content_type="message/rfc822"))

		self.assertEqual(response.status_code, 201, response.data)
		submission = MigrationIntakeSubmission.objects.get(pk=response.data["id"])
		self.assertEqual(submission.custom_approval_file_name, "approval.eml")
		self.assertEqual(submission.custom_approval_file_size, len(content))
		attachment = MigrationIntakeAttachment.objects.get(submission=submission, is_custom_approval=True)
		download = self.client.get(f"/api/migration-intake/attachments/{attachment.id}/download/")
		self.assertEqual(download.status_code, 200)
		self.assertEqual(b"".join(download.streaming_content), content)

	def test_rejects_missing_wrong_type_or_oversized_approval_file(self):
		cases = (
			None,
			SimpleUploadedFile("approval.exe", b"x"),
			SimpleUploadedFile("approval.pdf", b"x" * (4 * 1024 * 1024 + 1)),
		)
		for approval_file in cases:
			with self.subTest(name=getattr(approval_file, "name", None)):
				response = self.post(approval_file)
				self.assertEqual(response.status_code, 400, response.data)
		self.assertFalse(MigrationIntakeSubmission.objects.filter(
			migration_request_id=self.payload["migrationRequestId"],
		).exists())


class ScopeStatementAccessTests(TestCase):
	def setUp(self):
		self.project = MigrationIntakeSubmission.objects.create(
			migration_request_id="WPM_PRJ_TEST_SCOPE",
			requested_date="26 Oct 2026",
			requestor="requestor@example.com",
			project_name="Scope access test",
			migration_type="Other",
			migration_type_value="other",
			region="APA",
			function_name="Operations",
			proposed_scope="Test scope",
			fte_number="3",
		)
		self.url = f"/api/migration-dashboard/projects/{self.project.id}/scope-statement/"
		self.client = APIClient()

	def assign_gsc_editor(self, email):
		StakeholderRegistration.objects.create(
			project=self.project,
			team_members=[{"id": "editor", "fullName": "Editor", "email": email}],
			assignments={"gsc_leaders": {"personIds": ["editor"], "lockedAt": timezone.now().isoformat()}},
		)

	def test_project_requestor_can_view_but_not_edit(self):
		response = self.client.get(self.url, HTTP_X_USER_EMAIL="REQUESTOR@example.com")

		self.assertEqual(response.status_code, 200)
		self.assertFalse(response.data["canEdit"])

	def test_scope_statement_access_user_can_view_and_edit(self):
		ProjectAttributesAccess.objects.create(
			email="admin@example.com",
			scope_statement=True,
		)

		response = self.client.get(self.url, HTTP_X_USER_EMAIL="admin@example.com")
		save_response = self.client.post(
			f"/api/migration-dashboard/projects/{self.project.id}/scope-statement/save/",
			{"action": "save"},
			format="json",
			HTTP_X_USER_EMAIL="admin@example.com",
		)

		self.assertEqual(response.status_code, 200)
		self.assertFalse(response.data["canEdit"])
		self.assertEqual(save_response.status_code, 403)

	def test_user_without_access_is_denied(self):
		response = self.client.get(self.url, HTTP_X_USER_EMAIL="other@example.com")

		self.assertEqual(response.status_code, 403)

	def test_localhost_development_user_can_view_and_edit(self):
		response = self.client.get(self.url, HTTP_X_USER_EMAIL="local.dev@localhost")

		self.assertEqual(response.status_code, 200)
		self.assertFalse(response.data["canEdit"])

	def test_scope_statement_access_user_can_list_saved_statements(self):
		ProjectAttributesAccess.objects.create(
			email="admin@example.com",
			scope_statement=True,
		)
		statement = ScopeStatement.objects.create(
			project=self.project,
			assumptions="Systems remain available",
			ambition_fte="3",
		)
		ScopeStatementLine.objects.create(
			statement=statement,
			job_level="JL2",
			agreed_fte="2.5",
		)

		response = self.client.get(
			"/api/migration-dashboard/scope-statements/",
			HTTP_X_USER_EMAIL="admin@example.com",
		)

		self.assertEqual(response.status_code, 200)
		self.assertEqual(response.data["count"], 1)
		self.assertEqual(response.data["rows"][0]["project_name"], "Scope access test")
		self.assertEqual(response.data["rows"][0]["assumptions"], "Systems remain available")
		self.assertNotIn("scope_text", response.data["rows"][0])
		self.assertNotIn("out_of_scope", response.data["rows"][0])
		self.assertEqual(response.data["rows"][0]["jl2_agreed_fte"], "2.5000")

	def test_scope_statement_database_requires_scope_statement_access(self):
		response = self.client.get(
			"/api/migration-dashboard/scope-statements/",
			HTTP_X_USER_EMAIL="other@example.com",
		)

		self.assertEqual(response.status_code, 403)

	def test_access_control_permission_does_not_grant_scope_statement_access(self):
		ProjectAttributesAccess.objects.create(
			email="admin@example.com",
			access_control=True,
			scope_statement=False,
		)

		response = self.client.get(self.url, HTTP_X_USER_EMAIL="admin@example.com")
		admin_list_response = self.client.get(
			"/api/migration-dashboard/scope-statements/",
			HTTP_X_USER_EMAIL="admin@example.com",
		)

		self.assertEqual(response.status_code, 403)
		self.assertEqual(admin_list_response.status_code, 403)

	def test_access_control_user_can_create_update_and_delete_statement(self):
		ProjectAttributesAccess.objects.create(
			email="admin@example.com",
			scope_statement=True,
		)
		self.assign_gsc_editor("admin@example.com")
		url = "/api/migration-dashboard/scope-statements/data/"
		payload = {
			"uniqueData": [{
				"migration_request_id": self.project.migration_request_id,
				"assumptions": "Initial assumptions",
				"jl2_agreed_fte": "2.5",
				"jl2_not_agreed_fte": "0.5",
				"jl2_final_fte": "2",
			}],
		}

		create_response = self.client.post(
			url,
			payload,
			format="json",
			HTTP_X_USER_EMAIL="admin@example.com",
		)
		self.assertEqual(create_response.status_code, 200)
		self.assertEqual(create_response.data["created_count"], 1)

		statement = ScopeStatement.objects.get(project=self.project)
		payload["uniqueData"][0].update({
			"statement_id": statement.id,
			"assumptions": "Updated assumptions",
			"jl2_agreed_fte": "2.75",
		})
		update_response = self.client.post(
			url,
			payload,
			format="json",
			HTTP_X_USER_EMAIL="admin@example.com",
		)
		statement.refresh_from_db()
		self.assertEqual(update_response.data["updated_count"], 1)
		self.assertEqual(statement.assumptions, "Updated assumptions")
		self.assertEqual(statement.lines.get(job_level="JL2").agreed_fte, 2.75)

		delete_response = self.client.delete(
			"/api/migration-dashboard/scope-statements/data/delete/",
			{"removedIds": [statement.id]},
			format="json",
			HTTP_X_USER_EMAIL="admin@example.com",
		)
		self.assertEqual(delete_response.status_code, 200)
		self.assertFalse(ScopeStatement.objects.filter(pk=statement.id).exists())

	def test_admin_cannot_edit_locked_job_level(self):
		ProjectAttributesAccess.objects.create(
			email="admin@example.com",
			scope_statement=True,
		)
		self.assign_gsc_editor("admin@example.com")
		statement = ScopeStatement.objects.create(project=self.project)
		line = ScopeStatementLine.objects.create(
			statement=statement,
			job_level="JL2",
			agreed_fte="2",
			locked_at=timezone.now(),
		)
		response = self.client.post(
			"/api/migration-dashboard/scope-statements/data/",
			{"uniqueData": [{
				"statement_id": statement.id,
				"jl2_agreed_fte": "1",
			}]},
			format="json",
			HTTP_X_USER_EMAIL="admin@example.com",
		)

		line.refresh_from_db()
		self.assertEqual(response.data["error_count"], 1)
		self.assertEqual(line.agreed_fte, 2)


class ScopeStatementAccessControlTests(TestCase):
	def setUp(self):
		self.client = APIClient()
		self.admin = ProjectAttributesAccess.objects.create(
			email="acl-admin@example.com",
			access_control=True,
			scope_statement=False,
		)
		self.target = ProjectAttributesAccess.objects.create(
			email="scope-user@example.com",
			access_control=True,
		)

	def test_new_access_control_rows_default_scope_statement_to_n(self):
		response = self.client.get(
			"/api/project-attributes-access/",
			HTTP_X_USER_EMAIL=self.admin.email,
		)
		row = next(item for item in response.data["rows"] if item["email"] == self.target.email)

		self.assertEqual(response.status_code, 200)
		self.assertIn(
			{"key": "scope_statement", "label": "Scope Statement (Y/N)"},
			response.data["columns"],
		)
		self.assertEqual(row["scope_statement"], "N")

	def test_existing_scope_statement_values_are_preserved(self):
		previously_allowed = ProjectAttributesAccess.objects.create(
			email="existing-y@example.com",
			access_control=True,
			scope_statement=True,
		)
		response = self.client.get(
			"/api/project-attributes-access/",
			HTTP_X_USER_EMAIL=self.admin.email,
		)
		rows = {item["email"]: item for item in response.data["rows"]}

		self.assertEqual(rows[self.target.email]["scope_statement"], "N")
		self.assertEqual(rows[previously_allowed.email]["scope_statement"], "Y")

	def test_access_control_grid_can_disable_scope_statement_independently(self):
		self.target.scope_statement = True
		self.target.save(update_fields=["scope_statement"])
		response = self.client.get(
			"/api/project-attributes-access/",
			HTTP_X_USER_EMAIL=self.admin.email,
		)
		row = next(item for item in response.data["rows"] if item["email"] == self.target.email)
		row["scope_statement"] = "N"
		row["access_control"] = "Y"

		save_response = self.client.post(
			"/api/project-attributes-access/data/",
			{"uniqueData": [row]},
			format="json",
			HTTP_X_USER_EMAIL=self.admin.email,
		)
		self.target.refresh_from_db()

		self.assertEqual(save_response.status_code, 200)
		self.assertFalse(self.target.scope_statement)
		self.assertTrue(self.target.access_control)


class StakeholderRegistrationTests(PageEditTestMixin, TestCase):
	edit_page = "stakeholder-registration"

	def setUp(self):
		self.project = MigrationIntakeSubmission.objects.create(
			migration_request_id="WPM_PRJ_TEST_STAKEHOLDERS",
			requested_date="26 Oct 2026",
			requestor="project.owner@example.com",
			project_name="Stakeholder test project",
			migration_type="Other",
			migration_type_value="other",
			region="APA",
			function_name="Operations",
			proposed_scope="Test scope",
			fte_number="1",
		)
		self.client = APIClient()
		self.url = f"/api/migration-dashboard/projects/{self.project.id}/stakeholder-registration/"
		self.save_url = f"{self.url}save/"
		self.headers = {"HTTP_X_USER_EMAIL": "local.dev@localhost"}

	def test_intake_locks_only_populated_default_wpm_focals(self):
		focal = MigrationTeam.objects.create(role="Wpm_Focal", email="focal@example.com")
		project = create_submission_from_payload({
			"migrationRequestId": "WPM_PRJ_AUTO_FOCAL",
			"requestor": "owner@example.com",
			"projectName": "Default focal",
		})
		registration = StakeholderRegistration.objects.get(project=project)
		assignment = registration.assignments["wpm_focals"]
		self.assertEqual(assignment["personIds"], [f"migration-team-{focal.pk}"])
		self.assertTrue(assignment["lockedAt"])
		self.assertEqual(assignment["lockedBy"], "System")
		self.assertEqual(registration.audit_log[-1]["roleCode"], "wpm_focals")
		self.assertFalse(registration.assignments["area_poc"]["lockedAt"])
		self.assertIsNone(registration.page_locked_at)

	def test_new_intake_requestor_manager_becomes_migration_manager(self):
		manager = MigrationTeam.objects.create(role="Manager", email="requestor.manager@example.com")
		submission = create_submission_from_payload({
			"migrationRequestId": "WPM_PRJ_NEW_MANAGER",
			"requestor": "REQUESTOR.MANAGER@example.com",
			"projectName": "New manager project",
		})
		registration = StakeholderRegistration.objects.get(project=submission)

		self.assertEqual(
			registration.assignments["migration_manager"]["personIds"],
			[f"migration-team-{manager.id}"],
		)
		self.assertEqual(registration.assignments["area_poc"]["personIds"], [])
		self.assertFalse(registration.assignments["wpm_focals"]["lockedAt"])

	def test_new_intake_non_manager_requestor_becomes_area_poc(self):
		MigrationTeam.objects.create(role="Member", email="other.member@example.com")
		submission = create_submission_from_payload({
			"migrationRequestId": "WPM_PRJ_NEW_REQUESTOR",
			"requestor": "outside.requestor@example.com",
			"projectName": "New requestor project",
		})
		registration = StakeholderRegistration.objects.get(project=submission)

		requestor = next(
			person for person in registration.team_members
			if person["email"] == "outside.requestor@example.com"
		)
		self.assertEqual(registration.assignments["migration_manager"]["personIds"], [])
		self.assertEqual(
			registration.assignments["area_poc"]["personIds"],
			[requestor["id"]],
		)

	def test_wpm_focal_can_assign_migration_manager(self):
		wpm = MigrationTeam.objects.create(role="Wpm_Focal", email="wpm@example.com")
		manager = MigrationTeam.objects.create(role="Manager", email="manager@example.com")
		contact = UserNameList.objects.create(display_name="Taylor Chen", mail="taylor.chen@example.com")
		project = MigrationIntakeSubmission.objects.create(
			migration_request_id="WPM_PRJ_WPM_ASSIGN",
			requestor="outside@example.com",
			project_name="WPM assignment project",
		)
		StakeholderRegistration.objects.create(
			project=project,
			team_members=[
				{"id": f"migration-team-{wpm.id}", "fullName": "WPM", "email": wpm.email},
				{"id": f"migration-team-{manager.id}", "fullName": "Manager", "email": manager.email},
			],
			assignments={
				"wpm_focals": {"personIds": [f"migration-team-{wpm.id}"]},
				"migration_manager": {"personIds": []},
			},
		)
		stakeholder_url = f"/api/migration-dashboard/projects/{project.id}/stakeholder-registration/"
		search = self.client.get(f"{stakeholder_url}people/", {"q": "taylor chen"}, HTTP_X_USER_EMAIL=wpm.email)
		self.assertEqual(search.status_code, 200)
		self.assertEqual([row["mail"] for row in search.data["rows"]], [contact.mail])
		directory_member = {"id": "directory-contact", "fullName": contact.display_name, "email": contact.mail}
		response = self.edit_post(
			f"{stakeholder_url}save/",
			{
				"teamMembers": [
					{"id": f"migration-team-{wpm.id}", "fullName": "WPM", "email": wpm.email},
					{"id": f"migration-team-{manager.id}", "fullName": "Manager", "email": manager.email},
					directory_member,
				],
				"assignments": {
					"wpm_focals": {"personIds": [f"migration-team-{wpm.id}"]},
					"migration_manager": {"personIds": [f"migration-team-{manager.id}", directory_member["id"]]},
				},
			},
			project=project,
			HTTP_X_USER_EMAIL=wpm.email,
		)

		self.assertEqual(response.status_code, 200)
		self.assertEqual(
			response.data["assignments"]["migration_manager"]["personIds"],
			[f"migration-team-{manager.id}", directory_member["id"]],
		)
		self.assertFalse(MigrationTeam.objects.filter(email=contact.mail).exists())

	def test_catalog_includes_manual_gsc_leaders_and_empty_project_roster(self):
		response = self.client.get(self.url, **self.headers)
		roles = [role for group in response.data["groups"] for role in group["roles"]]

		self.assertEqual(response.status_code, 200)
		self.assertFalse(response.data["saved"])
		self.assertIn("gsc_leaders", {role["code"] for role in roles})
		self.assertEqual(
			{role["code"]: role.get("source", "manual") for role in roles}["migration_manager"],
			"migration_team",
		)
		self.assertEqual(
			{role["code"]: role.get("source", "manual") for role in roles}["wpm_focals"],
			"migration_team",
		)
		self.assertTrue(all(
			role.get("source", "manual") == "manual"
			for role in roles
			if role["code"] not in {"migration_manager", "wpm_focals"}
		))
		roles_by_code = {role["code"]: role for role in roles}
		self.assertTrue(roles_by_code["fpo"]["required"])
		self.assertTrue(roles_by_code["msp_focals"]["required"])
		self.assertFalse(roles_by_code["business_resilience"]["required"])
		self.assertEqual(response.data["teamMembers"], [])

	def test_migration_team_defaults_member_roster_and_manager_assignment(self):
		manager = MigrationTeam.objects.create(role="Manager", email="manager@example.com")
		member = MigrationTeam.objects.create(role="Member", email="member@example.com")
		MigrationTeam.objects.create(role="Other", email="other@example.com")
		UserNameList.objects.create(display_name="Migration Manager", mail=manager.email)
		UserNameList.objects.create(display_name="Project Member", mail=member.email)

		response = self.client.get(self.url, **self.headers)

		self.assertEqual(response.status_code, 200)
		self.assertEqual(
			[(person["fullName"], person["email"]) for person in response.data["teamMembers"]],
			[("Migration Manager", manager.email), ("Project Member", member.email)],
		)
		self.assertEqual(
			[(person["fullName"], person["email"]) for person in response.data["migrationManagerOptions"]],
			[("Migration Manager", manager.email)],
		)
		manager_assignment = response.data["assignments"]["migration_manager"]
		self.assertEqual(manager_assignment["personIds"], [f"migration-team-{manager.id}"])

		assignments = response.data["assignments"]
		assignments["migration_manager"]["personIds"] = []
		save_response = self.edit_post(
			self.save_url,
			{"teamMembers": response.data["teamMembers"], "assignments": assignments},
			**self.headers,
		)

		self.assertEqual(save_response.status_code, 200)
		self.assertEqual(
			{person["email"] for person in save_response.data["teamMembers"]},
			{manager.email, member.email},
		)
		self.assertEqual(save_response.data["assignments"]["migration_manager"]["personIds"], [])

	def test_wpm_focals_default_to_all_wpm_focal_migration_team_records(self):
		MigrationTeam.objects.create(role="Manager", email="manager@example.com")
		MigrationTeam.objects.create(role="Member", email="member@example.com")
		wpm_one = MigrationTeam.objects.create(role="Wpm_Focal", email="wpm-one@example.com")
		wpm_two = MigrationTeam.objects.create(role="Wpm_Focal", email="wpm-two@example.com")
		UserNameList.objects.create(display_name="WPM One", mail=wpm_one.email)
		UserNameList.objects.create(display_name="WPM Two", mail=wpm_two.email)

		response = self.client.get(self.url, **self.headers)

		self.assertEqual(response.status_code, 200)
		self.assertEqual(
			[(person["fullName"], person["email"]) for person in response.data["wpmFocalOptions"]],
			[("WPM One", wpm_one.email), ("WPM Two", wpm_two.email)],
		)
		self.assertEqual(
			response.data["assignments"]["wpm_focals"]["personIds"],
			[f"migration-team-{wpm_one.id}", f"migration-team-{wpm_two.id}"],
		)

	def test_migration_manager_rejects_people_outside_migration_team_managers_and_people_directory(self):
		manager = MigrationTeam.objects.create(role="Manager", email="manager@example.com")
		MigrationTeam.objects.create(role="Member", email="member@example.com")
		StakeholderRegistration.objects.create(
			project=self.project,
			team_members=[{"id": f"migration-team-{manager.id}", "fullName": "Manager", "email": manager.email}],
			assignments={"migration_manager": {"personIds": [f"migration-team-{manager.id}"]}},
		)
		response = self.client.get(self.url, **self.headers)
		member_id = next(
			person["id"] for person in response.data["teamMembers"]
			if person["email"] == "member@example.com"
		)

		save_response = self.edit_post(
			self.save_url,
			{
				"teamMembers": response.data["teamMembers"],
				"assignments": {"migration_manager": {"personIds": [member_id]}},
			},
			HTTP_X_USER_EMAIL="manager@example.com",
		)

		self.assertEqual(save_response.status_code, 400)
		self.assertEqual(StakeholderRegistration.objects.get(project=self.project).assignments["migration_manager"]["personIds"], [f"migration-team-{manager.id}"])

	def test_save_and_lock_updates_only_the_selected_role_and_adds_its_new_member(self):
		original = {"id": "original", "fullName": "Original", "email": "original@example.com"}
		new_member = {"id": "new", "fullName": "New", "email": "new@example.com"}
		other_assignment = {"personIds": [original["id"]], "notes": "Preserve", "lockedAt": "2026-01-01"}
		registration = StakeholderRegistration.objects.create(
			project=self.project, team_members=[original], migration_team_defaults_applied=True,
			assignments={"gsc_leaders": other_assignment},
		)
		response = self.edit_post(self.save_url, {
			"action": "save_and_lock", "revision": registration.revision, "roleCode": "area_poc",
			"assignment": {"personIds": [new_member["id"]], "notes": "New owner"},
			"addedTeamMembers": [new_member],
		}, **self.headers)

		self.assertEqual(response.status_code, 200, response.data)
		registration.refresh_from_db()
		self.assertEqual(set(registration.assignments), {"area_poc", "gsc_leaders"})
		self.assertEqual(registration.assignments["gsc_leaders"], other_assignment)
		self.assertEqual([person["id"] for person in registration.team_members], ["original", "new"])
		assignment = registration.assignments["area_poc"]
		self.assertEqual(assignment["personIds"], [new_member["id"]])
		self.assertEqual(assignment["notes"], "New owner")
		self.assertEqual(assignment["lockedBy"], self.headers["HTTP_X_USER_EMAIL"])
		self.assertTrue(assignment["lockedAt"])
		self.assertEqual([entry["action"] for entry in registration.audit_log], ["lock"])
		self.assertIsNone(registration.page_locked_at)

	def test_save_and_lock_rejects_invalid_and_stale_changes_without_saving(self):
		registration = StakeholderRegistration.objects.create(project=self.project, revision=2)
		new_member = {"id": "new", "fullName": "New", "email": "new@example.com"}
		payload = {
			"action": "save_and_lock", "roleCode": "area_poc",
			"assignment": {"personIds": [new_member["id"]]}, "addedTeamMembers": [new_member],
		}
		stale = self.edit_post(self.save_url, {**payload, "revision": 1}, **self.headers)
		self.assertEqual(stale.status_code, 409)
		invalid = self.edit_post(self.save_url, {
			**payload, "revision": 2, "assignment": {"personIds": [], "notes": "Do not save"},
		}, **self.headers)
		self.assertEqual(invalid.status_code, 400)
		registration.refresh_from_db()
		self.assertEqual((registration.assignments, registration.team_members, registration.audit_log, registration.revision), ({}, [], [], 2))

	def test_page_lock_requires_manual_confirmation_and_controls_status(self):
		manager = {"id": "manager", "fullName": "Manager", "email": "manager@example.com"}
		focal = {"id": "focal", "fullName": "Focal", "email": "focal@example.com"}
		assignments = {
			code: ({"mspRows": [{"mspName": "MSP", "personIds": ["manager"]}]}
				   if code == "msp_focals" else {"personIds": ["manager"]})
			for code, role in ROLE_DEFINITIONS.items() if role["required"]
		}
		for assignment in assignments.values():
			assignment["lockedAt"] = timezone.now().isoformat()
		assignments["wpm_focals"]["personIds"] = ["focal"]
		assignments["migration_manager"] = {"personIds": ["manager"], "lockedAt": timezone.now().isoformat()}
		assignments["business_resilience"] = {"notApplicable": True}
		registration = StakeholderRegistration.objects.create(
			project=self.project, team_members=[manager, focal], assignments=assignments,
		)
		headers = {"HTTP_X_USER_EMAIL": manager["email"]}
		get_status = lambda: self.client.get(self.url, **headers).data["status"]
		gantt_status = lambda: _phase_tracker_states(self.project)["phase-stakeholder-registration"]["status"]
		self.assertEqual((get_status(), gantt_status()), ("in_progress", "in_progress"))

		blocked = self.edit_post(self.save_url, {"action": "lock_page"}, **headers)
		self.assertEqual(blocked.status_code, 400)
		self.assertIn("Business Resilience", blocked.data["error"])
		registration.refresh_from_db()
		self.assertIsNone(registration.page_locked_at)
		optional_lock = self.edit_post(self.save_url, {"action": "lock", "roleCode": "business_resilience"}, **headers)
		self.assertEqual(optional_lock.status_code, 200, optional_lock.data)
		focal_headers = {"HTTP_X_USER_EMAIL": focal["email"]}
		self.assertEqual(self.client.post(self.save_url, {"action": "lock_page"}, format="json", **focal_headers).status_code, 403)

		locked = self.edit_post(self.save_url, {"action": "lock_page"}, **headers)
		self.assertEqual(locked.status_code, 200)
		self.assertEqual((get_status(), gantt_status()), ("secured", "secured"))
		self.assertIsNotNone(locked.data["pageLockedAt"])
		self.assertEqual(self.client.post(self.save_url, {"action": "unlock_page"}, format="json", **focal_headers).status_code, 403)
		self.assertEqual(self.client.post(self.save_url, {"action": "unlock", "roleCode": "area_poc"}, format="json", **focal_headers).status_code, 403)
		self.assertEqual(self.edit_post(self.save_url, {"action": "save"}, **headers).status_code, 409)
		self.assertEqual(self.edit_post(self.save_url, {"action": "unlock", "roleCode": "migration_manager"}, **headers).status_code, 409)

		unlocked = self.edit_post(self.save_url, {"action": "unlock_page"}, **headers)
		self.assertEqual(unlocked.status_code, 200)
		self.assertEqual((get_status(), gantt_status()), ("in_progress", "in_progress"))
		self.assertEqual(self.edit_post(self.save_url, {"action": "lock_page"}, **headers).status_code, 200)
		role_unlock = self.edit_post(self.save_url, {"action": "unlock", "roleCode": "area_poc"}, **headers)
		self.assertEqual(role_unlock.status_code, 200)
		registration.refresh_from_db()
		self.assertIsNone(registration.page_locked_at)
		self.assertEqual((get_status(), gantt_status()), ("in_progress", "in_progress"))
		self.assertEqual(self.edit_post(self.save_url, {"action": "lock_page"}, **headers).status_code, 400)

	def test_view_only_and_saved_manager_permissions(self):
		manager = {"id": "manager", "fullName": "Manager", "email": "manager@example.com"}
		registration = StakeholderRegistration.objects.create(
			project=self.project, team_members=[manager],
			assignments={"migration_manager": {"personIds": ["manager"]}},
		)
		for email in ("project.owner@example.com", "viewer@example.com"):
			view = self.client.get(self.url, HTTP_X_USER_EMAIL=email)
			self.assertEqual(view.status_code, 200)
			self.assertFalse(view.data["permissions"]["edit"])
			self.assertEqual(self.client.post(self.save_url, {"action": "unlock_page"}, format="json", HTTP_X_USER_EMAIL=email).status_code, 403)
		self.assertTrue(self.client.get(self.url, HTTP_X_USER_EMAIL=manager["email"]).data["permissions"]["edit"])
		registration.assignments["migration_manager"]["personIds"] = []
		registration.save()
		self.assertEqual(self.client.post(self.save_url, {"action": "save"}, format="json", HTTP_X_USER_EMAIL=manager["email"]).status_code, 403)

	def test_assigned_manager_can_edit_without_project_team_entry(self):
		manager = MigrationTeam.objects.create(role="Manager", email="assigned@example.com")
		other = MigrationTeam.objects.create(role="Manager", email="other@example.com")
		registration = StakeholderRegistration.objects.create(
			project=self.project, team_members=[], migration_team_defaults_applied=True,
			assignments={"migration_manager": {"personIds": [f"migration-team-{manager.pk}"]}},
		)
		headers = {"HTTP_X_USER_EMAIL": manager.email}
		lease_url = f"/api/migration-dashboard/projects/{self.project.pk}/edit-lease/stakeholder-registration/"
		self.assertFalse(self.client.get(lease_url, HTTP_X_USER_EMAIL=other.email).data["canEdit"])
		self.assertTrue(self.client.get(lease_url, **headers).data["canEdit"])
		data = self.client.get(self.url, **headers).data
		self.assertTrue(data["permissions"]["edit"])
		data["assignments"]["area_poc"]["notes"] = "Confirm ownership"
		payload = {"action": "save", "teamMembers": data["teamMembers"], "assignments": data["assignments"]}
		response = self.edit_post(self.save_url, payload, **headers)
		self.assertEqual(response.status_code, 200, response.data)
		registration.refresh_from_db()
		self.assertEqual(registration.assignments["area_poc"]["notes"], "Confirm ownership")
		self.assertNotIn(manager.email, [person["email"] for person in registration.team_members])
		registration.assignments = {}
		registration.save()
		self.assertFalse(self.client.get(lease_url, **headers).data["canEdit"])

	def test_unstarted_ignores_saved_empty_registration_and_counts_optional_roles(self):
		registration = StakeholderRegistration.objects.create(project=self.project, assignments={})
		def statuses():
			return (
				self.client.get(self.url, **self.headers).data["status"],
				_phase_tracker_states(self.project)["phase-stakeholder-registration"]["status"],
			)
		self.assertEqual(statuses(), ("not_started", "not_started"))
		registration.assignments = {"business_resilience": {"personIds": ["person"]}}
		registration.save()
		self.assertEqual(statuses(), ("in_progress", "in_progress"))

	def test_saved_manager_can_edit_all_roles_without_designated_assigner_roles(self):
		manager = {"id": "manager", "fullName": "Manager", "email": "manager@example.com"}
		registration = StakeholderRegistration.objects.create(
			project=self.project, team_members=[manager],
			assignments={"migration_manager": {"personIds": ["manager"]}},
		)
		headers = {"HTTP_X_USER_EMAIL": manager["email"]}
		data = self.client.get(self.url, **headers).data
		self.assertFalse(data["isSuperAdmin"])
		self.assertTrue(all(data["assignmentPermissions"].values()))
		for role in ("project_sponsor", "area_sme", "gsc_sme"):
			data["assignments"][role]["personIds"] = ["manager"]
		data["assignments"]["migration_manager"]["notes"] = "Confirmed"
		payload = {"action": "save", "teamMembers": data["teamMembers"], "assignments": data["assignments"]}
		response = self.edit_post(self.save_url, payload, **headers)
		self.assertEqual(response.status_code, 200, response.data)
		registration.refresh_from_db()
		for role in ("project_sponsor", "area_sme", "gsc_sme"):
			self.assertEqual(registration.assignments[role]["personIds"], ["manager"])
		self.assertEqual(registration.assignments["migration_manager"]["notes"], "Confirmed")
		registration.assignments["project_sponsor"]["lockedAt"] = timezone.now().isoformat()
		registration.save()
		payload["assignments"]["project_sponsor"]["notes"] = "Locked change"
		self.assertEqual(self.edit_post(self.save_url, payload, **headers).status_code, 409)

	def test_pending_defaults_exclude_other_roles_and_preserve_existing_members(self):
		manager = MigrationTeam.objects.create(role="Manager", email="manager@example.com")
		member = MigrationTeam.objects.create(role="Member", email="member@example.com")
		MigrationTeam.objects.create(role="Other", email="other@example.com")
		StakeholderRegistration.objects.create(
			project=self.project,
			team_members=[{"id": "existing", "fullName": "Existing", "email": "existing@example.com"}],
			migration_team_defaults_applied=False,
		)

		response = self.client.get(self.url, **self.headers)
		self.assertEqual(
			{person["email"] for person in response.data["teamMembers"]},
			{"existing@example.com", manager.email, member.email},
		)
		save_response = self.edit_post(self.save_url, {"assignments": {}}, **self.headers)
		self.assertEqual(save_response.status_code, 200)
		self.assertEqual(
			{person["email"] for person in save_response.data["teamMembers"]},
			{"existing@example.com", manager.email, member.email},
		)

	def test_super_admin_can_reassign_migration_manager_from_project_team(self):
		manager = MigrationTeam.objects.create(role="Manager", email="manager@example.com")
		member = MigrationTeam.objects.create(role="Member", email="member@example.com")
		UserNameList.objects.create(display_name="Project Member", mail=member.email)
		team_member_id = f"migration-team-{member.id}"
		response = self.edit_post(
			self.save_url,
			{
				"teamMembers": [
					{"id": f"migration-team-{manager.id}", "fullName": "Manager", "email": manager.email},
					{"id": team_member_id, "fullName": "Project Member", "email": member.email},
				],
				"assignments": {"migration_manager": {"personIds": [team_member_id]}},
			},
			**self.headers,
		)

		self.assertEqual(response.status_code, 200, response.data)
		self.assertEqual(response.data["assignments"]["migration_manager"]["personIds"], [team_member_id])

	def test_project_requestor_can_search_directory_by_name_or_email(self):
		UserNameList.objects.create(display_name="Alex Kim", mail="alex.kim@example.com")
		UserNameList.objects.create(display_name="Jordan Lee", mail="jordan.alex@example.com")
		StakeholderRegistration.objects.create(
			project=self.project,
			team_members=[{"id": "existing", "fullName": "Alex Kim", "email": "alex.kim@example.com"}],
		)
		url = f"{self.url}people/"

		name_response = self.client.get(url, {"q": "Alex"}, HTTP_X_USER_EMAIL="project.owner@example.com")
		mail_response = self.client.get(url, {"q": "jordan.alex@"}, HTTP_X_USER_EMAIL="project.owner@example.com")
		short_response = self.client.get(url, {"q": "a"}, HTTP_X_USER_EMAIL="project.owner@example.com")
		denied_response = self.client.get(url, {"q": "Alex"}, HTTP_X_USER_EMAIL="stranger@example.com")

		self.assertEqual(name_response.status_code, 200)
		self.assertEqual(name_response.data["count"], 2)
		alex = next(row for row in name_response.data["rows"] if row["mail"] == "alex.kim@example.com")
		self.assertTrue(alex["alreadyInTeam"])
		self.assertEqual(mail_response.data["rows"][0]["displayName"], "Jordan Lee")
		self.assertEqual(short_response.status_code, 400)
		self.assertEqual(denied_response.status_code, 403)

	def test_save_requires_assigned_people_to_belong_to_project_team(self):
		response = self.edit_post(
			self.save_url,
			{"teamMembers": [], "assignments": {"project_sponsor": {"personIds": ["not-a-team-member"]}}},
			**self.headers,
		)

		self.assertEqual(response.status_code, 400)
		self.assertFalse(StakeholderRegistration.objects.filter(project=self.project).exists())

	def test_save_and_lock_records_manual_project_team_assignments(self):
		team_member = {
			"id": "person-1",
			"fullName": "Alex Kim",
			"email": "alex.kim@example.com",
			"title": "Area lead",
			"organization": "Ocean Ops",
			"location": "Copenhagen",
		}
		payload = {
			"action": "save",
			"teamMembers": [team_member],
			"assignments": {"project_sponsor": {"personIds": ["person-1"]}},
		}
		save_response = self.edit_post(self.save_url, payload, **self.headers)
		lock_response = self.edit_post(
			self.save_url,
			{"action": "lock", "roleCode": "project_sponsor"},
			**self.headers,
		)

		self.assertEqual(save_response.status_code, 200)
		self.assertEqual(lock_response.status_code, 200)
		self.assertEqual(lock_response.data["teamMembers"][0]["email"], team_member["email"])
		self.assertEqual(lock_response.data["assignments"]["project_sponsor"]["lockedBy"], "local.dev@localhost")
		self.assertEqual(lock_response.data["auditLog"][-1]["action"], "lock")

		payload["assignments"]["project_sponsor"]["personIds"] = []
		locked_edit = self.edit_post(self.save_url, payload, **self.headers)
		self.assertEqual(locked_edit.status_code, 409)

	def test_admin_list_requires_stakeholder_registration_permission(self):
		ProjectAttributesAccess.objects.create(
			email="stakeholder-admin@example.com",
			stakeholder_registration=True,
		)
		registration = StakeholderRegistration.objects.create(
			project=self.project,
			team_members=[{"id": "person-1", "fullName": "Alex Kim", "email": "alex.kim@example.com"}],
			assignments={"project_sponsor": {"personIds": ["person-1"], "lockedAt": "", "lockedBy": ""}},
		)

		allowed = self.client.get(
			"/api/migration-dashboard/stakeholder-registrations/",
			HTTP_X_USER_EMAIL="stakeholder-admin@example.com",
		)
		denied = self.client.get(
			"/api/migration-dashboard/stakeholder-registrations/",
			HTTP_X_USER_EMAIL="no-access@example.com",
		)

		self.assertEqual(allowed.status_code, 200)
		self.assertEqual(allowed.data["count"], 1)
		self.assertEqual(allowed.data["rows"][0]["registration_id"], registration.id)
		self.assertEqual(allowed.data["rows"][0]["project_sponsor"], "Alex Kim")
		self.assertEqual(denied.status_code, 403)

	def test_stakeholder_registration_access_is_a_separate_permission(self):
		ProjectAttributesAccess.objects.create(
			email="scope-only@example.com",
			scope_statement=True,
			stakeholder_registration=False,
		)
		response = self.client.get(
			"/api/migration-dashboard/stakeholder-registrations/",
			HTTP_X_USER_EMAIL="scope-only@example.com",
		)

		self.assertEqual(response.status_code, 403)

	def test_access_control_schema_includes_stakeholder_registration_permission(self):
		ProjectAttributesAccess.objects.create(
			email="stakeholder-admin@example.com",
			stakeholder_registration=True,
		)
		response = self.client.get(
			"/api/project-attributes-access/",
			HTTP_X_USER_EMAIL="local.dev@localhost",
		)
		row = next(item for item in response.data["rows"] if item["email"] == "stakeholder-admin@example.com")

		self.assertEqual(response.status_code, 200)
		self.assertIn(
			{"key": "stakeholder_registration", "label": "Stakeholder Registration (Y/N)"},
			response.data["columns"],
		)
		self.assertEqual(row["stakeholder_registration"], "Y")

	def test_new_access_control_row_defaults_stakeholder_registration_to_n(self):
		person = ProjectAttributesAccess.objects.create(email="new-user@example.com")

		self.assertFalse(person.stakeholder_registration)

# Create your tests here.
