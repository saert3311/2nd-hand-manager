# PRD: Unified Plan Quota Bar — Direction C, 67% Threshold (Phase 60R)

## 1. Objective & Scope

### Problem Statement
In Phase 60P, workspace quota UI rendered two separate indicators across two surfaces: an active product counter pill (`📦 X / Y`) and an AI fuel gauge (`✨ AI Z%`), duplicated in both the global navbar/mobile drawer (`base.html`: `#navProductQuotaPill`, `#navAiCapacityAlert`, `#mobileDrawerAiGauge`) and the product list (`dashboard.html`: `#saasUsageStrip`, `#dashboardAiGauge`), while the intake screen (`intake.html`) displayed no quota bar at all. On narrow low-DPI Android viewports (`360×800`, `320×711` OPPO A74), navbar quota pills crowd header actions, and solo resellers (Free Trial / Solo Pro) prefer knowing *"how much of my plan is used and can I keep listing?"* without doing mental math across two counters.

### Users & Core Goals
- **Solo Resellers & Workspace Teams (`free-trial`, `solo-pro`, `shop-team`):**
  - See a single calm **"Plan quota · X% used"** (`Cuota del plan · X% usada`) bar in the Product List (`dashboard.html`) always visible so they can check overall plan runway at a glance.
  - Keep **New Product Intake (`intake.html`)** completely clean while `< 67%` used, surfacing the same unified bar as an inline top banner automatically once `>= 67%` used (`<= 33%` left) so users see their runway *before* taking photos.
  - Enjoy an uncluttered global navbar and mobile drawer (`base.html`) with zero duplicate quota pills.
  - Tap/click the unified bar anywhere to navigate directly to `/account/` (`account_dashboard`) for the full Active Products + Monthly AI Capacity breakdown and plan management.
- **Internal Store (`is_unlimited=True`):** Renders nothing — zero visual noise.

---

## 2. Architecture & Design Decisions (Direction C — 67% Threshold)

### Bottleneck Usage Metric (`inventory/services/entitlements_service.py`)
Keep internal quota enforcement (`check_product_quota`, `consume_credits`, `Plan.max_active_products`, `Plan.monthly_ai_credits`, credit weights, and `/account/` detailed cards) **100% unchanged**. Add a derived display layer helper:

- **Constants:**
  - `PLAN_QUOTA_NOTICE_THRESHOLD = 67` (`<= 33%` left)
  - `PLAN_QUOTA_LOW_THRESHOLD = 80` (`<= 20%` left)
- **Helper `compute_plan_quota_metrics(*, active_products_count, max_active_products, ai_credits_balance, monthly_ai_credits)`:**
  - **`plan_quota_products_used_pct`:** `None` if `max_active_products is None`; `100` if `max_active_products <= 0`; `0` if `count <= 0`; `100` if `count >= max_active_products`; otherwise `max(1, min(99, round((count / max_active_products) * 100)))` (prevents false `100%` below cap and false `0%` above 0).
  - **`plan_quota_ai_used_pct`:** `None` if `monthly_ai_credits is None`; `100` if `monthly_ai_credits <= 0`; `0` if `balance >= monthly_ai_credits`; `100` if `balance <= 0`; otherwise `max(1, min(99, round(((monthly_ai_credits - balance) / monthly_ai_credits) * 100)))`.
  - **Bottleneck `% used` (`plan_quota_used_pct`):** Maximum of the active (non-`None`) percentages (`0–100`), or `None` when both limits are unlimited (`plan_quota_level = "unlimited"`).
  - **Bottleneck axis (`plan_quota_bottleneck`):** `None` when unlimited or `0%`; `"both"` if both axes are non-`None` and equal; `"products"` when product quota is strictly tighter; `"ai"` when AI credits quota is strictly tighter.
  - **Visual level (`plan_quota_level`):**
    - `< 67%`: `"normal"` — calm neutral/teal styling (`#dashboardPlanQuotaBar` only).
    - `67%–79%`: `"notice"` — elevated teal highlight (`#dashboardPlanQuotaBar` + `#intakePlanQuotaBar`).
    - `80%–99%`: `"low"` — amber warning + concise bottleneck hint (`Catalog almost full.` / `Monthly AI capacity almost reached.` / `Approaching your plan limit.`).
    - `100%`: `"exhausted"` — rose action state + clear next-step hint (`Catalog full. Mark sold items to free space.` / `Monthly AI limit reached. Manual saving still works.` / `Plan quota reached. Manage your plan or mark sold items.`).
  - **Intake visibility (`show_intake_quota_bar`):** `True` iff `plan_quota_used_pct is not None and plan_quota_used_pct >= 67`.
- **Snapshot integration (`get_entitlement_snapshot`):** Reuses the single `get_active_product_count(organization)` query (preserving the exact 3-query total) and merges `**plan_quota_metrics` while retaining every pre-existing key (`ai_capacity_percent`, `ai_capacity_level`, `estimated_monthly_ai_listings`, `estimated_remaining_ai_listings`).

### UI Surface Changes
1. **Shared Partial (`inventory/templates/inventory/_plan_quota_bar.html`):**
   - Clickable `<a href="{% url 'inventory:account_dashboard' %}">` with `id="{{ quota_bar_id }}"`, `data-quota-level`, `data-quota-bottleneck`, semantic `role="progressbar"` (`aria-valuenow`, `aria-valuemin="0"`, `aria-valuemax="100"`, `aria-label="Plan quota used"`), `tabular-nums`, `min-h-[44px]`, explicit `transition-colors duration-200` (no `transition-all`), WCAG 2.1 AA contrast (`>= 4.5:1`), zero em-dashes, zero `< 12px` micro-fonts, and `min-w-0 max-w-full break-words` OPPO A74 (`320×711` / `360×800`) layout safety.
   - Supports `"compact"` variant (header row beside `New Intake` on `dashboard.html`) and `"banner"` variant (full-width card notice above the form on `intake.html`).
2. **Global Navbar (`inventory/templates/inventory/base.html`):** Remove `#navAiCapacityAlert`, `#navProductQuotaPill`, and `#mobileDrawerAiGauge` + mobile drawer product count pill completely.
3. **Product List (`inventory/templates/inventory/dashboard.html`):** Replace `#saasUsageStrip` / `#dashboardAiGauge` with `{% include "inventory/_plan_quota_bar.html" with quota_bar_id="dashboardPlanQuotaBar" quota_bar_variant="compact" %}` (always rendered for non-unlimited plans).
4. **Intake Form (`inventory/templates/inventory/intake.html`):** Render `{% include "inventory/_plan_quota_bar.html" with quota_bar_id="intakePlanQuotaBar" quota_bar_variant="banner" %}` strictly when `org_entitlements.show_intake_quota_bar` is `True` (`>= 67%` used).

---

## 3. Non-Goals & Constraints
- **Zero Database Schema Changes:** Purely derived from existing `Subscription` + `Product` counts (`makemigrations --check --dry-run` must stay empty).
- **Zero Storefront Edits:** Nothing under `storefront/` is modified.
- **Unchanged `/account/` & `/platform-admin/`:** Detailed Active Products, Monthly AI Capacity (`#accountAiCapacityCard`), Team Seats, credit ledger, and `/platform-admin/` quota controls stay untouched.

---

## 4. Verification & Acceptance Criteria
- [ ] `compute_plan_quota_metrics()` accurately handles `0%`, `1%`, `66%`, `67%`, `79%`, `80%`, `99%`, `100%`, surplus credits, single-axis unlimited, both-unlimited, and bottleneck tie-breaking (`products` / `ai` / `both`).
- [ ] `base.html` renders zero quota pills (`#navProductQuotaPill`, `#navAiCapacityAlert`, `#mobileDrawerAiGauge`).
- [ ] `dashboard.html` renders `#dashboardPlanQuotaBar` at all `%` (`0%–100%`) for limited plans and omits it for `is_unlimited=True`.
- [ ] `intake.html` hides `#intakePlanQuotaBar` at `0%–66%` used and renders it cleanly from `67%–100%` used with zero overflow down to `320×711` and `360×800` in EN & ES.
- [ ] `ruff check .`, `manage.py check` + `check --deploy` (both `storefront` & `saas`), `makemigrations --check --dry-run`, `compile_locales`, full `manage.py test`, and Tier 2 `code-reviewer` + live `browser` audit pass with zero unresolved errors.
