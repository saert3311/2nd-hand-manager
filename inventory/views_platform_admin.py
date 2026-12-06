import secrets

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Q, Sum
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from .models import (
    CANONICAL_FEATURE_FLAGS,
    DEFAULT_CREDIT_WEIGHTS,
    AICreditLedger,
    FeatureDemandEvent,
    FeedbackCategory,
    FeedbackStatus,
    Organization,
    OrganizationApprovalStatus,
    OrganizationFeatureOverride,
    OrganizationMembership,
    OrganizationRole,
    Plan,
    Product,
    ProductImage,
    ProductStatus,
    PromptAbuseLog,
    SubscriberFeedback,
    Subscription,
    SubscriptionStatus,
    UserProfile,
    normalize_optional_phone,
    validate_optional_phone,
)
from .permissions import is_platform_admin, platform_admin_required
from .services.entitlements_service import (
    get_entitlement_snapshot,
    get_feature_override,
    get_or_create_subscription,
    grant_credits,
)
from .services.feedback_service import (
    FEEDBACK_MAX_LENGTH,
    build_whatsapp_url,
    resolve_owner_contacts_map,
)
from .services.marketing_service import (
    reset_gtm_settings_to_env,
    reset_meta_pixel_settings_to_env,
    resolve_gtm_config,
    resolve_meta_pixel_config,
    update_gtm_settings,
    update_meta_pixel_settings,
)
from .services.turnstile_service import get_turnstile_config_status
from .services.user_credentials_service import (
    CredentialUpdateError,
    admin_set_user_password,
    admin_update_user_email,
)

User = get_user_model()


def _parse_optional_non_negative_int(raw_val: str | None) -> tuple[bool, int | None]:
    """Parses optional blank or non-negative integer input (`(valid, value)`)."""
    cleaned = (raw_val or "").strip()
    if cleaned == "":
        return True, None
    try:
        parsed = int(cleaned)
    except ValueError:
        return False, None
    if parsed < 0:
        return False, None
    return True, parsed


@platform_admin_required
def platform_admin_dashboard_view(request):
    """
    Platform Superadmin Control Plane dashboard (/platform-admin/):
    tenant directory, active catalog & AI credit burn KPIs, FeatureDemandEvent
    leaderboard, and PromptAbuseLog security feed.
    """
    status_filter = request.GET.get("status", "all").strip().lower()
    search_query = request.GET.get("q", "").strip()

    orgs_qs = (
        Organization.objects.select_related("owner", "subscription__plan", "feature_override")
        .annotate(
            active_products_count=Count(
                "products",
                filter=Q(products__is_deleted=False, products__is_sold=False)
                & ~Q(products__status=ProductStatus.SOLD),
                distinct=True,
            ),
            members_count=Count(
                "memberships",
                filter=Q(memberships__is_active=True),
                distinct=True,
            ),
        )
        .order_by("id")
    )

    if status_filter in (
        OrganizationApprovalStatus.PENDING,
        OrganizationApprovalStatus.APPROVED,
        OrganizationApprovalStatus.SUSPENDED,
    ):
        orgs_qs = orgs_qs.filter(approval_status=status_filter)

    if search_query:
        orgs_qs = orgs_qs.filter(
            Q(name__icontains=search_query)
            | Q(slug__icontains=search_query)
            | Q(owner__email__icontains=search_query)
            | Q(owner__username__icontains=search_query)
        )

    organizations = list(orgs_qs)

    kpis = {
        "total_orgs": Organization.objects.count(),
        "pending_orgs": Organization.objects.filter(approval_status=OrganizationApprovalStatus.PENDING).count(),
        "active_products": (
            Product.objects.filter(is_deleted=False, is_sold=False).exclude(status=ProductStatus.SOLD).count()
        ),
        "credits_used_period": Subscription.objects.aggregate(total=Sum("ai_credits_used_period"))["total"] or 0,
        "demand_clicks": FeatureDemandEvent.objects.count(),
        "abuse_events": PromptAbuseLog.objects.count(),
    }

    demand_leaderboard = list(
        FeatureDemandEvent.objects.values("feature_key")
        .annotate(
            clicks=Count("id"),
            unique_orgs=Count("organization", distinct=True),
        )
        .order_by("-clicks", "feature_key")
    )
    abuse_logs = list(
        PromptAbuseLog.objects.select_related("organization", "user").order_by("-created_at")[:25]
    )

    return render(
        request,
        "platform_admin/dashboard.html",
        {
            "organizations": organizations,
            "kpis": kpis,
            "demand_leaderboard": demand_leaderboard,
            "abuse_logs": abuse_logs,
            "status_filter": status_filter,
            "search_query": search_query,
            "turnstile_status": get_turnstile_config_status(),
            "meta_pixel_config": resolve_meta_pixel_config(),
            "gtm_config": resolve_gtm_config(),
            "open_feedback_count": SubscriberFeedback.objects.filter(status=FeedbackStatus.OPEN).count(),
        },
    )


@platform_admin_required
def platform_admin_org_detail_view(request, org_id):
    """
    Inspect and configure a single tenant organization's plan, feature flag overrides,
    parameterized AI credit allowance & weights, pilot team members, ledger, and logs.
    """
    org = get_object_or_404(Organization.objects.select_related("owner"), pk=org_id)
    subscription = get_or_create_subscription(org)
    override = get_feature_override(org)
    entitlements = get_entitlement_snapshot(org)
    plans = list(
        Plan.objects.filter(Q(is_active=True) | Q(pk=subscription.plan_id)).order_by(
            "display_order", "monthly_price_eur", "id"
        )
    )
    memberships = list(
        OrganizationMembership.objects.select_related("user", "user__profile")
        .filter(organization=org)
        .order_by("id")
    )
    credit_ledger = list(
        AICreditLedger.objects.select_related("user", "product")
        .filter(organization=org)
        .order_by("-created_at", "-id")[:40]
    )
    demand_events = list(
        FeatureDemandEvent.objects.select_related("user")
        .filter(organization=org)
        .order_by("-created_at", "-id")[:20]
    )
    abuse_logs = list(
        PromptAbuseLog.objects.select_related("user")
        .filter(organization=org)
        .order_by("-created_at")[:20]
    )

    override_flags = (override.feature_flags_override or {}) if override else {}
    canonical_flag_rows = []
    for key in CANONICAL_FEATURE_FLAGS:
        if key in override_flags:
            override_state = "on" if override_flags[key] else "off"
        else:
            override_state = "inherit"
        canonical_flag_rows.append(
            {
                "key": key,
                "label": key.replace("_", " ").title(),
                "effective": entitlements["flags"].get(key, False),
                "override_state": override_state,
            }
        )

    override_weights = (override.credit_weights_override or {}) if override else {}
    credit_weight_rows = []
    for action_key in DEFAULT_CREDIT_WEIGHTS:
        credit_weight_rows.append(
            {
                "key": action_key,
                "label": action_key.replace("_", " ").title(),
                "effective": entitlements["credit_weights"].get(action_key, 1),
                "override_val": override_weights.get(action_key),
            }
        )

    return render(
        request,
        "platform_admin/organization_detail.html",
        {
            "org": org,
            "subscription": subscription,
            "override": override,
            "entitlements": entitlements,
            "plans": plans,
            "subscription_statuses": SubscriptionStatus.choices,
            "memberships": memberships,
            "credit_ledger": credit_ledger,
            "demand_events": demand_events,
            "abuse_logs": abuse_logs,
            "canonical_flag_rows": canonical_flag_rows,
            "credit_weight_rows": credit_weight_rows,
            "member_roles": OrganizationRole.choices,
        },
    )


@platform_admin_required
@require_POST
def platform_admin_update_entitlements_view(request, org_id):
    """
    Updates plan assignment, feature flag overrides, parameterized limits/weights,
    and optional manual AI credit grants for a tenant organization.
    """
    org = get_object_or_404(Organization, pk=org_id)
    subscription = get_or_create_subscription(org)

    plan_id = request.POST.get("plan_id")
    selected_plan = None
    if plan_id:
        selected_plan = Plan.objects.filter(pk=plan_id, is_active=True).first()

    new_status = (request.POST.get("subscription_status") or "").strip()

    new_flags_override: dict[str, bool] = {}
    for flag_key in CANONICAL_FEATURE_FLAGS:
        choice = (request.POST.get(f"flag_{flag_key}") or "inherit").strip().lower()
        if choice == "on":
            new_flags_override[flag_key] = True
        elif choice == "off":
            new_flags_override[flag_key] = False

    override_fields = {}
    for field_name in (
        "max_active_products_override",
        "monthly_ai_credits_override",
        "max_photos_per_product_override",
        "max_ai_photos_per_product_override",
        "max_seats_override",
    ):
        ok, parsed = _parse_optional_non_negative_int(request.POST.get(field_name))
        if not ok:
            messages.error(request, _("Invalid numeric value for %(field)s.") % {"field": field_name})
            return redirect("inventory:platform_admin_org_detail", org_id=org.pk)
        if field_name == "max_ai_photos_per_product_override" and parsed is not None and not (1 <= parsed <= 20):
            messages.error(request, _("Max AI photos per product override must be between 1 and 20."))
            return redirect("inventory:platform_admin_org_detail", org_id=org.pk)
        override_fields[field_name] = parsed

    new_weights_override: dict[str, int] = {}
    for action_key in DEFAULT_CREDIT_WEIGHTS:
        ok, parsed = _parse_optional_non_negative_int(request.POST.get(f"weight_{action_key}"))
        if not ok:
            messages.error(request, _("Invalid credit weight for %(action)s.") % {"action": action_key})
            return redirect("inventory:platform_admin_org_detail", org_id=org.pk)
        if parsed is not None:
            new_weights_override[action_key] = parsed

    raw_delta = (request.POST.get("credit_grant_delta") or "").strip()
    delta = 0
    if raw_delta:
        try:
            delta = int(raw_delta)
        except ValueError:
            messages.error(request, _("Credit adjustment delta must be a whole integer."))
            return redirect("inventory:platform_admin_org_detail", org_id=org.pk)

    with transaction.atomic():
        if selected_plan is not None and selected_plan.pk != subscription.plan_id:
            subscription.plan = selected_plan
        if new_status in dict(SubscriptionStatus.choices):
            subscription.status = new_status
        subscription.save()

        override, _created = OrganizationFeatureOverride.objects.get_or_create(organization=org)
        override.feature_flags_override = new_flags_override
        for fname, fval in override_fields.items():
            setattr(override, fname, fval)
        override.credit_weights_override = new_weights_override
        override.notes = (request.POST.get("notes") or "")[:2000]
        override.updated_by = request.user
        override.save()

        if delta != 0:
            reason = (request.POST.get("credit_grant_reason") or "superadmin_adjustment").strip()[:200]
            grant_credits(org, delta, action_key="admin_grant", user=request.user, reason=reason)

    messages.success(
        request,
        _("Updated plan, feature flags, and AI credit settings for %(org)s.") % {"org": org.name},
    )
    return redirect("inventory:platform_admin_org_detail", org_id=org.pk)


@platform_admin_required
@require_POST
def platform_admin_add_member_view(request, org_id):
    """
    Admin-assisted pilot shop member provisioning (Assistant or Manager seat without `is_staff`).
    """
    org = get_object_or_404(Organization, pk=org_id)
    email = (request.POST.get("email") or "").strip().lower()
    full_name = " ".join((request.POST.get("full_name") or "").split())[:150]
    raw_phone = " ".join((request.POST.get("phone") or "").split())
    role = (request.POST.get("role") or OrganizationRole.ASSISTANT).strip().lower()
    raw_password = (request.POST.get("password") or "").strip()

    if not email:
        messages.error(request, _("Member email address is required."))
        return redirect("inventory:platform_admin_org_detail", org_id=org.pk)

    try:
        validate_optional_phone(raw_phone)
    except ValidationError as exc:
        messages.error(request, exc.messages[0])
        return redirect("inventory:platform_admin_org_detail", org_id=org.pk)
    phone = normalize_optional_phone(raw_phone)

    if role not in (OrganizationRole.ASSISTANT, OrganizationRole.MANAGER, OrganizationRole.OWNER):
        role = OrganizationRole.ASSISTANT

    existing_user = User.objects.filter(Q(email__iexact=email) | Q(username__iexact=email)).first()
    if existing_user is not None:
        if is_platform_admin(existing_user):
            messages.error(request, _("Platform administrators cannot be attached as standard tenant seats."))
            return redirect("inventory:platform_admin_org_detail", org_id=org.pk)
        if OrganizationMembership.objects.filter(user=existing_user, is_active=True).exclude(organization=org).exists():
            messages.error(request, _("This user already belongs to another active workspace."))
            return redirect("inventory:platform_admin_org_detail", org_id=org.pk)
        OrganizationMembership.objects.update_or_create(
            organization=org,
            user=existing_user,
            defaults={"role": role, "is_active": True},
        )
        if phone:
            UserProfile.objects.update_or_create(user=existing_user, defaults={"phone": phone})
        messages.success(
            request,
            _("Attached %(email)s to %(org)s as %(role)s.")
            % {"email": existing_user.email or existing_user.username, "org": org.name, "role": role},
        )
    else:
        generated_pw = raw_password or secrets.token_urlsafe(12)
        with transaction.atomic():
            new_user = User.objects.create_user(
                username=email,
                email=email,
                password=generated_pw,
                first_name=full_name,
                is_active=True,
                is_staff=False,
                is_superuser=False,
            )
            UserProfile.objects.update_or_create(user=new_user, defaults={"phone": phone})
            OrganizationMembership.objects.create(
                organization=org,
                user=new_user,
                role=role,
                is_active=True,
            )
        if raw_password:
            messages.success(
                request,
                _("Created %(role)s account for %(email)s.") % {"role": role, "email": email},
            )
        else:
            messages.success(
                request,
                _("Created %(role)s account %(email)s with temporary password: %(pw)s")
                % {"role": role, "email": email, "pw": generated_pw},
            )

    return redirect("inventory:platform_admin_org_detail", org_id=org.pk)


def _get_org_member_for_credential_update(request, org_id, user_id):
    """Resolve an active non-superuser member inside `org_id` or raise Http404 on cross-org access."""
    if not getattr(request.user, "is_superuser", False):
        raise PermissionDenied(_("Superadmin privileges are required for this action."))
    org = get_object_or_404(Organization, pk=org_id)
    membership = (
        OrganizationMembership.objects.select_related("user")
        .filter(organization=org, user_id=user_id, is_active=True)
        .first()
    )
    if membership is None:
        raise Http404(_("Workspace member not found."))
    if membership.user.is_superuser:
        messages.error(
            request,
            _("Superuser credentials can only be changed via Django Admin or personal Account settings."),
        )
        return org, None
    return org, membership.user


@platform_admin_required
@require_POST
def platform_admin_update_member_email_view(request, org_id, user_id):
    """Superadmin manual email override for an active member of `org_id`."""
    org, target_user = _get_org_member_for_credential_update(request, org_id, user_id)
    if target_user is None:
        return redirect("inventory:platform_admin_org_detail", org_id=org.pk)

    try:
        updated_email = admin_update_user_email(
            target_user,
            request.POST.get("new_email") or "",
            acting_user=request.user,
        )
    except CredentialUpdateError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(
            request,
            _("Updated email address to %(email)s.") % {"email": updated_email},
        )
    return redirect("inventory:platform_admin_org_detail", org_id=org.pk)


@platform_admin_required
@require_POST
def platform_admin_set_member_password_view(request, org_id, user_id):
    """Superadmin manual or temporary-password reset for an active member of `org_id`."""
    org, target_user = _get_org_member_for_credential_update(request, org_id, user_id)
    if target_user is None:
        return redirect("inventory:platform_admin_org_detail", org_id=org.pk)

    generate_random = request.POST.get("generate_random") in ("1", "true", "on")
    raw_password = request.POST.get("new_password") or ""
    confirm_password = request.POST.get("confirm_password") or ""

    if not generate_random and raw_password != confirm_password:
        messages.error(request, _("The two passwords do not match."))
        return redirect("inventory:platform_admin_org_detail", org_id=org.pk)

    try:
        effective_pw = admin_set_user_password(
            target_user,
            raw_password=raw_password,
            acting_user=request.user,
            generate_random=generate_random,
        )
    except CredentialUpdateError as exc:
        messages.error(request, str(exc))
    else:
        target_label = target_user.email or target_user.username
        if generate_random:
            messages.success(
                request,
                _("Password reset for %(user)s. Temporary password: %(pw)s")
                % {"user": target_label, "pw": effective_pw},
            )
        else:
            messages.success(
                request,
                _("Updated password for %(user)s. Active sessions have been signed out.")
                % {"user": target_label},
            )
    return redirect("inventory:platform_admin_org_detail", org_id=org.pk)


@platform_admin_required
@require_POST
def platform_admin_org_status_view(request, org_id):
    """Approves, suspends, or reactivates a SaaS organization."""
    org = get_object_or_404(Organization, pk=org_id)
    action = (request.POST.get("action") or "").strip().lower()

    if org.is_internal_store and action == "suspend":
        messages.error(request, _("Tenant #1 internal store cannot be suspended."))
        return redirect("inventory:platform_admin_org_detail", org_id=org.pk)

    if action == "approve":
        org.approval_status = OrganizationApprovalStatus.APPROVED
        org.is_active = True
        org.save(update_fields=["approval_status", "is_active", "updated_at"])
        messages.success(request, _("Workspace %(org)s approved.") % {"org": org.name})
    elif action == "suspend":
        org.approval_status = OrganizationApprovalStatus.SUSPENDED
        org.is_active = False
        org.save(update_fields=["approval_status", "is_active", "updated_at"])
        messages.warning(request, _("Workspace %(org)s suspended.") % {"org": org.name})
    elif action == "reactivate":
        org.approval_status = OrganizationApprovalStatus.APPROVED
        org.is_active = True
        org.save(update_fields=["approval_status", "is_active", "updated_at"])
        messages.success(request, _("Workspace %(org)s reactivated.") % {"org": org.name})
    else:
        messages.error(request, _("Unsupported status action."))

    return redirect("inventory:platform_admin_org_detail", org_id=org.pk)


@platform_admin_required
@require_POST
def platform_admin_org_purge_view(request, org_id):
    """
    Permanently purges a SaaS organization, all its database records, and all stored
    `ProductImage` media objects. Protects Tenant #1 from deletion.
    """
    org = get_object_or_404(Organization, pk=org_id)
    if org.is_internal_store:
        messages.error(request, _("Tenant #1 internal store cannot be purged."))
        return redirect("inventory:platform_admin_org_detail", org_id=org.pk)

    confirm_slug = (request.POST.get("confirm_slug") or "").strip()
    if confirm_slug != org.slug:
        messages.error(request, _("Confirmation slug did not match %(slug)s. Purge aborted.") % {"slug": org.slug})
        return redirect("inventory:platform_admin_org_detail", org_id=org.pk)

    image_count = ProductImage.objects.filter(product__organization=org).exclude(image="").count()
    member_user_ids = list(
        OrganizationMembership.objects.filter(organization=org).values_list("user_id", flat=True)
    )
    org_name = org.name

    with transaction.atomic():
        # Use ProductQuerySet.delete() first so _deleting_product_pks suppresses
        # cascading ProductStatusLog mutations and triggers image cleanup signals safely.
        Product.objects.for_organization(org).delete()
        org.delete()
        if member_user_ids:
            orphan_candidates = User.objects.filter(
                pk__in=member_user_ids, is_superuser=False, is_staff=False
            ).exclude(org_memberships__is_active=True)
            orphan_candidates.update(is_active=False)

    messages.success(
        request,
        _("Purged workspace %(name)s and deleted %(files)d stored media file(s).")
        % {"name": org_name, "files": image_count},
    )
    return redirect("inventory:platform_admin_dashboard")


def _handle_analytics_channel_post(
    request,
    *,
    reset_fn,
    update_fn,
    resolve_fn,
    enabled_param: str,
    id_param: str,
    id_kwarg: str,
    enabled_attr: str,
    id_attr: str,
    configured_id_key: str,
    msg_reset: str,
    msg_saved_enabled: str,
    msg_enabled_no_id: str,
    msg_disabled: str,
):
    """Process POST save/reset updates for one Platform Control Plane analytics channel."""
    action = (request.POST.get("action") or "save").strip().lower()
    if action == "reset":
        reset_fn(user=request.user)
        messages.success(request, msg_reset)
        return redirect("inventory:platform_admin_dashboard")

    enabled = request.POST.get(enabled_param) in ("on", "true", "1", "yes")
    raw_id = request.POST.get(id_param, "")
    try:
        updated = update_fn(enabled=enabled, user=request.user, **{id_kwarg: raw_id})
    except ValidationError as exc:
        error_msg = exc.messages[0] if getattr(exc, "messages", None) else str(exc)
        messages.error(request, error_msg)
        return redirect("inventory:platform_admin_dashboard")

    if getattr(updated, enabled_attr):
        effective = resolve_fn()
        if effective.get(configured_id_key) or getattr(updated, id_attr):
            messages.success(request, msg_saved_enabled)
        else:
            messages.info(request, msg_enabled_no_id)
    else:
        messages.success(request, msg_disabled)
    return redirect("inventory:platform_admin_dashboard")


@platform_admin_required
@require_POST
def platform_admin_update_meta_pixel_view(request):
    """Update or reset SaaS Meta Pixel Tag ID and enabled state from Platform Control Plane."""
    return _handle_analytics_channel_post(
        request,
        reset_fn=reset_meta_pixel_settings_to_env,
        update_fn=update_meta_pixel_settings,
        resolve_fn=resolve_meta_pixel_config,
        enabled_param="meta_pixel_enabled",
        id_param="meta_pixel_id",
        id_kwarg="raw_pixel_id",
        enabled_attr="meta_pixel_enabled_override",
        id_attr="meta_pixel_id",
        configured_id_key="configured_pixel_id",
        msg_reset=_("Meta Pixel settings reset to .env defaults."),
        msg_saved_enabled=_("Meta Pixel settings saved and enabled."),
        msg_enabled_no_id=_(
            "Meta Pixel enabled. Add a numeric Tag ID or configure META_PIXEL_ID in .env to start tracking."
        ),
        msg_disabled=_("Meta Pixel tracking disabled cleanly."),
    )


@platform_admin_required
@require_POST
def platform_admin_update_gtm_view(request):
    """Update or reset SaaS Google Tag Manager Container ID and enabled state from Platform Control Plane."""
    return _handle_analytics_channel_post(
        request,
        reset_fn=reset_gtm_settings_to_env,
        update_fn=update_gtm_settings,
        resolve_fn=resolve_gtm_config,
        enabled_param="gtm_enabled",
        id_param="gtm_container_id",
        id_kwarg="raw_container_id",
        enabled_attr="gtm_enabled_override",
        id_attr="gtm_container_id",
        configured_id_key="configured_container_id",
        msg_reset=_("Google Tag Manager settings reset to .env defaults."),
        msg_saved_enabled=_("Google Tag Manager settings saved and enabled."),
        msg_enabled_no_id=_(
            "Google Tag Manager enabled. Add a Container ID (GTM-...) or configure SAAS_GTM_CONTAINER_ID in .env to start tracking."
        ),
        msg_disabled=_("Google Tag Manager tracking disabled cleanly."),
    )


VALID_FEEDBACK_STATUS_FILTERS = {FeedbackStatus.OPEN, FeedbackStatus.RESOLVED, "all"}
VALID_FEEDBACK_CATEGORY_FILTERS = {"all", *FeedbackCategory.values}


@platform_admin_required
def platform_admin_feedback_list_view(request):
    """
    Platform Superadmin triage inbox (/platform-admin/feedback/) for SaaS subscriber
    bug, friction, and idea reports with bulk Owner fallback contact resolution.
    """
    raw_status = request.GET.get("status", FeedbackStatus.OPEN).strip().lower()
    status_filter = raw_status if raw_status in VALID_FEEDBACK_STATUS_FILTERS else FeedbackStatus.OPEN

    raw_category = request.GET.get("category", "all").strip().lower()
    category_filter = raw_category if raw_category in VALID_FEEDBACK_CATEGORY_FILTERS else "all"

    counts = SubscriberFeedback.objects.aggregate(
        total=Count("id"),
        open=Count("id", filter=Q(status=FeedbackStatus.OPEN)),
        resolved=Count("id", filter=Q(status=FeedbackStatus.RESOLVED)),
    )

    qs = SubscriberFeedback.objects.select_related("organization", "user", "resolved_by").order_by("-created_at", "-id")
    if status_filter != "all":
        qs = qs.filter(status=status_filter)
    if category_filter != "all":
        qs = qs.filter(category=category_filter)

    paginator = Paginator(qs, 25)
    page_obj = paginator.get_page(request.GET.get("page"))

    page_items = list(page_obj.object_list)
    org_ids = [item.organization_id for item in page_items if item.organization_id]
    owner_map = resolve_owner_contacts_map(org_ids)

    feedback_rows = []
    for item in page_items:
        owner_info = owner_map.get(item.organization_id) if item.organization_id else None
        owner_fallback = None
        if owner_info and owner_info.get("user_id") != item.user_id:
            owner_fallback = owner_info
        feedback_rows.append(
            {
                "item": item,
                "whatsapp_url": build_whatsapp_url(item.submitter_phone),
                "owner_fallback": owner_fallback,
            }
        )

    return render(
        request,
        "platform_admin/feedback_list.html",
        {
            "feedback_rows": feedback_rows,
            "page_obj": page_obj,
            "counts": counts,
            "status_filter": status_filter,
            "category_filter": category_filter,
            "category_choices": FeedbackCategory.choices,
            "feedback_notes_max_length": FEEDBACK_MAX_LENGTH,
        },
    )


@platform_admin_required
@require_POST
def platform_admin_feedback_update_view(request, feedback_id):
    """Update internal admin notes and/or Open/Resolved status on a SubscriberFeedback entry."""
    feedback = get_object_or_404(SubscriberFeedback, pk=feedback_id)
    action = (request.POST.get("action") or "save").strip().lower()
    admin_notes = (request.POST.get("admin_notes") or "").strip()[:FEEDBACK_MAX_LENGTH]

    feedback.admin_notes = admin_notes
    if action == "resolve":
        feedback.status = FeedbackStatus.RESOLVED
        feedback.resolved_at = timezone.now()
        feedback.resolved_by = request.user
        feedback.save(update_fields=["admin_notes", "status", "resolved_at", "resolved_by", "updated_at"])
        messages.success(request, _("Feedback #%(id)s marked as resolved.") % {"id": feedback.pk})
    elif action == "reopen":
        feedback.status = FeedbackStatus.OPEN
        feedback.resolved_at = None
        feedback.resolved_by = None
        feedback.save(update_fields=["admin_notes", "status", "resolved_at", "resolved_by", "updated_at"])
        messages.success(request, _("Feedback #%(id)s reopened.") % {"id": feedback.pk})
    else:
        feedback.save(update_fields=["admin_notes", "updated_at"])
        messages.success(request, _("Saved internal notes for feedback #%(id)s.") % {"id": feedback.pk})

    raw_status = (request.POST.get("status_filter") or FeedbackStatus.OPEN).strip().lower()
    status_filter = raw_status if raw_status in VALID_FEEDBACK_STATUS_FILTERS else FeedbackStatus.OPEN
    raw_category = (request.POST.get("category_filter") or "all").strip().lower()
    category_filter = raw_category if raw_category in VALID_FEEDBACK_CATEGORY_FILTERS else "all"

    redirect_url = (
        f"{reverse('inventory:platform_admin_feedback_list')}?status={status_filter}&category={category_filter}"
    )
    return redirect(redirect_url)

