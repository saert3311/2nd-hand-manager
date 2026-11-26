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


def saas_context(request):
    """
    Global context processor exposing tenant workspace metadata, platform admin flag,
    and SaaS runtime mode toggles without altering `notifications()` return contract.
    """
    user = getattr(request, "user", None)
    org = getattr(request, "organization", None)
    if user and user.is_authenticated and org is None:
        org, _ = resolve_user_organization(user)
    return {
        "is_platform_admin": is_platform_admin(user),
        "current_organization": org if (user and user.is_authenticated) else None,
        "org_entitlements": (
            get_entitlement_snapshot(org)
            if (user and user.is_authenticated and org is not None)
            else None
        ),
        "IS_SAAS_MODE": getattr(settings, "IS_SAAS_MODE", False),
        "SAAS_BRAND_NAME": getattr(settings, "SAAS_BRAND_NAME", "Rápido Pack"),
    }


def turnstile(request):
    """
    Global context processor injecting Cloudflare Turnstile settings into templates.
    """
    return {
        "TURNSTILE_SITE_KEY": getattr(settings, "TURNSTILE_SITE_KEY", ""),
        "TURNSTILE_ENABLED": getattr(settings, "TURNSTILE_ENABLED", False),
    }


def pwa_push(request):
    """
    Global context processor exposing VAPID public key, push configuration status,
    and whether the authenticated user has at least one active PushSubscription.
    """
    from inventory.models import PushSubscription
    from inventory.services.push_service import is_push_configured

    vapid_public_key = getattr(settings, "VAPID_PUBLIC_KEY", "").strip()
    push_configured = is_push_configured()
    has_sub = False
    if getattr(request, "user", None) and request.user.is_authenticated:
        has_sub = PushSubscription.objects.filter(user=request.user, is_active=True).exists()
    return {
        "VAPID_PUBLIC_KEY": vapid_public_key,
        "PUSH_CONFIGURED": push_configured,
        "user_has_push_subscription": has_sub,
    }


def build_info(request):
    """
    Global context processor injecting compilation timestamp, Git commit SHA,
    application version, and environment metadata into templates.
    """
    from inventory.services.version_service import get_build_info

    return {"build_info": get_build_info()}
