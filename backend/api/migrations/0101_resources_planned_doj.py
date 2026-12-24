from django.db import migrations


def rename_dates(apps, schema_editor, source, target):
    resources = apps.get_model("api", "ProjectResources")
    alias = schema_editor.connection.alias
    records = resources.objects.using(alias).select_for_update().order_by("pk")
    for record in records:
        groups = [record.rows]
        for entry in record.audit_log:
            for side in ("old", "new"):
                snapshot = entry.get(side)
                if isinstance(snapshot, dict) and "rows" in snapshot:
                    groups.append(snapshot["rows"])
        changed = False
        for rows in groups:
            for row in rows:
                if source not in row:
                    continue
                if target in row:
                    raise ValueError(f"Conflicting DOJ fields in ProjectResources {record.pk}")
                row[target] = row.pop(source)
                changed = True
        if changed:
            record.save(using=alias, update_fields=["rows", "audit_log"])


def forwards(apps, schema_editor):
    rename_dates(apps, schema_editor, "tentativeDoj", "plannedDoj")


def backwards(apps, schema_editor):
    rename_dates(apps, schema_editor, "plannedDoj", "tentativeDoj")


class Migration(migrations.Migration):
    dependencies = [("api", "0100_projectresources_no_cohorts_required")]
    operations = [migrations.RunPython(forwards, backwards, atomic=True)]
