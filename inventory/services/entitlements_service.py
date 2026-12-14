from datetime import timedelta
from decimal import Decimal
from math import ceil

from django.db import transaction
from django.db.models import F, Value
from django.db.models.functions import Greatest
from django.utils import timezone
from django.utils.translation import gettext as _

from inventory.models import (
    CANONICAL_FEATURE_FLAGS,
    DEFAULT_CREDIT_WEIGHTS,
    AICreditLedger,
    BillingProvider,
    Organization,
    OrganizationFeatureOverride,
    Plan,
    Product,
    ProductStatus,
    Subscription,
    SubscriptionStatus,
    get_default_organization,
)


class EntitlementError(Exception):
    """Base exception for plan entitlements, quotas, and AI credit limits."""


class FeatureDisabledError(EntitlementError):
    """Raised when an organization lacks access to a gated feature flag."""

    def __init__(self, feature_key: str, message: str | None = None):
        self.feature_key = feature_key
        super().__init__(message or _("This feature is not enabled on your current plan."))


class QuotaExceededError(EntitlementError):
    """Raised when an organization reaches its maximum active product cap."""

    def __init__(self, current: int, limit: int, message: str | None = None):
        self.current = current
        self.limit = limit
        super().__init__(
            message
            or _(
                "Active product limit reached (%(current)d / %(limit)d). Mark sold items or archive drafts to free capacity."
            )
            % {"current": current, "limit": limit}
        )


class InsufficientCreditsError(EntitlementError):
    """Raised when an organization lacks enough AI capacity for a requested action."""

    def __init__(self, action_key: str, required: int, balance: int, message: str | None = None):
        self.action_key = action_key
        self.required = required
        self.balance = balance
        super().__init__(
            message
            or _(
                "You have reached your monthly AI listings capacity. Manual editing and inventory tracking stay unlimited until your allowance resets."
            )
        )


DEFAULT_PLANS_SPEC: tuple[dict, ...] = (
    {
        "code": "basic",
        "name": "Essential",
        "name_es": "Esencial",
        "description": "Essential workspace with 50 active products and up to ~50 AI listings per month. Includes a 14-day trial with card required.",
        "description_es": "Espacio esencial con 50 productos activos y hasta ~50 anuncios con IA al mes. Incluye prueba de 14 días con tarjeta requerida.",
        "monthly_price_eur": Decimal("9.90"),
        "trial_period_days": 14,
        "trial_ai_credits": 20,
        "max_active_products": 50,
        "monthly_ai_credits": 100,
        "max_photos_per_product": 10,
        "max_ai_photos_per_product": 3,
        "max_seats": 1,
        "display_order": 10,
        "is_default": True,
        "is_unlimited": False,
        "is_active": True,
        "is_public": True,
        "feature_flags": {
            "ai_pricing": False,
            "ai_web_search": False,
            "ai_policy_analyzer": False,
            "initial_policy_check": False,
            "product_audit_log": False,
            "inventory_pallets": False,
            "marketplace_sync": False,
            "team_assistants": False,
            "public_storefront": False,
            "push_notifications": False,
        },
        "credit_weights": dict(DEFAULT_CREDIT_WEIGHTS),
    },
    {
        "code": "free-trial",
        "name": "Legacy Free Trial",
        "name_es": "Prueba Gratis (Legacy)",
        "description": "Legacy non-recharging starter workspace.",
        "description_es": "Espacio inicial heredado sin recarga de créditos.",
        "monthly_price_eur": Decimal("0.00"),
        "trial_period_days": 0,
        "trial_ai_credits": None,
        "max_active_products": 50,
        "monthly_ai_credits": 100,
        "max_photos_per_product": 10,
        "max_ai_photos_per_product": 3,
        "max_seats": 1,
        "display_order": 85,
        "is_default": False,
        "is_unlimited": False,
        "is_active": True,
        "is_public": False,
        "feature_flags": {
            "ai_pricing": False,
            "ai_web_search": False,
            "ai_policy_analyzer": False,
            "initial_policy_check": False,
            "product_audit_log": False,
            "inventory_pallets": False,
            "marketplace_sync": False,
            "team_assistants": False,
            "public_storefront": False,
            "push_notifications": False,
        },
        "credit_weights": dict(DEFAULT_CREDIT_WEIGHTS),
    },
    {
        "code": "solo-pro",
        "name": "Solo Pro",
        "name_es": "Solo Pro",
        "description": "Pro workspace for solo resellers with AI pricing, custom marketplace descriptions, and ClauseGuard.",
        "description_es": "Espacio Pro para revendedores con precios IA, descripciones por marketplace y ClauseGuard.",
        "monthly_price_eur": Decimal("19.00"),
        "trial_period_days": 0,
        "trial_ai_credits": None,
        "max_active_products": 250,
        "monthly_ai_credits": 500,
        "max_photos_per_product": 10,
        "max_ai_photos_per_product": 3,
        "max_seats": 1,
        "display_order": 20,
        "is_default": False,
        "is_unlimited": False,
        "is_active": False,
        "is_public": False,
        "feature_flags": {
            "ai_pricing": True,
            "ai_web_search": False,
            "ai_policy_analyzer": True,
            "initial_policy_check": True,
            "product_audit_log": True,
            "inventory_pallets": False,
            "marketplace_sync": True,
            "team_assistants": False,
            "public_storefront": False,
            "push_notifications": False,
        },
        "credit_weights": dict(DEFAULT_CREDIT_WEIGHTS),
    },
    {
        "code": "shop-team",
        "name": "Business",
        "name_es": "Negocios",
        "description": "Multi-seat shop plan adding AI web research, Pallets & Suppliers ROI, and Assistant accounts.",
        "description_es": "Plan multi-usuario con búsqueda web IA, Lotes, Proveedores ROI y cuentas de Asistente.",
        "monthly_price_eur": Decimal("49.00"),
        "trial_period_days": 0,
        "trial_ai_credits": None,
        "max_active_products": 1000,
        "monthly_ai_credits": 2000,
        "max_photos_per_product": 10,
        "max_ai_photos_per_product": 3,
        "max_seats": 5,
        "display_order": 30,
        "is_default": False,
        "is_unlimited": False,
        "is_active": False,
        "is_public": False,
        "feature_flags": {
            "ai_pricing": True,
            "ai_web_search": True,
            "ai_policy_analyzer": True,
            "initial_policy_check": True,
            "product_audit_log": True,
            "inventory_pallets": True,
            "marketplace_sync": True,
            "team_assistants": True,
            "public_storefront": False,
            "push_notifications": True,
        },
        "credit_weights": dict(DEFAULT_CREDIT_WEIGHTS),
    },
    {
        "code": "unlimited",
        "name": "Unlimited Internal",
        "name_es": "Interno Ilimitado",
        "description": "Unrestricted internal store plan for Tenant #1 (Rápido Pack).",
        "description_es": "Plan interno sin restricciones para Tenant #1 (Rápido Pack).",
        "monthly_price_eur": Decimal("0.00"),
        "trial_period_days": 0,
        "trial_ai_credits": None,
        "max_active_products": 0,
        "monthly_ai_credits": 999999,
        "max_photos_per_product": 10,
        "max_ai_photos_per_product": 3,
        "max_seats": 99,
        "display_order": 99,
        "is_default": False,
        "is_unlimited": True,
        "is_active": True,
        "is_public": False,
        "feature_flags": {flag: True for flag in CANONICAL_FEATURE_FLAGS},
        "credit_weights": dict(DEFAULT_CREDIT_WEIGHTS),
    },
)


def seed_default_plans(*, reset: bool = False) -> dict[str, Plan]:
    """
    Idempotently creates canonical SaaS plans and ensures Tenant #1 is linked
    to `unlimited`. Preserves runtime Superadmin edits unless `reset=True`.
    """
    plans: dict[str, Plan] = {}
    for spec in DEFAULT_PLANS_SPEC:
        defaults = {k: v for k, v in spec.items() if k != "code"}
        if reset:
            plan, _created = Plan.objects.update_or_create(code=spec["code"], defaults=defaults)
        else:
            plan, _created = Plan.objects.get_or_create(code=spec["code"], defaults=defaults)
        plans[spec["code"]] = plan

    default_org = get_default_organization()
    if default_org and "unlimited" in plans:
        Subscription.objects.get_or_create(
            organization=default_org,
            defaults={
                "plan": plans["unlimited"],
                "status": SubscriptionStatus.ACTIVE,
                "billing_provider": BillingProvider.MANUAL,
                "ai_credits_balance": plans["unlimited"].monthly_ai_credits,
            },
        )
    return plans


def get_default_plan(is_internal_store: bool = False) -> Plan:
    """
    Returns `unlimited` for internal store or the designated active default plan
    (`is_default=True, is_active=True, is_unlimited=False`), falling back gracefully.
    """
    if is_internal_store:
        plan = (
            Plan.objects.filter(code="unlimited").first()
            or Plan.objects.filter(is_unlimited=True, is_active=True).order_by("id").first()
        )
        if plan is not None:
            return plan
        return seed_default_plans()["unlimited"]

    plan = (
        Plan.objects.filter(is_default=True, is_active=True, is_unlimited=False)
        .order_by("display_order", "id")
        .first()
    )
    if plan is not None:
        return plan

    fallback_active = (
        Plan.objects.filter(is_active=True, is_unlimited=False)
        .order_by("display_order", "id")
        .first()
    )
    if fallback_active is not None:
        return fallback_active

    basic_plan = Plan.objects.filter(code="basic").first()
    if basic_plan is not None:
        return basic_plan

    free_trial = Plan.objects.filter(code="free-trial").first()
    if free_trial is not None:
        return free_trial

    return seed_default_plans()["basic"]


def get_or_create_subscription(
    organization: Organization,
    *,
    default_status: str | None = None,
    default_billing_provider: str | None = None,
    default_credits: int | None = None,
) -> Subscription:
    """
    Fetches the organization's `Subscription`, provisioning the default plan
    (`unlimited` for Tenant #1, `basic` / designated default for SaaS workspaces) if missing.
    """
    if organization is None:
        organization = get_default_organization()

    sub = Subscription.objects.select_related("plan").filter(organization=organization).first()
    if sub is not None:
        return sub

    plan = get_default_plan(is_internal_store=bool(organization.is_internal_store))
    now = timezone.now()
    resolved_status = (
        default_status
        if default_status is not None
        else (SubscriptionStatus.ACTIVE if organization.is_internal_store else SubscriptionStatus.TRIALING)
    )
    resolved_provider = (
        default_billing_provider if default_billing_provider is not None else BillingProvider.MANUAL
    )
    resolved_credits = (
        int(default_credits) if default_credits is not None else int(plan.monthly_ai_credits)
    )
    sub, _created = Subscription.objects.get_or_create(
        organization=organization,
        defaults={
            "plan": plan,
            "status": resolved_status,
            "billing_provider": resolved_provider,
            "current_period_start": now,
            "current_period_end": None if organization.is_internal_store else now + timedelta(days=30),
            "ai_credits_balance": resolved_credits,
        },
    )
    return Subscription.objects.select_related("plan").get(pk=sub.pk)


_UNSET = object()


def get_feature_override(organization: Organization) -> OrganizationFeatureOverride | None:
    if organization is None:
        return None
    return OrganizationFeatureOverride.objects.filter(organization=organization).first()


def is_unlimited_organization(organization: Organization, subscription: Subscription | None = None) -> bool:
    if organization is None:
        return True
    if organization.is_internal_store:
        return True
    sub = subscription or get_or_create_subscription(organization)
    return bool(sub.plan.is_unlimited)


def is_subscription_active(organization: Organization, subscription: Subscription | None = None) -> bool:
    """Returns True when organization is internal or its subscription is in an active/trialing state."""
    if organization is None or organization.is_internal_store:
        return True
    sub = subscription or get_or_create_subscription(organization)
    return sub.status in (SubscriptionStatus.TRIALING, SubscriptionStatus.ACTIVE)


def has_feature(
    organization: Organization,
    feature_key: str,
    *,
    subscription=_UNSET,
    override=_UNSET,
) -> bool:
    """
    Evaluates whether `organization` has access to `feature_key`.
    Precedence: inactive subscription -> explicit override -> unlimited/internal -> Plan flags.
    """
    if organization is None:
        return False
    sub = get_or_create_subscription(organization) if subscription is _UNSET else subscription
    if not is_subscription_active(organization, sub):
        return False

    eff_override = get_feature_override(organization) if override is _UNSET else override
    if eff_override and isinstance(eff_override.feature_flags_override, dict):
        if feature_key in eff_override.feature_flags_override:
            return bool(eff_override.feature_flags_override[feature_key])

    if is_unlimited_organization(organization, sub):
        return True
    return bool((sub.plan.feature_flags or {}).get(feature_key, False))


def get_limit(
    organization: Organization,
    limit_key: str,
    *,
    subscription=_UNSET,
    override=_UNSET,
) -> int | None:
    """
    Returns effective numeric cap for `max_active_products`, `monthly_ai_credits`,
    `max_photos_per_product`, `max_ai_photos_per_product`, or `max_seats`,
    returning None when unlimited.
    """
    if organization is None:
        return None
    eff_override = get_feature_override(organization) if override is _UNSET else override
    override_field = f"{limit_key}_override"
    if eff_override is not None and hasattr(eff_override, override_field):
        override_val = getattr(eff_override, override_field)
        if override_val is not None:
            return int(override_val)

    sub = get_or_create_subscription(organization) if subscription is _UNSET else subscription
    if limit_key in ("max_active_products", "monthly_ai_credits") and is_unlimited_organization(organization, sub):
        return None
    return int(getattr(sub.plan, limit_key))


def get_action_credit_cost(
    organization: Organization,
    action_key: str,
    *,
    subscription=_UNSET,
    override=_UNSET,
) -> int:
    """
    Resolves parameterized AI credit weight for `action_key`.
    Precedence: OrganizationFeatureOverride -> Plan.credit_weights -> DEFAULT_CREDIT_WEIGHTS.
    """
    if organization is not None:
        eff_override = get_feature_override(organization) if override is _UNSET else override
        if eff_override and isinstance(eff_override.credit_weights_override, dict):
            if (
                action_key in eff_override.credit_weights_override
                and eff_override.credit_weights_override[action_key] is not None
            ):
                return max(0, int(eff_override.credit_weights_override[action_key]))

        sub = get_or_create_subscription(organization) if subscription is _UNSET else subscription
        if isinstance(sub.plan.credit_weights, dict) and action_key in sub.plan.credit_weights:
            return max(0, int(sub.plan.credit_weights[action_key]))

    return max(0, int(DEFAULT_CREDIT_WEIGHTS.get(action_key, 1)))


def get_active_product_count(organization: Organization) -> int:
    """Counts non-deleted, non-sold products belonging to `organization`."""
    if organization is None:
        return 0
    return (
        Product.objects.for_organization(organization)
        .filter(is_deleted=False, is_sold=False)
        .exclude(status=ProductStatus.SOLD)
        .count()
    )


def check_product_quota(
    organization: Organization,
    additional: int = 1,
    *,
    lock: bool = False,
) -> tuple[int, int | None]:
    """
    Verifies `organization` can add/restore `additional` active products without exceeding
    its `max_active_products` cap. Pass `lock=True` inside `transaction.atomic()` to
    serialize concurrent quota checks against `Subscription`.
    """
    sub = get_or_create_subscription(organization)
    if lock:
        sub = Subscription.objects.select_for_update().select_related("plan").get(organization=organization)
    cap = get_limit(organization, "max_active_products", subscription=sub)
    current = get_active_product_count(organization)
    if cap is not None and current + additional > cap:
        raise QuotaExceededError(current=current, limit=cap)
    return current, cap


def consume_credits(
    organization: Organization,
    action_key: str,
    *,
    user=None,
    product=None,
    cost_override: int | None = None,
    metadata: dict | None = None,
) -> tuple[int, int]:
    """
    Atomically deducts parameterized AI credits from `organization`'s `Subscription`
    and records an immutable `AICreditLedger` entry.
    Unlimited organizations without a `monthly_ai_credits_override` bypass deduction with cost=0.
    """
    sub = get_or_create_subscription(organization)
    if not is_subscription_active(organization, sub):
        raise InsufficientCreditsError(
            action_key=action_key,
            required=1,
            balance=int(sub.ai_credits_balance),
            message=_("Your workspace subscription is currently paused or canceled."),
        )
    if get_limit(organization, "monthly_ai_credits", subscription=sub) is None:
        return 0, int(sub.ai_credits_balance)

    cost = max(0, int(cost_override)) if cost_override is not None else get_action_credit_cost(organization, action_key)
    acting_user = user if (user and getattr(user, "is_authenticated", False)) else None

    with transaction.atomic():
        locked_sub = Subscription.objects.select_for_update().get(organization=organization)
        if locked_sub.ai_credits_balance < cost:
            raise InsufficientCreditsError(
                action_key=action_key,
                required=cost,
                balance=locked_sub.ai_credits_balance,
            )
        if cost > 0:
            Subscription.objects.filter(pk=locked_sub.pk).update(
                ai_credits_balance=F("ai_credits_balance") - cost,
                ai_credits_used_period=F("ai_credits_used_period") + cost,
                updated_at=timezone.now(),
            )
            locked_sub.refresh_from_db(fields=["ai_credits_balance", "ai_credits_used_period"])
            AICreditLedger.objects.create(
                organization=organization,
                user=acting_user,
                product=product,
                action_key=action_key,
                delta=-cost,
                balance_after=locked_sub.ai_credits_balance,
                metadata=metadata or {},
            )
        return cost, int(locked_sub.ai_credits_balance)


def refund_credits(
    organization: Organization,
    amount: int,
    *,
    action_key: str = "refund",
    user=None,
    product=None,
    reason: str = "",
) -> int:
    """
    Atomically refunds AI credits (e.g., on upstream Gemini API failure) and logs a
    positive `AICreditLedger` entry.
    """
    sub = get_or_create_subscription(organization)
    refund_amt = max(0, int(amount))
    if refund_amt <= 0:
        return int(sub.ai_credits_balance)

    acting_user = user if (user and getattr(user, "is_authenticated", False)) else None
    with transaction.atomic():
        locked_sub = Subscription.objects.select_for_update().get(organization=organization)
        Subscription.objects.filter(pk=locked_sub.pk).update(
            ai_credits_balance=F("ai_credits_balance") + refund_amt,
            ai_credits_used_period=Greatest(Value(0), F("ai_credits_used_period") - refund_amt),
            updated_at=timezone.now(),
        )
        locked_sub.refresh_from_db(fields=["ai_credits_balance", "ai_credits_used_period"])
        AICreditLedger.objects.create(
            organization=organization,
            user=acting_user,
            product=product,
            action_key=action_key,
            delta=refund_amt,
            balance_after=locked_sub.ai_credits_balance,
            metadata={"reason": (reason or "")[:200]},
        )
        return int(locked_sub.ai_credits_balance)


def grant_credits(
    organization: Organization,
    delta: int,
    *,
    action_key: str = "admin_grant",
    user=None,
    reason: str = "",
) -> int:
    """
    Platform Superadmin helper to manually grant or deduct AI credits on an organization's
    `Subscription`, clamping remaining balance to `>= 0`.
    """
    get_or_create_subscription(organization)
    acting_user = user if (user and getattr(user, "is_authenticated", False)) else None
    with transaction.atomic():
        locked_sub = Subscription.objects.select_for_update().get(organization=organization)
        new_balance = max(0, int(locked_sub.ai_credits_balance) + int(delta))
        applied_delta = new_balance - int(locked_sub.ai_credits_balance)
        locked_sub.ai_credits_balance = new_balance
        locked_sub.save(update_fields=["ai_credits_balance", "updated_at"])
        AICreditLedger.objects.create(
            organization=organization,
            user=acting_user,
            action_key=action_key,
            delta=applied_delta,
            balance_after=new_balance,
            metadata={"reason": (reason or "")[:200]},
        )
        return new_balance


def compute_ai_listing_metrics(
    balance: int | None,
    monthly_credits: int | None,
    credit_weights: dict[str, int] | None = None,
) -> dict:
    """Translates internal AI credit counters into customer-friendly AI listings and percentage gauge metrics."""
    weights = credit_weights or DEFAULT_CREDIT_WEIGHTS
    standard_cost = max(1, int(weights.get("intake_identify", 1)) + int(weights.get("copywriting", 1)))
    if monthly_credits is None:
        return {
            "standard_listing_cost": standard_cost,
            "estimated_monthly_ai_listings": None,
            "estimated_remaining_ai_listings": None,
            "ai_capacity_percent": None,
            "ai_capacity_level": "unlimited",
        }
    monthly_int = max(0, int(monthly_credits))
    balance_int = max(0, int(balance or 0))
    estimated_monthly = monthly_int // standard_cost
    estimated_remaining = balance_int // standard_cost
    if monthly_int <= 0 or balance_int <= 0:
        pct = 0
        level = "exhausted"
    else:
        pct = max(1, min(100, round((balance_int / monthly_int) * 100)))
        level = "low" if pct <= 20 else "healthy"
    return {
        "standard_listing_cost": standard_cost,
        "estimated_monthly_ai_listings": estimated_monthly,
        "estimated_remaining_ai_listings": estimated_remaining,
        "ai_capacity_percent": pct,
        "ai_capacity_level": level,
    }


PLAN_QUOTA_NOTICE_THRESHOLD = 67
PLAN_QUOTA_LOW_THRESHOLD = 80


def _compute_cap_used_pct(used: int, cap: int | None) -> int | None:
    """Returns 0-100 percentage used for a quota axis, or None when unlimited."""
    if cap is None:
        return None
    cap_int = int(cap)
    if cap_int <= 0:
        return 100
    used_int = int(used or 0)
    if used_int <= 0:
        return 0
    if used_int >= cap_int:
        return 100
    return max(1, min(99, round((used_int / cap_int) * 100)))


def compute_plan_quota_metrics(
    *,
    active_products_count: int,
    max_active_products: int | None,
    ai_credits_balance: int | None,
    monthly_ai_credits: int | None,
) -> dict:
    """
    Combines active product count and monthly AI credits into a single bottleneck-driven
    percentage-used summary for Direction C workspace quota UI (threshold >= 67%).
    """
    products_used_pct = _compute_cap_used_pct(active_products_count, max_active_products)

    if monthly_ai_credits is None:
        ai_used_pct = None
    else:
        monthly_int = int(monthly_ai_credits)
        balance_int = max(0, int(ai_credits_balance or 0))
        ai_used_pct = _compute_cap_used_pct(max(0, monthly_int - balance_int), monthly_int)

    active_axes = [pct for pct in (products_used_pct, ai_used_pct) if pct is not None]
    if not active_axes:
        return {
            "plan_quota_used_pct": None,
            "plan_quota_products_used_pct": None,
            "plan_quota_ai_used_pct": None,
            "plan_quota_bottleneck": None,
            "plan_quota_level": "unlimited",
            "show_intake_quota_bar": False,
        }

    used_pct = max(active_axes)
    if used_pct <= 0:
        bottleneck = None
    elif products_used_pct is not None and ai_used_pct is not None:
        if products_used_pct == ai_used_pct:
            bottleneck = "both"
        elif products_used_pct > ai_used_pct:
            bottleneck = "products"
        else:
            bottleneck = "ai"
    elif products_used_pct is not None:
        bottleneck = "products"
    else:
        bottleneck = "ai"

    if used_pct >= 100:
        level = "exhausted"
    elif used_pct >= PLAN_QUOTA_LOW_THRESHOLD:
        level = "low"
    elif used_pct >= PLAN_QUOTA_NOTICE_THRESHOLD:
        level = "notice"
    else:
        level = "normal"

    return {
        "plan_quota_used_pct": used_pct,
        "plan_quota_products_used_pct": products_used_pct,
        "plan_quota_ai_used_pct": ai_used_pct,
        "plan_quota_bottleneck": bottleneck,
        "plan_quota_level": level,
        "show_intake_quota_bar": used_pct >= PLAN_QUOTA_NOTICE_THRESHOLD,
    }


def get_entitlement_snapshot(organization: Organization) -> dict:
    """Returns a complete template-friendly entitlement, usage, and credit snapshot in 3 queries."""
    sub = get_or_create_subscription(organization)
    override = get_feature_override(organization)
    flags = {
        flag: has_feature(organization, flag, subscription=sub, override=override)
        for flag in CANONICAL_FEATURE_FLAGS
    }
    weights = {
        key: get_action_credit_cost(organization, key, subscription=sub, override=override)
        for key in DEFAULT_CREDIT_WEIGHTS
    }
    max_products = get_limit(organization, "max_active_products", subscription=sub, override=override)
    monthly_credits = get_limit(organization, "monthly_ai_credits", subscription=sub, override=override)
    unlimited_credits = monthly_credits is None
    active_products_count = get_active_product_count(organization)
    ai_balance_val = int(sub.ai_credits_balance)
    listing_metrics = compute_ai_listing_metrics(
        None if unlimited_credits else ai_balance_val,
        monthly_credits,
        weights,
    )
    plan_quota_metrics = compute_plan_quota_metrics(
        active_products_count=active_products_count,
        max_active_products=max_products,
        ai_credits_balance=None if unlimited_credits else ai_balance_val,
        monthly_ai_credits=monthly_credits,
    )

    trial_days_remaining = None
    if sub.status == SubscriptionStatus.TRIALING and sub.trial_end is not None:
        seconds_left = (sub.trial_end - timezone.now()).total_seconds()
        trial_days_remaining = max(0, int(ceil(seconds_left / 86400))) if seconds_left > 0 else 0

    return {
        "plan_code": sub.plan.code,
        "plan_name": sub.plan.name,
        "plan_localized_name": sub.plan.get_localized_name(),
        "monthly_price_eur": sub.plan.monthly_price_eur,
        "trial_period_days": int(sub.plan.trial_period_days),
        "trial_ai_credits": sub.plan.trial_ai_credits,
        "promo_badge": sub.plan.get_localized_promo_badge(),
        "subscription_status": sub.status,
        "subscription_status_display": str(sub.get_status_display()),
        "billing_provider": sub.billing_provider,
        "is_pending_checkout": sub.status == SubscriptionStatus.PENDING_CHECKOUT,
        "is_past_due": sub.status == SubscriptionStatus.PAST_DUE,
        "is_canceled": sub.status in (SubscriptionStatus.CANCELED, SubscriptionStatus.PAUSED),
        "has_stripe_customer": bool(sub.stripe_customer_id),
        "can_end_trial_early": (
            sub.billing_provider == BillingProvider.STRIPE
            and bool((sub.stripe_subscription_id or "").strip())
            and sub.status == SubscriptionStatus.TRIALING
            and not sub.plan.is_unlimited
        ),
        "trial_credits_exhausted": (
            sub.status == SubscriptionStatus.TRIALING
            and ai_balance_val <= 0
        ),
        "trial_end": sub.trial_end,
        "trial_days_remaining": trial_days_remaining,
        "cancel_at_period_end": bool(sub.cancel_at_period_end),
        "has_used_trial": bool(sub.has_used_trial),
        "current_period_end": sub.current_period_end,
        "is_unlimited": is_unlimited_organization(organization, sub) and max_products is None and unlimited_credits,
        "unlimited_credits": unlimited_credits,
        "flags": flags,
        "active_products_count": active_products_count,
        "max_active_products": max_products,
        "ai_credits_balance": ai_balance_val,
        "monthly_ai_credits": monthly_credits,
        "ai_credits_used_period": int(sub.ai_credits_used_period),
        "credit_weights": weights,
        "max_photos_per_product": get_limit(organization, "max_photos_per_product", subscription=sub, override=override) or 10,
        "max_ai_photos_per_product": get_limit(organization, "max_ai_photos_per_product", subscription=sub, override=override) or 3,
        "max_seats": get_limit(organization, "max_seats", subscription=sub, override=override) or 1,
        "has_override": override is not None,
        **listing_metrics,
        **plan_quota_metrics,
    }
