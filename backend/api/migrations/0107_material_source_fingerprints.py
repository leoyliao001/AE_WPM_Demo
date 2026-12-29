from django.db import migrations


def recompute(apps, schema_editor):
    from api.models import BusinessCase, ProjectCharter
    from api.services.business_case import build_business_case, legacy_source_fingerprint
    from api.services.project_charter import build_charter_sources

    # Only records that are current under the old algorithm are upgraded; genuinely stale ones keep their warning.
    for record in BusinessCase.objects.select_related("project").exclude(source_fingerprint=""):
        if record.source_fingerprint == legacy_source_fingerprint(record.project, record):
            BusinessCase.objects.filter(pk=record.pk).update(source_fingerprint=build_business_case(record.project, record)[3])
    for charter in ProjectCharter.objects.select_related("project").exclude(source_fingerprint=""):
        if charter.source_fingerprint == build_charter_sources(charter.project, legacy=True)[1]:
            ProjectCharter.objects.filter(pk=charter.pk).update(source_fingerprint=build_charter_sources(charter.project)[1])


class Migration(migrations.Migration):
    dependencies = [("api", "0106_bia_source_version_ignore_lock_timestamps")]
    operations = [migrations.RunPython(recompute, migrations.RunPython.noop)]
