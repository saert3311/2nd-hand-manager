from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import validate_slug
from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy as _lazy

from inventory.models import (
    CANONICAL_FEATURE_FLAGS,
    DEFAULT_CREDIT_WEIGHTS,
    AICreditLedger,
    BillingProvider,
    Plan,
    Subscription,
    SubscriptionStatus,
)


class PlanValidationError(ValueError):
    """Raised when a SaaS plan configuration or lifecycle transition violates guardrails."""


FEATURE_FLAG_META: tuple[dict[str, str], ...] = (
    {
        "key": "ai_pricing",
        "label": _lazy("AI Pricing Estimates"),
        "help": _lazy("MSRP and resale valuation suggestions during intake and listing AI."),
    },
    {
        "key": "ai_web_search",
        "label": _lazy("AI Web Research"),
        "help": _lazy("Google Search grounding for model specs, retail prices, and sources."),
    },
    {
        "key": "ai_policy_analyzer",
        "label": _lazy("ClauseGuard AI Policy Check"),
        "help": _lazy("Stage 2 AI compliance verification and marketplace compatibility matrix."),
    },
    {
        "key": "initial_policy_check",
        "label": _lazy("Initial Policy Clause Check"),
        "help": _lazy("Automatic local Stage 1 policy clause screening on intake and product save."),
    },
    {
        "key": "product_audit_log",
        "label": _lazy("Product Lifecycle Log"),
        "help": _lazy("Expandable product status history and audit trail timeline on product details."),
    },
    {
        "key": "inventory_pallets",
        "label": _lazy("Pallets & Suppliers ROI"),
        "help": _lazy("Bulk pallet tracking, supplier management, and acquisition margin ROI."),
    },
    {
        "key": "marketplace_sync",
        "label": _lazy("Marketplace Link Sync"),
        "help": _lazy("External listing links and out-of-sync tracking across platforms."),
    },
    {
        "key": "team_assistants",
        "label": _lazy("Team & Assistant Seats"),
        "help": _lazy("Invite assistant or manager collaborators to the same workspace."),
    },
    {
        "key": "push_notifications",
        "label": _lazy("Web Push Notifications"),
        "help": _lazy("Real-time browser and mobile push alerts for doubts, intake batches, and sync warnings."),
    },
    {
        "key": "public_storefront",
        "label": _lazy("Public Storefront"),
        "help": _lazy("Internal Rápido Pack public storefront capability."),
    },
)

CREDIT_WEIGHT_META: tuple[dict, ...] = (
    {
        "key": "intake_identify",
        "label": _lazy("Intake Identification"),
        "default": DEFAULT_CREDIT_WEIGHTS["intake_identify"],
    },
    {
        "key": "copywriting",
        "label": _lazy("AI Listing Copywriting"),
        "default": DEFAULT_CREDIT_WEIGHTS["copywriting"],
    },
    {
        "key": "verify_compliance",
        "label": _lazy("ClauseGuard Verify"),
        "default": DEFAULT_CREDIT_WEIGHTS["verify_compliance"],
    },
    {
        "key": "web_search_research",
        "label": _lazy("AI Web Research Mode"),
        "default": DEFAULT_CREDIT_WEIGHTS["web_search_research"],
    },
)


def normalize_feature_flags(raw_flags: dict | None) -> dict[str, bool]:
    """Returns a complete canonical dictionary of boolean feature flags."""
    source = raw_flags if isinstance(raw_flags, dict) else {}
    return {flag: bool(source.get(flag, False)) for flag in CANONICAL_FEATURE_FLAGS}


def normalize_credit_weights(raw_weights: dict | None) -> dict[str, int]:
    """Validates and normalizes AI credit cost weights for all canonical actions."""
    source = raw_weights if isinstance(raw_weights, dict) else {}
    normalized: dict[str, int] = {}
    for action_key, default_cost in DEFAULT_CREDIT_WEIGHTS.items():
        val = source.get(action_key, default_cost)
        if val is None or val == "":
            normalized[action_key] = int(default_cost)
            continue
        try:
            parsed = int(val)
        except (TypeError, ValueError) as exc:
            raise PlanValidationError(
                _("Credit cost for %(action)s must be a whole integer.") % {"action": action_key}
            ) from exc
        if parsed < 0 or parsed > 2_147_483_647:
            raise PlanValidationError(
                _("Credit cost for %(action)s must be between 0 and 2,147,483,647.") % {"action": action_key}
            )
        normalized[action_key] = parsed
    return normalized


def _validate_plan_attributes(
    *,
    name: str,
    name_es: str,
    description: str,
    description_es: str,
    monthly_price_eur: Decimal | str | int | float,
    stripe_price_id: str,
    max_active_products: int,
    monthly_ai_credits: int,
    max_photos_per_product: int,
    max_ai_photos_per_product: int,
    max_seats: int,
    display_order: int,
    feature_flags: dict | None,
    credit_weights: dict | None,
    trial_period_days: int = 0,
    trial_ai_credits: int | str | None = None,
    stripe_coupon_id: str = "",
    promo_badge_en: str = "",
    promo_badge_es: str = "",
) -> dict:
    clean_name = " ".join((name or "").split())[:100]
    if not clean_name:
        raise PlanValidationError(_("Plan name (English) is required."))

    clean_name_es = " ".join((name_es or "").split())[:100]
    clean_desc = (description or "").strip()
    clean_desc_es = (description_es or "").strip()
    clean_stripe = (stripe_price_id or "").strip()[:120]
    clean_coupon = (stripe_coupon_id or "").strip()[:120]
    clean_promo_en = " ".join((promo_badge_en or "").split())[:60]
    clean_promo_es = " ".join((promo_badge_es or "").split())[:60]

    try:
        raw_price = Decimal(str(monthly_price_eur))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise PlanValidationError(_("Monthly price must be a valid decimal amount.")) from exc
    if not raw_price.is_finite():
        raise PlanValidationError(_("Monthly price must be a valid decimal amount."))
    price = raw_price.quantize(Decimal("0.01"))
    if price < Decimal("0.00") or price > Decimal("999999.99"):
        raise PlanValidationError(_("Monthly price must be between 0.00 and 999999.99."))

    int_specs = (
        ("max_active_products", max_active_products, 0, 2_147_483_647, _("Max active products must be between 0 and 2,147,483,647.")),
        ("monthly_ai_credits", monthly_ai_credits, 0, 2_147_483_647, _("Monthly AI credits must be between 0 and 2,147,483,647.")),
        ("max_photos_per_product", max_photos_per_product, 1, 2_147_483_647, _("Max photos per product must be between 1 and 2,147,483,647.")),
        ("max_ai_photos_per_product", max_ai_photos_per_product, 1, 20, _("Max AI photos per product must be between 1 and 20.")),
        ("max_seats", max_seats, 1, 2_147_483_647, _("Max team seats must be between 1 and 2,147,483,647.")),
    )
    cleaned_ints: dict[str, int] = {}
    for key, raw_val, minimum, maximum, err_msg in int_specs:
        try:
            parsed = int(raw_val)
        except (TypeError, ValueError) as exc:
            raise PlanValidationError(err_msg) from exc
        if parsed < minimum or parsed > maximum:
            raise PlanValidationError(err_msg)
        cleaned_ints[key] = parsed

    try:
        clean_order = int(display_order)
    except (TypeError, ValueError) as exc:
        raise PlanValidationError(_("Display order must be a whole number between 0 and 999.")) from exc
    if clean_order < 0 or clean_order > 999:
        raise PlanValidationError(_("Display order must be between 0 and 999."))

    try:
        clean_trial_days = int(trial_period_days if trial_period_days not in (None, "") else 0)
    except (TypeError, ValueError) as exc:
        raise PlanValidationError(_("Trial period days must be a whole number between 0 and 90.")) from exc
    if clean_trial_days < 0 or clean_trial_days > 90:
        raise PlanValidationError(_("Trial period days must be between 0 and 90."))

    if trial_ai_credits is None or str(trial_ai_credits).strip() == "":
        clean_trial_credits = None
    else:
        try:
            clean_trial_credits = int(trial_ai_credits)
        except (TypeError, ValueError) as exc:
            raise PlanValidationError(
                _("Trial AI credits must be blank or a whole integer between 0 and 2,147,483,647.")
            ) from exc
        if clean_trial_credits < 0 or clean_trial_credits > 2_147_483_647:
            raise PlanValidationError(
                _("Trial AI credits must be blank or a whole integer between 0 and 2,147,483,647.")
            )

    return {
        "name": clean_name,
        "name_es": clean_name_es,
        "description": clean_desc,
        "description_es": clean_desc_es,
        "monthly_price_eur": price,
        "stripe_price_id": clean_stripe,
        "trial_period_days": clean_trial_days,
        "trial_ai_credits": clean_trial_credits,
        "stripe_coupon_id": clean_coupon,
        "promo_badge_en": clean_promo_en,
        "promo_badge_es": clean_promo_es,
        "max_active_products": cleaned_ints["max_active_products"],
        "monthly_ai_credits": cleaned_ints["monthly_ai_credits"],
        "max_photos_per_product": cleaned_ints["max_photos_per_product"],
        "max_ai_photos_per_product": cleaned_ints["max_ai_photos_per_product"],
        "max_seats": cleaned_ints["max_seats"],
        "display_order": clean_order,
        "feature_flags": normalize_feature_flags(feature_flags),
        "credit_weights": normalize_credit_weights(credit_weights),
    }


def create_plan(
    *,
    code: str,
    name: str,
    name_es: str = "",
    description: str = "",
    description_es: str = "",
    monthly_price_eur: Decimal | str | int | float = Decimal("0.00"),
    stripe_price_id: str = "",
    max_active_products: int = 50,
    monthly_ai_credits: int = 100,
    max_photos_per_product: int = 10,
    max_ai_photos_per_product: int = 3,
    max_seats: int = 1,
    display_order: int = 10,
    feature_flags: dict | None = None,
    credit_weights: dict | None = None,
    trial_period_days: int = 0,
    trial_ai_credits: int | str | None = None,
    stripe_coupon_id: str = "",
    promo_badge_en: str = "",
    promo_badge_es: str = "",
    is_active: bool = False,
    is_public: bool = False,
    is_default: bool = False,
) -> Plan:
    """Validates and creates a new SaaS subscription plan cleanly."""
    clean_code = (code or "").strip().lower()
    if not clean_code or len(clean_code) > 50:
        raise PlanValidationError(_("Plan code must be a non-empty slug of at most 50 characters."))
    try:
        validate_slug(clean_code)
    except DjangoValidationError as exc:
        raise PlanValidationError(
            _("Plan code may only contain lowercase letters, numbers, hyphens, or underscores.")
        ) from exc

    attrs = _validate_plan_attributes(
        name=name,
        name_es=name_es,
        description=description,
        description_es=description_es,
        monthly_price_eur=monthly_price_eur,
        stripe_price_id=stripe_price_id,
        max_active_products=max_active_products,
        monthly_ai_credits=monthly_ai_credits,
        max_photos_per_product=max_photos_per_product,
        max_ai_photos_per_product=max_ai_photos_per_product,
        max_seats=max_seats,
        display_order=display_order,
        feature_flags=feature_flags,
        credit_weights=credit_weights,
        trial_period_days=trial_period_days,
        trial_ai_credits=trial_ai_credits,
        stripe_coupon_id=stripe_coupon_id,
        promo_badge_en=promo_badge_en,
        promo_badge_es=promo_badge_es,
    )

    clean_active = bool(is_active)
    clean_public = bool(is_public) and clean_active
    clean_default = bool(is_default) and clean_active

    try:
        with transaction.atomic():
            if Plan.objects.filter(code=clean_code).exists():
                raise PlanValidationError(
                    _("A plan with code '%(code)s' already exists.") % {"code": clean_code}
                )
            if clean_default:
                Plan.objects.filter(is_default=True).update(is_default=False)
            return Plan.objects.create(
                code=clean_code,
                is_unlimited=False,
                is_active=clean_active,
                is_public=clean_public,
                is_default=clean_default,
                **attrs,
            )
    except IntegrityError as exc:
        raise PlanValidationError(_("A plan with code '%(code)s' already exists.") % {"code": clean_code}) from exc


def update_plan(
    plan: Plan,
    *,
    name: str,
    name_es: str = "",
    description: str = "",
    description_es: str = "",
    monthly_price_eur: Decimal | str | int | float = Decimal("0.00"),
    stripe_price_id: str = "",
    max_active_products: int = 50,
    monthly_ai_credits: int = 100,
    max_photos_per_product: int = 10,
    max_ai_photos_per_product: int = 3,
    max_seats: int = 1,
    display_order: int = 10,
    feature_flags: dict | None = None,
    credit_weights: dict | None = None,
    trial_period_days: int = 0,
    trial_ai_credits: int | str | None = None,
    stripe_coupon_id: str = "",
    promo_badge_en: str = "",
    promo_badge_es: str = "",
) -> Plan:
    """Updates editable attributes of an existing plan without mutating `code` or `is_unlimited`."""
    attrs = _validate_plan_attributes(
        name=name,
        name_es=name_es,
        description=description,
        description_es=description_es,
        monthly_price_eur=monthly_price_eur,
        stripe_price_id=stripe_price_id,
        max_active_products=max_active_products,
        monthly_ai_credits=monthly_ai_credits,
        max_photos_per_product=max_photos_per_product,
        max_ai_photos_per_product=max_ai_photos_per_product,
        max_seats=max_seats,
        display_order=display_order,
        feature_flags=feature_flags,
        credit_weights=credit_weights,
        trial_period_days=trial_period_days,
        trial_ai_credits=trial_ai_credits,
        stripe_coupon_id=stripe_coupon_id,
        promo_badge_en=promo_badge_en,
        promo_badge_es=promo_badge_es,
    )
    with transaction.atomic():
        locked_plan = Plan.objects.select_for_update().get(pk=plan.pk)
        for field_name, val in attrs.items():
            setattr(locked_plan, field_name, val)
            setattr(plan, field_name, val)
        locked_plan.save(update_fields=[*attrs.keys(), "updated_at"])
        plan.updated_at = locked_plan.updated_at
    return plan


def set_plan_active(
    plan: Plan,
    *,
    active: bool,
    target_plan: Plan | None = None,
    sync_credits: bool = False,
    acting_user=None,
) -> dict:
    """
    Activates or deactivates `plan`. Deactivating a plan with subscribers requires
    an active non-unlimited `target_plan` and atomically migrates all linked tenants.
    """
    acting = acting_user if (acting_user and getattr(acting_user, "is_authenticated", False)) else None

    with transaction.atomic():
        locked_plan = Plan.objects.select_for_update().get(pk=plan.pk)
        if active:
            if not locked_plan.is_active:
                locked_plan.is_active = True
                locked_plan.save(update_fields=["is_active", "updated_at"])
            plan.is_active = True
            plan.updated_at = locked_plan.updated_at
            return {"plan": locked_plan, "migrated_count": 0, "new_default_plan": None}

        if locked_plan.is_unlimited:
            raise PlanValidationError(_("The internal unlimited plan cannot be disabled."))

        other_active = list(
            Plan.objects.select_for_update()
            .filter(is_active=True, is_unlimited=False)
            .exclude(pk=locked_plan.pk)
            .order_by("display_order", "monthly_price_eur", "id")
        )
        if not other_active:
            raise PlanValidationError(_("Cannot disable the last remaining active plan."))

        subs = list(
            Subscription.objects.select_for_update()
            .select_related("organization")
            .filter(plan=locked_plan)
        )

        locked_target = None
        if subs:
            if target_plan is None:
                raise PlanValidationError(
                    _("Select an active destination plan to migrate existing subscribers before disabling.")
                )
            if target_plan.pk == locked_plan.pk:
                raise PlanValidationError(_("Destination migration plan must be different from the disabled plan."))
            locked_target = Plan.objects.select_for_update().filter(pk=target_plan.pk).first()
            if locked_target is None or not locked_target.is_active or locked_target.is_unlimited:
                raise PlanValidationError(_("Destination migration plan must be an active SaaS plan."))

            now = timezone.now()
            update_cols = ["plan", "updated_at"]
            ledger_rows: list[AICreditLedger] = []
            if sync_credits:
                update_cols.append("ai_credits_balance")
                new_balance = int(locked_target.monthly_ai_credits)
            for sub in subs:
                sub.plan = locked_target
                sub.updated_at = now
                if sync_credits:
                    old_balance = int(sub.ai_credits_balance)
                    sub.ai_credits_balance = new_balance
                    ledger_rows.append(
                        AICreditLedger(
                            organization=sub.organization,
                            user=acting,
                            action_key="plan_migration_sync",
                            delta=new_balance - old_balance,
                            balance_after=new_balance,
                            metadata={
                                "from_plan": locked_plan.code,
                                "to_plan": locked_target.code,
                            },
                        )
                    )
            Subscription.objects.bulk_update(subs, update_cols)
            if ledger_rows:
                AICreditLedger.objects.bulk_create(ledger_rows)

        new_default_plan = None
        if locked_plan.is_default:
            new_default_plan = locked_target if locked_target is not None else other_active[0]
            locked_plan.is_default = False
            new_default_plan.is_default = True
            new_default_plan.save(update_fields=["is_default", "updated_at"])

        locked_plan.is_active = False
        locked_plan.is_public = False
        locked_plan.save(update_fields=["is_active", "is_public", "is_default", "updated_at"])

        plan.is_active = False
        plan.is_public = False
        plan.is_default = False
        plan.updated_at = locked_plan.updated_at

        return {
            "plan": locked_plan,
            "migrated_count": len(subs),
            "new_default_plan": new_default_plan,
        }


def set_plan_public(plan: Plan, *, public: bool) -> Plan:
    """Controls whether `plan` is displayed on the public `rapidopack.es` landing page."""
    with transaction.atomic():
        locked_plan = Plan.objects.select_for_update().get(pk=plan.pk)
        if public:
            if locked_plan.is_unlimited:
                raise PlanValidationError(
                    _("The internal unlimited plan cannot be shown on the public landing page.")
                )
            if not locked_plan.is_active:
                raise PlanValidationError(_("Enable the plan before publishing it on the public landing page."))
        locked_plan.is_public = bool(public)
        locked_plan.save(update_fields=["is_public", "updated_at"])
        plan.is_public = locked_plan.is_public
        plan.updated_at = locked_plan.updated_at
        return plan


def set_default_plan(plan: Plan) -> Plan:
    """Designates `plan` as the default signup plan for new SaaS registrations."""
    with transaction.atomic():
        locked_plan = Plan.objects.select_for_update().get(pk=plan.pk)
        if locked_plan.is_unlimited:
            raise PlanValidationError(
                _("The internal unlimited plan cannot be set as the default public signup plan.")
            )
        if not locked_plan.is_active:
            raise PlanValidationError(_("Enable the plan before setting it as the default signup plan."))
        Plan.objects.filter(is_default=True).exclude(pk=locked_plan.pk).update(is_default=False)
        locked_plan.is_default = True
        locked_plan.save(update_fields=["is_default", "updated_at"])
        plan.is_default = True
        plan.updated_at = locked_plan.updated_at
        return plan


def clone_plan(source_plan: Plan) -> Plan:
    """Duplicates `source_plan` into a disabled, private draft copy with a unique slug."""
    base_prefix = source_plan.code[:40].rstrip("-_") or "plan"
    candidate_code = f"{base_prefix}-copy"[:50]
    suffix = 2
    while Plan.objects.filter(code=candidate_code).exists():
        tail = f"-copy-{suffix}"
        candidate_code = f"{base_prefix[: 50 - len(tail)].rstrip('-_')}{tail}"
        suffix += 1

    name_es = f"{source_plan.name_es} (Copia)"[:100] if source_plan.name_es else ""
    return create_plan(
        code=candidate_code,
        name=f"{source_plan.name} (Copy)"[:100],
        name_es=name_es,
        description=source_plan.description,
        description_es=source_plan.description_es,
        monthly_price_eur=source_plan.monthly_price_eur,
        stripe_price_id="",
        max_active_products=source_plan.max_active_products,
        monthly_ai_credits=source_plan.monthly_ai_credits,
        max_photos_per_product=source_plan.max_photos_per_product,
        max_ai_photos_per_product=source_plan.max_ai_photos_per_product,
        max_seats=source_plan.max_seats,
        display_order=min(999, int(source_plan.display_order) + 1),
        feature_flags=source_plan.feature_flags,
        credit_weights=source_plan.credit_weights,
        trial_period_days=source_plan.trial_period_days,
        trial_ai_credits=source_plan.trial_ai_credits,
        stripe_coupon_id="",
        promo_badge_en=source_plan.promo_badge_en,
        promo_badge_es=source_plan.promo_badge_es,
        is_active=False,
        is_public=False,
        is_default=False,
    )


def migrate_plan_workspaces(
    source_plan: Plan,
    target_plan: Plan,
    *,
    organization_ids: list[int] | None = None,
    sync_credits: bool = False,
    detach_stripe: bool = False,
    acting_user=None,
) -> dict:
    """
    Migrates selected or all workspaces from `source_plan` to an active non-unlimited
    `target_plan` without disabling `source_plan`. Enforces an explicit safeguard
    blocking silent local overwrites on active Stripe-billed subscriptions unless
    `detach_stripe=True`.
    """
    acting = acting_user if (acting_user and getattr(acting_user, "is_authenticated", False)) else None

    with transaction.atomic():
        locked_source = Plan.objects.select_for_update().get(pk=source_plan.pk)
        if target_plan is None:
            raise PlanValidationError(_("Select an active destination plan for migration."))
        if target_plan.pk == locked_source.pk:
            raise PlanValidationError(_("Destination migration plan must be different from the source plan."))

        locked_target = Plan.objects.select_for_update().filter(pk=target_plan.pk).first()
        if locked_target is None or not locked_target.is_active or locked_target.is_unlimited:
            raise PlanValidationError(_("Destination migration plan must be an active SaaS plan."))

        subs_qs = (
            Subscription.objects.select_for_update()
            .select_related("organization")
            .filter(plan=locked_source)
        )
        if organization_ids is not None:
            clean_ids = [int(oid) for oid in organization_ids if str(oid).strip()]
            if not clean_ids:
                return {
                    "source_plan": locked_source,
                    "target_plan": locked_target,
                    "migrated_count": 0,
                    "detached_stripe_count": 0,
                }
            subs_qs = subs_qs.filter(organization_id__in=clean_ids)

        subs = list(subs_qs)
        if not subs:
            return {
                "source_plan": locked_source,
                "target_plan": locked_target,
                "migrated_count": 0,
                "detached_stripe_count": 0,
            }

        active_stripe_subs = [
            sub
            for sub in subs
            if sub.billing_provider == BillingProvider.STRIPE
            and sub.status in (SubscriptionStatus.TRIALING, SubscriptionStatus.ACTIVE, SubscriptionStatus.PAST_DUE)
            and bool(sub.stripe_subscription_id)
        ]
        if active_stripe_subs and not detach_stripe:
            raise PlanValidationError(
                _(
                    "%(count)d workspace(s) have active Stripe subscriptions. "
                    "Migrate them in Stripe or confirm detaching Stripe billing before local migration."
                )
                % {"count": len(active_stripe_subs)}
            )

        now = timezone.now()
        update_cols = ["plan", "updated_at"]
        detached_count = 0
        if active_stripe_subs and detach_stripe:
            update_cols.extend(["billing_provider", "stripe_subscription_id", "stripe_price_id"])
        if sync_credits:
            update_cols.append("ai_credits_balance")

        ledger_rows: list[AICreditLedger] = []
        for sub in subs:
            was_stripe_detached = sub in active_stripe_subs and detach_stripe
            if was_stripe_detached:
                sub.billing_provider = BillingProvider.MANUAL
                sub.stripe_subscription_id = None
                sub.stripe_price_id = None
                detached_count += 1

            sub.plan = locked_target
            sub.updated_at = now

            if sync_credits:
                old_balance = int(sub.ai_credits_balance)
                new_balance = (
                    locked_target.effective_trial_ai_credits
                    if sub.status == SubscriptionStatus.TRIALING
                    else int(locked_target.monthly_ai_credits)
                )
                sub.ai_credits_balance = new_balance
                ledger_rows.append(
                    AICreditLedger(
                        organization=sub.organization,
                        user=acting,
                        action_key="plan_migration_sync",
                        delta=new_balance - old_balance,
                        balance_after=new_balance,
                        metadata={
                            "from_plan": locked_source.code,
                            "to_plan": locked_target.code,
                            "detached_stripe": was_stripe_detached,
                        },
                    )
                )

        Subscription.objects.bulk_update(subs, update_cols)
        if ledger_rows:
            AICreditLedger.objects.bulk_create(ledger_rows)

        return {
            "source_plan": locked_source,
            "target_plan": locked_target,
            "migrated_count": len(subs),
            "detached_stripe_count": detached_count,
        }
