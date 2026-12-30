from django.db import migrations


def _without_location_keys(value):
    if isinstance(value, dict):
        return {
            key: _without_location_keys(item)
            for key, item in value.items()
            if key not in {"loc", "location"}
        }
    if isinstance(value, list):
        return [_without_location_keys(item) for item in value]
    return value


def remove_legacy_location_data(apps, schema_editor):
    db_alias = schema_editor.connection.alias
    Assessment = apps.get_model("api", "OpportunityAssessment")
    Scope = apps.get_model("api", "OpportunityAssessmentScope")

    for assessment in Assessment.objects.using(db_alias).exclude(location="").only(
        "pk", "location", "gsc_site"
    ).iterator():
        if not assessment.gsc_site:
            Assessment.objects.using(db_alias).filter(pk=assessment.pk).update(
                gsc_site=assessment.location
            )

    for model, field_name in ((Assessment, "scope_details"), (Scope, "state")):
        for record in model.objects.using(db_alias).only("pk", field_name).iterator():
            value = getattr(record, field_name)
            cleaned = _without_location_keys(value)
            if cleaned != value:
                model.objects.using(db_alias).filter(pk=record.pk).update(
                    **{field_name: cleaned}
                )


class Migration(migrations.Migration):

    dependencies = [
        ("api", "0108_bau_control_audit_log"),
    ]

    operations = [
        migrations.RunPython(remove_legacy_location_data, migrations.RunPython.noop),
        migrations.RemoveField(
            model_name="opportunityassessment",
            name="location",
        ),
    ]
