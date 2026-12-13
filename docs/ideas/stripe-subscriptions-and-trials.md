# Stripe Subscriptions, Basic Free Trials & Billing Test Bench

## Problem Statement

How might we turn our SaaS plan and entitlement engine into a self-service Stripe subscription flow—with a card-upfront Basic trial, tax-exclusive 21% Spanish IVA, promotional discounts, internal workspace migration, and a safe Sandbox test bench—without exposing Gemini AI credits to trial abuse or risking live billing drift?

## Recommended Direction

We will ship **Direction A (Wave-1 Revenue Core + Controlled Sandbox Lab)** across two disciplined waves on top of the streamlined `simplify_saas_landing_page` funnel (including Migration `0046_rename_basic_plan_copy.py`, which already updated `free-trial` display copy to Basic/Básico, with the upcoming PRD cleanly separating legacy non-recharging `free-trial` manual workspaces from the new paid `basic` plan so Platform Admin metrics and Internal Plan Migration stay unambiguous).

In **Wave 1**, **Basic (Essential) at €9.90/mo + IVA** replaces the legacy `free-trial` tier for new SaaS signups as the only plan with a Stripe free trial: card required upfront via Stripe-hosted Checkout, a parameterized `trial_period_days` (default `14`) and capped non-recharging `trial_ai_credits` allowance (default `20` credits during `TRIALING`, unlocking full `monthly_ai_credits` only on the first paid `invoice.paid`), and a strict 1-trial-per-canonical-email limit. **Solo Pro (€19/mo + IVA)** and **Business (€49/mo + IVA)** bill immediately (`trial_period_days = 0`), rolled out via Platform Admin `is_active` / `is_public` toggles. Every paid Checkout applies a fixed **21% Spanish IVA** tax-exclusive Stripe Tax Rate, collects required billing address and optional NIF/CIF business tax IDs, and supports **Stripe Discounts** (either a per-plan auto-applied Stripe Coupon offer or a customer-entered Promotion Code box). Existing `free-trial` workspaces stay grandfathered to burn down their remaining AI credits with zero recharge and can self-upgrade via Stripe or be moved using a new standalone **Internal Plan Migration** tool in Platform Admin.

To verify the integration safely before and after launch, Platform Admin gains a **Billing Test Bench** (`/platform-admin/billing-lab/`) hard-locked to Stripe Sandbox (`sk_test_...`) keys for Plan↔Stripe Price parity checks, Sandbox Test Checkout launches on a scratch workspace, and persisted `StripeWebhookEvent` inspection. **Wave 2** then layers on Annual billing (plus a dedicated monthly AI credit-reset scheduler), one-click "Push Plan to Stripe" catalog sync, and an interactive in-app Stripe Test Clock Time-Machine UI.

## Settled Plan, Trial & Billing Parameters (Wave 1)

- **Basic (Essential) Plan (`basic`):** `€9.90/mo` **tax-exclusive (+ 21% Spanish IVA)**, parameterized per plan in Platform Admin: default `trial_period_days = 14`, default `trial_ai_credits = 20` (non-recharging during `TRIALING`; full `monthly_ai_credits` unlocked only upon first paid `invoice.paid`). Paid Basic inherits baseline quotas (`50` active products, `100` monthly AI credits, `10` max photos/product, `3` max AI photos/product, `1` seat, starter feature flags). Card required upfront (`payment_method_collection="always"`).
- **Solo Pro (`€19/mo + IVA`) & Business (`€49/mo + IVA`):** `trial_period_days = 0` (direct pay, no free trial), controlled via Platform Admin `is_active` / `is_public` rollout switches.
- **Repeat-Trial Anti-Abuse (`TrialRedemption`):** Permanent ledger keyed by canonical normalized email hash (stripping `+tag` subaddressing and Gmail dot variations, surviving account email changes and deletions) plus an organization-level trial-used flag. Repeat emails skip the trial and route directly to paid Checkout with a clear UI notice.
- **Post-Email-Verification Onboarding Gate:** After email verification, new workspaces enter a `PENDING_CHECKOUT` state (0 AI credits; dashboard/AI blocked) and land on a dedicated **"Choose Plan & Activate Trial"** launch screen until Checkout completes. Initially displays **Basic (Essential)** and automatically exposes **Solo Pro** / **Business** as they are published in Platform Admin.
- **Tax & Billing Collection:** Fixed tax-exclusive **21% Spanish IVA** Stripe Tax Rate (`default_tax_rates`), `billing_address_collection="required"`, and optional NIF/CIF collection via `tax_id_collection={"enabled": True}`. Explicit `+ 21% IVA` disclosures on landing cards, Checkout launch gate, upgrade modal, and Account page.
- **Discounts & Offers (Wave 1):** Support both customer-entered Promotion Codes (`allow_promotion_codes=True`) and optional per-plan auto-applied Stripe Coupon offers (`stripe_coupon_id` + bilingual offer badge), respecting Stripe's mutual-exclusivity rule (`discounts` vs. `allow_promotion_codes`).
- **Legacy `free-trial` & Standalone Internal Plan Migration:** Existing `free-trial` workspaces burn down remaining AI credits with zero recharge until they upgrade via Stripe or are migrated. Platform Admin gains a standalone **Migrate Workspaces** tool (move selected or all workspaces from Plan A to Plan B without disabling Plan A, optional credit sync, and a mandatory safeguard blocking silent local-only overwrites on active `billing_provider=STRIPE` subscriptions).
- **Billing Test Bench (`/platform-admin/billing-lab/`):** Displays environment mode (`SANDBOX` vs. `LIVE`), webhook secret & IVA Tax Rate readiness checks, Plan↔Stripe Price parity table, Sandbox-only (`sk_test_...`) Test Checkout launcher on a scratch workspace, and a searchable `StripeWebhookEvent` inspector.

## Key Assumptions to Validate

- [ ] **Card-upfront Basic trial converts cold traffic:** Instrument `verify_email_confirm` → `checkout_session_started` → `checkout.session.completed` via Meta Pixel / GTM across the first 50 signups; if Checkout abandonment exceeds ~70%, re-evaluate adding a tiny pre-card demo taste.
- [ ] **Tax-exclusive (+ 21% IVA) pricing avoids Checkout sticker shock:** Show `+ 21% IVA` clearly before Checkout and monitor Checkout drop-off on the tax breakdown screen.
- [ ] **Parameterized `trial_ai_credits = 20` balances Gemini cost protection and activation:** Track average credits consumed by trialing Basic workspaces before conversion vs. cancellation and tune `trial_ai_credits` in Platform Admin without code changes.
- [ ] **Canonical email-hash ledger stops repeat Basic trial farming:** Verify via automated tests and Sandbox runs that Gmail `+tag`/dot aliases, account email updates, and deleted/re-created accounts cannot claim a second free trial.
- [ ] **Stripe remains the single source of truth for paid tenants:** Confirm that Internal Plan Migration blocks silent local-only overwrites on active `billing_provider=STRIPE` workspaces and webhook replay stays idempotent.

## MVP Scope

### Wave 1 — Revenue Core (In Scope)
1. **Plan Catalog, Trial & Offer Configuration (`Plan` + `/platform-admin/plans/`):** Add `trial_period_days`, `trial_ai_credits`, `stripe_coupon_id`, bilingual offer badge text, and one-click **"Verify Stripe Price"** parity validation (currency = `eur`, interval = `month`, amount & active status).
2. **Trial Ledger, Onboarding Gate & Webhook Engine (`Subscription`, `TrialRedemption`, `StripeWebhookEvent`):** Track `trial_end`, `cancel_at_period_end`, `PENDING_CHECKOUT` gate, permanent normalized email-hash ledger, and signature-verified idempotent handlers for `checkout.session.completed`, `customer.subscription.created/updated/deleted`, `customer.subscription.trial_will_end`, `invoice.paid` (unlocking/resetting full `monthly_ai_credits` only on paid cycles), and `invoice.payment_failed` (`past_due`).
3. **Self-Service Checkout, 21% IVA, Discounts & Customer Portal:** Stripe-hosted Checkout (`mode="subscription"`, card upfront, 21% IVA `default_tax_rates`, `billing_address_collection="required"`, `tax_id_collection={"enabled": True}`, `discounts` or `allow_promotion_codes`), Stripe Customer Portal (`trial_update_behavior` configured), and upgrade-aware CTAs/trial countdown across `landing.html`, `account.html`, and `_paywall_modal.html`.
4. **Legacy `free-trial` Burn-Down & Standalone Internal Plan Migration:** Zero-recharge burn-down for existing `free-trial` tenants plus Platform Admin **Migrate Workspaces** tool between any active plans with `billing_provider=STRIPE` drift protection.
5. **Sandbox-Locked Billing Test Bench (`/platform-admin/billing-lab/`):** Environment & readiness check, Plan↔Stripe Price parity check, Sandbox-only Test Checkout launcher, and persisted `StripeWebhookEvent` log inspector.

### Wave 2 — Optimization & Automation (Deferred)
- Annual billing toggle (`annual_price_eur`, `stripe_annual_price_id`) + independent monthly AI credit-reset scheduler for annual subscriptions.
- Bidirectional one-click "Push Plan/Price to Stripe" catalog sync from Platform Admin.
- Interactive in-app Stripe Test Clock Time-Machine UI (Wave 1 verifies trial expiry and renewals via Stripe Dashboard Simulations + Django automated webhook tests).

## Not Doing (and Why)

- **Paid Stripe Tax (automated global VAT/OSS)** — A fixed 21% Spanish IVA Tax Rate is free and covers the initial Spanish reseller market without per-transaction fees; Stripe Tax can be enabled later via settings.
- **No-card free trials (`payment_method_collection="if_required"`)** — Card upfront plus capped `trial_ai_credits` directly prevents multi-account Gemini API drain and avoids pause/resume collection edge cases.
- **Custom Stripe Elements payment forms** — Stripe-hosted Checkout provides SCA/3DS, Apple Pay/Google Pay, NIF/VAT collection, and ES/EN localization out of the box with zero PCI scope.
- **Per-seat metered/prorated billing** — Flat tier seat caps (`max_seats`) are already enforced and keep billing predictable for small shops.
- **Recharging AI credits on legacy `free-trial` or during Basic `TRIALING`** — Protects unit economics and gives users a clear reason to convert to paid Basic or upgrade.

## Resolved Decisions

1. **Branch Base:** Build directly on `simplify_saas_landing_page` (already aligned with the simplified 3-section landing and `/register/` flow).
2. **Trial Length & Credit Cap:** `14` days and `20` trial credits by default on Basic, both parameterized per plan in Platform Admin so they can be tuned without code changes.
3. **Basic (€9.90/mo + IVA) Baseline Quotas:** Inherits the current starter baseline (`50` active products, `100` monthly AI credits post-trial, `10` max photos/product, `3` max AI photos/product, `1` seat, starter feature flags).
4. **Initial Public Offering:** Launch with **Basic (Essential)** visible on the post-verification Checkout gate and landing page, automatically surfacing **Solo Pro** and **Business** once enabled in Platform Admin.
