from contextvars import ContextVar

from django.conf import settings
from django.http import JsonResponse
from django.shortcuts import redirect
from django.urls import reverse
from django.utils.translation import gettext as _

_current_user: ContextVar = ContextVar("current_user", default=None)
_current_organization: ContextVar = ContextVar("current_organization", default=None)


def get_current_user():
    """
    Returns the authenticated user from the current request context, or None.
    Thread-safe and async-safe across concurrent requests.
    """
    return _current_user.get()


def set_current_user(user):
    """
    Explicitly sets the user for the current context (useful for tests or tasks).
    Returns a token that can be passed to reset_current_user.
    """
    return _current_user.set(user)


def reset_current_user(token):
    """Resets the context variable to the state before set_current_user was called."""
    _current_user.reset(token)


def get_current_organization():
    """Returns the resolved Organization for the current request context, or None."""
    return _current_organization.get()


def set_current_organization(organization):
    """Sets the Organization for the current context and returns a reset token."""
    return _current_organization.set(organization)


def reset_current_organization(token):
    """Resets the organization context variable using the given token."""
    _current_organization.reset(token)


def resolve_user_organization(user):
    """
    Resolves `(organization, membership)` for an authenticated user.
    - Active `OrganizationMembership` takes precedence.
    - Users without memberships fall back to Tenant #1 (`Rápido Pack`) only when running
      in storefront mode or when the user is a platform admin (`is_staff`/`is_superuser`).
    """
    if not user or not getattr(user, "is_authenticated", False):
        return None, None

    from inventory.models import OrganizationMembership, get_default_organization

    membership = (
        OrganizationMembership.objects.select_related("organization")
        .filter(user=user, is_active=True)
        .order_by("id")
        .first()
    )
    if membership is not None:
        return membership.organization, membership

    if not getattr(settings, "IS_SAAS_MODE", False) or user.is_superuser or user.is_staff:
        return get_default_organization(), None

    return None, None


class CurrentUserMiddleware:
    """
    Middleware that captures the authenticated request user in a thread-safe contextvar,
    making it available across model saves, signals, and audit log handlers.
    """

    STATELESS_EXACT_PATHS = ("/sw.js", "/manifest.json", "/favicon.ico")

    def __init__(self, get_response):
        self.get_response = get_response

    @classmethod
    def _is_stateless_request(cls, path: str) -> bool:
        if path in cls.STATELESS_EXACT_PATHS:
            return True
        for prefix_attr in ("STATIC_URL", "MEDIA_URL"):
            prefix = getattr(settings, prefix_attr, "") or ""
            if prefix.startswith("/") and path.startswith(prefix):
                return True
        return False

    def __call__(self, request):
        if self._is_stateless_request(request.path):
            return self.get_response(request)
        user = getattr(request, "user", None)
        authenticated_user = user if (user and getattr(user, "is_authenticated", False)) else None
        token = _current_user.set(authenticated_user)
        try:
            response = self.get_response(request)
        finally:
            _current_user.reset(token)
        return response


class OrganizationContextMiddleware:
    """
    Resolves `request.organization` and `request.org_membership` for authenticated users
    and binds the active organization in a thread-safe ContextVar.
    """

    PENDING_CHECKOUT_EXEMPT_PREFIXES = (
        "/billing/",
        "/account/",
        "/logout/",
        "/login/",
        "/register/",
        "/verify-email/",
        "/password-reset/",
        "/reset/",
        "/i18n/",
        "/privacy/",
        "/terms/",
        "/webhooks/",
        "/api/feedback/",
        "/platform-admin/",
        "/admin/",
    )

    def __init__(self, get_response):
        self.get_response = get_response

    @classmethod
    def _is_pending_checkout_exempt(cls, path: str) -> bool:
        if path == "/" or CurrentUserMiddleware._is_stateless_request(path):
            return True
        return any(path.startswith(prefix) for prefix in cls.PENDING_CHECKOUT_EXEMPT_PREFIXES)

    @staticmethod
    def _is_api_or_json_request(request) -> bool:
        path = request.path or ""
        accept = (request.headers.get("Accept") or "").lower()
        return (
            path.startswith("/api/")
            or path.endswith(("/identify/", "/generate-ai/", "/verify-compliance/"))
            or request.headers.get("X-Requested-With") == "XMLHttpRequest"
            or "application/json" in accept
        )

    def __call__(self, request):
        if CurrentUserMiddleware._is_stateless_request(request.path):
            request.organization = None
            request.org_membership = None
            return self.get_response(request)

        user = getattr(request, "user", None)
        organization, membership = resolve_user_organization(user)
        request.organization = organization
        request.org_membership = membership

        token = _current_organization.set(organization)
        try:
            if (
                getattr(settings, "IS_SAAS_MODE", False)
                and user
                and getattr(user, "is_authenticated", False)
                and organization is not None
                and not organization.is_internal_store
                and not self._is_pending_checkout_exempt(request.path)
            ):
                from inventory.models import OrganizationApprovalStatus, Subscription, SubscriptionStatus
                from inventory.permissions import is_platform_admin

                if (
                    organization.is_active
                    and organization.approval_status == OrganizationApprovalStatus.APPROVED
                    and not is_platform_admin(user)
                    and Subscription.objects.filter(
                        organization=organization,
                        status=SubscriptionStatus.PENDING_CHECKOUT,
                    ).exists()
                ):
                    subscribe_url = reverse("inventory:billing_subscribe")
                    if self._is_api_or_json_request(request):
                        return JsonResponse(
                            {
                                "success": False,
                                "error": str(
                                    _("Please complete your subscription checkout to activate your workspace.")
                                ),
                                "billing_url": subscribe_url,
                            },
                            status=402,
                        )
                    return redirect(subscribe_url)

            response = self.get_response(request)
        finally:
            _current_organization.reset(token)
        return response
