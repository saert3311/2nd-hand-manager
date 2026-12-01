# Spec / PRD: Simplified AI Listings UX & Subtle Visual Fuel Gauge (Phase 60P)

## 1. Objective & Scope

### Problem Statement
Visitors on `landing.html` and active sellers in the workspace currently see token-style **"AI credits"** counters (`"100 monthly AI credits"`, 3-column *Credit Math* explainer strip, `⚡ 100/100` in the sticky navbar, `⚡ 1 cr · 98 left` next to the intake Identify button, and `Monthly AI Credits` in `/account/`). Non-technical secondhand sellers should understand what their plan includes in **3 seconds with zero credit math**, while the existing weighted `ai_credits` ledger (`1/1/1/3` in `entitlements_service.py`) stays intact underneath to guard against regeneration loops, Deep Web Search spikes, and Free-tier product cycling.

### Confirmed Decisions & Requirements

#### 1.1 Pure UX & Framing Layer Over Existing Credit Engine (`entitlements_service.py`, Migration `0040`, `views_saas.py`)
- **Derived Unit (`AI listings / month` / `anuncios con IA / mes`):**
  - `compute_ai_listing_metrics(balance, monthly_credits, credit_weights=None)` computes:
    - `standard_listing_cost = max(1, int(weights.get("intake_identify", 1)) + int(weights.get("copywriting", 1)))` (default `2`)
    - `estimated_monthly_ai_listings = monthly_int // standard_cost` (`None` when unlimited)
    - `estimated_remaining_ai_listings = balance_int // standard_cost` (`None` when unlimited)
    - `ai_capacity_percent`: `None` when unlimited; `0` when `monthly_int <= 0` or `balance_int <= 0`; else `max(1, min(100, round((balance_int / monthly_int) * 100)))`
    - `ai_capacity_level`: `"unlimited"`, `"exhausted"` (`monthly_int <= 0` or `balance_int <= 0`), `"low"` (`pct <= 20`), or `"healthy"` (`pct > 20`)
  - `get_entitlement_snapshot(organization)` merges those 5 keys plus `current_period_end` while preserving all existing keys (`ai_credits_balance`, `monthly_ai_credits`, `ai_credits_used_period`, `credit_weights`) so `/platform-admin/` and billing/ledger logic remain 100% unchanged.
  - `_annotate_landing_plan(plan, active_lang)` attaches `plan.estimated_monthly_ai_listings` using `compute_ai_listing_metrics(plan.monthly_ai_credits, plan.monthly_ai_credits, plan.credit_weights)`.
- **Seeded Plan Copy & Idempotent Data Migration (`0040_update_plan_ai_listings_copy.py`):**
  - Update `DEFAULT_PLANS_SPEC["free-trial"]` description to `"Lightweight, direct tool with 50 active products and up to ~50 AI listings per month."` (ES: `"Herramienta ligera y directa con 50 productos activos y hasta ~50 anuncios con IA al mes."`).
  - Migration `0040` idempotently updates existing `free-trial` rows only when `description` / `description_es` still contain `"100 monthly AI credits"` / `"100 créditos de IA al mes"`.

#### 1.2 Landing & Signup Framing (`landing.html`, `register.html`)
- Delete the 3-column *Credit Math Clarity Strip* from `landing.html`.
- Replace customer-facing `"credits"` / `"cr"` references across Hero micro-copy, `#heroPhoneMockup` (`✨ ~50 / mo`, `✨ AI Listing Ready`), Step 1 cue (`Instant AI`), `#volumeGrowthSection`, Plan `<dl>` (`AI listings / month`), FAQ #2 (*"How much AI is included each month?"*), and `register.html` subtitle with dynamic `estimated_monthly_ai_listings` / **`AI listings / month`** (`anuncios con IA / mes`).

#### 1.3 Workspace Subtle Fuel Gauge & Quiet Navbar (`base.html`, `dashboard.html`, `intake.html`, `account.html`, `product_detail.html`, `entitlement_denied.html`)
- **Sticky Navbar (`base.html`):** Hide the always-on `⚡ balance/monthly` pill when capacity is healthy (`> 20%`). Render `#navAiCapacityAlert` (linking to `/account/`) **only** when `ai_capacity_level` is `"low"` (`<= 20%`, amber) or `"exhausted"` (`0%`, rose). In the mobile drawer, show a subtle visual `%` bar pill linking to `/account/`.
- **Dashboard (`dashboard.html`):** Replace `⚡ balance / monthly credits` in `#saasUsageStrip` with `#dashboardAiGauge` — a compact visual `%` progress bar (`role="progressbar"`, `0–100`, teal/amber/rose) + `%` label linking to `/account/`.
- **Intake (`intake.html`):** Remove `#intakeCreditCostPill` (`⚡ 1 cr · N left`) and its JS DOM update snippet to eliminate per-click anxiety.
- **Account (`/account/`):** Replace `Monthly AI Credits` with `#accountAiCapacityCard` (`Monthly AI Capacity`) displaying `%`, `~remaining / ~monthly AI listings`, visual progress bar, `Resets <date>` when `current_period_end` is set, and a 1-line Fair Use footnote explaining that extra regenerations, ClauseGuard checks, and Deep AI Web Search draw from the same monthly capacity.
- **High-Cost Action & Exhausted State:** Add a subtle non-numeric **`Deep AI`** cue on enabled `Web Research` in `product_detail.html`, and update `entitlement_denied.html` / `InsufficientCreditsError` to calm capacity-reached copy noting that manual editing and inventory tracking remain 100% unlimited plus a link to `/account/`.

---

## 2. Tech Stack & Executable Commands

```powershell
C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\ruff.exe check .
C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\python.exe manage.py check
C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\python.exe manage.py compile_locales
C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run
C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\python.exe manage.py test
```

---

## 3. Project Structure

```text
inventory/
├── migrations/0040_update_plan_ai_listings_copy.py
├── services/entitlements_service.py
├── views_saas.py
└── templates/
    ├── saas/{landing.html,register.html}
    └── inventory/{base.html,dashboard.html,intake.html,account.html,product_detail.html,entitlement_denied.html}
locale/es/LC_MESSAGES/{django.po,django.mo}
tests/{test_entitlements_credits.py,test_saas_auth.py,test_subscriber_account.py,test_plan_management.py,test_mobile_overflow_audit.py}
```

---

## 4. Code Style & UI Constraints
- Pure presentation/derived-metric layer: keep `consume_ai_credits`, `refund_ai_credits`, `grant_credits`, `AICreditLedger`, `DEFAULT_CREDIT_WEIGHTS`, and `/platform-admin/` credit fields unchanged.
- Accessible progressbars (`role="progressbar"`, `aria-valuenow`, `aria-valuemin="0"`, `aria-valuemax="100"`, localized `aria-label`) with WCAG AA `>= 4.5:1` contrast and zero horizontal overflow down to `320×711` (OPPO A74 baseline).

---

## 5. Testing Strategy
- Unit tests for `compute_ai_listing_metrics` (healthy, `1%` low rounding floor, `20%` low boundary, `0%` exhausted, `0/0` zero-cap exhausted, `None` unlimited, custom weights).
- View/template tests across `landing.html`, `register.html`, `base.html`, `dashboard.html`, `intake.html`, `account.html`, `product_detail.html`, `entitlement_denied.html`, and `/platform-admin/` in EN & ES, plus `test_mobile_overflow_audit.py` across `390×844`, `360×800`, and `320×711`.

---

## 6. Boundaries
- **Always:** Preserve backend credit ledger/weights, compile `.mo` catalogs, pass all 5 CLI quality gates + `post-impl-audit` Tier 2 before requesting merge approval.
- **Ask First:** Merging `saas_landing_page_updates` into `master` or changing backend billing/metering rules.
- **Never:** Modify `storefront/` files or remove `/platform-admin/` credit controls.

---

## 7. Success Criteria
- [ ] `landing.html` and `register.html` present AI capacity strictly as `Up to ~N AI listings / month` (`Hasta ~N anuncios con IA / mes`) with zero Credit Math strip.
- [ ] Sticky navbar hides AI alerts above `20%` remaining and surfaces amber/rose `#navAiCapacityAlert` at `<= 20%` / `0%`.
- [ ] `/intake/` omits `#intakeCreditCostPill`; `/dashboard/` renders `#dashboardAiGauge` (`%` bar); `/account/` renders `#accountAiCapacityCard` (`%`, `~listings`, reset date, Fair Use note); `product_detail.html` shows `Deep AI`; `entitlement_denied.html` reassures manual editing is unlimited.
- [ ] Zero horizontal overflow across `390×844`, `360×800`, and `320×711`, and all CLI gates + Tier 2 audit pass 100%.
