import json
import logging

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db.models import Q
from django.utils.translation import gettext as _
from pywebpush import WebPushException, webpush

from inventory.models import (
    ClarificationStatus,
    OrganizationRole,
    ProductClarification,
    ProductStatus,
    PushSubscription,
)
from inventory.permissions import ROLE_MANAGER

logger = logging.getLogger(__name__)


def is_push_configured() -> bool:
    """Return True if both VAPID_PUBLIC_KEY and VAPID_PRIVATE_KEY are configured."""
    pub = getattr(settings, "VAPID_PUBLIC_KEY", "").strip()
    priv = getattr(settings, "VAPID_PRIVATE_KEY", "").strip()
    return bool(pub and priv)


def _get_default_badge_count(organization=None) -> int:
    """Return current count of unresolved clarification questions on active products."""
    try:
        qs = ProductClarification.objects.filter(
            status=ClarificationStatus.PENDING,
            product__is_deleted=False,
            product__is_sold=False,
        ).exclude(product__status=ProductStatus.SOLD)
        if organization is not None:
            org_id = organization.pk if hasattr(organization, "pk") else organization
            qs = qs.filter(product__organization_id=org_id)
        return qs.count()
    except Exception:
        return 0


def send_push_to_subscription(
    subscription: PushSubscription,
    title: str,
    body: str,
    url: str = "/dashboard/",
    tag: str = "",
    badge_count: int | None = None,
    organization=None,
) -> bool:
    """
    Send an encrypted Web Push notification payload to a single PushSubscription.
    Automatically prunes the subscription record if the push service returns HTTP 404 or 410 Gone.
    """
    if not is_push_configured():
        logger.debug("Skipping push notification: VAPID keys are not configured.")
        return False

    if badge_count is None:
        badge_count = _get_default_badge_count(organization=organization)

    payload = {
        "title": title,
        "body": body,
        "url": url or "/dashboard/",
        "tag": tag or "2ndhand-general",
        "icon": "/static/inventory/icons/icon-192.png",
        "badge": "/static/inventory/icons/icon-192.png",
        "badge_count": int(badge_count),
    }

    claims_email = getattr(settings, "VAPID_CLAIMS_EMAIL", "mailto:admin@localhost").strip()
    if claims_email and not claims_email.startswith("mailto:"):
        claims_email = f"mailto:{claims_email}"

    try:
        webpush(
            subscription_info={
                "endpoint": subscription.endpoint,
                "keys": {
                    "p256dh": subscription.p256dh,
                    "auth": subscription.auth,
                },
            },
            data=json.dumps(payload),
            vapid_private_key=settings.VAPID_PRIVATE_KEY.strip(),
            vapid_claims={"sub": claims_email or "mailto:admin@localhost"},
            timeout=5,
        )
        return True
    except WebPushException as exc:
        status_code = getattr(getattr(exc, "response", None), "status_code", None)
        if status_code in (404, 410):
            logger.info(
                "Pruning expired/revoked PushSubscription id=%s (HTTP %s).",
                subscription.pk,
                status_code,
            )
            subscription.delete()
        else:
            logger.warning(
                "WebPushException for subscription id=%s (HTTP %s): %s",
                subscription.pk,
                status_code,
                exc,
            )
        return False
    except Exception as exc:
        logger.warning("Unexpected error sending web push to subscription id=%s: %s", subscription.pk, exc)
        return False


def _org_allows_push(organization, *, user=None) -> bool:
    """Return True only when the target workspace is entitled to `push_notifications`."""
    from django.conf import settings as django_settings

    from inventory.middleware import resolve_user_organization
    from inventory.services.entitlements_service import has_feature

    resolved_org = organization
    if resolved_org is None and user is not None:
        resolved_org, _membership = resolve_user_organization(user)
    if resolved_org is None:
        if user is not None:
            return False
        return not bool(getattr(django_settings, "IS_SAAS_MODE", False))
    return has_feature(resolved_org, "push_notifications")


def send_push_to_user(
    user,
    title: str,
    body: str,
    url: str = "/dashboard/",
    tag: str = "",
    badge_count: int | None = None,
    organization=None,
) -> int:
    """
    Send a Web Push notification to all active device subscriptions of a given user.
    Returns the number of successfully delivered notifications.
    """
    if not user or not getattr(user, "is_active", False) or not is_push_configured():
        return 0
    if not _org_allows_push(organization, user=user):
        return 0

    subscriptions = list(PushSubscription.objects.filter(user=user, is_active=True))
    sent_count = 0
    for sub in subscriptions:
        if send_push_to_subscription(
            subscription=sub,
            title=title,
            body=body,
            url=url,
            tag=tag,
            badge_count=badge_count,
            organization=organization,
        ):
            sent_count += 1
    return sent_count


def _resolve_group_users_for_push(group_name: str, organization=None):
    User = get_user_model()
    if organization is not None:
        org_id = organization.pk if hasattr(organization, "pk") else organization
        is_internal = bool(getattr(organization, "is_internal_store", False))
        if group_name == ROLE_MANAGER:
            org_q = Q(
                org_memberships__organization_id=org_id,
                org_memberships__is_active=True,
                org_memberships__role__in=(OrganizationRole.OWNER, OrganizationRole.MANAGER),
            )
            if is_internal:
                legacy_q = Q(
                    Q(groups__name=group_name) | Q(is_staff=True) | Q(is_superuser=True)
                ) & ~Q(org_memberships__is_active=True, org_memberships__organization__is_internal_store=False)
                return User.objects.filter(is_active=True).filter(org_q | legacy_q).distinct()
            return User.objects.filter(is_active=True).filter(org_q).distinct()

        org_q = Q(
            org_memberships__organization_id=org_id,
            org_memberships__is_active=True,
            org_memberships__role=OrganizationRole.ASSISTANT,
        )
        if is_internal:
            legacy_q = Q(groups__name=group_name) & ~Q(
                org_memberships__is_active=True,
                org_memberships__organization__is_internal_store=False,
            )
            return User.objects.filter(is_active=True).filter(org_q | legacy_q).distinct()
        return User.objects.filter(is_active=True).filter(org_q).distinct()

    if group_name == ROLE_MANAGER:
        return User.objects.filter(
            is_active=True,
        ).filter(Q(groups__name=group_name) | Q(is_staff=True) | Q(is_superuser=True)).distinct()
    return User.objects.filter(
        is_active=True,
        groups__name=group_name,
    ).distinct()


def send_push_to_group(
    group_name: str,
    title: str,
    body: str,
    url: str = "/dashboard/",
    tag: str = "",
    badge_count: int | None = None,
    organization=None,
) -> int:
    """
    Send a Web Push notification to all active subscriptions of users belonging to `group_name`,
    strictly scoped to `organization` when supplied so tenants never receive cross-org alerts.
    """
    if not is_push_configured():
        return 0
    if not _org_allows_push(organization):
        return 0

    users = _resolve_group_users_for_push(group_name, organization=organization)
    subscriptions = list(
        PushSubscription.objects.filter(
            user__in=users,
            is_active=True,
        ).select_related("user")
    )
    sent_count = 0
    for sub in subscriptions:
        if send_push_to_subscription(
            subscription=sub,
            title=title,
            body=body,
            url=url,
            tag=tag,
            badge_count=badge_count,
            organization=organization,
        ):
            sent_count += 1
    return sent_count


def send_out_of_sync_notification(product, trigger_reason: str | None = None) -> int:
    """
    Send Web Push notification to active Managers of `product.organization` when a
    published product transitions to out of sync with external platforms.
    """
    if not getattr(settings, "PUSH_NOTIFICATIONS_LIVE_SIGNALS", False):
        return 0
    if not is_push_configured():
        return 0

    title = str(_("⚠️ Product Out of Sync: %(title)s") % {"title": product.display_title})
    badges = getattr(product, "platform_sync_reason_badges", [])
    if badges:
        reason_labels = ", ".join(str(b["label"]) for b in badges)
        body = str(_("Updated: %(reasons)s. External platform listings require updating.")) % {
            "reasons": reason_labels
        }
    else:
        body = str(_("Modifications detected on published item. External platform listings require updating."))
    url = f"/products/{product.pk}/"
    tag = f"product-out-of-sync-{product.pk}"

    return send_push_to_group(
        group_name=ROLE_MANAGER,
        title=title,
        body=body,
        url=url,
        tag=tag,
        organization=getattr(product, "organization", None),
    )
