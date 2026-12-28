from unittest.mock import patch

from django.db import IntegrityError, connection
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from api.models import ProjectAttributesAccess, ServiceCatalogue


class ServiceCatalogueAccessTestCase(TestCase):
    def setUp(self):
        email = "catalogue-editor@example.com"
        ProjectAttributesAccess.objects.create(email=email, service_catalogue=True)
        self.client = APIClient()
        self.client.credentials(HTTP_X_USER_EMAIL=email)


class ServiceCatalogueSearchTests(ServiceCatalogueAccessTestCase):
    @classmethod
    def setUpTestData(cls):
        ServiceCatalogue.objects.all().delete()
        cls.first = ServiceCatalogue.objects.create(catalogue="Ocean", product="Cargo", l4="Book")
        cls.second = ServiceCatalogue.objects.create(catalogue="Express", product="Cargo", l4="Book")
        ServiceCatalogue.objects.create(catalogue="Ocean", product="Cargo", l4="Amend")
        ServiceCatalogue.objects.create(catalogue="Ocean", product="Parcel", l4="Book")
        ServiceCatalogue.objects.create(catalogue="Air", product="Cargo", l4="Book")
        ServiceCatalogue.objects.create(catalogue="Draft")

    def test_options_are_distinct_and_do_not_return_table_rows(self):
        response = self.client.get(reverse("service-catalogue-filters"))
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data, {"options": {
            "catalogue": ["Air", "Draft", "Express", "Ocean"],
            "product": ["Cargo", "Parcel"],
            "l1": [],
            "l2": [],
            "l3": [],
            "l4": ["Amend", "Book"],
        }})

    def test_search_matches_any_value_per_column_and_all_filtered_columns(self):
        response = self.client.post(reverse("service-catalogue-list"), {
            "filters": {"catalogue": ["Ocean", "Express"], "product": ["Cargo"], "l4": ["Book"], "l1": []}
        }, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["count"], 2)
        self.assertEqual([row["id"] for row in response.data["rows"]], [self.first.pk, self.second.pk])

    def test_all_and_no_results(self):
        url = reverse("service-catalogue-list")
        response = self.client.post(url, {"filters": {"l4": []}}, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["count"], 6)

        response = self.client.post(url, {"filters": {"l4": ["Unknown action"]}}, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["rows"], [])

    def test_invalid_filters_and_access_are_rejected(self):
        url = reverse("service-catalogue-list")
        response = self.client.post(url, {"filters": {"customer": ["ACME"]}}, format="json")
        self.assertEqual(response.status_code, 400, response.data)
        self.assertEqual(APIClient().get(reverse("service-catalogue-filters")).status_code, 401)
        self.assertEqual(APIClient().post(url, {"filters": {}}, format="json").status_code, 401)


class ServiceCatalogueSaveTests(ServiceCatalogueAccessTestCase):
    def setUp(self):
        super().setUp()
        self.url = reverse("service-catalogue-save")

    def test_saves_partially_filled_new_row_and_can_edit_it(self):
        response = self.client.post(
            self.url, {"uniqueData": [{"id": None, "catalogue": "TEST"}]}, format="json"
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["created_count"], 1)
        row = ServiceCatalogue.objects.get(pk=response.data["created_ids"][0])
        self.assertEqual(row.catalogue, "TEST")
        self.assertEqual(row.product, "")

        response = self.client.post(
            self.url,
            {"uniqueData": [{"id": row.pk, "catalogue": "TEST", "product": "General Ocean"}]},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["updated_ids"], [row.pk])
        row.refresh_from_db()
        self.assertEqual(row.product, "General Ocean")

    def test_returns_an_error_message_the_grid_can_display(self):
        response = self.client.post(
            self.url, {"uniqueData": [{"id": -1, "catalogue": "TEST"}]}, format="json"
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["error"], "Record not found.")

    def test_saves_new_rows_when_legacy_columns_require_values(self):
        # Reproduce the production schema: the extra columns are NOT NULL with no defaults.
        ServiceCatalogue.objects.all().delete()
        table = connection.ops.quote_name(ServiceCatalogue._meta.db_table)
        with connection.cursor() as cursor:
            cursor.execute(f"ALTER TABLE {table} ADD direction varchar(16) NOT NULL")
            cursor.execute(f"ALTER TABLE {table} ADD average_handle_time varchar(64) NOT NULL")
            cursor.execute(f"ALTER TABLE {table} ADD task_name varchar(255) NOT NULL")

        response = self.client.post(
            self.url,
            {"uniqueData": [{"id": None, "catalogue": "TEST"}, {"id": None, "l4": "Test activity"}]},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["created_count"], 2)
        first_id, second_id = response.data["created_ids"]

        with connection.cursor() as cursor:
            cursor.execute(
                f"SELECT catalogue, direction, average_handle_time, task_name FROM {table} WHERE id = %s",
                [first_id],
            )
            self.assertEqual(tuple(cursor.fetchone()), ("TEST", "", "", ""))
            cursor.execute(f"SELECT l4, task_name FROM {table} WHERE id = %s", [second_id])
            self.assertEqual(tuple(cursor.fetchone()), ("Test activity", "Test activity"))


class ServiceCatalogueBatchUploadTests(ServiceCatalogueAccessTestCase):
    def setUp(self):
        super().setUp()
        self.url = reverse("service-catalogue-batch-upload")

    def test_upload_appends_without_modifying_existing_rows(self):
        existing = ServiceCatalogue.objects.create(catalogue="Upload Ocean", product="Original")
        response = self.client.post(self.url, {"rows": [
            {"catalogue": "Upload Ocean", "product": "New"},
            {"catalogue": " Upload Air "},
        ]}, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data, {"created_count": 2})
        existing.refresh_from_db()
        self.assertEqual(existing.product, "Original")
        self.assertTrue(ServiceCatalogue.objects.filter(catalogue="Upload Ocean", product="New").exists())
        self.assertTrue(ServiceCatalogue.objects.filter(catalogue="Upload Air", product="").exists())

    def test_invalid_row_blocks_the_entire_batch(self):
        for invalid in ({"id": 1}, {"catalogue": " "}, {"l4": "🚢" * 128}, {"product": False}):
            with self.subTest(invalid=invalid):
                response = self.client.post(
                    self.url, {"rows": [{"catalogue": "Upload Valid"}, invalid]}, format="json"
                )
                self.assertEqual(response.status_code, 400, response.data)
                self.assertEqual(response.data["index"], 1)
                self.assertFalse(ServiceCatalogue.objects.filter(catalogue="Upload Valid").exists())
        self.assertEqual(APIClient().post(self.url, {"rows": []}, format="json").status_code, 401)

    def test_database_failure_rolls_back_inserted_rows(self):
        def fail_after_first(rows):
            ServiceCatalogue.objects.create(**rows[0])
            raise IntegrityError("simulated batch failure")

        with patch("api.views.service_catalogue_crud.append_catalogue_rows", side_effect=fail_after_first):
            with self.assertLogs("api.views.service_catalogue_crud", level="ERROR"):
                response = self.client.post(self.url, {"rows": [{"catalogue": "Upload Rollback"}]}, format="json")
        self.assertEqual(response.status_code, 500, response.data)
        self.assertFalse(ServiceCatalogue.objects.filter(catalogue="Upload Rollback").exists())
