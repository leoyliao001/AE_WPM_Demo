from django.urls import path

from api.views.service_catalogue import list_service_catalogue, list_service_catalogue_filters
from api.views.service_catalogue_crud import (
    batch_upload_service_catalogue,
    delete_service_catalogue,
    save_service_catalogue,
)

urlpatterns = [
    path("", list_service_catalogue, name="service-catalogue-list"),
    path("filters/", list_service_catalogue_filters, name="service-catalogue-filters"),
    path("data/", save_service_catalogue, name="service-catalogue-save"),
    path("data/batch-upload/", batch_upload_service_catalogue, name="service-catalogue-batch-upload"),
    path("data/delete/", delete_service_catalogue, name="service-catalogue-delete"),
]
