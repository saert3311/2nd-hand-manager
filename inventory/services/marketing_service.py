import re

from django.conf import settings
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.utils.translation import gettext as _

from ..models import META_PIXEL_CONFIG_CACHE_KEY, PlatformAnalyticsSettings

META_PIXEL_ID_RE = re.compile(r"^[0-9]{5,25}$")
META_PIXEL_CACHE_TTL_SECONDS = 300


def sanitize_meta_pixel_id(raw_value: str | None) -> str:
    """Return stripped Meta Pixel Tag ID strictly matching 5-25 ASCII digits, else ''."""
    cleaned = str(raw_value or "").strip()
    return cleaned if META_PIXEL_ID_RE.fullmatch(cleaned) else ""


def invalidate_meta_pixel_cache() -> None:
    """Clear the cached DB snapshot of PlatformAnalyticsSettings."""
    cache.delete(META_PIXEL_CONFIG_CACHE_KEY)


def _get_cached_db_pixel_snapshot() -> dict:
    """Fetch singleton Meta Pixel DB overrides using short-lived cache."""
    cached = cache.get(META_PIXEL_CONFIG_CACHE_KEY)
    if isinstance(cached, dict):
        return cached
    row = PlatformAnalyticsSettings.objects.filter(singleton_key="default").first()
    snapshot = {
        "db_pixel_id": sanitize_meta_pixel_id(row.meta_pixel_id) if row else "",
        "db_enabled_override": row.meta_pixel_enabled_override if row else None,
        "updated_at": row.updated_at if row else None,
    }
    cache.set(META_PIXEL_CONFIG_CACHE_KEY, snapshot, META_PIXEL_CACHE_TTL_SECONDS)
    return snapshot


def resolve_meta_pixel_config() -> dict:
    """
    Resolve effective SaaS Meta Pixel configuration combining cached DB overrides
    with live .env defaults. Always returns inactive on APP_MODE=storefront with zero DB queries.
    """
    is_saas_mode = bool(getattr(settings, "IS_SAAS_MODE", False))
    if not is_saas_mode:
        return {
            "enabled": False,
            "active": False,
            "pixel_id": "",
            "configured_pixel_id": "",
            "source": "storefront_disabled",
            "db_pixel_id": "",
            "db_enabled_override": None,
            "env_pixel_id": "",
            "env_enabled": False,
            "updated_at": None,
        }

    env_enabled = bool(getattr(settings, "META_PIXEL_ENABLED", True))
    env_pixel_id = sanitize_meta_pixel_id(getattr(settings, "META_PIXEL_ID", ""))
    db_snapshot = _get_cached_db_pixel_snapshot()

    db_pixel_id = db_snapshot["db_pixel_id"]
    db_enabled_override = db_snapshot["db_enabled_override"]

    effective_pixel_id = db_pixel_id or env_pixel_id
    effective_enabled = db_enabled_override if db_enabled_override is not None else env_enabled
    is_active = bool(effective_enabled and effective_pixel_id)

    has_db_override = bool(db_pixel_id) or (db_enabled_override is not None)
    if has_db_override:
        source = "platform_admin"
    elif effective_pixel_id:
        source = "env"
    else:
        source = "unconfigured"

    return {
        "enabled": effective_enabled,
        "active": is_active,
        "pixel_id": effective_pixel_id if effective_enabled else "",
        "configured_pixel_id": effective_pixel_id,
        "source": source,
        "db_pixel_id": db_pixel_id,
        "db_enabled_override": db_enabled_override,
        "env_pixel_id": env_pixel_id,
        "env_enabled": env_enabled,
        "updated_at": db_snapshot.get("updated_at"),
    }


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


def reset_meta_pixel_settings_to_env(*, user=None) -> PlatformAnalyticsSettings:
    """Clear DB overrides so Meta Pixel falls back strictly to .env configuration."""
    settings_obj = PlatformAnalyticsSettings.get_solo()
    settings_obj.meta_pixel_enabled_override = None
    settings_obj.meta_pixel_id = ""
    if user is not None and getattr(user, "is_authenticated", False):
        settings_obj.updated_by = user
    settings_obj.save()
    return settings_obj
