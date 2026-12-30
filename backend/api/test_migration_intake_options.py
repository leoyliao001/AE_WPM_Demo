from django.test import TestCase
from rest_framework.test import APIClient

from api.models import MigrationIntakeOption, ProjectAttributesAccess


class MigrationIntakeOptionsTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.url = "/api/migration-intake/options/"
        self.admin_url = self.url + "admin/"
        ProjectAttributesAccess.objects.create(email="admin@example.com", is_super_admin=True)

    def admin_client(self):
        client = APIClient()
        client.credentials(HTTP_X_USER_EMAIL="admin@example.com")
        return client

    def test_public_catalogue_preserves_intake_relationships_and_languages(self):
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertIn("GCA", response.data["regionAreaMapping"]["APA"])
        self.assertIn("China", response.data["areaCountryMapping"]["GCA"])
        self.assertIn("Chengdu", response.data["areaLocationMapping"]["GCA"]["supportingSites"])
        self.assertIn("General Ocean", response.data["functionProductMapping"]["OTC (Order to Cash)"])
        self.assertIn("English", response.data["languageOptions"])
        self.assertIn("1:1 Transfer", [item["label"] for item in response.data["migrationTypes"]])

    def test_only_super_admin_can_list_or_change_catalogue(self):
        self.assertEqual(self.client.get(self.admin_url).status_code, 401)
        denied = APIClient()
        denied.credentials(HTTP_X_USER_EMAIL="viewer@example.com")
        self.assertEqual(denied.get(self.admin_url).status_code, 403)
        self.assertEqual(denied.post(self.admin_url, {"action": "save"}).status_code, 403)

    def test_create_program_and_soft_delete_hides_it_from_public_catalogue(self):
        client = self.admin_client()
        response = client.post(self.admin_url, {
            "action": "save",
            "revision": 0,
            "category": MigrationIntakeOption.Category.PROGRAM,
            "value": "Regional Transformation",
            "label": "Regional Transformation",
            "parentValue": "",
            "isActive": True,
            "sortOrder": 0,
        }, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        row = response.data["row"]
        self.assertIn({"value": "Regional Transformation", "label": "Regional Transformation"},
                      client.get(self.url).data["programs"])

        deleted = client.post(self.admin_url, {
            "action": "delete", "id": row["id"], "revision": row["revision"],
        }, format="json")
        self.assertEqual(deleted.status_code, 200, deleted.data)
        self.assertFalse(deleted.data["row"]["isActive"])
        self.assertNotIn({"value": "Regional Transformation", "label": "Regional Transformation"},
                         client.get(self.url).data["programs"])

    def test_active_children_block_parent_deactivation_and_stale_edits_conflict(self):
        client = self.admin_client()
        region = MigrationIntakeOption.objects.get(
            category=MigrationIntakeOption.Category.REGION, value="APA",
        )
        child = MigrationIntakeOption.objects.get(
            category=MigrationIntakeOption.Category.AREA,
            value="GCA",
            parent_value="APA",
        )
        blocked = client.post(self.admin_url, {
            "action": "delete", "id": region.pk, "revision": region.revision,
        }, format="json")
        self.assertEqual(blocked.status_code, 409)

        stale = client.post(self.admin_url, {
            "action": "save",
            "id": child.pk,
            "revision": child.revision + 1,
            "category": child.category,
            "value": child.value,
            "label": child.label,
            "parentValue": child.parent_value,
            "isActive": child.is_active,
            "sortOrder": child.sort_order,
        }, format="json")
        self.assertEqual(stale.status_code, 409)

    def test_parent_relationship_is_required_for_child_options(self):
        client = self.admin_client()
        response = client.post(self.admin_url, {
            "action": "save",
            "revision": 0,
            "category": MigrationIntakeOption.Category.PRODUCT,
            "value": "New product",
            "label": "New product",
            "parentValue": "",
            "isActive": True,
            "sortOrder": 0,
        }, format="json")
        self.assertEqual(response.status_code, 400)

    def test_group_save_renames_parent_and_updates_children_in_one_change(self):
        client = self.admin_client()
        group_categories = {
            MigrationIntakeOption.Category.REGION,
            MigrationIntakeOption.Category.AREA,
            MigrationIntakeOption.Category.COUNTRY,
            MigrationIntakeOption.Category.DEFAULT_SITE,
        }
        existing = list(MigrationIntakeOption.objects.filter(category__in=group_categories))
        removed_country = next(
            row for row in existing
            if row.category == MigrationIntakeOption.Category.COUNTRY and row.value == "China"
        )
        options = []
        for row in existing:
            if row.pk == removed_country.pk:
                continue
            text = "APAC" if row.category == MigrationIntakeOption.Category.REGION and row.value == "APA" else row.value
            parent_value = "APAC" if row.category == MigrationIntakeOption.Category.AREA and row.parent_value == "APA" else row.parent_value
            options.append({
                "id": row.pk,
                "revision": row.revision,
                "category": row.category,
                "text": text,
                "parentValue": parent_value,
            })

        response = client.post(self.admin_url, {
            "action": "save_group",
            "group": "geography",
            "knownRows": [{"id": row.pk, "revision": row.revision} for row in existing],
            "options": options,
        }, format="json")

        self.assertEqual(response.status_code, 200, response.data)
        region = next(row for row in existing if row.category == MigrationIntakeOption.Category.REGION and row.value == "APA")
        region.refresh_from_db()
        self.assertEqual(region.value, "APAC")
        area = next(row for row in existing if row.category == MigrationIntakeOption.Category.AREA and row.value == "GCA")
        area.refresh_from_db()
        self.assertEqual(area.parent_value, "APAC")
        removed_country.refresh_from_db()
        self.assertFalse(removed_country.is_active)

    def test_group_save_rejects_children_without_a_submitted_parent(self):
        client = self.admin_client()
        categories = {
            MigrationIntakeOption.Category.REGION,
            MigrationIntakeOption.Category.AREA,
            MigrationIntakeOption.Category.COUNTRY,
            MigrationIntakeOption.Category.DEFAULT_SITE,
        }
        existing = list(MigrationIntakeOption.objects.filter(category__in=categories))
        options = [{
            "id": row.pk,
            "revision": row.revision,
            "category": row.category,
            "text": row.value,
            "parentValue": row.parent_value,
        } for row in existing if row.category != MigrationIntakeOption.Category.REGION]

        response = client.post(self.admin_url, {
            "action": "save_group",
            "group": "geography",
            "knownRows": [{"id": row.pk, "revision": row.revision} for row in existing],
            "options": options,
        }, format="json")

        self.assertEqual(response.status_code, 400)
        self.assertTrue(MigrationIntakeOption.objects.filter(
            category=MigrationIntakeOption.Category.REGION, value="APA", is_active=True,
        ).exists())

    def test_function_and_product_group_saves_as_one_unit(self):
        client = self.admin_client()
        categories = {
            MigrationIntakeOption.Category.FUNCTION,
            MigrationIntakeOption.Category.PRODUCT,
        }
        existing = list(MigrationIntakeOption.objects.filter(category__in=categories))
        options = []
        for row in existing:
            text = "Finance Operations" if row.category == MigrationIntakeOption.Category.FUNCTION and row.value == "OTC (Order to Cash)" else row.value
            parent_value = "Finance Operations" if row.category == MigrationIntakeOption.Category.PRODUCT and row.parent_value == "OTC (Order to Cash)" else row.parent_value
            options.append({
                "id": row.pk,
                "revision": row.revision,
                "category": row.category,
                "text": text,
                "parentValue": parent_value,
            })

        response = client.post(self.admin_url, {
            "action": "save_group",
            "group": "functions",
            "knownRows": [{"id": row.pk, "revision": row.revision} for row in existing],
            "options": options,
        }, format="json")

        self.assertEqual(response.status_code, 200, response.data)
        self.assertTrue(MigrationIntakeOption.objects.filter(
            category=MigrationIntakeOption.Category.PRODUCT,
            value="General Ocean",
            parent_value="Finance Operations",
            is_active=True,
        ).exists())

    def test_independent_group_keeps_migration_type_code_and_adds_program_text(self):
        client = self.admin_client()
        categories = {
            MigrationIntakeOption.Category.MIGRATION_TYPE,
            MigrationIntakeOption.Category.PROGRAM,
            MigrationIntakeOption.Category.CUSTOM_SITE,
            MigrationIntakeOption.Category.LANGUAGE,
        }
        existing = list(MigrationIntakeOption.objects.filter(category__in=categories))
        options = [{
            "id": row.pk,
            "revision": row.revision,
            "category": row.category,
            "text": row.label if row.category == MigrationIntakeOption.Category.MIGRATION_TYPE else row.value,
            "parentValue": "",
        } for row in existing]
        options.append({
            "id": None,
            "revision": 0,
            "category": MigrationIntakeOption.Category.PROGRAM,
            "text": "New business program",
            "parentValue": "",
        })

        response = client.post(self.admin_url, {
            "action": "save_group",
            "group": "independent",
            "knownRows": [{"id": row.pk, "revision": row.revision} for row in existing],
            "options": options,
        }, format="json")

        self.assertEqual(response.status_code, 200, response.data)
        self.assertTrue(MigrationIntakeOption.objects.filter(
            category=MigrationIntakeOption.Category.PROGRAM,
            value="New business program",
            is_active=True,
        ).exists())
        self.assertTrue(MigrationIntakeOption.objects.filter(
            category=MigrationIntakeOption.Category.MIGRATION_TYPE,
            value="1:1-transfer",
            label="1:1 Transfer",
            is_active=True,
        ).exists())
