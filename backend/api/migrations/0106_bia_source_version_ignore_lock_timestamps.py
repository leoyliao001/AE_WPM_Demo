from django.db import migrations


def recompute(apps, schema_editor):
    from api.services.business_impact_analysis import normalize_source

    BusinessImpactAnalysis = apps.get_model("api", "BusinessImpactAnalysis")
    for record in BusinessImpactAnalysis.objects.exclude(source_snapshot={}):
        old_version = record.source_version
        snapshot = normalize_source(record.source_snapshot)
        # Recompute from the stored snapshot (not live data) so records with genuine source changes still need review.
        for questionnaire in (record.questionnaires or {}).values():
            for review in (questionnaire.get("reviews") or {}).values():
                if review.get("sourceVersion") == old_version:
                    review["sourceVersion"] = snapshot["version"]
        record.source_snapshot = snapshot
        record.source_version = snapshot["version"]
        record.save(update_fields=["source_snapshot", "source_version", "questionnaires"])


class Migration(migrations.Migration):
    dependencies = [("api", "0105_resources_default_cohort_for_legacy")]
    operations = [migrations.RunPython(recompute, migrations.RunPython.noop)]
