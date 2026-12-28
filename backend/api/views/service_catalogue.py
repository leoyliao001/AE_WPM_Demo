"""
Service Catalogue API — Handsontable grid (Product / L1–L4 / ownership).
"""

from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from api.models import ServiceCatalogue
from api.permissions.attributes_access import require_attributes_access

ALL_FIELDS = [
    ("catalogue", "Catalogue"),
    ("product", "Product"),
    ("l1", "L1: Domain"),
    ("l2", "L2: Process Capability"),
    ("l3", "L3: Processes"),
    ("l4", "L4: Activities"),
    ("current_ownership", "Current Ownership"),
    ("customer", "Customer"),
]
FILTER_FIELDS = ("catalogue", "product", "l1", "l2", "l3", "l4")


def _serialize_row(item: ServiceCatalogue) -> dict:
    return {
        "id": item.id,
        "catalogue": item.catalogue,
        "product": item.product,
        "l1": item.l1,
        "l2": item.l2,
        "l3": item.l3,
        "l4": item.l4,
        "current_ownership": item.current_ownership,
        "customer": item.customer,
    }


@api_view(["GET", "POST"])
@require_attributes_access("service_catalogue")
def list_service_catalogue(request):
    queryset = ServiceCatalogue.objects.order_by("id")
    if request.method == "POST":
        filters = request.data.get("filters") if isinstance(request.data, dict) else None
        if not isinstance(filters, dict):
            return Response({"error": "filters must be an object."}, status=status.HTTP_400_BAD_REQUEST)
        for field, values in filters.items():
            if field not in FILTER_FIELDS or not isinstance(values, list) or any(
                not isinstance(value, str) for value in values
            ):
                return Response({"error": "Invalid catalogue filter."}, status=status.HTTP_400_BAD_REQUEST)
            if values:
                queryset = queryset.filter(**{f"{field}__in": values})

    rows = [_serialize_row(item) for item in queryset]
    return Response(
        {
            "count": len(rows),
            "columns": [{"key": key, "label": label} for key, label in ALL_FIELDS],
            "rows": rows,
        }
    )


@api_view(["GET"])
@require_attributes_access("service_catalogue")
def list_service_catalogue_filters(_request):
    options = {
        field: list(
            ServiceCatalogue.objects.exclude(**{field: ""})
            .order_by(field)
            .values_list(field, flat=True)
            .distinct()
        )
        for field in FILTER_FIELDS
    }
    return Response({"options": options})
