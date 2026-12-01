import logging

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.contrib.auth.tokens import default_token_generator
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.mail import send_mail
from django.db import IntegrityError, transaction
from django.http import Http404, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse, reverse_lazy
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from django.utils.translation import get_language
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy as _lazy
from django.views.decorators.http import require_POST

from .forms import (
    SaaSRegistrationForm,
    TurnstilePasswordResetForm,
    extract_validated_client_ip,
    validate_form_turnstile,
)
from .middleware import resolve_user_organization
from .models import (
    CANONICAL_FEATURE_FLAGS,
    FeatureDemandEvent,
    Organization,
    OrganizationApprovalStatus,
    OrganizationMembership,
    OrganizationRole,
    Plan,
    UserProfile,
)
from .permissions import require_active_organization
from .services.entitlements_service import (
    compute_ai_listing_metrics,
    get_default_plan,
    get_or_create_subscription,
)
from .services.origin_service import ensure_walkin_provider
from .services.plan_service import FEATURE_FLAG_META

logger = logging.getLogger(__name__)
User = get_user_model()


def _require_saas_mode() -> None:
    """Prevents public SaaS signup/verification endpoints from mounting active forms under APP_MODE=storefront."""
    if not getattr(settings, "IS_SAAS_MODE", False):
        raise Http404("Not found")


def _send_verification_email(request, user, organization) -> None:
    """Sends a signed account activation email through the configured transactional backend (Mailjet SMTP)."""
    uidb64 = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)
    verify_path = reverse("inventory:verify_email_confirm", kwargs={"uidb64": uidb64, "token": token})
    verify_url = request.build_absolute_uri(verify_path)
    brand_name = getattr(settings, "SAAS_BRAND_NAME", "Rápido Pack")
    subject = _("%(brand)s — Confirm your email address") % {"brand": brand_name}
    body = _(
        "Hello %(name)s,\n\n"
        "Thank you for creating your %(workspace)s workspace on %(brand)s.\n"
        "Click the link below to verify your email address and activate your account:\n\n"
        "%(url)s\n\n"
        "If you did not request this account, you can safely ignore this message.\n"
    ) % {
        "name": user.first_name or user.email,
        "workspace": organization.name,
        "brand": brand_name,
        "url": verify_url,
    }
    send_mail(
        subject=str(subject),
        message=str(body),
        from_email=getattr(settings, "DEFAULT_FROM_EMAIL", "Rápido Pack <no-reply@rapidopack.es>"),
        recipient_list=[user.email],
        fail_silently=False,
    )


BASE_STARTER_FEATURE_LABELS: tuple[str, ...] = (
    _lazy("AI photo identification & structured listing copy"),
    _lazy("Mobile camera intake + WebP optimization"),
    _lazy("Live stock pipeline (Draft, Ready, Published, Sold)"),
    _lazy("1-tap ready listing kit for any Marketplace"),
)

PREVIEW_PRO_ENABLED_FLAGS: frozenset[str] = frozenset(
    {"ai_pricing", "ai_policy_analyzer", "marketplace_sync", "push_notifications"}
)
PREVIEW_TEAM_ENABLED_FLAGS: frozenset[str] = frozenset(
    meta["key"] for meta in FEATURE_FLAG_META if meta["key"] != "public_storefront"
)
LANDING_FEATURE_ORDER: tuple[str, ...] = (
    "ai_pricing",
    "ai_policy_analyzer",
    "marketplace_sync",
    "push_notifications",
    "ai_web_search",
    "inventory_pallets",
    "team_assistants",
)
_FEATURE_FLAG_META_BY_KEY: dict[str, dict[str, str]] = {
    meta["key"]: meta for meta in FEATURE_FLAG_META
}


def _build_capacity_rows(
    *,
    active_products: int | None = None,
    ai_listings: int | None = None,
    qualitative_tier: str | None = None,
) -> list[dict[str, object]]:
    """Builds the top 2 bold capacity bullets for landing plan cards."""
    if qualitative_tier == "pro":
        return [
            {
                "key": "limit_products",
                "label": _lazy("Higher active product capacity"),
                "enabled": True,
                "is_limit": True,
                "starts_unavailable_group": False,
            },
            {
                "key": "limit_ai_listings",
                "label": _lazy("Higher monthly AI listings"),
                "enabled": True,
                "is_limit": True,
                "starts_unavailable_group": False,
            },
        ]
    if qualitative_tier == "team":
        return [
            {
                "key": "limit_products",
                "label": _lazy("High-volume shop catalog capacity"),
                "enabled": True,
                "is_limit": True,
                "starts_unavailable_group": False,
            },
            {
                "key": "limit_ai_listings",
                "label": _lazy("High-volume monthly AI listings"),
                "enabled": True,
                "is_limit": True,
                "starts_unavailable_group": False,
            },
        ]

    products_label = (
        _("Unlimited active products")
        if active_products is None
        else _("%(count)s active products") % {"count": active_products}
    )
    if ai_listings is None:
        listings_label = _("Unlimited monthly AI listings")
    elif ai_listings > 0:
        listings_label = _("Up to ~%(count)s AI listings / month") % {"count": ai_listings}
    else:
        listings_label = _("0 AI listings / month")

    return [
        {
            "key": "limit_products",
            "label": products_label,
            "enabled": True,
            "is_limit": True,
            "starts_unavailable_group": False,
        },
        {
            "key": "limit_ai_listings",
            "label": listings_label,
            "enabled": True,
            "is_limit": True,
            "starts_unavailable_group": False,
        },
    ]


def _build_plan_feature_rows(
    enabled_flags: dict[str, bool] | frozenset[str],
    *,
    capacity_rows: list[dict[str, object]],
    max_seats: int | None = None,
) -> list[dict[str, object]]:
    """Builds uniform landing rows: capacity limits -> starter -> enabled flags -> disabled flags at bottom."""
    enabled_rows: list[dict[str, object]] = list(capacity_rows)
    enabled_rows.extend(
        {
            "key": f"starter_{idx}",
            "label": label,
            "enabled": True,
            "is_limit": False,
            "starts_unavailable_group": False,
        }
        for idx, label in enumerate(BASE_STARTER_FEATURE_LABELS)
    )
    disabled_rows: list[dict[str, object]] = []
    is_mapping = isinstance(enabled_flags, dict)

    ordered_keys = list(LANDING_FEATURE_ORDER) + [
        meta["key"]
        for meta in FEATURE_FLAG_META
        if meta["key"] != "public_storefront" and meta["key"] not in LANDING_FEATURE_ORDER
    ]
    for key in ordered_keys:
        meta = _FEATURE_FLAG_META_BY_KEY.get(key)
        if not meta or key == "public_storefront":
            continue
        is_enabled = bool(enabled_flags.get(key)) if is_mapping else (key in enabled_flags)
        label = meta["label"]
        if key == "team_assistants" and is_enabled and max_seats and max_seats > 1:
            label = _("Team & Assistant Seats (up to %(seats)s seats)") % {"seats": max_seats}
        row = {
            "key": key,
            "label": label,
            "enabled": is_enabled,
            "is_limit": False,
            "starts_unavailable_group": False,
        }
        if is_enabled:
            enabled_rows.append(row)
        else:
            disabled_rows.append(row)

    if disabled_rows:
        disabled_rows[0]["starts_unavailable_group"] = True
    return enabled_rows + disabled_rows


def _annotate_landing_plan(plan: Plan, active_lang: str) -> Plan:
    """Attaches localized display text, starter base checks, enabled flag labels, and unified feature_rows."""
    flags = plan.feature_flags or {}
    plan.display_name = plan.get_localized_name(active_lang)
    plan.display_description = plan.get_localized_description(active_lang)
    plan.enabled_feature_labels = [
        meta["label"]
        for meta in FEATURE_FLAG_META
        if meta["key"] != "public_storefront" and flags.get(meta["key"])
    ]
    plan.base_feature_labels = (
        list(BASE_STARTER_FEATURE_LABELS)
        if (plan.is_default or not plan.enabled_feature_labels)
        else []
    )
    metrics = compute_ai_listing_metrics(
        plan.monthly_ai_credits,
        plan.monthly_ai_credits,
        plan.credit_weights,
    )
    plan.estimated_monthly_ai_listings = metrics["estimated_monthly_ai_listings"]
    capacity_rows = _build_capacity_rows(
        active_products=plan.max_active_products,
        ai_listings=plan.estimated_monthly_ai_listings,
    )
    plan.feature_rows = _build_plan_feature_rows(
        flags,
        capacity_rows=capacity_rows,
        max_seats=plan.max_seats,
    )
    return plan


def _build_landing_context(request, registration_form=None, *, scroll_to_register: bool = False) -> dict:
    """Builds public SaaS landing context including active/public plans and inline signup form."""
    active_lang = (get_language() or "en").lower()
    public_plans = [
        _annotate_landing_plan(plan, active_lang)
        for plan in Plan.objects.filter(
            is_active=True, is_public=True, is_unlimited=False
        ).order_by("display_order", "monthly_price_eur", "id")
    ]
    default_plan = _annotate_landing_plan(get_default_plan(is_internal_store=False), active_lang)
    return {
        "plans": public_plans,
        "default_plan": default_plan,
        "public_plan_count": len(public_plans),
        "preview_pro_feature_rows": _build_plan_feature_rows(
            PREVIEW_PRO_ENABLED_FLAGS,
            capacity_rows=_build_capacity_rows(qualitative_tier="pro"),
        ),
        "preview_team_feature_rows": _build_plan_feature_rows(
            PREVIEW_TEAM_ENABLED_FLAGS,
            capacity_rows=_build_capacity_rows(qualitative_tier="team"),
        ),
        "registration_form": registration_form or SaaSRegistrationForm(request=request),
        "scroll_to_register": scroll_to_register,
    }


def saas_landing_view(request):
    """
    Public SaaS landing page at GET / when APP_MODE=saas.
    Always returns HTTP 200 for anonymous requests so Docker HEALTHCHECK passes.
    """
    return render(
        request,
        "saas/landing.html",
        _build_landing_context(request),
        status=200,
    )


def saas_privacy_view(request):
    """Bilingual RGPD privacy policy page exposed exclusively in SaaS mode."""
    _require_saas_mode()
    return render(request, "saas/privacy.html", status=200)


def saas_terms_view(request):
    """Bilingual terms of service page exposed exclusively in SaaS mode."""
    _require_saas_mode()
    return render(request, "saas/terms.html", status=200)


def register_view(request):
    """
    Self-service SaaS registration view (/register/, supporting inline signup from `/`).
    Creates an unverified `is_staff=False` Owner user, 1-seat `Organization`,
    default active `Subscription`, walk-in `Provider`, sets one-shot Meta Pixel
    CompleteRegistration flag, and dispatches verification email via Mailjet SMTP.
    """
    _require_saas_mode()
    if request.user.is_authenticated:
        return redirect("inventory:dashboard")

    is_landing_source = request.method == "POST" and request.POST.get("source") == "landing"

    if request.method == "POST":
        form = SaaSRegistrationForm(request.POST, request=request)
        if form.is_valid():
            email = form.cleaned_data["email"]
            full_name = form.cleaned_data["full_name"]
            phone = form.cleaned_data.get("phone", "")
            workspace_name = form.cleaned_data.get("workspace_name") or full_name[:150]
            monthly_volume_tier = form.cleaned_data.get("monthly_volume_tier") or ""
            password = form.cleaned_data["password"]
            approval_status = (
                OrganizationApprovalStatus.PENDING
                if getattr(settings, "REQUIRE_ADMIN_APPROVAL", False)
                else OrganizationApprovalStatus.APPROVED
            )
            try:
                with transaction.atomic():
                    user = User.objects.create_user(
                        username=email,
                        email=email,
                        password=password,
                        first_name=full_name[:150],
                        is_active=False,
                        is_staff=False,
                        is_superuser=False,
                    )
                    UserProfile.objects.update_or_create(
                        user=user,
                        defaults={"phone": phone},
                    )
                    organization = Organization.objects.create(
                        name=workspace_name,
                        owner=user,
                        monthly_volume_tier=monthly_volume_tier,
                        is_internal_store=False,
                        is_active=True,
                        approval_status=approval_status,
                    )
                    OrganizationMembership.objects.create(
                        organization=organization,
                        user=user,
                        role=OrganizationRole.OWNER,
                        is_active=True,
                    )
                    get_or_create_subscription(organization)
                    ensure_walkin_provider(organization)
                    _send_verification_email(request, user, organization)

                request.session["pending_verify_email"] = email
                request.session["fire_meta_complete_registration"] = True
                messages.success(
                    request,
                    _("Account created! Check your inbox to confirm %(email)s.") % {"email": email},
                )
                return redirect("inventory:verify_email_pending")
            except IntegrityError:
                form.add_error(
                    "email",
                    _("An account with this email already exists. Try signing in or resetting your password."),
                )
            except Exception as exc:
                logger.error("Failed SaaS registration/verification email delivery for %s: %s", email, exc)
                form.add_error(
                    None,
                    _("Unable to send verification email right now. Please try again shortly."),
                )
    else:
        form = SaaSRegistrationForm(request=request)

    if is_landing_source:
        return render(
            request,
            "saas/landing.html",
            _build_landing_context(request, registration_form=form, scroll_to_register=True),
        )

    return render(request, "saas/register.html", {"form": form})


def verify_email_pending_view(request):
    """Renders verification pending instructions, resend option, and one-shot Meta Pixel trigger."""
    _require_saas_mode()
    pending_email = (request.session.get("pending_verify_email") or "").strip()
    fire_meta_complete_registration = bool(
        request.session.pop("fire_meta_complete_registration", False)
    )
    return render(
        request,
        "saas/verify_email_pending.html",
        {
            "pending_email": pending_email,
            "fire_meta_complete_registration": fire_meta_complete_registration,
            "require_admin_approval": getattr(settings, "REQUIRE_ADMIN_APPROVAL", False),
        },
    )


def verify_email_confirm_view(request, uidb64, token):
    """Validates email token, activates account, and respects REQUIRE_ADMIN_APPROVAL."""
    _require_saas_mode()
    user = None
    try:
        uid = force_str(urlsafe_base64_decode(uidb64))
        user = User.objects.filter(pk=uid).first()
    except (TypeError, ValueError, OverflowError):
        user = None

    if user is not None and default_token_generator.check_token(user, token):
        if not user.is_active:
            user.is_active = True
            user.save(update_fields=["is_active"])
        org, _membership = resolve_user_organization(user)
        if org is not None and org.approval_status == OrganizationApprovalStatus.PENDING:
            messages.info(
                request,
                _("Your email is verified! Your workspace is awaiting administrator approval before sign-in."),
            )
        else:
            messages.success(
                request,
                _("Your email has been verified! You can now sign in to your workspace."),
            )
        return redirect("inventory:login")

    messages.error(
        request,
        _("This verification link is invalid or has expired. Request a new verification email below."),
    )
    return redirect("inventory:verify_email_pending")


class CustomPasswordResetView(auth_views.PasswordResetView):
    """Password reset request view passing the HTTP request to TurnstilePasswordResetForm."""

    form_class = TurnstilePasswordResetForm
    template_name = "saas/password_reset.html"
    email_template_name = "saas/password_reset_email.txt"
    subject_template_name = "saas/password_reset_subject.txt"
    success_url = reverse_lazy("inventory:password_reset_done")

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["request"] = self.request
        return kwargs


@require_POST
def verify_email_resend_view(request):
    """Resends a verification email strictly for an active org membership without leaking account existence."""
    _require_saas_mode()
    email = (
        request.POST.get("email") or request.session.get("pending_verify_email") or ""
    ).strip().lower()
    remote_ip = extract_validated_client_ip(request)
    try:
        validate_form_turnstile(
            request.POST,
            remote_ip=remote_ip,
            expected_action="verify_resend",
        )
    except ValidationError as exc:
        if email:
            request.session["pending_verify_email"] = email
        return render(
            request,
            "saas/verify_email_pending.html",
            {
                "pending_email": email,
                "fire_meta_complete_registration": False,
                "require_admin_approval": getattr(settings, "REQUIRE_ADMIN_APPROVAL", False),
                "turnstile_error": exc.messages[0],
            },
        )

    rate_key = f"verify_resend:{remote_ip or 'local'}:{email}"
    attempts = cache.get(rate_key, 0)
    if email and attempts < 5:
        cache.set(rate_key, attempts + 1, timeout=300)
        request.session["pending_verify_email"] = email
        user = User.objects.filter(email__iexact=email, is_active=False).first()
        if user is not None:
            membership = (
                OrganizationMembership.objects.select_related("organization")
                .filter(user=user, is_active=True)
                .order_by("id")
                .first()
            )
            if membership is not None:
                _send_verification_email(request, user, membership.organization)

    messages.success(
        request,
        _("If an unverified account matches that email address, a new verification link has been sent."),
    )
    return redirect("inventory:verify_email_pending")


FEATURE_PAYWALL_META: dict[str, dict] = {
    "ai_pricing": {
        "title": _lazy("AI Pricing & Valuation Benchmarks"),
        "description": _lazy(
            "Automatically estimate new retail price (MSRP) and recommended second-hand resale ranges directly from product photos."
        ),
    },
    "ai_web_search": {
        "title": _lazy("AI Live Web Research"),
        "description": _lazy(
            "Ground Gemini Vision copywriting with live Google Search model specs, technical sheets, and current market prices."
        ),
    },
    "ai_policy_analyzer": {
        "title": _lazy("ClauseGuard AI Policy Analyzer"),
        "description": _lazy(
            "Run targeted AI policy verification across Wallapop, Vinted, Milanuncios, and eBay listing rules before publishing."
        ),
    },
    "inventory_pallets": {
        "title": _lazy("Pallets & Suppliers ROI Hub"),
        "description": _lazy(
            "Track liquidation pallets, wholesale suppliers, acquisition costs, and per-pallet profit ROI across your stock."
        ),
    },
    "marketplace_sync": {
        "title": _lazy("Multi-Marketplace Sync Tracker"),
        "description": _lazy(
            "Track out-of-sync price, photo, and title updates across all active marketplace listings."
        ),
    },
    "team_assistants": {
        "title": _lazy("Team Assistants & Clarifications"),
        "description": _lazy(
            "Invite mobile intake assistants to photograph incoming stock and answer product clarifications."
        ),
    },
}


@login_required
@require_POST
def feature_demand_interest_view(request, feature_key):
    """
    Records a FeatureDemandEvent whenever a user clicks a visible locked Pro feature
    and returns localized metadata for `#featurePaywallModal`.
    """
    org = require_active_organization(request)
    if feature_key not in CANONICAL_FEATURE_FLAGS:
        return JsonResponse({"success": False, "error": _("Unknown feature flag.")}, status=400)

    source_view = ""
    if request.content_type == "application/json" and request.body:
        try:
            import json

            payload = json.loads(request.body.decode("utf-8"))
            if isinstance(payload, dict):
                source_view = str(payload.get("source_view") or "")
        except (ValueError, UnicodeDecodeError):
            source_view = ""
    if not source_view:
        source_view = request.POST.get("source_view", "")
    source_view = source_view.strip()[:80]

    FeatureDemandEvent.objects.create(
        organization=org,
        user=request.user,
        feature_key=feature_key,
        source_view=source_view,
    )

    meta = FEATURE_PAYWALL_META.get(feature_key) or {
        "title": feature_key.replace("_", " ").title(),
        "description": _("Upgrade your plan or request beta access from the workspace administrator."),
    }
    return JsonResponse(
        {
            "success": True,
            "feature_key": feature_key,
            "title": str(meta["title"]),
            "description": str(meta["description"]),
            "message": str(
                _("Thanks! We recorded your interest in this Pro feature and will notify you when beta access opens.")
            ),
        }
    )

