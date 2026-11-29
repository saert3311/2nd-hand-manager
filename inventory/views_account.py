import hashlib
import logging

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.core.mail import send_mail
from django.core.signing import BadSignature, SignatureExpired, TimestampSigner
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from .context_processors import _resolve_request_org_and_entitlements
from .forms import AccountEmailChangeForm, AccountPasswordForm, AccountProfileForm
from .models import OrganizationRole, UserProfile, get_or_create_user_profile
from .services.plan_service import FEATURE_FLAG_META

logger = logging.getLogger(__name__)
User = get_user_model()

EMAIL_CHANGE_SALT = "saas-email-change"
EMAIL_CHANGE_MAX_AGE_SECONDS = 86400
EMAIL_CHANGE_RATE_LIMIT = 5
EMAIL_CHANGE_RATE_WINDOW = 900


def _email_hash_prefix(email: str) -> str:
    return hashlib.sha256((email or "").strip().lower().encode("utf-8")).hexdigest()[:24]


def _consume_email_change_rate_limit(user_id: int) -> bool:
    """Enforce per-user rate limit on email change verification emails; returns True if allowed."""
    key = f"account_email_change:{user_id}"
    attempts = cache.get(key, 0)
    if attempts >= EMAIL_CHANGE_RATE_LIMIT:
        return False
    cache.add(key, 0, timeout=EMAIL_CHANGE_RATE_WINDOW)
    try:
        cache.incr(key)
    except ValueError:
        cache.set(key, 1, timeout=EMAIL_CHANGE_RATE_WINDOW)
    return True


def _send_email_change_verification(request, user, new_email: str) -> None:
    """Sends a 24-hour signed email-change confirmation link to the requested new inbox."""
    signer = TimestampSigner(salt=EMAIL_CHANGE_SALT)
    token = signer.sign_object(
        {
            "uid": user.pk,
            "new_email": new_email,
            "old_hash": _email_hash_prefix(user.email),
        }
    )
    confirm_path = reverse("inventory:account_confirm_email_change", kwargs={"token": token})
    confirm_url = request.build_absolute_uri(confirm_path)
    brand_name = getattr(settings, "SAAS_BRAND_NAME", "Rápido Pack")
    subject = _("%(brand)s — Confirm your new email address") % {"brand": brand_name}
    body = _(
        "Hello %(name)s,\n\n"
        "You requested to change your %(brand)s account email to %(new_email)s.\n"
        "Click the link below within 24 hours to confirm this change:\n\n"
        "%(url)s\n\n"
        "If you did not request this change, ignore this message and your current email will stay active.\n"
    ) % {
        "name": user.first_name or user.email or user.username,
        "brand": brand_name,
        "new_email": new_email,
        "url": confirm_url,
    }
    send_mail(
        subject=str(subject),
        message=str(body),
        from_email=getattr(settings, "DEFAULT_FROM_EMAIL", "Rápido Pack <no-reply@rapidopack.es>"),
        recipient_list=[new_email],
        fail_silently=False,
    )


def _resolve_account_workspace(request):
    """Resolve current user's workspace, membership, memoized entitlements, and owner edit permission."""
    org, membership, entitlements = _resolve_request_org_and_entitlements(request)
    user = request.user
    can_edit_workspace = bool(
        org is not None
        and (
            user.is_superuser
            or (membership is not None and membership.role == OrganizationRole.OWNER)
        )
    )
    return org, membership, entitlements, can_edit_workspace


def _build_account_context(
    request,
    *,
    profile_form=None,
    password_form=None,
    email_form=None,
) -> dict:
    user = request.user
    profile = get_or_create_user_profile(user)
    org, membership, entitlements, can_edit_workspace = _resolve_account_workspace(request)
    is_saas_mode = bool(getattr(settings, "IS_SAAS_MODE", False))
    flags_map = (entitlements or {}).get("flags", {})
    feature_rows = [
        {
            "key": meta["key"],
            "label": meta["label"],
            "enabled": bool(flags_map.get(meta["key"], False)) if entitlements is not None else True,
        }
        for meta in FEATURE_FLAG_META
        if not (is_saas_mode and meta["key"] == "public_storefront")
    ]

    return {
        "profile": profile,
        "organization": org,
        "membership": membership,
        "entitlements": entitlements,
        "can_edit_workspace": can_edit_workspace,
        "feature_rows": feature_rows,
        "profile_form": profile_form
        or AccountProfileForm(
            user=user,
            profile=profile,
            organization=org,
            can_edit_workspace=can_edit_workspace,
        ),
        "password_form": password_form or AccountPasswordForm(user=user),
        "email_form": email_form or AccountEmailChangeForm(user=user),
    }


@login_required
def account_dashboard_view(request):
    """Subscriber self-service account dashboard showing plan usage, profile/phone, password & email controls."""
    return render(request, "inventory/account.html", _build_account_context(request))


@login_required
@require_POST
def account_update_profile_view(request):
    """Updates authenticated user's full name, optional phone number, and (Owner only) workspace name."""
    user = request.user
    profile = get_or_create_user_profile(user)
    org, _membership, _entitlements, can_edit_workspace = _resolve_account_workspace(request)
    form = AccountProfileForm(
        request.POST,
        user=user,
        profile=profile,
        organization=org,
        can_edit_workspace=can_edit_workspace,
    )
    if form.is_valid():
        with transaction.atomic():
            user.first_name = form.cleaned_data["full_name"]
            user.save(update_fields=["first_name"])
            profile.phone = form.cleaned_data["phone"]
            profile.save(update_fields=["phone", "updated_at"])
            if can_edit_workspace and form.cleaned_data.get("workspace_name"):
                new_ws = form.cleaned_data["workspace_name"]
                if new_ws != org.name:
                    org.name = new_ws
                    org.save(update_fields=["name"])
        messages.success(request, _("Account profile updated successfully."))
        return redirect("inventory:account_dashboard")

    return render(
        request,
        "inventory/account.html",
        _build_account_context(request, profile_form=form),
    )


@login_required
@require_POST
def account_change_password_view(request):
    """Updates the subscriber's password after current-password verification while preserving session auth."""
    form = AccountPasswordForm(request.POST, user=request.user)
    if form.is_valid():
        request.user.set_password(form.cleaned_data["new_password1"])
        request.user.save(update_fields=["password"])
        update_session_auth_hash(request, request.user)
        messages.success(request, _("Your password has been updated."))
        return redirect("inventory:account_dashboard")

    return render(
        request,
        "inventory/account.html",
        _build_account_context(request, password_form=form),
    )


@login_required
@require_POST
def account_request_email_change_view(request):
    """Verifies password, records pending_email, and emails a 24h signed confirmation link to the new inbox."""
    user = request.user
    profile = get_or_create_user_profile(user)
    form = AccountEmailChangeForm(request.POST, user=user)
    if not form.is_valid():
        return render(
            request,
            "inventory/account.html",
            _build_account_context(request, email_form=form),
        )

    if not _consume_email_change_rate_limit(user.pk):
        form.add_error(
            None,
            _("Too many email change requests. Please wait a few minutes before requesting another link."),
        )
        return render(
            request,
            "inventory/account.html",
            _build_account_context(request, email_form=form),
        )

    new_email = form.cleaned_data["new_email"]
    prev_pending = profile.pending_email
    prev_requested_at = profile.pending_email_requested_at

    profile.pending_email = new_email
    profile.pending_email_requested_at = timezone.now()
    profile.save(update_fields=["pending_email", "pending_email_requested_at", "updated_at"])

    try:
        _send_email_change_verification(request, user, new_email)
    except Exception as exc:
        logger.error("Failed sending email-change verification to %s for user_id=%s: %s", new_email, user.pk, exc)
        profile.pending_email = prev_pending
        profile.pending_email_requested_at = prev_requested_at
        profile.save(update_fields=["pending_email", "pending_email_requested_at", "updated_at"])
        form.add_error(
            None,
            _("Unable to send confirmation email right now. Your existing email remains unchanged."),
        )
        return render(
            request,
            "inventory/account.html",
            _build_account_context(request, email_form=form),
        )

    messages.success(
        request,
        _("Confirmation link sent to %(email)s. Your current email stays active until you confirm.")
        % {"email": new_email},
    )
    return redirect("inventory:account_dashboard")


@login_required
@require_POST
def account_resend_email_change_view(request):
    """Resends the verification link for a currently pending email change."""
    profile = get_or_create_user_profile(request.user)
    pending_email = (profile.pending_email or "").strip().lower()
    if not pending_email:
        messages.info(request, _("There is no pending email change to resend."))
        return redirect("inventory:account_dashboard")

    if not _consume_email_change_rate_limit(request.user.pk):
        messages.error(request, _("Too many verification email requests. Please wait a few minutes."))
        return redirect("inventory:account_dashboard")

    try:
        _send_email_change_verification(request, request.user, pending_email)
    except Exception as exc:
        logger.error("Failed resending email-change verification to %s: %s", pending_email, exc)
        messages.error(request, _("Unable to send confirmation email right now. Please try again shortly."))
        return redirect("inventory:account_dashboard")

    profile.pending_email_requested_at = timezone.now()
    profile.save(update_fields=["pending_email_requested_at", "updated_at"])
    messages.success(
        request,
        _("A new confirmation link has been sent to %(email)s.") % {"email": pending_email},
    )
    return redirect("inventory:account_dashboard")


@login_required
@require_POST
def account_cancel_email_change_view(request):
    """Cancels a pending unconfirmed email address change."""
    profile = get_or_create_user_profile(request.user)
    if profile.pending_email:
        profile.pending_email = ""
        profile.pending_email_requested_at = None
        profile.save(update_fields=["pending_email", "pending_email_requested_at", "updated_at"])
        messages.info(request, _("Pending email change cancelled."))
    return redirect("inventory:account_dashboard")


def account_confirm_email_change_view(request, token):
    """Confirms a signed email-change token sent to the new address and updates user email cleanly."""
    signer = TimestampSigner(salt=EMAIL_CHANGE_SALT)
    try:
        payload = signer.unsign_object(token, max_age=EMAIL_CHANGE_MAX_AGE_SECONDS)
    except (BadSignature, SignatureExpired, TypeError, ValueError):
        messages.error(request, _("This email confirmation link is invalid or has expired."))
        return redirect("inventory:account_dashboard" if request.user.is_authenticated else "inventory:login")

    if not isinstance(payload, dict):
        messages.error(request, _("This email confirmation link is invalid or has expired."))
        return redirect("inventory:account_dashboard" if request.user.is_authenticated else "inventory:login")

    uid = payload.get("uid")
    new_email = (payload.get("new_email") or "").strip().lower()
    old_hash = (payload.get("old_hash") or "").strip()

    if not new_email or len(new_email) > 150:
        messages.error(request, _("This email confirmation link is invalid or has expired."))
        return redirect("inventory:account_dashboard" if request.user.is_authenticated else "inventory:login")

    try:
        with transaction.atomic():
            user = User.objects.select_for_update().filter(pk=uid, is_active=True).first()
            if user is None:
                raise ValueError("missing_user")
            profile = UserProfile.objects.select_for_update().filter(user=user).first()
            if (
                profile is None
                or not profile.pending_email
                or profile.pending_email.strip().lower() != new_email
                or _email_hash_prefix(user.email) != old_hash
            ):
                raise ValueError("stale_or_mismatched")

            if User.objects.filter(Q(email__iexact=new_email) | Q(username__iexact=new_email)).exclude(
                pk=user.pk
            ).exists():
                raise ValueError("duplicate_email")

            old_email = (user.email or "").strip()
            user.email = new_email
            update_fields = ["email"]
            if old_email and (user.username or "").strip().lower() == old_email.lower() and len(new_email) <= 150:
                user.username = new_email
                update_fields.append("username")
            user.save(update_fields=update_fields)

            profile.pending_email = ""
            profile.pending_email_requested_at = None
            profile.save(update_fields=["pending_email", "pending_email_requested_at", "updated_at"])
    except IntegrityError:
        messages.error(request, _("Another account is already using that email address."))
        return redirect("inventory:account_dashboard" if request.user.is_authenticated else "inventory:login")
    except ValueError as err:
        code = str(err)
        if code == "duplicate_email":
            messages.error(request, _("Another account is already using that email address."))
        else:
            messages.error(request, _("This email confirmation link is no longer valid."))
        return redirect("inventory:account_dashboard" if request.user.is_authenticated else "inventory:login")

    if request.user.is_authenticated and request.user.pk == user.pk:
        update_session_auth_hash(request, user)
        messages.success(
            request,
            _("Your account email has been updated to %(email)s.") % {"email": new_email},
        )
        return redirect("inventory:account_dashboard")

    messages.success(
        request,
        _("Email confirmed as %(email)s! You can sign in now.") % {"email": new_email},
    )
    return redirect("inventory:login")
