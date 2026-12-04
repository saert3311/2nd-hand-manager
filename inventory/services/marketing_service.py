import re

from django.conf import settings
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.utils.translation import gettext as _

from ..models import META_PIXEL_CONFIG_CACHE_KEY, PlatformAnalyticsSettings

META_PIXEL_ID_RE = re.compile(r"^[0-9]{5,25}$")
GTM_CONTAINER_ID_RE = re.compile(r"^GTM-[A-Z0-9]{4,20}$")
META_PIXEL_CACHE_TTL_SECONDS = 300


def sanitize_meta_pixel_id(raw_value: str | None) -> str:
    """Return stripped Meta Pixel Tag ID strictly matching 5-25 ASCII digits, else ''."""
    cleaned = str(raw_value or "").strip()
    return cleaned if META_PIXEL_ID_RE.fullmatch(cleaned) else ""


def sanitize_gtm_container_id(raw_value: str | None) -> str:
    """Return stripped uppercase GTM Container ID matching GTM-[A-Z0-9]{4,20}, else ''."""
    cleaned = str(raw_value or "").strip().upper()
    return cleaned if GTM_CONTAINER_ID_RE.fullmatch(cleaned) else ""


def _get_cached_db_pixel_snapshot() -> dict:
    """Fetch singleton analytics DB overrides (Meta Pixel + GTM) using short-lived cache."""
    cached = cache.get(META_PIXEL_CONFIG_CACHE_KEY)
    if isinstance(cached, dict) and "db_gtm_container_id" in cached:
        return cached
    row = PlatformAnalyticsSettings.objects.filter(singleton_key="default").first()
    snapshot = {
        "db_pixel_id": sanitize_meta_pixel_id(row.meta_pixel_id) if row else "",
        "db_enabled_override": row.meta_pixel_enabled_override if row else None,
        "db_gtm_container_id": sanitize_gtm_container_id(row.gtm_container_id) if row else "",
        "db_gtm_enabled_override": row.gtm_enabled_override if row else None,
        "updated_at": row.updated_at if row else None,
    }
    cache.set(META_PIXEL_CONFIG_CACHE_KEY, snapshot, META_PIXEL_CACHE_TTL_SECONDS)
    return snapshot


def _resolve_tracking_channel(
    *,
    id_key: str,
    env_enabled_setting: str,
    env_id_setting: str,
    sanitizer,
    db_id_key: str,
    db_enabled_key: str,
) -> dict:
    """Resolve one SaaS analytics channel combining cached DB overrides with .env defaults."""
    configured_key = f"configured_{id_key}"
    db_out_key = f"db_{id_key}"
    env_out_key = f"env_{id_key}"

    if not bool(getattr(settings, "IS_SAAS_MODE", False)):
        return {
            "enabled": False,
            "active": False,
            id_key: "",
            configured_key: "",
            "source": "storefront_disabled",
            db_out_key: "",
            "db_enabled_override": None,
            env_out_key: "",
            "env_enabled": False,
            "updated_at": None,
        }

    env_enabled = bool(getattr(settings, env_enabled_setting, True))
    env_id = sanitizer(getattr(settings, env_id_setting, ""))
    db_snapshot = _get_cached_db_pixel_snapshot()

    db_id = db_snapshot.get(db_id_key, "")
    db_enabled_override = db_snapshot.get(db_enabled_key)

    effective_id = db_id or env_id
    effective_enabled = db_enabled_override if db_enabled_override is not None else env_enabled
    is_active = bool(effective_enabled and effective_id)

    has_db_override = bool(db_id) or (db_enabled_override is not None)
    if has_db_override:
        source = "platform_admin"
    elif effective_id:
        source = "env"
    else:
        source = "unconfigured"

    return {
        "enabled": effective_enabled,
        "active": is_active,
        id_key: effective_id if effective_enabled else "",
        configured_key: effective_id,
        "source": source,
        db_out_key: db_id,
        "db_enabled_override": db_enabled_override,
        env_out_key: env_id,
        "env_enabled": env_enabled,
        "updated_at": db_snapshot.get("updated_at"),
    }


def resolve_meta_pixel_config() -> dict:
    """
    Resolve effective SaaS Meta Pixel configuration combining cached DB overrides
    with live .env defaults. Always returns inactive on APP_MODE=storefront with zero DB queries.
    """
    return _resolve_tracking_channel(
        id_key="pixel_id",
        env_enabled_setting="META_PIXEL_ENABLED",
        env_id_setting="META_PIXEL_ID",
        sanitizer=sanitize_meta_pixel_id,
        db_id_key="db_pixel_id",
        db_enabled_key="db_enabled_override",
    )


def resolve_gtm_config() -> dict:
    """
    Resolve effective SaaS Google Tag Manager configuration combining cached DB overrides
    with live .env defaults. Always returns inactive on APP_MODE=storefront with zero DB queries.
    """
    return _resolve_tracking_channel(
        id_key="container_id",
        env_enabled_setting="SAAS_GTM_ENABLED",
        env_id_setting="SAAS_GTM_CONTAINER_ID",
        sanitizer=sanitize_gtm_container_id,
        db_id_key="db_gtm_container_id",
        db_enabled_key="db_gtm_enabled_override",
    )


def _save_analytics_override(*, user=None, **field_updates) -> PlatformAnalyticsSettings:
    """Persist one or more singleton analytics override fields with optional actor tracking."""
    settings_obj = PlatformAnalyticsSettings.get_solo()
    for field_name, value in field_updates.items():
        setattr(settings_obj, field_name, value)
    if user is not None and getattr(user, "is_authenticated", False):
        settings_obj.updated_by = user
    settings_obj.save()
    return settings_obj


def update_meta_pixel_settings(
    *,
    enabled: bool,
    raw_pixel_id: str | None,
    user=None,
) -> PlatformAnalyticsSettings:
    """Validate and persist Meta Pixel enable toggle and optional numeric Tag ID override."""
    cleaned_input = str(raw_pixel_id or "").strip()
    if cleaned_input and not sanitize_meta_pixel_id(cleaned_input):
        raise ValidationError(
            _("Meta Pixel Tag ID must contain only 5 to 25 numeric digits (no spaces or scripts).")
        )
    return _save_analytics_override(
        user=user,
        meta_pixel_enabled_override=bool(enabled),
        meta_pixel_id=cleaned_input,
    )


def update_gtm_settings(
    *,
    enabled: bool,
    raw_container_id: str | None,
    user=None,
) -> PlatformAnalyticsSettings:
    """Validate and persist Google Tag Manager enable toggle and optional Container ID override."""
    raw_cleaned = str(raw_container_id or "").strip().upper()
    sanitized = sanitize_gtm_container_id(raw_cleaned)
    if raw_cleaned and not sanitized:
        raise ValidationError(
            _("Google Tag Manager Container ID must start with 'GTM-' followed by 4 to 20 letters or numbers.")
        )
    return _save_analytics_override(
        user=user,
        gtm_enabled_override=bool(enabled),
        gtm_container_id=sanitized,
    )


def reset_meta_pixel_settings_to_env(*, user=None) -> PlatformAnalyticsSettings:
    """Clear Meta Pixel DB overrides so Meta Pixel falls back strictly to .env configuration."""
    return _save_analytics_override(user=user, meta_pixel_enabled_override=None, meta_pixel_id="")


def reset_gtm_settings_to_env(*, user=None) -> PlatformAnalyticsSettings:
    """Clear GTM DB overrides so Google Tag Manager falls back strictly to .env configuration."""
    return _save_analytics_override(user=user, gtm_enabled_override=None, gtm_container_id="")
