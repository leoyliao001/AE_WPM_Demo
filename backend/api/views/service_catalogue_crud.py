"""
Service Catalogue CRUD — create / update / delete for Handsontable edits.

Endpoints:
  POST   /api/service-catalogue/data/         body: { "uniqueData": [ {...}, ... ] }
  DELETE /api/service-catalogue/data/delete/  body: { "removedIds": [1, 2, ...] }
"""

import logging

from django.db import DatabaseError, transaction
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from api.models import ServiceCatalogue
from api.permissions.attributes_access import require_attributes_access
from api.services.service_catalogue import append_catalogue_rows, create_catalogue_row
from api.views.service_catalogue import ALL_FIELDS

logger = logging.getLogger(__name__)
WRITABLE_FIELDS = [key for key, _label in ALL_FIELDS]
MAX_UPLOAD_ROWS = 2000
UPLOAD_FIELD_LIMITS = {key: ServiceCatalogue._meta.get_field(key).max_length for key in WRITABLE_FIELDS}


def _normalize_value(value) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _extract_payload(item: dict) -> dict:
    return {field: _normalize_value(item.get(field)) for field in WRITABLE_FIELDS}


def _is_new_record(record_id) -> bool:
    return record_id is None or record_id == "" or record_id is False


@api_view(["POST"])
@require_attributes_access("service_catalogue")
def batch_upload_service_catalogue(request):
    rows = request.data.get("rows") if isinstance(request.data, dict) else None
    if not isinstance(rows, list) or not 1 <= len(rows) <= MAX_UPLOAD_ROWS:
        return Response(
            {"error": f"Upload between 1 and {MAX_UPLOAD_ROWS:,} rows."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    payloads = []
    for index, row in enumerate(rows):
        if not isinstance(row, dict) or row.keys() - UPLOAD_FIELD_LIMITS.keys():
            message = "Only Service Catalogue template columns are allowed."
        else:
            message = ""
            payload = {}
            for key, label in ALL_FIELDS:
                value = row.get(key, "")
                if not isinstance(value, str) or "\x00" in value:
                    message = f"{label} must contain valid text."
                    break
                value = value.strip()
                # SQL Server nvarchar sizes are measured in UTF-16 code units.
                if len(value.encode("utf-16-le", errors="surrogatepass")) // 2 > UPLOAD_FIELD_LIMITS[key]:
                    message = f"{label} exceeds {UPLOAD_FIELD_LIMITS[key]} characters."
                    break
                payload[key] = value
            if not message and not any(payload.values()):
                message = "Enter a value in at least one column."
        if message:
            return Response({"error": message, "index": index}, status=status.HTTP_400_BAD_REQUEST)
        payloads.append(payload)

    try:
        with transaction.atomic():
            append_catalogue_rows(payloads)
    except DatabaseError:
        logger.exception("Could not append Service Catalogue upload (%s rows)", len(payloads))
        return Response(
            {"error": "The upload could not be saved. No rows were added."},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )
    return Response({"created_count": len(payloads)}, status=status.HTTP_201_CREATED)


@api_view(["POST"])
@require_attributes_access("service_catalogue")
def save_service_catalogue(request):
    unique_data = request.data.get("uniqueData")
    if not isinstance(unique_data, list) or len(unique_data) == 0:
        return Response(
            {"error": "uniqueData must be a non-empty list."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    created_ids: list[int] = []
    updated_ids: list[int] = []
    errors: list[dict] = []

    for index, item in enumerate(unique_data):
        if not isinstance(item, dict):
            errors.append({"index": index, "error": "Row must be an object."})
            continue

        record_id = item.get("id")
        payload = _extract_payload(item)
        pk = None
        if not _is_new_record(record_id):
            try:
                pk = int(record_id)
            except (TypeError, ValueError):
                errors.append({"id": record_id, "error": "Invalid record ID."})
                continue

        try:
            if pk is None:
                created_ids.append(create_catalogue_row(payload))
            else:
                obj = ServiceCatalogue.objects.get(pk=pk)
                for field, value in payload.items():
                    setattr(obj, field, value)
                obj.save(update_fields=WRITABLE_FIELDS)
                updated_ids.append(obj.id)
        except ServiceCatalogue.DoesNotExist:
            errors.append({"id": record_id, "error": "Record not found."})
        except DatabaseError:
            logger.exception("Could not save Service Catalogue row at batch index %s", index)
            errors.append({"id": record_id, "error": "Database could not save the row."})

    success_count = len(created_ids) + len(updated_ids)
    result_status = "success" if not errors else ("partial_success" if success_count else "error")
    http_status = status.HTTP_200_OK if success_count else status.HTTP_400_BAD_REQUEST

    return Response(
        {
            "status": result_status,
            "success_count": success_count,
            "created_count": len(created_ids),
            "updated_count": len(updated_ids),
            "created_ids": created_ids,
            "updated_ids": updated_ids,
            "error_count": len(errors),
            "errors": errors,
            **({"error": errors[0]["error"]} if errors and not success_count else {}),
        },
        status=http_status,
    )


@api_view(["DELETE"])
@require_attributes_access("service_catalogue")
def delete_service_catalogue(request):
    removed_ids = request.data.get("removedIds")
    if not isinstance(removed_ids, list) or len(removed_ids) == 0:
        return Response(
            {"error": "removedIds must be a non-empty list."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    deleted_ids: list[int] = []
    errors: list[dict] = []

    for record_id in removed_ids:
        try:
            pk = int(record_id)
            deleted, _ = ServiceCatalogue.objects.filter(pk=pk).delete()
            if deleted:
                deleted_ids.append(pk)
            else:
                errors.append({"id": record_id, "error": "Record not found."})
        except (TypeError, ValueError) as exc:
            errors.append({"id": record_id, "error": f"Invalid id: {exc}"})
        except Exception as exc:  # noqa: BLE001
            errors.append({"id": record_id, "error": str(exc)})

    success_count = len(deleted_ids)
    http_status = status.HTTP_200_OK if success_count else status.HTTP_400_BAD_REQUEST

    return Response(
        {
            "status": "success" if not errors else ("partial_success" if success_count else "error"),
            "deleted_count": success_count,
            "deleted_ids": deleted_ids,
            "error_count": len(errors),
            "errors": errors,
        },
        status=http_status,
    )
