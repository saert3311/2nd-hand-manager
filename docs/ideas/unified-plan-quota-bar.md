# Unified Plan Quota Bar (Direction C — 67% Threshold)

## Problem Statement
How might we replace the fragmented product-count (`📦 X/Y`) and AI-credit (`✨ AI Z%`) indicators across `base.html` and `dashboard.html` with a single, calm **"Plan Quota"** `% used` bar on the product list and intake form so solo resellers immediately know whether they can keep listing—while preserving full internal active-product and AI-credit enforcement in `entitlements_service.py`?

## Recommended Direction
Adopt **Direction C (Hybrid Progressive Disclosure)** powered by a bottleneck-driven usage metric (`plan_quota_used_pct = max(active_products_used_pct, ai_credits_used_pct)`), keeping `max_active_products` and `monthly_ai_credits` 100% unchanged internally:

1. **Declutter the Global Navbar (`base.html`):** Remove the duplicate quota pills (`#navProductQuotaPill`, `#navAiCapacityAlert`, and mobile drawer quota strip) from `base.html`, freeing horizontal space on narrow Android viewports (`320×711` / `360×800`).
2. **Product List (`dashboard.html` — Always Visible):** Replace `#saasUsageStrip` (two separate pills) with one compact, clickable `Plan quota · X% used` (`Cuota del plan · X% usada`) bar linking to `/account/` for the detailed Articles + AI breakdown:
   - **`0%–66%` used:** Calm, minimal teal/slate bar — zero alarmism, zero jargon.
   - **`67%–79%` used (`≤ 33%` left):** Elevated informational state giving an early runway heads-up.
   - **`80%–99%` used:** Amber warning state with a concise bottleneck hint (*Catalog nearly full* vs. *Monthly AI capacity nearly reached*).
   - **`100%` used:** Rose action state with clear next-step guidance (*Mark sold items to free space* when catalog-capped vs. *Monthly AI limit reached — manual saving still works* when AI-capped).
3. **Intake Form (`intake.html` — Threshold-Only at `≥ 67%` Used):** Keep `intake.html` completely uncluttered while usage is `< 67%`. Once `plan_quota_used_pct >= 67%` (`≤ 33%` left), automatically surface the same shared `_plan_quota_bar.html` partial at the top of the intake card so users see their runway *before* photographing items—and never hit a surprise `QuotaExceededError` after shooting photos.
4. **Unlimited / Internal Plans (`is_unlimited=True`):** Render nothing (zero visual noise for Tenant #1 / internal store).

## Key Assumptions to Validate
- [ ] **Solo resellers prefer one `% used` bar over raw `X/50` counts on daily screens:** Monitor clicks from the bar to `/account/` and user feedback to confirm users don't miss seeing exact product counts on `dashboard.html`.
- [ ] **67% used (`33%` left) is the right moment to surface the bar on `intake.html`:** Verify that Free Trial users (`50` items / `100` credits) get enough notice (~16 items left) without feeling interrupted during onboarding.
- [ ] **Bottleneck hint at `≥ 80%` prevents "I sold items, why didn't the bar drop?" confusion:** Confirm that naming the tighter limit (`catalog` vs. `AI`) at warning/exhausted levels eliminates ambiguity when the two internal quotas diverge.
- [ ] **Removing navbar pills doesn't create a blind spot on `product_detail.html`:** Confirm users naturally see quota state on `dashboard.html` and `intake.html` during normal listing workflows.

## MVP Scope
**In Scope:**
- Add computed unified quota fields to `get_entitlement_snapshot()` in `inventory/services/entitlements_service.py`:
  - `plan_quota_used_pct` (`0–100`, `max(products_used_pct, ai_used_pct)`)
  - `plan_quota_bottleneck` (`"products" | "ai" | "both" | None`)
  - `plan_quota_level` (`"normal" | "notice" | "low" | "exhausted"` corresponding to `<67`, `67–79`, `80–99`, `100`)
- Create one reusable partial `inventory/templates/inventory/_plan_quota_bar.html` (WCAG 2.1 AA contrast, `role="progressbar"`, `320×711` / `360×800` zero-overflow safe, bilingual EN/ES).
- Render `_plan_quota_bar.html` always on `dashboard.html` (replacing `#saasUsageStrip`) and conditionally (`>= 67%` used) on `intake.html`.
- Remove duplicate quota pills from `base.html` (desktop nav & mobile drawer).
- Keep `/account/` (`account_dashboard.html`) as the full two-quota detail & upgrade view.
- Update affected unit/UI tests and add coverage for the 67% / 80% / 100% thresholds and bottleneck logic.

**Out of Scope:**
- Any changes to internal quota enforcement (`check_product_quota`, `consume_credits`, `Plan` limits, or credit weights).
- Any changes to `/account/` detailed breakdown, `/platform-admin/`, or `storefront/`.

## Not Doing (and Why)
- **Weighted/blended quota math** — A blended score hides a 100% cap on one axis, causing surprise blocks when the bar still reads `< 100%`.
- **Inline tap-to-expand popover/drawer** — Adds JS/mobile-overflow complexity for detail that already lives cleanly one tap away at `/account/`.
- **Keeping a duplicate pill in `base.html` navbar** — Defeats the mobile header decluttering goal on `320×711` / `360×800` Android screens.
- **Showing the bar on `intake.html` below 67% used** — Preserves a fast, distraction-free camera capture flow during normal usage.
- **Per-tenant custom threshold configuration** — Unnecessary complexity before validating the 67% default with real users.

## Open Questions
- When `plan_quota_used_pct` is between `67%` and `79%` (notice state), should the label stay strictly `Plan quota · 72% used` (cleanest) or also show a subtle secondary hint?
- When both `max_active_products` and `monthly_ai_credits` are `100%` exhausted simultaneously (`bottleneck="both"`), confirm the single fallback message (e.g., *"Plan quota reached — manage your plan or mark sold items"*).
