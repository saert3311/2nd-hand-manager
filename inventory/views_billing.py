import logging

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponseRedirect, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.translation import get_language
from django.utils.translation import gettext as _
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from .middleware import resolve_user_organization
from .models import BillingProvider, Plan, SubscriptionStatus, get_default_organization
from .permissions import is_manager, is_platform_admin, manager_required, require_active_organization
from .services.entitlements_service import get_entitlement_snapshot, get_or_create_subscription
from .services.stripe_service import (
    StripeBillingError,
    StripeConfigError,
    create_checkout_session,
    create_portal_session,
    end_trial_and_pay_now,
    is_stripe_configured,
    is_trial_eligible,
    process_stripe_webhook,
    sync_checkout_session_by_id,
)
from .views_saas import _annotate_landing_plan

logger = logging.getLogger(__name__)


def _require_saas_mode() -> None:
    if not getattr(settings, "IS_SAAS_MODE", False):
        raise Http404("Not found")


def _resolve_billing_org(request):
    """Resolves the active workspace for billing routes, allowing platform admins a safe fallback."""
    if is_platform_admin(request.user):
        org = getattr(request, "organization", None)
        if org is None:
            org, _membership = resolve_user_organization(request.user)
        return org or get_default_organization()
    return require_active_organization(request)


@csrf_exempt
@require_POST
def stripe_webhook_view(request):
    """Idempotent public Stripe webhook receiver (active strictly in APP_MODE=saas)."""
    _require_saas_mode()
    sig_header = request.META.get("HTTP_STRIPE_SIGNATURE", "")
    try:
        evt = process_stripe_webhook(request.body, sig_header)
    except StripeConfigError as exc:
        logger.error("Stripe webhook configuration error: %s", exc)
        return JsonResponse({"error": "Stripe webhook not configured"}, status=503)
    except StripeBillingError as exc:
        logger.warning("Rejected invalid Stripe webhook: %s", exc)
        return JsonResponse({"error": str(exc)}, status=400)
    except Exception:
        return JsonResponse({"error": "Webhook processing error"}, status=500)

    return JsonResponse({"received": True, "event_id": evt.event_id, "status": evt.status}, status=200)


@login_required
def billing_subscribe_view(request):
    """Dedicated plan activation & upgrade screen for PENDING_CHECKOUT and plan upgrades."""
    _require_saas_mode()
    org = _resolve_billing_org(request)
    sub = get_or_create_subscription(org)
    entitlements = get_entitlement_snapshot(org)
    active_lang = (get_language() or "en").lower()
    user_email = (request.user.email or getattr(getattr(org, "owner", None), "email", "") or "").strip()

    raw_plans = list(
        Plan.objects.filter(is_active=True, is_public=True, is_unlimited=False)
        .exclude(code="free-trial")
        .order_by("display_order", "monthly_price_eur", "id")
    )
    if not raw_plans:
        raw_plans = list(
            Plan.objects.filter(is_active=True, is_unlimited=False)
            .exclude(code="free-trial")
            .order_by("display_order", "monthly_price_eur", "id")
        )

    plan_cards = []
    any_trial_ineligible = False
    for plan in raw_plans:
        _annotate_landing_plan(plan, active_lang)
        eligible, trial_reason = is_trial_eligible(org, user_email, plan)
        if int(plan.trial_period_days or 0) > 0 and not eligible:
            any_trial_ineligible = True
        plan_cards.append(
            {
                "plan": plan,
                "trial_eligible": eligible,
                "trial_reason": trial_reason,
                "promo_badge": plan.get_localized_promo_badge(active_lang),
                "effective_trial_credits": plan.effective_trial_ai_credits,
                "is_current_plan": (
                    sub.plan_id == plan.pk
                    and sub.status in (SubscriptionStatus.TRIALING, SubscriptionStatus.ACTIVE)
                ),
                "is_current_trial_plan": (
                    sub.plan_id == plan.pk
                    and sub.status == SubscriptionStatus.TRIALING
                    and sub.billing_provider == BillingProvider.STRIPE
                    and bool((sub.stripe_subscription_id or "").strip())
                ),
            }
        )

    has_active_stripe_sub = (
        sub.billing_provider == BillingProvider.STRIPE
        and bool(sub.stripe_subscription_id)
        and sub.status in (SubscriptionStatus.TRIALING, SubscriptionStatus.ACTIVE, SubscriptionStatus.PAST_DUE)
    )

    return render(
        request,
        "saas/billing_subscribe.html",
        {
            "organization": org,
            "subscription": sub,
            "entitlements": entitlements,
            "plan_cards": plan_cards,
            "plan_count": len(plan_cards),
            "canceled": request.GET.get("canceled") == "1",
            "stripe_configured": is_stripe_configured(),
            "any_trial_ineligible": any_trial_ineligible,
            "can_manage": is_manager(request.user, organization=org),
            "has_active_stripe_sub": has_active_stripe_sub,
        },
    )


@manager_required
@require_POST
def billing_checkout_view(request):
    """Creates a Stripe Checkout Session (or Portal upgrade flow if already Stripe-subscribed)."""
    _require_saas_mode()
    org = _resolve_billing_org(request)

    plan_id = (request.POST.get("plan_id") or "").strip()
    plan_code = (request.POST.get("plan_code") or "").strip()
    plan = None
    if plan_id:
        try:
            plan = Plan.objects.filter(pk=int(plan_id), is_active=True, is_unlimited=False).first()
        except ValueError:
            plan = None
    elif plan_code:
        plan = Plan.objects.filter(code=plan_code, is_active=True, is_unlimited=False).first()

    if plan is None:
        messages.error(request, _("Please select an active subscription plan."))
        return redirect("inventory:billing_subscribe")

    sub = get_or_create_subscription(org)
    has_active_stripe_sub = (
        sub.billing_provider == BillingProvider.STRIPE
        and bool(sub.stripe_subscription_id)
        and sub.status in (SubscriptionStatus.TRIALING, SubscriptionStatus.ACTIVE, SubscriptionStatus.PAST_DUE)
    )
    if has_active_stripe_sub:
        return_url = request.build_absolute_uri(reverse("inventory:account_dashboard"))
        try:
            session = create_portal_session(
                organization=org,
                return_url=return_url,
                target_plan=plan,
            )
        except StripeBillingError as exc:
            messages.error(request, str(exc))
            return redirect("inventory:billing_subscribe")
        response = HttpResponseRedirect(session["url"])
        response.status_code = 303
        return response

    success_url = request.build_absolute_uri(reverse("inventory:billing_success")) + "?session_id={CHECKOUT_SESSION_ID}"
    cancel_url = request.build_absolute_uri(reverse("inventory:billing_subscribe")) + "?canceled=1"
    user_email = (request.user.email or getattr(getattr(org, "owner", None), "email", "") or "").strip()

    try:
        session = create_checkout_session(
            organization=org,
            plan=plan,
            user_email=user_email,
            success_url=success_url,
            cancel_url=cancel_url,
            lang=(get_language() or "es"),
        )
    except StripeBillingError as exc:
        messages.error(request, str(exc))
        return redirect("inventory:billing_subscribe")

    response = HttpResponseRedirect(session["url"])
    response.status_code = 303
    return response


@login_required
def billing_success_view(request):
    """Handles Stripe Checkout return redirect with idempotent server-side fallback sync."""
    _require_saas_mode()
    org = _resolve_billing_org(request)
    session_id = (request.GET.get("session_id") or "").strip()

    if session_id:
        try:
            sync_checkout_session_by_id(session_id, organization=org)
        except Exception as exc:
            logger.warning("Post-checkout fallback sync error for org=%s: %s", org.pk, exc)

    sub = get_or_create_subscription(org)
    if sub.status in (SubscriptionStatus.TRIALING, SubscriptionStatus.ACTIVE):
        if sub.status == SubscriptionStatus.TRIALING:
            messages.success(
                request,
                _("Your %(plan)s trial is now active! Your workspace is ready.")
                % {"plan": sub.plan.get_localized_name()},
            )
        else:
            messages.success(
                request,
                _("Subscription activated on %(plan)s. Thank you!")
                % {"plan": sub.plan.get_localized_name()},
            )
        return redirect("inventory:dashboard")

    messages.info(
        request,
        _("Payment completed. Confirming your subscription status now."),
    )
    return redirect("inventory:account_dashboard")


@manager_required
@require_POST
def billing_portal_view(request):
    """Launches Stripe Billing Customer Portal for payment method updates, invoices, and cancellation."""
    _require_saas_mode()
    org = _resolve_billing_org(request)
    target_plan_code = (request.POST.get("target_plan_code") or "").strip()
    target_plan = (
        Plan.objects.filter(code=target_plan_code, is_active=True, is_unlimited=False).first()
        if target_plan_code
        else None
    )
    return_url = request.build_absolute_uri(reverse("inventory:account_dashboard"))

    try:
        session = create_portal_session(
            organization=org,
            return_url=return_url,
            target_plan=target_plan,
        )
    except StripeBillingError as exc:
        messages.error(request, str(exc))
        return redirect("inventory:account_dashboard")

    response = HttpResponseRedirect(session["url"])
    response.status_code = 303
    return response


@manager_required
@require_POST
def billing_end_trial_view(request):
    """Terminates an active Stripe trial early, pays the first invoice, and unlocks monthly AI credits."""
    _require_saas_mode()
    org = _resolve_billing_org(request)
    next_target = (request.POST.get("next") or "").strip()
    fallback_url = "inventory:billing_subscribe" if next_target == "subscribe" else "inventory:account_dashboard"

    try:
        result = end_trial_and_pay_now(org)
    except StripeBillingError as exc:
        messages.error(request, str(exc))
        return redirect(fallback_url)

    outcome = result.get("outcome")
    if outcome == "action_required" and result.get("hosted_invoice_url"):
        response = HttpResponseRedirect(result["hosted_invoice_url"])
        response.status_code = 303
        return response

    updated_sub = result["subscription"]
    if outcome == "already_active":
        messages.info(
            request,
            _("Your %(plan)s subscription is already active.")
            % {"plan": updated_sub.plan.get_localized_name()},
        )
    else:
        messages.success(
            request,
            _("Your %(plan)s subscription is now active and %(credits)s monthly AI credits have been unlocked.")
            % {
                "plan": updated_sub.plan.get_localized_name(),
                "credits": updated_sub.ai_credits_balance,
            },
        )
    return redirect("inventory:account_dashboard")
