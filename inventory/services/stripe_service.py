import hashlib
import logging
from datetime import datetime
from datetime import timezone as dt_timezone
from decimal import Decimal

import stripe
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.mail import send_mail
from django.db import IntegrityError, transaction
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _

from inventory.models import (
    HTTP_URL_VALIDATOR,
    AICreditLedger,
    BillingProvider,
    Organization,
    Plan,
    StripeWebhookEvent,
    StripeWebhookStatus,
    Subscription,
    SubscriptionStatus,
    TrialRedemption,
)
from inventory.services.entitlements_service import get_or_create_subscription

logger = logging.getLogger(__name__)

STRIPE_STATUS_MAP: dict[str, str] = {
    "trialing": SubscriptionStatus.TRIALING,
    "active": SubscriptionStatus.ACTIVE,
    "past_due": SubscriptionStatus.PAST_DUE,
    "unpaid": SubscriptionStatus.PAST_DUE,
    "incomplete": SubscriptionStatus.PAST_DUE,
    "canceled": SubscriptionStatus.CANCELED,
    "incomplete_expired": SubscriptionStatus.CANCELED,
    "paused": SubscriptionStatus.PAUSED,
}


class StripeBillingError(Exception):
    """Raised when a Stripe billing configuration, validation, or API operation fails."""


class StripeConfigError(StripeBillingError):
    """Raised when required Stripe credentials or environment configuration are missing."""


def _obj_get(obj, key: str, default=None):
    """Safely reads a key from either a StripeObject or a plain dict."""
    if obj is None:
        return default
    if isinstance(obj, dict):
        return obj.get(key, default)
    try:
        return getattr(obj, key)
    except AttributeError:
        try:
            return obj[key]
        except (KeyError, TypeError, IndexError):
            return default


def _nested_get(obj, *keys, default=None):
    cur = obj
    for key in keys:
        cur = _obj_get(cur, key, None)
        if cur is None:
            return default
    return cur


def _from_unix_ts(ts) -> datetime | None:
    if ts in (None, "", 0):
        return None
    try:
        return datetime.fromtimestamp(int(ts), tz=dt_timezone.utc)
    except (TypeError, ValueError, OSError):
        return None


def get_stripe_secret_key() -> str:
    return (getattr(settings, "STRIPE_SECRET_KEY", "") or "").strip()


def get_stripe_publishable_key() -> str:
    return (getattr(settings, "STRIPE_PUBLISHABLE_KEY", "") or "").strip()


def get_stripe_webhook_secret() -> str:
    return (getattr(settings, "STRIPE_WEBHOOK_SECRET", "") or "").strip()


def get_stripe_iva_tax_rate_id() -> str:
    return (getattr(settings, "STRIPE_IVA_TAX_RATE_ID", "") or "").strip()


def get_stripe_portal_configuration_id() -> str:
    return (getattr(settings, "STRIPE_PORTAL_CONFIGURATION_ID", "") or "").strip()


def is_stripe_configured() -> bool:
    return bool(get_stripe_secret_key())


def is_stripe_test_mode() -> bool:
    secret_key = get_stripe_secret_key()
    return secret_key.startswith("sk_test_") or secret_key.startswith("rk_test_")


def get_stripe_mode_label() -> str:
    secret_key = get_stripe_secret_key()
    if not secret_key:
        return "unconfigured"
    if is_stripe_test_mode():
        return "sandbox"
    return "live"


def _mask_key_prefix(val: str) -> str:
    cleaned = (val or "").strip()
    if not cleaned:
        return ""
    if len(cleaned) <= 12:
        return cleaned[:4] + "..."
    return f"{cleaned[:10]}...{cleaned[-4:]}"


def get_stripe_config_status() -> dict:
    secret_key = get_stripe_secret_key()
    pub_key = get_stripe_publishable_key()
    webhook_secret = get_stripe_webhook_secret()
    iva_tax_rate = get_stripe_iva_tax_rate_id()
    portal_cfg = get_stripe_portal_configuration_id()
    return {
        "mode": get_stripe_mode_label(),
        "is_configured": bool(secret_key),
        "is_test_mode": is_stripe_test_mode(),
        "has_secret_key": bool(secret_key),
        "secret_key_preview": _mask_key_prefix(secret_key),
        "has_publishable_key": bool(pub_key),
        "publishable_key_preview": _mask_key_prefix(pub_key),
        "has_webhook_secret": bool(webhook_secret),
        "has_iva_tax_rate": bool(iva_tax_rate),
        "iva_tax_rate_id": iva_tax_rate,
        "has_portal_configuration": bool(portal_cfg),
        "portal_configuration_id": portal_cfg,
    }


def canonicalize_email(email: str) -> str:
    """
    Normalizes an email address to defeat `+alias` and Gmail dot variations
    while preserving non-Gmail local-part semantics.
    """
    cleaned = (email or "").strip().lower()
    if "@" not in cleaned:
        return cleaned
    local, domain = cleaned.split("@", 1)
    if "+" in local:
        local = local.split("+", 1)[0]
    if domain in ("gmail.com", "googlemail.com"):
        domain = "gmail.com"
        local = local.replace(".", "")
    return f"{local}@{domain}"


def hash_trial_email(email: str) -> str:
    canonical = canonicalize_email(email)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def is_trial_eligible(
    organization: Organization | None,
    email: str | None,
    plan: Plan,
    *,
    force_ineligible: bool = False,
) -> tuple[bool, str]:
    """
    Determines whether `organization` + `email` can claim a free trial on `plan`.
    Returns `(eligible, reason_code)`.
    """
    if force_ineligible:
        return False, "simulated_repeat"
    if int(plan.trial_period_days or 0) <= 0 or Decimal(plan.monthly_price_eur or 0) <= Decimal("0.00"):
        return False, "plan_has_no_trial"

    if organization is not None:
        sub = Subscription.objects.filter(organization=organization).first()
        if sub is not None and sub.has_used_trial:
            return False, "org_used"
        owner_email = getattr(getattr(organization, "owner", None), "email", "") or ""
        if owner_email and TrialRedemption.objects.filter(email_hash=hash_trial_email(owner_email)).exists():
            return False, "email_used"

    cleaned_email = (email or "").strip()
    if cleaned_email and TrialRedemption.objects.filter(email_hash=hash_trial_email(cleaned_email)).exists():
        return False, "email_used"

    return True, "eligible"


def record_trial_redemption(
    *,
    organization: Organization | None,
    email: str,
    plan_code: str,
    stripe_customer_id: str = "",
    stripe_subscription_id: str = "",
) -> TrialRedemption | None:
    cleaned_email = (email or "").strip()
    if not cleaned_email or "@" not in cleaned_email:
        return None
    email_hash = hash_trial_email(cleaned_email)
    obj, _created = TrialRedemption.objects.get_or_create(
        email_hash=email_hash,
        defaults={
            "organization": organization,
            "plan_code": (plan_code or "")[:50],
            "stripe_customer_id": (stripe_customer_id or "")[:120],
            "stripe_subscription_id": (stripe_subscription_id or "")[:120],
        },
    )
    return obj


def _require_secret_key() -> str:
    secret_key = get_stripe_secret_key()
    if not secret_key:
        raise StripeConfigError(_("Online payments are not configured yet."))
    return secret_key


def ensure_stripe_customer(organization: Organization, *, email: str, name: str = "") -> str:
    """Returns an existing Stripe Customer ID or creates and persists a new Stripe Customer."""
    secret_key = _require_secret_key()
    sub = get_or_create_subscription(organization)
    if sub.stripe_customer_id:
        return sub.stripe_customer_id

    clean_email = (email or getattr(getattr(organization, "owner", None), "email", "") or "").strip()
    clean_name = (name or organization.name or "").strip()[:150]
    try:
        customer = stripe.Customer.create(
            api_key=secret_key,
            email=clean_email or None,
            name=clean_name or None,
            metadata={
                "organization_id": str(organization.pk),
                "organization_slug": organization.slug,
            },
        )
    except stripe.StripeError as exc:
        logger.error("Stripe Customer.create failed for org=%s: %s", organization.pk, exc)
        raise StripeBillingError(_("Unable to initialize your billing profile right now.")) from exc

    customer_id = str(_obj_get(customer, "id", "") or "")
    if not customer_id:
        raise StripeBillingError(_("Payment provider returned an invalid billing profile identifier."))

    with transaction.atomic():
        locked_sub = Subscription.objects.select_for_update().get(pk=sub.pk)
        if not locked_sub.stripe_customer_id:
            locked_sub.stripe_customer_id = customer_id
            locked_sub.save(update_fields=["stripe_customer_id", "updated_at"])
        return locked_sub.stripe_customer_id


def create_checkout_session(
    *,
    organization: Organization,
    plan: Plan,
    user_email: str,
    success_url: str,
    cancel_url: str,
    lang: str = "es",
    force_ineligible_trial: bool = False,
) -> dict:
    """
    Creates a Stripe-hosted subscription Checkout Session with card upfront, fixed
    tax-exclusive 21% Spanish IVA, optional NIF/CIF collection, trial eligibility
    check, and mutually exclusive coupon offer vs. promo code box.
    """
    secret_key = _require_secret_key()
    if not plan.is_active or plan.is_unlimited:
        raise StripeBillingError(_("The selected plan is not available for self-service checkout."))
    if not (plan.stripe_price_id or "").strip():
        raise StripeConfigError(
            _("Plan '%(name)s' is not yet available for online checkout.") % {"name": plan.get_localized_name()}
        )

    customer_id = ensure_stripe_customer(organization, email=user_email, name=organization.name)
    eligible, trial_reason = is_trial_eligible(
        organization,
        user_email,
        plan,
        force_ineligible=force_ineligible_trial,
    )

    subscription_data: dict = {
        "metadata": {
            "organization_id": str(organization.pk),
            "plan_id": str(plan.pk),
            "plan_code": plan.code,
        }
    }
    iva_tax_rate_id = get_stripe_iva_tax_rate_id()
    if iva_tax_rate_id:
        subscription_data["default_tax_rates"] = [iva_tax_rate_id]
    if eligible and int(plan.trial_period_days or 0) > 0:
        subscription_data["trial_period_days"] = int(plan.trial_period_days)

    checkout_kwargs: dict = {
        "api_key": secret_key,
        "mode": "subscription",
        "customer": customer_id,
        "line_items": [{"price": plan.stripe_price_id.strip(), "quantity": 1}],
        "payment_method_collection": "always",
        "billing_address_collection": "required",
        "tax_id_collection": {"enabled": True},
        "customer_update": {"address": "auto", "name": "auto"},
        "locale": "es" if (lang or "").lower().startswith("es") else "en",
        "client_reference_id": str(organization.pk),
        "metadata": {
            "organization_id": str(organization.pk),
            "plan_id": str(plan.pk),
            "plan_code": plan.code,
            "grant_trial": "1" if eligible else "0",
            "trial_reason": trial_reason,
        },
        "subscription_data": subscription_data,
        "success_url": success_url,
        "cancel_url": cancel_url,
    }

    coupon_id = (plan.stripe_coupon_id or "").strip()
    if coupon_id:
        checkout_kwargs["discounts"] = [{"coupon": coupon_id}]
    else:
        checkout_kwargs["allow_promotion_codes"] = True

    try:
        session = stripe.checkout.Session.create(**checkout_kwargs)
    except stripe.StripeError as exc:
        logger.error("Stripe checkout.Session.create failed for org=%s plan=%s: %s", organization.pk, plan.code, exc)
        raise StripeBillingError(_("Unable to start online checkout right now. Please try again.")) from exc

    session_url = str(_obj_get(session, "url", "") or "")
    session_id = str(_obj_get(session, "id", "") or "")
    if not session_url:
        raise StripeBillingError(_("Checkout did not return a payment link."))
    return {
        "id": session_id,
        "url": session_url,
        "grant_trial": eligible,
        "trial_reason": trial_reason,
    }


def create_portal_session(
    *,
    organization: Organization,
    return_url: str,
    target_plan: Plan | None = None,
) -> dict:
    """Creates a Stripe Billing Customer Portal session for self-service billing management."""
    secret_key = _require_secret_key()
    sub = get_or_create_subscription(organization)
    if not sub.stripe_customer_id:
        raise StripeBillingError(_("No billing profile exists for this workspace yet."))

    portal_kwargs: dict = {
        "api_key": secret_key,
        "customer": sub.stripe_customer_id,
        "return_url": return_url,
    }
    portal_cfg = get_stripe_portal_configuration_id()
    if portal_cfg:
        portal_kwargs["configuration"] = portal_cfg

    if (
        target_plan is not None
        and (target_plan.stripe_price_id or "").strip()
        and sub.stripe_subscription_id
    ):
        try:
            stripe_sub = stripe.Subscription.retrieve(sub.stripe_subscription_id, api_key=secret_key)
            first_item = _nested_get(stripe_sub, "items", "data")
            first_item_id = _obj_get(first_item[0], "id") if first_item else None
            if first_item_id:
                portal_kwargs["flow_data"] = {
                    "type": "subscription_update_confirm",
                    "subscription_update_confirm": {
                        "subscription": sub.stripe_subscription_id,
                        "items": [
                            {
                                "id": first_item_id,
                                "quantity": 1,
                                "price": target_plan.stripe_price_id.strip(),
                            }
                        ],
                    },
                }
        except stripe.StripeError as exc:
            logger.warning("Portal deep-link lookup fell back to standard portal: %s", exc)

    try:
        session = stripe.billing_portal.Session.create(**portal_kwargs)
    except stripe.StripeError as exc:
        logger.error("Stripe billing_portal.Session.create failed for org=%s: %s", organization.pk, exc)
        raise StripeBillingError(_("Unable to open the billing portal right now.")) from exc

    return {
        "id": str(_obj_get(session, "id", "") or ""),
        "url": str(_obj_get(session, "url", "") or ""),
    }


def _extract_stripe_sub_price_and_periods(stripe_sub) -> tuple[str | None, datetime | None, datetime | None]:
    items_data = _nested_get(stripe_sub, "items", "data") or []
    first_item = items_data[0] if items_data else None
    price_id = _nested_get(first_item, "price", "id") or _nested_get(stripe_sub, "plan", "id")
    period_start = _from_unix_ts(_obj_get(stripe_sub, "current_period_start")) or _from_unix_ts(
        _obj_get(first_item, "current_period_start")
    )
    period_end = _from_unix_ts(_obj_get(stripe_sub, "current_period_end")) or _from_unix_ts(
        _obj_get(first_item, "current_period_end")
    )
    return (str(price_id) if price_id else None), period_start, period_end


def _resolve_plan_for_stripe(plan_code: str | None = None, price_id: str | None = None) -> Plan | None:
    if price_id:
        found = Plan.objects.filter(stripe_price_id=str(price_id).strip()).order_by("id").first()
        if found is not None:
            return found
    if plan_code:
        return Plan.objects.filter(code=str(plan_code).strip()).first()
    return None


def sync_subscription_from_stripe(
    organization: Organization,
    stripe_sub,
    *,
    target_plan: Plan | None = None,
    checkout_email: str = "",
    allow_replace_subscription: bool = False,
    latest_invoice=None,
) -> Subscription:
    """
    Idempotently synchronizes a `Subscription` row from an authoritative Stripe Subscription object.
    Grants capped `trial_ai_credits` exactly once on first `TRIALING` entry without recharging,
    and unlocks `monthly_ai_credits` once per paid invoice when `latest_invoice` is already paid.
    """
    stripe_sub_id = str(_obj_get(stripe_sub, "id", "") or "")
    stripe_customer_id = str(_obj_get(stripe_sub, "customer", "") or "")
    raw_status = str(_obj_get(stripe_sub, "status", "") or "").lower()
    mapped_status = STRIPE_STATUS_MAP.get(raw_status, SubscriptionStatus.ACTIVE)

    price_id, period_start, period_end = _extract_stripe_sub_price_and_periods(stripe_sub)
    trial_end = _from_unix_ts(_obj_get(stripe_sub, "trial_end"))
    cancel_at_period_end = bool(_obj_get(stripe_sub, "cancel_at_period_end", False))
    meta_plan_code = _nested_get(stripe_sub, "metadata", "plan_code")

    resolved_plan = target_plan or _resolve_plan_for_stripe(meta_plan_code, price_id)

    sub = get_or_create_subscription(organization)
    with transaction.atomic():
        locked_sub = Subscription.objects.select_for_update().select_related("plan").get(pk=sub.pk)
        if (
            not allow_replace_subscription
            and locked_sub.stripe_subscription_id
            and stripe_sub_id
            and locked_sub.stripe_subscription_id != stripe_sub_id
        ):
            return locked_sub

        if resolved_plan is not None:
            locked_sub.plan = resolved_plan
        locked_sub.billing_provider = BillingProvider.STRIPE
        if stripe_customer_id:
            locked_sub.stripe_customer_id = stripe_customer_id
        if stripe_sub_id:
            locked_sub.stripe_subscription_id = stripe_sub_id
        if price_id:
            locked_sub.stripe_price_id = price_id
        locked_sub.status = mapped_status
        locked_sub.trial_end = trial_end
        if period_start is not None:
            locked_sub.current_period_start = period_start
        if period_end is not None:
            locked_sub.current_period_end = period_end
        locked_sub.cancel_at_period_end = cancel_at_period_end

        if mapped_status == SubscriptionStatus.TRIALING:
            locked_sub.has_used_trial = True
            already_granted = bool(
                stripe_sub_id
                and AICreditLedger.objects.filter(
                    organization=organization,
                    action_key="trial_grant",
                    metadata__stripe_subscription_id=stripe_sub_id,
                ).exists()
            )
            if not already_granted:
                trial_credits = locked_sub.plan.effective_trial_ai_credits
                locked_sub.ai_credits_balance = trial_credits
                locked_sub.ai_credits_used_period = 0
                AICreditLedger.objects.create(
                    organization=organization,
                    action_key="trial_grant",
                    delta=trial_credits,
                    balance_after=trial_credits,
                    metadata={
                        "plan_code": locked_sub.plan.code,
                        "stripe_subscription_id": stripe_sub_id,
                    },
                )
        elif mapped_status == SubscriptionStatus.ACTIVE and latest_invoice is not None and not isinstance(latest_invoice, str):
            inv_id = str(_obj_get(latest_invoice, "id", "") or "")
            inv_status = str(_obj_get(latest_invoice, "status", "") or "").lower()
            amount_paid = int(_obj_get(latest_invoice, "amount_paid", 0) or 0)
            if inv_status == "paid" and amount_paid > 0 and (not inv_id or locked_sub.last_paid_invoice_id != inv_id):
                new_balance = int(locked_sub.plan.monthly_ai_credits)
                old_balance = int(locked_sub.ai_credits_balance)
                locked_sub.ai_credits_balance = new_balance
                locked_sub.ai_credits_used_period = 0
                if inv_id:
                    locked_sub.last_paid_invoice_id = inv_id
                AICreditLedger.objects.create(
                    organization=organization,
                    action_key="stripe_cycle_reset",
                    delta=new_balance - old_balance,
                    balance_after=new_balance,
                    metadata={
                        "invoice_id": inv_id,
                        "plan_code": locked_sub.plan.code,
                        "amount_paid": amount_paid,
                    },
                )
        elif mapped_status == SubscriptionStatus.CANCELED:
            locked_sub.ai_credits_balance = 0

        locked_sub.save()

    if mapped_status == SubscriptionStatus.TRIALING:
        owner_email = getattr(getattr(organization, "owner", None), "email", "") or ""
        for email_candidate in (owner_email, checkout_email):
            if email_candidate:
                record_trial_redemption(
                    organization=organization,
                    email=email_candidate,
                    plan_code=locked_sub.plan.code,
                    stripe_customer_id=stripe_customer_id,
                    stripe_subscription_id=stripe_sub_id,
                )

    return Subscription.objects.select_related("plan").get(pk=locked_sub.pk)


def sync_checkout_session_by_id(session_id: str, *, organization: Organization) -> Subscription | None:
    """Server-side post-Checkout fallback sync on `/billing/success/?session_id=...`."""
    clean_id = (session_id or "").strip()
    if not clean_id or not is_stripe_configured():
        return None
    secret_key = _require_secret_key()
    try:
        session = stripe.checkout.Session.retrieve(
            clean_id,
            expand=["subscription", "subscription.latest_invoice"],
            api_key=secret_key,
        )
    except stripe.StripeError as exc:
        logger.warning("Failed to retrieve Checkout Session %s: %s", clean_id, exc)
        return None

    meta_org_id = _nested_get(session, "metadata", "organization_id") or _obj_get(session, "client_reference_id")
    session_customer = str(_obj_get(session, "customer", "") or "")
    sub = Subscription.objects.filter(organization=organization).first()
    matches_org = (
        (meta_org_id is not None and str(meta_org_id) == str(organization.pk))
        or (sub is not None and sub.stripe_customer_id and session_customer == sub.stripe_customer_id)
    )
    if not matches_org:
        return None

    stripe_sub = _obj_get(session, "subscription")
    if isinstance(stripe_sub, str) and stripe_sub:
        try:
            stripe_sub = stripe.Subscription.retrieve(
                stripe_sub,
                expand=["latest_invoice"],
                api_key=secret_key,
            )
        except stripe.StripeError as exc:
            logger.warning("Failed retrieving Stripe subscription %s on success redirect: %s", stripe_sub, exc)
            return None
    if stripe_sub is None:
        return None

    latest_invoice = _obj_get(stripe_sub, "latest_invoice")
    raw_sub_status = str(_obj_get(stripe_sub, "status", "") or "").lower()
    if isinstance(latest_invoice, str) and latest_invoice and raw_sub_status == "active":
        try:
            latest_invoice = stripe.Invoice.retrieve(latest_invoice, api_key=secret_key)
        except stripe.StripeError as exc:
            logger.warning("Failed retrieving latest invoice %s on checkout sync: %s", latest_invoice, exc)
            latest_invoice = None

    plan_code = _nested_get(session, "metadata", "plan_code")
    target_plan = _resolve_plan_for_stripe(plan_code)
    checkout_email = str(_nested_get(session, "customer_details", "email") or "")
    return sync_subscription_from_stripe(
        organization,
        stripe_sub,
        target_plan=target_plan,
        checkout_email=checkout_email,
        allow_replace_subscription=True,
        latest_invoice=latest_invoice,
    )


def _resolve_org_from_stripe_ids(*, org_id=None, customer_id: str = "", subscription_id: str = "") -> Organization | None:
    if org_id:
        try:
            org = Organization.objects.select_related("owner").filter(pk=int(org_id)).first()
            if org is not None:
                return org
        except (TypeError, ValueError):
            pass
    if subscription_id:
        sub = Subscription.objects.select_related("organization__owner").filter(
            stripe_subscription_id=subscription_id
        ).first()
        if sub is not None:
            return sub.organization
    if customer_id:
        sub = Subscription.objects.select_related("organization__owner").filter(
            stripe_customer_id=customer_id
        ).first()
        if sub is not None:
            return sub.organization
    return None


def _send_trial_will_end_email(organization: Organization, subscription: Subscription) -> None:
    owner_email = getattr(getattr(organization, "owner", None), "email", "") or ""
    if not owner_email:
        return
    brand_name = getattr(settings, "SAAS_BRAND_NAME", "Rápido Pack")
    domain = getattr(settings, "SAAS_DOMAIN", "rapidopack.es")
    account_url = f"https://{domain}{reverse('inventory:account_dashboard')}"
    end_str = timezone.localtime(subscription.trial_end).strftime("%d/%m/%Y") if subscription.trial_end else ""
    subject = _("%(brand)s — Your %(plan)s free trial ends soon") % {
        "brand": brand_name,
        "plan": subscription.plan.get_localized_name(),
    }
    body = _(
        "Hello %(name)s,\n\n"
        "Your %(plan)s free trial for %(workspace)s ends on %(end_date)s.\n"
        "Your saved payment method will then be charged %(price)s € + 21%% VAT/month and your full monthly AI allowance will unlock.\n\n"
        "Manage or cancel anytime from your account:\n%(url)s\n"
    ) % {
        "name": getattr(organization.owner, "first_name", "") or owner_email,
        "plan": subscription.plan.get_localized_name(),
        "workspace": organization.name,
        "end_date": end_str or _("shortly"),
        "price": subscription.plan.monthly_price_eur,
        "url": account_url,
    }
    try:
        send_mail(
            subject=str(subject),
            message=str(body),
            from_email=getattr(settings, "DEFAULT_FROM_EMAIL", "Rápido Pack <no-reply@rapidopack.es>"),
            recipient_list=[owner_email],
            fail_silently=True,
        )
    except Exception as exc:
        logger.warning("Failed sending trial_will_end email to %s: %s", owner_email, exc)


def _handle_checkout_completed(obj, secret_key: str) -> tuple[Organization | None, dict]:
    org_id = _nested_get(obj, "metadata", "organization_id") or _obj_get(obj, "client_reference_id")
    customer_id = str(_obj_get(obj, "customer", "") or "")
    sub_ref = _obj_get(obj, "subscription")
    sub_id = str(_obj_get(sub_ref, "id", "") or (sub_ref if isinstance(sub_ref, str) else ""))
    org = _resolve_org_from_stripe_ids(org_id=org_id, customer_id=customer_id, subscription_id=sub_id)
    summary = {
        "customer_id": customer_id,
        "subscription_id": sub_id,
        "plan_code": str(_nested_get(obj, "metadata", "plan_code") or ""),
        "status": str(_obj_get(obj, "status", "") or ""),
    }
    if org is None or not sub_id:
        return org, summary

    stripe_sub = sub_ref if isinstance(sub_ref, dict) or _obj_get(sub_ref, "status") else None
    if stripe_sub is None:
        stripe_sub = stripe.Subscription.retrieve(sub_id, api_key=secret_key)

    target_plan = _resolve_plan_for_stripe(_nested_get(obj, "metadata", "plan_code"))
    checkout_email = str(_nested_get(obj, "customer_details", "email") or "")
    synced = sync_subscription_from_stripe(
        org,
        stripe_sub,
        target_plan=target_plan,
        checkout_email=checkout_email,
        allow_replace_subscription=True,
        latest_invoice=_obj_get(stripe_sub, "latest_invoice"),
    )
    summary["synced_status"] = synced.status
    return org, summary


def _extract_invoice_subscription_id(obj) -> str:
    direct = _obj_get(obj, "subscription")
    if direct:
        return str(_obj_get(direct, "id", "") or direct)
    nested = _nested_get(obj, "parent", "subscription_details", "subscription")
    if nested:
        return str(_obj_get(nested, "id", "") or nested)
    return ""


def _apply_paid_invoice_to_subscription(
    locked_sub: Subscription,
    *,
    org: Organization,
    stripe_sub,
    invoice_id: str,
    amount_paid: int,
    customer_id: str = "",
    sub_id: str = "",
    early_conversion: bool = False,
) -> bool:
    """
    Idempotently applies a settled first/recurring invoice inside an active row lock,
    resetting monthly AI credits and activating the subscription.
    Returns False when `invoice_id` was already applied.
    """
    if invoice_id and locked_sub.last_paid_invoice_id == invoice_id:
        return False

    if stripe_sub is not None:
        price_id, period_start, period_end = _extract_stripe_sub_price_and_periods(stripe_sub)
        matched_plan = _resolve_plan_for_stripe(
            _nested_get(stripe_sub, "metadata", "plan_code"),
            price_id,
        )
        if matched_plan is not None:
            locked_sub.plan = matched_plan
        if price_id:
            locked_sub.stripe_price_id = price_id
        if period_start is not None:
            locked_sub.current_period_start = period_start
        if period_end is not None:
            locked_sub.current_period_end = period_end
        locked_sub.trial_end = _from_unix_ts(_obj_get(stripe_sub, "trial_end"))
        locked_sub.cancel_at_period_end = bool(_obj_get(stripe_sub, "cancel_at_period_end", False))

    if early_conversion:
        locked_sub.cancel_at_period_end = False

    new_balance = int(locked_sub.plan.monthly_ai_credits)
    old_balance = int(locked_sub.ai_credits_balance)
    locked_sub.billing_provider = BillingProvider.STRIPE
    if customer_id:
        locked_sub.stripe_customer_id = customer_id
    if sub_id:
        locked_sub.stripe_subscription_id = sub_id
    locked_sub.status = SubscriptionStatus.ACTIVE
    locked_sub.ai_credits_balance = new_balance
    locked_sub.ai_credits_used_period = 0
    if invoice_id:
        locked_sub.last_paid_invoice_id = invoice_id
    locked_sub.save()

    metadata = {
        "invoice_id": invoice_id,
        "plan_code": locked_sub.plan.code,
        "amount_paid": amount_paid,
    }
    if early_conversion:
        metadata["early_trial_conversion"] = True

    AICreditLedger.objects.create(
        organization=org,
        action_key="stripe_cycle_reset",
        delta=new_balance - old_balance,
        balance_after=new_balance,
        metadata=metadata,
    )
    return True


def end_trial_and_pay_now(organization: Organization) -> dict:
    """
    Terminates an active Stripe TRIALING subscription immediately (`trial_end='now'`),
    attempts collection of the first recurring invoice, and either unlocks full monthly
    AI credits idempotently or returns a `hosted_invoice_url` for 3DS/SCA action.
    """
    if not getattr(settings, "IS_SAAS_MODE", False):
        raise StripeBillingError(_("Online billing is only active in SaaS mode."))

    secret_key = _require_secret_key()
    sub = get_or_create_subscription(organization)
    sub_id = (sub.stripe_subscription_id or "").strip()
    if (
        sub.billing_provider != BillingProvider.STRIPE
        or not sub_id
        or sub.plan.is_unlimited
    ):
        raise StripeBillingError(_("Early plan activation is only available for online trial subscriptions."))

    if sub.status == SubscriptionStatus.ACTIVE:
        return {"outcome": "already_active", "invoice_id": None, "hosted_invoice_url": None, "subscription": sub}
    if sub.status not in (SubscriptionStatus.TRIALING, SubscriptionStatus.PAST_DUE):
        raise StripeBillingError(_("Your workspace does not have an active trial eligible for early activation."))

    try:
        if sub.status == SubscriptionStatus.TRIALING:
            try:
                stripe_sub = stripe.Subscription.modify(
                    sub_id,
                    trial_end="now",
                    proration_behavior="none",
                    cancel_at_period_end=False,
                    expand=["latest_invoice"],
                    idempotency_key=f"end_trial_now:{sub.pk}:{sub_id}",
                    api_key=secret_key,
                )
            except stripe.InvalidRequestError:
                stripe_sub = stripe.Subscription.retrieve(
                    sub_id,
                    expand=["latest_invoice"],
                    api_key=secret_key,
                )
        else:
            stripe_sub = stripe.Subscription.retrieve(
                sub_id,
                expand=["latest_invoice"],
                api_key=secret_key,
            )
    except stripe.StripeError as exc:
        logger.error("Stripe end_trial_and_pay_now failed loading sub=%s: %s", sub_id, exc)
        raise StripeBillingError(_("Unable to activate your full plan right now. Please try again.")) from exc

    invoice = _obj_get(stripe_sub, "latest_invoice")
    if isinstance(invoice, str):
        inv_id = invoice
        try:
            invoice = stripe.Invoice.retrieve(inv_id, api_key=secret_key)
        except stripe.StripeError as exc:
            logger.error("Stripe Invoice.retrieve failed inv=%s: %s", inv_id, exc)
            raise StripeBillingError(_("Unable to prepare your first invoice right now. Please try again.")) from exc
    elif invoice is None:
        raise StripeBillingError(_("Unable to prepare your first invoice right now. Please try again."))

    inv_id = str(_obj_get(invoice, "id", "") or "")
    inv_status = str(_obj_get(invoice, "status", "") or "").lower()

    try:
        if inv_status == "draft" and inv_id:
            try:
                invoice = stripe.Invoice.finalize_invoice(inv_id, api_key=secret_key)
                inv_status = str(_obj_get(invoice, "status", "") or "").lower()
            except stripe.InvalidRequestError:
                invoice = stripe.Invoice.retrieve(inv_id, api_key=secret_key)
                inv_status = str(_obj_get(invoice, "status", "") or "").lower()
        if inv_status == "open" and inv_id:
            try:
                invoice = stripe.Invoice.pay(inv_id, api_key=secret_key)
                inv_status = str(_obj_get(invoice, "status", "") or "").lower()
            except (stripe.CardError, stripe.InvalidRequestError):
                invoice = stripe.Invoice.retrieve(inv_id, api_key=secret_key)
                inv_status = str(_obj_get(invoice, "status", "") or "").lower()
    except stripe.StripeError as exc:
        logger.error("Stripe invoice settlement error inv=%s sub=%s: %s", inv_id, sub_id, exc)
        raise StripeBillingError(
            _("Unable to process payment automatically. Please check your payment method in the billing portal.")
        ) from exc

    if inv_status == "paid":
        try:
            fresh_sub = stripe.Subscription.retrieve(sub_id, api_key=secret_key)
        except stripe.StripeError:
            fresh_sub = stripe_sub
        amount_paid = int(_obj_get(invoice, "amount_paid", 0) or 0)
        with transaction.atomic():
            locked_sub = Subscription.objects.select_for_update().select_related("plan").get(pk=sub.pk)
            _apply_paid_invoice_to_subscription(
                locked_sub,
                org=organization,
                stripe_sub=fresh_sub,
                invoice_id=inv_id,
                amount_paid=amount_paid,
                customer_id=str(_obj_get(fresh_sub, "customer", "") or sub.stripe_customer_id or ""),
                sub_id=sub_id,
                early_conversion=True,
            )
        return {"outcome": "paid", "invoice_id": inv_id, "hosted_invoice_url": None, "subscription": locked_sub}

    hosted_url = str(_obj_get(invoice, "hosted_invoice_url", "") or "").strip()
    if inv_status == "open" and hosted_url:
        try:
            HTTP_URL_VALIDATOR(hosted_url)
            if not hosted_url.lower().startswith("https://"):
                raise ValidationError("HTTPS required for hosted payment URL.")
        except ValidationError as exc:
            raise StripeBillingError(_("Invalid payment confirmation link returned.")) from exc

        with transaction.atomic():
            locked_sub = Subscription.objects.select_for_update().get(pk=sub.pk)
            _price_id, period_start, period_end = _extract_stripe_sub_price_and_periods(stripe_sub)
            if period_start is not None:
                locked_sub.current_period_start = period_start
            if period_end is not None:
                locked_sub.current_period_end = period_end
            locked_sub.trial_end = _from_unix_ts(_obj_get(stripe_sub, "trial_end"))
            locked_sub.cancel_at_period_end = False
            locked_sub.save(
                update_fields=[
                    "current_period_start",
                    "current_period_end",
                    "trial_end",
                    "cancel_at_period_end",
                    "updated_at",
                ]
            )
        return {"outcome": "action_required", "invoice_id": inv_id, "hosted_invoice_url": hosted_url, "subscription": locked_sub}

    raise StripeBillingError(
        _("Unable to charge the first invoice automatically. Please update your payment method in the billing portal.")
    )


def _handle_invoice_paid(obj, secret_key: str) -> tuple[Organization | None, dict]:
    invoice_id = str(_obj_get(obj, "id", "") or "")
    customer_id = str(_obj_get(obj, "customer", "") or "")
    sub_id = _extract_invoice_subscription_id(obj)
    amount_paid = int(_obj_get(obj, "amount_paid", 0) or 0)
    currency = str(_obj_get(obj, "currency", "eur") or "eur").lower()
    billing_reason = str(_obj_get(obj, "billing_reason", "") or "")

    org = _resolve_org_from_stripe_ids(customer_id=customer_id, subscription_id=sub_id)
    summary = {
        "invoice_id": invoice_id,
        "customer_id": customer_id,
        "subscription_id": sub_id,
        "amount_paid": amount_paid,
        "currency": currency,
        "billing_reason": billing_reason,
    }
    if org is None:
        return None, summary

    sub = get_or_create_subscription(org)
    if sub.stripe_subscription_id and sub_id and sub.stripe_subscription_id != sub_id:
        summary["note"] = "stale_subscription_ignored"
        return org, summary
    if invoice_id and sub.last_paid_invoice_id == invoice_id:
        summary["dedup"] = "already_applied"
        return org, summary

    stripe_sub = None
    if sub_id:
        stripe_sub = stripe.Subscription.retrieve(sub_id, api_key=secret_key)

    stripe_sub_status = str(_obj_get(stripe_sub, "status", "") or "").lower()
    is_zero_trial_invoice = amount_paid <= 0 and (
        stripe_sub_status == "trialing" or sub.status == SubscriptionStatus.TRIALING
    )

    with transaction.atomic():
        locked_sub = Subscription.objects.select_for_update().select_related("plan").get(pk=sub.pk)
        if locked_sub.stripe_subscription_id and sub_id and locked_sub.stripe_subscription_id != sub_id:
            summary["note"] = "stale_subscription_ignored"
            return org, summary
        if invoice_id and locked_sub.last_paid_invoice_id == invoice_id:
            summary["dedup"] = "already_applied"
            return org, summary

        if is_zero_trial_invoice:
            if invoice_id:
                locked_sub.last_paid_invoice_id = invoice_id
                locked_sub.save(update_fields=["last_paid_invoice_id", "updated_at"])
            summary["credit_action"] = "trial_zero_invoice_ignored"
            return org, summary

        applied = _apply_paid_invoice_to_subscription(
            locked_sub,
            org=org,
            stripe_sub=stripe_sub,
            invoice_id=invoice_id,
            amount_paid=amount_paid,
            customer_id=customer_id,
            sub_id=sub_id,
            early_conversion=False,
        )
        if not applied:
            summary["dedup"] = "already_applied"
            return org, summary
    summary["credit_action"] = "monthly_credits_unlocked"
    return org, summary


def _handle_invoice_payment_failed(obj) -> tuple[Organization | None, dict]:
    invoice_id = str(_obj_get(obj, "id", "") or "")
    customer_id = str(_obj_get(obj, "customer", "") or "")
    sub_id = _extract_invoice_subscription_id(obj)
    org = _resolve_org_from_stripe_ids(customer_id=customer_id, subscription_id=sub_id)
    summary = {
        "invoice_id": invoice_id,
        "customer_id": customer_id,
        "subscription_id": sub_id,
        "status": "payment_failed",
    }
    if org is None:
        return None, summary

    with transaction.atomic():
        locked_sub = Subscription.objects.select_for_update().filter(organization=org).first()
        if locked_sub is not None:
            if locked_sub.stripe_subscription_id and sub_id and locked_sub.stripe_subscription_id != sub_id:
                summary["note"] = "stale_subscription_ignored"
                return org, summary
            locked_sub.status = SubscriptionStatus.PAST_DUE
            locked_sub.save(update_fields=["status", "updated_at"])
    return org, summary


def _handle_subscription_updated(obj) -> tuple[Organization | None, dict]:
    sub_id = str(_obj_get(obj, "id", "") or "")
    customer_id = str(_obj_get(obj, "customer", "") or "")
    org_id = _nested_get(obj, "metadata", "organization_id")
    org = _resolve_org_from_stripe_ids(org_id=org_id, customer_id=customer_id, subscription_id=sub_id)
    summary = {
        "subscription_id": sub_id,
        "customer_id": customer_id,
        "status": str(_obj_get(obj, "status", "") or ""),
    }
    if org is None:
        return None, summary
    existing = Subscription.objects.filter(organization=org).first()
    if existing is not None and existing.stripe_subscription_id and sub_id and existing.stripe_subscription_id != sub_id:
        summary["note"] = "stale_subscription_ignored"
        return org, summary
    synced = sync_subscription_from_stripe(org, obj)
    summary["plan_code"] = synced.plan.code
    summary["synced_status"] = synced.status
    return org, summary


def _handle_subscription_deleted(obj) -> tuple[Organization | None, dict]:
    sub_id = str(_obj_get(obj, "id", "") or "")
    customer_id = str(_obj_get(obj, "customer", "") or "")
    org_id = _nested_get(obj, "metadata", "organization_id")
    org = _resolve_org_from_stripe_ids(org_id=org_id, customer_id=customer_id, subscription_id=sub_id)
    summary = {
        "subscription_id": sub_id,
        "customer_id": customer_id,
        "status": "canceled",
    }
    if org is None:
        return None, summary

    with transaction.atomic():
        locked_sub = Subscription.objects.select_for_update().filter(organization=org).first()
        if locked_sub is not None:
            if locked_sub.stripe_subscription_id and sub_id and locked_sub.stripe_subscription_id != sub_id:
                summary["note"] = "stale_subscription_ignored"
                return org, summary
            locked_sub.status = SubscriptionStatus.CANCELED
            locked_sub.cancel_at_period_end = False
            locked_sub.ai_credits_balance = 0
            locked_sub.save(
                update_fields=["status", "cancel_at_period_end", "ai_credits_balance", "updated_at"]
            )
    return org, summary


def _handle_trial_will_end(obj) -> tuple[Organization | None, dict]:
    sub_id = str(_obj_get(obj, "id", "") or "")
    customer_id = str(_obj_get(obj, "customer", "") or "")
    org_id = _nested_get(obj, "metadata", "organization_id")
    org = _resolve_org_from_stripe_ids(org_id=org_id, customer_id=customer_id, subscription_id=sub_id)
    summary = {
        "subscription_id": sub_id,
        "customer_id": customer_id,
        "trial_end": _obj_get(obj, "trial_end"),
    }
    if org is None:
        return None, summary
    synced = sync_subscription_from_stripe(org, obj)
    _send_trial_will_end_email(org, synced)
    return org, summary


def process_stripe_webhook(payload: bytes, sig_header: str) -> StripeWebhookEvent:
    """
    Verifies Stripe webhook signature, deduplicates by `event_id`, dispatches
    lifecycle transitions idempotently, and logs sanitized outcomes in `StripeWebhookEvent`.
    """
    webhook_secret = get_stripe_webhook_secret()
    if not webhook_secret:
        raise StripeConfigError(_("STRIPE_WEBHOOK_SECRET is not configured."))
    secret_key = get_stripe_secret_key()

    try:
        event = stripe.Webhook.construct_event(payload, sig_header, webhook_secret)
    except (ValueError, stripe.SignatureVerificationError) as exc:
        raise StripeBillingError(_("Invalid Stripe webhook signature or payload.")) from exc

    event_id = str(_obj_get(event, "id", "") or "")
    event_type = str(_obj_get(event, "type", "") or "")
    livemode = bool(_obj_get(event, "livemode", False))
    event_obj = _nested_get(event, "data", "object")
    if not event_id:
        raise StripeBillingError(_("Stripe webhook event missing ID."))

    try:
        with transaction.atomic():
            evt_log = StripeWebhookEvent.objects.create(
                event_id=event_id,
                event_type=event_type[:100],
                livemode=livemode,
                status=StripeWebhookStatus.RECEIVED,
            )
    except IntegrityError:
        existing = StripeWebhookEvent.objects.get(event_id=event_id)
        if existing.status in (StripeWebhookStatus.PROCESSED, StripeWebhookStatus.IGNORED):
            return existing
        evt_log = existing

    try:
        org = None
        summary: dict = {}
        handled = True

        if event_type == "checkout.session.completed":
            org, summary = _handle_checkout_completed(event_obj, secret_key)
        elif event_type == "invoice.paid":
            org, summary = _handle_invoice_paid(event_obj, secret_key)
        elif event_type == "invoice.payment_failed":
            org, summary = _handle_invoice_payment_failed(event_obj)
        elif event_type == "customer.subscription.updated":
            org, summary = _handle_subscription_updated(event_obj)
        elif event_type == "customer.subscription.deleted":
            org, summary = _handle_subscription_deleted(event_obj)
        elif event_type == "customer.subscription.trial_will_end":
            org, summary = _handle_trial_will_end(event_obj)
        else:
            handled = False
            summary = {"note": "unhandled_event_type"}

        evt_log.organization = org
        evt_log.payload_summary = summary
        evt_log.status = StripeWebhookStatus.PROCESSED if handled else StripeWebhookStatus.IGNORED
        evt_log.error_message = ""
        evt_log.processed_at = timezone.now()
        evt_log.save(update_fields=["organization", "payload_summary", "status", "error_message", "processed_at"])
        return evt_log
    except Exception as exc:
        logger.exception("Failed processing Stripe webhook event_id=%s type=%s", event_id, event_type)
        evt_log.status = StripeWebhookStatus.FAILED
        evt_log.error_message = str(exc)[:2000]
        evt_log.processed_at = timezone.now()
        evt_log.save(update_fields=["status", "error_message", "processed_at"])
        raise


def verify_stripe_catalog_parity(plans=None) -> dict:
    """
    Validates each active/public paid Plan's `stripe_price_id`, optional `stripe_coupon_id`,
    and the global `STRIPE_IVA_TAX_RATE_ID` against the live/sandbox Stripe API.
    """
    secret_key = _require_secret_key()
    target_plans = (
        list(plans)
        if plans is not None
        else list(
            Plan.objects.filter(is_active=True, is_unlimited=False)
            .exclude(code="free-trial")
            .order_by("display_order", "monthly_price_eur", "id")
        )
    )

    plan_results: list[dict] = []
    for plan in target_plans:
        price_id = (plan.stripe_price_id or "").strip()
        coupon_id = (plan.stripe_coupon_id or "").strip()
        expected_cents = int((Decimal(plan.monthly_price_eur) * 100).quantize(Decimal("1")))
        row: dict = {
            "plan_id": plan.pk,
            "code": plan.code,
            "name": plan.get_localized_name(),
            "monthly_price_eur": plan.monthly_price_eur,
            "stripe_price_id": price_id,
            "stripe_coupon_id": coupon_id,
            "price_ok": False,
            "price_message": "",
            "coupon_ok": True if not coupon_id else False,
            "coupon_message": "",
        }
        if not price_id:
            row["price_message"] = _("Missing Stripe Price ID.")
        else:
            try:
                price_obj = stripe.Price.retrieve(price_id, api_key=secret_key)
                active = bool(_obj_get(price_obj, "active", False))
                currency = str(_obj_get(price_obj, "currency", "") or "").lower()
                unit_amount = _obj_get(price_obj, "unit_amount")
                interval = _nested_get(price_obj, "recurring", "interval")
                issues = []
                if not active:
                    issues.append(_("Price is archived/inactive in Stripe"))
                if currency != "eur":
                    issues.append(_("Currency is '%(cur)s' (expected 'eur')") % {"cur": currency})
                if interval != "month":
                    issues.append(_("Interval is '%(iv)s' (expected 'month')") % {"iv": interval})
                if unit_amount != expected_cents:
                    issues.append(
                        _("Stripe amount is %(actual)s cents (DB expects %(expected)s cents)")
                        % {"actual": unit_amount, "expected": expected_cents}
                    )
                if issues:
                    row["price_message"] = "; ".join(str(x) for x in issues)
                else:
                    row["price_ok"] = True
                    row["price_message"] = _("OK (%(amt).2f €/mo EUR)") % {"amt": expected_cents / 100}
            except stripe.StripeError as exc:
                row["price_message"] = str(exc)

        if coupon_id:
            try:
                coupon_obj = stripe.Coupon.retrieve(coupon_id, api_key=secret_key)
                if bool(_obj_get(coupon_obj, "valid", False)):
                    row["coupon_ok"] = True
                    pct = _obj_get(coupon_obj, "percent_off")
                    amt = _obj_get(coupon_obj, "amount_off")
                    if pct:
                        row["coupon_message"] = _("Valid (%(pct)s%% off)") % {"pct": pct}
                    elif amt:
                        row["coupon_message"] = _("Valid (%(amt).2f € off)") % {"amt": int(amt) / 100}
                    else:
                        row["coupon_message"] = _("Valid coupon")
                else:
                    row["coupon_message"] = _("Coupon exists in Stripe but is no longer valid.")
            except stripe.StripeError as exc:
                row["coupon_message"] = str(exc)

        plan_results.append(row)

    tax_rate_id = get_stripe_iva_tax_rate_id()
    tax_result = {"tax_rate_id": tax_rate_id, "ok": False, "message": ""}
    if not tax_rate_id:
        tax_result["message"] = _("STRIPE_IVA_TAX_RATE_ID is empty (21% VAT will not be attached).")
    else:
        try:
            tax_obj = stripe.TaxRate.retrieve(tax_rate_id, api_key=secret_key)
            active = bool(_obj_get(tax_obj, "active", False))
            pct = float(_obj_get(tax_obj, "percentage", 0) or 0)
            inclusive = bool(_obj_get(tax_obj, "inclusive", False))
            issues = []
            if not active:
                issues.append(_("Tax rate is inactive"))
            if abs(pct - 21.0) > 0.01:
                issues.append(_("Percentage is %(pct)s%% (expected 21%%)") % {"pct": pct})
            if inclusive:
                issues.append(_("Tax rate is inclusive (expected tax-exclusive)"))
            if issues:
                tax_result["message"] = "; ".join(str(x) for x in issues)
            else:
                tax_result["ok"] = True
                tax_result["message"] = _("OK (21% VAT tax-exclusive active)")
        except stripe.StripeError as exc:
            tax_result["message"] = str(exc)

    return {
        "plans": plan_results,
        "tax_rate": tax_result,
        "all_ok": bool(tax_result["ok"]) and all(r["price_ok"] and r["coupon_ok"] for r in plan_results),
    }
