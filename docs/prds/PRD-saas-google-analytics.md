# PRD: SaaS Google Analytics (GA4) Admin Controls & Landing Tracking (Phase 60Q)

## 1. Objective & Scope

### Problem Statement
Phase 60N added live Superadmin controls in `/platform-admin/` (backed by `PlatformAnalyticsSettings` + `.env` fallback) for Meta Pixel (`META_PIXEL_ENABLED`, `META_PIXEL_ID`) and non-PII SaaS acquisition tracking. Meanwhile, Google Tag Manager (`GTM-PGBXBVXJ`) is intentionally restricted to the physical storefront (`APP_MODE=storefront`) unless `SAAS_GTM_CONTAINER_ID` is set, leaving operators without a self-contained Google Analytics 4 (`gtag.js`) integration or live enable/disable toggle in the SaaS control plane. Operators need to paste or update a GA4 Measurement ID (`G-...`), toggle GA4 tracking on or off without restarting the production server, and track SaaS landing conversion behavior cleanly alongside Meta Pixel.

### Users & Core Goals
- **Platform Superadmin (`is_platform_admin`):** Can configure or update a valid GA4 Measurement ID (`G-XXXXXXXXXX`) and toggle Google Analytics 4 tracking **Enabled / Disabled** live inside `/platform-admin/` (`#ga4ConfigSection` + `#platformGa4StatusBadge`) or Django Admin without container restarts, falling back cleanly to `.env` (`GA4_ENABLED`, `GA4_MEASUREMENT_ID`) via one-click **Use .env** reset.
- **Anonymous SaaS Landing Visitor (`APP_MODE=saas`):** Loads lightweight, asynchronous `gtag.js` tracking strictly in SaaS mode when enabled and configured with a valid GA4 Measurement ID, with zero PII sent and zero scripts rendered on `APP_MODE=storefront` or inside authenticated tenant workspaces (`/dashboard/`, `/intake/`, `/products/`).

---

## 2. Tech Stack & Architectural Decisions

- **Framework / Language:** Python 3.13, Django 5.x, Tailwind CSS (Platform Control Plane UI), standard Google Analytics 4 `gtag.js` (`https://www.googletagmanager.com/gtag/js?id=...`).
- **Schema & Persistence (`inventory/models.py`, Migration `0041`):**
  - Extend the existing `PlatformAnalyticsSettings` singleton model (`singleton_key="default"`) with two optional fields rather than creating a separate table:
    - `ga4_enabled_override = models.BooleanField(null=True, blank=True)` (`None` inherits `.env` `GA4_ENABLED`; `True`/`False` overrides).
    - `ga4_measurement_id = models.CharField(max_length=32, blank=True, default="", validators=[GA4_MEASUREMENT_ID_VALIDATOR])`.
  - Keep the existing cache key invalidation hook in `PlatformAnalyticsSettings.save()` and `.delete()` so one shared cached snapshot serves both Meta Pixel and GA4 config with zero extra DB queries.
- **Measurement ID Validation (`GA4_MEASUREMENT_ID_RE`):**
  - Strict regex: `^G-[A-Z0-9]{6,20}$` after `.strip().upper()` via `sanitize_ga4_measurement_id()` in `inventory/services/marketing_service.py`.
  - Rejects legacy `UA-...`, `GTM-...`, whitespace, script tags, or quotes both on write (form/service POST validation returning an accessible error alert without overwriting existing saved settings) and at read/output time.
- **Configuration Resolution Precedence (`resolve_ga4_config()`):**
  1. If `IS_SAAS_MODE` is `False` (`APP_MODE=storefront`), immediately return inactive (`{"enabled": False, "active": False, "measurement_id": "", "source": "storefront_disabled", ...}`) with **zero DB queries**.
  2. Read the cached singleton `PlatformAnalyticsSettings` snapshot.
  3. **Measurement ID:** Use sanitized DB `ga4_measurement_id` if non-empty; otherwise fall back to sanitized `settings.GA4_MEASUREMENT_ID`.
  4. **Enabled Flag:** Use DB `ga4_enabled_override` (`True`/`False`) when explicitly set (`is not None`); otherwise inherit `settings.GA4_ENABLED` (default `True`, matching `META_PIXEL_ENABLED`).
  5. Both `enabled` AND a valid `measurement_id` must be truthy for `_google_analytics.html` to emit any `<script>` markup.
- **Platform Control Plane UI & Routing (`/platform-admin/`):**
  - Header badge `#platformGa4StatusBadge` next to `#platformMetaPixelStatusBadge` (`Active (G-...)`, `SaaS Only`, `Disabled`, or `Not configured`).
  - Dedicated card `#ga4ConfigSection` visually matching `#metaPixelConfigSection` (`min-w-0`, `min-h-[44px]` touch targets, `text-base sm:text-sm` mobile input sizing, OPPO A74 `320×711` / `360×800` compliant):
    - Input `#id_ga4_measurement_id` (`name="ga4_measurement_id"`, uppercase pattern `G-[A-Za-z0-9]{6,20}`, placeholder falling back to `.env` value or `G-XXXXXXXXXX`).
    - Toggle checkbox `#id_ga4_enabled` (`name="ga4_enabled"`).
    - Submit button `#saveGa4Btn` (`Save GA4`) and conditional `Use .env` reset button `#resetGa4Btn` (`formnovalidate`, `name="action"`, `value="reset"`).
  - Endpoint: `POST /platform-admin/marketing/google-analytics/` (`name="platform_admin_update_ga4"`), protected by `@platform_admin_required` and `@require_POST`.
  - Expose both Meta Pixel and GA4 columns in `PlatformAnalyticsSettingsAdmin` (`inventory/admin.py`).
- **Context & Template Rendering:**
  - `inventory/context_processors.py` (`saas_context`) exposes `GA4_MEASUREMENT_ID` and `GA4_ENABLED` alongside `META_PIXEL_ID` and `META_PIXEL_ENABLED`.
  - New partial `inventory/templates/saas/_google_analytics.html` guarded strictly by `{% if IS_SAAS_MODE and GA4_ENABLED and GA4_MEASUREMENT_ID %}` loading async `gtag.js` + `gtag('config', '{{ GA4_MEASUREMENT_ID }}')`.
  - Included on `saas/landing.html` (and assumed on `saas/register.html` + `saas/verify_email_pending.html` to maintain acquisition funnel parity with Meta Pixel — see Open Question #1).
  - Optional mirrored zero-PII landing funnel events (`view_item` on AI demo/volume/plans engagement, `generate_lead` on CTA clicks & `#landingRegisterForm` start, one-shot `sign_up` via `fire_meta_complete_registration` / signup completion flag on `/verify-email/pending/` — see Open Question #2).
- **Isolation Guarantee:** Zero `storefront/` edits and zero conflict with storefront `GTM_CONTAINER_ID` (`GTM-PGBXBVXJ`) or optional `SAAS_GTM_CONTAINER_ID`.

---

## 3. Commands (Windows PowerShell `.venv`)

```powershell
# Style & Lint
C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\ruff.exe check .

# Django System, Deploy & Migration Checks
C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\python.exe -W error::DeprecationWarning manage.py check
C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run

# Localization
C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\python.exe manage.py compile_locales

# Automated Test Suite
C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\python.exe -W error::DeprecationWarning manage.py test tests.test_google_analytics tests.test_meta_pixel tests.test_saas_auth
C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\python.exe -W error::DeprecationWarning manage.py test

# Dev Server for Live Browser Verification
$env:APP_MODE='saas'; $env:TURNSTILE_ENABLED='False'; $env:DEBUG='True'; C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000 --noreload
```

---

## 4. Project Structure

```text
.env.example                                                     # Document GA4_ENABLED=True and GA4_MEASUREMENT_ID=
config/settings.py                                               # Parse GA4_ENABLED (bool) and sanitized GA4_MEASUREMENT_ID
inventory/models.py                                              # Add ga4_enabled_override & ga4_measurement_id to PlatformAnalyticsSettings
inventory/migrations/0041_platformanalyticssettings_ga4.py       # Schema migration adding GA4 fields
inventory/services/marketing_service.py                          # sanitize_ga4_measurement_id(), resolve_ga4_config(), update/reset helpers
inventory/context_processors.py                                  # Expose GA4_MEASUREMENT_ID and GA4_ENABLED in saas_context()
inventory/views_platform_admin.py                                # Add platform_admin_update_ga4_view + dashboard ga4_config context
inventory/urls.py                                                # Mount POST /platform-admin/marketing/google-analytics/
inventory/admin.py                                               # Display/edit GA4 fields in PlatformAnalyticsSettingsAdmin
inventory/templates/platform_admin/dashboard.html                # Add #platformGa4StatusBadge and #ga4ConfigSection form card
inventory/templates/saas/_google_analytics.html                  # Guarded gtag.js snippet partial
inventory/templates/saas/landing.html                            # Include _google_analytics.html (+ zero-PII event hooks if approved)
inventory/templates/saas/register.html                           # Include _google_analytics.html (if multi-page funnel scope confirmed)
inventory/templates/saas/verify_email_pending.html               # Include _google_analytics.html + optional sign_up event (if confirmed)
locale/es/LC_MESSAGES/django.po / django.mo                      # Bilingual ES/EN copy for GA4 Platform Admin card & feedback alerts
tests/test_google_analytics.py                                   # Service resolution, validation, permissions, admin form & template tests
tests/test_saas_auth.py                                          # Verify SaaS acquisition rendering & storefront isolation
```

---

## 5. Code Style & Validation Contract

Follow existing validation and single-source resolution conventions in `inventory/services/marketing_service.py`:

```python
GA4_MEASUREMENT_ID_RE = re.compile(r"^G-[A-Z0-9]{6,20}$")


def sanitize_ga4_measurement_id(raw_value: str | None) -> str:
    """Return uppercased stripped GA4 Measurement ID matching G-[A-Z0-9]{6,20}, else ''."""
    cleaned = str(raw_value or "").strip().upper()
    return cleaned if GA4_MEASUREMENT_ID_RE.fullmatch(cleaned) else ""
```

- Protect `/platform-admin/marketing/google-analytics/` with `@platform_admin_required` and `@require_POST`.
- Wrap all user-facing strings in `_("...")` / `{% trans %}` and maintain matching `locale/es/LC_MESSAGES/django.po` + `.mo`.
- Enforce responsive OPPO A74 (`320×711` / `360×800`) layout discipline: `min-w-0`, `min-h-[44px]` buttons/controls, `text-base sm:text-sm` inputs, zero horizontal overflow.

---

## 6. Testing Strategy

1. **Unit & Service Tests (`tests/test_google_analytics.py`):**
   - `.env` fallback (`GA4_ENABLED=True` default; `GA4_ENABLED=False` suppresses script even when `GA4_MEASUREMENT_ID` is set).
   - DB overrides (`PlatformAnalyticsSettings`): lowercase input normalized to uppercase `G-...`; DB ID overrides `.env` ID; `ga4_enabled_override=False` disables GA4 immediately; **Reset (`Use .env`)** restores `.env` fallback; shared cache invalidates on save/delete.
   - Strict validation rejects invalid IDs (`"UA-12345-1"`, `"GTM-PGBXBVXJ"`, `"G-12"`, `"G-ABC';alert(1)//"`) without mutating saved DB state.
   - `APP_MODE=storefront` (`IS_SAAS_MODE=False`) suppresses `GA4_ENABLED` and `GA4_MEASUREMENT_ID` with **0 DB queries** (`assertNumQueries(0)`).
2. **Permissions & Platform Admin UI Tests (`tests/test_google_analytics.py`):**
   - Anonymous, Tenant Owner, Manager, and Assistant accounts are blocked (`302` / `403`) from `POST /platform-admin/marketing/google-analytics/`.
   - Superadmin saves valid GA4 ID, toggles enable/disable, and resets to `.env`, with accurate badge status rendering in EN & ES.
3. **Template & Funnel Tests (`tests/test_google_analytics.py`, `tests/test_saas_auth.py`):**
   - Renders `gtag/js?id=G-...` and `gtag('config', 'G-...')` when active in SaaS mode, omits all GA4 markup when disabled or on `storefront` / authenticated tenant pages (`/dashboard/`, `/intake/`, `/products/`), and never includes PII in `gtag(...)` calls.
4. **Tier 2 Live Browser Audit:**
   - Verify `/platform-admin/` (both badges + both analytics cards cleanly aligned without clipping) and SaaS `/` (plus `/register/` if included) across `1440×900`, `390×844`, `360×800`, and `320×711` in EN & ES with zero console errors or horizontal overflow.

---

## 7. Boundaries

- **Always do:** Strictly validate GA4 Measurement IDs (`^G-[A-Z0-9]{6,20}$`) on both input and output; keep `resolve_ga4_config()` inactive with 0 DB queries in `APP_MODE=storefront`; pass `ruff check .`, `manage.py check`, `manage.py check --deploy`, `makemigrations --check --dry-run`, `compile_locales`, full `manage.py test`, and Tier 2 audit.
- **Ask first:** Approve this spec and the 2 Open Questions below before moving to Phase 2 planning/implementation; ask explicitly before merging into `master`.
- **Never do:** Never send PII (emails, names, phone numbers) in `gtag(...)` payloads; never render GA4 inside `storefront/` routes or tenant operational pages; never commit `.env` or real production measurement IDs.

---

## 8. Success Criteria & Open Questions

### Success Criteria
- [ ] Platform Superadmin can enter/update a `G-...` GA4 Measurement ID, toggle Google Analytics 4 **Enabled / Disabled**, and reset to `.env` defaults (`GA4_ENABLED`, `GA4_MEASUREMENT_ID`) live in `/platform-admin/` (and Django Admin) without server restarts.
- [ ] Toggling GA4 off immediately suppresses all Google Analytics `<script>` output across configured SaaS public pages with zero code or container changes.
- [ ] `IS_SAAS_MODE=False` (`storefront`) executes zero DB queries for GA4 config and emits zero GA4 tags, leaving `GTM-PGBXBVXJ` untouched.
- [ ] All quality gates (`ruff`, `check`, `--deploy`, `makemigrations --check`, `compile_locales`, full `manage.py test`) and Tier 2 browser verification (`1440×900`, `390×844`, `360×800`, `320×711`) pass cleanly.

### Open Questions (Resolved)
1. **SaaS Page Scope — Confirmed:** Load GA4 (`_google_analytics.html`) across **all 3 public SaaS funnel templates** matching Meta Pixel (`/` landing, `/register/`, and `/verify-email/pending/`).
2. **Landing Funnel Events — Confirmed:** Mirror our zero-PII landing funnel events alongside Meta Pixel: automatic `page_view`, deduplicated `view_item` (plans section / volume tier engagement), deduplicated `generate_lead` (CTA clicks / inline `#landingRegisterForm` start & submit), and one-shot `sign_up` (`{ method: 'email' }`) on `/verify-email/pending/` after successful signup.
