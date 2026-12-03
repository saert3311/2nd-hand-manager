import re

from django.conf import settings
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.utils.translation import gettext as _

from ..models import META_PIXEL_CONFIG_CACHE_KEY, PlatformAnalyticsSettings

META_PIXEL_ID_RE = re.compile(r"^[0-9]{5,25}$")
GA4_MEASUREMENT_ID_RE = re.compile(r"^G-[A-Z0-9]{6,20}$")
META_PIXEL_CACHE_TTL_SECONDS = 300


def sanitize_meta_pixel_id(raw_value: str | None) -> str:
    """Return stripped Meta Pixel Tag ID strictly matching 5-25 ASCII digits, else ''."""
    cleaned = str(raw_value or "").strip()
    return cleaned if META_PIXEL_ID_RE.fullmatch(cleaned) else ""


def sanitize_ga4_measurement_id(raw_value: str | None) -> str:
    """Return stripped uppercase GA4 Measurement ID matching G-[A-Z0-9]{6,20}, else ''."""
    cleaned = str(raw_value or "").strip().upper()
    return cleaned if GA4_MEASUREMENT_ID_RE.fullmatch(cleaned) else ""


def _get_cached_db_pixel_snapshot() -> dict:
    """Fetch singleton analytics DB overrides (Meta Pixel + GA4) using short-lived cache."""
    cached = cache.get(META_PIXEL_CONFIG_CACHE_KEY)
    if isinstance(cached, dict) and "db_ga4_measurement_id" in cached:
        return cached
    row = PlatformAnalyticsSettings.objects.filter(singleton_key="default").first()
    snapshot = {
        "db_pixel_id": sanitize_meta_pixel_id(row.meta_pixel_id) if row else "",
        "db_enabled_override": row.meta_pixel_enabled_override if row else None,
        "db_ga4_measurement_id": sanitize_ga4_measurement_id(row.ga4_measurement_id) if row else "",
        "db_ga4_enabled_override": row.ga4_enabled_override if row else None,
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


def resolve_ga4_config() -> dict:
    """
    Resolve effective SaaS Google Analytics 4 configuration combining cached DB overrides
    with live .env defaults. Always returns inactive on APP_MODE=storefront with zero DB queries.
    """
    return _resolve_tracking_channel(
        id_key="measurement_id",
        env_enabled_setting="GA4_ENABLED",
        env_id_setting="GA4_MEASUREMENT_ID",
        sanitizer=sanitize_ga4_measurement_id,
        db_id_key="db_ga4_measurement_id",
        db_enabled_key="db_ga4_enabled_override",
    )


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

    settings_obj = PlatformAnalyticsSettings.get_solo()
    settings_obj.meta_pixel_enabled_override = bool(enabled)
    settings_obj.meta_pixel_id = cleaned_input
    if user is not None and getattr(user, "is_authenticated", False):
        settings_obj.updated_by = user
    settings_obj.save()
    return settings_obj


def update_ga4_settings(
    *,
    enabled: bool,
    raw_measurement_id: str | None,
    user=None,
) -> PlatformAnalyticsSettings:
    """Validate and persist Google Analytics 4 enable toggle and optional Measurement ID override."""
    raw_cleaned = str(raw_measurement_id or "").strip().upper()
    sanitized = sanitize_ga4_measurement_id(raw_cleaned)
    if raw_cleaned and not sanitized:
        raise ValidationError(
            _("Google Analytics Measurement ID must start with 'G-' followed by 6 to 20 letters or numbers.")
        )

    settings_obj = PlatformAnalyticsSettings.get_solo()
    settings_obj.ga4_enabled_override = bool(enabled)
    settings_obj.ga4_measurement_id = sanitized
    if user is not None and getattr(user, "is_authenticated", False):
        settings_obj.updated_by = user
    settings_obj.save()
    return settings_obj


def reset_meta_pixel_settings_to_env(*, user=None) -> PlatformAnalyticsSettings:
    """Clear Meta Pixel DB overrides so Meta Pixel falls back strictly to .env configuration."""
    settings_obj = PlatformAnalyticsSettings.get_solo()
    settings_obj.meta_pixel_enabled_override = None
    settings_obj.meta_pixel_id = ""
    if user is not None and getattr(user, "is_authenticated", False):
        settings_obj.updated_by = user
    settings_obj.save()
    return settings_obj


def reset_ga4_settings_to_env(*, user=None) -> PlatformAnalyticsSettings:
    """Clear GA4 DB overrides so Google Analytics falls back strictly to .env configuration."""
    settings_obj = PlatformAnalyticsSettings.get_solo()
    settings_obj.ga4_enabled_override = None
    settings_obj.ga4_measurement_id = ""
    if user is not None and getattr(user, "is_authenticated", False):
        settings_obj.updated_by = user
    settings_obj.save()
    return settings_obj
