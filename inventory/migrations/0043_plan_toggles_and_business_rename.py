from django.db import migrations


def apply_plan_toggles_and_business_rename(apps, schema_editor):
    Plan = apps.get_model("inventory", "Plan")
    for plan in Plan.objects.all().order_by("id"):
        flags = dict(plan.feature_flags or {})
        default_val = bool(plan.is_unlimited or plan.code in ("solo-pro", "shop-team", "unlimited"))
        update_fields = []

        flags_changed = False
        if "initial_policy_check" not in flags:
            flags["initial_policy_check"] = default_val
            flags_changed = True
        if "product_audit_log" not in flags:
            flags["product_audit_log"] = default_val
            flags_changed = True
        if flags_changed:
            plan.feature_flags = flags
            update_fields.append("feature_flags")

        if plan.code == "shop-team":
            if plan.name == "Shop & Team":
                plan.name = "Business"
                update_fields.append("name")
            if plan.name_es == "Tienda y Equipo":
                plan.name_es = "Negocios"
                update_fields.append("name_es")

        if update_fields:
            plan.save(update_fields=update_fields)


class Migration(migrations.Migration):

    dependencies = [
        ("inventory", "0042_product_ai_policy_keywords"),
    ]

    operations = [
        migrations.RunPython(apply_plan_toggles_and_business_rename, migrations.RunPython.noop),
    ]
