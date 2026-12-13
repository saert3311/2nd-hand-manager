# PRD: Stripe Subscriptions, Parameterized Trials, Internal Plan Migration & Sandbox Billing Test Bench (Wave 1, Phase 61)

- **Module ID:** `stripe-subscriptions-wave1`
- **Phase:** `61`
- **Branch:** `stripe_subscription_trials_setup`
- **Idea Ref:** [stripe-subscriptions-and-trials.md](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/stripe_subscription_trials_setup/docs/ideas/stripe-subscriptions-and-trials.md)
- **Migration:** `0047_stripe_subscriptions_and_trials`

---

## 1. Objective, Problem Statement & Scope

### Problem Statement
`epic-tesla` has a multi-tenant SaaS plan and entitlement engine (`Plan`, `Subscription`, `OrganizationFeatureOverride`, `AICreditLedger`) plus a simplified 3-section conversion landing page (`simplify_saas_landing_page`), but billing fields on `Subscription` (`billing_provider=STRIPE`, `stripe_customer_id`, `stripe_subscription_id`, `stripe_price_id`) are passive placeholders. New signups fall back to a €0 manual `free-trial` plan, Platform Admin cannot configure free-trial lengths/allowances/coupon offers or migrate workspaces between plans without disabling the source plan, and operators have no built-in Sandbox test bench to verify Stripe Checkout, price parity, or webhook handling safely.

We need a production-ready **Wave 1** Stripe subscription engine that:
1. Launches **Basic (Essential)** at **€9.90/mo + 21% Spanish IVA** with a **14-day card-upfront free trial** and a parameterized **20 trial AI credits** cap (non-recharging during trial; full `100` monthly AI credits unlock on the first paid `invoice.paid`).
2. Keeps **Solo Pro (€19.00/mo + IVA)** and **Business (€49.00/mo + IVA)** as direct-pay tiers (`trial_period_days = 0`, still parameterized per plan in Platform Admin) surfaced progressively via `is_active` / `is_public`.
3. Prevents repeat Basic trials across account email changes, `+tag`/dot email aliases, and account deletions via a permanent canonical email-hash ledger (`TrialRedemption`).
4. Grandfathers existing `free-trial` manual workspaces with zero AI credit recharge until they upgrade or are migrated via a standalone Platform Admin **Migrate Workspaces** tool.
5. Provides a Sandbox-locked **Billing Test Bench** (`/platform-admin/billing-lab/`) to validate Plan↔Stripe parity, run real Sandbox Checkouts on an isolated scratch workspace, and inspect persisted `StripeWebhookEvent` logs.

### Scope Boundaries
- **In Scope (Wave 1):**
  - `stripe` Python SDK integration, configuration settings, and `.env.example` documentation.
  - Parameterized per-plan `trial_period_days`, `trial_ai_credits`, `stripe_coupon_id`, and bilingual offer badge copy in Platform Admin (`/platform-admin/plans/`).
  - Stripe-hosted Checkout (`mode="subscription"`, `payment_method_collection="always"`), tax-exclusive fixed **21% Spanish IVA** (`default_tax_rates`), `billing_address_collection="required"`, optional NIF/CIF (`tax_id_collection={"enabled": True}`), and Stripe Discounts (`discounts` coupon offer or `allow_promotion_codes=True`).
  - Stripe Customer Portal for payment method updates, invoices/receipts, cancellations, and plan changes.
  - Signature-verified, idempotent webhook processor + `StripeWebhookEvent` audit log.
  - `PENDING_CHECKOUT` post-email-verification onboarding gate (`/billing/subscribe/`) blocking operational views & AI endpoints until Checkout completes.
  - Standalone Platform Admin **Migrate Workspaces** tool (`migrate_plan_workspaces()`) with `billing_provider=STRIPE` drift protection.
  - Sandbox-locked `/platform-admin/billing-lab/` (read-only parity + webhook inspector in all modes; interactive test checkout/portal/reset strictly locked to `sk_test_...`).
- **Deferred to Wave 2:**
  - Annual billing toggle (`annual_price_eur`, `stripe_annual_price_id`) and independent monthly AI credit-reset cron for annual subscribers.
  - Bidirectional one-click "Push Plan/Price to Stripe" catalog creation/archiving from Platform Admin.
  - Interactive in-app Stripe Test Clock Time-Machine UI (Wave 1 validates trial end & renewals via Stripe Dashboard Simulations + Django automated webhook tests).
- **Non-Goals (Not Doing):**
  - Paid **Stripe Tax** (fixed 21% Spanish IVA Tax Rate is free and sufficient for initial Spanish market launch).
  - No-card free trials (`payment_method_collection="if_required"`).
  - Custom Stripe Elements card forms (Stripe-hosted Checkout handles SCA/3DS, Apple Pay/Google Pay, and ES/EN localization).
  - Per-seat metered/prorated billing (`max_seats` remains flat per tier).
  - Recharging AI credits on legacy `free-trial` workspaces or during `TRIALING`.
  - Any edits to `storefront/` or exposure of billing routes when `IS_SAAS_MODE=False`.

---

## 2. Domain Model & Migration `0047` Design (`inventory/models.py`)

### 2.1 `Plan` Additions
- `trial_period_days`: `PositiveSmallIntegerField(default=0, verbose_name=_("Trial Period (Days)"))` — validated `0..90` (`0` = direct pay, no trial).
- `trial_ai_credits`: `PositiveIntegerField(null=True, blank=True, verbose_name=_("Trial AI Credits"))` — optional capped non-recharging AI credit allowance granted while `TRIALING`; when `None` and `trial_period_days > 0`, falls back to `monthly_ai_credits`.
- `stripe_coupon_id`: `CharField(max_length=120, blank=True, default="", verbose_name=_("Stripe Offer Coupon ID"))` — optional Stripe Coupon ID (e.g. `promo_launch_20`) automatically applied at Checkout (`discounts=[{"coupon": ...}]`).
- `promo_badge_en`: `CharField(max_length=60, blank=True, default="", verbose_name=_("Offer Badge (EN)"))` — optional short display badge (e.g., `"20% OFF first 3 months"`).
- `promo_badge_es`: `CharField(max_length=60, blank=True, default="", verbose_name=_("Offer Badge (ES)"))`.
- Helper methods on `Plan`:
  - `effective_trial_ai_credits` property: returns `int(self.trial_ai_credits)` if `self.trial_ai_credits is not None` else `int(self.monthly_ai_credits)`.
  - `get_localized_promo_badge(lang: str | None = None) -> str`: mirrors `get_localized_name` / `get_localized_description`.

### 2.2 `SubscriptionStatus` & `Subscription` Additions
- Add enum member to `SubscriptionStatus`:
  - `PENDING_CHECKOUT = "pending_checkout", _("Pending Checkout")`
- Add fields to `Subscription`:
  - `trial_end`: `DateTimeField(null=True, blank=True, verbose_name=_("Trial End"))`
  - `cancel_at_period_end`: `BooleanField(default=False, verbose_name=_("Cancel at Period End"))`
  - `has_used_trial`: `BooleanField(default=False, verbose_name=_("Has Used Trial"))`
  - `last_paid_invoice_id`: `CharField(max_length=120, blank=True, default="", verbose_name=_("Last Paid Invoice ID"))` (idempotency guard so duplicate/retried `invoice.paid` events never double-reset AI credits).

### 2.3 New Model: `TrialRedemption`
Permanent anti-abuse ledger that survives `User`/`Organization` deletion and `User.email` changes:
- `email_hash`: `CharField(max_length=64, unique=True, db_index=True)` — SHA-256 hex digest of `canonicalize_email(email)`.
- `organization`: `ForeignKey(Organization, null=True, blank=True, on_delete=models.SET_NULL, related_name="trial_redemptions")`.
- `plan_code`: `CharField(max_length=50, blank=True, default="")`.
- `stripe_customer_id`: `CharField(max_length=120, blank=True, default="")`.
- `stripe_subscription_id`: `CharField(max_length=120, blank=True, default="")`.
- `redeemed_at`: `DateTimeField(auto_now_add=True, db_index=True)`.

### 2.4 New Model: `StripeWebhookEvent`
Idempotent webhook deduplication and Platform Admin diagnostic inspector log:
- `StripeWebhookStatus(models.TextChoices)`: `RECEIVED = "received"`, `PROCESSED = "processed"`, `IGNORED = "ignored"`, `FAILED = "failed"`.
- `event_id`: `CharField(max_length=120, unique=True, db_index=True)`.
- `event_type`: `CharField(max_length=100, db_index=True)`.
- `livemode`: `BooleanField(default=False, db_index=True)`.
- `status`: `CharField(max_length=20, choices=StripeWebhookStatus.choices, default=StripeWebhookStatus.RECEIVED, db_index=True)`.
- `organization`: `ForeignKey(Organization, null=True, blank=True, on_delete=models.SET_NULL, related_name="stripe_webhook_events")`.
- `payload_summary`: `JSONField(default=dict, blank=True)` — stores sanitized operational metadata only (`subscription_id`, `customer_id`, `invoice_id`, `status`, `amount_paid`, `currency`, `plan_code`); **never** stores card details, signatures, or full raw customer PII.
- `error_message`: `TextField(blank=True, default="", max_length=2000)`.
- `received_at`: `DateTimeField(auto_now_add=True, db_index=True)`.
- `processed_at`: `DateTimeField(null=True, blank=True)`.
- Composite index: `models.Index(fields=["status", "-received_at"], name="idx_stripe_evt_status_dt")`.

### 2.5 Idempotent Data Migration (`0047_stripe_subscriptions_and_trials.py`)
1. **Grandfather `free-trial` (existing manual workspaces):**
   - Locate `Plan` with `code="free-trial"`. If present, set `is_default=False`, `is_public=False`, keep `is_active=True` (so existing subscribers remain operational while burning down existing credits with zero recharge). If `monthly_price_eur == Decimal("0.00")` and `name in ("Free Trial", "Basic")`, update display labels to `"Legacy Free Trial"` / `"Prueba Gratis (Legacy)"` so Platform Admin clearly distinguishes legacy €0 workspaces from paid Basic.
2. **Create/Ensure `basic` Plan (Default SaaS Signup Plan):**
   - `get_or_create(code="basic", ...)` with:
     - `name="Basic"`, `name_es="Básico"`
     - `description="Essential workspace with 50 active products and up to ~50 AI listings per month. Includes a 14-day trial with card required."`
     - `description_es="Espacio esencial con 50 productos activos y hasta ~50 anuncios con IA al mes. Incluye prueba de 14 días con tarjeta requerida."`
     - `monthly_price_eur=Decimal("9.90")`
     - `trial_period_days=14`, `trial_ai_credits=20`
     - `max_active_products=50`, `monthly_ai_credits=100`, `max_photos_per_product=10`, `max_ai_photos_per_product=3`, `max_seats=1`
     - `display_order=10`, `is_default=True`, `is_active=True`, `is_public=True`, `is_unlimited=False`
     - Starter `feature_flags` (all `False`) & `DEFAULT_CREDIT_WEIGHTS`.
   - Ensure no other plan has `is_default=True`.
3. **Sync `DEFAULT_PLANS_SPEC` (`entitlements_service.py`):**
   - Include `free-trial` (`is_active=True, is_public=False, is_default=False, trial_period_days=0, trial_ai_credits=None`) and `basic` (`is_default=True, is_active=True, is_public=True, trial_period_days=14, trial_ai_credits=20`), keeping `solo-pro` (`€19.00`, `trial_period_days=0`) and `shop-team` (`€49.00`, `trial_period_days=0`).

---

## 3. Stripe Billing, Trial Anti-Abuse & Webhook Lifecycle (`inventory/services/stripe_service.py`)

### 3.1 Configuration & Environment Seams (`config/settings.py`, `.env.example`)
- `STRIPE_SECRET_KEY`: `os.getenv("STRIPE_SECRET_KEY", "").strip()`
- `STRIPE_PUBLISHABLE_KEY`: `os.getenv("STRIPE_PUBLISHABLE_KEY", "").strip()`
- `STRIPE_WEBHOOK_SECRET`: `os.getenv("STRIPE_WEBHOOK_SECRET", "").strip()`
- `STRIPE_IVA_TAX_RATE_ID`: `os.getenv("STRIPE_IVA_TAX_RATE_ID", "").strip()` (fixed tax-exclusive 21% Spanish IVA `txr_...` created in Stripe Dashboard/CLI)
- `STRIPE_PORTAL_CONFIGURATION_ID`: `os.getenv("STRIPE_PORTAL_CONFIGURATION_ID", "").strip()` (optional explicit Billing Portal configuration ID)
- Helper predicates:
  - `is_stripe_configured() -> bool`: `bool(STRIPE_SECRET_KEY)`
  - `is_stripe_test_mode() -> bool`: `STRIPE_SECRET_KEY.startswith("sk_test_")` (or `rk_test_` restricted test key). Any key starting with `sk_live_` / `rk_live_` returns `False` and hard-locks all Billing Test Bench simulation actions.

### 3.2 Canonical Email Normalization & Trial Eligibility
- `canonicalize_email(email: str) -> str`:
  - Lowercases and trims `email`.
  - Splits `local, domain = email.split("@", 1)`.
  - Strips `+subaddress` tag (`local.split("+", 1)[0]`).
  - For `gmail.com` / `googlemail.com`, normalizes domain to `gmail.com` and strips `.` from `local`.
  - Returns `f"{local}@{domain}"`.
- `hash_trial_email(email: str) -> str`: SHA-256 hex digest of `canonicalize_email(email)`.
- `is_trial_eligible(organization: Organization, email: str, plan: Plan) -> tuple[bool, str]`:
  - Returns `(False, reason)` if `plan.trial_period_days <= 0` or `plan.monthly_price_eur <= 0`.
  - Returns `(False, "org_used")` if `organization.subscription.has_used_trial` is `True`.
  - Returns `(False, "email_used")` if `TrialRedemption.objects.filter(email_hash=hash_trial_email(email)).exists()`.
  - Otherwise returns `(True, "eligible")`.
- `record_trial_redemption(*, organization, email, plan_code, stripe_customer_id="", stripe_subscription_id="")`: `TrialRedemption.objects.get_or_create(email_hash=...)` inside `transaction.atomic()` + sets `sub.has_used_trial = True`.

### 3.3 Checkout Session Creation (`create_checkout_session(...)`)
- Validates `plan.is_active`, `not plan.is_unlimited`, and `bool(plan.stripe_price_id)`.
- Ensures a Stripe `Customer` exists (creates if `sub.stripe_customer_id` is empty, storing `metadata={"organization_id": str(org.pk), "organization_slug": org.slug}`).
- Builds `stripe.checkout.Session.create(...)` parameters:
  - `mode="subscription"`
  - `customer=stripe_customer_id`
  - `line_items=[{"price": plan.stripe_price_id, "quantity": 1}]`
  - `payment_method_collection="always"` (card required upfront)
  - `billing_address_collection="required"`
  - `tax_id_collection={"enabled": True}` (NIF/CIF & EU VAT IDs)
  - `customer_update={"address": "auto", "name": "auto"}`
  - `locale="es"` if active Django language starts with `"es"` else `"en"`
  - `client_reference_id=str(org.pk)`
  - `metadata={"organization_id": str(org.pk), "plan_id": str(plan.pk), "plan_code": plan.code, "grant_trial": "1" if grant_trial else "0"}`
  - `subscription_data`:
    - `metadata={"organization_id": str(org.pk), "plan_code": plan.code}`
    - If `STRIPE_IVA_TAX_RATE_ID`: `"default_tax_rates": [STRIPE_IVA_TAX_RATE_ID]`
    - If `grant_trial` (`plan.trial_period_days > 0` and eligible): `"trial_period_days": int(plan.trial_period_days)`
  - **Discounts Mutual-Exclusivity Rule (Stripe API invariant):**
    - If `plan.stripe_coupon_id`: set `discounts=[{"coupon": plan.stripe_coupon_id}]` (do **not** set `allow_promotion_codes`).
    - Else: set `allow_promotion_codes=True`.
  - `success_url` -> `/billing/success/?session_id={CHECKOUT_SESSION_ID}`
  - `cancel_url` -> `/billing/subscribe/?canceled=1`

### 3.4 Customer Portal Session (`create_portal_session(...)`)
- Requires `sub.stripe_customer_id`.
- Calls `stripe.billing_portal.Session.create(customer=sub.stripe_customer_id, return_url=return_url, ...)` (passing `configuration=STRIPE_PORTAL_CONFIGURATION_ID` if set, and optional `flow_data` when invoked via upgrade deep link).

### 3.5 Webhook Verification & Lifecycle Matrix (`process_stripe_webhook(payload, sig_header)`)
1. Verifies signature via `stripe.Webhook.construct_event(payload, sig_header, settings.STRIPE_WEBHOOK_SECRET)` (raises `ValueError` / `SignatureVerificationError` -> HTTP `400`).
2. **Idempotency Claim:** Inserts `StripeWebhookEvent(event_id=event["id"], ...)` inside `transaction.atomic()`. If `IntegrityError` and existing row has `status == PROCESSED`, returns immediately without side effects (HTTP `200`).
3. **Event Handling Matrix:**
   - **`checkout.session.completed`**:
     - Resolves `Organization` via `metadata.organization_id` / `client_reference_id` / `customer` ID, and target `Plan` via `metadata.plan_code` or `stripe_price_id`.
     - Retrieves Stripe Subscription (`stripe.Subscription.retrieve(sub_id)`) to get authoritative `status`, `trial_end`, `current_period_start/end`, `cancel_at_period_end`.
     - Updates `Subscription`: `billing_provider=STRIPE`, `plan=target_plan`, `stripe_customer_id`, `stripe_subscription_id`, `stripe_price_id`, `status` (`TRIALING` or `ACTIVE`), `trial_end`, `current_period_start`, `current_period_end`, `cancel_at_period_end`.
     - If `status == TRIALING`:
       - Grants `target_plan.effective_trial_ai_credits` (default `20` for Basic) **once** (logs `AICreditLedger(action_key="trial_grant")`), calls `record_trial_redemption(...)` using the workspace Owner's email + Checkout email (`customer_details.email`), and resets `ai_credits_used_period = 0`.
   - **`invoice.paid`**:
     - Guarded by `sub.last_paid_invoice_id == invoice_id` (no-op if already processed).
     - **Critical €0 Trial Invoice Guard:** If `int(invoice.get("amount_paid", 0)) <= 0` and Stripe subscription is `trialing` (or `billing_reason == "subscription_create"` with `amount_paid == 0` during trial), record `last_paid_invoice_id` and **do NOT recharge/unlock `monthly_ai_credits`** — trial workspaces keep only their capped `trial_ai_credits` with zero recharge.
     - For paid invoices (`amount_paid > 0`, or non-trial active renewal/conversion): resets `ai_credits_balance = sub.plan.monthly_ai_credits`, `ai_credits_used_period = 0`, updates `status = ACTIVE`, `last_paid_invoice_id = invoice_id`, and writes `AICreditLedger(action_key="stripe_cycle_reset")`.
   - **`invoice.payment_failed`**:
     - Transitions `Subscription.status = PAST_DUE` (entitlements pause AI/mutation actions until payment recovers in Customer Portal).
   - **`customer.subscription.updated`**:
     - Syncs `status` (`trialing`, `active`, `past_due`, `canceled`, `paused`), `stripe_price_id` (resolves matching `Plan` if user upgraded/downgraded in Portal), `trial_end`, `current_period_start`, `current_period_end`, `cancel_at_period_end`.
     - When transitioning `trialing -> active` via Portal upgrade or trial completion before `invoice.paid` arrives, avoids duplicating credits (credit unlock remains driven by paid `invoice.paid`).
   - **`customer.subscription.deleted`**:
     - Sets `status = CANCELED`, `cancel_at_period_end = False`, `ai_credits_balance = 0` (AI blocked, read-only/export access to existing items retained via `account.html` / dashboard view rules or prompts to re-subscribe).
   - **`customer.subscription.trial_will_end`**:
     - Dispatches a bilingual reminder email (`DEFAULT_FROM_EMAIL` -> Owner email) noting trial end date, upcoming €9.90 + IVA charge, and link to `/account/` / Billing Portal.
4. Marks `StripeWebhookEvent.status = PROCESSED` (or `IGNORED` for unhandled event types, `FAILED` + error message on exception).

---

## 4. Onboarding Gate (`PENDING_CHECKOUT`), Entitlements & Internal Plan Migration

### 4.1 `PENDING_CHECKOUT` State & Workspace Gate (`inventory/permissions.py`, `inventory/views_saas.py`, `inventory/views.py`)
- In `register_view()`: when `default_plan` is paid (`monthly_price_eur > 0`), `get_or_create_subscription(org)` provisions `status=SubscriptionStatus.PENDING_CHECKOUT`, `billing_provider=BillingProvider.STRIPE`, `ai_credits_balance=0`. (Internal Store Tenant #1 and manually created `free-trial` tests keep `ACTIVE`/`TRIALING` behavior unaffected.)
- `is_subscription_active(org, sub)` continues returning `True` strictly for `(TRIALING, ACTIVE)` — so `PENDING_CHECKOUT`, `PAST_DUE`, `CANCELED`, and `PAUSED` automatically return `False` in `has_feature()` and `consume_credits()`.
- New lightweight helper / middleware guard (`require_billing_active(request)` or view gate on `OrganizationContextMiddleware` / `require_active_organization`):
  - Strictly scoped to `IS_SAAS_MODE=True` and non-platform-admin users (`not is_platform_admin(user)`) whose `Subscription.status == PENDING_CHECKOUT` (or `CANCELED` / `PAST_DUE` for checkout/recovery banner).
  - For `PENDING_CHECKOUT`: redirects HTML GET requests on operational routes (`/dashboard/`, `/intake/`, `/products/*`, `/pallets/`, `/providers/`) to `/billing/subscribe/` (`inventory:billing_subscribe`), and returns `HTTP 402` JSON for API/AJAX calls (`/intake/identify/`, `/products/*/generate-ai/`, `/products/*/verify-compliance/`).
  - Always leaves `/billing/*`, `/account/*`, `/logout/`, `/login/`, `/i18n/*`, `/privacy/`, `/terms/`, `/api/feedback/`, and static/media routes accessible.

### 4.2 Legacy `free-trial` Burn-Down & `billing_success` Fallback
- Existing `free-trial` workspaces (`plan.code == "free-trial"`, `billing_provider == MANUAL`) retain `status == TRIALING` (or `ACTIVE`) and burn down their remaining `ai_credits_balance` with **no automatic recharge**. Once credits reach `0` (or at any time), clicking upgrade routes them to `/billing/subscribe/` or Stripe Checkout.
- `/billing/success/?session_id=...` performs a safe server-side `stripe.checkout.Session.retrieve(session_id)` sync *as an immediate UX fallback* if the webhook hasn't arrived yet (using the exact same idempotent sync service as `checkout.session.completed` so page refreshes never double-grant trial credits).

### 4.3 Standalone Internal Plan Migration (`plan_service.py` + `views_platform_plans.py`)
- Add `migrate_plan_workspaces(source_plan: Plan, target_plan: Plan, *, organization_ids: list[int] | None = None, sync_credits: bool = False, detach_stripe: bool = False, acting_user=None) -> dict`:
  - Moves all (or selected) workspaces from `source_plan` to `target_plan` **without** disabling `source_plan`.
  - Validates `target_plan.is_active` and `not target_plan.is_unlimited` and `target_plan.pk != source_plan.pk`.
  - **Stripe Drift Safeguard:** If any targeted `Subscription` has `billing_provider == BillingProvider.STRIPE` and `status in (TRIALING, ACTIVE, PAST_DUE)` and `detach_stripe=False`, raises `PlanValidationError` explaining that active Stripe-billed workspaces must be migrated via Stripe or explicitly detached (`detach_stripe=True` -> sets `billing_provider=MANUAL`, clears `stripe_subscription_id` only after operator confirmation).
  - Optional `sync_credits=True`: updates `ai_credits_balance` to `target_plan.monthly_ai_credits` (or `effective_trial_ai_credits` if `TRIALING`) and writes `AICreditLedger(action_key="plan_migration_sync")`.

---

## 5. Platform Admin Billing Test Bench (`/platform-admin/billing-lab/`)

### 5.1 View & Security (`inventory/views_platform_billing.py`)
All routes protected by `@platform_admin_required` (`403` for non-superadmins) and `404` when `not settings.IS_SAAS_MODE`:
1. **`GET /platform-admin/billing-lab/` (`platform_admin_billing_lab`)**:
   - **Environment Banner:** Clear `SANDBOX (sk_test_...)` vs. `LIVE (sk_live_...)` vs. `NOT CONFIGURED` badge (never prints raw secret keys—only masked prefix + boolean status).
   - **Readiness Checklist:** `STRIPE_SECRET_KEY`, `STRIPE_PUBLISHABLE_KEY`, `STRIPE_WEBHOOK_SECRET`, `STRIPE_IVA_TAX_RATE_ID`, and active public plans count.
   - **Plan↔Stripe Price & Coupon Parity Table:** Shows each active/public plan (`code`, `monthly_price_eur`, `trial_period_days`, `trial_ai_credits`, `stripe_price_id`, `stripe_coupon_id`) + **"Verify with Stripe API"** button (`POST /platform-admin/billing-lab/verify-plans/`).
   - **Sandbox Interactive Panel** *(buttons disabled / HTTP `403` on POST whenever `not is_stripe_test_mode()`)*:
     - Uses an isolated dedicated scratch organization (`slug="stripe-sandbox-lab"`, `is_internal_store=False`, `owner=request.user`) so real tenant data and Tenant #1 are never mutated.
     - **Test Checkout Launcher:** Select any active plan with a `stripe_price_id`, optional checkbox **"Simulate Repeat Trial Email (Force Direct Pay)"**, and click **"Launch Sandbox Checkout"** (`POST /platform-admin/billing-lab/test-checkout/`) -> opens real Stripe Sandbox Checkout (`4242...` test cards).
     - **Open Sandbox Customer Portal** (`POST /platform-admin/billing-lab/test-portal/`) -> opens Stripe Customer Portal for the scratch org.
     - **Reset Sandbox Scratch Workspace** (`POST /platform-admin/billing-lab/reset-sandbox/`) -> clears scratch `Subscription` Stripe IDs/`has_used_trial`, deletes its `TrialRedemption` rows, and resets it to `PENDING_CHECKOUT` so you can re-test fresh trials repeatedly.
     - **Test Card Cheat-Sheet:** Quick reference for `4242...` (success), `4000...0341` (post-trial payment failure), `4000...3184` (3DS), plus Stripe CLI `stripe listen --forward-to localhost:8000/webhooks/stripe/` & Test Clock simulation instructions.
   - **Webhook Event Inspector:** Paginated table (20/page) of persisted `StripeWebhookEvent` rows with status filter (`all | processed | failed | ignored`), event type, livemode badge, organization link, sanitized `payload_summary`, and error message.

---

## 6. URL Routes, Permissions, Env Vars & UI Surfaces

### 6.1 URL Routes (`inventory/urls.py`)
| Method & Path | Route Name | Auth & Guard | Purpose |
|---|---|---|---|
| `POST /webhooks/stripe/` | `inventory:stripe_webhook` | `@csrf_exempt`, `@require_POST`, `IS_SAAS_MODE`, Stripe sig verify | Idempotent Stripe webhook receiver |
| `GET /billing/subscribe/` | `inventory:billing_subscribe` | `@login_required`, `IS_SAAS_MODE` | Plan & Checkout launch gate (`PENDING_CHECKOUT` + upgrades) |
| `POST /billing/checkout/` | `inventory:billing_checkout` | `@login_required`, `@require_POST`, `IS_SAAS_MODE` | Creates Stripe Checkout Session and redirects (`303`) |
| `GET /billing/success/` | `inventory:billing_success` | `@login_required`, `IS_SAAS_MODE` | Post-Checkout confirmation & idempotent fallback sync |
| `POST /billing/portal/` | `inventory:billing_portal` | `@login_required`, `@require_POST`, `IS_SAAS_MODE` | Creates Stripe Customer Portal session and redirects (`303`) |
| `POST /platform-admin/plans/<int:plan_id>/migrate/` | `inventory:platform_admin_plan_migrate` | `@platform_admin_required`, `@require_POST` | Standalone Internal Plan Migration |
| `GET /platform-admin/billing-lab/` | `inventory:platform_admin_billing_lab` | `@platform_admin_required`, `IS_SAAS_MODE` | Billing Test Bench & Webhook Inspector |
| `POST /platform-admin/billing-lab/verify-plans/` | `inventory:platform_admin_billing_verify_plans` | `@platform_admin_required`, `@require_POST`, `IS_SAAS_MODE` | Live Stripe Price & Coupon parity check |
| `POST /platform-admin/billing-lab/test-checkout/` | `inventory:platform_admin_billing_test_checkout` | `@platform_admin_required`, `@require_POST`, `is_stripe_test_mode()` | Sandbox scratch Checkout launcher |
| `POST /platform-admin/billing-lab/test-portal/` | `inventory:platform_admin_billing_test_portal` | `@platform_admin_required`, `@require_POST`, `is_stripe_test_mode()` | Sandbox scratch Portal launcher |
| `POST /platform-admin/billing-lab/reset-sandbox/` | `inventory:platform_admin_billing_reset_sandbox` | `@platform_admin_required`, `@require_POST`, `is_stripe_test_mode()` | Resets scratch workspace & trial redemption |

### 6.2 Environment Variables (`.env.example`)
```dotenv
# Stripe Subscriptions & Trials (APP_MODE=saas)
STRIPE_SECRET_KEY=
STRIPE_PUBLISHABLE_KEY=
STRIPE_WEBHOOK_SECRET=
STRIPE_IVA_TAX_RATE_ID=
STRIPE_PORTAL_CONFIGURATION_ID=
```

### 6.3 UI Surface & Accessibility Requirements
- Read `gemini-frontend-design` before editing templates.
- **Explicit `+ 21% IVA` Tax-Exclusive Disclosure:** Shown clearly on `saas/landing.html`, `saas/billing_subscribe.html`, `inventory/account.html`, and `inventory/_paywall_modal.html`.
- **Offer Badges:** When `plan.get_localized_promo_badge` is set, display a crisp high-contrast offer pill on the plan card in `landing.html` and `billing_subscribe.html`.
- **Repeat-Trial Notice:** If `not is_trial_eligible(...)`, `billing_subscribe.html` clearly tells the user their email/workspace already used a trial and the CTA reads `"Subscribe Now (€9.90/mo + IVA)"` instead of `"Start 14-day trial"`.
- **Account Billing Management (`inventory/account.html`):**
  - Displays trial countdown banner (`TRIALING` -> `"X days remaining in trial · Ends DD/MM"`), `cancel_at_period_end` notice if scheduled to cancel, `PAST_DUE` warning banner, **"Manage Billing & Invoices"** button (`POST /billing/portal/`), and **"Upgrade / Change Plan"** button linking to `/billing/subscribe/`.
- **Upgrade-Aware Paywall Modal (`inventory/templates/inventory/_paywall_modal.html`):**
  - Preserves `FeatureDemandEvent` telemetry while adding a direct CTA (`"Upgrade Plan"` -> `/billing/subscribe/` or Portal) when `IS_SAAS_MODE=True`.
- **OPPO A74 (`360×800` & `320×711`) & Localization:**
  - Zero horizontal overflow, `min-w-0`, `flex-wrap`, `min-h-[44px]` touch targets, `text-base sm:text-sm` inputs, `|unlocalize` on numeric plan form fields (`trial_period_days`, `trial_ai_credits`), native `<dialog>` modals (`#migratePlanModal`), and 100% EN/ES coverage in `locale/es/LC_MESSAGES/django.po`.
