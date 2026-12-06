import logging
import re
from urllib.parse import urlsplit

from django.conf import settings
from django.core.cache import cache
from django.core.exceptions import ObjectDoesNotExist, ValidationError
from django.core.mail import EmailMessage
from django.core.validators import validate_email
from django.urls import reverse
from django.utils.translation import gettext as _

from ..context_processors import _resolve_request_org_and_entitlements
from ..models import (
    FeedbackCategory,
    Organization,
    OrganizationMembership,
    OrganizationRole,
    SubscriberFeedback,
)
from ..permissions import is_manager
from .version_service import get_build_info

logger = logging.getLogger(__name__)

FEEDBACK_MIN_LENGTH = 5
FEEDBACK_MAX_LENGTH = 2000
FEEDBACK_RATE_LIMIT = 5
FEEDBACK_RATE_WINDOW = 900

VIEWPORT_RE = re.compile(r"^\d{2,5}x\d{2,5}$")
CONTROL_CHAR_RE = re.compile(r"[\x00-\x1f\x7f]")


def is_feedback_rate_limited(user_id: int) -> bool:
    """Return True when the user has already reached the burst feedback rate limit."""
    return cache.get(f"feedback_submit:{user_id}", 0) >= FEEDBACK_RATE_LIMIT


def consume_feedback_rate_limit(user_id: int) -> bool:
    """Enforce per-user burst rate limit for feedback submissions; returns True if allowed."""
    key = f"feedback_submit:{user_id}"
    attempts = cache.get(key, 0)
    if attempts >= FEEDBACK_RATE_LIMIT:
        return False
    cache.add(key, 0, timeout=FEEDBACK_RATE_WINDOW)
    try:
        cache.incr(key)
    except ValueError:
        cache.set(key, 1, timeout=FEEDBACK_RATE_WINDOW)
    return True


def validate_feedback_input(category: str, message: str) -> tuple[str, str]:
    """Validate and normalize feedback category and message length."""
    cleaned_category = str(category or "").strip().lower()
    if cleaned_category not in FeedbackCategory.values:
        raise ValidationError(_("Please select a valid feedback category."))

    cleaned_message = str(message or "").strip()
    if len(cleaned_message) < FEEDBACK_MIN_LENGTH:
        raise ValidationError(
            _("Please write at least %(min_chars)d characters so we can understand the issue.")
            % {"min_chars": FEEDBACK_MIN_LENGTH}
        )
    if len(cleaned_message) > FEEDBACK_MAX_LENGTH:
        raise ValidationError(
            _("Feedback message cannot exceed %(max_chars)d characters.") % {"max_chars": FEEDBACK_MAX_LENGTH}
        )
    return cleaned_category, cleaned_message


def _clean_single_line(raw_value: str | None, max_len: int = 200) -> str:
    """Strip CR/LF and control characters so header/subject lines cannot be injected."""
    cleaned = CONTROL_CHAR_RE.sub(" ", str(raw_value or "")).strip()
    return cleaned[:max_len]


def _safe_valid_email(raw_email: str | None) -> str:
    """Return stripped valid email address or '' (rejects header injection chars)."""
    candidate = str(raw_email or "").strip()
    if not candidate or "\r" in candidate or "\n" in candidate:
        return ""
    try:
        validate_email(candidate)
    except ValidationError:
        return ""
    return candidate


def _safe_user_phone(user) -> str:
    """Safely read UserProfile.phone without failing when profile row is absent."""
    if user is None:
        return ""
    try:
        profile = user.profile
    except (AttributeError, ObjectDoesNotExist):
        return ""
    return _clean_single_line(getattr(profile, "phone", ""), max_len=32)


def build_whatsapp_url(phone: str | None) -> str:
    """Return https://wa.me/<digits> when phone has 7..15 digits, else ''."""
    digits = re.sub(r"\D+", "", str(phone or ""))
    if 7 <= len(digits) <= 15:
        return f"https://wa.me/{digits}"
    return ""


def _build_contact_dict(user) -> dict:
    """Normalize display name, email, phone, and WhatsApp link for a User instance."""
    phone = _safe_user_phone(user)
    full_name = ""
    if hasattr(user, "get_full_name"):
        full_name = (user.get_full_name() or "").strip()
    return {
        "user_id": getattr(user, "pk", None),
        "name": full_name or getattr(user, "username", ""),
        "email": _safe_valid_email(getattr(user, "email", "")),
        "phone": phone,
        "whatsapp_url": build_whatsapp_url(phone),
    }


def _extract_safe_relative_path(raw_path: str | None) -> str:
    """Accept only relative paths starting with '/' (rejecting '//', 'javascript:', 'data:')."""
    cleaned = CONTROL_CHAR_RE.sub("", str(raw_path or "")).strip()
    if not cleaned:
        return ""
    lowered = cleaned.lower()
    if lowered.startswith(("javascript:", "data:", "vbscript:", "//")):
        return ""
    if not cleaned.startswith("/"):
        return ""
    return cleaned[:500]


def sanitize_page_url(raw_url: str | None, referer: str | None = None) -> str:
    """Sanitize client-supplied relative URL or extract safe relative path from HTTP Referer."""
    direct = _extract_safe_relative_path(raw_url)
    if direct:
        return direct
    referer_clean = CONTROL_CHAR_RE.sub("", str(referer or "")).strip()
    if not referer_clean:
        return ""
    try:
        parsed = urlsplit(referer_clean)
    except ValueError:
        return ""
    if parsed.scheme and parsed.scheme.lower() not in {"http", "https"}:
        return ""
    path = parsed.path or ""
    if not path.startswith("/"):
        return ""
    candidate = f"{path}?{parsed.query}" if parsed.query else path
    return _extract_safe_relative_path(candidate)


def sanitize_viewport(raw_viewport: str | None) -> str:
    """Validate viewport string against '<width>x<height>' (2-5 digits each), else ''."""
    cleaned = str(raw_viewport or "").strip().lower()
    if VIEWPORT_RE.fullmatch(cleaned):
        return cleaned
    return ""


def resolve_owner_contact(organization, *, exclude_user_id: int | None = None) -> dict | None:
    """Resolve Organization Owner contact fallback (returns None if owner matches exclude_user_id)."""
    if organization is None:
        return None
    owner_user = None
    membership = (
        OrganizationMembership.objects.filter(
            organization=organization,
            is_active=True,
            role=OrganizationRole.OWNER,
        )
        .select_related("user", "user__profile")
        .order_by("id")
        .first()
    )
    if membership is not None:
        owner_user = membership.user
    elif getattr(organization, "owner_id", None):
        owner_org = (
            Organization.objects.filter(pk=organization.pk)
            .select_related("owner", "owner__profile")
            .first()
        )
        owner_user = owner_org.owner if owner_org else None

    if owner_user is None:
        return None
    if exclude_user_id is not None and owner_user.pk == exclude_user_id:
        return None
    return _build_contact_dict(owner_user)


def resolve_owner_contacts_map(org_ids: list[int]) -> dict[int, dict]:
    """Bulk-fetch Owner contact details keyed by organization_id in at most 2 queries."""
    unique_ids = sorted({oid for oid in org_ids if oid})
    if not unique_ids:
        return {}
    contacts_by_org: dict[int, dict] = {}
    memberships = (
        OrganizationMembership.objects.filter(
            organization_id__in=unique_ids,
            is_active=True,
            role=OrganizationRole.OWNER,
        )
        .select_related("user", "user__profile")
        .order_by("id")
    )
    for membership in memberships:
        if membership.organization_id not in contacts_by_org:
            contacts_by_org[membership.organization_id] = _build_contact_dict(membership.user)

    missing_ids = [oid for oid in unique_ids if oid not in contacts_by_org]
    if missing_ids:
        orgs = Organization.objects.filter(pk__in=missing_ids, owner__isnull=False).select_related(
            "owner", "owner__profile"
        )
        for org in orgs:
            contacts_by_org[org.pk] = _build_contact_dict(org.owner)

    return contacts_by_org


def send_feedback_support_email(
    feedback: SubscriberFeedback,
    *,
    owner_contact: dict | None = None,
    admin_url: str = "",
) -> bool:
    """
    Dispatch a best-effort notification email strictly to SAAS_SUPPORT_EMAIL with Reply-To
    pointed at the submitter when valid. Never emails the submitter.
    """
    support_email = _safe_valid_email(getattr(settings, "SAAS_SUPPORT_EMAIL", "soporte@rapidopack.es"))
    if not support_email:
        support_email = "soporte@rapidopack.es"
    from_email = getattr(settings, "DEFAULT_FROM_EMAIL", "Rápido Pack <no-reply@rapidopack.es>")
    brand = _clean_single_line(getattr(settings, "SAAS_BRAND_NAME", "Rápido Pack"), max_len=60) or "Rápido Pack"

    org_label = _clean_single_line(
        feedback.organization.name if feedback.organization else (feedback.submitter_email or "Workspace"),
        max_len=80,
    )
    category_label = _clean_single_line(feedback.get_category_display(), max_len=40)
    subject = f"[{brand} Feedback][{category_label}] {org_label}"

    submitter_name = _clean_single_line(
        (feedback.user.get_full_name() or feedback.user.username) if feedback.user else "Unknown",
        max_len=120,
    )
    submitter_wa = build_whatsapp_url(feedback.submitter_phone)

    lines = [
        f"Feedback #{feedback.pk}",
        f"Category: {category_label} ({feedback.category})",
        f"Organization: {org_label}",
        f"Plan: {feedback.plan_code or '-'}",
        f"User: {submitter_name} (role: {feedback.user_role or '-'})",
        f"Email: {feedback.submitter_email or '-'}",
        f"Phone: {feedback.submitter_phone or '-'}",
    ]
    if submitter_wa:
        lines.append(f"WhatsApp: {submitter_wa}")

    if owner_contact:
        lines.extend(
            [
                "",
                "Workspace Owner Fallback:",
                f"  Name: {owner_contact.get('name') or '-'}",
                f"  Email: {owner_contact.get('email') or '-'}",
                f"  Phone: {owner_contact.get('phone') or '-'}",
            ]
        )
        if owner_contact.get("whatsapp_url"):
            lines.append(f"  WhatsApp: {owner_contact['whatsapp_url']}")

    lines.extend(
        [
            "",
            "Message:",
            feedback.message,
            "",
            "Diagnostic Context:",
            f"  Page URL: {feedback.page_url or '-'}",
            f"  Viewport: {feedback.viewport or '-'}",
            f"  Build Commit: {feedback.build_commit or '-'}",
            f"  User-Agent: {feedback.user_agent or '-'}",
            "",
            f"Triage in Platform Admin: {admin_url or '/platform-admin/feedback/'}",
        ]
    )

    reply_to = [feedback.submitter_email] if _safe_valid_email(feedback.submitter_email) else None
    email = EmailMessage(
        subject=subject,
        body="\n".join(lines),
        from_email=from_email,
        to=[support_email],
        reply_to=reply_to,
    )
    email.send(fail_silently=False)
    return True


def submit_subscriber_feedback(
    *,
    request,
    category: str,
    message: str,
    page_url: str = "",
    viewport: str = "",
) -> SubscriberFeedback:
    """
    Validate and persist subscriber feedback with server-resolved diagnostic context,
    then attempt best-effort dispatch to SAAS_SUPPORT_EMAIL.
    """
    cleaned_category, cleaned_message = validate_feedback_input(category, message)

    user = request.user
    org, membership, snapshot = _resolve_request_org_and_entitlements(request)
    plan_code = str((snapshot or {}).get("plan_code") or "")[:60]

    if user.is_superuser:
        user_role = "superadmin"
    elif membership is not None:
        user_role = str(membership.role or "")[:32]
    elif is_manager(user, organization=org):
        user_role = "manager"
    else:
        user_role = "member"

    submitter_email = _safe_valid_email(getattr(user, "email", ""))
    submitter_phone = _safe_user_phone(user)
    clean_url = sanitize_page_url(page_url, request.META.get("HTTP_REFERER"))
    clean_viewport = sanitize_viewport(viewport)
    user_agent = _clean_single_line(request.META.get("HTTP_USER_AGENT", ""), max_len=300)
    build_commit = _clean_single_line(get_build_info().get("commit_short", ""), max_len=40)

    feedback = SubscriberFeedback.objects.create(
        organization=org,
        user=user,
        category=cleaned_category,
        message=cleaned_message,
        page_url=clean_url,
        plan_code=plan_code,
        user_role=user_role,
        viewport=clean_viewport,
        user_agent=user_agent,
        build_commit=build_commit,
        submitter_email=submitter_email,
        submitter_phone=submitter_phone,
        email_sent=False,
    )

    owner_contact = resolve_owner_contact(org, exclude_user_id=user.pk) if org is not None else None
    try:
        admin_url = request.build_absolute_uri(reverse("inventory:platform_admin_feedback_list"))
    except Exception:
        admin_url = "/platform-admin/feedback/"

    try:
        if send_feedback_support_email(feedback, owner_contact=owner_contact, admin_url=admin_url):
            feedback.email_sent = True
            feedback.save(update_fields=["email_sent"])
    except Exception:
        logger.exception("Failed to send subscriber feedback notification email for #%s", feedback.pk)

    return feedback
