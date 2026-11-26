from django.contrib import messages
from django.db.models import Count
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import get_language
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from .models import DEFAULT_CREDIT_WEIGHTS, Plan
from .permissions import platform_admin_required
from .services.plan_service import (
    CREDIT_WEIGHT_META,
    FEATURE_FLAG_META,
    PlanValidationError,
    clone_plan,
    create_plan,
    set_default_plan,
    set_plan_active,
    set_plan_public,
    update_plan,
)


def _build_flag_rows(selected_flags: dict | None = None) -> list[dict]:
    flags = selected_flags or {}
    return [
        {
            "key": meta["key"],
            "label": meta["label"],
            "help": meta["help"],
            "enabled": bool(flags.get(meta["key"], False)),
        }
        for meta in FEATURE_FLAG_META
    ]


def _build_weight_rows(weight_values: dict | None = None) -> list[dict]:
    weights = weight_values or {}
    return [
        {
            "key": meta["key"],
            "label": meta["label"],
            "default": meta["default"],
            "value": weights.get(meta["key"], meta["default"]),
        }
        for meta in CREDIT_WEIGHT_META
    ]


def _extract_plan_form_payload(post_data, *, is_create: bool, existing_plan: Plan | None = None) -> tuple[dict, dict]:
    """Parses POST fields for Plan create/edit into `(service_kwargs, preserved_form_values)`."""
    raw_flags = {
        meta["key"]: (post_data.get(f"flag_{meta['key']}") in ("1", "true", "on", "yes"))
        for meta in FEATURE_FLAG_META
    }

    raw_weights_display: dict[str, object] = {}
    parsed_weights: dict[str, object] = {}
    for action_key, default_cost in DEFAULT_CREDIT_WEIGHTS.items():
        raw_val = (post_data.get(f"weight_{action_key}") or "").strip()
        raw_weights_display[action_key] = raw_val
        parsed_weights[action_key] = raw_val if raw_val != "" else default_cost

    raw_price = (post_data.get("monthly_price_eur") or "0.00").strip()
    service_kwargs: dict = {
        "name": post_data.get("name") or "",
        "name_es": post_data.get("name_es") or "",
        "description": post_data.get("description") or "",
        "description_es": post_data.get("description_es") or "",
        "monthly_price_eur": raw_price.replace(",", "."),
        "stripe_price_id": post_data.get("stripe_price_id") or "",
        "max_active_products": (post_data.get("max_active_products") or "").strip(),
        "monthly_ai_credits": (post_data.get("monthly_ai_credits") or "").strip(),
        "max_photos_per_product": (post_data.get("max_photos_per_product") or "").strip(),
        "max_seats": (post_data.get("max_seats") or "").strip(),
        "display_order": (post_data.get("display_order") or "10").strip(),
        "feature_flags": raw_flags,
        "credit_weights": parsed_weights,
    }
    if is_create:
        is_active_val = post_data.get("is_active") in ("1", "true", "on", "yes")
        service_kwargs["code"] = (post_data.get("code") or "").strip().lower()
        service_kwargs["is_active"] = is_active_val
        service_kwargs["is_public"] = is_active_val and (post_data.get("is_public") in ("1", "true", "on", "yes"))
        service_kwargs["is_default"] = is_active_val and (post_data.get("is_default") in ("1", "true", "on", "yes"))

    form_values = {
        "code": service_kwargs.get("code", existing_plan.code if existing_plan else ""),
        "name": service_kwargs["name"],
        "name_es": service_kwargs["name_es"],
        "description": service_kwargs["description"],
        "description_es": service_kwargs["description_es"],
        "monthly_price_eur": raw_price.replace(",", "."),
        "stripe_price_id": service_kwargs["stripe_price_id"],
        "max_active_products": service_kwargs["max_active_products"],
        "monthly_ai_credits": service_kwargs["monthly_ai_credits"],
        "max_photos_per_product": service_kwargs["max_photos_per_product"],
        "max_seats": service_kwargs["max_seats"],
        "display_order": service_kwargs["display_order"],
        "is_active": service_kwargs.get("is_active", existing_plan.is_active if existing_plan else False),
        "is_public": service_kwargs.get("is_public", existing_plan.is_public if existing_plan else False),
        "is_default": service_kwargs.get("is_default", existing_plan.is_default if existing_plan else False),
        "flag_rows": _build_flag_rows(raw_flags),
        "weight_rows": _build_weight_rows(raw_weights_display),
    }
    return service_kwargs, form_values


@platform_admin_required
def platform_admin_plans_list_view(request):
    """Superadmin directory of SaaS plans with rollout switches and subscriber migration modal."""
    plans = list(
        Plan.objects.annotate(subscriber_count=Count("subscriptions", distinct=True)).order_by(
            "display_order", "monthly_price_eur", "id"
        )
    )
    active_non_unlimited = [p for p in plans if p.is_active and not p.is_unlimited]
    active_non_unlimited_count = len(active_non_unlimited)
    active_lang = (get_language() or "en").lower()

    flag_label_map = {meta["key"]: meta["label"] for meta in FEATURE_FLAG_META}
    weight_label_map = {meta["key"]: meta["label"] for meta in CREDIT_WEIGHT_META}

    plan_cards = []
    for plan in plans:
        flags = plan.feature_flags or {}
        if plan.is_unlimited:
            enabled_flags = [meta["label"] for meta in FEATURE_FLAG_META]
        else:
            enabled_flags = [
                flag_label_map[meta["key"]]
                for meta in FEATURE_FLAG_META
                if flags.get(meta["key"])
            ]

        weights = plan.credit_weights or {}
        weight_items = [
            {
                "label": weight_label_map[key],
                "cost": weights.get(key, default_cost),
            }
            for key, default_cost in DEFAULT_CREDIT_WEIGHTS.items()
        ]
        plan_cards.append(
            {
                "plan": plan,
                "localized_name": plan.get_localized_name(active_lang),
                "localized_description": plan.get_localized_description(active_lang),
                "subscriber_count": int(plan.subscriber_count),
                "enabled_flags": enabled_flags,
                "weight_items": weight_items,
                "can_disable": (not plan.is_unlimited) and active_non_unlimited_count > 1,
            }
        )

    kpis = {
        "total_plans": len(plans),
        "active_plans": sum(1 for p in plans if p.is_active),
        "public_plans": sum(1 for p in plans if p.is_active and p.is_public),
        "total_subscriptions": sum(int(p.subscriber_count) for p in plans),
    }

    return render(
        request,
        "platform_admin/plans_list.html",
        {
            "plan_cards": plan_cards,
            "active_migration_targets": active_non_unlimited,
            "kpis": kpis,
        },
    )


@platform_admin_required
def platform_admin_plan_create_view(request):
    """Creates a new SaaS subscription plan cleanly without raw JSON editing."""
    if request.method == "POST":
        service_kwargs, form_values = _extract_plan_form_payload(request.POST, is_create=True)
        try:
            created_plan = create_plan(**service_kwargs)
        except PlanValidationError as exc:
            return render(
                request,
                "platform_admin/plan_form.html",
                {
                    "is_create": True,
                    "plan": None,
                    "subscriber_count": 0,
                    "form_values": form_values,
                    "error_message": str(exc),
                },
            )
        messages.success(
            request,
            _("Created plan '%(name)s' (%(code)s).") % {"name": created_plan.name, "code": created_plan.code},
        )
        return redirect("inventory:platform_admin_plans")

    default_form_values = {
        "code": "",
        "name": "",
        "name_es": "",
        "description": "",
        "description_es": "",
        "monthly_price_eur": "0.00",
        "stripe_price_id": "",
        "max_active_products": "50",
        "monthly_ai_credits": "100",
        "max_photos_per_product": "10",
        "max_seats": "1",
        "display_order": "40",
        "is_active": False,
        "is_public": False,
        "is_default": False,
        "flag_rows": _build_flag_rows({}),
        "weight_rows": _build_weight_rows(DEFAULT_CREDIT_WEIGHTS),
    }
    return render(
        request,
        "platform_admin/plan_form.html",
        {
            "is_create": True,
            "plan": None,
            "subscriber_count": 0,
            "form_values": default_form_values,
            "error_message": "",
        },
    )


@platform_admin_required
def platform_admin_plan_edit_view(request, plan_id):
    """Edits bilingual names, descriptions, limits, AI credits, weights, and feature flags of a Plan."""
    plan = get_object_or_404(Plan, pk=plan_id)
    subscriber_count = plan.subscriptions.count()

    if request.method == "POST":
        service_kwargs, form_values = _extract_plan_form_payload(
            request.POST, is_create=False, existing_plan=plan
        )
        try:
            updated = update_plan(plan, **service_kwargs)
        except PlanValidationError as exc:
            return render(
                request,
                "platform_admin/plan_form.html",
                {
                    "is_create": False,
                    "plan": plan,
                    "subscriber_count": subscriber_count,
                    "form_values": form_values,
                    "error_message": str(exc),
                },
            )
        messages.success(
            request,
            _("Updated plan '%(name)s' (%(code)s).") % {"name": updated.name, "code": updated.code},
        )
        return redirect("inventory:platform_admin_plans")

    form_values = {
        "code": plan.code,
        "name": plan.name,
        "name_es": plan.name_es,
        "description": plan.description,
        "description_es": plan.description_es,
        "monthly_price_eur": plan.monthly_price_eur,
        "stripe_price_id": plan.stripe_price_id,
        "max_active_products": plan.max_active_products,
        "monthly_ai_credits": plan.monthly_ai_credits,
        "max_photos_per_product": plan.max_photos_per_product,
        "max_seats": plan.max_seats,
        "display_order": plan.display_order,
        "is_active": plan.is_active,
        "is_public": plan.is_public,
        "is_default": plan.is_default,
        "flag_rows": _build_flag_rows(plan.feature_flags),
        "weight_rows": _build_weight_rows(plan.credit_weights),
    }
    return render(
        request,
        "platform_admin/plan_form.html",
        {
            "is_create": False,
            "plan": plan,
            "subscriber_count": subscriber_count,
            "form_values": form_values,
            "error_message": "",
        },
    )


@platform_admin_required
@require_POST
def platform_admin_plan_toggle_active_view(request, plan_id):
    """Enables a plan, or disables it with mandatory subscriber migration onto an active target plan."""
    plan = get_object_or_404(Plan, pk=plan_id)
    action = (request.POST.get("action") or "").strip().lower()

    if action not in ("enable", "disable"):
        messages.error(request, _("Unsupported plan activation action."))
        return redirect("inventory:platform_admin_plans")

    target_plan = None
    target_plan_id = (request.POST.get("target_plan_id") or "").strip()
    if action == "disable" and target_plan_id:
        try:
            target_plan = Plan.objects.filter(pk=int(target_plan_id)).first()
        except ValueError:
            messages.error(request, _("Invalid destination migration plan selected."))
            return redirect("inventory:platform_admin_plans")

    sync_credits = request.POST.get("sync_credits") == "1"

    try:
        result = set_plan_active(
            plan,
            active=(action == "enable"),
            target_plan=target_plan,
            sync_credits=sync_credits,
            acting_user=request.user,
        )
    except PlanValidationError as exc:
        messages.error(request, str(exc))
        return redirect("inventory:platform_admin_plans")

    if action == "enable":
        messages.success(request, _("Enabled plan '%(name)s'.") % {"name": plan.name})
    else:
        migrated_count = result["migrated_count"]
        new_default = result["new_default_plan"]
        if migrated_count > 0 and target_plan is not None:
            messages.success(
                request,
                _("Disabled '%(name)s' and migrated %(count)d workspace(s) to '%(target)s'.")
                % {"name": plan.name, "count": migrated_count, "target": target_plan.name},
            )
        else:
            messages.success(request, _("Disabled plan '%(name)s'.") % {"name": plan.name})
        if new_default is not None:
            messages.info(
                request,
                _("Promoted '%(name)s' as the new default starter plan.") % {"name": new_default.name},
            )
    return redirect("inventory:platform_admin_plans")


@platform_admin_required
@require_POST
def platform_admin_plan_toggle_public_view(request, plan_id):
    """Publishes or hides a plan on the `rapidopack.es` SaaS landing page."""
    plan = get_object_or_404(Plan, pk=plan_id)
    action = (request.POST.get("action") or "").strip().lower()
    if action not in ("publish", "hide"):
        messages.error(request, _("Unsupported landing visibility action."))
        return redirect("inventory:platform_admin_plans")

    try:
        updated = set_plan_public(plan, public=(action == "publish"))
    except PlanValidationError as exc:
        messages.error(request, str(exc))
        return redirect("inventory:platform_admin_plans")

    if updated.is_public:
        messages.success(
            request,
            _("Plan '%(name)s' is now visible on the public landing page.") % {"name": updated.name},
        )
    else:
        messages.success(
            request,
            _("Plan '%(name)s' is now hidden from the public landing page.") % {"name": updated.name},
        )
    return redirect("inventory:platform_admin_plans")


@platform_admin_required
@require_POST
def platform_admin_plan_set_default_view(request, plan_id):
    """Designates an active SaaS plan as the default starter plan for new registrations."""
    plan = get_object_or_404(Plan, pk=plan_id)
    try:
        updated = set_default_plan(plan)
    except PlanValidationError as exc:
        messages.error(request, str(exc))
        return redirect("inventory:platform_admin_plans")

    messages.success(
        request,
        _("Set '%(name)s' as the default signup plan.") % {"name": updated.name},
    )
    return redirect("inventory:platform_admin_plans")


@platform_admin_required
@require_POST
def platform_admin_plan_clone_view(request, plan_id):
    """Creates a disabled private draft clone of an existing plan and opens it for editing."""
    plan = get_object_or_404(Plan, pk=plan_id)
    cloned = clone_plan(plan)
    messages.success(
        request,
        _("Cloned '%(source)s' into inactive draft '%(clone)s'.")
        % {"source": plan.name, "clone": cloned.code},
    )
    return redirect("inventory:platform_admin_plan_edit", plan_id=cloned.pk)
