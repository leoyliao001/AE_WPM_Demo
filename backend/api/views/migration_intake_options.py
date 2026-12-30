from collections import defaultdict
from uuid import uuid4

from django.db import IntegrityError, transaction
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from api.models import MigrationIntakeOption
from api.permissions.attributes_access import get_request_email, is_super_admin
from api.services.intake_options import PARENT_CATEGORIES, get_intake_options


CHILD_CATEGORIES = {
    MigrationIntakeOption.Category.REGION: (MigrationIntakeOption.Category.AREA,),
    MigrationIntakeOption.Category.AREA: (
        MigrationIntakeOption.Category.COUNTRY,
        MigrationIntakeOption.Category.DEFAULT_SITE,
    ),
    MigrationIntakeOption.Category.FUNCTION: (MigrationIntakeOption.Category.PRODUCT,),
}
OPTION_GROUPS = {
    "geography": {
        MigrationIntakeOption.Category.REGION,
        MigrationIntakeOption.Category.AREA,
        MigrationIntakeOption.Category.COUNTRY,
        MigrationIntakeOption.Category.DEFAULT_SITE,
    },
    "functions": {
        MigrationIntakeOption.Category.FUNCTION,
        MigrationIntakeOption.Category.PRODUCT,
    },
    "independent": {
        MigrationIntakeOption.Category.MIGRATION_TYPE,
        MigrationIntakeOption.Category.PROGRAM,
        MigrationIntakeOption.Category.CUSTOM_SITE,
        MigrationIntakeOption.Category.LANGUAGE,
    },
}


def _admin_denied(request):
    email = get_request_email(request)
    if not email:
        return Response({"error": "Sign in required."}, status=status.HTTP_401_UNAUTHORIZED)
    if not is_super_admin(email):
        return Response({"error": "Only a Super Admin can maintain Migration Intake options."}, status=status.HTTP_403_FORBIDDEN)
    return None


def _serialize_option(option):
    return {
        "id": option.pk,
        "category": option.category,
        "value": option.value,
        "label": option.label,
        "parentValue": option.parent_value,
        "isActive": option.is_active,
        "sortOrder": option.sort_order,
        "revision": option.revision,
        "updatedBy": option.updated_by,
        "updatedAt": option.updated_at.isoformat(),
    }


def _save_option_group(request, payload):
    group = payload.get("group")
    categories = OPTION_GROUPS.get(group)
    if categories is None:
        return Response({"error": "Choose a supported option group."}, status=status.HTTP_400_BAD_REQUEST)
    known_rows = payload.get("knownRows")
    items = payload.get("options")
    if not isinstance(known_rows, list) or not isinstance(items, list):
        return Response({"error": "The option group data is incomplete."}, status=status.HTTP_400_BAD_REQUEST)

    expected_revisions = {}
    for known in known_rows:
        if (
            not isinstance(known, dict)
            or type(known.get("id")) is not int
            or type(known.get("revision")) is not int
            or known["id"] in expected_revisions
        ):
            return Response({"error": "The option group version data is invalid."}, status=status.HTTP_400_BAD_REQUEST)
        expected_revisions[known["id"]] = known["revision"]

    with transaction.atomic():
        existing_rows = list(
            MigrationIntakeOption.objects.select_for_update().filter(category__in=categories)
        )
        current_revisions = {row.pk: row.revision for row in existing_rows}
        if current_revisions != expected_revisions:
            return Response({"error": "These options changed while you were editing. Reload and try again."}, status=status.HTTP_409_CONFLICT)

        rows_by_id = {row.pk: row for row in existing_rows}
        rows_by_key = {
            (row.category, row.parent_value, row.value): row
            for row in existing_rows
        }
        prepared = []
        seen_ids = set()
        seen_keys = set()
        seen_texts = set()
        sort_orders = defaultdict(int)
        for item in items:
            if not isinstance(item, dict):
                return Response({"error": "Each option must be a text entry."}, status=status.HTTP_400_BAD_REQUEST)
            category = item.get("category")
            if category not in categories:
                return Response({"error": "The option group contains an unsupported choice."}, status=status.HTTP_400_BAD_REQUEST)

            option_id = item.get("id")
            if option_id is not None:
                if type(option_id) is not int or option_id in seen_ids:
                    return Response({"error": "An option entry is duplicated or invalid."}, status=status.HTTP_400_BAD_REQUEST)
                option = rows_by_id.get(option_id)
                if option is None or option.category != category:
                    return Response({"error": "An option entry changed. Reload and try again."}, status=status.HTTP_409_CONFLICT)
                if item.get("revision") != option.revision:
                    return Response({"error": "An option entry changed. Reload and try again."}, status=status.HTTP_409_CONFLICT)
                seen_ids.add(option_id)
            else:
                option = None

            text = item.get("text")
            if not isinstance(text, str) or not text.strip() or len(text.strip()) > 255:
                return Response({"error": "Option text must contain 1 to 255 characters."}, status=status.HTTP_400_BAD_REQUEST)
            text = text.strip()
            parent_value = item.get("parentValue", "")
            if not isinstance(parent_value, str) or len(parent_value) > 255:
                return Response({"error": "An option has an invalid parent."}, status=status.HTTP_400_BAD_REQUEST)
            parent_value = parent_value.strip()
            expected_parent = PARENT_CATEGORIES.get(category)
            if expected_parent and not parent_value:
                return Response({"error": "Every related option must have a parent."}, status=status.HTTP_400_BAD_REQUEST)
            if not expected_parent and parent_value:
                return Response({"error": "This option cannot have a parent."}, status=status.HTTP_400_BAD_REQUEST)

            if category == MigrationIntakeOption.Category.MIGRATION_TYPE:
                value = option.value if option else f"managed-{uuid4().hex}"
                if option is None:
                    option = next((
                        row for row in existing_rows
                        if row.category == category and row.label == text and not row.is_active
                    ), None)
                    if option:
                        value = option.value
                label = text
            else:
                value = text
                label = text
            key = (category, parent_value, value)
            text_key = (category, parent_value, text)
            if key in seen_keys or text_key in seen_texts:
                return Response({"error": "Option text must be unique within its group."}, status=status.HTTP_400_BAD_REQUEST)
            seen_keys.add(key)
            seen_texts.add(text_key)
            parent_key = (expected_parent, parent_value) if expected_parent else None
            prepared.append({
                "option": option,
                "category": category,
                "value": value,
                "label": label,
                "parent_value": parent_value,
                "parent_key": parent_key,
                "sort_order": sort_orders[(category, parent_value)],
            })
            sort_orders[(category, parent_value)] += 1

        submitted_keys = {(item["category"], item["value"]) for item in prepared}
        for item in prepared:
            if item["parent_key"] and item["parent_key"] not in submitted_keys:
                return Response({"error": "Keep each child choice with its parent or remove it from this group."}, status=status.HTTP_400_BAD_REQUEST)

        claimed_ids = {item["option"].pk for item in prepared if item["option"]}
        for item in prepared:
            current = item["option"]
            matching = rows_by_key.get((
                item["category"], item["parent_value"], item["value"],
            ))
            if current and matching and matching.pk != current.pk:
                return Response({"error": "That text already exists in this group. Choose a different value."}, status=status.HTTP_409_CONFLICT)
            if not current and matching:
                if matching.pk in claimed_ids:
                    return Response({"error": "Option text must be unique within its group."}, status=status.HTTP_400_BAD_REQUEST)
                item["option"] = matching
                claimed_ids.add(matching.pk)

        actor = get_request_email(request)
        try:
            with transaction.atomic():
                for item in prepared:
                    option = item["option"]
                    if option is None:
                        option = MigrationIntakeOption(
                            category=item["category"],
                            revision=0,
                        )
                    changed = (
                        option.value != item["value"]
                        or option.label != item["label"]
                        or option.parent_value != item["parent_value"]
                        or not option.is_active
                        or option.sort_order != item["sort_order"]
                    )
                    option.value = item["value"]
                    option.label = item["label"]
                    option.parent_value = item["parent_value"]
                    option.is_active = True
                    option.sort_order = item["sort_order"]
                    if changed:
                        option.revision += 1
                        option.updated_by = actor
                    option.save()
                    item["option"] = option

                active_ids = {item["option"].pk for item in prepared}
                for option in existing_rows:
                    if option.is_active and option.pk not in active_ids:
                        option.is_active = False
                        option.revision += 1
                        option.updated_by = actor
                        option.save(update_fields=["is_active", "revision", "updated_by", "updated_at"])
        except IntegrityError:
            return Response({"error": "Some option text is already used in this group. Reload and resolve the duplicate."}, status=status.HTTP_409_CONFLICT)
    return Response({"ok": True})


@api_view(["GET"])
def public_intake_options(_request):
    return Response(get_intake_options())


@api_view(["GET", "POST"])
def maintain_intake_options(request):
    if denied := _admin_denied(request):
        return denied
    if request.method == "GET":
        rows = MigrationIntakeOption.objects.order_by(
            "category", "parent_value", "sort_order", "value",
        )
        return Response({
            "rows": [_serialize_option(row) for row in rows],
            "categories": [
                {"value": value, "label": label}
                for value, label in MigrationIntakeOption.Category.choices
            ],
        })

    payload = request.data
    if not isinstance(payload, dict):
        return Response({"error": "Request body must be an object."}, status=status.HTTP_400_BAD_REQUEST)
    action = payload.get("action")
    if action == "save_group":
        return _save_option_group(request, payload)
    if action not in {"save", "delete"}:
        return Response({"error": "Action must be save, delete or save_group."}, status=status.HTTP_400_BAD_REQUEST)
    option_id = payload.get("id")
    if option_id is not None and type(option_id) is not int:
        return Response({"error": "Option id must be an integer."}, status=status.HTTP_400_BAD_REQUEST)
    revision = payload.get("revision")
    if type(revision) is not int:
        return Response({"error": "A valid option revision is required."}, status=status.HTTP_400_BAD_REQUEST)

    with transaction.atomic():
        option = MigrationIntakeOption.objects.select_for_update().filter(pk=option_id).first() if option_id else None
        if option_id and option is None:
            return Response({"error": "Option not found."}, status=status.HTTP_404_NOT_FOUND)
        if revision != (option.revision if option else 0):
            return Response({"error": "This option has changed. Reload before saving."}, status=status.HTTP_409_CONFLICT)
        if action == "delete":
            if option is None:
                return Response({"error": "Option not found."}, status=status.HTTP_404_NOT_FOUND)
            child_categories = CHILD_CATEGORIES.get(option.category, ())
            if child_categories and MigrationIntakeOption.objects.filter(
                category__in=child_categories,
                parent_value=option.value,
                is_active=True,
            ).exists():
                return Response({
                    "error": "Active dependent options exist. Move or deactivate those child options first.",
                }, status=status.HTTP_409_CONFLICT)
            option.is_active = False
            option.revision += 1
            option.updated_by = get_request_email(request)
            option.save(update_fields=["is_active", "revision", "updated_by", "updated_at"])
            return Response({"row": _serialize_option(option)})

        category = payload.get("category")
        allowed_categories = {value for value, _label in MigrationIntakeOption.Category.choices}
        if option and category != option.category:
            return Response({"error": "An option's category cannot be changed."}, status=status.HTTP_400_BAD_REQUEST)
        if category not in allowed_categories:
            return Response({"error": "Choose a supported option category."}, status=status.HTTP_400_BAD_REQUEST)
        value = payload.get("value")
        label = payload.get("label")
        parent_value = payload.get("parentValue", "")
        is_active = payload.get("isActive", True)
        sort_order = payload.get("sortOrder", 0)
        for field, raw in (("value", value), ("label", label), ("parentValue", parent_value)):
            if not isinstance(raw, str) or len(raw) > 255 or (field != "parentValue" and not raw.strip()):
                return Response({"error": f"{field} must be a non-empty string of at most 255 characters."}, status=status.HTTP_400_BAD_REQUEST)
        value = value.strip()
        label = label.strip()
        parent_value = parent_value.strip()
        if type(is_active) is not bool:
            return Response({"error": "isActive must be true or false."}, status=status.HTTP_400_BAD_REQUEST)
        if type(sort_order) is not int or sort_order < 0:
            return Response({"error": "sortOrder must be a non-negative integer."}, status=status.HTTP_400_BAD_REQUEST)

        expected_parent = PARENT_CATEGORIES.get(category)
        if expected_parent:
            if not parent_value:
                return Response({"error": "Select a parent option for this category."}, status=status.HTTP_400_BAD_REQUEST)
            parent_exists = MigrationIntakeOption.objects.filter(
                category=expected_parent,
                value=parent_value,
                is_active=True,
            ).exists()
            if not parent_exists:
                return Response({"error": "The selected parent option is unavailable."}, status=status.HTTP_400_BAD_REQUEST)
        elif parent_value:
            return Response({"error": "This category does not support a parent option."}, status=status.HTTP_400_BAD_REQUEST)

        if option and option.value != value and CHILD_CATEGORIES.get(category):
            if MigrationIntakeOption.objects.filter(
                category__in=CHILD_CATEGORIES[category],
                parent_value=option.value,
                is_active=True,
            ).exists():
                return Response({
                    "error": "Move or deactivate active child options before renaming this parent.",
                }, status=status.HTTP_409_CONFLICT)
        duplicate = MigrationIntakeOption.objects.filter(
            category=category, parent_value=parent_value, value=value,
        ).exclude(pk=option.pk if option else None).first()
        if duplicate:
            return Response({"error": "An option with this value already exists under the selected parent."}, status=status.HTTP_409_CONFLICT)

        is_create = option is None
        if is_create:
            option = MigrationIntakeOption(
                category=category,
                revision=0,
            )
        option.category = category
        option.value = value
        option.label = label
        option.parent_value = parent_value
        option.is_active = is_active
        option.sort_order = sort_order
        option.revision += 1
        option.updated_by = get_request_email(request)
        try:
            with transaction.atomic():
                option.save()
        except IntegrityError:
            return Response({"error": "An option with this value already exists under the selected parent."}, status=status.HTTP_409_CONFLICT)
        return Response({"row": _serialize_option(option)}, status=status.HTTP_201_CREATED if is_create else status.HTTP_200_OK)
