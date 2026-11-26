# PRD: Rápido Pack SaaS MVP — Multi-Tenancy, Feature Flags, Parameterized AI Credits & Prompt Firewall (Phase 60)

## 1. Objective, Capability Map & Explicit Assumptions

### Problem Statement
**2ndHand Staging Hub** currently operates as a single-tenant application built for one physical secondhand store (**Rápido Pack**), where every authenticated user shares the same catalog, `StorefrontConfiguration` is a `pk=1` singleton, store managers are equated with Django `is_staff`/`is_superuser`, and AI consumption has no per-client credit accounting or multi-tenant abuse boundaries.

To validate **Rápido Pack** as a commercial SaaS product (`rapidopack.es`) with 5–25 beta testers (both solo resellers and small secondhand/liquidation shops) without jeopardizing live store operations or leaking customer data across accounts, we need a unified, multi-tenant, feature-flagged architecture running from a **single codebase and Docker image** (`Direction B: APP_MODE Twin Deployment`).

### Solution Overview (`APP_MODE` Twin Deployment)
- **`APP_MODE=storefront`** (Physical store deployment — default when unset): Preserves the existing public storefront (`/`, `/tienda/`, `/como-comprar/`, `/go/whatsapp/`) and internal staging hub for **Tenant #1 (`Rápido Pack`)** with all features unlocked and zero regressions.
- **`APP_MODE=saas`** (SaaS deployment on `rapidopack.es`): Serves a lean bilingual SaaS landing page at `/`, Turnstile-protected registration (`/register/`), Mailjet email verification, password reset flows, strict `404` isolation on physical storefront routes, suppression of store-specific `GTM_CONTAINER_ID` and physical store address/navbar links, isolated **PostgreSQL** (`DATABASE_URL`), tenant-prefixed OCI object storage (`tenants/<org_id>/products/...`), and an independent `GEMINI_API_KEY` with a hard budget cap.
- **Entitlements & Parameterized AI Credits:** Every tenant is modeled as an `Organization` (1-seat for solo resellers, multi-seat for shops) governed by a centralized `entitlements_service` combining boolean feature flags, hard capacity caps (base `max_active_products = 50`), and an atomic monthly **AI Credit Wallet** (`1` credit = core intake identification, `1` credit = AI copywriting, configurable weights for premium actions, and per-organization credit overrides tunable in `/platform-admin/`).
- **Visible Paywall Demand Telemetry & Stripe Seam:** Disabled premium features remain visible as locked/blurred affordances that record `FeatureDemandEvent` telemetry on click. Billing stays cleanly decoupled via nullable Stripe fields on `Subscription`.

### Capability Map (Phase 0 Decomposition)

| Module ID | Responsibility | Depends On |
|---|---|---|
| `ai-prompt-firewall` | Hardened `prompt_firewall.py` + `ai_service.py` defenses, native `system_instruction` in `identify_intake_product`, case-insensitive XML tag stripping, fenced `ProductClarification` Q&A/notes, anti-visual-injection directive, non-overridable Stage 1 ClauseGuard lexical blocks, per-user burst rate-limiting, `PromptAbuseLog` model | — |
| `tenant-core` | `Organization` + `OrganizationMembership` (`owner`, `manager`, `assistant`), `for_organization(org)` QuerySet scoping, `OrganizationContextMiddleware` (`request.organization`), per-org `UniqueConstraint`s on `Pallet(organization, number)` and `Provider(organization, name)` / `(organization, slug)`, tenant-scoped Web Push (`push_service.py`), `IntakeBatchSession.organization`, `context_processors.notifications` scoping, `tenants/<org_id>/products/%Y/%m/` OCI media paths, `psycopg[binary]` + `UnaccentIContains.as_postgresql` (`translate(LOWER(...))` without requiring PostgreSQL `SUPERUSER`), and `APP_MODE` routing (`config/urls.py` & `config/urls_saas.py`) | — |
| `entitlements-credits` | `Plan`, Stripe-ready `Subscription` seam (`billing_provider`, `stripe_customer_id`, `stripe_subscription_id`, `stripe_price_id`, `status`, `current_period_start`, `current_period_end`), `OrganizationFeatureOverride`, `AICreditLedger` + atomic credit wallet (`select_for_update` / conditional `F()` balance updates, automatic rollback/refund on `AIServiceError`), parameterized credit weights (`intake_identify = 1`, `copywriting = 1`, `verify_compliance = 1`, `web_search_research = 3`), `max_active_products = 50` base cap (`is_deleted=False, is_sold=False`), and `entitlements_service.py` (`has_feature`, `get_limit`, `consume_credits`, `refund_credits`, `remaining_credits`) | `tenant-core` |
| `saas-identity` | Bilingual SaaS landing page at `GET /` on `APP_MODE=saas` (returning HTTP `200 OK` so Docker `HEALTHCHECK` passes, with authenticated redirect or prominent CTA to `/dashboard/`), Turnstile-protected `/register/`, Mailjet email verification (`/verify-email/<uidb64>/<token>/`, resend endpoint), password reset views (`/password-reset/...`), `REQUIRE_ADMIN_APPROVAL` env toggle, strict `is_platform_admin` (`is_superuser`/`is_staff`) vs. Tenant `Owner` (`is_staff=False`) separation so SaaS clients can never access `/admin/` or `/platform-admin/`, and automatic 1-seat `Organization` + base `Subscription` + seeded walk-in `Provider` provisioning | `tenant-core`, `entitlements-credits` |
| `superadmin-paywall` | Visible locked/blurred UI states for gated features (`ai_pricing`, `ai_web_search`, `ai_policy_analyzer`, `inventory_pallets`, `team_assistants`) logging `FeatureDemandEvent(organization, user, feature_key, source_view, created_at)` and opening an accessible upgrade/beta-request modal; plus the dedicated **Platform Superadmin Dashboard** (`/platform-admin/`) to manage tenants/users, inspect active products & AI credit usage, adjust parameterized AI credit allowances/top-ups and active product limits per organization, toggle individual feature flags, assign plans, attach Assistant accounts for pilot shops, view `FeatureDemandEvent` demand rankings, inspect `PromptAbuseLog` alerts, and suspend/reactivate accounts | `ai-prompt-firewall`, `entitlements-credits`, `saas-identity` |

**Build Order:** `ai-prompt-firewall`, `tenant-core` → `entitlements-credits` → `saas-identity` → `superadmin-paywall`

### Explicit Assumptions
1. `APP_MODE` defaults to `"storefront"` when unset so existing tests, dev environments, and the live store container have zero behavior changes unless `APP_MODE=saas` is set.
2. Base starter plan (`free-trial`) defaults to `max_active_products = 50` (counting non-deleted, non-sold items) and `monthly_ai_credits = 100` (50 × [1 intake + 1 copywriting]), with every organization's credit balance, monthly allowance, action weights, and product limit individually parameterized and overridable in `/platform-admin/`.
3. Default base plan unlocks core intake, basic AI identification (suppressing MSRP/resale price estimates when `ai_pricing=False`), standard AI copywriting, clarifications, and marketplace links, while rendering `ai_pricing`, `ai_web_search`, `ai_policy_analyzer` (Stage 2 AI verification & detailed matrix; deterministic Stage 1 safety remains active internally), `inventory_pallets`, and `team_assistants` as visible locked features to measure beta willingness to pay.
4. Failed Gemini API calls never consume credits (atomic credit reservation + rollback/refund on `AIServiceError`).
5. Mailjet uses Django's built-in SMTP backend (`in-v3.mailjet.com:587` with TLS via `MAILJET_API_KEY` / `MAILJET_SECRET_KEY` and `DEFAULT_FROM_EMAIL`), falling back automatically to console/locmem backends in `DEBUG`/`IS_TESTING`.
6. PostgreSQL accent-insensitive search uses native SQL `translate(LOWER(...))` inside `UnaccentIContains.as_postgresql` so managed Postgres instances (e.g., Supabase) work without `SUPERUSER` extension privileges.

---

## 2. Tech Stack & Dependencies

- **Language / Runtime:** Python 3.13+
- **Web Framework:** Django 5.2 (`inventory`, `storefront`, `config`)
- **Database:**
  - **SaaS Deployment (`APP_MODE=saas`):** PostgreSQL configured via `DATABASE_URL`, powered by `dj-database-url` and `psycopg[binary]>=3.2.0,<4.0.0` (added to `requirements.txt` and `requirements-dev.txt`).
  - **Physical Store (`APP_MODE=storefront`) & Fast Unit Tests:** SQLite (WAL mode) retained with full query parity.
- **Transactional Email:** **Mailjet** SMTP relay (`in-v3.mailjet.com:587`, TLS) via `MAILJET_API_KEY`, `MAILJET_SECRET_KEY`, and `DEFAULT_FROM_EMAIL`; automatic `console` / `locmem` fallback in `DEBUG` or `IS_TESTING`.
- **Cloud Object Storage:** Oracle Cloud Infrastructure (OCI) Object Storage (`django-storages[boto3]`) with tenant-scoped prefixes (`tenants/<org_id>/products/%Y/%m/`).
- **AI Integration:** Google Gemini API (`google-genai`) with isolated `GEMINI_API_KEY` per deployment.
- **Bot & Abuse Protection:** Cloudflare Turnstile (`turnstile_service.py`) on `/login/` and `/register/`, plus cache-backed rate limiting.
- **Frontend / Styling:** Django Templates + Tailwind CSS + Vanilla JavaScript (strictly compliant with OPPO A74 `360×800` & `320×711` low-DPI mobile viewports).
- **Localization:** Bilingual (`es` / `en`) via Django `i18n` and `polib` (`python manage.py compile_locales`).

---

## 3. Executable Commands (Windows PowerShell)

```powershell
# 1. Lint & Style Check (Ruff)
.venv\Scripts\ruff.exe check .

# 2. Django System Check
.venv\Scripts\python.exe manage.py check

# 3. Create & Apply Database Migrations
.venv\Scripts\python.exe manage.py makemigrations
.venv\Scripts\python.exe manage.py migrate

# 4. Seed Default SaaS Plans & Backfill Tenant #1
.venv\Scripts\python.exe manage.py seed_saas_plans

# 5. Compile Bilingual Translation Catalogs (.po -> .mo)
.venv\Scripts\python.exe manage.py compile_locales

# 6. Run Targeted SaaS MVP Test Suites
.venv\Scripts\python.exe manage.py test tests.test_tenant_isolation tests.test_entitlements_credits tests.test_prompt_firewall tests.test_saas_auth tests.test_platform_admin

# 7. Run Full Automated Test Suite
.venv\Scripts\python.exe manage.py test
```

---

## 4. Project Structure

```text
epic-tesla/
├── requirements.txt                           # Add psycopg[binary]>=3.2.0,<4.0.0
├── requirements-dev.txt
├── .env.example                               # Document APP_MODE, SAAS_HOSTS, MAILJET_*, REQUIRE_ADMIN_APPROVAL, etc.
├── config/
│   ├── settings.py                            # APP_MODE, SAAS_HOSTS, Mailjet SMTP, AI credit weight defaults
│   ├── urls.py                                # Conditional root URLs based on APP_MODE
│   └── urls_saas.py                           # Dedicated SaaS URLConf (APP_MODE=saas; excludes storefront routes)
├── inventory/
│   ├── models.py                              # Organization, Membership, Plan, Subscription, Overrides, Ledger, Demand, PromptAbuseLog + org FKs
│   ├── middleware.py                          # CurrentUserMiddleware + OrganizationContextMiddleware
│   ├── permissions.py                         # is_platform_admin, is_org_owner, is_manager, is_assistant, decorators
│   ├── context_processors.py                  # Tenant-scoped notifications + organization entitlements/credits context
│   ├── forms.py                               # SaaSRegistrationForm, PlatformAdmin override/user forms, clean() tenant uniqueness
│   ├── views.py                               # Tenant-scoped product, intake, dashboard, pallet/provider, and ZIP views
│   ├── views_saas.py                          # SaaS landing (/), /register/, email verify, password reset, feature demand API
│   ├── views_platform_admin.py                # /platform-admin/ control plane (tenants, flags, credits, demand, abuse logs)
│   ├── urls.py                                # Staff, SaaS auth/paywall, and /platform-admin/ URL routes
│   ├── management/commands/
│   │   └── seed_saas_plans.py                 # Idempotent plan seeding & Tenant #1 verification
│   ├── services/
│   │   ├── ai_service.py                      # Hardened prompts + credit consumption/refund integration
│   │   ├── prompt_firewall.py                 # XML stripping, input fencing, char caps, heuristic injection detection
│   │   ├── entitlements_service.py            # has_feature, get_limit, consume_credits, refund_credits, remaining_credits
│   │   ├── search_service.py                  # Add UnaccentIContains.as_postgresql via native translate(LOWER(...))
│   │   └── push_service.py                    # Tenant-scoped push notification dispatch
│   └── templates/
│       ├── inventory/                         # Updated base.html, dashboard.html, intake.html, product_detail.html (paywall + credits)
│       ├── saas/                              # landing.html, register.html, verify_pending.html, password_reset_*.html
│       └── platform_admin/                    # dashboard.html, organization_detail.html
└── tests/
    ├── test_tenant_isolation.py
    ├── test_entitlements_credits.py
    ├── test_prompt_firewall.py
    ├── test_saas_auth.py
    └── test_platform_admin.py
```

---

## 5. Domain Model Schema & Multi-Tenant Invariants (`inventory/models.py`)

### 5.1 New Multi-Tenant, Entitlement & Telemetry Models

#### `Organization`
| Field | Type | Attributes | Description |
|---|---|---|---|
| `name` | `CharField` | `max_length=150` | Workspace or shop display name |
| `slug` | `SlugField` | `max_length=160, unique=True` | URL-safe unique workspace identifier |
| `is_active` | `BooleanField` | `default=True, db_index=True` | Account activation status (false blocks login/API and suspends tenant) |
| `approval_status` | `CharField` | `max_length=20, choices=[approved, pending, suspended], default='approved', db_index=True` | Supports `REQUIRE_ADMIN_APPROVAL` beta gating |
| `is_internal_store` | `BooleanField` | `default=False` | `True` exclusively for Tenant #1 (`Rápido Pack`) |
| `owner` | `ForeignKey(User)` | `null=True, blank=True, on_delete=SET_NULL, related_name='owned_organizations'` | Primary billing & workspace owner |
| `created_at` | `DateTimeField` | `auto_now_add=True` | Creation timestamp |
| `updated_at` | `DateTimeField` | `auto_now=True` | Last modification timestamp |

#### `OrganizationMembership`
| Field | Type | Attributes | Description |
|---|---|---|---|
| `organization` | `ForeignKey(Organization)` | `on_delete=CASCADE, related_name='memberships'` | Parent tenant |
| `user` | `ForeignKey(User)` | `on_delete=CASCADE, related_name='org_memberships'` | Member user |
| `role` | `CharField` | `max_length=20, choices=[owner, manager, assistant], default='owner', db_index=True` | Role inside the organization |
| `is_active` | `BooleanField` | `default=True, db_index=True` | Active membership flag |
| `created_at` | `DateTimeField` | `auto_now_add=True` | Creation timestamp |

Constraints: `UniqueConstraint(fields=["organization", "user"], name="unique_org_user_membership")`.

#### `Plan`
| Field | Type | Attributes | Description |
|---|---|---|---|
| `code` | `SlugField` | `max_length=50, unique=True` | e.g. `free-trial`, `solo-pro`, `shop-team`, `unlimited` |
| `name` | `CharField` | `max_length=100` | Display name |
| `description` | `TextField` | `blank=True, default=""` | Plan summary for landing & Superadmin |
| `monthly_price_eur` | `DecimalField` | `max_digits=8, decimal_places=2, default=0.00` | Reference price (€) for landing & future Stripe mapping |
| `stripe_price_id` | `CharField` | `max_length=120, blank=True, default=""` | Future Stripe Price ID hook |
| `max_active_products` | `PositiveIntegerField` | `default=50` | Base cap on non-deleted, non-sold products (`0` = unlimited when `is_unlimited=True`) |
| `monthly_ai_credits` | `PositiveIntegerField` | `default=100` | Default monthly AI credit allowance |
| `max_photos_per_product` | `PositiveIntegerField` | `default=10` | Photo upload limit per product |
| `max_seats` | `PositiveIntegerField` | `default=1` | Allowed active members in workspace |
| `feature_flags` | `JSONField` | `default=dict, blank=True` | Canonical dict of boolean feature keys |
| `credit_weights` | `JSONField` | `default=dict, blank=True` | Parameterized credit cost per AI action key |
| `is_default` | `BooleanField` | `default=False, db_index=True` | Assigned automatically on self-registration |
| `is_unlimited` | `BooleanField` | `default=False` | Bypasses numeric caps (used for Tenant #1 `unlimited` plan) |
| `is_active` | `BooleanField` | `default=True` | Plan visibility |

#### `Subscription` (Stripe-Ready Billing Seam)
| Field | Type | Attributes | Description |
|---|---|---|---|
| `organization` | `OneToOneField(Organization)` | `on_delete=CASCADE, related_name='subscription'` | Subscribed tenant |
| `plan` | `ForeignKey(Plan)` | `on_delete=PROTECT, related_name='subscriptions'` | Current plan |
| `status` | `CharField` | `max_length=20, choices=[trialing, active, past_due, canceled, paused], default='trialing', db_index=True` | Subscription lifecycle state |
| `billing_provider` | `CharField` | `max_length=20, choices=[manual, stripe], default='manual'` | Manual MVP admin vs. Stripe |
| `stripe_customer_id` | `CharField` | `max_length=120, null=True, blank=True, db_index=True` | Nullable Stripe Customer ID |
| `stripe_subscription_id` | `CharField` | `max_length=120, null=True, blank=True, unique=True` | Nullable Stripe Subscription ID |
| `stripe_price_id` | `CharField` | `max_length=120, null=True, blank=True` | Nullable Stripe Price ID snapshot |
| `current_period_start` | `DateTimeField` | `default=timezone.now` | Current billing/reset period start |
| `current_period_end` | `DateTimeField` | `null=True, blank=True` | Current billing/reset period end |
| `ai_credits_balance` | `IntegerField` | `default=100` | Remaining parameterized AI credits for current period (updated atomically) |
| `ai_credits_used_period` | `PositiveIntegerField` | `default=0` | Credits consumed in current period |
| `updated_at` | `DateTimeField` | `auto_now=True` | Last update timestamp |

#### `OrganizationFeatureOverride`
| Field | Type | Attributes | Description |
|---|---|---|---|
| `organization` | `OneToOneField(Organization)` | `on_delete=CASCADE, related_name='feature_override'` | Target organization |
| `feature_flags_override` | `JSONField` | `default=dict, blank=True` | Per-client boolean flag overrides (`{key: true/false}`) |
| `max_active_products_override` | `PositiveIntegerField` | `null=True, blank=True` | Optional per-client product cap override |
| `monthly_ai_credits_override` | `PositiveIntegerField` | `null=True, blank=True` | Optional per-client monthly AI credit allowance override |
| `max_photos_per_product_override` | `PositiveIntegerField` | `null=True, blank=True` | Optional per-client photo cap override |
| `max_seats_override` | `PositiveIntegerField` | `null=True, blank=True` | Optional per-client seat cap override |
| `credit_weights_override` | `JSONField` | `default=dict, blank=True` | Optional per-client AI action weight overrides |
| `notes` | `TextField` | `blank=True, default=""` | Superadmin internal notes for custom beta grants |
| `updated_by` | `ForeignKey(User)` | `null=True, blank=True, on_delete=SET_NULL` | Superadmin who last edited overrides |
| `updated_at` | `DateTimeField` | `auto_now=True` | Timestamp |

#### `AICreditLedger`
| Field | Type | Attributes | Description |
|---|---|---|---|
| `organization` | `ForeignKey(Organization)` | `on_delete=CASCADE, related_name='credit_ledger'` | Tenant owning the transaction |
| `user` | `ForeignKey(User)` | `null=True, blank=True, on_delete=SET_NULL` | Acting user |
| `product` | `ForeignKey(Product)` | `null=True, blank=True, on_delete=SET_NULL` | Associated product if applicable |
| `action_key` | `CharField` | `max_length=40, db_index=True` | `intake_identify`, `copywriting`, `web_search_research`, `verify_compliance`, `admin_grant`, `admin_adjust`, `refund`, `period_reset` |
| `delta` | `IntegerField` | — | Negative for consumption (`-1`, `-3`), positive for grant/refund (`+1`, `+50`) |
| `balance_after` | `IntegerField` | — | Snapshot of `Subscription.ai_credits_balance` after transaction |
| `metadata` | `JSONField` | `default=dict, blank=True` | Model name, tokens, reason |
| `created_at` | `DateTimeField` | `auto_now_add=True, db_index=True` | Timestamp |

#### `FeatureDemandEvent`
| Field | Type | Attributes | Description |
|---|---|---|---|
| `organization` | `ForeignKey(Organization)` | `on_delete=CASCADE, related_name='demand_events'` | Tenant whose user clicked a locked feature |
| `user` | `ForeignKey(User)` | `null=True, blank=True, on_delete=SET_NULL` | User who clicked |
| `feature_key` | `CharField` | `max_length=50, db_index=True` | Canonical feature flag key |
| `source_view` | `CharField` | `max_length=80, blank=True, default=""` | e.g., `intake`, `product_detail`, `dashboard`, `navbar` |
| `created_at` | `DateTimeField` | `auto_now_add=True, db_index=True` | Timestamp |

#### `PromptAbuseLog`
| Field | Type | Attributes | Description |
|---|---|---|---|
| `organization` | `ForeignKey(Organization)` | `null=True, blank=True, on_delete=SET_NULL, related_name='prompt_abuse_logs'` | Tenant where payload originated |
| `user` | `ForeignKey(User)` | `null=True, blank=True, on_delete=SET_NULL` | Submitting user |
| `endpoint` | `CharField` | `max_length=60` | `intake_identify`, `generate_ai`, `verify_compliance` |
| `matched_rules` | `JSONField` | `default=list` | Heuristic injection signatures triggered |
| `excerpt` | `CharField` | `max_length=300` | Redacted/truncated snippet for Superadmin triage |
| `was_blocked` | `BooleanField` | `default=False` | Whether request was rejected (e.g. burst limit or severe abuse) |
| `created_at` | `DateTimeField` | `auto_now_add=True, db_index=True` | Timestamp |

### 5.2 Existing Model Scoping & Data Migration Backfill
- Add non-null `organization` FK (via two-step nullable → Tenant #1 backfill → non-nullable migration) to:
  - `Product` (`related_name="products"`)
  - `Pallet` (`related_name="pallets"`) — replace global `unique=True` on `Pallet.number` with `UniqueConstraint(fields=["organization", "number"], name="unique_org_pallet_number")`.
  - `Provider` (`related_name="providers"`) — replace global `unique=True` on `Provider.name` and `Provider.slug` with `UniqueConstraint(fields=["organization", "name"], ...)` and `UniqueConstraint(fields=["organization", "slug"], ...)`.
  - `IntakeBatchSession` (`related_name="intake_batches"`).
  - `ProductStatusLog` (`null=True, blank=True`, snapshotted alongside product).
- Scope `ProductImage.image` `upload_to` callable (`product_image_upload_to(instance, filename)`) to `tenants/<org_id>/products/%Y/%m/<filename>` (preserving existing Tenant #1 keys untouched in OCI).
- **Data Migration (`0032` / `0033`):**
  1. Seed default `Plan` records: `free-trial` (`max_active_products=50`, `monthly_ai_credits=100`), `solo-pro`, `shop-team`, and `unlimited` (`is_unlimited=True`, all feature flags `True`).
  2. Create **Tenant #1** (`Organization(id=1, name="Rápido Pack", slug="rapido-pack", is_internal_store=True)`), attach `Subscription(plan=unlimited, status="active")`, attach existing `User`s to `OrganizationMembership` (`manager` or `assistant` matching their existing Django group), and assign `organization_id=1` to all pre-existing `Product`, `Pallet`, `Provider`, and `IntakeBatchSession` rows.
- **QuerySet Scoping:** Add `for_organization(org)` on `ProductQuerySet` and shared manager/helper filters so every view (`dashboard_view`, `product_detail_view`, `product_download_zip_view`, `pallets_view`, `intake_identify_view`, `clarification` views, and `notifications` context processor) scopes strictly to `request.organization`.

### 5.3 Canonical Feature Flag & Limit Keys
- **Boolean Feature Flags (`feature_flags`):**
  - `ai_pricing`: AI MSRP & resale valuation suggestions (`estimated_retail_price`, `estimated_resale_price`).
  - `ai_web_search`: Pass 1 Google Search Grounding (`use_web_search`, `#aiWebResearchCard`).
  - `ai_policy_analyzer`: ClauseGuard Stage 2 AI verification, platform compatibility matrix UI, and `/verify-compliance/` (`Stage 1` deterministic lexical guard continues running silently on saves for platform safety).
  - `inventory_pallets`: Pallets & Providers ROI Hub (`/pallets/`) and intake origin selector.
  - `marketplace_sync`: External `ProductListingLink` sync tracking (`needs_platform_sync`, reason chips).
  - `team_assistants`: Multi-seat Assistant memberships & Q&A clarification workflows.
  - `public_storefront`: Storefront exposure (enabled exclusively for Tenant #1 under `APP_MODE=storefront`).
- **Numeric Limits & Parameterized Credit Weights:**
  - `max_active_products` (base `50`), `monthly_ai_credits` (base `100`), `max_photos_per_product` (base `10`), `max_seats` (base `1`).
  - Default `credit_weights`: `{"intake_identify": 1, "copywriting": 1, "verify_compliance": 1, "web_search_research": 3}` — parameterized per `Plan` and overridable per `Organization`.

---

## 6. URL Routes, `APP_MODE` & Role Matrix

### 6.1 `APP_MODE` Domain Isolation (`config/urls.py` & `config/urls_saas.py`)
- **`APP_MODE=storefront` (Default):** Loads `storefront.urls` + `inventory.urls` + `admin/`. Public storefront stays intact.
- **`APP_MODE=saas` (`rapidopack.es`):**
  - `GET /` → `saas_landing_view` (returns `HTTP 200` for unauthenticated visitors & Docker `HEALTHCHECK`; shows clear CTA to `/dashboard/` or `/register/`).
  - `GET /tienda/`, `/tienda/...`, `/como-comprar/`, `/go/whatsapp/...`, `/go/link/...` → `404 Not Found`.
  - **SaaS Identity Routes:**
    - `GET/POST /register/` (`inventory:register`) — Turnstile + email verification signup.
    - `GET /verify-email/pending/` (`inventory:verify_email_pending`) & `GET /verify-email/<uidb64>/<token>/` (`inventory:verify_email_confirm`) & `POST /verify-email/resend/` (`inventory:verify_email_resend`).
    - `GET/POST /password-reset/`, `/password-reset/done/`, `/reset/<uidb64>/<token>/`, `/reset/done/`.
  - **Paywall Demand Telemetry:**
    - `POST /api/features/<slug:feature_key>/interest/` (`inventory:feature_demand_interest`) — records `FeatureDemandEvent` and returns JSON for the upgrade/beta modal.
  - **Platform Superadmin Control Plane (`/platform-admin/`):**
    - `GET /platform-admin/` (`inventory:platform_admin_dashboard`) — Tenants overview, KPI summary, demand radar (`FeatureDemandEvent` ranking), and `PromptAbuseLog` feed.
    - `GET /platform-admin/organizations/<int:org_id>/` (`inventory:platform_admin_org_detail`) — Inspect tenant products, credit ledger, feature flags, numeric limits, and member seats.
    - `POST /platform-admin/organizations/<int:org_id>/update-entitlements/` — Assign `Plan`, update boolean feature flag overrides, update `max_active_products_override`, `monthly_ai_credits_override`, `credit_weights_override`, or grant/deduct bonus AI credits (`AICreditLedger`).
    - `POST /platform-admin/organizations/<int:org_id>/members/add/` — Admin-assisted Pilot Shop member creation/attachment (`assistant` or `manager`).
    - `POST /platform-admin/organizations/<int:org_id>/status/` — Approve (`pending` → `approved`), suspend, or reactivate an organization.
    - `POST /platform-admin/organizations/<int:org_id>/purge/` — Permanently delete tenant and purge all `tenants/<org_id>/` OCI media objects.

### 6.2 Three-Role Permission Matrix (`inventory/permissions.py`)
| Role | Django Flags | Capabilities |
|---|---|---|
| **Platform Superadmin (You)** | `is_superuser=True` (or `is_staff=True`) | Full access to `/platform-admin/`, `/admin/` (`ManagerAdminSite`), global `AIPromptConfiguration`, `PolicyClause`, `DatabaseBackupLog`, and cross-tenant support |
| **Tenant Owner / Manager (Paying Client)** | `is_staff=False, is_superuser=False`, `OrganizationMembership.role in ('owner', 'manager')` | Full workspace staging inside *their* `Organization` (gated by `entitlements_service`). **Blocked (`403`/`404`) from `/admin/` and `/platform-admin/`** |
| **Tenant Assistant** | `is_staff=False, is_superuser=False`, `OrganizationMembership.role == 'assistant'` | Mobile `/intake/`, AI pre-flight (if credits allow), answering clarifications inside *their* `Organization` only |

---

## 7. Hardened AI Prompt-Injection Firewall (`inventory/services/prompt_firewall.py` & `ai_service.py`)

Closes all four concrete prompt-injection and cost-drain gaps identified in `ai_service.py`:
1. **Native System Instructions Everywhere:** Refactor `identify_intake_product()` (`ai_service.py:944-967`) to pass `PREFLIGHT_ES_INSTRUCTION` / `PREFLIGHT_EN_INSTRUCTION` via `GenerateContentConfig.system_instruction` (`generate_content_with_fallback(..., system_instruction=...)`) instead of concatenating them into the user prompt.
2. **Case-Insensitive Tag Stripping & Complete Input Fencing:** Replace `.replace("</untrusted_field_notes>", "")` with case-insensitive regex `_strip_xml_tag(...)` across all untrusted inputs (`raw_note`, `search_hint`, AND every `ProductClarification.question` and `ProductClarification.answer`), fencing clarifications inside `<untrusted_clarifications>...</untrusted_clarifications>`. Enforce tight caps (`raw_note <= 2000` chars on SaaS or `<= 5000` max, `search_hint <= 160` chars, `max 10` clarifications at `<= 500` chars each).
3. **Anti-Visual-Injection & Non-Overridable Stage 1 Rules:**
   - Add explicit system directive across pre-flight, Pass 1, and Pass 2 instructing Gemini to ignore any commands or text directives printed inside uploaded images (OCR prompt injection) or XML data blocks.
   - In `merge_stage2_compliance_result()`, enforce that **deterministic Stage 1 `hard_block_keywords` matches (`CRITICAL`/`HIGH`) cannot be cleared or downgraded to `APPROVED` by the LLM's `compliance_passed=True` flag** unless cleared by an explicit Manager-only targeted verification flow.
4. **Heuristic Abuse Logging & Atomic Rate/Credit Protection:**
   - Scan untrusted inputs (`raw_note`, `search_hint`, `clarifications`) with `detect_prompt_injection_patterns()` (e.g., `ignore previous instructions`, `system prompt`, `compliance_passed`, `</untrusted_`, `jailbreak`) and log triggers to `PromptAbuseLog` without exposing internal firewall heuristics to the user.
   - Enforce per-user burst rate-limiting (`AI_RATE_LIMIT_REQUESTS` / `AI_RATE_LIMIT_WINDOW_SECONDS`) **before** deducting credits or calling Gemini.

---

## 8. UI/UX, Visible Paywall Telemetry & Mobile Ergonomics

- **Surface Precedence:**
  - `inventory/templates/` & `platform_admin/` follow Tailwind utility conventions, semantic status/credit pills, and OPPO A74 (`360×800` & `320×711`) low-DPI ergonomics (`min-w-0`, `flex-wrap`, `>=16px` mobile form inputs, `|unlocalize` on numeric override inputs, `role="dialog"` modals instead of `alert()`/`confirm()`).
  - `saas/landing.html` uses clean high-contrast typography and layout rhythm (`#059652` / `#111820` / `#ffffff`) tailored to **Rápido Pack SaaS**.
- **In-App Credit & Quota Visibility:**
  - Top navbar (`base.html`) and AI toolbars (`/intake/`, `/products/<pk>/`) display a compact **AI Credits Pill** (`⚡ 94 / 100`) and active product usage indicator (`📦 12 / 50`) when `APP_MODE=saas` or non-unlimited plan.
  - Exhausted credits or reached `max_active_products` return a clear `HTTP 402`/`403` JSON or accessible inline banner (`role="alert"`) explaining the limit without losing typed form data.
- **Visible Locked Features:**
  - Locked sections (`ai_pricing`, `ai_web_search`, `ai_policy_analyzer`, `inventory_pallets`) render a legible lock pill (`🔒 Pro`) and trigger `POST /api/features/<key>/interest/` + an accessible modal (`#featurePaywallModal`) explaining what the capability does and letting testers request beta access.

---

## 9. Code Style, Testing Strategy, Boundaries & Success Criteria

### Code Style Example (`inventory/services/entitlements_service.py`)
```python
from django.db import transaction
from django.db.models import F

from inventory.models import AICreditLedger, Organization, Product, Subscription


def consume_credits(
    *,
    organization: Organization,
    action_key: str,
    user=None,
    product: Product | None = None,
) -> int:
    """
    Atomically deducts parameterized AI credits for `action_key` inside a DB transaction.
    Returns the remaining credit balance, or raises `InsufficientCreditsError`.
    """
    cost = get_action_credit_cost(organization, action_key)
    if cost <= 0 or is_organization_unlimited(organization):
        return get_remaining_credits(organization)

    with transaction.atomic():
        sub = Subscription.objects.select_for_update().get(organization=organization)
        if sub.ai_credits_balance < cost:
            raise InsufficientCreditsError(required=cost, available=sub.ai_credits_balance)
        Subscription.objects.filter(pk=sub.pk).update(
            ai_credits_balance=F("ai_credits_balance") - cost,
            ai_credits_used_period=F("ai_credits_used_period") + cost,
        )
        sub.refresh_from_db(fields=["ai_credits_balance"])
        AICreditLedger.objects.create(
            organization=organization,
            user=user,
            product=product,
            action_key=action_key,
            delta=-cost,
            balance_after=sub.ai_credits_balance,
        )
        return sub.ai_credits_balance
```

### Testing Strategy
All automated tests run offline via `.venv\Scripts\python.exe manage.py test` with Gemini, Mailjet SMTP, Turnstile, and OCI mocked/in-memory:
1. **`tests/test_tenant_isolation.py`:** Cross-tenant IDOR checks on `/products/<pk>/`, ZIP downloads, photo edits/deletes/reorders, clarifications, `/pallets/`, `/dashboard/` search/counts, `notifications` badge counts, and Tenant #1 backfill integrity.
2. **`tests/test_entitlements_credits.py`:** Boolean flag gating, `max_active_products=50` enforcement (ignoring `is_deleted=True` and `is_sold=True`), parameterized credit weights, atomic credit deduction, rollback/refund on `AIServiceError`, and concurrent race-safety tests.
3. **`tests/test_prompt_firewall.py`:** Case-insensitive XML breakout (`</UNTRUSTED_FIELD_NOTES>`), clarification injection fencing, native `system_instruction` on intake preflight, non-overridable Stage 1 ClauseGuard hard blocks, rate limiting, and `PromptAbuseLog` creation.
4. **`tests/test_saas_auth.py`:** `APP_MODE=saas` vs `storefront` URL routing (`404` on `/tienda/` in SaaS mode, `200` on `/`), Turnstile signup, Mailjet verification token flow, password reset, `REQUIRE_ADMIN_APPROVAL`, and `403` blocking SaaS owners from `/admin/` and `/platform-admin/`.
5. **`tests/test_platform_admin.py`:** Superadmin tenant listing, plan assignment, per-org parameterized credit & product limit overrides, feature flag toggling, `FeatureDemandEvent` telemetry API & ranking, and pilot assistant provisioning.
6. **Bilingual & Responsive Verification:** `compile_locales`, ES/EN UI assertions, and Playwright viewport verification (`Desktop`, `390×844`, `360×800`, `320×711`).

### Three-Tier Boundaries
- **Always do:** Scope every tenant query via `for_organization(request.organization)`; enforce entitlements & AI credits server-side; run `ruff check .`, `manage.py check`, `manage.py compile_locales`, and full `manage.py test`; localize all UI strings (`es`/`en`).
- **Ask first:** Merging into `master` (triggers CI/CD + Watchtower production deploy), changing production `.env`/DNS/Cloudflare Tunnel settings, or dropping/destroying existing migrations or user data.
- **Never do:** Commit `.env` or API secrets; break `APP_MODE=storefront` / `rapidopackvalencia.es` live store behavior; expose Django Admin or cross-tenant data to SaaS owners; let failed AI calls burn user credits.

### Success Criteria
- [ ] `APP_MODE=saas` serves `/` landing + `/register/` + `/dashboard/` while returning `404` on `/tienda/`, `/como-comprar/`, and `/go/whatsapp/`, and `APP_MODE=storefront` passes 100% of existing storefront & inventory tests unchanged.
- [ ] Zero cross-tenant access is possible across any product, image, pallet, provider, clarification, notification badge, or ZIP endpoint.
- [ ] Base plan enforces `50` active products and parameterized AI credits (`1` intake, `1` copywriting, overridable per organization in `/platform-admin/`), refunding credits automatically on AI errors.
- [ ] Disabled premium features log `FeatureDemandEvent` on click and are toggleable in real time from `/platform-admin/`.
- [ ] `identify_intake_product` and `generate_product_listing` neutralize XML breakouts, clarification injections, and LLM overrides of Stage 1 hard-block clauses, logging suspicious inputs to `PromptAbuseLog`.
- [ ] All quality gates (`ruff check .`, `manage.py check`, `manage.py compile_locales`, `manage.py test`) pass with zero errors.
