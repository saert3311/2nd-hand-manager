from functools import wraps

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.utils.translation import gettext as _

ROLE_ASSISTANT = "assistants"
ROLE_MANAGER = "managers"


def is_platform_admin(user) -> bool:
    """
    Returns True strictly for Platform Superadmins (`is_superuser` or `is_staff`).
    SaaS Tenant Owners/Managers never hold `is_staff` or `is_superuser`.
    """
    if not user or not getattr(user, "is_authenticated", False):
        return False
    return bool(user.is_superuser or user.is_staff)


def is_manager(user, organization=None) -> bool:
    """
    Returns True if user is a Platform Superadmin, in the legacy 'managers' group,
    or holds an active OWNER / MANAGER OrganizationMembership (optionally scoped to `organization`).
    """
    if not user or not getattr(user, "is_authenticated", False):
        return False
    if is_platform_admin(user):
        return True
    if organization is None or getattr(organization, "is_internal_store", False):
        if user.groups.filter(name=ROLE_MANAGER).exists():
            return True

    from inventory.models import OrganizationMembership, OrganizationRole

    qs = OrganizationMembership.objects.filter(
        user=user,
        is_active=True,
        role__in=(OrganizationRole.OWNER, OrganizationRole.MANAGER),
    )
    if organization is not None:
        org_id = organization.pk if hasattr(organization, "pk") else organization
        qs = qs.filter(organization_id=org_id)
    return qs.exists()


def is_assistant(user, organization=None) -> bool:
    """
    Returns True if user is in the legacy 'assistants' group or holds an active
    ASSISTANT OrganizationMembership (optionally scoped to `organization`).
    """
    if not user or not getattr(user, "is_authenticated", False):
        return False
    if organization is None or getattr(organization, "is_internal_store", False):
        if user.groups.filter(name=ROLE_ASSISTANT).exists():
            return True

    from inventory.models import OrganizationMembership, OrganizationRole

    qs = OrganizationMembership.objects.filter(
        user=user,
        is_active=True,
        role=OrganizationRole.ASSISTANT,
    )
    if organization is not None:
        org_id = organization.pk if hasattr(organization, "pk") else organization
        qs = qs.filter(organization_id=org_id)
    return qs.exists()


def require_active_organization(request):
    """
    Resolves and validates `request.organization` (falling back to user resolution when
    invoked outside full middleware stack), raising PermissionDenied if missing, inactive,
    or awaiting admin approval.
    """
    from inventory.middleware import resolve_user_organization
    from inventory.models import OrganizationApprovalStatus

    org = getattr(request, "organization", None)
    if org is None:
        org, membership = resolve_user_organization(getattr(request, "user", None))
        request.organization = org
        request.org_membership = membership

    if org is None:
        raise PermissionDenied(_("No active workspace organization is assigned to your account."))
    if not org.is_active or org.approval_status == OrganizationApprovalStatus.SUSPENDED:
        raise PermissionDenied(_("This workspace account is suspended or inactive."))
    if org.approval_status != OrganizationApprovalStatus.APPROVED:
        raise PermissionDenied(_("Your account is pending administrator approval."))
    return org


def manager_required(view_func):
    """
    Decorator requiring the user to have manager privileges within their active organization.
    """
    @wraps(view_func)
    @login_required
    def _wrapped_view(request, *args, **kwargs):
        org = getattr(request, "organization", None)
        if not is_manager(request.user, organization=org):
            raise PermissionDenied(_("Manager privileges required to access this action."))
        return view_func(request, *args, **kwargs)
    return _wrapped_view


def saas_mode_required(view_func):
    """Decorator failing closed with HTTP 404 when APP_MODE != saas (runs before auth/method decorators)."""
    @wraps(view_func)
    def _wrapped_view(request, *args, **kwargs):
        if not getattr(settings, "IS_SAAS_MODE", False):
            raise Http404("Not found")
        return view_func(request, *args, **kwargs)
    return _wrapped_view


def platform_admin_required(view_func):
    """
    Decorator restricting Platform Control Plane views strictly to Platform Superadmins.
    """
    @wraps(view_func)
    @login_required
    def _wrapped_view(request, *args, **kwargs):
        if not is_platform_admin(request.user):
            raise PermissionDenied(_("Platform administrator privileges required."))
        return view_func(request, *args, **kwargs)
    return _wrapped_view
