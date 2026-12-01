from django.db import migrations


def update_free_trial_ai_listings_copy(apps, schema_editor):
    Plan = apps.get_model("inventory", "Plan")
    free_trial = Plan.objects.filter(code="free-trial").first()
    if free_trial is None:
        return

    update_fields = []
    if "100 monthly AI credits" in (free_trial.description or ""):
        free_trial.description = (
            "Lightweight, direct tool with 50 active products and up to ~50 AI listings per month."
        )
        update_fields.append("description")
    if "100 créditos de IA al mes" in (free_trial.description_es or ""):
        free_trial.description_es = (
            "Herramienta ligera y directa con 50 productos activos y hasta ~50 anuncios con IA al mes."
        )
        update_fields.append("description_es")
    if update_fields:
        free_trial.save(update_fields=update_fields)


class Migration(migrations.Migration):

    dependencies = [
        ("inventory", "0039_platformanalyticssettings"),
    ]

    operations = [
        migrations.RunPython(update_free_trial_ai_listings_copy, migrations.RunPython.noop),
    ]
