from django.conf import settings
from django.core.checks import Tags, Warning, register


@register(Tags.security)
def check_turnstile_configuration(app_configs, **kwargs):
    """Warn if TURNSTILE_ENABLED is requested in env without both Turnstile keys populated."""
    env_requested = bool(getattr(settings, "TURNSTILE_ENV_REQUESTED", False))
    site_key = bool((getattr(settings, "TURNSTILE_SITE_KEY", "") or "").strip())
    secret_key = bool((getattr(settings, "TURNSTILE_SECRET_KEY", "") or "").strip())

    if env_requested and not (site_key and secret_key):
        return [
            Warning(
                "TURNSTILE_ENABLED is set to True, but TURNSTILE_SITE_KEY or TURNSTILE_SECRET_KEY is empty. "
                "Turnstile bot protection is inactive until both keys are set.",
                hint="Populate both TURNSTILE_SITE_KEY and TURNSTILE_SECRET_KEY in .env or disable TURNSTILE_ENABLED.",
                id="inventory.W001",
            )
        ]
    return []
