# Simplify AI Usage UX: "AI Listings / Month" + Subtle Visual Fuel Gauge

## Problem Statement
**How might we** communicate and display AI capacity across Rápido Pack's public landing page and authenticated workspace so secondhand sellers understand what their plan includes in **3 seconds with zero credit math**, while keeping our weighted `ai_credits` ledger (`1/1/1/3` in `entitlements_service.py`) intact underneath to stop regeneration spam, Deep Web Search cost spikes, and Free-tier product cycling?

---

## Recommended Direction
Replace customer-facing **"AI credits"** accounting with a pure UX/framing layer built on two principles:

1. **Speak in the seller's native unit (`AI listings / month` / `anuncios con IA / mes`):**
   - Translate `monthly_ai_credits` dynamically via `monthly_ai_credits // (intake_identify + copywriting)` (`= 2` default standard listing workflow):
     - **Free Trial:** `Up to ~50 AI listings / month` (*Hasta ~50 anuncios con IA / mes*)
     - **Pro:** `Up to ~250 AI listings / month` (*Hasta ~250 anuncios con IA / mes*)
     - **Team:** `Up to ~1,000 AI listings / month` (*Hasta ~1,000 anuncios con IA / mes*)
   - Because this number is computed from `Plan.monthly_ai_credits` and `Plan.credit_weights`, adjustments in `/platform-admin/plans/` flow through automatically without duplicating limits.

2. **Show a subtle visual fuel gauge instead of per-click token tickers:**
   - **Landing & Signup (`landing.html`, `register.html`):** Remove the 3-column *Credit Math Clarity Strip* and all `"credits"` / `"cr"` mentions (Hero micro-copy, `#heroPhoneMockup`, Step 1 card, Volume Switcher, Plan cards, `register.html`, and FAQ #2). Replace FAQ #2 with a calm 2-sentence Fair Use explanation.
   - **Sticky Navbar (`base.html`):** Remove the always-on `⚡ 100/100` billing ticker above `20%` remaining capacity. Surface a calm warning pill in the navbar **only when remaining AI capacity reaches `<= 20%`** (amber: low AI capacity) or `0%` (rose: resets on cycle date).
   - **Daily Intake (`/intake/`):** Remove the per-button `#intakeCreditCostPill` (`⚡ 1 cr · N left`) so sellers capture photos and identify items without micro-transaction anxiety.
   - **Dashboard & Account (`/dashboard/`, `/account/`):** Display a compact, subtle **visual fuel gauge** (smooth percentage bar + `~X AI listings remaining`, shifting to amber at `<= 20%`). On `/account/`, pair the gauge with the reset date and a single transparent footnote: *"Based on 1 photo scan + 1 listing draft per item. Extra regenerations, ClauseGuard checks, and Deep AI Web Search draw from the same monthly allowance."*
   - **High-Cost Action Cue & Exhausted State (`product_detail.html`, `entitlement_denied.html`):** Mark Team-tier `AI Web Research` with a subtle non-numeric **`Deep AI`** cue so users know it consumes more capacity. When capacity hits `0%`, display a calm non-technical message showing the reset date and reassuring users that manual editing and inventory management remain 100% unlimited.
   - **Platform Admin (`/platform-admin/`):** Keep exact `ai_credits_balance`, `monthly_ai_credits`, `AICreditLedger`, and `1/1/1/3` `credit_weights` controls 100% unchanged for cost governance and abuse monitoring.

---

## Key Assumptions to Validate

### Must Be True (Dealbreakers)
- [ ] **Sellers understand `"Up to ~50 AI listings / month"` immediately without needing an explainer strip** — *Test via 5-second landing page comprehension checks with Spanish secondhand sellers and monitoring FAQ/support questions post-launch.*
- [ ] **The `<= 20%` low-fuel warning + `"Up to ~N"` framing prevents users from feeling blindsided when hitting `0%`** — *Test by tracking support complaints and upgrade conversions from `entitlement_denied.html` when Free users regenerate repeatedly.*

### Should Be True (Important)
- [ ] **Normal workflows average ~2 internal credits per item** (`1` intake identification + `1` listing draft), making `monthly_ai_credits // 2` an accurate real-world estimate — *Validate using median `ai_credits_used_period / products_created` per org in `/platform-admin/`.*
- [ ] **Hiding per-button `1 cr` badges does not cause a surge in spam regenerations** — *Validate by comparing per-product AI regeneration counts before and after rollout.*

### Might Be True (Nice to Have)
- [ ] **Removing token counters from `/intake/` and the navbar increases activation** (more new signups complete their first AI listing in session 1).

---

## MVP Scope

### In Scope (Pure UX & Framing Layer)
- Derived display helper(s) in `entitlements_service.py` / `views_saas.py` / context processor computing `estimated_monthly_ai_listings`, `estimated_remaining_ai_listings`, and `ai_capacity_percent` (`0..100`) from existing `Plan` / `Subscription` fields.
- Copy & UI updates in:
  - `inventory/templates/saas/landing.html` (remove Credit Math strip; update Hero, `#heroPhoneMockup`, Step 1, Volume Switcher, Plan cards, FAQ #2)
  - `inventory/templates/saas/register.html`
  - `inventory/templates/inventory/base.html` (quiet navbar unless `<= 20%`)
  - `inventory/templates/inventory/dashboard.html` (subtle visual fuel gauge)
  - `inventory/templates/inventory/intake.html` (remove per-click `cr` badge)
  - `inventory/templates/inventory/account.html` (fuel gauge + reset date + 1-line Fair Use note)
  - `inventory/templates/inventory/product_detail.html` (`Deep AI` cue on Web Research) & `inventory/templates/inventory/entitlement_denied.html` / `InsufficientCreditsError` copy
  - Bilingual EN/ES translations (`locale/es/LC_MESSAGES/django.po` + `.mo`) & regression tests.

### Out of Scope
- Changing backend credit deduction math, `AICreditLedger`, `DEFAULT_CREDIT_WEIGHTS` (`1/1/1/3`), or `/platform-admin/` credit controls.
- Any `storefront/` files.

---

## Not Doing (and Why)
- **Not rewriting backend metering to per-product billing** — Keeping `1/1/1/3` weights untouched preserves hard cost protection against regeneration loops and expensive `web_search_research` (`3×`) calls without risking billing regressions.
- **Not adding a "buy extra credits" store or top-up pack** — Reintroduces the exact token/credit mental model we are removing; upgrading plans handles higher volume cleanly.
- **Not showing live per-click deduction numbers in `/intake/` or the navbar** — Micro-transaction tickers create anxiety during fast mobile cataloging; the subtle dashboard/account fuel gauge + `<= 20%` navbar warning gives runway clarity without noise.
- **Not changing Superadmin `/platform-admin/` credit fields** — Operators still need exact credit numbers, overrides, and ledger visibility for cost control.

---

## Open Questions
- **DB-seeded `Plan.description` / `Plan.description_es` text:** Currently `DEFAULT_PLANS_SPEC` (and seeded DB rows from Migration `0038`) contain `"and 100 monthly AI credits"` / `"y 100 créditos de IA al mes"`. Should we update those descriptions via a small data migration so `landing.html` plan cards don't still mention `"credits"` from the DB description field?
- **Dashboard fuel gauge granularity:** Should the subtle gauge on `/dashboard/` show only the visual bar + `%` (or `~X listings left`), leaving the reset date and Fair Use footnote on `/account/`?
