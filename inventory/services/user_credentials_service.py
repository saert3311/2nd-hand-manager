import logging
import secrets

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.validators import EmailValidator
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils.translation import gettext as _

from inventory.models import UserProfile, get_or_create_user_profile

logger = logging.getLogger(__name__)
User = get_user_model()
_EMAIL_VALIDATOR = EmailValidator()


class CredentialUpdateError(Exception):
    """Raised when a superadmin manual credential override fails validation or authorization."""


def _require_superadmin(acting_user) -> None:
    if not (
        acting_user
        and getattr(acting_user, "is_active", False)
        and getattr(acting_user, "is_superuser", False)
    ):
        raise CredentialUpdateError(_("Superadmin privileges are required for this action."))


def admin_update_user_email(target_user, new_email: str, *, acting_user) -> str:
    """
    Immediately override a user's email address on behalf of a superadmin, keeping
    `username` synchronized when it matched the previous email and clearing any pending
    self-service verification state.
    """
    _require_superadmin(acting_user)

    normalized = (new_email or "").strip().lower()
    if not normalized:
        raise CredentialUpdateError(_("Please enter a valid email address."))
    if len(normalized) > 150:
        raise CredentialUpdateError(_("Email address must be 150 characters or fewer."))
    try:
        _EMAIL_VALIDATOR(normalized)
    except ValidationError as exc:
        raise CredentialUpdateError(exc.messages[0]) from exc

    current_email = (target_user.email or "").strip().lower()
    if current_email and normalized == current_email:
        raise CredentialUpdateError(_("The new email address is identical to the current one."))

    try:
        with transaction.atomic():
            locked_user = User.objects.select_for_update().get(pk=target_user.pk)
            if (
                User.objects.filter(Q(email__iexact=normalized) | Q(username__iexact=normalized))
                .exclude(pk=locked_user.pk)
                .exists()
            ):
                raise CredentialUpdateError(_("Another account is already using that email address."))

            old_email = (locked_user.email or "").strip()
            locked_user.email = normalized
            update_fields = ["email"]
            if old_email and (locked_user.username or "").strip().lower() == old_email.lower():
                locked_user.username = normalized
                update_fields.append("username")
            locked_user.save(update_fields=update_fields)

            profile = get_or_create_user_profile(locked_user)
            if profile.pending_email or profile.pending_email_requested_at is not None:
                profile.pending_email = ""
                profile.pending_email_requested_at = None
                profile.save(update_fields=["pending_email", "pending_email_requested_at", "updated_at"])
    except IntegrityError as exc:
        raise CredentialUpdateError(_("Another account is already using that email address.")) from exc

    target_user.email = locked_user.email
    target_user.username = locked_user.username
    logger.info(
        "Superadmin user_id=%s updated email for user_id=%s (%s -> %s)",
        acting_user.pk,
        locked_user.pk,
        old_email,
        normalized,
    )
    return normalized


def admin_set_user_password(
    target_user,
    raw_password: str | None = None,
    *,
    acting_user,
    generate_random: bool = False,
) -> str:
    """
    Set or reset a user's password on behalf of a superadmin, invalidating all active
    sessions for that user automatically via Django's session auth hash rotation.
    """
    _require_superadmin(acting_user)

    if generate_random:
        password = secrets.token_urlsafe(12)
    else:
        password = raw_password or ""
        if len(password) < 8:
            raise CredentialUpdateError(_("Password must contain at least 8 characters."))
        try:
            validate_password(password, user=target_user)
        except ValidationError as exc:
            raise CredentialUpdateError(" ".join(exc.messages)) from exc

    target_user.set_password(password)
    target_user.save(update_fields=["password"])
    logger.info(
        "Superadmin user_id=%s reset password for user_id=%s (generated=%s)",
        acting_user.pk,
        target_user.pk,
        bool(generate_random),
    )
    return password


def sync_admin_user_profile_after_email_save(user, *, old_email: str, old_username: str) -> None:
    """Clear stale UserProfile verification state when an email is changed directly in Django Admin."""
    new_email = (user.email or "").strip().lower()
    if new_email != (old_email or "").strip().lower():
        UserProfile.objects.filter(user=user).exclude(
            pending_email="", pending_email_requested_at__isnull=True
        ).update(pending_email="", pending_email_requested_at=None)
