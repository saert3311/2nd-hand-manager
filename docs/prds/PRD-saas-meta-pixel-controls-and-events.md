# PRD: SaaS Meta Pixel Admin Controls & Landing Conversion Events (Phase 60N)

## 1. Objective & Capability Map

### Problem Statement
Phase 60E introduced basic environment-only Meta Pixel tracking (`META_PIXEL_ID` in `.env` / `config/settings.py`) firing `PageView` and one-shot `CompleteRegistration`. Currently, operators cannot enter or update the Meta Pixel Tag ID or pause/enable tracking without editing `.env` and restarting the production container, and the public SaaS landing page (`inventory/templates/saas/landing.html`) lacks standard mid-funnel conversion events (`ViewContent`, `Lead`) needed to optimize Meta Ads campaigns cleanly.

### Scope & Capability Map
| Module ID | Responsibility | Depends on |
|---|---|---|
| `meta-pixel-config` | DB singleton (`PlatformAnalyticsSettings`) + `.env` fallback (`META_PIXEL_ENABLED`, `META_PIXEL_ID`), numeric validation, cache invalidation, Platform Control Plane UI form/badge, Django Admin, and `saas_context()` exposure | — |
| `meta-pixel-landing-events` | Guarded `_meta_pixel.html` + SaaS landing funnel JS instrumentation (`PageView`, deduplicated `ViewContent`, deduplicated `Lead`, and one-shot `CompleteRegistration`) with zero PII and zero `storefront/` leakage | `meta-pixel-config` |

**Build Order:** `meta-pixel-config` → `meta-pixel-landing-events`

### Users & Core Goals
- **Platform Superadmin (`is_platform_admin`):** Can paste/update a numeric Meta Pixel Tag ID (`5–25` digits) and toggle Meta Pixel tracking **Enabled / Disabled** live inside `/platform-admin/` (or Django Admin) without server restarts, falling back to `.env` values when unconfigured.
- **Anonymous SaaS Landing Visitor (`APP_MODE=saas`):** Receives accurate, non-noisy Meta Pixel events (`PageView`, `ViewContent` on pricing/demo engagement, `Lead` on CTA/signup engagement, `CompleteRegistration` once on account creation) when enabled, with zero scripts rendered on `APP_MODE=storefront` or when disabled.

---

## 2. Tech Stack & Architectural Decisions

- **Framework / Language:** Python 3.13, Django 5.x, Tailwind CSS (SaaS & Platform Admin UI), vanilla ES6 JS (zero external tracking libraries beyond standard Meta `fbevents.js`).
- **Configuration Resolution Precedence (`resolve_meta_pixel_config()`):**
  1. If `IS_SAAS_MODE` is `False` (`APP_MODE=storefront`), immediately return `{"enabled": False, "pixel_id": "", "source": "storefront_disabled"}` with zero DB queries.
  2. Read cached singleton `PlatformAnalyticsSettings` (`singleton_key="default"`, Django cache key `"saas:meta_pixel_config:v1"` invalidated automatically on save/delete).
  3. **Pixel ID:** Use DB `meta_pixel_id` if non-empty and strictly matching `^[0-9]{5,25}$`; otherwise fall back to sanitized `settings.META_PIXEL_ID`.
  4. **Enabled Flag:** Use DB `meta_pixel_enabled_override` (`True`/`False`) when explicitly set (`is not None`); otherwise inherit `settings.META_PIXEL_ENABLED` (default `True` when `META_PIXEL_ID` is set in env, ensuring full backwards compatibility with Phase 60E and `.env` toggleability via `META_PIXEL_ENABLED=False`).
  5. Both `enabled` AND a valid numeric `pixel_id` must be truthy for `_meta_pixel.html` to emit any `<script>` or `<noscript>` tag.
- **Cookie Consent Decision:** Fires directly whenever `IS_SAAS_MODE`, `META_PIXEL_ENABLED`, and `META_PIXEL_ID` are active (matching current Phase 60E & `/privacy/` behavior; cookie banner out of scope).
- **Landing Event Mapping (`APP_MODE=saas` only, guarded by `typeof fbq === 'function'`):**
  - `PageView`: Fires automatically on `landing.html`, `register.html`, and `verify_email_pending.html` (plus `<noscript>` pixel).
  - `ViewContent`: Fires **once per page load** when a landing visitor engages with the interactive **Before → After AI** demo tab (`#tabMockupAi`), switches a **Volume Tier** tab (`#volumeModeTabs`), or scrolls `#precios` (`Plans`) into viewport (`IntersectionObserver`, threshold `0.25`). Payload includes non-PII metadata: `{ content_name: "saas_landing_value", content_category: trigger }`.
  - `Lead`: Fires **once per landing page view** on highest-intent signup action: clicking any signup CTA (`#ctaStartFree`, header `Start Free` button, `#registro` card CTAs tagged `data-meta-cta`) OR interacting for the first time with `#landingRegisterForm` (focusing an input inside the form), plus an explicit form-submit dispatch only if not already fired on the page view. Payload includes non-PII metadata: `{ content_name: sourceLabel }` (never email, name, or password).
  - `CompleteRegistration`: Existing one-shot server-side session flag (`request.session.pop("fire_meta_complete_registration", False)`) emitted once on `/verify-email/pending/` immediately after successful signup, with non-PII metadata (`{ status: true }` / plan tier context if available).

---

## 3. Commands (Windows PowerShell `.venv`)

```powershell
# Style & Lint
C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\ruff.exe check .

# Django System & Migration Checks
C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\python.exe manage.py check
C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run

# Localization
C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\python.exe manage.py compile_locales

# Automated Test Suite (sequential required on Windows Python 3.13)
C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\python.exe manage.py test tests.test_meta_pixel
C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\python.exe manage.py test

# Dev Server for Live Browser Audit
$env:APP_MODE='saas'; $env:TURNSTILE_ENABLED='False'; $env:DEBUG='True'; C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000 --noreload
```

---

## 4. Project Structure

```text
.env.example                                              # Document META_PIXEL_ENABLED=True alongside META_PIXEL_ID=
config/settings.py                                        # Parse META_PIXEL_ENABLED (bool) and numeric META_PIXEL_ID
inventory/models.py                                       # PlatformAnalyticsSettings singleton model + numeric validator
inventory/migrations/0039_platformanalyticssettings.py    # Schema migration for singleton config
inventory/services/marketing_service.py                   # resolve_meta_pixel_config(), update/reset helpers, cache invalidation
inventory/context_processors.py                           # Inject META_PIXEL_ID and META_PIXEL_ENABLED into saas_context()
inventory/views_platform_admin.py                         # Platform Control Plane Meta Pixel POST endpoint + status context
inventory/urls.py                                         # Mount POST /platform-admin/marketing/meta-pixel/
inventory/admin.py                                        # Register PlatformAnalyticsSettings on manager_admin_site
inventory/templates/platform_admin/dashboard.html         # Top status badge + compact Meta Pixel settings card (ID + Enable toggle + Reset to .env)
inventory/templates/saas/_meta_pixel.html                 # Guard on IS_SAAS_MODE and META_PIXEL_ENABLED and META_PIXEL_ID
inventory/templates/saas/landing.html                     # Tag CTA data attributes + safe deduplicated ViewContent & Lead JS triggers
locale/es/LC_MESSAGES/django.po / django.mo               # Bilingual UI strings for Platform Control Plane card & feedback messages
tests/test_meta_pixel.py                                  # Unit, view permission, XSS/regex validation, caching, and template event tests
tests/test_saas_auth.py                                   # Confirm existing Meta Pixel tests stay aligned with META_PIXEL_ENABLED
```

---

## 5. Code Style & Contract Example

All DB-backed configuration resolution uses explicit numeric validation and single-source resolution in `inventory/services/marketing_service.py`:

```python
META_PIXEL_ID_RE = re.compile(r"^[0-9]{5,25}$")


def sanitize_meta_pixel_id(raw_value: str | None) -> str:
    """Return stripped Meta Pixel ID only if strictly numeric (5-25 digits); else empty string."""
    cleaned = str(raw_value or "").strip()
    return cleaned if META_PIXEL_ID_RE.fullmatch(cleaned) else ""
```

- All Platform Admin endpoints are protected by `@platform_admin_required` and `@require_POST`.
- Numeric Tag ID validation rejects non-numeric/script payloads both in `PlatformAnalyticsSettingsForm` / view POST handler (returning accessible validation errors) and at output time in `resolve_meta_pixel_config()`.
- All user-visible UI labels use `_("...")` / `{% trans %}` and meet OPPO A74 (`320×711` & `360×800`) layout standards with `min-h-[44px]`/`min-h-[48px]` touch targets.

---

## 6. Testing Strategy

1. **Unit & Service Tests (`tests/test_meta_pixel.py`):**
   - Env fallback defaults (`META_PIXEL_ENABLED=True` default when unset; `False` disables output even with valid `META_PIXEL_ID`).
   - DB overrides (`PlatformAnalyticsSettings`): DB ID overrides `.env` ID; DB `meta_pixel_enabled_override=False` disables pixel immediately; clearing/resetting restores `.env` fallback; cache invalidates cleanly upon save.
   - Numeric sanitization blocks XSS/script injection (`"123';alert(1)//"`, `"abc"`, too short `"123"`).
   - `APP_MODE=storefront` (`IS_SAAS_MODE=False`) strictly suppresses `META_PIXEL_ENABLED` and `META_PIXEL_ID` regardless of DB or `.env` values.
2. **Permissions & Platform Admin UI Tests (`tests/test_meta_pixel.py`):**
   - Anonymous, Tenant Owner, Manager, and Assistant accounts receive redirect/`403` on `/platform-admin/marketing/meta-pixel/`.
   - Superadmin/Platform Admin can save numeric Tag ID, toggle enable/disable, or reset to `.env` defaults, receiving clear validation feedback on invalid IDs without corrupting saved state.
3. **Template & Landing Funnel Event Tests (`tests/test_meta_pixel.py`, `tests/test_saas_auth.py`):**
   - SaaS landing (`/`), `/register/`, and `/verify-email/pending/` emit `fbq('init', ...)`, `PageView`, and expected `ViewContent` / `Lead` hooks when enabled, omit all Meta Pixel script/noscript blocks when disabled, and keep PII strictly excluded from `fbq('track', ...)` calls.
4. **Live Viewport Critique (Tier 2 Browser Audit):**
   - Inspect `/platform-admin/` (Superadmin card & status badge) and SaaS `/` (`landing.html` console events/`fbq` call verification, zero JS errors, zero horizontal overflow) across Desktop `1440×900`, `390×844`, `360×800`, and `320×711`.

---

## 7. Boundaries

- **Always do:** Validate numeric Pixel ID strictly (`5–25` digits) on write and read; guard all Meta Pixel rendering behind `IS_SAAS_MODE and META_PIXEL_ENABLED and META_PIXEL_ID`; compile translations (`compile_locales`) and pass all 5 CLI quality gates + Tier 2 audit.
- **Ask first:** Never commit `.env` secrets or live production tracking IDs; ask before merging into `master`.
- **Never do:** Never send PII (emails, full names, phone numbers) in `fbq(...)` calls; never load Meta Pixel on `storefront/` public routes or inside authenticated tenant workspaces (`/dashboard/`, `/intake/`, `/products/`); never duplicate logic outside `inventory/services/marketing_service.py`.

---

## 8. Success Criteria & Open Questions

### Success Criteria
- [ ] Operator can paste/update a numeric Meta Pixel Tag ID and toggle tracking **Enabled / Disabled** live in `/platform-admin/` (or Django Admin) and via `.env` (`META_PIXEL_ENABLED`, `META_PIXEL_ID`) fallback.
- [ ] Disabling Meta Pixel stops emitting all `<script>` / `<noscript>` Meta Pixel markup immediately across landing, register, and verification routes without restarting the server.
- [ ] SaaS landing emits clean, deduplicated `PageView`, `ViewContent` (pricing/demo engagement), and `Lead` (CTA click / signup form start) events, plus one-shot `CompleteRegistration` on account creation, with zero PII and zero `storefront/` leakage.
- [ ] All 5 CLI gates (`ruff`, `check`, `compile_locales`, `makemigrations --check --dry-run`, full `manage.py test`) and Tier 2 browser viewport audit pass with zero errors and zero horizontal overflow down to `320×711`.

### Open Questions
- None (storage strategy, funnel event set, consent behavior, and branch target confirmed prior to spec).
