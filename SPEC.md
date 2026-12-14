# Technical Specification: Secondhand Inventory & Staging App

## 1. Objective
Build a lightweight, responsive Django web application for a secondhand reselling workflow that connects two primary user roles:
1. **Sourcing Assistant (User A):** Uses a mobile-first interface to rapidly upload photos and rough field notes directly from a phone.
2. **Manager / Lister (You):** Reviews items on a desktop dashboard, triggers multimodal vision AI to generate marketplace-ready listing copy, downloads product images in bulk, copies text to the clipboard for external marketplace posting, and tracks sales status and prices.
3. **Multi-Language Support (i18n):** Complete bilingual support (Spanish & English). The interface automatically detects the user's browser language via `Accept-Language`, rendering the entire UI in Spanish (`es`) for Spanish-language browsers and cleanly falling back to English (`en`) for any other language.
4. **Cloud Object Storage (Oracle Cloud Infrastructure):** Product images are saved directly to an Oracle Cloud Infrastructure (OCI) Object Storage bucket instead of the local server disk. Uploaded photos are postprocessed to WebP in memory and transferred to cloud storage, eliminating local disk consumption and ensuring stateless, scalable deployment.
5. **Catalog Pagination & Multi-Field Search:** Server-side pagination capping catalog listings at 20 items per page with query-preserving navigation links, accompanied by multi-field search allowing discovery by title, description/field note, and creation or sale dates.
6. **User Management & Admin Role Gating:** Dedicated user management in Django administration restricted exclusively to store Managers (`is_manager(user)`), allowing managers to add, modify, deactivate, and remove assistants with role badges, productivity counts, and automatic permission synchronization.
7. **Dynamic AI Model & Prompt Configuration:** Database-backed configuration managed in Django administration (`AIPromptConfiguration`), enabling store managers to tune Gemini model names (free-form), temperature, and localized copywriting prompt instructions without modifying codebase files or triggering server restarts, backed by automatic fallback to hardcoded defaults.
8. **Marketplace Sites & External Listing Links Tracking:** Database-backed marketplace platforms table (`MarketplaceSite`) managed via Django Admin, enabling managers to define and reorder resale sites (Wallapop, Vinted, eBay, Milanuncios, etc.). Products link dynamically to these platforms (`ProductListingLink`), allowing managers to record, view, open, and copy direct listing URLs directly from the product detail staging page (`/products/<pk>/`) and Django admin.
9. **Product Clarifications & Lifecycle State Machine:** Structured product lifecycle states (`DRAFT`, `AWAITING_INFO`, `READY`, `SOLD`, `BLOCKED`) coupled with an in-app clarification Q&A mechanism. When managers identify missing product info during staging, they submit categorized questions; assistants are alerted via top navigation badges (`❓ Dudas (X)`) and mobile intake banners to answer promptly. Resolved answers automatically enrich the Gemini Multimodal Vision prompt for higher-converting listings.
10. **Cloudflare Turnstile Login Protection:** Privacy-preserving smart CAPTCHA challenge integrated into the user login interface (`/login/`). Protects authentication against automated brute-force attacks and credential stuffing while offering seamless zero-friction verification for human staff. Fully configurable with test dummy keys and bypass options for local development and CI/CD automation.
11. **SQLite Automated Cloud Backup to OCI Object Storage:** Automated, zero-downtime daily backups of the primary SQLite database file directly into the configured Oracle Cloud Infrastructure (OCI) Object Storage bucket using SQLite's native online backup API and gzip compression. Includes retention pruning (30 days), a CLI management command (`python manage.py backup_db`), and an audit log table with on-demand backup triggers in Django Administration (`DatabaseBackupLog`).
12. **Smart Intake Pre-flight & Direct Pricing:** On-demand AI product identification and pre-flight advisory assistance directly inside the mobile intake screen (`inventory:intake`). Sourcing assistants can click "Identificar producto" to trigger a fast Gemini vision scan (`/inventory/intake/identify/`) returning detected specs and a non-blocking checklist of missing details (e.g. unreadable size tags or missing flaw photos) while the physical item is still in hand. Also introduces an optional sale price field (`sale_price`, €) directly on the intake form.
13. **Intake Form State Management, Async Blocking & Client-Side Validations:** Robust client-side form state machine (`idle`, `identifying`, `submitting`) on the mobile intake view (`/intake/`). Blocks interactions during asynchronous operations (disabling form submit and dropzone while AI pre-flight is in flight) to prevent race conditions and photo mutation; locks submit triggers on form POST to eliminate double-click duplicate records; and replaces native browser `alert()` dialogs with accessible, non-disruptive inline error alerts (`role="alert"`, `aria-live="polite"`) for zero photos, >10 image count, and >10MB individual file size limits.
14. **Responsive Mobile Navigation & Hamburger Drawer:** Streamlined, uncluttered header experience across mobile viewports (< 768px / `md:`). Collapses the horizontal links, language toggles, profile details, and logout actions into an accessible mobile hamburger drawer (`#mobile-menu`), while preserving the full desktop navigation layout on larger screens (`≥ md:`). Features WCAG 2.1 AA compliant 44×44px touch targets, dynamic SVG toggle (☰ to ✕), `aria-expanded` attributes, and `Escape` / outside-click dismissal.
15. **Intake Photo Preview Management & Individual Deletion:** Dynamic client-side photo management in the mobile intake form (`/intake/`). Each preview thumbnail rendered in `#previewGrid` features an accessible "✕" delete button conforming to WCAG 2.1 AA touch guidelines. Assistants can remove flawed or accidental photos individually without clearing or re-uploading the entire batch. Synchronizes with the native `<input type="file" multiple>` via the standard `DataTransfer` Web API, updates sequential `#N` badges and `X / 10 selected` counters, supports cumulative photo capture across camera snaps up to 10 photos, and disables delete actions during active AI vision or form submission states.
16. **Refined Product Lifecycle State Machine & Granular Commercial States:** Extended state machine implementing `DRAFT`, `PRICE_PENDING`, `READY`, `PUBLISHED`, `AWAITING_INFO`, `BLOCKED`, and `SOLD` with 100% automated transition logic evaluating product titles, descriptions, Euro prices, active marketplace links, and pending clarification doubts.
17. **Installable PWA Support & VAPID Web Push Alerts:** W3C Web App Manifest (`/manifest.json`), pass-through service worker (`/sw.js`), and VAPID Web Push notification infrastructure delivering instant real-time alerts to assistants (on pending doubts) and managers (on answered doubts and draft/pricing bottlenecks) controlled via `.env` live signals.
18. **Anti-Apilación Dashboard Horizontal Rail & Mobile High-Readability Typography:** Decoupled status filter rail with horizontal touch-scrolling preventing tab stacking (*apilación*), combined with standardized high-readability typography, elimination of sub-12px micro-fonts, and minimum 16px form inputs to prevent involuntary iOS Safari viewport auto-zooming.
19. **Product State Change History & User Audit Trail (`ProductStatusLog`):** Complete operational traceability recording every product state transition, capturing exact timestamps (`created_at`), previous and new lifecycle statuses (`from_status` $\to$ `to_status`), the acting user (`changed_by`), and contextual trigger descriptions, exposed via a visual timeline on the product staging page and searchable Django Admin changelist/inline.
20. **Compilation & Docker Image Build Timestamp Display ("Which Compilation Are We Using?"):** Operational traceability across environments (development, staging, production) displaying the build date, time, commit hash, and environment badge in the bottom application footer ([`docs/prds/PRD-docker-build-info-and-compilation-timestamp.md`](file:///C:/Users/Jose/antigravity/epic-tesla/docs/prds/PRD-docker-build-info-and-compilation-timestamp.md)).
21. **Intake AI Valuation & Reference Pricing ("New Retail Value & Used Resale Value"):** AI appraisal benchmarks estimating both the original new retail value (MSRP) and realistic secondhand market resale value during intake identification, persisted to the `Product` model and displayed near the sale price in both the intake form and product staging detail view ([`docs/prds/PRD-intake-ai-valuation-reference-prices.md`](file:///C:/Users/Jose/antigravity/epic-tesla/docs/prds/PRD-intake-ai-valuation-reference-prices.md)).
22. **Consolidated Intake Session Notifications ("Debounced Manager Push Alerts"):** Database-backed debounced sourcing session engine (`IntakeBatchSession`) bundling consecutive product uploads by an assistant within a 15-minute sliding inactivity window into a single consolidated Web Push alert to store managers (`📦 Lote completado: [X] nuevos productos`), eliminating notification spam while keeping urgent clarification doubts instant ([`docs/prds/PRD-consolidated-intake-session-notifications.md`](file:///C:/Users/Jose/antigravity/epic-tesla/docs/prds/PRD-consolidated-intake-session-notifications.md)).
23. **Sale Channel Tracking & Commercial Sales Attribution ("Where Was It Sold?"):** Comprehensive commercial sales channel recording on sold items (`sold_channel_type`, `sold_marketplace`, `sold_channel_notes`). Differentiates sales between physical in-store walk-ins (`in_store`), dynamic online marketplace platforms (`marketplace` linked to `MarketplaceSite`), and direct sales (`other`), backed by conditional form validation, detail view quick-pickers, dashboard sub-filtering (`?status=sold&channel=in_store`), and `ProductStatusLog` audit records ([`docs/prds/PRD-sale-channel-tracking.md`](file:///C:/Users/Jose/antigravity/epic-tesla/docs/prds/PRD-sale-channel-tracking.md)).
24. **Product Soft-Delete, Archival & "Erased" Trash Category ("Trash & Restore"):** Safe, non-destructive product soft-deletion (`is_deleted`, `deleted_at`, `deleted_by`) allowing managers to remove obsolete, damaged, or erroneous items from the staging workflow. Erased products are completely excluded from default catalog views and active status counts, isolated into a dedicated `?status=erased` ("🗑️ Eliminados" / "🗑️ Trash") tab with live count badge, and can be restored back to their exact prior status at any time from the product detail staging view ([`docs/prds/PRD-product-soft-delete-and-archival.md`](file:///C:/Users/Jose/antigravity/epic-tesla/docs/prds/PRD-product-soft-delete-and-archival.md)).
25. **Product Detail Clarifications Hub ("Direct Notes & Q&A Doubts"):** Unified post-intake clarification and knowledge hub situated directly below the preserved intake notes in `/products/<pk>/`. Enables assistants and managers to record direct supplemental clarifications (measurements, tags, condition, authenticity) without changing lifecycle status or creating blockers, while preserving manager-to-assistant Q&A doubts (`AWAITING_INFO`), with all resolved items directly consumed by Gemini AI copywriting ([`docs/prds/PRD-product-detail-clarifications-hub.md`](file:///C:/Users/Jose/antigravity/epic-tesla/docs/prds/PRD-product-detail-clarifications-hub.md)).
26. **Intake Mandatory Pre-flight Identification Gate ("Identify Before Save"):** Client-side workflow gate on `/intake/` disabling the primary Save button (`#submitBtn`) by default until pre-flight AI identification (`#identifyBtn`) has been executed. Enforces appraisal benchmark and spec extraction while providing resilient fallback unlocking on network/timeout blips ([`docs/prds/PRD-intake-mandatory-identification-gate.md`](file:///C:/Users/Jose/antigravity/epic-tesla/docs/prds/PRD-intake-mandatory-identification-gate.md)).
27. **Photo Reordering in Intake and Detail Workspaces:** Intuitive, mobile-first photo reordering across both `/intake/` (hybrid button controls, cover promotion, and desktop HTML5 drag-and-drop with `DataTransfer` synchronization) and `/products/<pk>/` (manager-only asynchronous reorder endpoint with atomic DB ordering and live cover photo preview) ([`docs/prds/PRD-photo-reordering.md`](file:///C:/Users/Jose/antigravity/epic-tesla/docs/prds/PRD-photo-reordering.md)).
28. **Low-DPI Intake Photo Miniatures & Delete Controls Optimization:** High-density 3-column mobile preview grid (`grid-cols-3 sm:grid-cols-4 md:grid-cols-5`), high-contrast unambiguous delete buttons with white isolation ring, streamlined non-obstructive sequence badges, and a tap-to-inspect full-size lightbox modal tailored for low-DPI (1x) handheld warehouse scanners and compact smartphones ([`docs/prds/PRD-intake-low-dpi-miniatures.md`](file:///C:/Users/Jose/antigravity/epic-tesla/docs/prds/PRD-intake-low-dpi-miniatures.md)).
29. **Published Product Modifications & Platform Sync Tracking:** Full editing of published products (copywriting, price adjustments, supplemental clarifications, and staging photo upload/delete/reorder) coupled with an orthogonal synchronization engine (`needs_platform_sync`, `last_platform_synced_at`), workspace warning banners, 1-click sync clearance (`POST /products/<pk>/mark-synced/`), and dashboard sub-filtering (`?status=published&sync=out_of_sync`) ([`docs/prds/PRD-published-product-modifications-and-platform-sync.md`](file:///C:/Users/Jose/antigravity/epic-tesla/docs/prds/PRD-published-product-modifications-and-platform-sync.md)).
30. **Public Marketplace Storefront Transformation & Corporate Landing Page — Rápido Pack (`rapidopack.es`, Phase 1 → Phase 2 Ready):** Dedicated `storefront` Django application transforming the internal staging hub into a bilingual (ES/EN), SEO-optimized corporate landing page and public marketplace for **Rápido Pack** (`Carrer del Comte Ronrée, 8, 46910 Alfafar, Valencia`). Features a Stitch-designed corporate business landing page (`/`, `storefront:home` showcasing multi-carrier parcel point services for SEUR, GLS, InPost, Amazon Hub, Kanguro, DHL, Punto Pack, brand story, and 4 newest products), full filterable marketplace catalog (`/tienda/`, `storefront:catalog` and `/tienda/categoria/<slug>/`, `storefront:category`), 60/40 product detail view (`/tienda/producto/<slug>-<pk>/`, `storefront:product_detail` with 301 canonical slug redirect), standalone shareable how-to-buy guide (`/como-comprar/`, `storefront:how_to_buy`), 12 official categories and 4 condition states auto-classified by Gemini Multimodal Vision AI, a 7-day `SOLD` social proof retention rule (`ProductQuerySet.public_visible()`), configurable direct WhatsApp conversion (`/go/whatsapp/` and `/go/whatsapp/<pk>/`) + tracked Wallapop/Vinted outbound links (`/go/link/<link_pk>/`), an interactive *"Saber más"* modal, a strict internal data firewall (`raw_note` and `clarifications` never exposed), `Schema.org/LocalBusiness` + `Schema.org/Product` JSON-LD, OpenGraph tags, `/sitemap.xml`, `/robots.txt`, RGPD/LSSI legal pages (`/aviso-legal/`, `/privacidad/`, `/cookies/`), internal staff root moved to `/panel/` (`inventory:root`), and Phase 2 cart/checkout readiness hooks (`is_reserved`, `reserved_until`, `_purchase_box.html`) ([`docs/prds/PRD-public-marketplace-storefront.md`](file:///C:/Users/Jose/antigravity/epic-tesla/docs/prds/PRD-public-marketplace-storefront.md)).
31. **Comprehensive Project Texts & Bilingual Localization Audit & Fixes (`es`/`en`):** Complete harmonization of all translatable strings to English source `msgid`s across the entire project (storefront templates, corporate landing page, how-to-buy guides, legal pages, staging dashboard, models, forms, and services). 100% complete Spanish message catalog (`locale/es/LC_MESSAGES/django.po` and `.mo`) providing natural, idiomatic Spanish for every UI element, alongside a compiled English catalog (`locale/en/LC_MESSAGES/django.po` and `.mo`), verified by automated test suites and Playwright real-browser assertions ([`docs/prds/PRD-translation-audit-and-completeness.md`](file:///C:/Users/Jose/antigravity/epic-tesla/docs/prds/PRD-translation-audit-and-completeness.md)).
32. **Ready to Publish Dashboard Filter & Automated Phase Transition Revision:** Replaces the ambiguous `Active` (`?status=active`) dashboard filter tab with a dedicated **Ready to Publish** (`✨ Ready to Publish` / `✨ Listo para publicar`, `?status=ready`, `ready_count`) filter tab showing exclusively non-deleted products in `ProductStatus.READY` (items with photos, title/description, `sale_price > 0`, zero pending clarifications, and zero active platform links), with backward-compatible URL aliasing for `?status=active` and hardened automatic lifecycle transitions across `Product.save()`, `compute_lifecycle_status()`, and clarification resolution endpoints ([`docs/prds/PRD-ready-to-publish-phase-and-filter.md`](file:///C:/Users/Jose/antigravity/epic-tesla/docs/prds/PRD-ready-to-publish-phase-and-filter.md)).
33. **Granular Out-of-Sync Change Tracking (Phase 44):** Extends `needs_platform_sync` on published products with an accumulating `platform_sync_reasons` (`JSONField`) and `PlatformSyncReason` enum (`photos`, `title`, `description`, `price`, `other`). Tracks exact modified categories across photo updates, title/description edits, price changes, and reservation/doubt modifications. Displays dedicated category chips in the product detail warning banner (`#platformSyncBanner`), compact change icons on dashboard cards, detailed push notification alerts, and cleared change history in `ProductStatusLog` ([`docs/prds/PRD-platform-sync-change-tracking.md`](file:///C:/Users/Jose/antigravity/epic-tesla/docs/prds/PRD-platform-sync-change-tracking.md)).
34. **Trash Retention Policy & OCI Bucket Permanent Cleanup (Phase 45):** Dual-tier management system for soft-deleted items (`is_deleted=True`) pairing a configurable automated background retention command (`python manage.py purge_expired_trash --days=30`) with manager-restricted immediate deletion controls on both the Product Detail workspace (`#btnPermanentDelete` in `#erasedProductBanner`) and Staging Dashboard (`?status=erased`). Deletes 100% of physical `.webp` photos from the Oracle Cloud Infrastructure (OCI) Object Storage bucket before record deletion to prevent orphaned storage bloat, backed by accessible modal confirmations (`#actionConfirmModal`) and audit tombstone preservation in `ProductStatusLog` ([`docs/prds/PRD-trash-retention-bucket-cleanup.md`](file:///C:/Users/Jose/antigravity/epic-tesla/docs/prds/PRD-trash-retention-bucket-cleanup.md)).
35. **Pallet Tracking & Sticky Intake Attribution (Phase 46):** Dedicated warehouse pallet tracking model (`Pallet`: `number`, `received_date`, optional `purchase_price`, `estimated_value`, and `notes`) managed exclusively by Store Managers on `/pallets/`. Seamless mobile intake integration (`/intake/`) featuring a session-sticky pallet selector that remembers the last attributed pallet across consecutive cataloging sessions without re-typing, explicit `No Pallet` support for walk-in inventory, commercial confidentiality (financial figures strictly hidden from assistants), cascade-safe deletion (`SET_NULL`), and staging attribution on `/products/<pk>/` ([`docs/prds/PRD-pallet-tracking.md`](file:///C:/Users/Jose/antigravity/epic-tesla/docs/prds/PRD-pallet-tracking.md)).
36. **ClauseGuard — Cost-Optimized Multi-Platform Policy Compliance (Phase 48):** Two-stage advisory policy compliance engine evaluating products against platform-specific Terms & Conditions (Wallapop, Vinted, eBay, Milanuncios, Rápido Pack Storefront) at near-zero extra token cost. Combines hybrid URL/raw-text policy syncing (`MarketplaceSite` + `PolicyClause` with cached SQLite vectors and `hard_block_keywords`), a `<5ms` zero-token Stage 1 local filter on manual saves, and Stage 2 multimodal compliance & auto-sanitizing copywriting piggybacked onto `identify_intake_product` and `generate_product_listing` (plus on-demand `/products/<pk>/verify-compliance/`) ([`docs/prds/PRD-clauseguard-policy-compliance.md`](file:///C:/Users/Jose/antigravity/epic-tesla/docs/prds/PRD-clauseguard-policy-compliance.md)).
37. **Product Origins & Providers Co-Living with Pallets (Phase 51):** Hierarchical origin tracking (`Provider → Pallet → Product` and direct `Provider → Product` for walk-in buyouts and loose wholesale lots) with seeded `"Compra en Tienda / Particular"` provider, automatic `Pallet.provider → Product.provider` synchronization, Manager-only `Product.acquisition_cost` for standalone items (zero double-counting), single sticky `<optgroup>` Origin dropdown (`#id_origin`) on mobile `/intake/`, unified Pallets & Providers ROI Hub (`/pallets/?tab=providers`), `?provider=<id>` dashboard filtering & card origin badges, and strict Storefront/Assistant financial firewall ([`docs/prds/PRD-product-origins-and-providers.md`](file:///C:/Users/Jose/antigravity/epic-tesla/docs/prds/PRD-product-origins-and-providers.md)).
38. **Dashboard Configurable Page Size Selector (20 / 50 / 100 — Phase 57):** Adds a compact results summary bar (`#dashboardResultsBar`) and 1-tap segmented pill selector (`20 | 50 | 100`, `#perPageSelector`) directly above the internal staging dashboard (`/dashboard/`) product grid, backed by strict server-side whitelisting (`ALLOWED_PAGE_SIZES = (20, 50, 100)`), URL query parameter (`?per_page=`) + Django session persistence (`request.session["dashboard_per_page"]`), full filter/search composability, and constant O(1) SQL image prefetching + lazy thumbnail loading for 100-item pages ([`docs/prds/PRD-dashboard-page-size-selector.md`](file:///C:/Users/Jose/antigravity/epic-tesla/docs/prds/PRD-dashboard-page-size-selector.md)).
39. **PWA Dashboard Launch & Backend-Only Installability (Phase 58):** Updates the W3C Web App Manifest (`/manifest.json`) to launch directly into `/dashboard/` (`start_url: "/dashboard/"`, explicit `id: "/dashboard/"`, `scope: "/"`), restricts `<link rel="manifest">` and standalone install meta tags strictly to authenticated backend users on `/dashboard/` (native browser prompt only), eliminates all PWA manifest/standalone/Service Worker registration from the public storefront and unauthenticated `/login/`, preserves authenticated backend Service Worker registration for Web Push notifications, opens internal navbar Storefront links in a new tab (`target="_blank" rel="noopener noreferrer"`), and updates default push notification fallback URLs in `sw.js` and `push_service.py` to `/dashboard/` ([`docs/prds/PRD-pwa-dashboard-launch-and-backend-only-install.md`](file:///C:/Users/Jose/antigravity/epic-tesla/docs/prds/PRD-pwa-dashboard-launch-and-backend-only-install.md)).
40. **Multi-Tenant SaaS Transformation, Feature Flags, Parameterized AI Credit Wallet & Superadmin Control Plane (`rapidopack.es`, Phase 60):** Converts the single-store staging hub into a twin-deployment SaaS (`APP_MODE=storefront` vs. `APP_MODE=saas`) from one codebase, adding `Organization` multi-tenancy (with Tenant #1 backfill), self-serve Turnstile registration with Mailjet email verification, PostgreSQL support (`psycopg[binary]` + `UnaccentIContains.as_postgresql`), a decoupled Entitlements & Parameterized AI Credit Wallet (`Plan`, Stripe-ready `Subscription`, `OrganizationFeatureOverride`, `AICreditLedger`), visible locked-feature `FeatureDemandEvent` telemetry, a dedicated `/platform-admin/` control plane, and a hardened AI prompt-injection firewall ([`docs/prds/PRD-saas-feature-flags-mvp.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/saas_feature_flags_mvp/docs/prds/PRD-saas-feature-flags-mvp.md)).
41. **Simplified Conversion-Focused SaaS Landing & Essential 14-Day Trial Positioning:** Streamlines `inventory/templates/saas/landing.html` to a direct conversion funnel (streamlined sticky header without section anchor clutter, full-bleed Deep Navy typographic hero bleeding from `y = 0`, 3-step workflow, and a horizontal `#basicPlanCard` showcasing the single included-only **Essential / Esencial** plan with 2-column features) routing all CTAs to the simplified `/register/` form (`workspace_name` field removed; `Email address` label), renames starter plan display labels to **Essential** / **Esencial** (`0047_rename_essential_plan`), and positions Essential as a **14-day trial with card required**.
42. **Stripe Subscriptions, Parameterized Trials, Internal Plan Migration & Sandbox Billing Test Bench (Wave 1, Phase 61):** Implements self-service Stripe-hosted Checkout subscriptions (`stripe` SDK, card upfront, tax-exclusive 21% Spanish IVA Tax Rate + NIF/CIF collection, Promotion Codes & per-plan Stripe Coupon offers) and Customer Portal management exclusively in `APP_MODE=saas`, seeds paid **Essential (`code="basic"`, `€9.90/mo + IVA`, 14-day trial, 20 non-recharging trial AI credits)** while grandfathering legacy `free-trial` workspaces (`0048_stripe_subscriptions_and_trials`), enforces 1-trial-per-canonical-email via `TrialRedemption`, adds an idempotent `StripeWebhookEvent` processor + `PENDING_CHECKOUT` onboarding gate (`/billing/subscribe/`), adds standalone Platform Admin **Migrate Workspaces** with `billing_provider=STRIPE` drift protection, and ships a Sandbox-locked `/platform-admin/billing-lab/` Test Bench ([`docs/prds/PRD-stripe-subscriptions-wave1.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/stripe_subscription_trials_setup/docs/prds/PRD-stripe-subscriptions-wave1.md)).

---

## 2. Tech Stack & Dependencies
- **Language / Runtime:** Python 3.13+
- **Framework:** Django 5.x
- **Database:** SQLite (default for `APP_MODE=storefront` and fast unit testing) and **PostgreSQL** (`dj-database-url` + `psycopg[binary]` via `DATABASE_URL` for isolated `APP_MODE=saas` multi-tenant production).
- **Transactional Email:** **Mailjet** SMTP (`in-v3.mailjet.com:587`, TLS via `MAILJET_API_KEY` / `MAILJET_SECRET_KEY` and `DEFAULT_FROM_EMAIL`) for SaaS email verification and password resets, with automatic `console` / `locmem` fallback in `DEBUG` and tests.
- **Database Backup & Disaster Recovery:** Native SQLite Online Backup API (`sqlite3.Connection.backup()`) + `gzip` compression + automated upload to OCI Object Storage bucket via `boto3` / `django-storages` with automated retention lifecycle pruning.
- **Cloud Object Storage:**
  - Oracle Cloud Infrastructure (OCI) Object Storage bucket.
  - Integration options:
    - **Recommended:** `django-storages[boto3]` leveraging OCI's native Amazon S3-compatible API endpoint (`https://{namespace}.compat.objectstorage.{region}.oraclecloud.com`) with OCI Customer Secret Keys.
    - **Alternative:** Custom Django Storage backend powered by the official `oci` Python SDK with API Key / PEM credentials.
  - Zero local disk footprint: In-memory image compression via `io.BytesIO` / `ContentFile` before upload.
- **Internationalization (i18n):**
  - Django `LocaleMiddleware` for automatic browser language negotiation (`Accept-Language` header).
  - Django translation system (`django.utils.translation`, `{% load i18n %}`, `{% trans %}`).
  - Standard PO/MO message catalogs (`locale/es/LC_MESSAGES/django.po`).
  - `polib` Python library for portable compilation of `.po` files to binary `.mo` catalogs directly on Windows without requiring external GNU gettext binaries.
- **Image Processing:** Pillow (`PIL`) for validation and automated postprocessing (converting uploaded photos to `.webp` with quality optimization to save storage).
- **AI Integration:** Google Gemini API (`google-genai` / Gemini 2.5/1.5 Flash multimodal).
- **Frontend / Styling:** Django Templates + Tailwind CSS (via CDN) + lightweight Vanilla JavaScript (clipboard copy, multi-image preview, async AI generation feedback).
- **Currency:** Euro (`€`) default formatting.
- **Archive / Zip:** Python standard library `zipfile` for bundling photos on download directly from storage stream.
- **Bot & Abuse Protection:** Cloudflare Turnstile (`challenges.cloudflare.com/turnstile/v0/api.js` client widget + server-side verification against `/siteverify`).
- **Environment Management:** `python-dotenv` for local `.env` configuration.

---

## 3. Commands
```bash
# Environment Setup
python -m venv .venv
.venv\Scripts\Activate.ps1       # Windows PowerShell
pip install -r requirements-dev.txt

# Database Migrations
python manage.py makemigrations
python manage.py migrate

# Create Superuser (Admin / Manager)
python manage.py createsuperuser

# Compile Translation Catalogs (.po -> .mo)
python manage.py compile_locales

# Automated Database Backup to OCI Object Storage
python manage.py backup_db                  # Daily automated or manual backup
python manage.py backup_db --local-only     # Save locally without cloud upload
python manage.py backup_db --dry-run        # Simulate backup and retention pruning

# Run Development Server
python manage.py runserver

# Testing & Quality
python manage.py test
ruff check .
```

---

## 4. Project Structure
```text
epic-tesla/
├── manage.py
├── requirements.txt
├── pyproject.toml
├── .env.example
├── config/
│   ├── __init__.py
│   ├── settings.py               # Configured with LANGUAGES, LOCALE_PATHS, LocaleMiddleware
│   ├── urls.py
│   └── wsgi.py
├── locale/                       # Project-level translation catalogs
│   ├── en/
│   │   └── LC_MESSAGES/
│   │       ├── django.po
│   │       └── django.mo
│   └── es/
│       └── LC_MESSAGES/
│           ├── django.po         # Spanish UI translations
│           └── django.mo         # Compiled binary catalog
├── inventory/
│   ├── __init__.py
│   ├── admin.py                  # Django admin registration
│   ├── apps.py
│   ├── models.py                 # Product, ProductImage, DatabaseBackupLog
│   ├── forms.py                  # ProductIntakeForm, ProductUpdateForm (localized labels/errors)
│   ├── urls.py
│   ├── permissions.py
│   ├── views.py                  # Localized messages and templates
│   ├── management/
│   │   └── commands/
│   │       ├── setup_roles.py
│   │       ├── compile_locales.py # Python-native PO to MO compiler using polib
│   │       └── backup_db.py       # Automated SQLite hot-backup command
│   ├── services/
│   │   ├── __init__.py
│   │   ├── ai_service.py         # Gemini Multimodal Vision integration
│   │   ├── image_service.py      # Pillow WebP conversion and optimization
│   │   ├── turnstile_service.py  # Cloudflare Turnstile token validation service
│   │   └── backup_service.py     # SQLite online backup, gzip compression & OCI upload service
│   ├── templates/
│   │   ├── registration/
│   │   │   └── login.html        # Localized login template with Turnstile widget
│   │   ├── admin/
│   │   │   └── login.html        # Django admin login with Turnstile challenge
│   │   └── inventory/
│   │       ├── base.html         # Localized layout, navbar, language selector
│   │       ├── intake.html       # Localized mobile intake form
│   │       ├── dashboard.html    # Localized catalog dashboard & filter tabs
│   │       └── product_detail.html # Localized staging view & copy buttons
│   └── static/
│       ├── css/
│       └── js/
├── media/                        # User-uploaded product photos (saved as .webp)
├── tests/
│   ├── test_models.py
│   ├── test_views.py
│   ├── test_auth.py
│   ├── test_intake.py
│   ├── test_dashboard.py
│   ├── test_zip_download.py
│   ├── test_image_service.py
│   ├── test_ai_service.py
│   ├── test_i18n.py              # Language negotiation and translation tests
│   ├── test_storage.py           # OCI Object Storage integration & upload tests
│   ├── test_marketplace_sites.py # Marketplace platforms and product listing links tests
│   ├── test_turnstile.py         # Cloudflare Turnstile challenge and verification tests
│   └── test_backup.py            # SQLite online backup, compression & retention tests
└── docs/
    ├── intent/
    │   └── secondhand-inventory-app.md
    ├── prds/
    │   ├── PRD-dynamic-ai-configuration.md
    │   ├── PRD-multilanguage-support.md
    │   ├── PRD-oracle-object-storage.md
    │   ├── PRD-pagination-and-search.md
    │   ├── PRD-user-management-django-admin.md
    │   ├── PRD-product-marketplace-sites-tracking.md
    │   ├── PRD-cloudflare-turnstile-login-protection.md
    │   └── PRD-sqlite-automated-cloud-backup.md
    └── SPEC.md
```

---

## 4.1 Code Style
- **Conventions:** Follow PEP 8 and Django conventions. Ruff is configured as the linter (`pyproject.toml`).
- **Typing:** Use Python 3.13+ type hints on service methods and helper utilities (e.g. `product: Product, language: str = "en" -> dict[str, str]`).
- **Localization:** Every user-facing string must be wrapped with `gettext_lazy as _` in models/forms and `gettext as _` in views. Templates must use `{% trans "..." %}`.
- **Example Snippet:**
```python
from django.db import models
from django.utils.translation import gettext_lazy as _

class MarketplaceSite(models.Model):
    name = models.CharField(max_length=100, unique=True, verbose_name=_("Site Name"))
    slug = models.SlugField(max_length=100, unique=True, blank=True, verbose_name=_("Slug"))
    base_url = models.URLField(max_length=255, blank=True, default="", verbose_name=_("Base URL"))
    is_active = models.BooleanField(default=True, db_index=True, verbose_name=_("Is Active"))
    order = models.PositiveIntegerField(default=0, verbose_name=_("Display Order"))

    class Meta:
        ordering = ["order", "name"]
        verbose_name = _("Marketplace Site")
        verbose_name_plural = _("Marketplace Sites")

    def __str__(self) -> str:
        return self.name
```

---

## 4.2 Testing Strategy
- **Framework:** Django standard `django.test.TestCase` run via `.venv\Scripts\python.exe manage.py test`.
- **Location:** Project `tests/` directory with targeted modules (e.g. `tests/test_marketplace_sites.py`).
- **Coverage:**
  - Unit tests for models (validation, unique constraints, ordering, string representation).
  - Admin integration tests (permissions gating with `ManagerAdminSite`, inline rendering, actions).
  - View tests for product detail page (link rendering, form submission, CSRF, URL validation, unauthorized role checks).
  - Internationalization tests for Spanish catalog translation of new models, forms, and admin labels.
  - Zero mock-leaks: Mock external network calls (e.g. OCI, Gemini) so the test suite runs fully offline in seconds.

---

## 5. Data Models

### 5.1 `Product`
| Field | Type | Attributes | Description |
|---|---|---|---|
| `id` | UUID/AutoField | Primary Key | Unique product identifier |
| `raw_note` | TextField | blank=True | Original raw notes taken by assistant (preserved, user language) |
| `ai_title` | CharField | max_length=255, blank=True | AI-generated marketplace title (editable) |
| `ai_description` | TextField | blank=True | AI-generated marketplace listing copy (editable) |
| `sale_price` | DecimalField | max_digits=10, decimal_places=2, null=True, blank=True | Target or final sale price in Euros (€) |
| `estimated_retail_price` | DecimalField | max_digits=10, decimal_places=2, null=True, blank=True | Estimated original retail price when brand new (MSRP, €) |
| `estimated_resale_price` | DecimalField | max_digits=10, decimal_places=2, null=True, blank=True | Estimated secondhand market resale value (€) |
| `batch_session` | ForeignKey(IntakeBatchSession) | null=True, blank=True, on_delete=SET_NULL, related_name='products' | Intake uploading session during which item was cataloged |
| `status` | CharField | max_length=20, default='draft', db_index=True | Lifecycle state: `draft`, `awaiting_info`, `ready`, `sold`, `blocked` |
| `is_sold` | BooleanField | default=False | Status indicating if item has been sold (synchronized with status='sold') |
| `sold_at` | DateTimeField | null=True, blank=True | Timestamp when marked as sold |
| `sold_channel_type` | CharField | max_length=20, blank=True, default="", choices=[in_store, marketplace, other], db_index=True | Channel through which product was sold |
| `sold_marketplace` | ForeignKey(MarketplaceSite) | null=True, blank=True, on_delete=SET_NULL, related_name='sold_products' | Marketplace platform where the sale occurred (if sold on marketplace) |
| `sold_channel_notes` | CharField | max_length=255, blank=True, default="" | Optional sale ticket #, buyer reference, or order notes |
| `is_deleted` | BooleanField | default=False, db_index=True | Whether the product is soft-deleted and moved to the erased trash category |
| `deleted_at` | DateTimeField | null=True, blank=True | Timestamp when moved to trash |
| `deleted_by` | ForeignKey(User) | null=True, blank=True, on_delete=SET_NULL, related_name='deleted_products' | Manager who moved the product to trash |
| `created_by` | ForeignKey(User) | null=True, on_delete=SET_NULL | User who cataloged the item |
| `created_at` | DateTimeField | auto_now_add=True | Creation timestamp |
| `updated_at` | DateTimeField | auto_now=True | Last modification timestamp |

### 5.2 `ProductImage`
| Field | Type | Attributes | Description |
|---|---|---|---|
| `id` | AutoField | Primary Key | Unique image identifier |
| `product` | ForeignKey(Product) | related_name='images', on_delete=CASCADE | Parent product |
| `image` | ImageField | upload_to='products/%Y/%m/' | Uploaded image file (auto-converted to WebP) |
| `order` | PositiveIntegerField | default=0 | Display order (primary image is order 0) |
| `created_at` | DateTimeField | auto_now_add=True | Upload timestamp |

### 5.3 `AIPromptConfiguration`
| Field | Type | Attributes | Description |
|---|---|---|---|
| `id` | AutoField | Primary Key | Unique configuration identifier |
| `language` | CharField | max_length=10, choices=[('es', 'Español'), ('en', 'English')] | Target language code |
| `model_name` | CharField | max_length=64, default="gemini-2.5-flash" | Gemini model identifier (free-form text, e.g. gemini-2.5-flash, gemini-2.5-pro) |
| `temperature` | FloatField | default=0.3, validators=[0.0-1.0] | LLM generation sampling temperature |
| `system_instruction` | TextField | blank=False | Editable copywriting guidelines and marketplace formatting rules |
| `is_active` | BooleanField | default=True | Active profile toggle for this language (enforces max 1 active per language) |
| `created_at` | DateTimeField | auto_now_add=True | Configuration creation timestamp |
| `updated_at` | DateTimeField | auto_now=True | Last modification timestamp |

### 5.4 `MarketplaceSite`
| Field | Type | Attributes | Description |
|---|---|---|---|
| `id` | AutoField | Primary Key | Unique site identifier |
| `name` | CharField | max_length=100, unique=True | Marketplace name (e.g., Wallapop, Vinted, eBay, Milanuncios) |
| `slug` | SlugField | max_length=100, unique=True, blank=True | URL slug and programmatic identifier |
| `base_url` | URLField | max_length=255, blank=True, default="" | Base URL / portal home (e.g., https://es.wallapop.com) |
| `is_active` | BooleanField | default=True, db_index=True | Whether platform is active and displayed in listing link forms |
| `order` | PositiveIntegerField | default=0 | Display ordering in UI lists and forms |
| `created_at` | DateTimeField | auto_now_add=True | Platform creation timestamp |
| `updated_at` | DateTimeField | auto_now=True | Platform update timestamp |

### 5.5 `ProductListingLink`
| Field | Type | Attributes | Description |
|---|---|---|---|
| `id` | AutoField | Primary Key | Unique link identifier |
| `product` | ForeignKey(Product) | related_name='listing_links', on_delete=CASCADE | Parent staged product |
| `site` | ForeignKey(MarketplaceSite) | related_name='product_links', on_delete=CASCADE | Marketplace site platform |
| `url` | URLField | max_length=1000 | Direct external URL to the live listing ad |
| `is_active` | BooleanField | default=True | Whether the ad is currently active / published |
| `created_at` | DateTimeField | auto_now_add=True | Link creation timestamp |
| `updated_at` | DateTimeField | auto_now=True | Link modification timestamp |

Constraints: `UniqueConstraint(fields=['product', 'site'], name='unique_product_site_link')`

### 5.6 `ProductClarification`
| Field | Type | Attributes | Description |
|---|---|---|---|
| `id` | AutoField | Primary Key | Unique clarification question identifier |
| `product` | ForeignKey(Product) | related_name='clarifications', on_delete=CASCADE | Parent product under review |
| `category` | CharField | max_length=30, choices=[measurements, tag_composition, flaws_condition, material_authenticity, general] | Question category for structured classification |
| `is_direct_note` | BooleanField | default=False, db_index=True | Whether entry is a direct post-intake note (True) or a pending manager doubt (False) |
| `question` | TextField | max_length=2000, blank=False | Clarification question submitted by manager (or note summary for direct notes) |
| `asked_by` | ForeignKey(User) | null=True, blank=True, on_delete=SET_NULL, related_name='asked_clarifications' | User who posted the question or direct note |
| `answer` | TextField | max_length=3000, blank=True, default="" | Response submitted by assistant (or note content for direct notes) |
| `answered_by` | ForeignKey(User) | null=True, blank=True, on_delete=SET_NULL, related_name='answered_clarifications' | Assistant who answered the question (or author for direct notes) |
| `status` | CharField | max_length=20, default='pending', choices=[pending, resolved] | Status of the clarification request |
| `created_at` | DateTimeField | auto_now_add=True | Question submission timestamp |
| `answered_at` | DateTimeField | null=True, blank=True | Answer timestamp |

### 5.7 `DatabaseBackupLog`
| Field | Type | Attributes | Description |
|---|---|---|---|
| `id` | AutoField | Primary Key | Unique backup log identifier |
| `filename` | CharField | max_length=255 | Name of the generated backup archive (e.g. `db_20261014_030000.sqlite3.gz`) |
| `remote_path` | CharField | max_length=500 | Storage object path in OCI Object Storage bucket (or local path if local-only) |
| `file_size` | BigIntegerField | default=0 | Compressed backup archive size in bytes |
| `duration_seconds` | FloatField | default=0.0 | Total backup execution time in seconds |
| `status` | CharField | max_length=20, default='success', choices=[('success', 'Success'), ('failed', 'Failed')] | Execution outcome status |
| `trigger_type` | CharField | max_length=20, default='scheduled', choices=[('scheduled', 'Scheduled / CLI'), ('manual', 'Manual / Admin')] | How the backup was initiated |
| `triggered_by` | ForeignKey(User) | null=True, blank=True, on_delete=SET_NULL | User who initiated manual backup (null for scheduled/CLI runs) |
| `error_message` | TextField | blank=True, default="" | Detailed exception trace or error description if backup failed |
| `created_at` | DateTimeField | auto_now_add=True | Execution timestamp |

### 5.8 `PushSubscription`
| Field | Type | Attributes | Description |
|---|---|---|---|
| `id` | AutoField | Primary Key | Unique push subscription identifier |
| `user` | ForeignKey(User) | related_name='push_subscriptions', on_delete=CASCADE | Subscribed user (manager or assistant) |
| `endpoint` | URLField | max_length=1000, unique=True | Unique browser push service endpoint URL |
| `p256dh` | CharField | max_length=255 | Client public encryption key (Base64URL) |
| `auth` | CharField | max_length=255 | Client authentication secret (Base64URL) |
| `user_agent` | CharField | max_length=500, blank=True, default="" | Subscribing device user agent string |
| `is_active` | BooleanField | default=True, db_index=True | Whether subscription is active and deliverable |
| `created_at` | DateTimeField | auto_now_add=True | Subscription registration timestamp |
| `updated_at` | DateTimeField | auto_now=True | Last subscription update timestamp |

### 5.9 `ProductStatusLog`
| Field | Type | Attributes | Description |
|---|---|---|---|
| `id` | AutoField | Primary Key | Unique status change log identifier |
| `product` | ForeignKey(Product) | related_name='status_logs', on_delete=CASCADE | Parent product whose state changed |
| `from_status` | CharField | max_length=20, null=True, blank=True | Previous lifecycle status (null for initial creation) |
| `to_status` | CharField | max_length=20 | New lifecycle status |
| `changed_by` | ForeignKey(User) | null=True, blank=True, on_delete=SET_NULL | User who initiated the state change (null for automated system events) |
| `trigger` | CharField | max_length=50, blank=True, default="" | Machine trigger code (e.g. intake, clarification_opened, etc.) |
| `notes` | TextField | blank=True, default="" | Human-readable explanation or context |
| `created_at` | DateTimeField | auto_now_add=True, db_index=True | Exact timestamp of state change |

### 5.10 `IntakeBatchSession`
| Field | Type | Attributes | Description |
|---|---|---|---|
| `id` | AutoField | Primary Key | Unique intake batch session identifier |
| `assistant` | ForeignKey(User) | related_name='intake_batches', on_delete=CASCADE | Sourcing assistant who cataloged the items |
| `started_at` | DateTimeField | default=timezone.now | Timestamp of the first item intake in the batch |
| `last_activity_at` | DateTimeField | default=timezone.now, db_index=True | Timestamp of the most recent item intake in the batch |
| `product_count` | PositiveIntegerField | default=1 | Total count of products cataloged during this session |
| `is_notified` | BooleanField | default=False, db_index=True | Whether consolidated push alert has been dispatched to managers |
| `closed_at` | DateTimeField | null=True, blank=True | Timestamp when session was finalized and marked closed |
| `created_at` | DateTimeField | auto_now_add=True | Creation timestamp |
| `updated_at` | DateTimeField | auto_now=True | Modification timestamp |

### 5.11 `PolicyClause`
| Field | Type | Attributes | Description |
|---|---|---|---|
| `id` | AutoField | Primary Key | Unique policy clause identifier |
| `code` | CharField | max_length=40, unique=True, db_index=True | Clause code (e.g. `GLB-101`, `VT-201`, `WP-301`) |
| `site` | ForeignKey(MarketplaceSite) | null=True, blank=True, on_delete=CASCADE, related_name='policy_clauses' | Target marketplace site (`null` for Global / Storefront rules) |
| `category` | CharField | max_length=80, default='General' | Policy domain category |
| `severity` | CharField | max_length=20, choices=[critical, high, medium], db_index=True | Violation severity level |
| `title_es` | CharField | max_length=200 | Clause title in Spanish |
| `title_en` | CharField | max_length=200, blank=True, default="" | Clause title in English |
| `description_es` | TextField | blank=False | Full clause description in Spanish |
| `description_en` | TextField | blank=True, default="" | Full clause description in English |
| `hard_block_keywords` | JSONField | default=list, blank=True | Deterministic lowercase keywords/phrases triggering Stage 1 match |
| `embedding_vector` | JSONField | default=list, blank=True | Cached semantic embedding vector for Stage 1 cosine matching |
| `is_active` | BooleanField | default=True, db_index=True | Whether clause is active in evaluations |
| `updated_at` | DateTimeField | auto_now=True | Modification timestamp |

---

## 6. Key Features & Workflows

### 6.1 Assistant Intake (Mobile-First)
- URL: `/intake/`
- Accessibility: Sourcing Assistant & Manager.
- Features:
  - Responsive, high-contrast mobile form.
  - Multi-file image selector (`<input type="file" multiple accept="image/*" capture="environment">`).
  - Limits: Max 10 images per product, up to 10MB each.
  - Automatic backend postprocessing: Images converted to `.webp` format upon save.
  - Raw notes input area.
  - Instant client-side thumbnail previews before uploading.
  - Quick submit with visual feedback.
  - Full Spanish UI localization when accessed from a Spanish browser.

### 6.2 Manager Dashboard & Product Catalog
- URL: `/` or `/dashboard/`
- Accessibility: All authenticated users (with role-based actions).
- Features:
  - Filterable by status: `All` / `Todos`, `Active` / `Activo`, `Sold` / `Vendido`.
  - Search by title or raw note keyword.
  - Card/Table view displaying primary photo, title/note preview, price in `€`, status badge, and date.

### 6.3 Product Detail & Staging Hub
- URL: `/products/<pk>/`
- Features:
  - **Photo Gallery:** Grid of all attached photos with zoom/lightbox preview.
  - **ZIP Download:** Button to download an in-memory `.zip` archive containing all optimized `.webp` photos named `product_<id>_img_<index>.webp`.
  - **Preserved Note:** Dedicated read-only view of the assistant's original field note.
  - **AI Generation Engine:** "Generate AI Listing" button calling Gemini Multimodal Vision with attached images and `raw_note`. Returns structured JSON (`title`, `description`).
  - **One-Click Copy:** Fast copy buttons for Title and Description to paste directly into marketplace listing windows.
  - **Sales Management:** Form to update `sale_price` (in `€`) and toggle `is_sold`.
  - **Marketplace Links Card:** Dedicated visual section listing all active marketplace platforms (Wallapop, Vinted, eBay, Milanuncios, etc.). For each platform, display live ad link (clickable in new tab), one-click copy URL button, and input/controls to add, edit, or delete external listing links.

### 6.4 Internationalization & Localization (i18n / l10n)
- **Automatic Language Negotiation & Manual Switcher:**
  - `LocaleMiddleware` configured immediately after `SessionMiddleware` and before `CommonMiddleware`.
  - Determines user language via `Accept-Language` HTTP header sent by the client browser.
  - If language starts with `es` (e.g., `es`, `es-ES`, `es-MX`, `es-AR`), activate Spanish (`es`).
  - For all other languages (`en`, `fr`, `de`, etc.), cleanly fall back to `LANGUAGE_CODE = 'en'`.
  - **Manual Language Switcher:** A clean, accessible toggle in the navigation header (`[🇬🇧 EN | 🇪🇸 ES]`) powered by Django's built-in `set_language` view, enabling users to manually override browser settings at will.
- **Coverage:**
  - Templates wrapped with `{% load i18n %}` and `{% trans "..." %}` / `{% blocktrans %}...{% endblocktrans %}`.
  - Python files wrapped with `from django.utils.translation import gettext_lazy as _`.
  - Flash messages, validation errors, and form labels localized into Spanish.

### 6.5 Cloud Asset Storage (Oracle Cloud Infrastructure Object Storage)
- **Target Storage Backend:** Oracle Cloud Infrastructure (OCI) Object Storage bucket.
- **Decoupled Architecture:**
  - Product photos are stored in the OCI Object Storage bucket rather than the local filesystem.
  - Image processing (Pillow orientation correction and WebP conversion) happens strictly in-memory (`io.BytesIO` / `ContentFile`).
  - Processed WebP images are uploaded directly to OCI under `products/%Y/%m/product_<hash>.webp`.
  - Local `media/products/` directory remains unused for permanent storage.
- **Serving & Downloads:**
  - Staging detail and dashboard templates render image URLs pointing directly to the OCI Object Storage bucket.
  - In-memory ZIP packaging (`product_download_zip_view`) streams image bytes from the storage backend directly into the download archive without reading from local disk.
  - AI listing generation (`ai_service.py`) accesses image content via Django's storage API (`img_obj.image.open('rb')`).

### 6.6 Catalog Pagination & Multi-Field Search
- **Server-Side Pagination:**
  - Primary catalog overview (`dashboard_view`) capped at **20 items per page** (`PAGE_SIZE = 20`) via `django.core.paginator.Paginator`.
  - Robust page resolution using `paginator.get_page(page_number)` to gracefully handle non-integer or out-of-range page requests.
  - Elided page range display (`get_elided_page_range(page_obj.number, on_each_side=2, on_ends=1)`).
  - Query string retention: Page navigation links preserve active search (`q`) and status filter (`status`) parameters.
  - Responsive pagination component: Mobile shows clean prev/next; desktop displays elided numbered buttons and item counter.
- **Multi-Field Search:**
  - Text Search: Case-insensitive containment across `ai_title`, `raw_note`, and `ai_description`.
  - Date Search: Automated date string parsing supporting standard formats:
    - ISO: `YYYY-MM-DD`
    - Slashed / Hyphenated: `DD/MM/YYYY`, `DD-MM-YYYY`, `MM/DD/YYYY`, `MM-DD-YYYY`
    - Year-Month: `YYYY-MM`
    - Year: `YYYY`
    Matches `created_at__date` and `sold_at__date` when recognized as a valid date.
  - Unified UX: Manager enters either text, a date, or both without needing separate search fields.

### 6.7 Marketplace Sites & External Listing Tracking
- **Configurable Platforms (`MarketplaceSite`):**
  - Store managers can create, edit, sort, and deactivate marketplace sites via Django Administration (`/admin/`).
  - Fields include `name`, `slug`, `base_url`, `is_active`, and `order`.
  - Default sites seeded automatically: Wallapop, Vinted, Milanuncios, eBay.
  - Flexibility: Adding new platforms (e.g. Vestiaire Collective, Todocoleccion, Etsy) requires zero code modifications or schema migrations.
- **Product Listing Links (`ProductListingLink`):**
  - Connects a `Product` to a `MarketplaceSite` with the live ad `url`.
  - Enforces uniqueness per `(product, site)` tuple so each product has at most one live listing URL per platform.
  - Displayed on `/products/<pk>/` with platform badges, one-click copy buttons, and direct external navigation with `target="_blank" rel="noopener noreferrer"`.
  - Inline editing and link deletion directly on the product detail page and in Django admin.

### 6.8 Dashboard Marketplace Platform Filtering
- **Dynamic Platform Selector:**
  - Integrated into the `/dashboard/` filter toolbar adjacent to the status tabs and search bar.
  - Displays a dropdown selector containing "All Platforms" / "Todas las plataformas" (default) plus all platforms that currently have at least one product with an active published listing link (`product_links__is_active=True`).
  - Platforms with 0 published items are strictly omitted to eliminate empty query dead-ends.
  - Option labels display platform name and count of published products (e.g., `Wallapop (12)`).
- **Multi-Filter State Preservation:**
  - Filtering parameter: `?platform=<slug>` (e.g. `?platform=wallapop`).
  - Fully combinable with `status` (`all`, `active`, `sold`), search query (`q`), and pagination (`page`).
  - Switching status tabs preserves the active platform filter.
  - Submitting or clearing search queries preserves the active platform filter.
  - Pagination links (`query_string`) preserve the active platform filter.
- **Query Performance & Deduplication:**
  - Filter applied using `products.filter(listing_links__site__slug=platform_filter, listing_links__is_active=True).distinct()`.
  - Platforms with published counts fetched with a single optimized aggregate query:
    `MarketplaceSite.objects.filter(product_links__is_active=True).annotate(published_count=Count('product_links__product', filter=Q(product_links__is_active=True), distinct=True)).filter(published_count__gt=0).order_by('order', 'name')`.

### 6.9 Product Clarifications & Staging Feedback Loop
- **Lifecycle Progression:**
  - `DRAFT`: Initial status when an assistant finishes intake on `/intake/`.
  - `AWAITING_INFO`: Transitioned automatically when a manager posts a clarification question on `/products/<pk>/`.
  - `READY`: Transitioned when all open questions on a product are resolved, ready for AI copy generation and marketplace listing.
  - `SOLD`: Item marked as sold. Legacy `is_sold` column kept synchronized.
  - `BLOCKED`: Item flagged as unsellable, counterfeit, or irreparable. Excluded from active listing workflows.
- **Clarification Categories:**
  - Categorized chips on staging UI: *Medidas / Tallas*, *Etiqueta / Composición / Marca*, *Defectos / Desgaste / Manchas*, *Material / Autenticidad*, *Consulta general*.
- **Assistant Notification & Discovery:**
  - Global context processor `inventory.context_processors.notifications` computes `pending_clarifications_count`.
  - Top navigation bar renders a high-visibility badge: `❓ Dudas (X)` for authenticated assistants and managers.
  - Mobile intake view (`/intake/`) displays a subtle dismissible alert banner informing assistants when items await their feedback.
- **Mobile Answering Flow:**
  - Assistants navigate directly from the notification badge to the awaiting product or the filtered dashboard (`?status=awaiting_info`).
  - On `/products/<pk>/`, assistants can view pending questions, submit concise answers, and mark the question resolved.
  - Submitting the final pending answer prompts the manager: *"✨ Nuevos datos disponibles — Regenerar descripción con IA"*.

### 6.10 Cloudflare Turnstile Bot & Login Protection
- **Purpose & Architecture:**
  - Secures the public authentication view (`/login/` / `CustomLoginView`) against automated brute-force attacks and credential stuffing without degrading the experience of warehouse sourcing assistants and managers.
  - Privacy-first and frictionless: Evaluates browser telemetry and proof-of-work in the background without interactive image puzzle challenges.
- **Client-Side Widget Integration (`inventory/templates/registration/login.html`):**
  - API script loaded asynchronously: `<script src="https://challenges.cloudflare.com/turnstile/v0/api.js" async defer></script>` only when `TURNSTILE_ENABLED=True`.
  - Challenge container placed directly above the "Iniciar sesión" submit button:
    `<div class="cf-turnstile my-3" data-sitekey="{{ TURNSTILE_SITE_KEY }}" data-theme="light"></div>`.
  - Automatically populates the POST payload with the challenge token in field `cf-turnstile-response`.
- **Server Verification Service (`inventory/services/turnstile_service.py`):**
  - Dedicated service function `verify_turnstile_token(token: str, remote_ip: str | None = None) -> bool`.
  - Dispatches HTTP POST to Cloudflare's validation endpoint: `https://challenges.cloudflare.com/turnstile/v0/siteverify` with fields:
    - `secret`: `settings.TURNSTILE_SECRET_KEY`
    - `response`: `token` (`cf-turnstile-response`)
    - `remoteip`: optional client IP
  - Enforces a 5.0-second HTTP request timeout.
  - Fail-closed in production: Returns `False` on timeouts, network errors, or non-200 responses, preventing bot bypass.
- **Form & View Integration (`inventory/forms.py` & `inventory/views.py`):**
  - Subclass `TurnstileAuthenticationForm(AuthenticationForm)` overriding `clean()`:
    - Evaluates Turnstile token when `settings.TURNSTILE_ENABLED` is `True`.
    - Validates token before expensive password hashing to shield database and CPU from bot floods.
    - Raises localized `ValidationError`:
      - Missing token: `_("Please complete the security challenge.")` / `_("Por favor, completa la verificación de seguridad.")`
      - Invalid/expired token: `_("Security verification failed. Please try again.")` / `_("Error en la verificación de seguridad. Por favor, inténtalo de nuevo.")`
  - `CustomLoginView` adopts `authentication_form = TurnstileAuthenticationForm` and passes `TURNSTILE_SITE_KEY` and `TURNSTILE_ENABLED` in context.
- **Environment Configuration & Testing Isolation:**
  - Settings: `TURNSTILE_SITE_KEY`, `TURNSTILE_SECRET_KEY`, `TURNSTILE_ENABLED` (boolean, defaults `False` if keys omitted), `TURNSTILE_TIMEOUT` (default `5.0`).
  - Official Cloudflare test dummy keys supported for offline development and testing:
    - Always passes: Sitekey `1x00000000000000000000AA`, Secret `1x0000000000000000000000000000000AA`.
    - Always fails: Sitekey `2x00000000000000000000AB`, Secret `2x0000000000000000000000000000000AB`.
  - Unit tests mock external network requests so automated suites run 100% offline without latency.

### 6.11 SQLite Automated Cloud Backup & Disaster Recovery
- **Hot-Backup Mechanism (`inventory/services/backup_service.py`):**
  - Utilizes SQLite native online backup API (`sqlite3.Connection.backup()`).
  - Creates consistent point-in-time database snapshots without locking database tables, terminating active connections, or interrupting ongoing web requests.
- **Gzip Compression Pipeline:**
  - Compresses snapshots with standard library `gzip` (`.sqlite3.gz`), reducing bandwidth and storage usage by ~80-90%.
  - Fallback flag to preserve uncompressed `.sqlite3` when desired.
- **Cloud Upload to OCI Object Storage:**
  - Uploads compressed snapshots directly to the configured OCI Object Storage bucket using the project's S3-compatible backend (`OCIObjectStorage` / `boto3`).
  - Remote key layout: `backups/db/%Y/%m/db_%Y%m%d_%H%M%S.sqlite3.gz` (customizable via `DB_BACKUP_PREFIX`).
- **Retention Lifecycle Management:**
  - Automatically lists remote backups under the backup prefix after every successful backup run.
  - Prunes backups older than `DB_BACKUP_RETENTION_DAYS` (default 30 days) to prevent unbounded storage costs.
- **Audit Logging & Admin Visibility (`DatabaseBackupLogAdmin`):**
  - Logs execution metrics (`file_size`, `duration_seconds`, `status`, `error_message`, `trigger_type`, `remote_path`).
  - Registered in `ManagerAdminSite` restricted to managers.
  - Provides a "Crear copia de seguridad ahora" button / confirmation view allowing store managers to create an on-demand snapshot directly from Django administration.
- **Management Command CLI (`inventory/management/commands/backup_db.py`):**
  - Invoked via `python manage.py backup_db`.
  - Supports `--retention-days <N>`, `--local-only`, `--no-compress`, `--dry-run`, and `--quiet`.
### 6.12 Smart Intake Pre-flight: On-Demand Item Identification & Direct Pricing
- **On-Demand Pre-flight Trigger:**
  - Located on the mobile intake form (`/intake/`).
  - Gated button: "🔍 Identificar producto" (disabled when 0 photos are selected, active when ≥1 photo is chosen).
  - Triggers asynchronous JavaScript `fetch()` to `POST /inventory/intake/identify/` using `FormData` with client-selected image files and current `raw_note`.
  - Non-blocking: Loading indicator indicates *"Analizando fotos con IA..."*; form inputs and submit buttons remain responsive.
- **Vision Pre-flight Service (`inventory/services/ai_service.py`):**
  - Sends image bytes and notes to Gemini Vision (`gemini-2.5-flash`).
  - Structured output using `IntakePreflightSchema`:
    - `identified_title`: concise detected item title.
    - `category`: detected product category.
    - `detected_attributes`: list of visible attributes (color, materials, logos, cuts).
    - `missing_or_recommended_info`: list of actionable tips (e.g. *"Tag with size is not visible"*, *"Underside sole wear not shown"*).
    - `suggested_note`: recommended draft summary.
- **Advisory Guidance Banner & Actionable Shortcut:**
  - Renders above the `raw_note` field upon successful identification.
  - Highlights missing details as bulleted warning tips (amber/blue style).
  - Includes a one-click button: *"Añadir sugerencia a notas"* that appends or sets `suggested_note` into the `raw_note` textarea.
  - Advisory only: Does not prevent or block form submission.
- **Direct Sale Price Capture (`sale_price`):**
  - `ProductIntakeForm` includes an optional `sale_price` field in Euro (`€`).
  - When provided during intake, persisted directly to `Product.sale_price` upon form submission.

### 6.13 Intake Form State Management, Async Protection & Client-Side Validations
- **Form State Machine (`formState`):**
  - Managed in `inventory/templates/inventory/intake.html` via vanilla JavaScript.
  - Three discrete states: `'idle'`, `'identifying'`, and `'submitting'`.
  - **Pre-Flight Identification Mandatory Gate (`hasIdentified`):**
    - The Save button (`#submitBtn`) initializes in a disabled state (`disabled = true`, `opacity-50 cursor-not-allowed`) with helper text `#submitHelpText` informing the user: *"Identifica el producto con IA para habilitar el guardado"* / *"Identify product with AI first to enable saving"*.
    - `#identifyBtn` is enabled as soon as at least 1 photo is selected.
    - Tapping "Identificar producto" triggers analysis. Upon completion (success OR network/timeout error fallback), `hasIdentified = true` unlocks `#submitBtn` into full active emerald styling.
    - If individual photos are added or deleted while photos remain, `hasIdentified` stays true and Save remains enabled. If all photos are deleted, `hasIdentified` resets to false and the Save button is re-disabled.
    - Form submission handler blocks any synthetic or shortcut submits if `!hasIdentified`.
  - **`identifying` State:**
    - Triggered when the assistant clicks "Identificar producto".
    - Disables `#identifyBtn` and displays animated spinner with *"Analizando fotos con IA..."*.
    - Disables `#submitBtn` (`opacity-60 cursor-not-allowed`) with title tooltip: *"Espera a que finalice el análisis con IA..."*.
    - Locks `#dropZone` and `#imageInput` (`pointer-events-none opacity-70`) to prevent file selection changes mid-analysis.
    - Transitions back to `'idle'` upon fetch completion (success or error).
  - **`submitting` State:**
    - Triggered when the user submits valid intake data.
    - Locks `#submitBtn` immediately (`disabled`, `opacity-75 cursor-not-allowed`), displays spinner, and sets text to *"Guardando producto..."*.
    - Disables `#identifyBtn` and locks form fields (`pointer-events-none`) to prevent double-click duplicate submissions.
    - If client validation fails prior to submission, remains in `'idle'` and restores interactivity.
- **Double-Submit Prevention:**
  - Synchronous boolean latch `let isSubmitting = false;` guarantees that rapid successive taps or clicks dispatch at most one HTTP POST request.
  - Form submit handler returns early with `e.preventDefault()` if `isSubmitting` is already true.
- **Accessible Client-Side Validations (No Blocking Popups):**
  - Native `window.alert()` is completely removed from the intake workflow.
  - An inline banner `#intakeClientAlert` (`role="alert"`, `aria-live="polite"`) presents clean warning and error messages.
  - **Zero Photos Guard:** If the form is submitted with 0 photos, displays an inline message (*"Por favor, adjunta al menos una foto del producto antes de guardar."*), rings the dropzone in warning rose/amber, and scrolls into view.
  - **Max 10 Images Guard:** Selecting >10 images rejects the batch, resets the file input, and displays an inline warning banner (*"Has seleccionado más de 10 fotos. Por favor, selecciona un máximo de 10 imágenes."*).
  - **File Size Guard (10MB limit):** Inspects `file.size > 10 * 1024 * 1024` on each selected file before network transmission. If any file exceeds 10MB, cancels selection and displays an inline error with the file name and size in MB.
  - **Price Field Guard:** Validates `sale_price >= 0` and within `9999999.99` bounds.
- **Fail-Safe Recovery:**
  - If any asynchronous fetch or network error occurs, or if `beforeunload` or page reload is triggered, the state safely resets to `'idle'` with controls re-enabled so the user is never stranded.

### 6.14 Responsive Mobile Navigation Header & Collapsible Drawer
- **Responsive Breakpoint:**
  - Tailwind breakpoint `md:` (768px) divides mobile and desktop navigation.
- **Desktop Navigation (`≥ md` / ≥ 768px):**
  - Mobile menu toggle button `#mobile-menu-button` is hidden (`md:hidden`).
  - Standard horizontal navigation links (Intake, Dashboard, Doubts badge, Admin for managers) and language switcher form remain visible (`hidden md:flex`).
  - User greeting, role badge, and Sign Out button remain visible in the top bar.
- **Mobile Header Bar (`< md` / < 768px):**
  - Standard horizontal navigation and inline language switcher are hidden.
  - Top header bar declutters down to:
    1. App Brand logo (`📦 2ndHand Staging`).
    2. Compact urgent attention pill: displays `❓ {{ pending_clarifications_count }}` if unresolved clarifications exist.
    3. Mobile Menu Toggle Button (`#mobile-menu-button`): Minimum 44×44px touch target, displaying an animated SVG hamburger icon (☰) when closed and an "✕" close icon when open.
- **Mobile Drawer Panel (`#mobile-menu`):**
  - Positioned directly below the sticky header bar (`bg-white border-b border-slate-200 shadow-lg`).
  - Hidden by default (`hidden`).
  - Accessible vertical stack containing:
    1. **User Identity & Role Card:** Displays username and localized role badge (e.g. `👤 Conectado como: assistant (Asistente)`).
    2. **Primary Navigation Links:**
       - 📷 Nueva Entrada (`inventory:intake`): Styled with prominent accent background for fast field access.
       - 📊 Catálogo / Dashboard (`inventory:dashboard`).
       - ❓ Dudas pendientes (`inventory:dashboard?status=awaiting_info`): Includes item count badge if pending questions exist.
       - ⚙️ Panel de Administración (`/admin/`): Rendered conditionally for users with manager permissions.
    3. **Segmented Language Switcher:** Full-width bilingual switcher with clear flag icons and labels (`🇬🇧 English` / `🇪🇸 Español`) utilizing existing `set_language` form endpoints and CSRF tokens.
    4. **Sign Out Action:** Clean, separated logout button to prevent accidental clicks.
- **Accessibility & Interaction Contract:**
  - `#mobile-menu-button`: Attributes `aria-expanded="false"`, `aria-controls="mobile-menu"`, and localized `aria-label`.
  - Toggling updates `aria-expanded="true"` and swaps the inner SVG between hamburger and close icons.
  - Keyboard: Pressing `Escape` while `#mobile-menu` is open immediately closes the drawer and restores focus to `#mobile-menu-button`.
  - Click Outside: Clicking anywhere outside the mobile menu closes the drawer.
  - Viewport Resize: Resizing window above 768px automatically ensures the drawer resets to closed state.
  - Test Invariant Preservation: All existing navigation token IDs and classes (`badge-pending-clarifications`, `name="language"`, `value="en"`, `value="es"`, `"Sign Out"`) remain present in the DOM for automated testing compatibility.

### 6.15 Intake Photo Preview Management, Deletion & FileList Synchronization
- **Client-Side File State (`selectedFiles`):**
  - An internal JavaScript array `selectedFiles: File[]` maintains the live set of chosen image files on `/intake/`.
  - Incremental photo capture: Selecting or snapping additional photos appends valid images to `selectedFiles` up to the 10-image maximum, rather than erasing previously selected photos.
- **FileList Synchronization Engine (`syncFileInput`):**
  - Employs standard HTML5 `DataTransfer` to mutate `imageInput.files = dt.files` whenever photos are added or deleted.
  - Guarantees that form submission dispatches only the active, curated photo set.
- **Interactive Preview Card (`#previewGrid`):**
  - Aspect-square thumbnail container with rounded corners and border.
  - Top-left index badge `#N` (`bg-black/60 text-white text-[10px] font-bold px-1.5 py-0.5 rounded-full`).
  - Top-right accessible delete button ("✕"):
    - Touch target: Minimum 44×44px interactive tap area.
    - Visual button: 28×28px circular button with red/rose accent (`bg-rose-600 hover:bg-rose-700 text-white shadow-md`).
    - SVG cross icon (`stroke-width="2.5"`).
    - ARIA attributes: `type="button"`, `aria-label="Remove photo #N"`, `title="Remove photo"`.
- **Dynamic Deletion Recalibration:**
  - Tapping "✕" on photo `i`:
    - Prevents event bubbling (stops file picker dialog from opening).
    - Splices item `i` out of `selectedFiles`.
    - Synchronizes `imageInput.files` via `DataTransfer`.
    - Re-renders preview grid, updating remaining sequential badges (`#1`, `#2`, ...).
    - Updates counter text (`X / 10 selected`).
  - If all photos are deleted (`selectedFiles.length === 0`):
    - Resets `imageInput.value = ''`.
    - Hides `#previewContainer`.
    - Resets `#photoCount` to `0 / 10 selected`.
    - Disables `#identifyBtn` with *"Select photos first"*.
  - If photos remain (`selectedFiles.length > 0`):
    - Keeps `#identifyBtn` active.
- **Form State Guarding:**
  - During `'identifying'` or `'submitting'` states, all delete buttons are disabled (`pointer-events-none opacity-50 cursor-not-allowed`) to prevent data race conditions mid-operation.

### 6.16 Consolidated Intake Session Notifications ("Debounced Manager Push Alerts")
- **Problem & Rationale:**
  - Sourcing assistants frequently catalogue 10–20 products consecutively during a sourcing run.
  - Sending immediate Web Push notifications for each individual draft causes notification spam for store managers, leading to alert muting.
- **Debounced Sourcing Batch Engine (`IntakeBatchSession`):**
  - When a product is created in `DRAFT` status:
    - The immediate push notification in `notify_managers_on_product_lifecycle_save` is suppressed.
    - The system looks for an open `IntakeBatchSession` (`is_notified=False`) for the assistant within the sliding inactivity window (`INTAKE_SESSION_DEBOUNCE_MINUTES = 15`).
    - If found, increments `product_count` and updates `last_activity_at = timezone.now()`.
    - If not found or if the previous session exceeded the window, creates a new `IntakeBatchSession(product_count=1)`.
    - Links `product.batch_session = session`.
- **Consolidated Web Push Dispatch:**
  - Evaluates expired sessions where `is_notified=False` and `timezone.now() - last_activity_at >= 15 min`.
  - Dispatches a single consolidated Web Push notification to `ROLE_MANAGER`:
    - **Title:** `📦 Lote completado: %(count)s nuevos productos` (or `📦 Lote completado: %(count)s productos catalogados por %(assistant)s`).
    - **Body:** `Toca para revisar las prendas en el panel de staging.`
    - **URL:** `/dashboard/?status=draft`
    - **Tag:** `intake-batch-{session.id}`
  - Sets `session.is_notified = True` and `session.closed_at = timezone.now()`.
- **Zero-Broker Architecture & Execution Triggers:**
  - Operates without Celery or Redis.
  - Triggered via CLI management command: `python manage.py process_intake_batches` (with `--dry-run` support) for cron jobs or host system timers.
  - Opportunistic evaluation during intake uploads ensures prompt dispatch without external worker overhead.
- **Urgent Notification Isolation:**
  - Urgent clarification questions and answers (`ProductClarification`) and price pending transitions (`PRICE_PENDING`) bypass debouncing and remain instant real-time alerts.

### 6.17 Sale Channel Tracking & Commercial Attribution on Sold Products
- **Context & Operational Need:**
  - When marking products as sold, the business must record commercial attribution to know whether the transaction occurred physically in-store or online via a specific marketplace platform (e.g. Wallapop, Vinted, eBay).
- **Domain Modeling & Referential Safety:**
  - `Product` records `sold_channel_type` (`in_store`, `marketplace`, `other`), `sold_marketplace` (`ForeignKey(MarketplaceSite, on_delete=SET_NULL)`), and optional `sold_channel_notes`.
  - Referential safety: Deleting a `MarketplaceSite` never deletes associated products or sales history; foreign keys cascade to `NULL` (`SET_NULL`).
- **Interactive Staging Detail UI (`/products/<pk>/`):**
  - Checking "Mark Product as Sold" progressively reveals channel controls.
  - Quick-selection chips automatically highlight any marketplace where the product had active published listing links (`ProductListingLink`).
  - Displays prominent sold badge with channel, selling price, and date when viewing already-sold inventory.
- **Conditional Form Validation:**
  - `ProductUpdateForm` enforces channel selection when a product is marked sold. If `marketplace` is selected, an active marketplace platform is mandatory.
- **Dashboard Visibility & Multi-Channel Filtering (`/dashboard/`):**
  - Product cards in `?status=sold` render channel badges (e.g. `🏪 Tienda`, `🌐 Wallapop`).
  - Catalog dashboard provides sub-filtering by channel (`?status=sold&channel=in_store` vs `?status=sold&channel=marketplace`).
- **Audit Logging Synchronization:**
  - `ProductStatusLog` captures sales channel and selling price in historical timeline entries.

---

### 6.18 Product Soft-Delete, Archival & Erased Trash Category
1. **Catalog Visibility & Default Exclusions:**
   - In all default dashboard views (`status=all`, `active`, `draft`, `price_pending`, `ready`, `published`, `awaiting_info`, `sold`, `blocked`), products with `is_deleted=True` are strictly excluded from QuerySets.
   - All standard status aggregate counters calculate exclusively over non-deleted items (`is_deleted=False`).
   - A dedicated dashboard category `?status=erased` ("🗑️ Eliminados" / "🗑️ Trash") displays soft-deleted items with an isolated `erased_count` badge.
2. **Product Detail Trash Action & Confirmation Modal:**
   - In `/products/<pk>/`, non-deleted products provide a "Mover a papelera" / "Move to Trash" button restricted to `ROLE_MANAGER`.
   - Clicking triggers an accessible confirmation modal warning the manager that the item will be hidden from the active catalog but can be restored at any time.
   - Confirming submits a POST request to `/products/<pk>/delete/` which sets `is_deleted=True`, timestamps `deleted_at`, links `deleted_by`, and appends an audit log in `ProductStatusLog`.
3. **Erased Product Detail Inspection & Restoration:**
   - When an erased product is inspected, a prominent warning banner is displayed informing the user of its trash state.
   - A 1-click "Restaurar producto" / "Restore Product" button submits POST to `/products/<pk>/restore/`, which clears `is_deleted`, `deleted_at`, and `deleted_by`, logs the restoration in `ProductStatusLog`, and returns the product to its exact prior status in the active catalog.
4. **Search Isolation:**
   - Keyword search across active catalog views will never return erased items.
   - Searching within `?status=erased&q=...` searches specifically among erased products.

### 6.19 Product Detail Clarifications Hub ("Direct Notes & Q&A Doubts")
1. **Unified Left-Column Placement:**
   - Positioned in the Left Column (`lg:col-span-5`) of `/products/<pk>/` directly beneath "Preserved Intake Notes", establishing an all-in-one factual knowledge base alongside photos.
2. **Dual-Mode Clarifications Support:**
   - **Direct Clarification Notes (`is_direct_note=True`):** Immediate post-intake details (measurements, brand tags, materials, flaws) added by assistants or managers. Automatically created in `RESOLVED` status without changing product lifecycle status or triggering blocking states.
   - **Manager Doubt Inquiries (`is_direct_note=False`):** Formal Q&A doubts opened by store managers requesting missing data from assistants. Automatically transitions product status to `AWAITING_INFO` and notifies assistants.
3. **Role-Gated Controls:**
   - Both Sourcing Assistants and Store Managers can add direct clarification notes.
   - Only Store Managers can open pending doubt inquiries or dismiss/delete clarification items.
   - Both roles can answer pending doubts.
4. **AI Vision Copywriting Integration:**
   - All resolved clarifications (both direct notes and answered Q&As) are included in the Gemini AI prompt.
   - The unapplied clarifications callout (`has_unapplied_clarifications`) indicates when new notes are available for copy regeneration.

### 6.20 Photo Reordering in Intake and Detail Workspaces
1. **Intake Form Hybrid Reordering (`/intake/`):**
   - The in-memory array `selectedFiles` can be reordered by the assistant before cataloging.
   - Each preview card features accessible tap/click controls: `◀` Move Left, `▶` Move Right, and `⭐ Portada / Make Cover` (moves photo to position #1), alongside HTML5 drag-and-drop handles for desktop power users.
   - The primary cover position (#1) receives a prominent badge `⭐ #1 Portada` / `⭐ #1 Cover`.
   - Any reordering triggers `syncFileInput()` via `DataTransfer`, repopulating `<input type="file" name="images">` in the updated order so `request.FILES.getlist('images')` arrives pre-sorted for `ProductImage.order = 0, 1, 2...`.
   - Reordering preserves the pre-flight AI identification gate status (`hasIdentified`). Re-running AI identification passes the updated first 3 photos (`selectedFiles.slice(0, 3)`).
2. **Product Detail Workspace Reordering (`/products/<pk>/`):**
   - Restricted to Store Managers (`can_manage=True` / `@manager_required`).
   - The Photo Gallery card features an interactive thumbnail reordering mode with move left/right controls, 1-click "Set as Cover", and drag-and-drop reordering.
   - Persists changes asynchronously via `POST /products/<pk>/images/reorder/` with atomic database updates (`ProductImage.order = index`).
   - Automatically synchronizes the primary featured image `#mainImage` and displays an accessible toast notice.

## 7. AI Service Contract (`ai_service.py`)
```python
def generate_product_listing(
    product: Product,
    model_name: str | None = None,
    language: str = "en",
) -> dict[str, str]:
    """
    Sends product photos, preserved raw notes, and resolved Q&A clarifications
    to Google Gemini Multimodal Vision API. Uses dynamic prompt configuration from
    AIPromptConfiguration (with fallback to default instructions).
    """

def identify_intake_product(
    images_bytes: list[bytes],
    raw_note: str = "",
    language: str = "es",
) -> dict:
    """
    Analyzes uploaded product images during intake using Gemini Multimodal Vision API.
    Returns structured JSON with identified_title, category, detected_attributes,
    missing_or_recommended_info, and suggested_note.
    """
```
When `product.clarifications.filter(status='resolved').exists()` is true, the resolved Q&A pairs are formatted into the system/prompt context:
```text
ADDITIONAL VERIFIED DETAILS & CLARIFICATIONS:
- [Medidas / Tallas]: Ancho axila a axila 56cm, largo 68cm.
- [Material]: 100% Piel ovina legítima, forro en buen estado.
```


---

## 8. Role-Based Permissions & Administration User Management
- **Role Architecture:**
  - **Assistant Group (`assistants`):** Field intake staff. Access to `/intake/`, `/dashboard/` (read-only catalog view of all items), own profile. Cannot trigger AI listings, edit prices, mark sold, or access Django Admin.
  - **Manager Group (`managers` or `is_superuser`):** Store leadership. Full access to AI generation, pricing, status modification, photo ZIP downloads, and Django Admin.
- **Admin Panel Access Control (`ManagerAdminSite`):**
  - Django Administration (`/admin/`) access is strictly gated by `ManagerAdminSite.has_permission(request)`.
  - Only active users who satisfy `is_manager(user)` (`user.is_active and (user.is_superuser or user.groups.filter(name='managers').exists() or user.is_staff)`) are permitted.
  - Assistants attempting to access `/admin/` are strictly blocked (`403 Forbidden` / access denied).
- **Customized User Management (`CustomUserAdmin`):**
  - Registered in Django Admin to manage assistants and managers.
  - **List Display:** Username, Email, Role badge (`Superuser`, `Manager`, `Assistant`, `None`), Cataloged items count (`created_products.count()`), Active status, Date joined.
  - **Automated Flag Synchronization:** Assigning a user to the `managers` group sets `is_staff=True`. Assigning a user solely to `assistants` ensures `is_staff=False`.
  - **Actions:** Quick actions to assign Assistant role, assign Manager role, and safely deactivate users.
- **AI Prompt Configuration Admin (`AIPromptConfigurationAdmin`):**
  - Registered in `ManagerAdminSite` restricted to managers.
  - Enables managers to view and edit `model_name` (free-form), `temperature`, `system_instruction`, and `is_active` for each language (`es`, `en`).
  - Validation ensures valid temperatures (0.0 to 1.0) and maintains only one active configuration per language.
- **Marketplace Platforms Admin (`MarketplaceSiteAdmin`):**
  - Registered in `ManagerAdminSite` restricted to managers (`is_manager(user)`).
  - Enables managers to view, add, modify, reorder (`order`), and toggle `is_active` for supported marketplace sites.
  - List display includes platform name, slug, base URL, active status, order, and count of linked products.
  - Prepopulated `slug` field generated from `name`.
- **Product Listing Links Admin Inline (`ProductListingLinkInline`):**
  - Configured as a `TabularInline` within `ProductAdmin`.
  - Enables managers to view, add, and adjust marketplace links directly when editing a product in `/admin/`.

---

## 9. Boundaries
- **Always:**
  - Mark all static user-facing text for translation using standard Django `_()` or `{% trans %}`.
  - Compile translation `.po` files into `.mo` catalogs before running tests or launching the server.
  - Ensure fallback to English (`en`) is seamless whenever a requested translation or language is missing.
  - Preserve `raw_note` untouched in the user's raw input language regardless of UI language.
  - Process uploaded images into WebP in memory before uploading to cloud storage.
  - Save all product images to Oracle Object Storage bucket without persisting files on local disk.
  - Enforce max 10 photos per product and max 10MB per file during validation.
  - Store OCI credentials and API keys in `.env` and load via `os.environ` / `python-dotenv`.
  - Use in-memory or mocked storage in automated unit tests so tests do not depend on active cloud network access.
  - Cap catalog list views at 20 items per page with server-side pagination.
  - Preserve active filter and search query parameters (`status`, `q`) across pagination page links.
  - Sanitize and parameterize all search queries using Django ORM `Q` lookups to prevent injection.
  - Restrict `/admin/` access strictly to managers (`is_manager(user)`).
  - Synchronize `is_staff` flag automatically based on manager vs assistant role.
  - Retrieve AI model, temperature, and prompt from active `AIPromptConfiguration` with transparent fallback to hardcoded constants if unavailable.
  - Enforce that user-edited prompt instructions cannot bypass Pydantic `ProductListingSchema` validation.
  - Validate all marketplace listing URLs with Django's `URLValidator` enforcing standard HTTP/HTTPS schemes.
  - Enforce uniqueness of listing links per product and marketplace site (`UniqueConstraint(fields=['product', 'site'])`).
  - Restrict marketplace platform configuration in `/admin/` strictly to managers.
  - Cascade delete listing links when a parent product is deleted.
  - Verify Cloudflare Turnstile token on login submissions when `TURNSTILE_ENABLED=True`.
  - Validate Turnstile token before evaluating password hash in `TurnstileAuthenticationForm.clean()` to protect CPU resources.
  - Mock Cloudflare `siteverify` network calls during automated tests so tests run 100% offline.
  - Use SQLite's native online backup API (`sqlite3.Connection.backup()`) to create consistent database snapshots without locking web requests.
  - Gzip compress database backups before uploading to OCI Object Storage to save bandwidth and storage.
  - Prune backups older than `DB_BACKUP_RETENTION_DAYS` (default 30 days) to prevent unbounded bucket growth.
  - Mock OCI cloud storage during automated backup tests so test suites run 100% offline.
- **Ask First:**
  - Choosing between OCI S3-compatible API keys vs Native OCI API Key (PEM) authentication.
  - Configuring bucket access permissions (public bucket vs presigned URLs).
  - Adding third-party translation cloud services (Google Cloud Translation API, DeepL).
  - Translating stored database records dynamically.
  - Implementing infinite scrolling or client-side JavaScript pagination instead of server-side pagination.
  - Changing authentication backend (e.g. SSO / OAuth).
  - Adding external LLM providers (e.g. OpenAI, Anthropic) beyond Google Gemini.
  - Allowing non-manager assistants to add or modify listing URLs on the product page.
  - Allowing multiple distinct links for the exact same marketplace platform on a single product.
  - Automated marketplace scraping or API syncing with external platforms.
  - Changing Cloudflare Turnstile failure policy (fail-closed vs fail-open) during third-party outages.
  - Extending Turnstile challenge protection to Django Admin login (`/admin/login/`).
  - Changing backup retention schedule (<14 days or >90 days).
  - Implementing database restoration directly from the Django admin web UI.
- **Never:**
  - Store permanent product images on local server disk (`MEDIA_ROOT`).
  - Commit OCI secrets, private keys, or passwords to version control.
  - Hardcode Spanish strings directly into templates or Python files without gettext markers.
  - Alter the user's preserved `raw_note` during translation or AI processing.
  - Require external GNU gettext OS binaries to build or run the project on Windows.
  - Execute unbounded unpaginated queries on main catalog views.
  - Allow non-manager assistants to access Django administration (`/admin/`).
  - Allow non-manager assistants to access or edit `AIPromptConfiguration`.
  - Crash AI listing generation when a database prompt configuration is missing, deactivated, or malformed (always fall back to safe defaults).
  - Allow non-manager assistants to create, modify, or delete `MarketplaceSite` records in Django Admin.
  - Store unsafe URL protocols (e.g. `javascript:`, `data:`) in marketplace links.
  - Hardcode marketplace platforms in application code without a database-backed `MarketplaceSite` model.
  - Expose `TURNSTILE_SECRET_KEY` in frontend templates, HTML comments, or client-side JavaScript.
  - Block local development or automated CI runners when Cloudflare Turnstile keys are omitted (clean bypass when `TURNSTILE_ENABLED=False`).
  - Execute raw filesystem copies of `db.sqlite3` during active web writes.
  - Block active user requests or interrupt web traffic during database backups.
  - Store uncompressed database dumps in public storage bucket folders.

---

## 10. Success Criteria
1. When a product is cataloged on `/intake/`, photos are processed to WebP in memory and saved directly to the configured Oracle Object Storage bucket.
2. Local filesystem storage (`media/products/`) remains empty, leaving no permanent file footprint on the server.
3. Dashboard thumbnails and staging gallery images load seamlessly using OCI Object Storage URLs.
4. "Download Photos (.ZIP)" streams images directly from OCI Object Storage into the download bundle.
5. Gemini Multimodal Vision AI reads image bytes retrieved from OCI storage and generates listing copy successfully.
6. All automated unit and integration tests pass cleanly with mocked/in-memory cloud storage.
7. Multilingual support (Spanish & English) functions continuously with OCI-backed assets.
8. When more than 20 products exist in the catalog, `/dashboard/` paginates the catalog into batches of 20 items with active pagination controls ("Previous", "Next", and numbered page links).
9. Navigating between pages preserves active `status` and `q` search parameters (e.g. `?status=active&q=jacket&page=2`).
10. Entering a date query (e.g. `2026-10-10`, `10/10/2026`, `2026-10`) returns items created or sold on that date.
11. Entering a text query matches title (`ai_title`), generated description (`ai_description`), or raw field notes (`raw_note`).
12. All pagination and search labels switch between Spanish and English cleanly according to the active language.
13. Only verified managers can access `/admin/`; assistants attempting to access `/admin/` are strictly blocked.
14. Managers can add, modify, deactivate, and delete assistants in `/admin/` with visual role badges and cataloging metrics.
15. Managers can edit Gemini model names, temperature, and copywriting instructions via `AIPromptConfiguration` in `/admin/`.
16. Changes made to active prompt configurations immediately apply to subsequent AI listing generations.
17. Deactivating or deleting configurations causes `generate_product_listing` to gracefully fall back to built-in defaults without crashing.
18. Database migrations pre-populate active default configurations for Spanish and English.
19. Managers can add, edit, reorder, and deactivate `MarketplaceSite` records in `/admin/`.
20. Migrations pre-populate active default platforms: Wallapop, Vinted, Milanuncios, and eBay.
21. The product detail page (`/products/<pk>/`) displays all active marketplace platforms in a dedicated links card.
22. Saved marketplace links render with direct external link navigation (`target="_blank" rel="noopener noreferrer"`) and one-click copy buttons.
23. Managers can add, edit, or delete marketplace links directly on the product detail page and in Django admin (`ProductListingLinkInline`).
24. Database constraint prevents duplicate links for the same platform on a single product.
25. Deactivating a site in Django Admin immediately removes it from new link inputs while preserving existing links.
26. All new model fields, admin forms, and product page link elements display cleanly in Spanish (`es`) and English (`en`).
27. The dashboard displays a platform selector dropdown alongside status tabs and search bar.
28. Only marketplace platforms with at least 1 published product link are included in the selector.
29. Selecting a platform filters the product catalog to only items published on that platform (`listing_links__site__slug=platform, listing_links__is_active=True`).
30. Filter state is fully retained across status tabs ("Active", "Sold", "All"), keyword/date searches, and page navigation (Page 1, Page 2).
31. Selecting "All Platforms" returns to the unfiltered inventory catalog.
32. Managers can submit clarification questions categorized under *Medidas*, *Etiqueta*, *Defectos*, *Material*, or *General* on `/products/<pk>/`, transitioning product status to `awaiting_info`.
33. Global context processor injects `pending_clarifications_count`, displaying an attention badge `❓ Dudas (X)` in the top navigation bar whenever unanswered questions exist.
34. Assistants receive an alert banner on `/intake/` and can answer pending questions directly from mobile on `/products/<pk>/`.
35. When all questions for a product are resolved, status automatically updates to `ready` (or `draft`) and prompts the manager to re-generate the AI listing.
36. Resolved clarifications are automatically formatted and passed to the Gemini Multimodal Vision API, producing copy that incorporates verified dimensions and flaw disclosures.
37. The dashboard supports filtering by `status=awaiting_info` and `status=blocked` with dynamically scoped badge counters.
38. When `TURNSTILE_ENABLED=True`, the login page (`/login/`) renders the Cloudflare Turnstile challenge widget above the submit button.
39. Submitting valid user credentials alongside a valid Turnstile token successfully logs in assistants and managers.
40. Submitting login credentials with a missing or invalid Turnstile token rejects authentication with an actionable localized validation error message.
41. When `TURNSTILE_ENABLED=False` (default for local development and CI), user login operates smoothly without requiring Turnstile interaction or external network requests.
42. Dedicated automated test suite in `tests/test_turnstile.py` passes 100% offline without network calls or external flakiness.
43. Running `python manage.py backup_db` creates an uncorrupted, point-in-time snapshot of the SQLite database using SQLite's native online backup API without interrupting active web transactions.
44. The backup snapshot is gzip-compressed (`.sqlite3.gz`) and uploaded to the configured OCI Object Storage bucket under `backups/db/`.
45. Remote backups older than `DB_BACKUP_RETENTION_DAYS` (default 30 days) are automatically pruned from the cloud bucket.
46. Every backup execution creates an audit entry in `DatabaseBackupLog` with timestamp, file size, duration, status, remote path, and error message (if any).
47. Store managers can inspect backup logs and trigger an immediate on-demand backup directly from Django Administration.
48. Dedicated automated test suite in `tests/test_backup.py` passes 100% offline with zero external cloud dependencies.
49. On `/intake/`, the "Identificar producto" button remains disabled until at least one photo is chosen, and activates immediately upon image selection.
50. Clicking "Identificar producto" sends photos to `/inventory/intake/identify/` and displays a loading state while locking the submit button and image picker until the request completes, preventing race conditions.
51. When the vision API returns missing info recommendations (e.g. missing size tag or flaw inspection), an advisory guidance banner appears above the field notes listing the suggestions.
52. The assistant can click "Añadir sugerencia a notas" to populate the `raw_note` textarea with the AI's suggested note.
53. The intake form includes an optional `sale_price` (€) field that successfully saves the entered price to `product.sale_price`.
54. If the identification request fails, times out, or is skipped, the intake form can be submitted normally with zero disruption.
55. On `/intake/`, clicking "Identificar producto" transitions the form to `identifying` state, disabling the submit button and locking the dropzone until the request resolves.
56. Attempting to submit the intake form while AI identification is in flight is prevented with clear visual feedback.
57. When the user submits the form with valid data, the submit button is immediately disabled with a loading spinner and *"Guardando producto..."*, preventing duplicate POST requests on repeated taps or clicks.
58. Attempting to submit 0 photos displays an accessible inline alert banner (`#intakeClientAlert`) and highlights the dropzone without triggering native browser alerts.
59. Selecting more than 10 photos or any photo larger than 10MB triggers an accessible inline error banner with file details, clearing invalid inputs without calling `alert()`.
60. In the event of network failure or AI error during pre-flight identification, the form state automatically resets to `idle`, restoring submit and dropzone interactivity.
61. On viewports `< 768px`, the top navigation bar displays only the brand logo, optional doubts attention pill, and the 44×44px mobile menu button (`#mobile-menu-button`).
62. Clicking `#mobile-menu-button` opens the `#mobile-menu` drawer, toggling `aria-expanded` and switching the icon from hamburger (☰) to close (✕).
63. The `#mobile-menu` drawer contains accessible navigation links for Intake, Dashboard, Doubts, Admin (for managers), full-width language switcher, and Sign Out.
64. Pressing the `Escape` key or tapping outside the open `#mobile-menu` drawer immediately closes it and restores focus to the toggle button.
65. On desktop viewports (`≥ 768px`), `#mobile-menu-button` and `#mobile-menu` remain hidden, and the full horizontal navigation bar is displayed.
66. On `/intake/`, selecting photos renders thumbnail cards in `#previewGrid` with an individual delete button ("✕") on each image.
67. Tapping the delete button on an individual thumbnail removes only that photo, leaving other selected photos intact.
68. When a photo is deleted, remaining photos immediately re-index (`#1`, `#2`, ...), the photo counter updates (`X / 10 selected`), and `imageInput.files` synchronizes via `DataTransfer`.
69. If all photos are deleted, the preview grid hides, the counter resets to `0 / 10 selected`, and the "Identificar producto" button disables.
70. Delete buttons on thumbnail previews are disabled while AI pre-flight identification or form submission is in flight (`pointer-events-none`).

---

## 11. Decisions Log
- **Supported Languages:** English (`en`, default) and Spanish (`es`).
- **Detection Method:** Automatic client negotiation via browser `Accept-Language` headers with `LocaleMiddleware`.
- **Manual Language Switcher:** Included in navigation header (`set_language`).
- **AI Output Language:** Matches the active user interface language (generates Spanish copy when in Spanish mode, English when in English mode).
- **Windows Portability:** Use a Python-native compilation script/command (`polib`) to compile `.po` into `.mo` without relying on external C-based `gettext.exe`.
- **Currency:** Set to Euro (`€`).
- **Image Limits:** Maximum 10 photos per product, 10MB maximum file size per upload.
- **Storage Optimization:** Server-side postprocessing to convert all uploaded images to WebP format in memory.
- **Cloud Asset Storage:** Oracle Cloud Infrastructure (OCI) Object Storage bucket replaces local disk storage.
- **Catalog Page Size:** 20 items per page (`PAGE_SIZE = 20`) via Django `Paginator`.
- **Search Scope:** Multi-field unified search supporting text (title, note, description) and date patterns (ISO, European/US slash, year-month).
- **Admin Access Restriction:** Custom `ManagerAdminSite` restricting `/admin/` exclusively to `is_manager(user)`.
- **User Management Customization:** `CustomUserAdmin` with role badges, cataloging counts, and automated group/staff synchronization.
- **AI Parameter Configuration:** Database-backed `AIPromptConfiguration` model editable in Django admin.
- **Model Name Flexibility:** Free-form text input (defaulting to `gemini-2.5-flash`) to enable zero-code adoption of new Gemini releases.
- **Prompt Safety Boundary:** Separation of editable copywriting tone from immutable JSON output schema envelopes to prevent parsing failures.
- **Marketplace Platforms Architecture:** Decoupled `MarketplaceSite` model managed in Django Admin instead of hardcoded choice fields to allow adding new marketplaces on the fly.
- **Listing Link Cardinality:** One link per marketplace platform per product via database `UniqueConstraint(fields=['product', 'site'])`.
- **URL Security:** Validation using Django `URLValidator` enforcing standard `http`/`https` protocols.
- **Dashboard Platform Selector Dynamic Population:** Only marketplace platforms with at least one active product link (`product_links__is_active=True`) appear in the dashboard selector to eliminate empty queries.
- **Multi-Filter State Preservation:** The `platform` query parameter composes symmetrically with `status`, `q`, and `page` parameters.
- **Platform Status Counters Scoping:** When a platform filter is active, status counters ("All", "Active", "Sold") dynamically update to reflect counts of products published on that specific platform.
- **Platform Dropdown Formatting:** Options display platform name and active published count, e.g. `Wallapop (12)`.
- **Platform Filter Submission:** Changing the dropdown immediately triggers form auto-submission (`onchange="this.form.submit()"`).
- **Product Lifecycle Model:** Discrete `status` enum (`draft`, `awaiting_info`, `ready`, `sold`, `blocked`) with backward-compatible synchronization with the legacy `is_sold` column.
- **Clarification Thread Architecture:** Dedicated `ProductClarification` model supporting single question + single answer per issue with structured category tags.
- **Notification Mechanism:** Lightweight global context processor querying unresolved questions count, avoiding polling or websocket overhead.
- **AI Prompt Enrichment:** Resolved Q&A details dynamically appended to Gemini Vision prompt without overwriting or mutating immutable original intake field notes (`raw_note`).
- **Publishing Gate:** Staging UI displays a caution banner if a manager attempts to link marketplaces while a product is in `awaiting_info` or `blocked` status.
- **Bot & Abuse Protection Engine:** Cloudflare Turnstile chosen over legacy reCAPTCHA for privacy preservation (no cross-site ad tracking) and frictionless experience (no distorted text or puzzle grids).
- **Form-Level Validation Hook:** Turnstile verification executed within `TurnstileAuthenticationForm.clean()` prior to database credential checks, protecting CPU resources against brute-force password hashing attacks.
- **Test Dummy Key Compatibility:** Support for Cloudflare's standard test sitekeys/secrets (`1x00000000000000000000AA` always pass, `2x00000000000000000000AB` always fail) to facilitate deterministic testing.
- **Fail-Secure Timeout Policy:** Default 5.0s network timeout with fail-closed behavior on timeout or third-party outage.
- **SQLite Online Backup Engine:** Native `sqlite3.Connection.backup()` chosen over raw filesystem copying to prevent torn pages, WAL inconsistencies, or database corruption during active concurrent web requests.
- **Compression Format:** Standard library `gzip` chosen for high compression ratio (~80-90% reduction) with zero external binary dependencies.
- **Bucket Infrastructure Reuse:** The existing OCI Object Storage bucket is reused under a dedicated prefix `backups/db/` to avoid separate bucket provisioning.
- **Default Retention Window:** Set to 30 days of daily backups (~30-50MB total bucket usage).
- **Intake Pre-flight Trigger:** On-demand button click ("Identificar producto") chosen over automatic scanning to conserve API quota and avoid unexpected layout jumping while selecting photos.
- **Intake Advisory Guidance:** Purely non-blocking advisory banner chosen over a modal or blocking gate, prioritizing field intake speed and uninterrupted assistant workflow.
- **Direct Intake Pricing:** Manual optional `sale_price` capture without automated AI pricing estimation during intake, keeping pricing responsibility with the user.
- **Intake Form State Machine:** Tri-state machine (`idle`, `identifying`, `submitting`) managed in client-side vanilla JavaScript to eliminate race conditions between AI pre-flight and intake submission.
- **Accessible Validation Alerts:** Browser `window.alert()` replaced with accessible inline DOM element (`role="alert"`, `aria-live="polite"`) matching Tailwind UI design system.
- **Responsive Mobile Navigation Breakpoint:** Tailwind `md:` (768px) selected to ensure phones and small tablets receive the simplified header and collapsible drawer, while desktop and laptop screens retain the full horizontal navigation.
- **Mobile Menu Architecture:** Lightweight vanilla JavaScript toggle with zero external dependencies, managing SVG icon switching, `aria-expanded`, keyboard `Escape`, and outside-click dismissal.
- **Urgent Doubts Badge on Mobile Bar:** Direct mobile bar pill `❓ (X)` displayed on the sticky header next to the hamburger button when pending doubts exist, ensuring immediate visibility for sourcing assistants without needing to open the menu.
- **Mobile Menu Panel Layout:** Sticky dropdown accordion positioned directly beneath the header (`bg-white border-b border-slate-200 shadow-lg`), leaving page content scrollable beneath with zero layout shift.
- **Intake Photo State Synchronization:** In-memory array `selectedFiles: File[]` synchronized to `imageInput.files` via standard HTML5 `DataTransfer` Web API, enabling single-photo deletion without full-batch re-upload.
- **Thumbnail Delete Button Accessibility:** Delete button placed on top-right of preview cards with minimum 44×44px touch target, WCAG-compliant contrast, and localized `aria-label="Remove photo #N"`.
- **Cumulative Photo Selection:** Smartphone camera snaps or repeated file picker selections append newly selected valid photos to `selectedFiles` up to the 10-photo maximum, enabling assistants to snap photos one-by-one.
- **Advisory Banner Persistence on Photo Deletion:** Deleting an individual photo retains any active AI identification advisory banner unless all photos are deleted, allowing assistants to manually re-run pre-flight check if desired.

---

## 12. Open Questions
1. **Assistant Deletion vs Deactivation:**
   - Deactivating a user (`is_active = False`) blocks login immediately while preserving historical attribution on all products they cataloged (`created_by`).
   - Hard deletion removes the user row and sets `created_by = NULL` on their products (via `on_delete=models.SET_NULL`).
   - **Recommended Approach:** Provide both in admin, with a warning / bulk action emphasizing Deactivation as best practice.
   *Do you agree with prioritizing deactivation as the primary offboarding method while retaining hard delete if needed?*
2. **Admin Entry Point for Assistants:**
   - If an assistant attempts to navigate directly to `/admin/`:
   - **Option A (Recommended):** Return standard HTTP 403 Permission Denied with a localized message: "Manager privileges required to access administration."
   - **Option B:** Redirect them directly to `/intake/` or `/dashboard/` with a warning message.
   *Which behavior do you prefer when an assistant navigates to `/admin/`?*
3. **Active Configuration Uniqueness Enforcement:**
   - When a manager saves an `AIPromptConfiguration` as active (`is_active=True`):
   - **Option A (Automatic Deactivation of Previous - Recommended):** Saving an active configuration automatically sets any other configuration for that same language to `is_active=False`.
   - **Option B (Strict Validation Error):** If an active configuration already exists for that language, the admin form rejects the save with a validation error asking the manager to manually deactivate the other one first.
   *Which behavior do you prefer for managing active configurations?*
4. **Product Page Link Modification Roles:**
   - On the product detail page (`/products/<pk>/`), should Field Sourcing Assistants (User A) be allowed to input and edit marketplace listing links, or should link editing be reserved strictly for Store Managers (User B)?
   - **Option A (Recommended):** Manager-only editing. Assistants have read-only visibility (clickable external links and copy buttons), matching the pricing and staging permission model.
   - **Option B:** Both Assistants and Managers can add and update listing links on `/products/<pk>/`.
   *Which role access model do you prefer for modifying listing links on the product page?*
5. **Multiple Listings Per Platform:**
   - Can a product ever have more than one listing link on the same marketplace platform (e.g. two separate Wallapop ads for different bundles or test listings)?
   - **Option A (Recommended):** Strict 1 link per platform per product (`UniqueConstraint`). Keeps the UI clean and simple.
   - **Option B:** Allow multiple links per platform per product (no uniqueness constraint on `(product, site)`).
   *Do you want to restrict to one link per platform per product, or allow multiple links per site?*
6. **Marketplace Link Deletion Behavior:**
   - When a manager wants to clear a link for a marketplace on the product detail page:
   - **Option A (Recommended):** Provide a direct "Remove" button or saving an empty input deletes the `ProductListingLink` record.
   - **Option B:** Provide an "Active/Inactive" toggle for each link so the URL is retained historically even if delisted.
   *How would you like removal or delisting to be handled on the product detail page?*
7. **Platform-Filtered Status Counters vs Overall Counters:**
   - When filtering by platform (e.g. `?platform=wallapop`):
   - **Option A (Recommended): Scoped to Selected Platform:** Status counters ("All (X)", "Active (Y)", "Sold (Z)") update to count products published on that specific platform.
   - **Option B: Global Catalog Counters:** Status counters always reflect total inventory counts regardless of the platform filter.
   *Which behavior do you prefer for status counters when a platform filter is active?*
8. **Dropdown Option Representation:**
   - In the platform selector dropdown:
   - **Option A (Recommended): Platform Name with Item Count:** e.g., `Todas las plataformas`, `Wallapop (12)`, `Vinted (8)`, `eBay (2)`.
   - **Option B: Platform Name Only:** e.g., `Todas las plataformas`, `Wallapop`, `Vinted`, `eBay`.
   *Which format do you prefer for the dropdown options?*
9. **Selector Form Submission Mechanism:**
   - When changing the platform selection in the dropdown:
   - **Option A (Recommended): Instant Auto-Submit (`onchange="this.form.submit()"`):** Selecting a platform immediately refreshes the filtered catalog without needing an extra click.
   - **Option B: Explicit "Filter" Button:** User selects the platform and must click a "Filter" button.
   *Which interaction do you prefer for triggering the filter?*
10. **Auto-Transition Status upon All Clarifications Resolved:**
   - When the assistant answers the final pending question on a product:
   - **Option A (Recommended): Auto-transition to `ready`:** Status becomes `ready` immediately and displays a prominent badge *"✨ Nuevos datos disponibles — Regenerar descripción con IA"*.
   - **Option B: Auto-transition to `draft`:** Status returns to `draft` for general manager review before manual promotion to `ready`.
   *Which status should the product automatically transition to once all clarifications are answered?*
11. **Assistant Clarification Reply Permissions:**
   - Can assistants close or delete clarification questions, or only submit answer text?
   - **Option A (Recommended): Answer submission only:** Assistants can submit or update their answer; only managers can delete questions or close them without an answer.
   - **Option B: Full resolution control:** Assistants can also mark questions as "No aplicable" / close without answering.
   *What level of control should assistants have over clarification requests?*
12. **Clarification Photo Attachment Support:**
   - Should assistants be able to attach an extra photo when answering a question (e.g. close-up of a care tag or tape measure on garment)?
   - **Option A (Recommended for MVP): Text-only responses first:** Assistants respond with text (e.g. measurements or composition); photo uploads can be added in a future phase.
   - **Option B: Include optional photo upload in MVP:** Include an optional file input in the clarification answer form that creates an additional `ProductImage`.
   *Do you prefer text-only answers for the MVP, or optional photo uploads immediately?*
13. **Turnstile Failure & Timeout Policy (Fail-Closed vs Fail-Open):**
   - If Cloudflare's `/siteverify` endpoint times out (e.g. 5.0 seconds) or returns an HTTP 5xx error:
   - **Option A (Recommended - Fail-Closed):** Reject the login attempt and show a retry message (*"Security verification failed. Please try again."*). Maximizes security against automated attack bursts during service degradation.
   - **Option B (Fail-Open):** Log a warning and allow the authentication to proceed checking username and password alone. Maximizes system availability if Cloudflare experiences an outage.
   *Which policy do you prefer when the Cloudflare verification service is unreachable?*
14. **Scope of Turnstile Protection:**
   - Which authentication endpoints should require Turnstile verification?
   - **Option A (Recommended - Public Login `/login/` only):** Protect the public-facing staff login interface. Django Admin (`/admin/login/`) remains protected by Django's native authentication and manager group permission gating.
   - **Option B (Public Login + Django Admin Login):** Also apply Turnstile challenge to the Django admin login interface.
   *Should Turnstile protect only `/login/` or also `/admin/login/`?*
15. **Widget Theme & Appearance:**
   - How should the Turnstile widget be rendered visually?
   - **Option A (Recommended - Fixed Light Theme):** Explicit `data-theme="light"` to match the clean white card login container in Tailwind CSS.
   - **Option B (Auto Theme):** `data-theme="auto"` respecting client operating system dark/light mode preferences.
   *Which widget theme do you prefer for the login screen?*
16. **Backup Retention Window:**
   - How long should daily automated backups be retained in the OCI Object Storage bucket before being automatically pruned?
   - **Option A (Recommended — 30 Days):** Retain daily backups for 30 days. Keeps bucket storage minimal (~30-50MB total) while offering a full month of restore points.
   - **Option B (60 Days):** Retain daily backups for 60 days.
   - **Option C (Grandfather-Father-Son / GFS):** Keep daily backups for 7 days, weekly snapshots for 4 weeks, and monthly snapshots for 12 months.
   *Which retention policy do you prefer for database backups?*
17. **On-Demand Admin Backup Execution UX:**
   - How should store managers trigger manual database backups in Django Administration?
   - **Option A (Recommended — Admin Top Bar Button & Confirmation View):** A prominent button "Crear copia de seguridad ahora" on the `DatabaseBackupLog` changelist leading to an intermediate confirmation page that executes the backup and flashes status feedback.
   - **Option B (Changelist Action Dropdown):** Selected as a batch action from the actions dropdown on `DatabaseBackupLog`.
   *Which admin interaction pattern do you prefer for on-demand backups?*
18. **Notification on Backup Failure:**
   - If an automated scheduled backup encounters a network or storage failure:
   - **Option A (Recommended — Django Admin Warning Banner + Log):** When the most recent backup status is `failed`, render an alert banner in Django Administration informing managers to inspect the error log.
   - **Option B (Silent Audit Log Only):** Record failure in `DatabaseBackupLog` without displaying a banner in the Django admin UI.
   *Which failure notification behavior do you prefer?*
19. **Suggested Notes Application Behavior:**
   - When the assistant clicks "Añadir sugerencia a notas" / "Apply suggestion to notes":
   - **Option A (Recommended): Append / Smart Fill:** If `raw_note` is empty, fills it with `suggested_note`. If notes already exist, appends the suggestion on a new line preserving the assistant's original input.
   - **Option B: Replace:** Overwrites `raw_note` completely with `suggested_note`.
   *Which behavior do you prefer when applying the suggested note?*
20. **Intake Vision Analysis Photo Sample Size:**
   - How many photos should be sent to Gemini during the intake pre-flight check?
   - **Option A (Recommended — First 3 Photos):** Send up to 3 photos (e.g. front, tag, back). Keeps payload tiny, API response ≤2.0s on mobile data, and token consumption low.
   - **Option B (All Selected Photos, up to 10):** Send all selected images. More exhaustive check, but increases mobile payload size and API latency (~3-5s).
   *Do you prefer a fast sample (up to 3 photos) or analyzing all selected images?*
21. **Action on Oversized Files (>10MB):**
   - When an assistant selects multiple photos where only 1 exceeds the 10MB limit:
   - **Option A (Recommended — Reject Entire Selection):** Reject the selection, reset the file input to empty, and alert the user which file was oversized so they can re-select valid photos.
   - **Option B (Filter & Keep Valid Photos):** Automatically filter out the oversized photo and keep the remaining valid photos in the input selection using `DataTransfer`.
   *Which behavior do you prefer when one or more selected photos exceed 10MB?*
22. **Dropzone Error Ring Reset Timing:**
   - When the dropzone is highlighted in red/rose due to zero-photo submission attempt:
   - **Option A (Recommended — Auto-clear on File Selection):** Automatically remove the error ring and alert banner as soon as the user selects at least one valid image.
   - **Option B (Dismiss Button):** Keep the banner visible with an explicit dismiss "✕" button until closed by user or re-submitted.
   *Which dismiss interaction do you prefer for the validation error banner?*
23. **Urgent Doubts Badge on Mobile Bar:**
    - When pending clarification questions exist (`pending_clarifications_count > 0`), should a compact doubts pill appear directly on the mobile top bar next to the sandwich button, or only inside the expanded drawer?
    - **Option A (Recommended — Direct Mobile Bar Pill):** Display a compact pill `❓ (X)` directly on the sticky mobile top bar, so assistants instantly notice urgent manager questions without opening the menu.
    - **Option B (Inside Menu Only):** Keep the top bar strictly minimal (only logo + sandwich button), showing the doubts count only when the menu drawer is opened.
    *Which placement do you prefer for urgent doubt notifications on mobile?*
24. **Drawer Style & Animation (Accordion Dropdown vs Slide-in Offcanvas):**
    - How should the mobile navigation menu open?
    - **Option A (Recommended — Sticky Dropdown Accordion):** Expands cleanly directly beneath the header with vertical flow (`bg-white border-b border-slate-200 shadow-lg`). Zero layout shift, extremely reliable on mobile browsers, and leaves page content scrollable beneath.
    - **Option B (Slide-in Offcanvas Drawer from Right):** Slides in from the right edge with a dark backdrop overlay covering the entire screen.
    *Which mobile menu transition style do you prefer?*
25. **Multi-Step Camera Capture Behavior (Cumulative Append vs Batch Replacement):**
    - When an assistant takes a picture with their smartphone camera or opens the file picker again while photos are already selected:
    - **Option A (Recommended — Cumulative Append up to 10):** Newly selected valid photos are appended to the existing list (`selectedFiles`) up to the maximum 10-photo limit. Enables taking photos one by one or in small bursts.
    - **Option B (Batch Replacement):** Selecting new photos replaces the entire previous selection with the new files.
    *Which behavior do you prefer when selecting additional photos?*
26. **AI Pre-flight Advisory State on Photo Deletion:**
    - If the assistant ran "Identificar producto" (pre-flight AI check) and an advisory card is displayed, what should happen if they delete one of the photos?
    - **Option A (Recommended — Retain Advisory Banner):** Keep the advisory banner and suggested notes visible (only clearing if all photos are deleted), allowing the assistant to manually re-run "Identificar producto" if desired.
    - **Option B (Auto-Clear Advisory on Any Deletion):** Immediately dismiss the AI suggestion card whenever any photo is removed to ensure suggestions strictly reflect the current photo subset.
    *Which behavior do you prefer for the AI advisory card when a photo is deleted?*
27. **Compilation & Docker Image Build Footer Format & Metadata Scope:**
    - How should the build compilation information be presented in the bottom footer?
    - **Option A (Recommended — UTC Timestamp + Git Commit SHA + Environment Badge):** Displays `Build: YYYY-MM-DD HH:MM UTC • Commit: [sha] • [PROD/DEV]` (localized in Spanish as `Compilación: YYYY-MM-DD HH:MM UTC • Commit: [sha] • [PROD/DEV]`). Prevents server/browser timezone drift and gives definitive identification for bug reports.
    - **Option B (Timestamp Only):** Displays strictly `Build: YYYY-MM-DD HH:MM UTC` without commit hash or environment badge.
    - **Option C (Localized Browser Timezone via JS):** Uses client JavaScript to convert UTC build time into the client device's local timezone.
    *Which footer display format and scope do you prefer?*
    - **Decision:** Option A approved — UTC Timestamp + Git Commit SHA + Environment Badge.
28. **Intake AI Valuation & Reference Pricing Adoption Pattern:**
    - When Gemini preflight identification estimates the original new price (MSRP) and used resale value during intake:
    - **Option A (Recommended — Reference Badges + Optional "Usar reventa" Button):** Render the estimated new and used prices as benchmark pills in the AI advisory card and beneath the target sale price input, with a one-click button "Usar precio estimado" to populate the sale price field if desired without overwriting without explicit assistant consent.
    - **Option B (Auto-populate Sale Price):** Automatically set the `sale_price` input value to `estimated_resale_price` if `sale_price` is currently empty.
    *Which adoption pattern do you prefer for the intake sale price?*
    - **Decision:** Option A approved — Reference Badges + Optional "Usar reventa" Button.
29. **Consolidated Intake Session Notification Inactivity Window & Dispatch Architecture:**
    - How should sourcing uploads be grouped to eliminate manager notification fatigue?
    - **Option A (Recommended & Selected): Database-Backed Debounced Sourcing Session Engine (`IntakeBatchSession`):**
      Consecutive uploads by the same assistant within a sliding 15-minute inactivity window are bundled into one session. When 15 minutes pass without new uploads, a single consolidated Web Push notification is dispatched to store managers (`📦 Lote completado: [X] nuevos productos catalogados por [Asistente]`), pointing to `/dashboard/?status=draft`. Processed via `python manage.py process_intake_batches` and intake request hooks without external message brokers (no Celery, no Redis).
    - **Option B (Manual "Finish Batch" Button on Mobile):** Assistant must remember to tap a "Finish Sourcing Session" button after uploading their items.
    *Which session completion pattern do you prefer?*
    - **Decision:** Option A approved — Database-backed 15-minute sliding inactivity debounce window.
39. **Public Marketplace Storefront & Corporate Landing Page Architecture (Phase 1 → Phase 2):**
    - **App Separation:** Dedicated `storefront/` app consuming `inventory.models` with independent `base_public.html` (Stitch *Rápido Pack Curation System*: `Outfit` + `Hanken Grotesk`, Primary Teal `#005c55`/`#0f766e`, Secondary Amber `#904d00`/`#F59E0B`, WhatsApp `#25D366`).
    - **URL Routing:** `/` (`storefront:home` corporate landing page), `/tienda/` (`storefront:catalog`), `/tienda/categoria/<slug>/` (`storefront:category`), `/tienda/producto/<slug>-<pk>/` (`storefront:product_detail` with 301 canonical slug redirect), `/como-comprar/` (`storefront:how_to_buy`), `/go/whatsapp/` (`storefront:go_whatsapp`), `/go/whatsapp/<pk>/` (`storefront:go_whatsapp_product`), `/go/link/<link_pk>/` (`storefront:go_listing`), `/sitemap.xml`, `/robots.txt`, `/aviso-legal/`, `/privacidad/`, `/cookies/`; internal staff root moved to `/panel/` (`inventory:root`); `/dashboard/`, `/intake/`, and `/products/<pk>/` preserved intact.
    - **Taxonomy & AI:** `Category` model pre-seeded with 12 official Rápido Pack categories + `ProductCondition` (4 states) auto-extracted by Gemini in `ai_service.py` + `StorefrontConfiguration` singleton.
    - **Visibility & Security Firewall:** `Product.objects.public_visible()` shows `READY`/`PUBLISHED` (`is_public=True`, `sale_price > 0`, non-empty `ai_title`) and retains `SOLD` items for 7 days at the end of the catalog; landing page *"Recién llegados"* shows `Product.objects.public_visible().filter(is_sold=False, is_reserved=False).order_by("-created_at")[:4]`; `raw_note`, `clarifications`, `created_by`, and `status_logs` are strictly excluded and verified via automated non-leak tests.
    - **Decision:** Approved per [`docs/questionnaires/client-storefront-questionnaire-es.md`](file:///C:/Users/Jose/antigravity/epic-tesla/docs/questionnaires/client-storefront-questionnaire-es.md), [`docs/questionnaires/developer-storefront-architecture-questionnaire.md`](file:///C:/Users/Jose/antigravity/epic-tesla/docs/questionnaires/developer-storefront-architecture-questionnaire.md), and [`docs/prds/PRD-public-marketplace-storefront.md`](file:///C:/Users/Jose/antigravity/epic-tesla/docs/prds/PRD-public-marketplace-storefront.md).
40. **Bilingual Translation & Localization Architecture:**
    - Standardize all translatable text across the project to English source `msgid`s, adhering to Django gettext standards.
    - Full Spanish localization via `locale/es/LC_MESSAGES/django.po` compiled to `.mo` via `compile_locales`.
    - Provide `locale/en/LC_MESSAGES/django.po` and `.mo` ensuring clean English fallback and completeness.
    - Verified by automated tests (`tests/test_i18n.py`, `tests/test_storefront.py`) and Playwright real-browser assertions (`tests/test_browser_daily_workflow.py`).
    - **Decision:** Approved per [`docs/prds/PRD-translation-audit-and-completeness.md`](file:///C:/Users/Jose/antigravity/epic-tesla/docs/prds/PRD-translation-audit-and-completeness.md).

41. **On-Demand Mobile Photo Crop & Rotate in Intake:**
    - Locally vendored **Cropper.js v1.6.2** (`inventory/static/inventory/vendor/cropper.min.js` & `cropper.min.css`) integrated into `#imagePreviewModal` on `/intake/`.
    - Accessible via tapping any photo thumbnail or its `.photo-edit-btn` (`✂️`) button in the 2-column `#previewGrid`.
    - Provides 90° left/right rotation (`#rotateLeftBtn`, `#rotateRightBtn`), freeform touch crop (`autoCropArea: 1`, `viewMode: 1`), and in-place `.webp` (`max 2560px`, quality `0.82`) replacement via `#applyCropBtn` without horizontal overflow on `320×711` / `360×800` viewports.
    - **Decision:** Approved per [`docs/ideas/intake-photo-crop-rotate.md`](file:///C:/Users/Jose/antigravity/epic-tesla/docs/ideas/intake-photo-crop-rotate.md) and [`docs/prds/PRD-intake-photo-crop-rotate.md`](file:///C:/Users/Jose/antigravity/epic-tesla/docs/prds/PRD-intake-photo-crop-rotate.md).


42. **Ready to Publish Dashboard Filter & Automated Phase Transition Revision:**
    - Replaces the `Active` (`?status=active`) tab in `/dashboard/` (`nav[role="tablist"]`) with `✨ Ready to Publish` (`✨ Listo para publicar`, `?status=ready`, `#tab-ready`) backed by `ready_count` (`status=ProductStatus.READY, is_sold=False, is_deleted=False`), with backward-compatible aliasing when `?status=active` is visited.
    - Hardens automatic phase transitions in `Product.compute_lifecycle_status()`, `Product.save()`, and clarification resolution/deletion views (`product_answer_clarification_view`, `product_delete_clarification_view`) so products never stay stuck in `AWAITING_INFO` once doubts are resolved and never forcefully bypass `compute_lifecycle_status()`.
    - **Decision:** Approved per [`docs/prds/PRD-ready-to-publish-phase-and-filter.md`](file:///C:/Users/Jose/antigravity/epic-tesla/docs/prds/PRD-ready-to-publish-phase-and-filter.md).


43. **Dashboard Pallet Filter & Visual Card Attribution (Phase 47):**
    - Adds a dedicated Pallet selector dropdown in the Secondary Filter Bar on /dashboard/, composable with status tabs, search queries, channel filters, and platform filters.
    - Supports filtering by specific pallet (?pallet=<id>), standalone unassigned items (?pallet=none), or all items (?pallet=).
    - Dynamically scopes status tab counters (counts_qs) to the active pallet filter.
    - Renders a compact badge (📦 Pallet #X) in the photo badge overlay row on product cards.
    - Keeps dashboard UI clean without full-width summary banners, maintaining zero horizontal overflow across low-DPI mobile viewports (360×800 & 320×711).
    - **Decision:** Approved per [docs/ideas/dashboard-pallet-filter-and-badges.md](file:///C:/Users/Jose/antigravity/epic-tesla/docs/ideas/dashboard-pallet-filter-and-badges.md) and [docs/prds/PRD-dashboard-pallet-filter.md](file:///C:/Users/Jose/antigravity/epic-tesla/docs/prds/PRD-dashboard-pallet-filter.md).

44. **ClauseGuard — Cost-Optimized Multi-Platform Policy Compliance (Phase 48):**
    - Extends `MarketplaceSite` with `policy_url`, `policy_raw_text`, `policy_content_hash`, and `policy_last_synced_at`, paired with `PolicyClause` (`code`, `site`, `category`, `severity`, `title_es`/`title_en`, `description_es`/`description_en`, `hard_block_keywords`, `embedding_vector`) and `sync_marketplace_policies` command.
    - Adds orthogonal advisory compliance fields to `Product` (`compliance_status`, `compliance_risk_score`, `compliance_stage`, `compliance_report`, `compliance_checked_at`). Never hard-blocks intake or forces `ProductStatus.BLOCKED`.
    - Stage 1 runs local lexical + vector/token similarity in `<5ms` (0 LLM tokens) on manual saves and selects top-3 clauses (~150 tokens) for Stage 2.
    - Stage 2 piggybacks onto `identify_intake_product` (visual + note compliance warning on `/intake/`) and `generate_product_listing` (auto-sanitizing copywriter + per-platform compatibility matrix + token savings telemetry), plus an on-demand manager verification endpoint (`POST /products/<pk>/verify-compliance/`).
    - **Decision:** Approved per [docs/ideas/clauseguard-policy-compliance.md](file:///C:/Users/Jose/antigravity/epic-tesla/docs/ideas/clauseguard-policy-compliance.md) and [docs/prds/PRD-clauseguard-policy-compliance.md](file:///C:/Users/Jose/antigravity/epic-tesla/docs/prds/PRD-clauseguard-policy-compliance.md).
- **Phase 49 (ClauseGuard Stage 1 Precision & Latency Optimization)**:
  - **Extended Schema**: `PolicyClause` adds `weak_keywords` and `exception_phrases` (`JSONField`, migration `0027`) to separate unambiguous prohibited phrases (`hard_block_keywords`) from ambiguous single words (`weak_keywords` capped at `MANUAL_REVIEW`) and benign compounds (`exception_phrases`).
  - **Stemmed Inverted-Index Matcher**: `evaluate_stage1_local` uses an accent-insensitive Spanish/English plural stemmer (`stem_token`, `stem_phrase`), sentence-bounded 3-token pre-hit negation window, `CATEGORY_FLAG_MAP` / `CATEGORY_BOOST_MAP` (tracked on `Product.save()` including `category_id` changes while preserving unchanged `STAGE_2_TARGETED` clearances), and a signal-invalidated precompiled inverted-index cache (`< 5 ms` across 300+ clauses).
  - **Policy Sync Guardrails & Catalog Audit**: `sync_site_policy` sanitizes extracted keywords (`sanitize_extracted_keywords`), and `manage.py audit_policy_keywords` scans non-deleted inventory to detect noisy triggers (`> 5%`).

45. **Product Detail Tabbed Workspace Redesign & Audit Log Deprioritization (Phase 50):**
    - Organizes the right-hand workspace on `/products/<pk>/` (`inventory/templates/inventory/product_detail.html`) into a 4-tab accessible category switcher (`#detailWorkspaceTablist`, `role="tablist"`) with live counter/status badges, keyboard arrow roving focus, URL hash deep-linking (`#tab-listing`, `#tab-channels`, `#tab-notes`, `#tab-compliance`, `#clarifications-section`), and `hidden="until-found"` + `beforematch` auto-tab switching:
      1. `Listing & Pricing` (`#workspacePanelListing`): Compact AI Vision command strip, Listing Readiness Checklist (`#listingReadinessChecklist`), Title & Description with live `font-mono` character/line counters (`#titleCharCounter`, `#descCharCounter`), 1-Tap `Copy Full Listing Pack` (`#btnCopyFullListingPack`), Sale Price with Valuation Benchmarks, Lifecycle Status, Origin Pallet, and Sold Channel Attribution.
      2. `Channels & Storefront` (`#workspacePanelChannels`): External Marketplace Listing Links (`#marketplaceLinksCard`) and Public Storefront & Taxonomy (`Rápido Pack`) controls + conversion KPIs (now unlocked on mobile viewports as well as desktop, sharing the unified `#productStagingForm`).
      3. `Notes & Doubts` (`#workspacePanelNotes`): Product Clarifications & Notes Hub (`#clarifications-section`) and Preserved Intake Field Notes (`#intakeNotesCard`).
      4. `Policy & Compliance` (`#workspacePanelCompliance`): ClauseGuard Policy Compliance card (`#clauseGuardCard`), Platform Compatibility Matrix, Flagged Clauses, and Manager AI Verification (`#verifyComplianceBtn`).
    - **Deprioritized Lifecycle Audit Trail**: Relocates `#status-history-section` out of the main column to the bottom of the page inside a quiet, collapsed-by-default native `<details id="status-history-disclosure">` footer drawer with a compact single-line-per-event log layout.
    - **Progressive Disclosure Photo Upload**: Wraps `#detailPhotoUploadContainer` inside a collapsible `<details id="detailAddPhotosDisclosure">` drawer when the product already has attached photos (auto-opening on file selection or dragover).
    - **Decision:** Approved per [docs/prds/PRD-product-detail-tabbed-redesign.md](file:///C:/Users/Jose/antigravity/epic-tesla/docs/prds/PRD-product-detail-tabbed-redesign.md).

46. **Product Origins & Providers Co-Living with Pallets (Phase 51):**
    - **Cascading Domain Model (`inventory/models.py`)**: Introduces `Provider` (`name`, `slug`, `provider_type` [`WHOLESALER`, `WALK_IN`, `OTHER`], `contact_info`, `notes`, `is_active`) with a data-seeded `"Compra en Tienda / Particular"` walk-in provider, adds `Pallet.provider` FK, and extends `Product` with `provider` FK + Manager-only `acquisition_cost` (€). `Product.save()` enforces `product.provider = product.pallet.provider` whenever a pallet is linked, and `Pallet.save()` cascades provider updates to all its products.
    - **Single Sticky Origin Picker on Mobile Intake (`/intake/`)**: Replaces the pallet-only dropdown in the UI with a unified `<optgroup>` `<select id="id_origin" name="origin">` (`📦 Active Pallets` as `pallet:<id>`, `🏷️ Direct Origins` as `provider:<id>`, and `""` for unspecified), persisted via `request.session["last_intake_origin"]` (preserving `last_intake_pallet_id` & legacy `pallet` POST compatibility).
    - **Unified Pallets & Providers ROI Hub (`/pallets/`)**: Adds `?tab=pallets` / `?tab=providers` tabs, Provider CRUD (`/pallets/providers/create/`, `/pallets/providers/<pk>/edit/`, `/pallets/providers/<pk>/delete/`), Pallet-to-Provider linking, and Manager-only ROI cards (Total Cost = Pallet `purchase_price` sum + standalone `pallet__isnull=True` `acquisition_cost` sum; Realized Revenue; Net Margin; Active Stock Value).
    - **Dashboard, Detail & Firewall**: Adds `?provider=<id>` / `?provider=none` composable dashboard filtering, `.product-card-provider-badge` card pills, Product Detail (`#workspacePanelListing` & header `#product-provider-badge`) Manager-only `acquisition_cost` & origin selectors, `ProviderAdmin` in `manager_admin_site`, and strict Storefront / Assistant financial isolation.
    - **Decision:** Approved per [docs/ideas/product-origins-and-providers.md](file:///C:/Users/Jose/antigravity/epic-tesla/docs/ideas/product-origins-and-providers.md) and [docs/prds/PRD-product-origins-and-providers.md](file:///C:/Users/Jose/antigravity/epic-tesla/docs/prds/PRD-product-origins-and-providers.md).

47. **Unified Forgiving & Multi-Field Product Search (Phase 52):**
    - **Scoped SQLite Unicode Case & Diacritic Folding (`inventory/apps.py`, `inventory/services/search_service.py`)**: Registers deterministic 2-arg and 3-arg SQLite `unaccent_like` functions via `connection_created` paired with the custom `UnaccentIContains` (`__unaccent_icontains`) Django ORM lookup registered on `CharField` and `TextField` (with ASCII fast path in `fold_search_text`), making product search 100% accent-insensitive (`camara` ↔ `cámara`) and Unicode case-insensitive (`CÁMARA` ↔ `cámara`, `NIÑO` ↔ `niño`) while leaving standard ORM `__iexact` / `__icontains` lookups globally untouched and migrating cleanly with zero schema changes.
    - **Multi-Token `AND` Engine & Scope Firewall (`build_search_query(query_str, scope="internal" | "public")`)**: Tokenizes multi-word queries (`AND` across tokens, `OR` across fields, quoted phrase support preserved verbatim) and separates internal fields (`id`/`#Ref`, `ai_title`, `raw_note`, `ai_description`, `category__name`/`name_en`, `provider__name`, `pallet__number`/`name`/`notes`, `sold_channel_notes`, `sold_marketplace__name`, `Exists(ProductClarification)`, `Exists(ProductListingLink(is_active=True))`, and dates) from public storefront fields (`id`/`#Ref`, `ai_title`, `ai_description`, `category__name`/`name_en`).
    - **Smart Shorthands & Search-Scoped Dashboard Counters (`inventory/views.py`, `dashboard.html`)**: Normalizes compact and spaced shorthands (`#<id>` / `# <id>` / `ref:<id>` / `Ref: <id>`, `pale:<n>` / `Pallet <n>` / `Palé <n>`, and price bounds `<20 €`, `> 50`, `15..50 €`, `15 - 50 €`), scopes dashboard status tab badge counts (`counts_qs`) to the active `search_query` while keeping `erased_count` hidden (`0`) for non-managers, and renders clickable cross-tab recovery pills when matches exist in other tabs (omitting `compliance` from pill URLs because `counts_qs` is unscoped by compliance).
    - **Decision:** Approved per [docs/ideas/product-search-improvements.md](file:///C:/Users/Jose/antigravity/epic-tesla/docs/ideas/product-search-improvements.md) and [docs/prds/PRD-product-search-improvements.md](file:///C:/Users/Jose/antigravity/epic-tesla/docs/prds/PRD-product-search-improvements.md).

48. **Resilient Gemini Model Discovery, Effort Control & Self-Healing Routing (Phase 53):**
    - **Explicit `v1beta` Pinning (`config/settings.py`, `inventory/services/compliance_service.py`)**: Defines `GEMINI_API_VERSION = "v1beta"` and `get_gemini_http_options()` passed to all `genai.Client(...)` instantiations so `google-genai >= 3.0.0` never defaults to `v1` (where `-latest` aliases 404 and JSON mode is disabled).
    - **Unified Model Routing & Thinking Effort Control (`inventory/models.py`, migration `0030`)**: Upgrades `AIPromptConfiguration.model_name` default from `gemini-2.5-flash` to `gemini-4-hydrogen`, adds optional per-task overrides (`intake_model_name`, `compliance_model_name`, `policy_sync_model_name` — blank inherits `model_name`), and adds `thinking_level` (`ThinkingLevel`: `minimal`, `low` [default], `medium`, `high`).
    - **Model-Aware Effort Clamping (`resolve_thinking_config`)**: Automatically clamps `thinking_level="minimal"` to `"LOW"` on models that do not support `MINIMAL` (such as `gemini-4-hydrogen`, `gemini-4-argon`, `gemini-4-carbon`, and `gemini-3.8-flash`), cutting `gemini-4-hydrogen` thought token spend by >60% and latency from `~6.7s` to `~3.8s` without risking `400 INVALID_ARGUMENT`.
    - **Live Capability-Filtered Model Discovery & Self-Healing Fallback (`fetch_available_gemini_models`, `generate_content_with_fallback`, `AIPromptConfigurationAdmin`)**: Queries `client.models.list()`, filters out non-JSON/specialized models (TTS, image-gen, audio, live, robotics), caches choices for 1 hour with a one-click Admin refresh action/button, and retries `404 NOT_FOUND` / `400 INVALID_ARGUMENT` errors across `("gemini-4-hydrogen", "gemini-3.8-flash", "gemini-flash-latest")`.
    - **Decision:** Approved per [docs/ideas/resilient-gemini-model-management.md](file:///C:/Users/Jose/antigravity/epic-tesla/docs/ideas/resilient-gemini-model-management.md) and [docs/prds/PRD-resilient-gemini-model-management.md](file:///C:/Users/Jose/antigravity/epic-tesla/docs/prds/PRD-resilient-gemini-model-management.md).

49. **Action Progress & Non-Blocking Loading Feedback System (Phase 54):**
    - **Global Declarative Feedback Engine (`inventory/templates/inventory/base.html`)**: Exposes `window.AppFeedback` (`setButtonLoading`, `resetButtonLoading`, `resetAll`, `createStagedProgressController`) plus GPU-composited shimmer keyframes (`prefers-reduced-motion`-aware). Delegates `submit` handling for POST forms with `data-loading-text` buttons while respecting `e.defaultPrevented`, `data-confirm-message` modal confirmation gates, double-submit locking, queued button disabling (preserving submitter `name`/`value` payload), and `pageshow` (`bfcache`) restoration.
    - **Non-Blocking Staged AI Skeletons (`intake.html`, `product_detail.html`)**: Adds `#aiIdentificationSkeleton` (`role="status"`, `aria-live="polite"`, `aria-busy="true"`, staged progress labels, `tabular-nums` elapsed timer, and MSRP/Resale layout placeholders) plus network-error fallback banner on `/intake/`, and `#aiGeneratingSkeleton` + SVG button spinner on `/products/<pk>/` without blocking page readability.
    - **Uniform Form Button Coverage & Narrow Viewport Guardrails**: Applies localized `data-loading-text` across staging saves, ClauseGuard compliance verification, photo uploads, clarifications, marketplace link actions, trash/pallet/provider forms, and `#btnProceedActionConfirm`, maintaining zero horizontal overflow down to `320×711` / `360×800`.
    - **Decision:** Approved per [docs/ideas/action-progress-and-loading-feedback.md](file:///C:/Users/Jose/antigravity/epic-tesla/docs/ideas/action-progress-and-loading-feedback.md) and [docs/prds/PRD-action-progress-and-loading-feedback.md](file:///C:/Users/Jose/antigravity/epic-tesla/docs/prds/PRD-action-progress-and-loading-feedback.md).

50. **Public Store Shelf Redesign & Astro Frontpage Alignment (Phase 55):**
    - **Public-Only Scope & Root Shelf Routing (`storefront/views.py`, `storefront/context_processors.py`)**: Retires the duplicate Django corporate landing page (`home.html`) since `rapidopackvalencia.es` (Astro) manages the landing experience; delegates `/` (`storefront:home`) directly to `catalog_view` while keeping `/tienda/` (`storefront:catalog`), `/tienda/categoria/<slug>/`, `/tienda/producto/<slug>-<pk>/`, `/como-comprar/`, `/go/whatsapp/`, `/go/link/<link_pk>/`, and legal routes intact. Internal `inventory/` routes, templates, and workflows remain 100% untouched.
    - **Aligned Design System (`base_public.html`)**: Matches `rapidopackvalencia.es` palette (`#ffffff`, `#f4f6f8`, `#e2e8f0`, `#111820` dark slate, `#059652` primary emerald, `#047842` hover, `#ecfdf5` mint wash, `#6ee7b7` dark-mode mint) and typography (`Outfit`, `Plus Jakarta Sans`, `JetBrains Mono`, `Material Symbols Outlined`), with header/footer navigation links back to `https://rapidopackvalencia.es` (`astro_landing_url`) and dark `#111820` footer.
    - **Minimalist Gallery Shelf & Decluttered Contact Flow (`catalog.html`, `_product_card.html`, `_purchase_box.html`, `product_detail.html`)**: Replaces bulky landing chrome with a compact `01 // ESTANTERÍA ONLINE` header, unified search + `#categoryRail` + filter strip, button-free shelf cards (with `-XX% PVP`, condition pill, subtle `W`/`V`/`M` external platform indicators, and full-card clickable title), a bottom `#111820` *"02 // Contacto y Otras Tiendas"* banner linking to WhatsApp and `active_marketplace_sites`, and focused WhatsApp primary CTA + tracked external marketplace cards on the Product Detail page.
    - **Decision:** Approved per [docs/ideas/store-shelf-redesign.md](file:///C:/Users/Jose/antigravity/worktrees/epic-tesla/redesign_store_shelf/docs/ideas/store-shelf-redesign.md) and [docs/prds/PRD-store-shelf-redesign.md](file:///C:/Users/Jose/antigravity/worktrees/epic-tesla/redesign_store_shelf/docs/prds/PRD-store-shelf-redesign.md).





51. **Storefront Header & Logo Parity with `rapidopackvalencia.es` (Phase 56):**
    - **Pixel-Parity Top Bar (`base_public.html`, `storefront/context_processors.py`)**: Replaces the custom Django storefront navbar with the exact `rapidopackvalencia.es` header (`sticky top-0`, `h-28 sm:h-32 lg:h-36`, `border-t-[3px] border-t-primary`, `bg-white/95 backdrop-blur-md`), self-hosted official logo (`storefront/static/storefront/img/logo-rapido-pack-valencia.png`, `916×641`), `xl:` live open/hours status indicator (`#header-live-status`), exact 4-item navigation (`INICIO`, `PAQUETERÍA`, `OUTLET` active mint pill, `CONTACTO`), `640 39 74 34` telephone pill (`tel:640397434`), and native `<details>` mobile hamburger drawer (`#mobileNavDrawer`).
    - **Control Relocation & Continuity (`base_public.html`, `catalog.html`)**: Relocates the `ES | EN` language switcher into the dark `#111820` footer and surfaces `"How to buy"` + `"WhatsApp"` CTAs inside the Store Shelf editorial header (`catalog.html`) and footer, keeping the top bar visually identical to `rapidopackvalencia.es` while preserving all accessibility and bilingual guarantees.
    - **Decision:** Approved per [docs/prds/PRD-header-astro-parity.md](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/redesign_store_shelf/docs/prds/PRD-header-astro-parity.md).

52. **Dashboard Configurable Page Size Selector (20 / 50 / 100 — Phase 57):**
    - **Whitelisted Pagination & Session Memory (`inventory/views.py`)**: Replaces fixed `PAGE_SIZE = 20` pagination in `dashboard_view` with `_resolve_dashboard_page_size(request)` enforcing `ALLOWED_PAGE_SIZES = (20, 50, 100)` (default `20`), persisting valid selections in `request.session["dashboard_per_page"]`, sanitizing malformed `?per_page=` values, resetting to page 1 on size switches via `per_page_base_query`, and keeping the public storefront (`/tienda/`) unchanged at 20 items/page.
    - **Above-Grid Compact Results Bar & 1-Tap Segmented Selector (`inventory/templates/inventory/dashboard.html`)**: Adds `#dashboardResultsBar` directly above the product grid (always visible whenever `paginator.count > 0`, even on 1-page result sets) featuring the localized results counter and a 1-tap segmented pill group (`#perPageSelector`: `20 | 50 | 100`) while keeping Previous/Numbers/Next in the bottom pagination bar (`has_other_pages`). Zero horizontal overflow on OPPO A74 (`360×800` & `320×711`).
    - **Zero-N+1 & Lazy Loading for 100-Item Pages (`inventory/models.py`, `inventory/views.py`, `dashboard.html`)**: Makes `Product.primary_image` prefetch-cache-aware, prefetches ordered `ProductImage` rows, switches card image counters to `product.images.all|length`, and applies `loading="lazy"` (`forloop.counter > 4`) + `decoding="async"` on card thumbnails.
    - **Decision:** Approved per [`docs/prds/PRD-dashboard-page-size-selector.md`](file:///C:/Users/Jose/antigravity/epic-tesla/docs/prds/PRD-dashboard-page-size-selector.md).

53. **PWA Dashboard Launch & Backend-Only Installability (Phase 58):**
    - **Manifest Launch Target & Identity (`inventory/views.py`)**: Updates `manifest_view` (`/manifest.json`) to declare `"id": "/dashboard/"` and `"start_url": "/dashboard/"` while keeping `"scope": "/"` so internal sibling routes (`/intake/`, `/products/<pk>/`, `/pallets/`) remain inside standalone mode without an in-app browser URL bar. `/manifest.json` remains HTTP `200 OK` without login redirects for credential-less browser fetches.
    - **Dashboard-Only Installability & Surface Isolation (`inventory/templates/inventory/base.html`, `inventory/templates/inventory/dashboard.html`)**: Moves `<link rel="manifest">` and `apple-mobile-web-app-*` standalone meta tags into `{% block pwa_install_head %}` rendered exclusively on `/dashboard/` when `user.is_authenticated` (browser native prompt only, no custom install button). Gates `/sw.js` registration and App Badging sync behind `{% if user.is_authenticated %}` so Web Push remains active across `/dashboard/`, `/intake/`, `/products/<pk>/`, and `/pallets/`, while anonymous `/login/` and all public `storefront/` routes emit zero manifest links, standalone tags, or Service Worker registration.
    - **Storefront Escape Hatch & Push Fallback Consistency (`inventory/templates/inventory/base.html`, `inventory/templates/inventory/sw.js`, `inventory/services/push_service.py`)**: Adds `target="_blank" rel="noopener noreferrer"` to desktop and mobile (`#mobile-link-storefront`) Storefront navigation links so public catalog visits from an installed PWA open in a browser tab, and updates default push notification fallback URLs in `sw.js` and `push_service.py` from `"/"` to `"/dashboard/"`.
    - **Decision:** Approved per [`docs/prds/PRD-pwa-dashboard-launch-and-backend-only-install.md`](file:///C:/Users/Jose/antigravity/epic-tesla/docs/prds/PRD-pwa-dashboard-launch-and-backend-only-install.md).

54. **On-Demand AI Web Research & Consistent Research-Then-Write Pipeline (Phase 59):**
    - **Two-Speed Manager Staging Workflow (`inventory/templates/inventory/product_detail.html`, `inventory/views.py`)**: Keeps standard **Generate with AI** fast by default, and adds an opt-in **`🌐 Web Research (AliExpress / Web)`** toggle (`#id_use_web_search`) plus an optional model-code/keyword clue field (`#id_search_hint`, `text-base sm:text-sm`) in `#aiCommandToolbar`.
    - **Decoupled Two-Stage Pipeline & Prompt Determinism (`inventory/services/compliance_service.py`, `inventory/services/ai_service.py`)**: Pass 1 (`_research_product_facts`, `WebResearchFactsSchema`) uses Google Search Grounding (`tools=[types.Tool(google_search=types.GoogleSearch())]`) solely for brand/model/specs/MSRP/resale/source extraction. Pass 2 (Strict Copywriter, `ProductListingSchema`) sends `AIPromptConfiguration.system_instruction` via Gemini's native `config.system_instruction`, uses a deterministic per-product `seed` (self-healing `400` rejections) and `DEFAULT_TEMPERATURE = 0.1`, locks ClauseGuard Stage 1 input to immutable notes/clarifications (preventing Run-1 vs Run-2 prompt drift), and reuses saved `ai_research_data` facts inside `<verified_product_facts>`.
    - **Persistent Research Insights (`Product.ai_research_data`, migration `0031`)**: Stores structured web research outputs in `Product.ai_research_data` (`JSONField`, read-only in `ProductAdmin`), refreshes valuation benchmarks without overwriting `sale_price`, and renders `#aiWebResearchCard` in Tab 1 (`Listing`) of `/products/<pk>/`.
    - **Decision:** Approved per [`docs/ideas/ai-web-research-identification.md`](file:///C:/Users/Jose/antigravity/epic-tesla/docs/ideas/ai-web-research-identification.md), [`docs/ideas/ai-consistent-copywriting-pipeline.md`](file:///C:/Users/Jose/antigravity/epic-tesla/docs/ideas/ai-consistent-copywriting-pipeline.md), and [`docs/prds/PRD-ai-web-research-identification.md`](file:///C:/Users/Jose/antigravity/epic-tesla/docs/prds/PRD-ai-web-research-identification.md).

55. **Multi-Tenant SaaS MVP, Feature Flags, Parameterized AI Credit Wallet & Prompt-Injection Firewall (`rapidopack.es`, Phase 60):**
    - **`APP_MODE` Twin-Deployment Architecture (`config/settings.py`, `config/urls.py`, `config/urls_saas.py`)**: Runs `APP_MODE=storefront` (default, physical store + Tenant #1 with all features unlocked) and `APP_MODE=saas` (`rapidopack.es`, bilingual SaaS landing at `/`, `404` isolation on `/tienda/`, `/como-comprar/`, `/go/whatsapp/`, suppressed store GTM/address/storefront links, isolated **PostgreSQL** via `DATABASE_URL` + `psycopg[binary]`, **Mailjet** SMTP verification/resets, separate `GEMINI_API_KEY`) from one unified codebase.
    - **`Organization` Multi-Tenancy & Tenant #1 Backfill (`inventory/models.py`, `inventory/middleware.py`)**: Adds `Organization` and `OrganizationMembership` (`owner`, `manager`, `assistant`), scopes `Product`, `Pallet`, `Provider`, `IntakeBatchSession`, `ProductStatusLog`, and OCI media paths (`tenants/<org_id>/products/%Y/%m/`) to `organization`, converts `Pallet.number` and `Provider.name`/`slug` to per-organization `UniqueConstraint`s, adds `ProductQuerySet.for_organization(org)`, scopes Web Push and navbar badges per tenant, adds `UnaccentIContains.as_postgresql` (`translate(LOWER(...))`), and backfills existing store data to Tenant #1 (`Rápido Pack`, `unlimited` plan).
    - **Entitlements Engine, Parameterized AI Credits & Stripe Seam (`inventory/services/entitlements_service.py`)**: Introduces `Plan`, Stripe-ready `Subscription` (`billing_provider`, nullable `stripe_customer_id`, `stripe_subscription_id`, `stripe_price_id`, `status`, `current_period_start`, `current_period_end`), `OrganizationFeatureOverride`, and `AICreditLedger` with atomic `select_for_update` / `F()` credit deduction and automatic refund on `AIServiceError`. Base `free-trial` enforces `max_active_products=50` and parameterized AI credit weights (`intake_identify=1`, `copywriting=1`, `verify_compliance=1`, `web_search_research=3`), with per-org overrides in `/platform-admin/`.
    - **SaaS Identity, Visible Paywall Telemetry & Platform Superadmin Control Plane (`inventory/views_saas.py`, `inventory/views_platform_admin.py`)**: Turnstile-protected `/register/` with Mailjet email verification, password reset flow, and optional `REQUIRE_ADMIN_APPROVAL`; strict separation of `is_platform_admin` (`is_superuser`/`is_staff`) vs. Tenant `Owner` (`is_staff=False`); visible locked-feature affordances (`ai_pricing`, `ai_web_search`, `ai_policy_analyzer`, `inventory_pallets`, `team_assistants`) recording `FeatureDemandEvent` telemetry via `POST /api/features/<feature_key>/interest/`; and `/platform-admin/` for tenant/user management, parameterized credit/limit overrides, feature flag toggles, pilot assistant provisioning, demand rankings, and `PromptAbuseLog` triage.
    - **Hardened AI Prompt-Injection Firewall (`inventory/services/prompt_firewall.py`, `inventory/services/ai_service.py`)**: Moves `identify_intake_product` to native `system_instruction`, enforces case-insensitive `_strip_xml_tag`, fences `raw_note`, `search_hint`, and `ProductClarification` Q&A/notes with length/count caps, adds anti-visual-injection directives, prevents LLM outputs from overriding Stage 1 deterministic ClauseGuard hard-block matches, enforces per-user burst rate-limiting, and logs suspicious payloads to `PromptAbuseLog`.
    - **Decision:** Spec authored per [`docs/ideas/saas-feature-flags-mvp.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/saas_feature_flags_mvp/docs/ideas/saas-feature-flags-mvp.md) and [`docs/prds/PRD-saas-feature-flags-mvp.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/saas_feature_flags_mvp/docs/prds/PRD-saas-feature-flags-mvp.md).

56. **SaaS Plan Management & Dynamic Landing (Phase 60D):**
    - **Bilingual & Visibility Schema (`inventory/models.py`, migration `0035`)**: Extends `Plan` with `name_es`, `description_es`, `is_public` (`default=False`), and `display_order` (`default=10`), adds `get_localized_name()` / `get_localized_description()`, updates default ordering to `["display_order", "monthly_price_eur", "id"]`, and sets launch-ready seed defaults (`free-trial` active + public + default; `solo-pro` & `shop-team` inactive + private until rolled out; `unlimited` active + private).
    - **Non-Clobbering Seed & Default Resolution Fixes (`inventory/services/entitlements_service.py`, `seed_saas_plans`)**: Switches `seed_default_plans(reset=False)` to `get_or_create` (preserving runtime admin plan edits, with opt-in `--reset` CLI flag) and fixes `get_default_plan()` to resolve `is_default=True, is_active=True, is_unlimited=False` first.
    - **Transactional Plan Service & Force-Migration (`inventory/services/plan_service.py`)**: Implements `create_plan`, `update_plan`, `set_plan_active`, `set_plan_public`, `set_default_plan`, and `clone_plan`. Disabling a plan with active subscribers requires an active non-unlimited `target_plan` and migrates subscriptions atomically (`transaction.atomic()`), preserving `ai_credits_balance` by default with an optional `sync_credits` balance reset logged to `AICreditLedger` (`plan_migration_sync`), while automatically promoting `is_default` and protecting `is_unlimited` and the last remaining active plan.
    - **Superadmin Plan UI & Adaptive Dynamic Landing (`/platform-admin/plans/`, `views_saas.py`, `saas/landing.html`)**: Adds 7 `@platform_admin_required` routes + responsive OPPO A74-safe UI (`/platform-admin/plans/`, create/edit forms with all 7 `CANONICAL_FEATURE_FLAGS` & 4 credit weights, clone, and `<dialog id="disablePlanModal">`) and drives `saas/landing.html` hero allowance & centered `1/2/3+`-col plan cards from live `is_active=True, is_public=True` DB rows.
    - **Decision:** Spec authored per [`docs/ideas/saas-plan-management.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/saas_feature_flags_mvp/docs/ideas/saas-plan-management.md) and [`docs/prds/PRD-saas-plan-management.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/saas_feature_flags_mvp/docs/prds/PRD-saas-plan-management.md).

57. **High-Conversion Wallapop SaaS Landing Page, Frictionless Inline Signup & Meta Pixel (Phase 60E):**
    - **7-Section Conversion Funnel (`inventory/templates/saas/landing.html`)**: Replaces the generic SaaS preview with a bilingual ES-first + EN Wallapop seller landing funnel covering: (1) Hero with interactive HTML/CSS dual-tab smartphone mockup (*Panel de Inventario* + *Ficha IA*), CTA scrolling to `#registro`, and live `default_plan` allowance summary; (2) 3 Benefits (*Centro de mando*, *IA enfocada al producto real*, *Velocidad real sin riesgo de bloqueos*); (3) 3-Step *Cómo funciona* (`De tu móvil a Wallapop`); (4) *Visión de Futuro* callout highlighting *especiales de lanzamiento* (Vinted + synced webstore); (5) Dynamic Phase 60D Plans grid (`is_active=True, is_public=True`); (6) Frictionless inline signup (`#registro`: `Nombre`, `Correo electrónico`, `Contraseña`, optional monthly volume dropdown, Turnstile); and (7) 3 sharpened FAQs (Wallapop safety, mobile + desktop sync, and photo-to-inventory AI advantage over standalone ChatGPT).
    - **Lead Qualification (`Organization.monthly_volume_tier`, Migration `0036`)**: Captures optional seller scale (`less_than_15`, `15_to_50`, `more_than_50`) via `SaaSRegistrationForm` (making `workspace_name` optional with clean auto-derivation for inline signups) and surfaces lead segments in `/platform-admin/` and `OrganizationAdmin`.
    - **Meta Pixel Conversion Tracking (`META_PIXEL_ID`, `saas/_meta_pixel.html`)**: Strictly numeric-validated optional `META_PIXEL_ID` exposed solely in `APP_MODE=saas` (`saas_context()`), firing `PageView` on SaaS landing/auth templates and one-shot `CompleteRegistration` (consumed once from `request.session`) on `/verify-email/pending/`.
    - **Decision:** Spec authored per [`docs/prds/PRD-saas-landing-redesign.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/saas_feature_flags_mvp/docs/prds/PRD-saas-landing-redesign.md).

58. **Rápido Pack Brand Identity, Logos, Favicons & Unified Color Palette (Phase 60F):**
    - **Transparent Brand Logos & Complete Favicon/PWA Suite (`inventory/static/inventory/img/`, `inventory/static/inventory/icons/`)**: Processes the official Rápido Pack icon mark and horizontal full lockup via Pillow into tightly trimmed, transparent RGBA UI logos (`logo-mark.png`, `logo-full.png`) plus `favicon.ico` (`16×16`/`32×32`), `favicon-32x32.png`, `apple-touch-icon.png` (`180×180`), `icon-192.png` (`192×192`), and `icon-512.png` (`512×512`), wired across `saas/landing.html`, `inventory/base.html`, `admin/base_site.html`, and `manifest_view` (`theme_color="#0D1B3E"`, `background_color="#F7FAFC"`, `short_name="Rápido Pack"`).
    - **Unified Palette & WCAG AA Guardrails (`Color_pallete_rapido.pdf`)**: Applies `#0D1B3E` (Azul Marino "Rápido" for headings, dark buttons, borders, theme-color), `#12B3B0` (Turquesa "SaaS / AI" for icons, accents, focus rings, paired with `#0A7B79` AA shade for small light-surface links), `#3FE8A3` (Verde Menta "Publicar" CTA buttons **strictly paired with `#0D1B3E` Navy text** for 10.7:1 AAA legibility), `#FFFFFF`, `#F7FAFC` canvas, and `#4A5568` body prose (`Plus Jakarta Sans` + `Outfit` landing headings) across SaaS landing, auth screens, internal workspace, Platform Admin, and Django Admin, while keeping semantic operational status badges (amber/rose/sky) legible for warehouse staff.
    - **Responsive Navbar & Storefront Isolation**: Displays `logo-full.png` on landing and desktop/tablet (`>= 640px`) internal navbars, gracefully switching to compact `logo-mark.png` on narrow Android viewports (`320×711` / `360×800`) to guarantee zero wrapping or horizontal overflow while preserving physical `storefront/` (`rapidopackvalencia.es`) isolation.
    - **Decision:** Spec authored per [`docs/prds/PRD-saas-brand-identity-and-palette.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/saas_feature_flags_mvp/docs/prds/PRD-saas-brand-identity-and-palette.md).

59. **SaaS Landing Revamp (Direction B) & Bilingual Legal Pages (Phase 60G):**
    - **Env-Driven Legal Metadata & SaaS Routes (`config/settings.py`, `inventory/context_processors.py`, `config/urls_saas.py`, `inventory/views_saas.py`)**: Adds `SAAS_SUPPORT_EMAIL` (`soporte@rapidopack.es`), `SAAS_LEGAL_ENTITY` (`Rápido Pack`), `SAAS_LEGAL_TAX_ID` (`""`), and `SAAS_LEGAL_ADDRESS` (`España`), exposed cleanly via `saas_context()` and rendered on real bilingual `/privacy/` (`saas_privacy`) and `/terms/` (`saas_terms`) pages gated behind `_require_saas_mode()` (`200 OK` under `APP_MODE=saas`, `404` under `APP_MODE=storefront`). `/privacy/` accurately discloses RGPD Art. 6 bases, Mailjet SMTP, Google Gemini API, Cloudflare Turnstile, OCI/Cloud storage, and optional Meta Pixel.
    - **Direction B Landing Revamp (`inventory/templates/saas/landing.html`, `inventory/templates/saas/register.html`)**: Eliminates the redundant Benefits grid and multi-row mobile sticky header (`logo-mark.png` on `< sm`, `logo-full.png` on `sm:+` on one compact row); upgrades `#heroPhoneMockup` `#tabMockupAi` to a concrete **Before → After** showcase; replaces duplicate cards with one 3-step visual workflow tour (`De tu móvil a Wallapop`) with honest 1-by-1 assisted publish mechanics; adds `#volumeGrowthSection` Dark Navy unified 3-tier volume/credit/capability switcher; enriches Plans with credit rules + non-priced *Próximamente* preview tiers (`Plan Pro`, `Plan Equipo`) alongside live DB starter card when `public_plan_count == 1`; adds RGPD consent links on both landing and `/register/`; collapses 5 sharp FAQs by default; and updates the `#0D1B3E` footer with `SAAS_SUPPORT_EMAIL` and `/privacy/` + `/terms/` links. Zero DB migrations and zero `storefront/` edits.
    - **Decision:** Spec authored per [`docs/ideas/saas-landing-revamp.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/saas_feature_flags_mvp/docs/ideas/saas-landing-revamp.md) and [`docs/prds/PRD-saas-landing-revamp-and-legal.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/saas_feature_flags_mvp/docs/prds/PRD-saas-landing-revamp-and-legal.md).

60. **Plan-Gated Web Push Notifications (`plan-notifications`, Phase 60H):**
    - **Canonical Flag & Plan Defaults (`inventory/models.py`, `plan_service.py`, `entitlements_service.py`, Migration `0037`)**: Adds `"push_notifications"` to `CANONICAL_FEATURE_FLAGS` and `FEATURE_FLAG_META`, defaulting `False` on `free-trial` and `solo-pro`, and `True` on `shop-team` and `unlimited` (Tenant #1). Exposes toggle controls natively in `/platform-admin/plans/` and `/platform-admin/organizations/<id>/`.
    - **Backend & Navbar Gating (`inventory/views.py`, `push_service.py`, `intake_batch_service.py`, `context_processors.py`, `base.html`)**: `pwa_push()` resolves `push_feature_enabled = has_feature(org, "push_notifications")`; `base.html` hides `#push-toggle-btn`, `#push-test-btn`, and mobile drawer push controls completely when `False` (zero paywall clutter). `POST /api/push/subscribe/` and `/api/push/test/` return `403`, server-side push dispatchers return `0` for unentitled tenants, and `/api/push/unsubscribe/` stays open so downgraded subscribers can remove stale endpoints cleanly.
    - **Decision:** Spec authored per [`docs/prds/PRD-plan-notifications.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/saas_feature_flags_mvp/docs/prds/PRD-plan-notifications.md).

61. **Subscriber Account Dashboard & User Phone Profile (`subscriber-account`, Phase 60H):**
    - **Capability Build Order:** `plan-notifications` → `subscriber-account`.
    - **`UserProfile` Schema & Optional Phone (`inventory/models.py`, Migration `0037`)**: Adds `UserProfile` (`OneToOneField` to `AUTH_USER_MODEL`) with validated optional `phone` (`7–15` digits, leading `+` allowed), `pending_email`, and `pending_email_requested_at`, plus `get_or_create_user_profile(user)` helper. Optional `phone` captured on `/account/`, `/register/` (leaving landing `#registro` unchanged), Django Admin (`UserProfileInline`), and `/platform-admin/organizations/<id>/`.
    - **Subscriber `/account/` Dashboard & Verified Email Change (`inventory/views_account.py`, `inventory/forms.py`, `inventory/urls.py`, `account.html`, `base.html`)**: Authenticated workspace page displaying tenant plan, quotas, AI credits, and enabled features alongside 3 self-service flows: Profile & Phone update (Owners may also rename their `Organization`), Password change (`update_session_auth_hash`), and Password-Verified Email Change (`TimestampSigner` 24h confirmation link sent to `pending_email`, Resend/Cancel support, keeping `username` synced when `username == old_email`). Accessible via clickable navbar username and mobile drawer `Account` link, OPPO A74 (`320×711` / `360×800`) compliant with zero `storefront/` changes.
    - **Decision:** Spec authored per [`docs/prds/PRD-subscriber-account-dashboard.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/saas_feature_flags_mvp/docs/prds/PRD-subscriber-account-dashboard.md).

62. **Cloudflare Turnstile Auth Hardening (`turnstile-auth-hardening`, Phase 60I):**
    - **Capability Build Order:** `turnstile-auth-hardening` → `superadmin-user-credentials` (zero DB migrations, zero `storefront/` changes).
    - **Action-Bound Siteverify & System Check (`inventory/services/turnstile_service.py`, `inventory/checks.py`, `inventory/context_processors.py`)**: Extends `verify_turnstile_token(..., expected_action=...)` to enforce matching Turnstile `action` payloads (`login`, `admin_login`, `register`, `password_reset`, `verify_resend`) while preserving Cloudflare dummy pass/fail test keys; exposes active `TURNSTILE_LANGUAGE` (`es`/`en`); adds Django security check `inventory.W001` when `TURNSTILE_ENABLED` env is truthy with missing keys; and surfaces read-only Turnstile configuration status on `/platform-admin/`.
    - **Full Auth Coverage & UX Polish (`inventory/forms.py`, `inventory/views_saas.py`, `inventory/urls.py`, `_turnstile_widget.html`, `login.html`, `password_reset.html`, `verify_email_pending.html`, `register.html`, `landing.html`, `admin/login.html`)**: Extends Turnstile enforcement to `/password-reset/` (`TurnstilePasswordResetForm`) and `/verify-email/resend/` (`verify_email_resend_view`), standardizes narrow-mobile responsive Turnstile rendering (`320×711` / `360×800`), and preserves submitted username/email fields on validation error re-render.
    - **Decision:** Spec authored per [`docs/prds/PRD-turnstile-auth-hardening.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/saas_feature_flags_mvp/docs/prds/PRD-turnstile-auth-hardening.md).

63. **Superadmin Manual User Credential Management (`superadmin-user-credentials`, Phase 60I):**
    - **Shared Credential Service (`inventory/services/user_credentials_service.py`)**: Provides `admin_update_user_email` (immediate superuser-only email override with `<= 150` char / uniqueness checks, automatic `username` sync when matching `old_email`, and clearing stale `UserProfile.pending_email`) and `admin_set_user_password` (validated manual or 16-char auto-generated password update via `set_password()`, invalidating target user's active sessions cleanly).
    - **Platform Control Plane & Django Admin (`inventory/views_platform_admin.py`, `inventory/urls.py`, `organization_detail.html`, `inventory/admin.py`)**: Mounts org-scoped superadmin-only POST endpoints (`platform_admin_update_member_email_view`, `platform_admin_set_member_password_view`) behind accessible per-member `<details>` controls on `/platform-admin/organizations/<org_id>/` (blocking cross-org IDOR and non-superuser access), and updates `CustomUserAdmin.save_model` so manual email edits in Django Admin also sync `username` and clear `pending_email`.
    - **Decision:** Spec authored per [`docs/prds/PRD-superadmin-user-credentials.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/saas_feature_flags_mvp/docs/prds/PRD-superadmin-user-credentials.md).

64. **Superadmin-Only Footer Build Info & Clean Copyright Footer (`footer-debug-superadmin-only`, Phase 60J):**
    - **Defense-in-Depth Footer Gating (`inventory/context_processors.py`, `inventory/templates/inventory/base.html`)**: Restricts `build_info(request)` and `#footer-build-time`, `#footer-build-sha`, `#footer-build-env` strictly to authenticated `is_superuser=True` users (`build_info` returns `None` for anonymous visitors and all non-superuser accounts including Assistants, Tenant Owners, Managers, and non-superuser Staff). Replaces internal `"Inventory & AI Staging Hub • Powered by Django & Gemini Vision"` footer text with clean localized copyright copy (`#footer-copyright`: `© <year> {{ SAAS_BRAND_NAME }}. All rights reserved.`), aligned in `tests/test_build_info.py` and `tests/test_browser_daily_workflow.py` with zero DB migrations and zero `storefront/` changes.
    - **Decision:** Spec authored per [`docs/prds/PRD-footer-debug-superadmin-only.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/saas_feature_flags_mvp/docs/prds/PRD-footer-debug-superadmin-only.md).

65. **Configurable AI Photo Analysis Limit per Plan (`ai-photo-analysis-limit`, Phase 60K):**
    - **Capability Build Order:** `ai-photo-analysis-limit` → `saas-landing-marketplaces-copy` (combined idempotent Migration `0038`).
    - **Schema & Plan Controls (`inventory/models.py`, `entitlements_service.py`, `plan_service.py`, `views_platform_plans.py`, `views_platform_admin.py`, `plan_form.html`, `plans_list.html`, `organization_detail.html`)**: Adds `Plan.max_ai_photos_per_product` (`PositiveIntegerField(default=3)`) and `OrganizationFeatureOverride.max_ai_photos_per_product_override` (`PositiveIntegerField(null=True, blank=True)`), validated within `1..20`, exposed via `get_limit(org, "max_ai_photos_per_product")` + `get_entitlement_snapshot(org)`, and editable in `/platform-admin/plans/` and `/platform-admin/organizations/<id>/`.
    - **Uniform AI Pipeline Enforcement (`inventory/views.py`, `inventory/services/ai_service.py`, `intake.html`)**: Replaces hardcoded `[:3]` intake slices (`intake.html`, `intake_identify_view`, `identify_intake_product`, preflight system prompts) and hardcoded `[:5]` listing copywriting slice (`generate_product_listing`) with the resolved plan/tenant limit (default `3`), without modifying `Plan.max_photos_per_product` upload storage limits or `storefront/`.
    - **Decision:** Spec authored per [`docs/prds/PRD-ai-photo-analysis-limit.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/saas_feature_flags_mvp/docs/prds/PRD-ai-photo-analysis-limit.md).

66. **SaaS Landing Marketplaces Positioning, Anti-Bot Manual Copy & Plan Cards Revamp (`saas-landing-marketplaces-copy`, Phase 60K):**
    - **Neutral Marketplaces & Manual Workflow Copy (`inventory/templates/saas/landing.html`, `inventory/templates/saas/_legal_base.html`)**: Replaces `"Wallapop"` and `"Vinted"` copy references on the SaaS landing page and shared SaaS legal footer with `"Marketplaces"` (keeping explicit legal non-affiliation clauses in `terms.html` and leaving `storefront/` untouched), and clarifies explicitly in Hero, Mockup CTA, Step 3, and FAQ #1 that copy-pasting and uploading listings happens **manually by hand** without automation bots or Terms of Service risks.
    - **Starter Framing, Plan Checklists & Pro Preview (`inventory/templates/saas/landing.html`, `inventory/views_saas.py`, `entitlements_service.py`, Migration `0038`)**: Reframes initial plan descriptions from `"básico"` / `"base"` to **lightweight & direct tool** positioning (*"herramienta ligera y directa"*), adds base-feature check items (`base_feature_labels`) to the Free Trial card, moves `"AI web research on exact model codes"` from **Pro** to **Team** across both landing preview cards and `DEFAULT_PLANS_SPEC` (`ai_web_search`: `False` on `solo-pro`, `True` on `shop-team`), and adds `"Custom AI descriptions tailored for major marketplaces"` on the Pro preview card as landing-only informational copy (no backend implementation in Phase 60K).
    - **Decision:** Spec authored per [`docs/prds/PRD-saas-landing-marketplaces-copy.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/saas_feature_flags_mvp/docs/prds/PRD-saas-landing-marketplaces-copy.md).

67. **Pallets/Origin & Team Clarification Gating (`pallets-and-team-feature-gating`, Phase 60L):**
    - **Capability Build Order:** `pallets-and-team-feature-gating` → `channels-storefront-and-token-visibility` (zero DB migrations, zero `storefront/` changes).
    - **Intake, Dashboard Filters & Detail Origin/Cost (`inventory_pallets`, `inventory/views.py`, `inventory/forms.py`, `intake.html`, `dashboard.html`, `product_detail.html`)**: Gates Intake `Product Origin` selector & sticky session `last_intake_origin`, Dashboard `#palletFilterForm` / `#providerFilterForm` (and `?pallet=`/`?provider=` filter queries), and Product Detail header pallet/provider pills + `Origin Pallet`, `Origin Provider`, and `Acquisition Cost (€)` fields behind `has_feature(org, "inventory_pallets")`. Preserves previously stored `pallet`, `provider`, and `acquisition_cost` DB fields inside `ProductUpdateForm.clean()` when hidden so plan upgrades/downgrades are 100% lossless.
    - **Notes Tab Ask Assistant Mode (`team_assistants`, `inventory/views.py`, `product_detail.html`)**: Gates the Manager dual-mode tab switcher (`#tabBtnDirectNote` / `#tabBtnAskDoubt`) and `#panelAskDoubt` plus `POST /products/<pk>/clarifications/add/` (`product_add_clarification_view`) behind `has_feature(org, "team_assistants")`, leaving Direct Note (`add_direct_clarification_view`) directly visible for non-team plans while keeping historical clarifications readable.
    - **Decision:** Spec authored per [`docs/prds/PRD-pallets-and-team-feature-gating.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/saas_feature_flags_mvp/docs/prds/PRD-pallets-and-team-feature-gating.md).

68. **Channels Storefront Controls & Superuser-Only Token Metrics (`channels-storefront-and-token-visibility`, Phase 60L):**
    - **Storefront Taxonomy, Flags & Analytics (`public_storefront`, `inventory/views.py`, `inventory/forms.py`, `product_detail.html`)**: Gates Header Storefront Preview (`product.get_public_url`), Storefront Category (`form.category`), Visible in Public Storefront (`form.is_public`), Featured (`form.is_featured`), `public_reference`, and conversion counters (`Public Views`, `WhatsApp Clicks`, `Platform Clicks`) behind `has_feature(org, "public_storefront")`. Separates `reserved_condition_controls_present` from `storefront_controls_present` in `ProductUpdateForm.clean()` so **Condition State** and **Reserved (⏳)** render in a balanced OPPO A74-safe layout and toggle/save reliably without altering hidden storefront fields.
    - **Superuser-Only AI Token Telemetry (`product_detail.html`, `verify_compliance_view`)**: Restricts `#clauseGuardTokenSavings` in `ClauseGuardCard` and the `"· %(saved)s%% tokens saved"` portion of the `verify_compliance_view` flash toast exclusively to `request.user.is_superuser == True`.
    - **Decision:** Spec authored per [`docs/prds/PRD-channels-storefront-and-token-visibility.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/saas_feature_flags_mvp/docs/prds/PRD-channels-storefront-and-token-visibility.md).

69. **SaaS Landing "Ready-to-Sell / Under Your Control" Positioning Refinement (Phase 60M):**
    - **Positioning & Copy Update (`docs/ideas/saas-ready-to-sell-positioning.md`, `inventory/templates/saas/landing.html`, `inventory/views_saas.py`, `locale/es/LC_MESSAGES/django.po`)**: Replaces defensive `"manual"` / `"a mano"` / `"copy and paste"` wording on the Hero, Smartphone Mockup, Step 3 workflow card, Credit Strip, Volume Tier 1, Free Trial base checklist (`BASE_STARTER_FEATURE_LABELS`), and FAQs #2/#3 with benefit-led **"1-tap ready-to-publish listing kit under your full control"** messaging (*"kit listo para publicar con 1 toque bajo tu control"*), while retaining calm, transparent non-bot assurance inside **FAQ #1** and legal clauses in `/terms/` with zero `storefront/` edits.
    - **Decision:** Refined via [`docs/ideas/saas-ready-to-sell-positioning.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/saas_feature_flags_mvp/docs/ideas/saas-ready-to-sell-positioning.md).

70. **SaaS Meta Pixel Controls & Landing Funnel Events (`meta-pixel-config` → `meta-pixel-landing-events`, Phase 60N):**
    - **DB + `.env` Fallback Controls (`PlatformAnalyticsSettings`, Migration `0039`, `marketing_service.py`, `/platform-admin/`)**: Adds cached singleton `PlatformAnalyticsSettings` (`meta_pixel_id`, `meta_pixel_enabled_override`) editable live via Platform Control Plane (`/platform-admin/marketing/meta-pixel/`) and Django Admin, falling back cleanly to `.env` (`META_PIXEL_ENABLED`, `META_PIXEL_ID`). Enforces strict numeric regex (`^[0-9]{5,25}$`), immediate output suppression in `APP_MODE=storefront`, and one-click disable/reset-to-env without server restarts.
    - **Landing Funnel Instrumentation (`_meta_pixel.html`, `landing.html`, `register.html`, `verify_email_pending.html`)**: Guards pixel script behind `IS_SAAS_MODE and META_PIXEL_ENABLED and META_PIXEL_ID`, retaining `PageView` + one-shot `CompleteRegistration` while adding deduplicated zero-PII landing events (`ViewContent` on pricing/demo/volume engagement and `Lead` on signup CTA clicks / `#landingRegisterForm` start).
    - **Decision:** Spec authored per [`docs/prds/PRD-saas-meta-pixel-controls-and-events.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/saas_feature_flags_mvp/docs/prds/PRD-saas-meta-pixel-controls-and-events.md).

71. **SaaS Landing UX Refinements, Plan Comparison Matrix & Multi-Page Mobile Overflow Audit (`saas-landing-updates`, Phase 60O):**
    - **Unified Plan Checklists (`inventory/views_saas.py`, `inventory/templates/saas/landing.html`)**: Attaches ordered `feature_rows` (`BASE_STARTER_FEATURE_LABELS` + non-internal `FEATURE_FLAG_META` flags with `✓` enabled / `✕` disabled states and `sr-only` accessibility labels) across both dynamic DB plans and launch-phase Pro/Team preview cards (`preview_pro_feature_rows`, `preview_team_feature_rows`).
    - **Hero Showcase, Anti-Bot Copy & Mobile Volume Visibility (`inventory/templates/saas/landing.html`, `locale/es/LC_MESSAGES/django.po`)**: Simplifies `#heroPhoneMockup` to show only **Before → After AI** (removing `#tabMockupInventory` / `#mockupPanelInventory`), embeds concise anti-bot / anti-blocking copy into the Hero `<h1>`, trust line, and Step 3 cues without adding text volume, and hides `#volumeGrowthSection` on mobile viewports (`hidden md:block`).
    - **Multi-Page Mobile Overflow Sweep (`390×844`, `360×800`, `320×711`)**: Audits and remediates horizontal overflow across public SaaS/auth pages (`/`, `/register/`, `/login/`, `/verify-email/pending/`, `/password-reset/`, `/privacy/`, `/terms/`) and core authenticated workspace pages (`/dashboard/`, `/intake/`, `/products/<pk>/`, `/pallets/`, `/account/`, `/platform-admin/`, `/platform-admin/plans/`) in both EN and ES.
    - **Decision:** Spec authored per [`docs/prds/PRD-saas-landing-updates.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/saas_landing_page_updates/docs/prds/PRD-saas-landing-updates.md).

72. **Simplified AI Listings UX & Subtle Visual Fuel Gauge (`simplify-ai-credits`, Phase 60P):**
    - **Derived Display Layer & Data Migration (`entitlements_service.py`, Migration `0040`, `views_saas.py`)**: Adds `compute_ai_listing_metrics()` translating `monthly_ai_credits` / `ai_credits_balance` into `estimated_monthly_ai_listings`, `estimated_remaining_ai_listings`, `ai_capacity_percent`, and `ai_capacity_level` (`healthy`, `low`, `exhausted`, `unlimited`) over the unchanged `1/1/1/3` backend ledger and `/platform-admin/` controls; idempotently updates seeded `free-trial` descriptions via Migration `0040`.
    - **Landing, Signup & Calm Workspace Fuel Gauge (`landing.html`, `register.html`, `base.html`, `dashboard.html`, `intake.html`, `account.html`, `product_detail.html`, `entitlement_denied.html`)**: Removes the Credit Math strip and per-click intake/navbar credit tickers, displays `Up to ~N AI listings / month` (`Hasta ~N anuncios con IA / mes`) on marketing/signup, adds `#dashboardAiGauge` (`%` bar) and `#accountAiCapacityCard` (`%`, `~listings`, reset date, Fair Use note), surfaces `#navAiCapacityAlert` only at `<= 20%` (`low`/`exhausted`), labels `Web Research` with `Deep AI`, and clarifies unlimited manual editing on exhaustion.
    - **Decision:** Refined via [`docs/ideas/simplify-ai-credits.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/saas_landing_page_updates/docs/ideas/simplify-ai-credits.md) and specified per [`docs/prds/PRD-simplify-ai-credits.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/saas_landing_page_updates/docs/prds/PRD-simplify-ai-credits.md).

73. **Uniform Landing Plan Cards (`uniform-plan-cards`, Phase 60P Refinement):**
    - **Unified 13-Row Card Layout (`inventory/views_saas.py`, `landing.html`, `_plan_feature_list.html`)**: Removes the DB-only `<dl>` limit table, aligns price (`min-h-[40px]`) and desktop description (`md:min-h-[60px]`) slots across all cards, folds active products and monthly AI listings into 2 bold top capacity bullets (qualitative scale on Coming Soon Pro/Team previews), orders enabled (`✓`) features by tier (`Starter → Pro → Team`, showing `(up to N seats)` when `max_seats > 1`), and groups all unavailable (`✕`) features below a dashed divider (`starts_unavailable_group`).
    - **Decision:** Refined via [`docs/ideas/uniform-plan-cards.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/saas_landing_page_updates/docs/ideas/uniform-plan-cards.md).

74. **SaaS Google Analytics (GA4) Admin Controls & Landing Tracking (`saas-google-analytics`, Phase 60Q):**
    - **DB Singleton + `.env` Fallback (`PlatformAnalyticsSettings`, Migration `0041`, `marketing_service.py`, `/platform-admin/`)**: Extends `PlatformAnalyticsSettings` with `ga4_enabled_override` and `ga4_measurement_id` (`^G-[A-Z0-9]{6,20}$`), editable live via `/platform-admin/marketing/google-analytics/` (`#ga4ConfigSection`, `#platformGa4StatusBadge`) and Django Admin, falling back cleanly to `.env` (`GA4_ENABLED`, `GA4_MEASUREMENT_ID`) and suppressed with 0 DB queries when `IS_SAAS_MODE=False`.
    - **Multi-Page SaaS Funnel & Zero-PII Events (`_google_analytics.html`, `landing.html`, `register.html`, `verify_email_pending.html`)**: Renders async `gtag.js` across all 3 public SaaS funnel templates strictly when `IS_SAAS_MODE and GA4_ENABLED and GA4_MEASUREMENT_ID`, emitting automatic `page_view`, deduplicated zero-PII `view_item` / `generate_lead` landing interactions, and one-shot `sign_up` (`method: 'email'`) without affecting `storefront/` or `GTM-PGBXBVXJ`.
    - **Decision:** Spec approved per [`docs/prds/PRD-saas-google-analytics.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/saas_landing_page_updates/docs/prds/PRD-saas-google-analytics.md).

75. **Unified Plan Quota Bar (`unified-plan-quota-bar`, Phase 60R):**
    - **Derived Bottleneck Metrics (`inventory/services/entitlements_service.py`):** Adds `compute_plan_quota_metrics()` and merges `plan_quota_used_pct` (`max(products_used_pct, ai_used_pct)`), `plan_quota_products_used_pct`, `plan_quota_ai_used_pct`, `plan_quota_bottleneck` (`products | ai | both | None`), `plan_quota_level` (`normal < 67`, `notice 67–79`, `low 80–99`, `exhausted 100`, `unlimited`), and `show_intake_quota_bar` (`>= 67%`) into `get_entitlement_snapshot()` with zero DB migrations, keeping all internal product/AI credit enforcement and `/account/` detailed cards unchanged.
    - **Direction C Hybrid UI (`_plan_quota_bar.html`, `base.html`, `dashboard.html`, `intake.html`):** Removes `#navProductQuotaPill`, `#navAiCapacityAlert`, and `#mobileDrawerAiGauge` from `base.html`; replaces `#saasUsageStrip`/`#dashboardAiGauge` on `dashboard.html` with always-visible `#dashboardPlanQuotaBar` (`compact` variant linking to `/account/`); surfaces `#intakePlanQuotaBar` (`banner` variant) on `intake.html` strictly when `plan_quota_used_pct >= 67%`, displaying bottleneck-specific hints cleanly at `>= 80%` across `1440×900`, `390×844`, `360×800`, and `320×711` with zero `storefront/` changes.
    - **Decision:** Refined via [`docs/ideas/unified-plan-quota-bar.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/saas_landing_page_updates/docs/ideas/unified-plan-quota-bar.md) and specified per [`docs/prds/PRD-unified-plan-quota-bar.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/saas_landing_page_updates/docs/prds/PRD-unified-plan-quota-bar.md).

76. **Keyword-Only Stage 1 Policy Check (`keyword-stage1-policy-check`, Phase 60S):**
    - **Persistence, Inverted Intake & Canonical Keywords (`Product.ai_policy_keywords`, Migration `0042`, `compliance_service.py`, `ai_service.py`):** Stops running pre-vision `evaluate_stage1_local(raw_note=...)` before Gemini inspects photos on `/intake/`, extracts `3–8` sanitized canonical `product_keywords` (`<= 60` chars via `sanitize_policy_keywords()`) inside `IntakePreflightSchema` and `ProductListingSchema` using anti-colloquialism rules (e.g., `"masajeador de percusión"`, `"atornillador de impacto"`) while retaining explicit restricted-item traits, and executes Stage 1 deterministically against those keywords (`stage1_mode="keywords"`), falling back to raw prose (`prose_fallback` / `keywords_with_firewall_fallback`) only when AI keywords are absent or `prompt_firewall` detects an injection attempt.
    - **Hidden Intake Persistence & Superuser-Only UI (`forms.py`, `views.py`, `intake.html`, `product_detail.html`, `admin.py`):** Persists extracted keywords via hidden `#id_ai_policy_keywords` on `/intake/` and refreshes them via `generate_ai_view`, exposes read-only `#clauseGuardPolicyKeywords` in `product_detail.html` (and `#intakePolicyKeywordsDebug` on `/intake/`) strictly when `request.user.is_superuser=True`, and registers read-only `ai_policy_keywords` in `ProductAdmin` with zero `storefront/` edits.
    - **Decision:** Refined via [`docs/ideas/keyword-based-stage1-policy-check.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/saas_landing_page_updates/docs/ideas/keyword-based-stage1-policy-check.md) and specified per [`docs/prds/PRD-keyword-stage1-policy-check.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/saas_landing_page_updates/docs/prds/PRD-keyword-stage1-policy-check.md).

77. **Plan Feature Toggles & SaaS Landing Copy Alignment (`plan-toggles-and-landing-copy`, Phase 60T):**
    - **Business Plan Rename & Landing Copy Alignment (`landing.html`, `views_saas.py`, `entitlements_service.py`, Migration `0043`):** Renames `"Team Plan"` to `"Business Plan"` / `"Plan Negocios"` on the SaaS landing preview card (and seeded DB plan `code="shop-team"` to `"Business"` / `"Negocios"` when still unmodified, keeping slug `shop-team`), disables **Web Push Notifications** (`push_notifications`) on `PREVIEW_PRO_ENABLED_FLAGS`, and replaces all 9 `"1-tap"` / `"one tap"` / `"un toque"` landing strings with length-matched *"ready to copy and paste in your favorite marketplace"* copy in EN/ES.
    - **Togglable Stage 1 Policy Check & Product Audit Log (`initial_policy_check`, `product_audit_log`, Migration `0043`, `models.py`, `plan_service.py`, `ai_service.py`, `views.py`):** Registers `initial_policy_check` and `product_audit_log` in `CANONICAL_FEATURE_FLAGS` and `FEATURE_FLAG_META` (`free-trial=False`, `solo-pro=True`, `shop-team=True`, `unlimited=True`), excludes both from landing plan cards (`LANDING_EXCLUDED_FEATURE_FLAGS`) while exposing them in `/platform-admin/plans/`, org overrides, and `/account/`. When `initial_policy_check=False`, cleanly skips Stage 1 evaluation (`prompt_firewall` stays active) and hides intake/dashboard/detail Stage 1 UI (`#clauseGuardCard` hidden when `ai_policy_analyzer` is also off); when `product_audit_log=False`, keeps silent `ProductStatusLog` DB recording intact while skipping query prefetch and hiding `#status-history-disclosure` with zero `storefront/` changes.
    - **Decision:** Specified per [`docs/prds/PRD-plan-toggles-and-landing-copy.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/saas_landing_page_updates/docs/prds/PRD-plan-toggles-and-landing-copy.md).

78. **SaaS Google Tag Manager Replacement & Public Funnel Tracking (`saas-google-tag-manager`, Phase 60U):**
    - **DB Singleton + `.env` Fallback (`PlatformAnalyticsSettings`, Migration `0044`, `marketing_service.py`, `/platform-admin/`):** Replaces SaaS GA4 (`ga4_enabled_override`, `ga4_measurement_id`, `GA4_ENABLED`, `GA4_MEASUREMENT_ID`, `/platform-admin/marketing/google-analytics/`, `#ga4ConfigSection`, `#platformGa4StatusBadge`) with live SaaS GTM configuration (`gtm_enabled_override`, `gtm_container_id` matching `^GTM-[A-Z0-9]{4,20}$`, `.env` fallback `SAAS_GTM_ENABLED` / `SAAS_GTM_CONTAINER_ID`, `#gtmConfigSection`, `#platformGtmStatusBadge` at `POST /platform-admin/marketing/google-tag-manager/`) while keeping Meta Pixel intact and suppressing DB queries (`assertNumQueries(0)`) when `IS_SAAS_MODE=False`.
    - **6-Page Public SaaS GTM Embed & Zero-PII `dataLayer` Events (`_gtm_head.html`, `_gtm_body.html`, `landing.html`, `register.html`, `verify_email_pending.html`, `login.html`, `_legal_base.html`):** Replaces `saas/_google_analytics.html` and direct `gtag()` calls with standard `<head>` (`gtm.js`) + `<body>` (`ns.html` `<noscript>`) GTM embeds across all 6 public SaaS routes (`/`, `/register/`, `/verify-email/pending/`, `/login/`, `/privacy/`, `/terms/`), pushing deduplicated zero-PII `dataLayer` events (`view_item`, `generate_lead`, one-shot `sign_up`) with zero edits to `storefront/` and zero leakage into authenticated tenant workspaces or storefront `/login/`.
    - **Decision:** Specified per [`docs/prds/PRD-saas-google-tag-manager.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/saas_landing_page_updates/docs/prds/PRD-saas-google-tag-manager.md).

79. **Subscriber Feedback — Email Reply-To Shortcut (`subscriber-feedback`, Phase 60V):**
    - **SaaS-Only Capture Modal & Silent Context (`inventory/templates/inventory/base.html`, `inventory/views_feedback.py`):** Renders compact feedback triggers (`#nav-feedback-btn`, `#mobile-link-feedback`, `#footer-feedback-btn`) and a native `<dialog id="subscriberFeedbackModal">` strictly when `user.is_authenticated and IS_SAAS_MODE` (zero `storefront/` changes; `POST /api/feedback/` returns `404` when `IS_SAAS_MODE=False` and executes 0 extra DB queries on storefront or normal subscriber page loads). Authenticated Owners, Managers, and Assistants select 1 of 3 category chips (`bug`, `friction`, `idea`), enter a bounded message, and submit asynchronously without losing active page/form state, receiving an inline in-app confirmation banner only (zero auto-confirmation email to submitter).
    - **DB-First Persistence, `SAAS_SUPPORT_EMAIL` Reply-To Dispatch & Triage (`SubscriberFeedback`, Migration `0045`, `feedback_service.py`, `/platform-admin/feedback/`):** Saves `SubscriberFeedback` with server-resolved `organization`, `plan_code`, `user_role`, `submitter_email`, `submitter_phone`, `page_url`, `viewport`, `user_agent`, and `build_commit` *before* attempting best-effort Django `EmailMessage` dispatch solely to `SAAS_SUPPORT_EMAIL` (`soporte@rapidopack.es`) with `reply_to=[submitter_email]`, clickable `wa.me` link, and Organization Owner fallback contact for Assistant submissions (`email_sent=False` logged if SMTP fails), plus per-user burst rate limiting (`5 / 15 min`). Exposes `/platform-admin/feedback/` (`Open` / `Resolved` filters, internal `admin_notes`, 1-click toggle, bulk Owner contact lookup) and `SubscriberFeedbackAdmin` on `manager_admin_site`.
    - **Decision:** Refined via [`docs/ideas/subscriber-feedback.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/subscriber_feedback_feature/docs/ideas/subscriber-feedback.md) and specified per [`docs/prds/PRD-subscriber-feedback.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/subscriber_feedback_feature/docs/prds/PRD-subscriber-feedback.md).

80. **Stripe Subscriptions, Essential 14-Day Trial, Internal Plan Migration & Sandbox Billing Test Bench (`stripe-subscriptions-wave1`, Phase 61):**
    - **Plan Schema, Grandfathering & Trial Anti-Abuse (`inventory/models.py`, Migration `0048`, `plan_service.py`, `entitlements_service.py`):** Adds `Plan.trial_period_days`, `Plan.trial_ai_credits`, `Plan.stripe_coupon_id`, `Plan.promo_badge_en/es`, `SubscriptionStatus.PENDING_CHECKOUT`, `Subscription.trial_end` / `cancel_at_period_end` / `has_used_trial` / `last_paid_invoice_id`, `TrialRedemption` (permanent SHA-256 canonical normalized email hash ledger), and `StripeWebhookEvent` (idempotent event & sanitized payload summary log). Migration `0048_stripe_subscriptions_and_trials` (linearized after `0047_rename_essential_plan`) grandfathers `free-trial` (`is_default=False, is_public=False`, zero recharge) and seeds paid `basic` (`Essential` / `Esencial`, `€9.90/mo + 21% IVA`, `trial_period_days=14`, `trial_ai_credits=20`, `max_active_products=50`, `monthly_ai_credits=100`, `is_default=True, is_active=True, is_public=True`), keeping `solo-pro` (`€19.00`) and `shop-team` (`€49.00`) at `trial_period_days=0`.
    - **Checkout, 21% IVA, Discounts, Portal & Idempotent Webhooks (`stripe_service.py`, `views_billing.py`, `views_saas.py`):** Routes post-verification `PENDING_CHECKOUT` workspaces to `/billing/subscribe/` (`0` AI credits until Checkout completes), creates Stripe-hosted Checkout sessions (`mode="subscription"`, `payment_method_collection="always"`, fixed tax-exclusive 21% Spanish IVA `default_tax_rates`, `billing_address_collection="required"`, `tax_id_collection={"enabled": True}`, mutually exclusive `discounts` coupon vs. `allow_promotion_codes=True`), grants `trial_ai_credits` once on trial start (ignoring €0 trial invoices for full credit resets), unlocks/resets `monthly_ai_credits` strictly on paid `invoice.paid`, handles `past_due`/`canceled`/`trial_will_end` webhooks, and provides Stripe Customer Portal management on `/account/` and `_paywall_modal.html` with zero `storefront/` changes.
    - **Internal Plan Migration & Sandbox-Locked Billing Test Bench (`plan_service.py`, `views_platform_plans.py`, `views_platform_billing.py`):** Adds standalone `migrate_plan_workspaces()` (`POST /platform-admin/plans/<plan_id>/migrate/`) with active `billing_provider=STRIPE` drift protection, plus `/platform-admin/billing-lab/` displaying environment readiness (`SANDBOX` vs. `LIVE`), live Stripe Price/Coupon parity checks, paginated `StripeWebhookEvent` inspector, and `sk_test_`-locked scratch workspace Test Checkout/Portal/Reset controls.
    - **Decision:** Refined via [`docs/ideas/stripe-subscriptions-and-trials.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/stripe_subscription_trials_setup/docs/ideas/stripe-subscriptions-and-trials.md) and specified per [`docs/prds/PRD-stripe-subscriptions-wave1.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/stripe_subscription_trials_setup/docs/prds/PRD-stripe-subscriptions-wave1.md).

81. **SaaS Auth Cloudflare Turnstile Audit & Completion (`saas-auth-turnstile`, Phase 62):**
    - **Recovery Confirmation Hardening (`inventory/forms.py`, `inventory/views_saas.py`, `inventory/urls.py`, `password_reset_confirm.html`):** Extends fail-closed, action-bound Cloudflare Turnstile validation and per-IP burst throttling (`TurnstileSetPasswordForm`, `action="password_reset_confirm"`) to `/reset/<uidb64>/<token>/` via `CustomPasswordResetConfirmView`, completing coverage alongside `/login/`, `/admin/login/`, `/register/`, `/` `#registro`, `/password-reset/`, and `/verify-email/resend/`.
    - **Accessible Widget UX, Privacy Notice & Multi-Viewport Verification (`_turnstile_widget.html`, `privacy.html`, `tests/test_turnstile.py`):** Adds localized inline status/retry feedback on token expiration, network errors, and timeouts (`data-expired-callback`, `data-error-callback`, `data-timeout-callback`, `data-callback`), updates `saas/privacy.html` to cover account/password recovery, and verifies zero overflow across `1440×900`, `390×844`, `360×800`, and `320×711` with zero DB migrations or `storefront/` changes.
    - **Decision:** Mapped in [`docs/prds/CAPABILITY-MAP-saas-turnstile-and-early-trial.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/stripe_subscription_trials_setup/docs/prds/CAPABILITY-MAP-saas-turnstile-and-early-trial.md) and specified per [`docs/prds/PRD-saas-auth-turnstile.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/stripe_subscription_trials_setup/docs/prds/PRD-saas-auth-turnstile.md).

82. **Early Trial Conversion & First-Invoice Payment (`early-trial-conversion`, Phase 63):**
    - **Immediate Trial Termination & Idempotent Monthly Credit Unlock (`stripe_service.py`, `entitlements_service.py`):** Adds `end_trial_and_pay_now(organization)` to terminate an active Stripe `TRIALING` subscription anytime (`trial_end="now"`, `proration_behavior="none"`, `cancel_at_period_end=False`), finalize/pay the first recurring invoice, and share `_apply_paid_invoice_to_subscription()` with `_handle_invoice_paid` (`last_paid_invoice_id` guard) so `ai_credits_balance` resets cleanly to `plan.monthly_ai_credits` (`100` for Essential, zero trial rollover) once paid—redirecting (`303`) to `hosted_invoice_url` whenever 3DS/SCA or updated card action is required.
    - **Manager CTA, Semantic Confirmation Dialog, Billing Lab Trigger & Trial-Exhausted Guidance (`views_billing.py`, `views_platform_billing.py`, `urls.py`, `_end_trial_modal.html`, `account.html`, `billing_subscribe.html`, `billing_lab.html`, `_plan_quota_bar.html`, `entitlement_denied.html`):** Adds `@manager_required` `POST /billing/end-trial/`, generic-payment-copy confirmation `<dialog>`, urgent banner styling when `trial_credits_exhausted`, trialing quota guidance in EN/ES across OPPO A74 viewports, and Sandbox-only `#endSandboxTrialBtn` (`POST /platform-admin/billing-lab/end-trial/`) with zero DB migrations or `storefront/` edits.
    - **Decision:** Mapped in [`docs/prds/CAPABILITY-MAP-saas-turnstile-and-early-trial.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/stripe_subscription_trials_setup/docs/prds/CAPABILITY-MAP-saas-turnstile-and-early-trial.md) and specified per [`docs/prds/PRD-early-trial-conversion.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/stripe_subscription_trials_setup/docs/prds/PRD-early-trial-conversion.md).
