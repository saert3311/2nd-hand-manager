from django.conf import settings

from inventory.middleware import resolve_user_organization
from inventory.models import ClarificationStatus, ProductClarification, ProductStatus
from inventory.permissions import is_manager, is_platform_admin
from inventory.services.entitlements_service import get_entitlement_snapshot


def notifications(request):
    """
    Global context processor providing tenant-scoped count of unresolved clarification
    questions and manager access status.
    Returns 0 and False for unauthenticated users or requests without an organization.
    """
    user = getattr(request, "user", None)
    if user and user.is_authenticated:
        org = getattr(request, "organization", None)
        if org is None:
            org, _ = resolve_user_organization(user)
        if org is not None:
            count = (
                ProductClarification.objects.filter(
                    status=ClarificationStatus.PENDING,
                    product__organization=org,
                    product__is_deleted=False,
                    product__is_sold=False,
                )
                .exclude(product__status=ProductStatus.SOLD)
                .count()
            )
        else:
            count = 0
        return {
            "pending_clarifications_count": count,
            "can_manage": is_manager(user, organization=org),
        }
    return {
        "pending_clarifications_count": 0,
        "can_manage": False,
    }


def _resolve_request_org_and_entitlements(request):
    """Memoize organization, membership, and entitlement snapshot for the current request."""
    user = getattr(request, "user", None)
    if not (user and user.is_authenticated):
        return None, None, None
    if hasattr(request, "_cached_entitlement_tuple"):
        return request._cached_entitlement_tuple
    org = getattr(request, "organization", None)
    membership = getattr(request, "org_membership", None)
    if org is None:
        org, resolved_membership = resolve_user_organization(user)
        if membership is None:
            membership = resolved_membership
    snapshot = get_entitlement_snapshot(org) if org is not None else None
    result = (org, membership, snapshot)
    request._cached_entitlement_tuple = result
    return result


def saas_context(request):
    """
    Global context processor exposing tenant workspace metadata, platform admin flag,
    and SaaS runtime mode toggles without altering `notifications()` return contract.
    """
    from .services.marketing_service import resolve_gtm_config, resolve_meta_pixel_config

    user = getattr(request, "user", None)
    org, _membership, snapshot = _resolve_request_org_and_entitlements(request)
    is_saas_mode = bool(getattr(settings, "IS_SAAS_MODE", False))
    meta_pixel_cfg = resolve_meta_pixel_config()
    gtm_cfg = resolve_gtm_config()
    return {
        "is_platform_admin": is_platform_admin(user),
        "current_organization": org,
        "org_entitlements": snapshot,
        "IS_SAAS_MODE": is_saas_mode,
        "SAAS_BRAND_NAME": getattr(settings, "SAAS_BRAND_NAME", "Rápido Pack"),
        "SAAS_DOMAIN": getattr(settings, "SAAS_DOMAIN", "rapidopack.es"),
        "SAAS_SUPPORT_EMAIL": getattr(settings, "SAAS_SUPPORT_EMAIL", "soporte@rapidopack.es"),
        "SAAS_LEGAL_ENTITY": getattr(settings, "SAAS_LEGAL_ENTITY", "Rápido Pack"),
        "SAAS_LEGAL_TAX_ID": getattr(settings, "SAAS_LEGAL_TAX_ID", ""),
        "SAAS_LEGAL_ADDRESS": getattr(settings, "SAAS_LEGAL_ADDRESS", "España"),
        "META_PIXEL_ID": meta_pixel_cfg["pixel_id"],
        "META_PIXEL_ENABLED": meta_pixel_cfg["enabled"],
        "SAAS_GTM_CONTAINER_ID": gtm_cfg["container_id"],
        "SAAS_GTM_ENABLED": gtm_cfg["enabled"],
    }


def turnstile(request):
    """
    Global context processor injecting Cloudflare Turnstile settings and locale into templates.
    """
    from inventory.services.turnstile_service import get_turnstile_template_context

    return get_turnstile_template_context()


def pwa_push(request):
    """
    Global context processor exposing VAPID public key, push configuration status,
    plan entitlement visibility, and whether the user has an active PushSubscription.
    """
    from inventory.models import PushSubscription
    from inventory.services.push_service import is_push_configured

    vapid_public_key = getattr(settings, "VAPID_PUBLIC_KEY", "").strip()
    push_configured = is_push_configured()
    has_sub = False
    push_feature_enabled = False
    user = getattr(request, "user", None)
    if user and user.is_authenticated:
        _org, _membership, snapshot = _resolve_request_org_and_entitlements(request)
        push_feature_enabled = (
            bool(snapshot.get("flags", {}).get("push_notifications", False))
            if snapshot is not None
            else False
        )
        if push_feature_enabled:
            has_sub = PushSubscription.objects.filter(user=user, is_active=True).exists()
    return {
        "VAPID_PUBLIC_KEY": vapid_public_key,
        "PUSH_CONFIGURED": push_configured,
        "user_has_push_subscription": has_sub,
        "push_feature_enabled": push_feature_enabled,
    }


def build_info(request):
    """
    Expose compilation timestamp, Git commit SHA, version, and environment metadata
    strictly to authenticated superadmins (`is_superuser=True`).
    """
    user = getattr(request, "user", None)
    if not (user and getattr(user, "is_authenticated", False) and getattr(user, "is_superuser", False)):
        return {"build_info": None}

    from inventory.services.version_service import get_build_info

    return {"build_info": get_build_info()}
