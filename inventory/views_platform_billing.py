import logging

from django.conf import settings
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import Http404, HttpResponseRedirect
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.translation import get_language
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from .models import (
    BillingProvider,
    Organization,
    OrganizationApprovalStatus,
    OrganizationMembership,
    OrganizationRole,
    Plan,
    StripeWebhookEvent,
    StripeWebhookStatus,
    SubscriptionStatus,
    TrialRedemption,
)
from .permissions import platform_admin_required
from .services.entitlements_service import get_default_plan, get_entitlement_snapshot, get_or_create_subscription
from .services.origin_service import ensure_walkin_provider
from .services.stripe_service import (
    StripeBillingError,
    create_checkout_session,
    create_portal_session,
    end_trial_and_pay_now,
    get_stripe_config_status,
    hash_trial_email,
    is_stripe_test_mode,
    sync_checkout_session_by_id,
    verify_stripe_catalog_parity,
)

logger = logging.getLogger(__name__)

SANDBOX_LAB_ORG_SLUG = "stripe-sandbox-lab"


def _require_saas_mode() -> None:
    if not getattr(settings, "IS_SAAS_MODE", False):
        raise Http404("Not found")


def _require_sandbox_mode() -> None:
    if not is_stripe_test_mode():
        raise PermissionDenied(
            _("Interactive billing simulations are locked to Stripe Sandbox (sk_test_...) keys.")
        )


def _get_or_create_sandbox_lab_org(user) -> Organization:
    """Gets or creates the isolated scratch workspace used strictly for Sandbox Billing Lab tests."""
    org = Organization.objects.filter(slug=SANDBOX_LAB_ORG_SLUG).first()
    if org is None:
        org = Organization.objects.create(
            name="Stripe Sandbox Test Lab",
            slug=SANDBOX_LAB_ORG_SLUG,
            owner=user,
            is_internal_store=False,
            is_active=True,
            approval_status=OrganizationApprovalStatus.APPROVED,
        )
    OrganizationMembership.objects.get_or_create(
        organization=org,
        user=user,
        defaults={"role": OrganizationRole.OWNER, "is_active": True},
    )
    ensure_walkin_provider(org)
    get_or_create_subscription(
        org,
        default_status=SubscriptionStatus.PENDING_CHECKOUT,
        default_billing_provider=BillingProvider.STRIPE,
        default_credits=0,
    )
    return org


@platform_admin_required
def platform_admin_billing_lab_view(request):
    """
    Platform Superadmin Billing Test Bench (/platform-admin/billing-lab/):
    displays Stripe environment readiness, Plan-to-Stripe price parity,
    Sandbox-locked Checkout/Portal/Reset runners, and paginated StripeWebhookEvent logs.
    """
    _require_saas_mode()
    stripe_config = get_stripe_config_status()

    test_result = (request.GET.get("test_result") or "").strip().lower()
    session_id = (request.GET.get("session_id") or "").strip()
    sandbox_org = None
    sandbox_sub = None
    sandbox_entitlements = None

    if stripe_config["is_test_mode"]:
        sandbox_org = Organization.objects.filter(slug=SANDBOX_LAB_ORG_SLUG).first()
        if test_result == "success" and session_id:
            sandbox_org = sandbox_org or _get_or_create_sandbox_lab_org(request.user)
            try:
                sync_checkout_session_by_id(session_id, organization=sandbox_org)
                messages.success(request, _("Sandbox Checkout completed and synced to the scratch workspace."))
            except Exception as exc:
                messages.warning(request, _("Sandbox Checkout returned, sync notice: %(err)s") % {"err": exc})
        elif test_result == "canceled":
            messages.info(request, _("Sandbox Checkout was canceled."))

        if sandbox_org is not None:
            sandbox_sub = get_or_create_subscription(sandbox_org)
            sandbox_entitlements = get_entitlement_snapshot(sandbox_org)

    plans = list(
        Plan.objects.filter(is_active=True, is_unlimited=False)
        .exclude(code="free-trial")
        .order_by("display_order", "monthly_price_eur", "id")
    )

    status_filter = (request.GET.get("status") or "all").strip().lower()
    event_type_query = (request.GET.get("event_type") or "").strip()
    events_qs = StripeWebhookEvent.objects.select_related("organization").order_by("-received_at", "-id")
    if status_filter in StripeWebhookStatus.values:
        events_qs = events_qs.filter(status=status_filter)
    else:
        status_filter = "all"
    if event_type_query:
        events_qs = events_qs.filter(event_type__icontains=event_type_query)

    paginator = Paginator(events_qs, 20)
    page_obj = paginator.get_page(request.GET.get("page"))

    parity_report = request.session.pop("billing_lab_parity", None)

    return render(
        request,
        "platform_admin/billing_lab.html",
        {
            "stripe_config": stripe_config,
            "plans": plans,
            "sandbox_org": sandbox_org,
            "sandbox_sub": sandbox_sub,
            "sandbox_entitlements": sandbox_entitlements,
            "parity_report": parity_report,
            "events_page": page_obj,
            "status_filter": status_filter,
            "event_type_query": event_type_query,
            "webhook_status_choices": StripeWebhookStatus.choices,
        },
    )


@platform_admin_required
@require_POST
def platform_admin_billing_verify_plans_view(request):
    """Runs live Stripe API price, coupon, and 21% IVA tax-rate parity checks."""
    _require_saas_mode()
    try:
        report = verify_stripe_catalog_parity()
    except StripeBillingError as exc:
        messages.error(request, str(exc))
        return redirect("inventory:platform_admin_billing_lab")

    serializable = {
        "all_ok": bool(report["all_ok"]),
        "tax_rate": {
            "tax_rate_id": str(report["tax_rate"]["tax_rate_id"]),
            "ok": bool(report["tax_rate"]["ok"]),
            "message": str(report["tax_rate"]["message"]),
        },
        "plans": [
            {
                "plan_id": int(row["plan_id"]),
                "code": str(row["code"]),
                "name": str(row["name"]),
                "monthly_price_eur": str(row["monthly_price_eur"]),
                "stripe_price_id": str(row["stripe_price_id"]),
                "stripe_coupon_id": str(row["stripe_coupon_id"]),
                "price_ok": bool(row["price_ok"]),
                "price_message": str(row["price_message"]),
                "coupon_ok": bool(row["coupon_ok"]),
                "coupon_message": str(row["coupon_message"]),
            }
            for row in report["plans"]
        ],
    }
    request.session["billing_lab_parity"] = serializable
    if serializable["all_ok"]:
        messages.success(request, _("All active plans and the 21% VAT Tax Rate match Stripe."))
    else:
        messages.warning(request, _("Stripe parity check found items requiring attention below."))
    return redirect("inventory:platform_admin_billing_lab")


@platform_admin_required
@require_POST
def platform_admin_billing_test_checkout_view(request):
    """Launches a Sandbox-only Stripe Checkout Session on the isolated scratch workspace."""
    _require_saas_mode()
    _require_sandbox_mode()

    sandbox_org = _get_or_create_sandbox_lab_org(request.user)
    plan_id = (request.POST.get("plan_id") or "").strip()
    plan = None
    if plan_id:
        try:
            plan = Plan.objects.filter(pk=int(plan_id), is_active=True, is_unlimited=False).first()
        except ValueError:
            plan = None
    if plan is None:
        messages.error(request, _("Select an active plan to launch a Sandbox test checkout."))
        return redirect("inventory:platform_admin_billing_lab")

    force_ineligible = request.POST.get("simulate_repeat_email") == "1"
    lab_url = request.build_absolute_uri(reverse("inventory:platform_admin_billing_lab"))
    success_url = f"{lab_url}?test_result=success&session_id={{CHECKOUT_SESSION_ID}}"
    cancel_url = f"{lab_url}?test_result=canceled"
    user_email = (request.user.email or f"{request.user.username}@sandbox.local").strip()

    try:
        session = create_checkout_session(
            organization=sandbox_org,
            plan=plan,
            user_email=user_email,
            success_url=success_url,
            cancel_url=cancel_url,
            lang=(get_language() or "es"),
            force_ineligible_trial=force_ineligible,
        )
    except StripeBillingError as exc:
        messages.error(request, str(exc))
        return redirect("inventory:platform_admin_billing_lab")

    response = HttpResponseRedirect(session["url"])
    response.status_code = 303
    return response


@platform_admin_required
@require_POST
def platform_admin_billing_test_portal_view(request):
    """Launches a Sandbox-only Stripe Customer Portal session for the scratch workspace."""
    _require_saas_mode()
    _require_sandbox_mode()

    sandbox_org = _get_or_create_sandbox_lab_org(request.user)
    return_url = request.build_absolute_uri(reverse("inventory:platform_admin_billing_lab"))
    try:
        session = create_portal_session(organization=sandbox_org, return_url=return_url)
    except StripeBillingError as exc:
        messages.error(request, str(exc))
        return redirect("inventory:platform_admin_billing_lab")

    response = HttpResponseRedirect(session["url"])
    response.status_code = 303
    return response


@platform_admin_required
@require_POST
def platform_admin_billing_reset_sandbox_view(request):
    """Resets the scratch workspace subscription and clears its TrialRedemption rows in Sandbox mode."""
    _require_saas_mode()
    _require_sandbox_mode()

    sandbox_org = _get_or_create_sandbox_lab_org(request.user)
    default_plan = get_default_plan(is_internal_store=False)
    sub = get_or_create_subscription(sandbox_org)
    sub.plan = default_plan
    sub.status = SubscriptionStatus.PENDING_CHECKOUT
    sub.billing_provider = BillingProvider.STRIPE
    sub.stripe_customer_id = None
    sub.stripe_subscription_id = None
    sub.stripe_price_id = None
    sub.trial_end = None
    sub.cancel_at_period_end = False
    sub.has_used_trial = False
    sub.last_paid_invoice_id = ""
    sub.ai_credits_balance = 0
    sub.ai_credits_used_period = 0
    sub.save()

    redemption_q = Q(organization=sandbox_org)
    if request.user.email:
        redemption_q |= Q(email_hash=hash_trial_email(request.user.email))
    TrialRedemption.objects.filter(redemption_q).delete()

    messages.success(
        request,
        _("Reset the Sandbox scratch workspace to Pending Checkout and cleared its trial redemption record."),
    )
    return redirect("inventory:platform_admin_billing_lab")


@platform_admin_required
@require_POST
def platform_admin_billing_test_end_trial_view(request):
    """Terminates the Sandbox scratch workspace trial immediately and pays its first invoice."""
    _require_saas_mode()
    _require_sandbox_mode()

    sandbox_org = _get_or_create_sandbox_lab_org(request.user)
    try:
        result = end_trial_and_pay_now(sandbox_org)
    except StripeBillingError as exc:
        messages.error(request, str(exc))
        return redirect("inventory:platform_admin_billing_lab")

    if result.get("outcome") == "action_required" and result.get("hosted_invoice_url"):
        response = HttpResponseRedirect(result["hosted_invoice_url"])
        response.status_code = 303
        return response

    updated_sub = result["subscription"]
    if result.get("outcome") == "already_active":
        messages.info(
            request,
            _("Sandbox workspace subscription is already active."),
        )
    else:
        messages.success(
            request,
            _("Sandbox trial ended early on %(plan)s and %(credits)s monthly credits are now active.")
            % {
                "plan": updated_sub.plan.get_localized_name(),
                "credits": updated_sub.ai_credits_balance,
            },
        )
    return redirect("inventory:platform_admin_billing_lab")
