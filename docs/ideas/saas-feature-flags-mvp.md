# Rápido Pack SaaS MVP — Feature Flags, Multi-Tenancy & AI Credit Engine

## Problem Statement
**How might we** turn this single-store secondhand staging hub into a secure, multi-tenant, feature-flagged SaaS MVP that validates which AI and inventory capabilities resellers and small shops will actually pay for — while running from one unified codebase, protecting AI unit costs, and keeping the physical store completely isolated and unaffected?

## Recommended Direction
Build a **Single-Codebase, Twin-Deployment SaaS (Direction B)** controlled by `APP_MODE` (`storefront` vs. `saas`, plus optional host-routing guard): the exact same Git repository, Django migrations, and Docker image power both the physical store deployment (`APP_MODE=storefront`, full public storefront + Tenant #1 with all features unlocked) and the SaaS deployment on **`rapidopack.es`** (`APP_MODE=saas`, focused landing/signup page at `/`, zero physical store storefront/address/GTM leakage, isolated **PostgreSQL** database, separate OCI media prefix, and a separate `GEMINI_API_KEY` with its own hard budget cap).

Inside the app, every user belongs to an **`Organization` (Workspace)** with a hard role boundary between **Platform Superadmin (you)** and **Tenant Owner / Assistant (your clients)**. Access is governed by a decoupled **Entitlements Engine** combining three controls:
1. **Boolean Feature Flags** (Inventory/Pallets & Providers, AI Pricing Suggestions, AI Web Search Grounding, ClauseGuard AI Policy Analyzer, Marketplace Sync Tracking, Team Assistants),
2. **Hard Capacity Limits** (base **50 active products** per account, max photos/product, max seats), and
3. **A Unified, Parameterized Monthly AI Credit Wallet** (atomic DB deductions where **1 credit = core intake identification** and **1 credit = AI copywriting**, with configurable weights for premium AI actions like Web Search Grounding and Targeted ClauseGuard Policy Scan, and per-user/per-organization credit allowances adjustable directly in the Platform Superadmin Dashboard).

Because the 30–60 day goal is validating willingness to pay with 5–25 beta testers, disabled premium features remain **visible as locked/blurred affordances** that log a `FeatureDemandEvent` on click and show an upgrade/beta-request prompt — turning the Platform Superadmin Dashboard into both a client control plane and a live demand radar. Transactional emails (email verification and password resets) use **Mailjet**, and billing stays cleanly decoupled via nullable Stripe fields on `Subscription` so Stripe Checkout and Webhooks drop into the exact same entitlement engine later without rewriting views.

## Confirmed Architecture & Product Decisions

| Dimension | Confirmed Decision |
|---|---|
| **Deployment Topology** | **Direction B:** Single codebase & Docker image, twin isolated deployments via `APP_MODE` (`storefront` vs. `saas`) |
| **SaaS Brand & Domain** | **Rápido Pack** on **`rapidopack.es`** (`APP_MODE=saas`: landing + registration + app-only; physical store storefront restricted to store domain) |
| **Target Beta Customers** | Both solo resellers (1-seat `Organization`) and small shops (`Owner` + `Assistants`), unified under one `Organization` model with admin-assisted team onboarding in MVP |
| **Base Inventory Cap** | **50 active products** (`max_active_products = 50`) on the base/free tier, parameterized per plan and overridable per organization |
| **AI Credit Model** | Unified **AI Credit Wallet**: `1 credit` = core intake identification, `1 credit` = AI copywriting, higher configurable weights for Web Search Grounding / ClauseGuard AI; **all credit allowances parameterized per user/organization** in Superadmin |
| **Feature Gating UX** | **Visible locked/blurred premium features** (AI Pricing, Web Search, ClauseGuard AI, Pallets/Providers) logging `FeatureDemandEvent` telemetry on click |
| **Transactional Email** | **Mailjet** backend for email verification & password resets on the SaaS deployment (with console/locmem fallback in local dev & tests) |
| **SaaS Database** | **PostgreSQL** via `DATABASE_URL` for the isolated SaaS container, completely separated from the physical store database |
| **Security & Billing Seam** | Zero-trust tenant QuerySet scoping + hardened prompt-injection firewall + Turnstile signup + nullable Stripe fields on `Subscription` |

## Key Assumptions to Validate
- [ ] **Core workflow is a weekly painkiller, not a one-time demo** — track 5–25 beta testers over 30 days; target >=40% creating >=5 products in week 2+.
- [ ] **Beta testers understand and accept a unified, parameterized AI Credit Wallet** — monitor credit burn rates (starting from the baseline 1 intake + 1 copywriting allocation and tuning per-user overrides as needed) and interview the first 5 testers who hit their cap.
- [ ] **Locked-feature clicks reflect real willingness to pay** — rank `FeatureDemandEvent` clicks per feature (`ai_pricing`, `ai_policy_analyzer`, `ai_web_search`, `inventory_pallets`) and offer manual paid/beta unlocks to testers who click >=2 times to test conversion.
- [ ] **Multi-tenant isolation & prompt-injection defenses hold under adversarial use** — pass automated cross-tenant IDOR tests on every endpoint plus an adversarial prompt-injection suite (notes, clarifications, visual/compliance-bypass payloads, concurrent credit double-spend) before opening public signup.
- [ ] **Turnstile + Mailjet email verification stops free-tier credit farming** — monitor signup-to-verified ratio and credit usage per IP/email domain during beta; keep a `REQUIRE_ADMIN_APPROVAL` toggle ready if abuse appears.

## MVP Scope

### 1. Twin-Domain & `APP_MODE` Runtime ([config/settings.py](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/saas_feature_flags_mvp/config/settings.py), [config/urls.py](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/saas_feature_flags_mvp/config/urls.py))
- `APP_MODE=storefront` (physical store deployment): preserves full `storefront` + `inventory` routes and Tenant #1 behavior with zero regressions.
- `APP_MODE=saas` (`rapidopack.es`): swaps root `/` to a lean, bilingual **Rápido Pack SaaS Landing + Signup CTA** (redirecting authenticated users to `/dashboard/`), returns `404` on physical storefront routes (`/tienda/`, `/como-comprar/`, `/go/whatsapp/`), suppresses store-specific `GTM_CONTAINER_ID`, physical store address, and storefront navbar links, and wires PostgreSQL (`DATABASE_URL`) + **Mailjet** transactional email settings.

### 2. Multi-Tenancy, Registration & Auth Separation ([inventory/models.py](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/saas_feature_flags_mvp/inventory/models.py), [inventory/permissions.py](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/saas_feature_flags_mvp/inventory/permissions.py))
- `Organization` + `OrganizationMembership` (`owner`, `assistant`); non-null `organization` FK on `Product`, `Pallet`, `Provider`, `IntakeBatchSession`, and `ProductClarification` (via product), plus tenant-prefixed OCI upload paths (`tenants/<org_id>/products/...`).
- Centralized `for_organization(org)` QuerySet scoping + middleware resolving `request.organization` to prevent cross-tenant IDOR across every view, search, and ZIP export.
- Strict separation between **Platform Superadmin** (`is_platform_admin` / `is_superuser`) and **Tenant Owner** (`org_role=owner`) so SaaS customers can *never* access Django Admin, `DatabaseBackupLog`, global `AIPromptConfiguration`, or other tenants' records.
- Self-serve registration (`/register/`) with Cloudflare Turnstile, Mailjet email verification token, password reset flow, and automatic 1-seat `Organization` provisioning on the base tier (50 active products, parameterized starter AI credits, optional `REQUIRE_ADMIN_APPROVAL` env flag).

### 3. Entitlements, Parameterized AI Credits & Stripe Seam
- `Plan` (seeded tiers with configurable boolean flags, `max_active_products=50` base cap, and default AI credits), `Subscription` (with Stripe-ready nullable fields: `billing_provider`, `stripe_customer_id`, `stripe_subscription_id`, `stripe_price_id`, `status`, `current_period_start`, `current_period_end`), and `OrganizationFeatureOverride` (per-client feature flag and numeric/credit overrides).
- `AICreditLedger` / atomic balance enforcement (`select_for_update` / conditional `F()` updates) with parameterized action weights (`1` credit for core intake identification, `1` credit for AI copywriting, higher configurable weights for Web Search Grounding and Targeted ClauseGuard Policy Check) and per-user/org credit adjustments in the Superadmin Dashboard.
- Single `entitlements` service (`has_feature`, `get_limit`, `consume_credits`, `remaining_credits`) enforced server-side in views and reflected cleanly in templates.

### 4. Visible Locked-Feature Telemetry & Platform Superadmin Dashboard
- Locked/blurred UI states for gated capabilities (AI Pricing Suggestions, ClauseGuard AI Policy Check, Web Search Grounding toggle, Pallets & Providers ROI tab) that log `FeatureDemandEvent(organization, user, feature_key, created_at)` and present an upgrade/beta-request drawer.
- Dedicated **Platform Superadmin Dashboard** (`/platform-admin/`) to manage tenants and users, view active product usage and AI credit burn, adjust parameterized AI credits and active product limits per user/organization, toggle individual feature flags, assign plans, attach Assistant seats for pilot shops, inspect `FeatureDemandEvent` demand rankings, review flagged prompt-injection attempts, and suspend/reactivate accounts.

### 5. Hardened AI Prompt-Injection Firewall ([inventory/services/ai_service.py](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/saas_feature_flags_mvp/inventory/services/ai_service.py))
- Move `identify_intake_product` to Gemini's native `system_instruction` parameter and replace case-sensitive tag stripping with case-insensitive `_strip_xml_tag`.
- Fence **all** untrusted text (`raw_note`, `search_hint`, AND `ProductClarification.question` / `.answer`) inside explicit data tags with tighter character and item caps.
- Add explicit anti-visual-injection instructions (*ignore directives embedded inside uploaded photos*) and enforce **Stage 1 deterministic ClauseGuard lexical blocks as non-overridable** by the LLM's `compliance_passed` output.
- Enforce per-user burst rate-limiting (`AI_RATE_LIMIT_*`) and log suspicious prompt-injection patterns to the Superadmin Abuse Feed.

## Not Doing (and Why)
- **Live Stripe Checkout, Customer Portal, and Webhook handlers** — Premature before validating which tiers, credit packs, and feature bundles testers actually pay for; we keep only the clean `Subscription` schema and entitlement boundary so Stripe drops in cleanly post-beta.
- **Multi-tenant public storefronts / custom customer domains** — Public storefront stays restricted to the physical store (`APP_MODE=storefront`). Multi-tenant public catalogs add heavy SEO, content moderation, and per-tenant RGPD/LSSI legal complexity without testing core AI staging value.
- **Self-serve team invitation emails & seat-billing UI** — The `Organization` + `assistant` schema supports multi-seat shops from day 1, while Superadmin-assisted assistant provisioning covers 5–25 beta users in seconds and saves ~35% of MVP engineering time.
- **Per-tenant custom `AIPromptConfiguration` editing** — Allowing untrusted users to edit raw system prompts introduces prompt-injection and support risks; keep prompts centrally tuned in MVP.
- **Full multi-page SaaS marketing website / blog / CMS** — One focused bilingual landing page at `/` on `rapidopack.es` with value proposition, plan comparison, and signup CTA is sufficient for beta validation.
- **Self-serve GDPR account-deletion portal** — Beta offboarding can be handled safely via a Superadmin "Delete Tenant + Purge OCI Photos" action (reusing Phase 45's OCI cleanup service) rather than building a self-serve offboarding flow first.

## Next Steps
1. **Step 2 — Specification & PRD:** Author `docs/prds/PRD-saas-feature-flags-mvp.md` and update `SPEC.md` with exact schema, URL routes, `APP_MODE` behavior, Mailjet/PostgreSQL env contracts, entitlement keys, and security invariants.
2. **Step 3 — Implementation Plan & Tasks:** Break down vertical slices into `tasks/plan.md` and `tasks/todo.md`.
