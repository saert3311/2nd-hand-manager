from django.db import migrations

OLD_DESC_EN = "Lightweight, direct tool with 50 active products and up to ~50 AI listings per month."
NEW_DESC_EN = (
    "Essential workspace with 50 active products and up to ~50 AI listings per month. "
    "Includes a 14-day trial with card required."
)
OLD_DESC_ES = "Herramienta ligera y directa con 50 productos activos y hasta ~50 anuncios con IA al mes."
NEW_DESC_ES = (
    "Espacio esencial con 50 productos activos y hasta ~50 anuncios con IA al mes. "
    "Incluye prueba de 14 días con tarjeta requerida."
)


def apply_rename_basic_plan_copy(apps, schema_editor):
    Plan = apps.get_model("inventory", "Plan")
    plan = Plan.objects.filter(code="free-trial").first()
    if plan is None:
        return

    update_fields = []
    if plan.name == "Free Trial":
        plan.name = "Basic"
        update_fields.append("name")
    if plan.name_es == "Prueba Gratis":
        plan.name_es = "Básico"
        update_fields.append("name_es")
    if plan.description == OLD_DESC_EN:
        plan.description = NEW_DESC_EN
        update_fields.append("description")
    if plan.description_es == OLD_DESC_ES:
        plan.description_es = NEW_DESC_ES
        update_fields.append("description_es")

    if update_fields:
        plan.save(update_fields=update_fields)


class Migration(migrations.Migration):

    dependencies = [
        ("inventory", "0045_subscriberfeedback"),
    ]

    operations = [
        migrations.RunPython(apply_rename_basic_plan_copy, migrations.RunPython.noop),
    ]
