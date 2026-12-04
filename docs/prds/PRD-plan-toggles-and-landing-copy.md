# PRD: Plan Feature Toggles & SaaS Landing Copy Alignment (Phase 60T)

## 1. Objective & Scope

### Problem Statement & User Needs
Five product refinements are needed across the public SaaS landing page and the Platform Admin Plans entitlement system:
1. **Tier Naming Alignment ("Team" → "Business" / "Negocios"):** The top tier should be positioned as **Business** (**Negocios** in Spanish) rather than "Team Plan" so solo multi-channel sellers and growing shops see the natural upgrade path.
2. **Clearer Workflow Copy (Replacing `"un toque"` / `"1-tap"` / `"one tap"`):** Visitors understand "copy and paste in your favorite marketplace" more clearly than `"en un toque"` / `"1-tap"`. Landing page copy should be updated to length-matched copy-and-paste wording without inflating card or layout height.
3. **Configurable Initial ClauseGuard Policy Check (`initial_policy_check`):** Platform Admins need to enable or disable the Stage 1 automated policy clause check (`evaluate_stage1_local` / intake & `Product.save()` policy check + compliance filter/badge visibility) per subscription plan in the Plans Dashboard.
4. **Pro Plan Preview Web Push Alignment:** The public landing page **Pro Plan** preview card currently shows Web Push Notifications as enabled (`✓`), contradicting `DEFAULT_PLANS_SPEC["solo-pro"]["feature_flags"]["push_notifications"] == False`. It must be disabled (`✕`) on Pro while staying enabled on Business.
5. **Configurable Product Lifecycle Log (`product_audit_log`):** Platform Admins need to enable or disable the `Lifecycle Audit Trail` UI (`#status-history-disclosure` / `status_logs`) per subscription plan in the Plans Dashboard while keeping background audit integrity intact.

### Functional Requirements & Architectural Decisions

#### A. Rename "Team Plan" → "Business Plan" (`Business` / `Negocios`)
- **Public SaaS Landing (`inventory/templates/saas/landing.html`):**
  - Rename the second Coming Soon preview card heading from `"Team Plan"` → `"Business Plan"` (`locale/es/LC_MESSAGES/django.po`: `"Plan Negocios"`).
  - Update nearby tier references from `"Pro and Team"` → `"Pro and Business"` (`"Pro y Negocios"`).
- **Seeded Database Plan (`inventory/services/entitlements_service.py`):**
  - Keep internal plan slug `code="shop-team"` unchanged so active subscriptions, historical lookups, and migrations remain 100% compatible.
  - Update `DEFAULT_PLANS_SPEC["shop-team"]` display names from `"Shop & Team"` / `"Tienda y Equipo"` → `"Business"` / `"Negocios"`.

#### B. Replace `"1-tap"` / `"one tap"` / `"un toque"` Landing Copy (Length-Matched)
Replace all 9 `"1-tap"` / `"one tap"` / `"un toque"` occurrences across `inventory/templates/saas/landing.html`, `inventory/views_saas.py` (`BASE_STARTER_FEATURE_LABELS`), and `locale/es/LC_MESSAGES/django.po` with concise copy centered on *"ready to copy and paste in your favorite marketplace"*:
- **Starter Plan Checklist (`views_saas.py`):** `"Ready to copy & paste in your favorite Marketplace"` / `"Listo para copiar y pegar en tu Marketplace favorito"`
- **Phone Mockup Top Strip (`landing.html`):** `"Anti-bot · Copy & paste"` / `"Anti-bot · Copia y pega"`
- **Phone Mockup Green CTA Pill (`landing.html`):** `"Ready to copy & paste"` / `"Listo para copiar y pegar"`
- **Step 3 Header Badge (`landing.html`):** `"Anti-bot · Copy & paste"` / `"Anti-bot · Copia y pega"`
- **Step 3 Body Copy (`landing.html`):** Reframed around copying the ready title and description, saving optimized photos, and pasting directly into your favorite Marketplace.
- **Step 3 Footer Bullet (`landing.html`):** `"Ready copy-paste listing + link tracking"` / `"Anuncio listo para copiar y pegar + control de enlaces"`
- **Volume Low Card & Meta Description & FAQ #1 (`landing.html`):** Updated to matching-length *"copy and paste into your favorite Marketplace"* copy without adding extra vertical lines or card height.

#### C. Disable Web Push Notifications on Pro Preview Card
- Remove `"push_notifications"` from `PREVIEW_PRO_ENABLED_FLAGS` in `inventory/views_saas.py` so the Pro Plan preview card renders **Web Push Notifications** in the disabled group below the dashed divider (matching `DEFAULT_PLANS_SPEC["solo-pro"]`), while **Business Plan** (`PREVIEW_TEAM_ENABLED_FLAGS`) retains it as enabled (`✓`).

#### D. Feature Toggle: `initial_policy_check` (Initial Policy Clause Check)
- **Registry (`inventory/models.py` & `inventory/services/plan_service.py`):**
  - Register `"initial_policy_check"` in `CANONICAL_FEATURE_FLAGS` and `FEATURE_FLAG_META` (`"Initial Policy Clause Check"` / `"Comprobación inicial de cláusulas"`).
  - Defaults: `free-trial=False`, `solo-pro=True`, `shop-team=True`, `unlimited=True`.
  - Excluded from public landing page plan cards via `LANDING_EXCLUDED_FEATURE_FLAGS` (`{"public_storefront", "initial_policy_check", "product_audit_log"}`), while exposed as toggle checkboxes in `/platform-admin/plans/`, per-org overrides in `/platform-admin/organizations/<pk>/`, and feature rows in `/account/`.
- **Runtime & UI Behavior When Disabled (`has_feature(org, "initial_policy_check") == False`):**
  - **Intake (`/intake/identify/` & `identify_intake_product`):** Skip Stage 1 local clause matching (`evaluate_stage1_local`) and keyword extraction suppression checks; return default neutral compliance metadata (`compliance_verdict="approved"`, `compliance_risk_score=0`, `compliance_flags=[]`) with zero Stage 1 warning banner on `intake.html`. **Critical Security Invariant:** `prompt_firewall` protection MUST still execute unconditionally on untrusted `raw_note` inputs!
  - **`Product.save()` Stage 1 Hook:** Skip `evaluate_stage1_local_for_product(self)` when the product's organization has `initial_policy_check` disabled (defaulting to enabled only when `organization is None` for backwards compatibility).
  - **Dashboard (`dashboard_view` & `dashboard.html`):** Hide `#complianceFilterBtn` and `.product-card-compliance-badge`, and ignore `?compliance=flagged` filtering.
  - **Product Detail (`product_detail_view` & `product_detail.html`):**
    - If **both** `initial_policy_check` and `ai_policy_analyzer` are disabled: skip Stage 1 fallback computation and hide `#clauseGuardCard` cleanly (no locked Pro teaser card).
    - If `ai_policy_analyzer` is enabled while `initial_policy_check` is disabled: keep `#clauseGuardCard` visible so managers can still trigger on-demand Stage 2 verification, skipping automatic Stage 1 fallback evaluation when `product.compliance_report` is empty.

#### E. Feature Toggle: `product_audit_log` (Product Lifecycle Log)
- **Registry (`inventory/models.py` & `inventory/services/plan_service.py`):**
  - Register `"product_audit_log"` in `CANONICAL_FEATURE_FLAGS` and `FEATURE_FLAG_META` (`"Product Lifecycle Log"` / `"Historial de cambios del producto"`).
  - Defaults: `free-trial=False`, `solo-pro=True`, `shop-team=True`, `unlimited=True`.
  - Excluded from public landing page plan cards (`LANDING_EXCLUDED_FEATURE_FLAGS`), while exposed in `/platform-admin/plans/`, `/platform-admin/organizations/<pk>/`, and `/account/`.
- **Runtime & UI Behavior When Disabled (`has_feature(org, "product_audit_log") == False`):**
  - Keep **silent database recording** of `ProductStatusLog` rows completely intact across all lifecycle transitions (`Product.save()`, `soft_delete()`, `restore()`, clarifications, syncs) so upgrading later reveals complete historical continuity and platform audit integrity is never lost.
  - Skip prefetching `status_logs` in `product_detail_view` (avoiding extra queries), pass `"status_logs": []` and `"can_use_product_audit_log": False` in view context, and hide `#status-history-disclosure` cleanly in `product_detail.html`.

#### F. Idempotent Data Migration (`0043_plan_toggles_and_business_rename`)
- Add `inventory/migrations/0043_plan_toggles_and_business_rename.py` to:
  1. Backfill `initial_policy_check` and `product_audit_log` on all existing `Plan` rows (`True` for `solo-pro`, `shop-team`, `unlimited`, or `is_unlimited=True`; `False` for `free-trial` and custom plans unless unset).
  2. Rename `shop-team` `name` → `"Business"` only if still `"Shop & Team"`, and `name_es` → `"Negocios"` only if still `"Tienda y Equipo"` (preserving any manual Platform Admin edits).

---

## 2. Tech Stack

- **Backend:** Python 3.13, Django 5.2, Gunicorn WSGI, WhiteNoise
- **Database:** SQLite (dev & single-shop deployment) and PostgreSQL 16 (multi-tenant SaaS CI/runtime)
- **Frontend:** Django Templates + Tailwind CSS (CDN) + Vanilla JS
- **Localization:** Django i18n (`gettext`, `gettext_lazy`, `{% trans %}`, `polib` compilation)
- **Quality & Testing:** Ruff (`ruff check .`), Django `TestCase` / `Client`, Playwright live browser suite

---

## 3. Commands

All CLI commands run via the shared workspace virtualenv on Windows PowerShell:

```powershell
# Lint
C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\ruff.exe check .

# System & migration checks (both deployment modes)
C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\python.exe manage.py check
$env:APP_MODE='saas'; C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\python.exe manage.py check --deploy
C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run

# Localization compilation
C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\python.exe manage.py compile_locales

# Targeted tests (both APP_MODE=saas and full suite)
$env:APP_MODE='saas'; C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\python.exe manage.py test tests.test_plan_toggles_and_landing_copy tests.test_plan_management tests.test_ai_photo_limit_and_landing tests.test_clauseguard_compliance tests.test_keyword_stage1_policy
C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\python.exe manage.py test

# Local Dev Server (for live browser verification)
$env:TURNSTILE_ENABLED='False'; $env:DEBUG='True'; $env:APP_MODE='saas'; C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000 --noreload
```

---

## 4. Project Structure

| File | Responsibility |
|---|---|
| `inventory/models.py` | Register `initial_policy_check` & `product_audit_log` in `CANONICAL_FEATURE_FLAGS`; gate Stage 1 save hook in `Product.save()` |
| `inventory/migrations/0043_plan_toggles_and_business_rename.py` | Idempotent backfill of the 2 new flags + safe `shop-team` Business rename |
| `inventory/services/plan_service.py` | Register `initial_policy_check` & `product_audit_log` metadata in `FEATURE_FLAG_META` |
| `inventory/services/entitlements_service.py` | Update `DEFAULT_PLANS_SPEC` defaults (`shop-team` name/name_es + both new flags across tiers) |
| `inventory/services/ai_service.py` | Support `run_stage1_check: bool = True` in `identify_intake_product()` while keeping `prompt_firewall` active |
| `inventory/views.py` | Gate `intake_identify_view`, `dashboard_view` compliance badge/filter, and `product_detail_view` compliance & `status_logs` prefetch/context |
| `inventory/views_saas.py` | Update `BASE_STARTER_FEATURE_LABELS`, remove `"push_notifications"` from `PREVIEW_PRO_ENABLED_FLAGS`, exclude the 2 backend toggles from landing plan rows via `LANDING_EXCLUDED_FEATURE_FLAGS` |
| `inventory/templates/saas/landing.html` | Rename Team → Business copy; replace `"1-tap"` / `"one tap"` copy across landing sections |
| `inventory/templates/inventory/dashboard.html` | Hide `#complianceFilterBtn` and `.product-card-compliance-badge` when `initial_policy_check` is disabled |
| `inventory/templates/inventory/intake.html` | Suppress Stage 1 compliance warnings when org lacks `initial_policy_check` |
| `inventory/templates/inventory/product_detail.html` | Hide `#clauseGuardCard` when both compliance flags are off; hide `#status-history-disclosure` when `product_audit_log` is off |
| `locale/es/LC_MESSAGES/django.po` & `.mo` | Add & compile Spanish translations for all updated UI & landing copy (`Negocios`, copy-paste phrases, toggle labels/help) |
| `tests/test_plan_toggles_and_landing_copy.py` | Comprehensive test coverage for all 5 requirements + existing test expectation updates |

---

## 5. Code Style

Feature entitlement checks follow the existing `has_feature(org, ...)` pattern in `inventory/views.py` and `inventory/services/entitlements_service.py` (`line-length = 120`, Ruff rules `E, F, I, W`, explicit fail-closed defaults):

```python
can_use_initial_policy = has_feature(org, "initial_policy_check")
can_use_ai_policy = has_feature(org, "ai_policy_analyzer")
can_use_product_audit_log = has_feature(org, "product_audit_log")

# Skip optional prefetching and Stage 1 fallback when disabled by plan
if product.compliance_report or not can_use_initial_policy:
    compliance_report = product.compliance_report or {}
else:
    compliance_report = evaluate_stage1_local_for_product(product)["report"]

status_logs = list(product.status_logs.all()) if can_use_product_audit_log else []
```

Template additions must preserve `min-w-0`, `break-words`, `>= 44px` tap targets, WCAG 2.1 AA contrast, zero horizontal overflow down to `320×711` (OPPO A74 baseline), and `{% trans %}` wrapping.

---

## 6. Testing Strategy

- **Unit & Integration (`tests/test_plan_toggles_and_landing_copy.py`):**
  - Verify `DEFAULT_PLANS_SPEC` + Migration `0043` idempotency (`free-trial` defaults, `solo-pro` / `shop-team` / `unlimited` flags, and `shop-team` safe rename preserving customized names).
  - Verify `/platform-admin/plans/` toggles both `initial_policy_check` and `product_audit_log` and persists per-plan/per-org overrides cleanly, plus `/account/` feature display.
  - Verify `initial_policy_check=False`: `/intake/identify/` skips Stage 1 evaluation while `prompt_firewall` still blocks injections; `Product.save()` skips Stage 1 evaluation; Dashboard hides `#complianceFilterBtn` / badges and ignores `?compliance=flagged`; Product Detail hides `#clauseGuardCard` when `ai_policy_analyzer` is also `False` and keeps `#clauseGuardCard` accessible when `ai_policy_analyzer` is `True`.
  - Verify `product_audit_log=False`: `ProductStatusLog` rows still get created on status transitions in DB, while `product_detail` suppresses `#status-history-disclosure` and avoids querying logs.
  - Verify SaaS Landing (`/`): renders `"Business Plan"` / `"Plan Negocios"`, shows **Web Push Notifications** disabled on Pro Preview and enabled on Business Preview, omits `"un toque"` / `"1-tap"` / `"one tap"` across EN and ES, renders length-matched *"copy & paste in your favorite marketplace"* phrasing, and omits `initial_policy_check` & `product_audit_log` from landing plan cards.
- **Regression Check:** Update any existing assertions in `tests/test_plan_management.py`, `tests/test_ai_photo_limit_and_landing.py`, or `tests/test_clauseguard_compliance.py` affected by renamed plan/landing copy or new Free Trial defaults (`free-trial` `initial_policy_check=False`), keeping `APP_MODE=saas` and `APP_MODE=storefront` CI gates green.
- **Tier 2 Post-Impl Audit:** Independent `code-reviewer` subagent + live `browser` verification across `1440×900` (above/below fold), `390×844`, `360×800`, and `320×711` in both EN and ES.

---

## 7. Boundaries

- **Always:**
  - Run `ruff check .`, `manage.py check`, `manage.py compile_locales`, and `manage.py test` before requesting review/merge.
  - Keep `prompt_firewall` injection protection active even when `initial_policy_check` is disabled.
  - Keep silent `ProductStatusLog` DB writes intact even when `product_audit_log` UI display is disabled.
  - Maintain `has_feature(org, ...)` fail-closed semantics on plan downgrade while preserving historical `Product.compliance_*` and `ProductStatusLog` rows for lossless upgrades.
- **Ask First:**
  - Merging into `master` or pushing `origin/master` (`AGENTS.md` Rule #1).
  - Adding public landing card rows for internal/secondary feature flags.
- **Never:**
  - Modify any file inside `storefront/`.
  - Rename internal Plan DB slug `shop-team` (would break existing subscriptions and tests).
  - Commit secrets, `.env` files, or workspace screenshots.

---

## 8. Success Criteria

1. SaaS landing preview card shows **"Business Plan"** (EN) / **"Plan Negocios"** (ES) and seeded `shop-team` DB plan defaults use **"Business"** / **"Negocios"**.
2. Zero `"1-tap"`, `"one tap"`, or `"un toque"` strings remain on the SaaS landing page (`/`) in EN or ES; replaced with length-matched *"ready to copy and paste in your favorite marketplace"* / *"listo para copiar y pegar en tu marketplace favorito"* phrasing.
3. Pro Plan preview card on `/` renders **Web Push Notifications** in the disabled (`✕`) section below the dashed divider while Business shows it enabled (`✓`).
4. Both **`initial_policy_check`** and **`product_audit_log`** appear as toggles in `/platform-admin/plans/` & `/platform-admin/organizations/<pk>/`, appear in `/account/`, do **not** clutter public landing plan cards, and strictly gate their runtime/UI behavior as specified (while keeping `prompt_firewall` and silent `ProductStatusLog` DB writes active).
5. `ruff check .`, `manage.py check`, `manage.py compile_locales`, `manage.py test` (100% pass), Tier 2 `code-reviewer`, and 4-viewport live `browser` audit (`1440×900`, `390×844`, `360×800`, `320×711`) all pass with zero errors or overflow.

---

## 9. Resolved Decisions (No Open Questions)

- **Tier naming:** `"Business Plan"` / `"Plan Negocios"` on landing card + update seeded `shop-team` DB name to `"Business"` / `"Negocios"`.
- **`initial_policy_check` disabled behavior & defaults:** Cleanly skip Stage 1 checks and hide compliance UI (`#clauseGuardCard` hidden if `ai_policy_analyzer` is also off); defaults `Free=False`, `Pro=True`, `Business=True`.
- **`product_audit_log` disabled behavior & defaults:** Hide `#status-history-disclosure` UI & skip prefetching while keeping silent `ProductStatusLog` DB recording intact; defaults `Free=False`, `Pro=True`, `Business=True`.
- **Landing cards visibility for new flags:** Plans Dashboard + Organization Overrides + `/account/` only (excluded from public landing cards).
