from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ("api", "0110_scope_statement_line_allocation"),
    ]

    operations = [
        migrations.RenameField(
            model_name="scopestatementline",
            old_name="agreed_fte",
            new_name="migratable_fte",
        ),
        migrations.RemoveField(
            model_name="scopestatement",
            name="final_project_fte",
        ),
        migrations.RemoveField(
            model_name="scopestatementline",
            name="final_fte",
        ),
        migrations.RemoveField(
            model_name="scopestatementlineallocation",
            name="final_fte",
        ),
    ]
