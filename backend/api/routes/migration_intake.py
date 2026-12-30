from django.urls import path

from api.views.migration_intake import download_attachment, submit_intake
from api.views.migration_intake_options import maintain_intake_options, public_intake_options

urlpatterns = [
    path("options/", public_intake_options, name="migration-intake-options"),
    path("options/admin/", maintain_intake_options, name="migration-intake-options-admin"),
    path("submit/", submit_intake, name="migration-intake-submit"),
    path("attachments/<int:attachment_id>/download/", download_attachment, name="migration-intake-attachment-download"),
]
