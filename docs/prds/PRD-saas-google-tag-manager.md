# PRD: SaaS Google Tag Manager Replacement & Public Funnel Tracking (Phase 60U)

## 1. Objective & Scope

### Problem Statement
Phase 60Q introduced a direct Google Analytics 4 (`gtag.js`) integration for `APP_MODE=saas`, managed through `PlatformAnalyticsSettings` (`ga4_enabled_override`, `ga4_measurement_id`) and `.env` (`GA4_ENABLED`, `GA4_MEASUREMENT_ID`). Direct `gtag.js` embedding limits marketing agility because adding or adjusting tags (Google Analytics 4, Google Ads conversions, remarketing, or consent-gated tags) requires code changes and deployments instead of container-side configuration. Meanwhile, the separate public storefront (`APP_MODE=storefront`) already operates its own isolated Google Tag Manager container (`GTM_CONTAINER_ID=GTM-PGBXBVXJ`) and cookie banner, which must remain untouched and strictly separated from SaaS routes.

### Confirmed Scope Decisions
1. **Full Replacement of SaaS GA4 (`gtag.js` -> GTM):** Remove direct `gtag.js` (`GA4_ENABLED`, `GA4_MEASUREMENT_ID`, `PlatformAnalyticsSettings` GA4 fields, `/platform-admin/marketing/google-analytics/`, `#ga4ConfigSection`, `#platformGa4StatusBadge`, and `saas/_google_analytics.html`) and replace them with live SaaS Google Tag Manager (`GTM-XXXXXXX`) controls and standard GTM head + body embeds.
2. **All 6 Public SaaS Pages Covered:** Render GTM strictly in `APP_MODE=saas` when active across all 6 public SaaS routes:
   - `/` (`inventory/templates/saas/landing.html`)
   - `/register/` (`inventory/templates/saas/register.html`)
   - `/verify-email/pending/` (`inventory/templates/saas/verify_email_pending.html`)
   - `/login/` (`inventory/templates/registration/login.html` — guarded by `IS_SAAS_MODE` so storefront `/login/` emits zero GTM)
   - `/privacy/` (`inventory/templates/saas/privacy.html` via `inventory/templates/saas/_legal_base.html`)
   - `/terms/` (`inventory/templates/saas/terms.html` via `inventory/templates/saas/_legal_base.html`)
   - **Explicitly Excluded:** Authenticated tenant operational pages (`/dashboard/`, `/intake/`, `/products/<pk>/`, `/account/`) and the platform control plane (`/platform-admin/`).
3. **Structured Zero-PII `dataLayer` Funnel Events:** Convert the existing landing and signup tracking calls from `window.gtag('event', ...)` to `window.dataLayer.push(...)` (`view_item`, `generate_lead`, and one-shot `sign_up`) so GTM triggers can route events cleanly to GA4, Google Ads, or other container tags without sending PII.
4. **Meta Pixel Untouched:** Keep all Meta Pixel settings (`meta_pixel_enabled_override`, `meta_pixel_id`), `/platform-admin/marketing/meta-pixel/`, `#metaPixelConfigSection`, `#platformMetaPixelStatusBadge`, `saas/_meta_pixel.html`, and `fbq(...)` tracking 100% intact.
5. **Storefront Isolation:** Zero edits to `storefront/`. `storefront/` keeps using `GTM_CONTAINER_ID` (`GTM-PGBXBVXJ`) with its cookie banner, and SaaS GTM resolution executes **0 DB queries** and emits nothing when `IS_SAAS_MODE=False`.

### Users & Core Goals
- **Platform Superadmin (`is_platform_admin`):** Can configure or update a valid SaaS GTM Container ID (`GTM-XXXXXXX`), toggle SaaS GTM **Enabled / Disabled** live in `/platform-admin/` (`#gtmConfigSection` + `#platformGtmStatusBadge`) or Django Admin without container restarts, and reset to `.env` defaults (`SAAS_GTM_ENABLED`, `SAAS_GTM_CONTAINER_ID`) via one-click **Use .env**.
- **Anonymous Public SaaS Visitor (`APP_MODE=saas`):** Loads the official lightweight GTM `<script>` + `<noscript><iframe>` strictly on the 6 public SaaS pages when enabled and configured with a valid container ID, pushing deduplicated zero-PII `dataLayer` funnel events (`view_item`, `generate_lead`, `sign_up`) cleanly.

---

## 2. Tech Stack & Architectural Decisions

- **Framework / Language:** Python 3.13, Django 5.x, Tailwind CSS (Platform Control Plane UI), standard Google Tag Manager (`https://www.googletagmanager.com/gtm.js?id=...` & `https://www.googletagmanager.com/ns.html?id=...`).
- **Environment & Settings (`config/settings.py`, `.env.example`):**
  - Add `SAAS_GTM_ENABLED` (bool parsed from `os.getenv('SAAS_GTM_ENABLED', 'True')`) and sanitized `SAAS_GTM_CONTAINER_ID` (parsed from `os.getenv('SAAS_GTM_CONTAINER_ID', '')` matching `^GTM-[A-Z0-9]{4,20}$` after `.strip().upper()`).
  - Keep `GTM_CONTAINER_ID` intact for storefront isolation (`GTM-PGBXBVXJ` when `IS_SAAS_MODE=False`; `SAAS_GTM_CONTAINER_ID` when `IS_SAAS_MODE=True`) so `storefront/` and existing storefront CI checks remain unaffected.
  - Remove `GA4_ENABLED` and `GA4_MEASUREMENT_ID` from `config/settings.py` and `.env.example`.
- **Schema & Migration (`inventory/models.py`, Migration `0044_platformanalyticssettings_gtm.py`):**
  - On `PlatformAnalyticsSettings` (keeping `singleton_key="default"` and existing `META_PIXEL_CONFIG_CACHE_KEY` invalidation hooks on `save()` and `delete()`):
    - Add `gtm_enabled_override = models.BooleanField(null=True, blank=True, default=None)` (`None` inherits `.env` `SAAS_GTM_ENABLED`; `True`/`False` overrides).
    - Add `gtm_container_id = models.CharField(max_length=32, blank=True, default="", validators=[GTM_CONTAINER_ID_VALIDATOR])`.
    - Remove `ga4_enabled_override` and `ga4_measurement_id` in the forward schema migration (`AddField` + `RemoveField`; no tables dropped, no existing migrations modified).
- **Validation & Service Layer (`inventory/services/marketing_service.py`):**
  - Strict regex: `GTM_CONTAINER_ID_RE = re.compile(r"^GTM-[A-Z0-9]{4,20}$")` via `sanitize_gtm_container_id(raw_value)` after `.strip().upper()`.
  - Rejects `G-...`, `UA-...`, whitespace, script tags, or quotes both on write (POST validation returning an accessible error alert without overwriting existing saved settings) and at read/output time.
  - `resolve_gtm_config()` reuses `_resolve_tracking_channel(...)`:
    1. When `IS_SAAS_MODE=False` (`APP_MODE=storefront`), immediately returns inactive (`{"enabled": False, "active": False, "container_id": "", "source": "storefront_disabled", ...}`) with **0 DB queries**.
    2. Reads the cached singleton `PlatformAnalyticsSettings` snapshot.
    3. Resolves container ID: sanitized DB `gtm_container_id` -> fallback to sanitized `settings.SAAS_GTM_CONTAINER_ID`.
    4. Resolves enabled flag: DB `gtm_enabled_override` (`True`/`False` when `is not None`) -> fallback to `settings.SAAS_GTM_ENABLED`.
    5. Both `enabled` AND a valid `container_id` must be truthy for GTM partials to emit markup.
  - `update_gtm_settings()` and `reset_gtm_settings_to_env()` replace `update_ga4_settings()` and `reset_ga4_settings_to_env()`.
- **Platform Admin UI, Admin & Routing (`/platform-admin/`):**
  - Replace header badge `#platformGa4StatusBadge` with `#platformGtmStatusBadge` next to `#platformMetaPixelStatusBadge` (`Active (GTM-...)`, `SaaS Only`, `Disabled`, or `Not configured`).
  - Replace card `#ga4ConfigSection` with `#gtmConfigSection` visually matching `#metaPixelConfigSection` (`min-w-0`, `min-h-[44px]` touch targets, `text-base sm:text-sm` mobile input sizing, OPPO A74 `320×711` / `360×800` compliant):
    - Input `#id_gtm_container_id` (`name="gtm_container_id"`, uppercase pattern `GTM-[A-Za-z0-9]{4,20}`, placeholder falling back to `.env` value or `GTM-XXXXXXX`).
    - Toggle checkbox `#id_gtm_enabled` (`name="gtm_enabled"`).
    - Submit button `#saveGtmBtn` (`Save GTM`) and conditional **Use .env** reset button `#resetGtmBtn` (`formnovalidate`, `name="action"`, `value="reset"`).
  - Route: replace `POST /platform-admin/marketing/google-analytics/` (`platform_admin_update_ga4`) with `POST /platform-admin/marketing/google-tag-manager/` (`name="platform_admin_update_gtm"`), protected by `@platform_admin_required` and `@require_POST`.
  - Expose Meta Pixel and GTM fields in `PlatformAnalyticsSettingsAdmin` (`inventory/admin.py`).
- **Context Processor & Templates:**
  - `inventory/context_processors.py` (`saas_context`): replace `GA4_MEASUREMENT_ID` and `GA4_ENABLED` with `SAAS_GTM_CONTAINER_ID` and `SAAS_GTM_ENABLED`.
  - Delete `inventory/templates/saas/_google_analytics.html`.
  - Add `inventory/templates/saas/_gtm_head.html` (strictly guarded by `{% if IS_SAAS_MODE and SAAS_GTM_ENABLED and SAAS_GTM_CONTAINER_ID %}`):
    - Sets `window.__SAAS_GTM_ENABLED = true;`
    - Initializes `window.dataLayer = window.dataLayer || [];`
    - Pushes one-shot `{ 'event': 'sign_up', 'method': 'email' }` before GTM loads when `fire_meta_complete_registration` is truthy.
    - Injects official Google Tag Manager `<script>` loading `https://www.googletagmanager.com/gtm.js?id={{ SAAS_GTM_CONTAINER_ID }}`.
  - Add `inventory/templates/saas/_gtm_body.html` (same strict guard): renders official `<noscript><iframe src="https://www.googletagmanager.com/ns.html?id={{ SAAS_GTM_CONTAINER_ID }}" height="0" width="0" style="display:none;visibility:hidden"></iframe></noscript>` immediately after `<body>`.
  - Add `{% block extra_body_start %}{% endblock %}` immediately after `<body>` in `inventory/templates/inventory/base.html`.
  - Include `_gtm_head.html` inside `<head>` (`extra_head`) and `_gtm_body.html` immediately after `<body>` (`extra_body_start` or directly after `<body ...>`) in:
    - `inventory/templates/saas/landing.html`
    - `inventory/templates/saas/_legal_base.html` (shared by `privacy.html` and `terms.html`)
    - `inventory/templates/saas/register.html`
    - `inventory/templates/saas/verify_email_pending.html`
    - `inventory/templates/registration/login.html`
- **Zero-PII `dataLayer` Funnel Events (`saas/landing.html`, `saas/_gtm_head.html`):**
  - Replace `window.gtag('event', ...)` calls in `saas/landing.html` with `window.dataLayer.push(...)` guarded by `window.__SAAS_GTM_ENABLED && Array.isArray(window.dataLayer)`:
    - `view_item`: `window.dataLayer.push({ event: 'view_item', item_name: 'saas_landing_value', item_category: categoryLabel })`
    - `generate_lead`: `window.dataLayer.push({ event: 'generate_lead', lead_source: leadSource })`
    - `sign_up` (one-shot on `/verify-email/pending/` via `fire_meta_complete_registration`): `window.dataLayer.push({ event: 'sign_up', method: 'email' })`
  - Preserve deduplication flags (`trackedViewContent`, `trackedLead`) and strictly send zero PII (no emails, names, phone numbers, passwords, or tenant identifiers).
- **CI/CD Workflow Sync (`.github/workflows/ci.yml`):**
  - Update PostgreSQL SaaS unit suite list (`Gate 3b-2b`) from `tests.test_google_analytics` to `tests.test_google_tag_manager`.
  - Update Docker E2E smoke tests (`Gate 6a` & `Gate 6b`) env vars (`SAAS_GTM_ENABLED=True`, `SAAS_GTM_CONTAINER_ID=GTM-TEST1234`) and HTML assertions (`googletagmanager.com/gtm.js?id=GTM-TEST1234` and `googletagmanager.com/ns.html?id=GTM-TEST1234` on SaaS `/`, while confirming storefront `GTM-PGBXBVXJ` stays isolated from SaaS `/` and SaaS GTM never touches storefront `/`).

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
C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\python.exe -W error::DeprecationWarning manage.py test tests.test_google_tag_manager tests.test_meta_pixel tests.test_saas_auth
C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\python.exe -W error::DeprecationWarning manage.py test

# Dev Server for Live Browser Verification
$env:APP_MODE='saas'; $env:TURNSTILE_ENABLED='False'; $env:DEBUG='True'; $env:SAAS_GTM_ENABLED='True'; $env:SAAS_GTM_CONTAINER_ID='GTM-DEMO1234'; C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000 --noreload
```

---

## 4. Project Structure

```text
.env.example                                                      # Replace GA4_ENABLED/GA4_MEASUREMENT_ID with SAAS_GTM_ENABLED=True & SAAS_GTM_CONTAINER_ID=
config/settings.py                                                # Replace GA4 settings with SAAS_GTM_ENABLED and sanitized SAAS_GTM_CONTAINER_ID
inventory/models.py                                               # Replace ga4_* fields & validator on PlatformAnalyticsSettings with gtm_*
inventory/migrations/0044_platformanalyticssettings_gtm.py        # Schema migration adding gtm_* and removing ga4_*
inventory/services/marketing_service.py                           # sanitize_gtm_container_id(), resolve_gtm_config(), update/reset helpers
inventory/context_processors.py                                   # Replace GA4 context keys with SAAS_GTM_CONTAINER_ID & SAAS_GTM_ENABLED
inventory/views_platform_admin.py                                 # Replace platform_admin_update_ga4_view with platform_admin_update_gtm_view
inventory/urls.py                                                 # Replace /platform-admin/marketing/google-analytics/ with /platform-admin/marketing/google-tag-manager/
inventory/admin.py                                                # Update PlatformAnalyticsSettingsAdmin to expose gtm_* fields
inventory/templates/platform_admin/dashboard.html                 # Replace #platformGa4StatusBadge & #ga4ConfigSection with #platformGtmStatusBadge & #gtmConfigSection
inventory/templates/inventory/base.html                           # Add {% block extra_body_start %}{% endblock %} immediately after <body>
inventory/templates/saas/_google_analytics.html                   # Delete legacy direct GA4 partial
inventory/templates/saas/_gtm_head.html                           # Guarded official GTM <head> snippet + dataLayer init + one-shot sign_up push
inventory/templates/saas/_gtm_body.html                           # Guarded official GTM <noscript><iframe> fallback snippet
inventory/templates/saas/landing.html                             # Include _gtm_head/_gtm_body & push zero-PII dataLayer events (view_item, generate_lead)
inventory/templates/saas/_legal_base.html                         # Include _gtm_head/_gtm_body for privacy.html & terms.html
inventory/templates/saas/register.html                            # Replace _google_analytics with _gtm_head + _gtm_body
inventory/templates/saas/verify_email_pending.html                # Replace _google_analytics with _gtm_head + _gtm_body
inventory/templates/registration/login.html                       # Include _gtm_head + _gtm_body (rendered only when IS_SAAS_MODE=True)
locale/es/LC_MESSAGES/django.po / django.mo                       # Spanish copy for GTM Platform Admin controls & validation alerts
tests/test_google_analytics.py                                    # Replace with tests/test_google_tag_manager.py
tests/test_google_tag_manager.py                                  # Service resolution, validation, RBAC, 6-page rendering, dataLayer & isolation tests
tests/test_saas_auth.py                                           # Update storefront isolation & SaaS tracking expectations if needed
.github/workflows/ci.yml                                          # Update Gate 3b-2b & Gate 6a/6b from GA4 to SaaS GTM assertions
```

---

## 5. Code Style & Validation Contract

Follow existing validation and single-source resolution conventions in `inventory/services/marketing_service.py`:

```python
GTM_CONTAINER_ID_RE = re.compile(r"^GTM-[A-Z0-9]{4,20}$")


def sanitize_gtm_container_id(raw_value: str | None) -> str:
    """Return uppercased stripped GTM container ID matching GTM-[A-Z0-9]{4,20}, else ''."""
    cleaned = str(raw_value or "").strip().upper()
    return cleaned if GTM_CONTAINER_ID_RE.fullmatch(cleaned) else ""
```

Zero-PII `dataLayer` event contract:

```javascript
// Head initialization + optional one-shot post-signup event (verify_email_pending.html)
window.__SAAS_GTM_ENABLED = true;
window.dataLayer = window.dataLayer || [];
window.dataLayer.push({ event: 'sign_up', method: 'email' }); // only when fire_meta_complete_registration is true

// Landing funnel interactions (landing.html)
window.dataLayer.push({ event: 'view_item', item_name: 'saas_landing_value', item_category: categoryLabel });
window.dataLayer.push({ event: 'generate_lead', lead_source: leadSource });
```

- Protect `/platform-admin/marketing/google-tag-manager/` with `@platform_admin_required` and `@require_POST`.
- Wrap all user-facing strings in `_("...")` / `{% trans %}` and compile `locale/es/LC_MESSAGES/django.mo`.
- Enforce responsive OPPO A74 (`320×711` / `360×800`) layout discipline: `min-w-0`, `min-h-[44px]` buttons/controls, `text-base sm:text-sm` inputs, zero horizontal overflow.

---

## 6. Testing Strategy

1. **Unit & Service Tests (`tests/test_google_tag_manager.py`):**
   - `.env` fallback (`SAAS_GTM_ENABLED=True` default; `SAAS_GTM_ENABLED=False` suppresses container even when `SAAS_GTM_CONTAINER_ID` is set).
   - DB overrides (`PlatformAnalyticsSettings`): lowercase input normalized to uppercase `GTM-...`; DB container ID overrides `.env` ID; `gtm_enabled_override=False` disables GTM immediately; **Reset (`Use .env`)** restores `.env` fallback; shared cache invalidates cleanly on save/delete.
   - Strict validation rejects invalid IDs (`"G-XXXXXXXXXX"`, `"UA-12345-1"`, `"GTM-12"`, `"GTM-ABC';alert(1)//"`) without mutating saved DB state.
   - `APP_MODE=storefront` (`IS_SAAS_MODE=False`) suppresses `SAAS_GTM_ENABLED` and `SAAS_GTM_CONTAINER_ID` with **0 DB queries** (`assertNumQueries(0)`).
   - Meta Pixel behavior and controls remain unaffected throughout.
2. **Permissions & Platform Admin UI Tests (`tests/test_google_tag_manager.py`):**
   - Anonymous, Tenant Owner, Manager, and Assistant accounts are blocked (`302` / `403`) from `POST /platform-admin/marketing/google-tag-manager/`.
   - Legacy GA4 route and fields are cleanly removed (no leftover GA4 form/endpoint references).
   - Superadmin saves valid GTM ID, toggles enable/disable, and resets to `.env`, with accurate `#platformGtmStatusBadge` status rendering in EN & ES.
3. **6-Page Template & Isolation Tests (`tests/test_google_tag_manager.py`, `tests/test_saas_auth.py`):**
   - Renders `gtm.js?id=GTM-...` in `<head>` and `<noscript><iframe ... ns.html?id=GTM-...` after `<body>` on all **6 public SaaS pages** (`/`, `/register/`, `/verify-email/pending/`, `/login/`, `/privacy/`, `/terms/`) when active in `APP_MODE=saas`.
   - Emits zero `gtag/js` / `window.gtag` GA4 script markup.
   - Emits `dataLayer.push` hooks (`view_item`, `generate_lead`, and one-shot `sign_up` on `/verify-email/pending/`) with **zero PII**.
   - Omits all GTM markup on authenticated tenant pages (`/dashboard/`, `/intake/`, `/products/<pk>/`, `/account/`, `/platform-admin/`) and on storefront routes (including storefront `/login/`, which emits zero SaaS GTM; storefront `/` retains `GTM-PGBXBVXJ`).
4. **Tier 2 Live Browser Audit:**
   - Verify `/platform-admin/` (`#platformMetaPixelStatusBadge` + `#platformGtmStatusBadge`, `#metaPixelConfigSection` + `#gtmConfigSection`) and public SaaS pages across `1440×900`, `390×844`, `360×800`, and `320×711` in EN & ES with zero console errors or horizontal overflow, plus live `window.dataLayer` verification on SaaS `/`.

---

## 7. Boundaries

- **Always do:** Strictly validate GTM container IDs (`^GTM-[A-Z0-9]{4,20}$`) on both input and output; keep `resolve_gtm_config()` inactive with 0 DB queries in `APP_MODE=storefront`; leave Meta Pixel and `storefront/` completely untouched; pass `ruff check .`, `manage.py check`, `manage.py check --deploy`, `makemigrations --check --dry-run`, `compile_locales`, full `manage.py test`, and Tier 2 audit.
- **Ask first:** Obtain explicit user approval of this PRD + `SPEC.md` entry before starting Phase 2 (`tasks/plan.md`, `tasks/todo.md`) or implementation; ask explicitly before merging into `master`.
- **Never do:** Never modify files under `storefront/`; never expose storefront `GTM-PGBXBVXJ` on SaaS pages; never send PII (emails, names, phone numbers, tenant IDs) in `dataLayer.push(...)`; never commit `.env` or real production container IDs.

---

## 8. Success Criteria

- [ ] Direct SaaS GA4 (`gtag.js`, `GA4_ENABLED`, `GA4_MEASUREMENT_ID`, `PlatformAnalyticsSettings` `ga4_*` fields, `/platform-admin/marketing/google-analytics/`, `_google_analytics.html`) is cleanly removed and replaced with SaaS GTM via a forward migration.
- [ ] Platform Superadmin can configure/update `GTM-...`, toggle SaaS GTM **Enabled / Disabled**, and reset to `.env` (`SAAS_GTM_ENABLED`, `SAAS_GTM_CONTAINER_ID`) live in `/platform-admin/` and Django Admin without restarting the server.
- [ ] All 6 public SaaS pages (`/`, `/register/`, `/verify-email/pending/`, `/login/`, `/privacy/`, `/terms/`) render standard GTM `<head>` + `<body>` snippets when enabled, and omit them cleanly when disabled or on authenticated tenant/`storefront` pages.
- [ ] Zero-PII `dataLayer.push` events (`view_item`, `generate_lead`, one-shot `sign_up`) fire cleanly across the SaaS landing & registration funnel while Meta Pixel remains fully functional and unchanged.
- [ ] `IS_SAAS_MODE=False` (`storefront`) executes 0 DB queries for SaaS GTM and leaves `storefront/` (`GTM-PGBXBVXJ`) completely isolated.
- [ ] `.github/workflows/ci.yml`, `ruff`, `check`, `--deploy`, `makemigrations --check`, `compile_locales`, full `manage.py test`, and Tier 2 live browser audit (`1440×900`, `390×844`, `360×800`, `320×711`) pass cleanly.
