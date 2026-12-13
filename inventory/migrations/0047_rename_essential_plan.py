from django.db import migrations


def apply_rename_essential_plan(apps, schema_editor):
    Plan = apps.get_model("inventory", "Plan")
    plan = Plan.objects.filter(code="free-trial").first()
    if plan is None:
        return

    update_fields = []
    if plan.name in ("Free Trial", "Basic"):
        plan.name = "Essential"
        update_fields.append("name")
    if plan.name_es in ("Prueba Gratis", "Básico"):
        plan.name_es = "Esencial"
        update_fields.append("name_es")

    if update_fields:
        plan.save(update_fields=update_fields)


class Migration(migrations.Migration):

    dependencies = [
        ("inventory", "0046_rename_basic_plan_copy"),
    ]

    operations = [
        migrations.RunPython(apply_rename_essential_plan, migrations.RunPython.noop),
    ]
