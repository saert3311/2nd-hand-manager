# Implementation Plan: Secondhand Inventory & Staging App

## Overview
A lightweight Django web application enabling a two-actor secondhand reselling workflow:
1. Field assistants snap photos and write quick raw notes from a mobile-friendly intake screen.
2. Managers use a central dashboard to inspect items, trigger Gemini Multimodal Vision AI to generate marketplace listing copy, download photos in a single `.zip` bundle, copy text to clipboard, and track sales status and Euro (`€`) prices.

All uploaded photos are postprocessed on the server with Pillow to auto-orient, compress, and store as `.webp` files.

---

## Architecture Decisions
- **Django App Structure:** Single focused app `inventory/` alongside project configuration `config/`.
- **Image Pipeline:** Dedicated `services/image_service.py` encapsulates Pillow operations. Images are transformed to WebP in-memory before saving to `media/products/%Y/%m/`.
- **AI Integration:** Dedicated `services/ai_service.py` using `google-genai` (Gemini Flash multimodal vision). Accepts image file pointers and raw notes, requests structured JSON response (`title`, `description`).
- **Archive Generation:** Standard library `zipfile` streams in-memory ZIP responses (`io.BytesIO`) directly to the browser for instant photo downloads.
- **Frontend Approach:** Django Templates styled with Tailwind CSS via CDN. Responsive mobile-first design for `/intake/` and desktop-optimized staging workflow for `/products/<pk>/`. Vanilla JavaScript for thumbnail previews and clipboard copy.
- **Permissions:** Built-in Django auth with two groups: `assistants` (intake & catalog view) and `managers` (AI trigger, pricing, status edits, downloads, admin).
- **Internationalization (i18n):** Django `LocaleMiddleware` with `Accept-Language` header detection, falling back to English (`en`). Manual language switcher via `set_language`. Windows-portable `.po` to `.mo` compilation using `polib`. Localized Gemini prompts matching UI language.
- **Cloud Asset Storage:** Oracle Cloud Infrastructure (OCI) Object Storage bucket replaces local disk storage via `django-storages[boto3]` using OCI's S3-compatible API endpoint with OCI Customer Secret Keys. Zero local disk footprint via in-memory WebP processing.

---

## Phases & Checkpoints

### Phase 1: Foundation & Domain Layer
- **Task 1:** Virtual Environment & Project Scaffolding
- **Task 2:** Domain Models (`Product`, `ProductImage`), Migrations & Admin
- **Task 3:** Pillow WebP Image Postprocessing Service & Unit Tests
- **Checkpoint 1 (Foundation):** Migrations apply cleanly, image service correctly validates and converts images to WebP, tests pass.

### Phase 2: Authentication & Assistant Intake (Vertical Slice 1)
- **Task 4:** Authentication & Role-Based Access Control
- **Task 5:** Mobile-First Product Intake Flow (Multi-upload, client preview, raw note saving)
- **Checkpoint 2 (Intake):** Assistant can log in, take/upload photos and notes, and images are saved on disk in WebP format.

### Phase 3: Manager Dashboard & Photo ZIP Bundle (Vertical Slice 2)
- **Task 6:** Manager Catalog Dashboard (Filters, search, product cards)
- **Task 7:** Product Detail Staging View & In-Memory ZIP Download
- **Checkpoint 3 (Catalog & Assets):** Manager can browse inventory, filter active/sold items, inspect staging page, and download the full `.webp` photo zip.

### Phase 4: Gemini Multimodal AI & Sales Tracking (Vertical Slice 3)
- **Task 8:** Gemini Multimodal Vision Service (`ai_service.py`)
- **Task 9:** AI Generation UI, One-Click Copy, and Sales Price / Sold Status Controls
- **Checkpoint 4 (Complete Flow):** Full end-to-end user journey works: intake -> dashboard -> AI generate -> copy copy -> download zip -> mark sold.

### Phase 5: Multi-Language (i18n) Support
- **Task 10:** Django i18n Configuration & Windows-Friendly PO/MO Compiler
- **Task 11:** UI Translation Coverage (Templates, Forms, Views, Navbar Switcher & Spanish PO/MO Catalog)
- **Task 12:** Localized Gemini AI Prompting & i18n Automated Tests
- **Checkpoint 5 (i18n Complete):** Bilingual UI verified with browser language detection, manual switcher, and localized AI outputs.

### Phase 6: Oracle Cloud Infrastructure Object Storage Integration
- **Task 13:** Dependency Installation & OCI Storage Backend Configuration (`django-storages[boto3]`)
- **Task 14:** In-Memory WebP Image Pipeline & Storage Decoupling (Zero local disk persistence)
- **Task 15:** Storage Integration Tests & Test Mocking
- **Checkpoint 6 (OCI Complete):** Product images upload to OCI bucket, local disk remains untouched, and all 51+ tests pass.

### Phase 7: Catalog Pagination & Multi-Field Search (Vertical Slice 4)
- **Task 16:** Multi-Field Search Query & Date Parser Logic (Title, description, raw notes, created/sold dates)
- **Task 17:** Dashboard Server-Side Pagination & Query-Preserving UI Navigation Bar (Max 20 items per page)
- **Task 18:** i18n Translation & Comprehensive Unit/Integration Test Suite
- **Checkpoint 7 (Pagination & Search Complete):** Dashboard cleanly paginates at 20 items per page, retains search and filter query parameters across pages, parses multiple date formats, supports Spanish/English, and all tests pass.

### Phase 8: User Management & Django Admin Role Gating (Vertical Slice 5)
- **Task 19:** Custom `ManagerAdminSite` restricting `/admin/` access strictly to managers (`is_manager(user)`) with HTTP 403 enforcement.
- **Task 20:** Enhanced `CustomUserAdmin` with role badges, cataloging productivity counts, custom filters, and automatic `is_staff` synchronization on save and bulk actions.
- **Task 21:** i18n Translations and Comprehensive Unit/Integration Test Suite for Admin User Management.
- **Checkpoint 8 (User Management Complete):** Only managers can access `/admin/`; assistants are strictly blocked with 403; managers can add, modify, deactivate, and remove assistants; productivity counts display; Spanish and English translations pass; all tests pass.

### Phase 9: Dynamic AI Model & Prompt Configuration (Vertical Slice 6)
- **Task 22:** `AIPromptConfiguration` Domain Model, Migrations & Initial Data Seed.
- **Task 23:** Django Admin Registration & Form Validation (`AIPromptConfigurationAdmin`).
- **Task 24:** AI Service Integration (`ai_service.py`) with Dynamic Lookup & Resilient Fallback.
- **Task 25:** i18n Translations and Comprehensive Test Suite for Dynamic AI Configuration.
- **Checkpoint 9 (Dynamic AI Complete):** Managers can tune model names (free-form), temperature, and prompt copywriting instructions in Django Admin; changes apply immediately to listing generation; deactivation automatically cascades; service falls back gracefully when DB records are absent; all tests pass.

### Phase 10: Marketplace Sites & External Listing Links Tracking (Vertical Slice 7)
- **Task 26:** Marketplace Platforms & Listing Links Domain Models, Migrations & Initial Seed (`MarketplaceSite`, `ProductListingLink`).
- **Task 27:** Django Admin Integration (`MarketplaceSiteAdmin` & `ProductListingLinkInline`).
- **Task 28:** Product Detail Page Listing Links Management (Form handling, template UI, external links, copy buttons).
- **Task 29:** i18n Translations & Comprehensive Test Suite for Marketplace Tracking (`tests/test_marketplace_sites.py`).
- **Checkpoint 10 (Marketplace Tracking Complete):** Managers can configure resale sites in admin, seed data populates default platforms (Wallapop, Vinted, Milanuncios, eBay), product detail page displays links with direct navigation and one-click copy, link creation/update/deletion works seamlessly with manager gating, translations pass, and all automated tests pass.

### Phase 11: Dashboard Marketplace Platform Filter (Vertical Slice 6)
- **Task 30:** Backend Filtering & Dynamic Platform Aggregation in `dashboard_view` (Filter by platform slug, annotate active published product count, scope status counters to selected platform).
- **Task 31:** Dashboard Template UI for Platform Selector & Multi-Filter Composition (Tailwind dropdown, auto-submit on change, state preservation across status tabs, search bar, and pagination).
- **Task 32:** i18n Translations & Comprehensive Automated Test Suite for Platform Filter (Update Spanish catalogs, unit & integration tests covering dynamic platform query, filtering, counter scoping, and multi-filter retention).
- **Checkpoint 11 (Platform Filter Complete):** Platform selector displays only platforms with active published products, filters catalog instantly on change, retains status/search/page query state, scopes status counters accurately, and passes all automated tests.

### Phase 12: Product Clarifications & Lifecycle States (Vertical Slice 8)
- **Task 33:** Domain Models & Migration for Lifecycle States & Clarifications (`ProductStatus` choices, `Product.status` field with legacy `is_sold` synchronization, `ProductClarification` model, Django admin registration).
- **Task 34:** Global Notification Context Processor, Top Nav Badge & Mobile Intake Banner (`notifications(request)` context processor, `pending_clarifications_count`, navbar `❓ Dudas (X)` attention badge, mobile `/intake/` alert banner).
- **Task 35:** Product Detail Staging Q&A UI & Clarification Interaction Flow (Lifecycle badge, Q&A card with category pills, manager question submission, assistant mobile reply form, auto-transition to `ready` upon resolution, AI regeneration callout, publishing gate warning).
- **Task 36:** Dashboard Status Filtering, Dynamic Status Counters & AI Prompt Integration (Dashboard filtering for `status=awaiting_info` and `status=blocked`, scoped status counters, Gemini multimodal vision prompt enrichment with resolved clarifications).
- **Task 37:** i18n Translations, Documentation & Regression Testing (Spanish translations in `locale/es/`, compilation, `CHANGELOG.md` update, full test suite execution, ruff linter verification).
- **Checkpoint 12 (Product Clarifications & Lifecycle States Complete):** Full lifecycle state machine active, managers can ask categorized questions, assistants receive badges and mobile alerts to answer, answered Q&A enriches Gemini descriptions, dashboard status filtering works, and all tests pass with 0 regressions.

### Phase 13: Cloudflare Turnstile Bot & Login Protection (Vertical Slice 9)
- **Task 38:** Configuration, Service & Context Processor (`config/settings.py`, `.env.example`, `inventory/services/turnstile_service.py`, `inventory/context_processors.py`, `tests/test_turnstile.py`).
- **Task 39:** Public Login Protection (`inventory/forms.py`, `inventory/views.py`, `inventory/templates/registration/login.html`, `tests/test_turnstile.py`).
- **Task 40:** Django Admin Login Protection (`inventory/forms.py`, `inventory/admin.py`, `inventory/templates/admin/login.html`, `tests/test_turnstile.py`).
- **Task 41:** i18n Translations, Documentation & Regression Testing (`locale/es/LC_MESSAGES/django.po`, `locale/es/LC_MESSAGES/django.mo`, `CHANGELOG.md`).
### Phase 14: SQLite Automated Cloud Backup & Disaster Recovery (Vertical Slice 10)
- **Task 42:** `DatabaseBackupLog` Domain Model & Migration (`inventory/models.py`, `inventory/migrations/`, `tests/test_backup.py`).
- **Task 43:** SQLite Hot-Backup, Compression & Cloud Upload Service (`inventory/services/backup_service.py`, `config/settings.py`, `.env.example`, `tests/test_backup.py`).
- **Task 44:** Django Management Command `backup_db` (`inventory/management/commands/backup_db.py`, `tests/test_backup.py`).
- **Task 45:** Django Admin Audit Log, Failure Alert Banner & On-Demand Backup Trigger (`inventory/admin.py`, `inventory/templates/admin/`, `tests/test_backup.py`).
- **Task 46:** i18n Translations, Documentation & Full Regression Suite (`locale/es/LC_MESSAGES/django.po`, `locale/es/LC_MESSAGES/django.mo`, `CHANGELOG.md`).
- **Checkpoint 14 (Automated SQLite Cloud Backup Complete):** Online hot backup creates uncorrupted snapshots during active writes, compressed `.sqlite3.gz` files upload to OCI Object Storage, retention prunes backups older than 30 days, managers can inspect audit logs and trigger backups in admin with failure banner alerting, and full test suite passes with 0 regressions.

### Phase 15: Smart Intake Pre-flight: On-Demand Item Identification, Advisory Guidance & Direct Pricing (Vertical Slice 11)
- **Task 47:** Optional Direct Sale Price on Intake Form (`inventory/forms.py`, `inventory/views.py`, `inventory/templates/inventory/intake.html`, `tests/test_views.py`).
- **Task 48:** AI Vision Pre-flight Service & Pydantic Schema (`inventory/services/ai_service.py`, `tests/test_ai_service.py`).
- **Task 49:** Asynchronous Pre-flight Endpoint (`inventory/views.py`, `inventory/urls.py`, `tests/test_views.py`).
- **Task 50:** Mobile Intake UI: On-Demand Identify Button, Loading State & Advisory Banner (`inventory/templates/inventory/intake.html`).
- **Task 51:** i18n Translations, Documentation & Full Regression Suite (`locale/es/LC_MESSAGES/django.po`, `locale/es/LC_MESSAGES/django.mo`, `CHANGELOG.md`).
- **Checkpoint 15 (Smart Intake Pre-flight & Direct Pricing Complete):** Assistants can trigger on-demand AI identification on `/intake/`, receive non-blocking advisory tips for missing details, apply suggested notes with smart append, enter optional sale prices in € that persist directly to the product, and pass all automated tests with 0 regressions.

### Phase 16: Intake Form Async Protection, Double-Submit Prevention & Client-Side Validation (Vertical Slice 12)
- **Task 52:** Accessible Client-Side File Validations (0 photos, >10 count, >10MB individual size) & Price Bounds without `alert()` (`inventory/templates/inventory/intake.html`, `tests/test_views.py`).
- **Task 53:** Form State Machine & Async Blocking (Disable submit button and dropzone during AI identification) (`inventory/templates/inventory/intake.html`, `tests/test_views.py`).
- **Task 54:** Double-Submit Prevention & Submit Loading State (`inventory/templates/inventory/intake.html`, `tests/test_views.py`).
- **Task 55:** i18n Spanish Translations, Unit/Integration Tests & Browser Verification (`locale/es/LC_MESSAGES/django.po`, `locale/es/LC_MESSAGES/django.mo`, `tests/test_intake.py`, `tests/test_views.py`, `CHANGELOG.md`).
- **Checkpoint 16 (Intake Form Async Protection & Client-Side Validation Complete):** Double-clicking submit button never triggers duplicate submissions; AI pre-flight locks submit and dropzone until finished; client validation alerts user of missing photos, >10 images, or >10MB files without browser `alert()`; error ring auto-clears on valid selection; full test suite and Playwright browser verification pass with 0 regressions.

### Phase 17: Responsive Mobile Navigation & Collapsible Hamburger Drawer (Vertical Slice 13)
- **Task 56:** Accessible Mobile Hamburger Button & Sticky Header Refactor (`inventory/templates/inventory/base.html`, `tests/test_views.py`).
  - Add Tailwind responsive breakpoint `md:` to separate desktop horizontal navbar from mobile header.
  - Implement 44×44px `#mobile-menu-button` with dynamic SVG switching between hamburger (☰) and close (✕) icons.
  - Render compact doubts attention badge pill `❓ (X)` directly in the mobile bar next to the button when `pending_clarifications_count > 0` (Decision 27).
- **Task 57:** Collapsible Mobile Menu Drawer & Keyboard/Touch Interaction (`inventory/templates/inventory/base.html`, `tests/test_views.py`).
  - Build vertical collapsible drawer `#mobile-menu` directly below sticky header (`bg-white border-b border-slate-200 shadow-lg`) (Decision 28).
  - Include user identity card, Intake link, Dashboard link, Doubts link, conditional Admin link (for managers), segmented bilingual language switcher (`🇬🇧 English` / `🇪🇸 Español`), and isolated Sign Out action.
  - Implement accessible vanilla JavaScript toggle handling `aria-expanded`, keyboard `Escape` dismissal, outside-click close, and auto-reset on viewport resize.
  - Maintain DOM presence of all legacy test invariants (`badge-pending-clarifications`, `set_language`, `name="language"`, `value="en"`, `value="es"`, `"Sign Out"`).
- **Task 58:** i18n Spanish Translations, Comprehensive Unit/Integration Test Suite & Browser Verification (`locale/es/LC_MESSAGES/django.po`, `locale/es/LC_MESSAGES/django.mo`, `tests/test_views.py`, `tests/test_i18n.py`, `CHANGELOG.md`).
  - Add new Spanish translation strings (`Open menu`, `Close menu`, `Mobile navigation`, `Signed in as`, `English`, `Spanish`).
  - Compile catalogs using `compile_locales`.
  - Add test assertions in `tests/test_views.py` and `tests/test_i18n.py` verifying mobile menu structure, ARIA attributes, and language forms.
  - Run real browser automation on iPhone 14 mobile viewport (390×844) validating toggle, link clicking, outside click, and `Escape` key.
- **Checkpoint 17 (Responsive Mobile Navigation Complete):** Mobile header is uncluttered and clean; hamburger button toggles accessible drawer with smooth SVG transitions; doubts notification pill alerts assistants on mobile; keyboard and click-outside close cleanly; desktop viewports retain the full horizontal bar; all 243+ tests and browser tests pass with 0 regressions.

### Phase 18: Intake Photo Preview Management, Deletion & FileList Synchronization (Vertical Slice 14)
- **Task 59:** Client-Side Photo State Management & Cumulative File Capture (`inventory/templates/inventory/intake.html`, `tests/test_views.py`).
  - Introduce in-memory array `selectedFiles: File[]` managing the active photo set on `/intake/`.
  - Implement cumulative photo capture: selecting or snapping photos appends valid images to `selectedFiles` up to the 10-image maximum rather than replacing the batch (Decision 31).
  - Implement `syncFileInput()` utilizing standard HTML5 `DataTransfer` to mutate `imageInput.files = dt.files` whenever photos are added or deleted.
  - Dynamically update counter text (`#photoCount`: `X / 10 selected`) and toggle "Identificar producto" button state.
- **Task 60:** Interactive Preview Thumbnail Card & Accessible Deletion (`inventory/templates/inventory/intake.html`, `tests/test_views.py`).
  - Render preview cards in `#previewGrid` with index badges (`#1`, `#2`, ...) and accessible delete buttons ("✕").
  - Meet WCAG 2.1 AA with minimum 44×44px interactive touch target, 28×28px visual rose button, and localized `aria-label="Remove photo #N"`.
  - Handle click events: stop propagation and prevent default (preventing file picker opening), splice file from `selectedFiles`, synchronize `imageInput.files` via `DataTransfer`, and re-index remaining preview cards.
  - Reset dropzone and hide previews when all photos are deleted (`selectedFiles.length === 0`).
  - Preserve active AI pre-flight identification advisory banner when deleting photos unless all photos are removed (Decision 32).
  - Enforce form state guarding: disable delete buttons (`pointer-events-none opacity-50 cursor-not-allowed`) during `'identifying'` and `'submitting'` states.
- **Task 61:** i18n Spanish Translations, Automated Tests & Real Browser Verification (`locale/es/LC_MESSAGES/django.po`, `locale/es/LC_MESSAGES/django.mo`, `tests/test_intake.py`, `tests/test_views.py`, `CHANGELOG.md`).
  - Add Spanish translation strings (`Remove photo` -> `Eliminar foto`) in `locale/es/LC_MESSAGES/django.po` and compile via `python manage.py compile_locales`.
  - Update and expand unit/integration tests in `tests/test_views.py` and `tests/test_intake.py`.
  - Create and execute a real Chrome browser automation test in scratch (`verify_intake_photo_management_browser.py`): testing photo addition, deletion of middle photo, badge re-indexing, form submission, and database verification.
  - Update `CHANGELOG.md` under `[Unreleased]`.
  - Verify all unit tests and Ruff linting pass with 0 regressions.
- **Checkpoint 18 (Intake Photo Preview Management Complete):** Single photo deletion works seamlessly without re-uploading the entire batch; file input stays synchronized via `DataTransfer`; cumulative capture allows adding photos one by one; delete buttons meet 44×44px touch target guidelines; all automated and browser tests pass cleanly.

---

## Risks and Mitigations
| Risk | Impact | Mitigation |
|---|---|---|
| Large mobile image uploads causing memory bloat | High | Enforce max 10 images / 10MB per file; process images sequentially in memory using Pillow. |
| Gemini API downtime or missing API key | Medium | Graceful error handling in `ai_service.py` with friendly user alerts; support manual editing fallback. |
| Mobile browser camera compatibility | Medium | Use standard HTML5 `<input type="file" accept="image/*" capture="environment" multiple>` for maximum compatibility. |
| EXIF orientation bugs on mobile uploads | Low | Use `PIL.ImageOps.exif_transpose` during WebP conversion to normalize orientation. |
| Missing GNU gettext tools on Windows | High | Provide Python-native `compile_locales` management command using `polib` to compile binary `.mo` files without external tools. |
| Tests failing due to missing OCI cloud credentials | High | Keep default storage configurable with in-memory / local fallback in test runner so CI/local tests remain fast and offline. |
| Unsafe search queries or parameter injection | Medium | Parameterize all text queries and date lookups using Django ORM `Q` filters; escape query strings in templates with `|urlencode`. |
| Loss of active filter/search when clicking pagination links | Medium | Pass active query string parameters (`status`, `q`) to template context and append to page URLs. |
| Assistant gaining access to Django admin via direct URL | High | Subclass `admin.AdminSite` with custom `has_permission` returning 403 if not `is_manager(request.user)`. |
| Dangling products if assistant user is hard deleted | Medium | `Product.created_by` uses `on_delete=models.SET_NULL`; provide safe deactivation (`is_active=False`) action to preserve historical attribution. |
| Non-technical managers breaking prompt schema or deleting variables | High | Isolate user copywriting instructions from immutable JSON schema envelope; enforce automatic fallback on any DB error. |
| Multiple active configurations created for the same language | Medium | Automatic demotion on `save()`: activating a configuration automatically sets any other configuration for that language to `is_active=False`. |
| Malformed or unsafe external URLs input for marketplace links | Medium | Validate all URLs with Django `URLValidator` requiring `http` or `https` schemes; render external links with `rel="noopener noreferrer"`. |
| N+1 queries when loading marketplace links for products | Low | Prefetch related links and sites (`prefetch_related("listing_links__site")`) on product detail view. |
| Duplicate links created for the same platform on a product | Low | Enforce database-level `UniqueConstraint(fields=['product', 'site'])` and handle `IntegrityError` in form validation. |
| Empty or invalid platform slug causing empty results or crashes | Low | Gracefully validate platform slug against database; use `.distinct()` on product querysets when filtering across joins. |
| Platforms without published products cluttering the dropdown | Low | Filter `available_platforms` to only include `MarketplaceSite` rows where `product_links__is_active=True` count > 0. |
| Cloudflare Turnstile API timeout or network failure | High | Implement fail-closed policy (Option A) with a strict 5.0s timeout to protect against bypass during attacks, with clear retry feedback. |
| Turnstile breaking local development or headless CI | High | Automatically bypass verification when `TURNSTILE_ENABLED=False` or keys omitted; support official Cloudflare test dummy keys. |
| Bot attacks bypassing public login and hitting admin login | High | Apply Turnstile protection uniformly to both `/login/` and `/admin/login/` (Option B). |
| Database corruption from backing up active SQLite file | High | Use SQLite native online backup API (`conn.backup()`) rather than filesystem copying, ensuring atomic consistency during active writes. |
| Unbounded cloud storage growth from daily snapshots | Medium | Enforce automated retention pruning after each backup, deleting snapshots older than 30 days. |
| Backup failure going unnoticed until disaster recovery | High | Record every attempt in `DatabaseBackupLog` and display a prominent warning banner in Django Administration when the last backup failed. |
| Backups failing in offline dev or CI environments | High | Support `--local-only` mode and mock S3 storage in tests so test suite runs 100% offline without credentials. |
| Mobile latency during intake AI identification | Medium | Slice image inputs to the first 3 photos max (Option A) and target ≤2.0s response time with `gemini-2.5-flash`. |
| AI identification failure blocking item intake | High | Enforce strictly non-blocking design: UI banner is advisory only, and form submit button remains functional at all times. |
| Double form submission creating duplicate product records | High | Latch `isSubmitting = true` synchronously and disable `#submitBtn` with loading spinner upon initial valid submit. |
| Race condition between AI pre-flight and form submission | High | Implement client-side `formState` machine: lock submit button and dropzone (`pointer-events-none`) while identify fetch is in flight. |
| Browser `alert()` halting execution and degrading mobile UX | Medium | Replace all `alert()` calls with accessible inline alert banner (`role="alert"`, `aria-live="polite"`). |
| Assistant uploading files >10MB wasting mobile bandwidth | Medium | Inspect `file.size` before upload starts; reject batch with explicit filename and MB size if limit exceeded. |
| Mobile navigation breaking existing test assertions on tokens | High | Preserve all existing element IDs, form inputs, language tokens, and clarification badge classes across desktop and mobile templates. |
| Inaccessible mobile drawer trapping keyboard focus or screen readers | High | Provide complete ARIA attributes (`aria-expanded`, `aria-controls`, `aria-label`), keyboard `Escape` handler returning focus, and 44×44px touch targets. |
| Viewport resize causing desynchronized drawer states | Low | Add `resize` event listener resetting mobile drawer to closed (`hidden`, `aria-expanded="false"`) when width reaches `md:` (≥768px). |
| HTML5 `DataTransfer` unsupported in archaic browsers | Low | Modern baseline browsers (Chrome, Firefox, Safari 14.5+, Edge) fully support `new DataTransfer()`; feature detect and fallback gracefully if missing. |
| Tapping delete button unintentionally triggering file picker | High | `#previewContainer` is positioned outside `#dropZone` in the DOM; delete button click handler calls `e.stopPropagation()` and `e.preventDefault()`. |
| Race condition from photo deletion during active AI pre-flight or form submit | High | Form state guarding disables all delete buttons (`pointer-events-none opacity-50 cursor-not-allowed`) during `'identifying'` and `'submitting'` states. |
| Service Worker served under `/static/` failing to control `/intake/` and `/dashboard/` | High | Serve `/sw.js` and `/manifest.json` from root routes in `inventory/urls.py` with `Service-Worker-Allowed: /` and `Cache-Control: no-cache` headers. |
| Service Worker caching dynamic HTML pages and breaking Django CSRF tokens | High | Implement a pure network pass-through `fetch` listener in `/sw.js` with zero HTML/CSRF caching (Decision 42). |
| Revoked or expired browser push endpoints accumulating or failing requests | Medium | Catch `WebPushException` in `push_service.py`; automatically delete `PushSubscription` records on HTTP `404`/`410 Gone` and swallow network timeouts (`timeout=5`) so user requests never fail. |
| iOS Safari hiding `PushManager` when opened in a regular browser tab | Medium | Feature-detect `'PushManager' in window` and iOS standalone mode; display a friendly non-blocking helper toast instructing iOS users to tap *"Share → Add to Home Screen"*. |

---

## Open Questions / Notes
- Approved: Date search auto-detected via unified search input (Option A).
- Approved: Pagination applies strictly to the catalog dashboard (`/dashboard/`).
- Approved: Prioritize user deactivation over hard deletion in admin.
- Approved: Explicit HTTP 403 Forbidden when assistant attempts to access `/admin/`.
- Approved: Free-form text input for Gemini model names with helpful admin suggestions.
- Approved: Option A for active configuration uniqueness (automatic deactivation of previous active config on save).
- Approved: Manager-only editing for listing links on product detail page; assistants have read-only visibility (Option A).
- Approved: Strict 1 link per platform per product via database `UniqueConstraint` (Option A).
- Approved: Deletion behavior: clearing link or clicking remove deletes the `ProductListingLink` record (Option A).
- Approved: Platform-filtered status counters scoping: status counters ("All", "Active", "Sold") dynamically update to reflect products on that specific platform (Option A).
- Approved: Dropdown option representation: platform name with item count (`Wallapop (12)`) (Option A).
- Approved: Platform filter submission: instant auto-submit (`onchange="this.form.submit()"`) (Option A).
- Approved: Turnstile failure mode: Fail-closed (Option A).
- Approved: Turnstile protection scope: Protect all login forms, including `/login/` and `/admin/login/` (Option B).
- Approved: Turnstile widget theme: Explicit light theme (`data-theme="light"`) (Option A).
- Approved: Backup retention window: 30 days daily retention (Option A).
- Approved: On-demand backup trigger in admin: Prominent top bar button with confirmation view (Option A).
- Approved: Failure notification: Django Admin warning banner + structured audit log (Option A).
- Approved: Suggested notes application: Append / smart fill preserving existing notes (Option A).
- Approved: Pre-flight photo sample size: First 3 photos for speed and minimal mobile payload (Option A).
- Approved: Action on oversized files (>10MB): Reject entire selection, reset input, and alert user which file was oversized (Option A).
- Approved: Dropzone error ring reset timing: Auto-clear on file selection as soon as at least one valid image is chosen (Option A).
- Approved: Urgent doubts badge on mobile bar: Direct mobile bar pill `❓ (X)` next to the sandwich button for immediate visibility (Option A).
- Approved: Mobile drawer style: Sticky dropdown accordion directly beneath the header (`bg-white border-b border-slate-200 shadow-lg`) with page content scrollable beneath (Option A).
- Approved: Multi-step camera capture: Cumulative append up to 10 photos (Option A).
- Approved: AI pre-flight advisory state on photo deletion: Retain advisory banner unless all photos are deleted (Option A).
- Approved: Intake title field: Hidden input auto-populated by identify button without cluttering assistant UI (Option A).
- Approved: Zero price handling: Treats `<= 0.00` or None as price pending (Option A).
- Approved: Fast-track transition: Items with pre-entered price promote straight from DRAFT to READY upon description creation (Option A).
- Approved: PWA & Push target users: Both Assistants (mobile intake & answering doubts) and Managers (staging & reviewing) (Option A).
- Approved: Push notification implementation scope: Full Web Push plumbing (`pywebpush`, VAPID keys, Service Worker `push`/`notificationclick` handlers, `PushSubscription` model, subscribe/unsubscribe/test endpoints, UI toggle) + helper service (Option A).
- Approved: Target push workflow events: Clarification Doubts Q&A (`PENDING` / `ANSWERED`) and New Intake / Lifecycle Bottlenecks (`DRAFT` / `PRICE_PENDING`), controlled via `.env` flag `PUSH_NOTIFICATIONS_LIVE_SIGNALS`.
- Approved: Service Worker caching strategy: Minimal pass-through Service Worker strictly for PWA installability and Push Notifications, no caching (Option B).
- Approved: Build Compilation Footer Format & Metadata Scope: UTC Timestamp + Git Commit SHA + Environment Badge (Option A).
- Approved: Intake AI Valuation & Reference Pricing: Reference Badges + Optional "Usar reventa" Button in intake and manager staging (Option A).

---

### Phase 15: Refined Product Lifecycle States, Dashboard Filtering & Intake AI Title Autofill
- [x] **Task 62:** Domain Layer & State Machine Expansion (`inventory/models.py`, migrations, signals)
- [x] **Task 63:** Intake AI Vision Model Upgrade (`gemini-flash-latest`) & Hidden Title Autofill (`ai_service.py`, `forms.py`, `intake.html`, `views.py`)
- [x] **Task 64:** Dashboard Filtering, Status Counts & Staging UI Badges (`views.py`, `dashboard.html`, `product_detail.html`)
- [x] **Task 65:** i18n Localization, Unit & Regression Tests, and Real-Browser Verification
- [x] **Checkpoint 19 (Lifecycle & Intake Complete):** Full lifecycle automation verified across all states (`DRAFT`, `PRICE_PENDING`, `READY`, `PUBLISHED`, `AWAITING_INFO`, `SOLD`, `BLOCKED`), intake identification uses `gemini-flash-latest` and populates `ai_title`, dashboard button filter works with live count, and all tests pass with 0 regressions.

---

### Phase 20: Installable PWA Support, VAPID Web Push Infrastructure & Live Signal Triggers (Vertical Slice 16)
- [x] **Task 66:** PWA Web App Manifest (`/manifest.json`), App Icons (`192x192`, `512x512`, `apple-touch-icon`), Meta Tags & Root Pass-Through Service Worker (`/sw.js`) (`inventory/views.py`, `inventory/urls.py`, `inventory/templates/inventory/sw.js`, `inventory/templates/inventory/base.html`, `inventory/static/inventory/icons/`).
- [x] **Task 67:** `PushSubscription` Model, VAPID Settings, `generate_vapid_keys` Command, Django Admin Action & `push_service.py` Dispatcher (`requirements.txt`, `config/settings.py`, `.env.example`, `inventory/models.py`, `inventory/migrations/0013_pushsubscription.py`, `inventory/admin.py`, `inventory/services/push_service.py`, `inventory/management/commands/generate_vapid_keys.py`).
- [x] **Task 68:** Push Subscription JSON API Endpoints (`/api/push/subscribe/`, `/api/push/unsubscribe/`, `/api/push/test/`), Navbar/Drawer Notification Toggle UI & `.env`-Guarded Live Workflow Signals (`inventory/views.py`, `inventory/urls.py`, `inventory/context_processors.py`, `inventory/models.py`, `inventory/templates/inventory/base.html`).
- [x] **Task 69:** Bilingual Localization (`es`/`en`), Comprehensive Unit & Integration Test Suite (`tests/test_pwa_push.py`) & Real Chrome Browser Verification (`locale/es/LC_MESSAGES/django.po`, `locale/es/LC_MESSAGES/django.mo`, `tests/test_pwa_push.py`, `CHANGELOG.md`).
- [x] **Checkpoint 20 (PWA Support & Web Push Notifications Complete):** `/manifest.json` and root `/sw.js` register cleanly with scope `/`; PWA icons and meta tags render across pages; `PushSubscription` model and VAPID key generator work; subscribe/unsubscribe/test endpoints and navbar/drawer UI toggles function properly; `push_service.py` dispatches encrypted Web Push payloads and prunes `404`/`410` subscriptions; `PUSH_NOTIFICATIONS_LIVE_SIGNALS` controls automatic signal alerts for Clarification Doubts and Draft/Price Pending bottlenecks; all unit and browser tests pass with 0 regressions.

---

### Phase 21: Dashboard Status Toolbar Modernization & Apilación Prevention (Vertical Slice 17)
- [x] **Task 70:** Decouple Dashboard Status Navigation & Filter Toolbar into a Single-Line Horizontal Scroll Rail (`inventory/templates/inventory/dashboard.html`, `tests/test_dashboard_responsive.py`).
- [x] **Checkpoint 21 (Anti-Apilación Toolbar Complete):** All 7 status tabs sit inside an accessible `<nav role="tablist">` with horizontal scrolling and hidden scrollbars; tabs never wrap or apilar on mobile/tablet viewports; touch targets satisfy WCAG ($\ge 36\text{px}$); Playwright multi-viewport automated test verifies vertical offset alignment across 390px, 768px, 1024px, and 1440px with screenshots captured.

---

### Phase 22: Responsive Mobile Typography & Form Readability Adaptation (Vertical Slice 18)
- [x] **Task 71:** Standardize Mobile Typography Scale, Eliminate Microscopic Fonts, and Safeguard Against iOS Safari Input Auto-Zoom (`inventory/templates/inventory/base.html`, `inventory/templates/inventory/dashboard.html`, `inventory/templates/inventory/intake.html`, `inventory/templates/inventory/product_detail.html`, `inventory/templates/registration/login.html`, `inventory/forms.py`, `tests/test_dashboard_responsive.py`).
- [x] **Checkpoint 22 (Mobile Typography Complete):** Sub-12px arbitrary classes (`text-[10px]`, `text-[11px]`) eliminated; inputs, selects, and textareas enforce $\ge 16\text{px}$ on mobile (`text-base sm:text-sm` and CSS override); `maximum-scale=1.0, user-scalable=no` removed for WCAG 2.1 AA zoom compliance; `<meta name="text-scale" content="scale">` added; Playwright test asserts computed input font size $\ge 16\text{px}$ on $390 \times 844$ with full visual screenshots.

---

### Phase 23: Product State Change History & Audit Trail (Vertical Slice 19)
- [x] **Task 72:** Domain Model `ProductStatusLog`, Helper Functions & Database Migration (`inventory/models.py`, `inventory/migrations/0014_productstatuslog.py`).
- [x] **Task 73:** Request User Context Capture Middleware & Automated Lifecycle Transition Logging (`inventory/middleware.py`, `config/settings.py`, `inventory/models.py`).
- [x] **Task 74:** Django Administration Read-Only Audit Changelist & Product Status Log Inline (`inventory/admin.py`).
- [x] **Task 75:** Staging Product Detail UI Lifecycle Audit Trail Timeline Card (`inventory/views.py`, `inventory/templates/inventory/product_detail.html`).
- [x] **Task 76:** Bilingual Localization (`es`/`en`), Comprehensive Test Suite (`tests/test_status_history.py`) & Regression Check (`locale/es/LC_MESSAGES/django.po`, `locale/es/LC_MESSAGES/django.mo`, `CHANGELOG.md`).
- [x] **Checkpoint 23 (Product State Change History Complete):** Every product state change is recorded with timestamps, user attribution, from/to statuses, and trigger notes; timeline card renders cleanly on `/products/<pk>/` across viewports; Django Admin provides a read-only audit log and inline; all 299+ tests pass with 0 regressions.

---

### Phase 24: Compilation & Docker Image Build Timestamp Display (Vertical Slice 20)
- [x] **Task 77:** Version & Build Metadata Resolution Service (`inventory/services/version_service.py`).
- [x] **Task 78:** Global Template Context Processor & Django Settings Registration (`inventory/context_processors.py`, `config/settings.py`).
- [x] **Task 79:** Dockerfile & CI/CD Workflow Metadata Injection (`Dockerfile`, `.github/workflows/ci.yml`).
- [x] **Task 80:** Footer UI Modernization & Responsive Layout in `base.html` (`inventory/templates/inventory/base.html`).
- [x] **Task 81:** Bilingual Localization, Comprehensive Unit Tests & Full Regression Check (`locale/es/LC_MESSAGES/django.po`, `locale/es/LC_MESSAGES/django.mo`, `tests/test_build_info.py`, `CHANGELOG.md`).
- [x] **Checkpoint 24 (Build Compilation Info Complete):** Build timestamp, commit SHA, and environment badge display properly in footer across all views and viewports; Docker builds automatically bake in build metadata; tests pass with 0 regressions.

---

### Phase 25: Intake AI Valuation & Reference Pricing (Vertical Slice 21)
- [x] **Task 82:** Domain Model Expansion & Database Migration (`inventory/models.py`, `inventory/migrations/0015_product_estimated_prices.py`, `inventory/admin.py`).
- [x] **Task 83:** AI Service Schema & Prompt Upgrade (`inventory/services/ai_service.py`, `inventory/views.py`).
- [x] **Task 84:** Intake Form & Mobile UI Valuation Integration (`inventory/forms.py`, `inventory/templates/inventory/intake.html`).
- [x] **Task 85:** Staging Product Detail View Reference Benchmarks (`inventory/templates/inventory/product_detail.html`).
- [x] **Task 86:** Bilingual Localization, Automated Unit & Integration Tests & Regression Verification (`locale/es/LC_MESSAGES/django.po`, `locale/es/LC_MESSAGES/django.mo`, `tests/test_ai_valuation.py`, `CHANGELOG.md`).
- [x] **Checkpoint 25 (Intake AI Valuation & Reference Pricing Complete):** Intake identification estimates new MSRP and used resale value; values persist in `Product` model; intake form displays reference badges with one-click "Usar reventa" button; staging product detail shows benchmark badges beside manager sale price with "Aplicar" action; all unit and regression tests pass with 0 regressions.

---

### Phase 26: Consolidated Intake Session Notifications & Debounced Alerts (Vertical Slice 22)
- [x] **Task 87:** Domain Model `IntakeBatchSession`, `Product.batch_session` Foreign Key, Migration `0016_intake_batch_session.py` & Django Admin Registration (`inventory/models.py`, `inventory/migrations/0016_intake_batch_session.py`, `inventory/admin.py`).
- [x] **Task 88:** Sourcing Session Service Engine & Configuration Settings (`config/settings.py`, `inventory/services/intake_batch_service.py`).
- [x] **Task 89:** Lifecycle Post-Save Signal Refactoring & Urgent Alert Preservation (`inventory/models.py`, `tests/test_pwa_push.py`).
- [x] **Task 90:** Management Command `process_intake_batches` for CLI & Automated Cron Execution (`inventory/management/commands/process_intake_batches.py`).
- [x] **Task 91:** Bilingual Translations, Comprehensive Automated Test Suite & Regression Verification (`locale/es/LC_MESSAGES/django.po`, `locale/es/LC_MESSAGES/django.mo`, `tests/test_intake_batch_notifications.py`, `CHANGELOG.md`).
- [x] **Checkpoint 26 (Consolidated Intake Session Notifications Complete):** Uploading multiple products consecutively records them under a single `IntakeBatchSession`; no immediate manager push alerts are dispatched for drafts; after the 15-minute sliding inactivity window passes, a single consolidated push alert (`📦 Lote completado: [X] nuevos productos`) is dispatched to `ROLE_MANAGER`; urgent clarification doubts and price pending alerts remain instant; CLI management command supports normal and dry-run execution; all unit and regression tests pass with 0 failures and 0 warnings.

---

### Phase 27: Sale Channel Tracking on Sold Products (Vertical Slice 23)
- [x] **Task 92:** Domain Model Expansion, Migrations & Admin Registration (`inventory/models.py`, `inventory/migrations/0017_product_sale_channel.py`, `inventory/admin.py`).
- [x] **Task 93:** Form Validation & Lifecycle Channel Logic (`inventory/forms.py`).
- [x] **Task 94:** Staging Product Detail UI Integration with Dynamic Selector & Quick-Picks (`inventory/views.py`, `inventory/templates/inventory/product_detail.html`).
- [x] **Task 95:** Dashboard Catalog Filtering & Product Card Channel Badges (`inventory/views.py`, `inventory/templates/inventory/dashboard.html`).
- [x] **Task 96:** Bilingual Localization, Comprehensive Automated Test Suite & Full Regression Check (`locale/es/LC_MESSAGES/django.po`, `locale/es/LC_MESSAGES/django.mo`, `tests/test_sale_channel.py`, `CHANGELOG.md`).
- [x] **Checkpoint 27 (Sale Channel Tracking Complete):** Marking a product as sold requires explicit channel attribution (in-store or marketplace); marketplace sales link to configured `MarketplaceSite` with `SET_NULL` cascade safety; product detail staging page provides progressive channel selector with 1-click published platform shortcuts; catalog dashboard displays channel badges and sub-filters sold items by channel; all automated tests pass with 0 failures and 0 linter errors.
---

### Phase 28: Product Soft-Delete, Archival & Erased Trash Category (Vertical Slice 24)
- [x] **Task 97:** Domain Model Fields (`is_deleted`, `deleted_at`, `deleted_by`), Methods (`soft_delete`, `restore`), Schema Migration (`0018_product_soft_delete.py`), and Admin Registration (`inventory/models.py`, `inventory/migrations/0018_product_soft_delete.py`, `inventory/admin.py`).
- [x] **Task 98:** Dedicated Action Views (`product_soft_delete_view`, `product_restore_view`) & URL Routing with Manager Role Protection (`inventory/views.py`, `inventory/urls.py`).
- [x] **Task 99:** Product Detail Staging UI Integration with Confirmation Modal, Trash Indicator Banner & Restore Action (`inventory/templates/inventory/product_detail.html`).
- [x] **Task 100:** Dashboard Catalog Filtering, Erased Tab Navigation Pill, Aggregate Count Isolation & Search Scoping (`inventory/views.py`, `inventory/templates/inventory/dashboard.html`).
- [x] **Task 101:** Bilingual Localization, Comprehensive Automated Test Suite & Full Regression Check (`locale/es/LC_MESSAGES/django.po`, `locale/es/LC_MESSAGES/django.mo`, `tests/test_product_soft_delete.py`, `CHANGELOG.md`).
- [x] **Checkpoint 28 (Product Soft-Delete Complete):** Managers can move items to trash via confirmation modal; erased items are isolated into `?status=erased` with dedicated count and excluded from active catalog tabs/counters; erased items can be inspected and restored back to their prior lifecycle status; all tests pass 100% and linter passes with 0 warnings.

---

### Phase 37: Corporate Business Landing Page (`/`), Revised Marketplace URLs (`/tienda/`) & Staff Router (`/panel/`) (Vertical Slice 33)
- [x] **Task 133:** Revised URL Routing (`/`, `/tienda/`, `/tienda/categoria/<slug>/`, `/tienda/producto/<slug>-<pk>/`, `/como-comprar/`, `/go/whatsapp/`, `/go/whatsapp/<pk>/`, `/go/link/<link_pk>/`, `/aviso-legal/`, `/privacidad/`, `/cookies/`, `/panel/`), 301 Canonical Slug Redirect, Spanish Query Param Aliases (`?estado=`, `?precio=`, `?orden=`), & Navigation Updates (`storefront/urls.py`, `storefront/views.py`, `inventory/urls.py`, `storefront/templates/storefront/base_public.html`, `storefront/templates/storefront/catalog.html`).
- [x] **Task 134:** Corporate Business Landing Page (`storefront/templates/storefront/home.html`), Local Stitch Hero/Brand Assets (`inventory/static/img/storefront/`), `home_view` with Top 4 *"Recién llegados"* & `Schema.org/LocalBusiness` JSON-LD (`storefront/views.py`, `storefront/templates/storefront/home.html`, `inventory/static/img/storefront/`).
- [x] **Task 135:** Standalone Shareable *"¿Cómo comprar?"* Page (`/como-comprar/` — `storefront/templates/storefront/how_to_buy.html`), Updated `/sitemap.xml` (including `/`, `/tienda/`, 12 categories, products, `/como-comprar/`, and legal pages) & `/robots.txt` (`storefront/views.py`, `storefront/templates/storefront/how_to_buy.html`, `storefront/templates/storefront/partials/_how_to_buy_modal.html`).
- [x] **Task 136:** Bilingual Localization (`es`/`en`), Updated Automated & Browser Test Suites (`tests/test_storefront.py`, `tests/test_auth.py`, `tests/test_browser_daily_workflow.py`), Linter & Full Regression Verification (`locale/es/LC_MESSAGES/django.po`, `locale/en/LC_MESSAGES/django.po`, `tests/test_storefront.py`, `tests/test_auth.py`, `tests/test_browser_daily_workflow.py`, `CHANGELOG.md`).
- [x] **Checkpoint 37 (Corporate Landing Page & Revised URLs Complete):** `/` renders the Stitch corporate business landing page with parcel carriers (`SEUR`, `GLS`, `InPost`, `Amazon Hub`, `Kanguro`, `DHL`, `Punto Pack`), 4 parcel services + 3-step workflow, brand identity, 4 newest available products, trust stats, Alfafar map/contact card, and `LocalBusiness` JSON-LD; `/tienda/` and `/tienda/categoria/<slug>/` serve the marketplace catalog; `/tienda/producto/<slug>-<pk>/` serves the product detail with 301 canonical slug redirect; `/como-comprar/` and `/aviso-legal/`, `/privacidad/`, `/cookies/` return HTTP 200; `/panel/` routes staff; all unit and browser tests pass with 0 regressions.

---

### Phase 29: Product Detail Clarifications Hub (Vertical Slice 25)
- [x] **Task 102:** Domain Model Expansion (`is_direct_note`), Signal Logic Refactoring, Schema Migration (`0019_clarification_direct_note.py`), and Admin Registration (`inventory/models.py`, `inventory/migrations/0019_clarification_direct_note.py`, `inventory/admin.py`).
- [x] **Task 103:** Service & Form Layer for Direct Clarifications & AI Copywriting Formatting (`inventory/forms.py`, `inventory/services/ai_service.py`).
- [x] **Task 104:** Dedicated Action View (`product_add_direct_clarification_view`) & URL Routing with Multi-Role Permissions (`inventory/views.py`, `inventory/urls.py`).
- [x] **Task 105:** Product Detail Clarifications Hub UI with Dual-Mode Tabs, Responsive Styling & Accessibility (`inventory/templates/inventory/product_detail.html`).
- [x] **Task 106:** Bilingual Localization, Comprehensive Automated Test Suite & Full Regression Check (`locale/es/LC_MESSAGES/django.po`, `locale/es/LC_MESSAGES/django.mo`, `tests/test_clarifications_hub.py`, `CHANGELOG.md`).
- [x] **Checkpoint 29 (Product Detail Clarifications Hub Complete):** Sourcing assistants and store managers can post direct clarification notes post-intake directly in the left column under intake notes; store managers can toggle between direct notes and Q&A doubts; direct notes save in resolved status without blocking the item in `AWAITING_INFO`; Gemini AI copywriting prompt incorporates both direct notes and resolved Q&A items; all tests pass 100% and linter passes with 0 warnings.

---

### Phase 30: Intake Mandatory Pre-flight Identification Gate (Vertical Slice 26)
- [x] **Task 107:** Frontend UI State Machine, Save Button Gating & Reset Logic (`inventory/templates/inventory/intake.html`).
- [x] **Task 108:** Bilingual Localization, Automated Test Suite & Full Regression Check (`locale/es/LC_MESSAGES/django.po`, `locale/es/LC_MESSAGES/django.mo`, `tests/test_intake_identification_gate.py`, `CHANGELOG.md`).
- [x] **Checkpoint 30 (Intake Mandatory Identification Gate Complete):** The Save button on `/intake/` is disabled on initial load and remains disabled when photos are chosen until AI identification is triggered; running identification (success or handled fallback) unlocks the Save button; removing all photos resets the gate and re-disables Save; form submission is strictly guarded against premature submit; all tests pass 100% and linter passes with 0 warnings.

---

### Phase 31: Photo Reordering in Intake and Detail Workspaces (Vertical Slice 27)
- [x] **Task 109:** Backend Image Reordering API Endpoint & Permission Security (`inventory/views.py`, `inventory/urls.py`, `tests/test_photo_reordering.py`).
- [x] **Task 110:** Intake Form Hybrid Photo Reordering (Buttons + Drag & Drop) (`inventory/templates/inventory/intake.html`).
- [x] **Task 111:** Product Detail Gallery Reordering UI & Live Cover Preview (`inventory/templates/inventory/product_detail.html`).
- [x] **Task 112:** Bilingual Localization, Automated Test Suite, E2E Verification & Changelog (`locale/es/LC_MESSAGES/django.po`, `locale/es/LC_MESSAGES/django.mo`, `tests/test_photo_reordering.py`, `CHANGELOG.md`).
- [x] **Checkpoint 31 (Photo Reordering Complete):** Photos can be reordered in `/intake/` before saving with automatic `DataTransfer` file synchronization and primary cover badge; managers can reorder saved photos on `/products/<pk>/` with instant database persistence and `#mainImage` update; all tests pass 100% and linter passes cleanly.

---

### Phase 32: Low-DPI Intake Photo Miniatures & Delete Controls Optimization (Vertical Slice 28)
- [x] **Task 113:** Intake Form High-Density Miniature Grid, Enhanced Delete Controls & Lightbox Modal (`inventory/templates/inventory/intake.html`).
- [x] **Task 114:** Bilingual Localization, Automated Test Suite, Simulation Verification & Changelog (`locale/es/LC_MESSAGES/django.po`, `locale/es/LC_MESSAGES/django.mo`, `tests/test_intake_low_dpi.py`, `CHANGELOG.md`).
- [x] **Checkpoint 32 (Low-DPI Intake Photo Miniatures & Delete Controls Complete):** Preview grid adapts responsively to a high-density 3-column layout (`grid-cols-3 sm:grid-cols-4 md:grid-cols-5`) on mobile devices; thumbnails render at compact ~90px–115px square preventing page scroll disruption; delete ('X') button is rendered with high-contrast styling and isolation ring eliminating subpixel blur on 1x DPI screens; tapping a miniature opens an accessible full-screen image inspection modal; all automated tests pass 100% and linter passes cleanly.

---

### Phase 33: Published Product Modifications & Platform Sync Tracking (Vertical Slice 29)
- [x] **Task 115:** Domain Model Expansion, Change-Detection Triggers, Schema Migration & Admin (`inventory/models.py`, `inventory/migrations/0020_product_platform_sync.py`, `inventory/admin.py`).
- [x] **Task 116:** Product Detail Photo Management: Upload Additional Photos & Individual Photo Deletion (`inventory/views.py`, `inventory/forms.py`, `inventory/urls.py`).
- [x] **Task 117:** 1-Click Platform Sync Clearance Action & Staging Workspace UI (`inventory/views.py`, `inventory/urls.py`, `inventory/templates/inventory/product_detail.html`).
- [x] **Task 118:** Dashboard Catalog Sub-Filtering & Product Card Sync Badges (`inventory/views.py`, `inventory/templates/inventory/dashboard.html`).
- [x] **Task 119:** Bilingual Localization, Comprehensive Automated Test Suite, Full Regression & Changelog (`locale/es/LC_MESSAGES/django.po`, `locale/es/LC_MESSAGES/django.mo`, `tests/test_published_platform_sync.py`, `CHANGELOG.md`).
- [x] **Checkpoint 33 (Published Product Modifications & Platform Sync Complete):** Published products remain in `PUBLISHED` status while automatically tracking `needs_platform_sync = True` upon price changes, copy edits, photo updates, or new clarifications; managers can upload new photos and delete photos directly in the detail workspace; workspace renders prominent out-of-sync banner with 1-click clearance button; dashboard sub-filters out-of-sync listings with live counter badges; 100% test pass rate and clean linter.

---

### Phase 34: Detail View Photo Upload Component System (Vertical Slice 30)
- [x] **Task 120:** Detail View Photo Upload Component UI, Dropzone & Dual Capture Controls (`inventory/templates/inventory/product_detail.html`).
- [x] **Task 121:** Client-Side WebP Compression Engine & Pre-Upload Thumbnail Queue (`inventory/templates/inventory/product_detail.html`).
- [x] **Task 122:** Bilingual Localization, Comprehensive Automated Test Suite, Verification & Changelog (`locale/es/LC_MESSAGES/django.po`, `locale/es/LC_MESSAGES/django.mo`, `tests/test_detail_photo_upload_component.py`, `CHANGELOG.md`).
- [x] **Checkpoint 34 (Detail View Photo Upload Component Complete):** The photo upload UI in `/products/<pk>/` achieves full parity with `/intake/`: dashed dropzone with drag-and-drop feedback, dual camera ('📸 Tomar foto') and gallery ('🖼️ Seleccionar de la galería') buttons, client-side Canvas downscaling to max 2560px WebP, pending thumbnail queue with individual deletion, capacity-aware counter (10 - N_existing), full bilingual localization, and 100% test suite pass rate.

---

### Phase 35: Out-of-Sync Product Web Push Notifications (Vertical Slice 31)
- [x] **Task 123:** Push Service Dispatcher & Notification Formatting (inventory/services/push_service.py).
- [x] **Task 124:** Domain Model Edge-Transition Detection & Signal Receiver Integration (inventory/models.py).
- [x] **Task 125:** Bilingual Localization, Comprehensive Automated Test Suite, Full Regression & Changelog (locale/es/LC_MESSAGES/django.po, locale/es/LC_MESSAGES/django.mo, 	ests/test_out_of_sync_notifications.py, CHANGELOG.md).
- [x] **Checkpoint 35 (Out-of-Sync Product Web Push Notifications Complete):** Store managers receive immediate, deep-linked Web Push notifications when published items become out of sync, edge-transition logic prevents duplicate notification spam, clearance suppressions work cleanly, 100% test suite passes, and linter is clean.

---

### Phase 36: Public Marketplace Storefront Transformation — Rápido Pack (`rapidopack.es`, Vertical Slice 32)
- [x] **Task 126:** Domain Models (`Category`, `StorefrontConfiguration`, `ProductCondition`), `Product` & `ProductListingLink` Marketplace Fields, `ProductQuerySet.public_visible()`, Data Seed Migration (`0021_marketplace_storefront.py`), SQLite WAL Mode & Django Admin Registration (`inventory/models.py`, `inventory/migrations/0021_marketplace_storefront.py`, `inventory/admin.py`, `config/settings.py`).
- [x] **Task 127:** Gemini AI Taxonomy Auto-Classification (`ProductListingSchema`, `IntakePreflightSchema`), Staging Form/View/Template Controls & `classify_products` Backfill Command (`inventory/services/ai_service.py`, `inventory/forms.py`, `inventory/views.py`, `inventory/templates/inventory/product_detail.html`, `inventory/templates/inventory/dashboard.html`, `inventory/management/commands/classify_products.py`).
- [x] **Task 128:** Dedicated `storefront` App Scaffolding, Context Processor, URL Routing (`/` Public Catalog vs `/staff/` Staff Redirect) & Stitch `base_public.html` Layout (`storefront/`, `config/settings.py`, `config/urls.py`, `inventory/urls.py`, `tests/test_auth.py`).
- [x] **Task 129:** Public Catalog Homepage (`/`), 12-Category Rail, Price & Condition Filter Bar, Sorting, Responsive 4-Col/2-Col Product Grid (`_product_card.html`), Alfafar Store Banner & *"Saber más"* Modal (`_how_to_buy_modal.html`) (`storefront/views.py`, `storefront/templates/storefront/catalog.html`, `storefront/templates/storefront/partials/`).
- [x] **Task 130:** Public Product Detail View (`/p/<slug>-<pk>/`), 60/40 Gallery & Lightbox, Verification Certificate Box, Decoupled `_purchase_box.html` (Phase 1 $\to$ Phase 2 Ready) & Outbound Click Tracking (`/go/whatsapp/<pk>/`, `/go/link/<link_pk>/`) (`storefront/views.py`, `storefront/urls.py`, `storefront/templates/storefront/product_detail.html`, `storefront/templates/storefront/partials/_purchase_box.html`).
- [x] **Task 131:** SEO & Legal Compliance: OpenGraph + WhatsApp Rich Previews, `Schema.org/Product` JSON-LD, `/sitemap.xml`, `/robots.txt` & RGPD/LSSI Legal Pages (`/legal/aviso-legal/`, `/legal/privacidad/`, `/legal/cookies/`) (`storefront/views.py`, `storefront/urls.py`, `storefront/templates/storefront/legal_page.html`).
- [x] **Task 132:** Bilingual Localization (`es`/`en`), Comprehensive Storefront & Security Firewall Test Suite (`tests/test_storefront.py`) & Full Regression Verification (`locale/es/LC_MESSAGES/django.po`, `locale/es/LC_MESSAGES/django.mo`, `tests/test_storefront.py`, `CHANGELOG.md`).
- [x] **Checkpoint 36 (Public Marketplace Storefront Complete):** `/` serves the Stitch-designed Rápido Pack marketplace homepage; `/p/<slug>-<pk>/` renders the 60/40 product detail view with OpenGraph and JSON-LD; `public_visible()` enforces 7-day `SOLD` social proof retention and strict internal data firewall (`raw_note` and `clarifications` never leaked); click tracking increments counters for WhatsApp and Wallapop/Vinted; Gemini auto-classifies categories and conditions; `classify_products` command works; all existing and new tests pass with 0 regressions.

---

### Phase 37: Corporate Business Landing Page (`/`) & URL Routing (Vertical Slice 33)
- [x] **Task 133:** Root URL Routing & View Delegation (`storefront/urls.py`, `storefront/views.py`, `config/urls.py`).
- [x] **Task 134:** Stitch Corporate Landing Page Template (`storefront/templates/storefront/home.html`).
- [x] **Task 135:** Standalone How-to-Buy Guide & Dedicated Category Routes (`/como-comprar/`, `/tienda/categoria/<slug>/`).
- [x] **Task 136:** Bilingual Localization, Automated & Browser Tests, Regression Verification (`locale/es/LC_MESSAGES/django.po`, `tests/test_storefront.py`, `tests/test_browser_daily_workflow.py`).
- [x] **Checkpoint 37 (Corporate Landing Page Complete):** `/` serves corporate landing page with multi-carrier parcel services and 4 newest arrivals; staff redirected to `/panel/`; direct category routes work; 100% tests pass.

---

### Phase 38: Comprehensive Project Texts & Bilingual Localization Audit & Fixes (Vertical Slice 34)
- [ ] **Task 137:** Audit & Harmonize Template Text & Python Code to English Source `msgid`s (`storefront/templates/`, `storefront/views.py`, `inventory/templates/`).
- [ ] **Task 138:** Complete Bilingual Translation Catalogs (`locale/es/LC_MESSAGES/django.po`, `locale/en/LC_MESSAGES/django.po`, and binary `.mo` compilation).
- [ ] **Task 139:** Automated Bilingual Test Suites (`tests/test_i18n.py`, `tests/test_storefront.py`) & Playwright Chrome Real-Browser Verification (`tests/test_browser_daily_workflow.py`).
- [ ] **Task 140:** Quality Gate, Bilingual Documentation, Changelog & User Merge Gate (`CHANGELOG.md`, `tasks/todo.md`).
- [ ] **Checkpoint 38 (Bilingual Localization & Project Texts Audit Complete):** All project texts are 100% localized, source strings follow standard English `msgid` convention, Spanish catalog is 100% complete with 0 empty translations, English catalog is present and compiled, Playwright and Django tests assert exact translations in both `es` and `en`, Ruff and system checks pass with zero warnings.


---

### Phase 39: Comprehensive UI/UX Design System, Usability & Accessibility (WCAG 2.1 AA) Audit & Remediation (Vertical Slice 35)
- [x] **Task 141:** Global App Shells, Skip Links, Landmarks, Typography (`rem` & `text-scale`), & Contrast Hardening (`inventory/base.html`, `storefront/base_public.html`, `registration/login.html`).
- [x] **Task 142:** Storefront Visual Contrast, Decorative Icon Hiding (`aria-hidden="true"`), Sticky Layout Offset & Touch Target Sizing (`storefront/templates/...`).
- [x] **Task 143:** Staff Dashboard & Intake Accessibility: Heading Hierarchy, Micro-Font Elimination, Keyboard Focus & Lightbox Focus Management (`inventory/dashboard.html`, `inventory/intake.html`).
- [x] **Task 144:** Product Detail Workspace UX & Accessibility: Eliminate Native `alert()`/`confirm()` with Accessible Confirmation Modal, Form Error Rendering, Explicit `<label for>` Associations & Keyboard Gallery Navigation (`inventory/product_detail.html`, `inventory/forms.py`).
- [x] **Task 145:** Bilingual Localization (`es`/`en`), Automated Accessibility & UI Test Suite (`tests/test_ui_accessibility.py`), Linter & Full Regression Gate.
- [x] **Checkpoint 39 (UI/UX & Accessibility Remediation Complete):** Zero WCAG AA contrast failures (`#25D366`, `#F59E0B`, `#FE932C`, `text-slate-400` remediated); zero sub-12px micro-fonts or fixed `px` font tokens; zero native `alert()`/`confirm()` dialogs; 100% explicit `<label>`/input associations, keyboard-accessible modals/galleries, skip links, and `aria-hidden="true"` decorative icons; 100% automated tests and Ruff checks pass.


---

## Phase 41: On-Demand Mobile Photo Crop & Rotate in Intake (`intake-photo-crop-rotate`)

### Technical Design
1. **Static Asset Vendoring**:
   - Store `cropper.min.js` and `cropper.min.css` (Cropper.js v1.6.2) in `inventory/static/inventory/vendor/` so the editor works offline/PWA-ready and in local Playwright test suites without external network requests.
2. **Thumbnail Edit Entry Point**:
   - In `renderPreviews()` (`inventory/templates/inventory/intake.html`), add a `.photo-edit-btn` (`✂️`) button inside the bottom floating control bar (`controlsBar`) of each 2-column thumbnail card, alongside the existing `img` click handler (`openLightbox(idx)`).
3. **Interactive Crop & Rotate Modal (`#imagePreviewModal`)**:
   - Load `cropper.min.css` in `{% block extra_head %}` and `cropper.min.js` in `{% block extra_scripts %}`.
   - Initialize `new Cropper(modalPreviewImg, { viewMode: 1, dragMode: 'move', autoCropArea: 1, responsive: true, restore: false, guides: true, center: true, highlight: false, cropBoxMovable: true, cropBoxResizable: true, toggleDragModeOnDblclick: false, checkOrientation: false })` whenever `openLightbox(idx)` opens a photo.
   - Add `#rotateLeftBtn` (`↺ 90°`), `#rotateRightBtn` (`↻ 90°`), and `#applyCropBtn` (`✓ Apply` / `✓ Aplicar`) in the modal footer while preserving `#modalPrevBtn`, `#modalNextBtn`, `#modalPhotoCounter`, and `#closeImageModalBtn` / `#closeImageModalBtnBottom`.
   - Clicking `#applyCropBtn` extracts `cropper.getCroppedCanvas({ maxWidth: 2560, maxHeight: 2560, imageSmoothingEnabled: true, imageSmoothingQuality: 'high' })`, encodes to `image/webp` (`0.82` quality), replaces `selectedFiles[currentLightboxIndex]`, calls `syncFileInput()` and `renderPreviews()`, and closes the modal.
   - Strictly destroy `activeCropper` and revoke temporary `ObjectURL`s on modal close or slide navigation to prevent memory leaks on Android.

---

## Phase 42: Marketplace Links Mobile Redesign: Active Listing Hub (`marketplace-links-mobile-redesign`)

### Technical Design
1. **View Context Optimization (`inventory/views.py`)**:
   - Provide cleanly partitioned context variables in `product_detail_view`:
     - `active_listing_links`: `product.listing_links.filter(site__is_active=True).select_related('site').order_by('site__order', 'site__name')`
     - `unlinked_sites`: `MarketplaceSite.objects.filter(is_active=True).exclude(id__in=[l.site_id for l in active_listing_links]).order_by('order', 'name')`
     - `extra_inactive_links`: `product.listing_links.exclude(site__is_active=True).select_related('site')`
2. **Active Listing Tiles UI (`inventory/templates/inventory/product_detail.html`)**:
   - For each active link in `active_listing_links`, render a compact white card (`p-3 rounded-xl border border-slate-200 shadow-xs`) with:
     - Platform Name + active pulse dot + click counter badge (`X clicks`).
     - 1-Tap Copy button (`min-h-[40px]`) with inline feedback ("¡Copiado! ✓").
     - Direct external link button (`↗ Ver`).
     - Manage/Edit button (`⚙️`) triggering `#editListingModal`.
   - Remove duplicate raw URL strings and duplicate pre-filled input boxes.
3. **Progressive Disclosure & Modals**:
   - When `unlinked_sites` has items, show a clean `[ ➕ Vincular Marketplace ]` button that opens `#addListingModal` (`role="dialog"`).
   - `#addListingModal`: Platform selector (dropdown or chips), URL input with clipboard paste button, and submit button.
   - `#editListingModal`: Allows updating the URL or removing the link via `inventory:manage_link`.
   - Accessible focus entry, focus trap, and Escape key dismissal.
4. **Mobile Ergonomics & Responsive Verification**:
   - All touch targets `>= 40px`.
   - Zero horizontal overflow (`scrollWidth <= clientWidth`) on OPPO A74 viewports (`360×800` and `320×711`).



---

## Phase 43: Ready to Publish Dashboard Filter & Automated Phase Transition Revision (`ready-to-publish-phase-and-filter`)

### Technical Design
1. **Domain Lifecycle State Machine & Save Hook Hardening (`inventory/models.py`)**:
   - `Product.compute_lifecycle_status()`:
     - 1. `SOLD` if `is_sold=True`.
     - 2. `BLOCKED` if `status == ProductStatus.BLOCKED`.
     - 3. `AWAITING_INFO` if `pk` exists and pending clarifications (`status=PENDING`, `is_direct_note=False`) exist.
     - 4. `PUBLISHED` if `pk` exists and active marketplace links (`listing_links__is_active=True`) exist.
     - 5. `DRAFT` if `ai_description` or `ai_title` is missing/blank.
     - 6. `PRICE_PENDING` if `ai_title` and `ai_description` exist, but `sale_price` is missing or `<= 0.00`.
     - 7. `READY` (`Ready to Publish` / `Listo para publicar`) if `ai_title`, `ai_description`, and `sale_price > 0.00` exist, with zero pending clarifications and zero active marketplace links.
   - `Product.save()`: Ensure existing products (`not is_adding`) never remain stuck in `AWAITING_INFO` when no pending doubts exist. Evaluate `compute_lifecycle_status()` for all non-sold, non-blocked records.
   - Re-evaluate product status on `ProductImage` post-save and post-delete signals.
2. **Clarification Resolution Views Alignment (`inventory/views.py`)**:
   - In `product_answer_clarification_view` and `product_delete_clarification_view`, eliminate the hardcoded `product.status = ProductStatus.READY; product.save(update_fields=["status"])` override.
   - Rely on `sync_product_on_clarification_save` / `sync_product_on_clarification_delete` signal synchronization, refresh `product`, and show a status-accurate flash message.
3. **Dashboard Filter Replacement (`inventory/views.py` & `inventory/templates/inventory/dashboard.html`)**:
   - In `dashboard_view`, alias legacy `?status=active` to `status_filter = "ready"`.
   - Calculate `ready_count` in aggregation for non-sold, non-deleted items with `status=ProductStatus.READY`.
   - In `dashboard.html`, replace the `Active` tab in `nav[role="tablist"]` with `✨ Ready to Publish` (`✨ Listo para publicar`, `?status=ready`, `#tab-ready`) showing `({{ ready_count }})`.
   - On product cards, display `✨ Ready to Publish` (`✨ Listo para publicar`) when `product.status == 'ready'`.
4. **Bilingual Localization & Comprehensive Tests (`locale/`, `tests/`)**:
   - Compile translation catalogs for `Ready to Publish` $\to$ `Listo para publicar`.
   - Unit tests in `tests/test_lifecycle.py` and view tests in `tests/test_dashboard.py` asserting filter behavior, counts, and aliases.
   - Playwright responsive tests in `tests/test_dashboard_responsive.py` verifying no horizontal tab wrapping (*apilación*) or overflow across `320×711`, `360×800`, `390×844`, `768×1024`, and `1440×900`.

---

## Phase 44: Granular Out-of-Sync Change Tracking (`platform-sync-change-tracking`)

### Technical Design
1. **Domain Layer & Schema (`inventory/models.py`, `inventory/migrations/`)**:
   - Add `PlatformSyncReason` enum (`TextChoices`: `PHOTOS`, `TITLE`, `DESCRIPTION`, `PRICE`, `OTHER`).
   - Add `Product.platform_sync_reasons = models.JSONField(default=list, blank=True)`.
   - Add `Product.add_platform_sync_reasons(*reasons, user=None, commit=True)` ensuring canonical ordering and duplicate-free accumulation.
   - Add `Product.platform_sync_reason_badges` property returning localized metadata (`code`, `icon`, `label`).
   - In `Product.save()`: Detect changed fields (`sale_price` -> `price`, `ai_title` -> `title`, `ai_description` -> `description`, `is_reserved` -> `other`) on published items and accumulate reasons into `platform_sync_reasons`.
   - In `Product.mark_platform_synced()`: Clear `platform_sync_reasons` to `[]`, set `needs_platform_sync = False`, and record the resolved reasons in `ProductStatusLog`.
2. **Signal & View Synchronization (`inventory/views.py`, `inventory/models.py`)**:
   - Image endpoints (`product_upload_images_view`, `product_delete_image_view`, `product_reorder_images_view`, `product_edit_image_view`, and `product_detail_view` batch upload): Call `product.add_platform_sync_reasons(PlatformSyncReason.PHOTOS, user=request.user)`.
   - Clarifications signal (`sync_product_on_clarification_save` for doubts & direct notes on published items): Call `product.add_platform_sync_reasons(PlatformSyncReason.OTHER, user=acting_user)`.
3. **Push Notification Enhancement (`inventory/services/push_service.py`)**:
   - In `send_out_of_sync_notification()`: Include human-readable updated categories in the push notification body text.
4. **User Interface & Mobile Ergonomics (`product_detail.html`, `dashboard.html`)**:
   - In `product_detail.html`: Inside `#platformSyncBanner`, render high-contrast category badges (`📷 Photos`, `🏷️ Title`, `📝 Description`, `💰 Price`, `📌 Other`) using wrapping flex layout.
   - In `dashboard.html`: Inside product cards, display compact category icons within the `⚠️ Update Platforms` badge, ensuring zero horizontal overflow on `320×711` & `360×800` (OPPO A74).
5. **Bilingual Localization & Comprehensive Test Suite (`locale/`, `tests/`)**:
   - Add Spanish and English translations in `locale/` and compile `.mo` catalogs.
   - Add test cases covering accumulation, field change triggers, photo edits, sync clearance, push notification copy, and responsive layouts.

---

## Phase 45: Trash Retention Policy & OCI Bucket Permanent Cleanup (`trash-retention-bucket-cleanup`)

### Technical Design
1. **Configuration & Domain Models (`config/settings.py`, `.env.example`, `inventory/models.py`)**:
   - Add `TRASH_RETENTION_DAYS = int(os.getenv("TRASH_RETENTION_DAYS", "30"))` in `config/settings.py` and document safe default in `.env.example`.
   - Update `ProductStatusLog`:
     - Update `product` FK to `on_delete=models.SET_NULL, null=True, blank=True`.
     - Add `product_id_snapshot = models.PositiveIntegerField(null=True, blank=True)` and `product_title_snapshot = models.CharField(max_length=255, blank=True, default="")`.
     - Update `__str__` to use snapshot values when `product_id` is null.
   - Attach `cleanup_product_image_file_on_delete` post-delete signal on `ProductImage` calling `default_storage.delete(instance.image.name)` to guarantee physical files are deleted whenever image rows are removed.
2. **Trash Domain Service (`inventory/services/trash_service.py`)**:
   - `purge_product_and_media(product, user=None) -> dict`:
     - Enforces `is_deleted=True` precondition (cannot purge active products).
     - Deletes all associated image files from `default_storage` (OCI Object Storage bucket).
     - Writes immutable tombstone log entry to `ProductStatusLog` with snapshotted ID, title, acting user, and deleted photos count.
     - Deletes the `Product` database record with clean cascade.
   - `purge_expired_trash(days=None, dry_run=False, user=None) -> dict`:
     - Queries `Product.objects.filter(is_deleted=True, deleted_at__lte=cutoff)`.
     - In dry-run mode, counts and inspects without modifying. In execution mode, invokes `purge_product_and_media`.
   - `empty_all_trash(user=None) -> dict`:
     - Purges all soft-deleted items currently in the trash.
   - `get_trash_metrics() -> dict`:
     - Returns dictionary containing `trash_count`, `expired_count`, `total_images`, and `retention_days`.
3. **Management Command (`inventory/management/commands/purge_expired_trash.py`)**:
   - Implements CLI command accepting `--days`, `--all`, `--dry-run`, and `--quiet` for operational use and automated cron execution.
4. **View Endpoints & Routing (`inventory/views.py`, `inventory/urls.py`)**:
   - `product_permanent_delete_view(request, pk)`: POST-only, manager-only endpoint permanently purging a soft-deleted item.
   - `dashboard_empty_trash_view(request)`: POST-only, manager-only endpoint purging expired or all trash items.
   - Pass trash metrics to `dashboard_view` when `status_filter == 'erased'`.
5. **UI & Mobile Ergonomics (`product_detail.html`, `dashboard.html`)**:
   - In `product_detail.html`: Inside `#erasedProductBanner`, add `#btnPermanentDelete` styled with destructive red button and wired to `#actionConfirmModal`.
   - In `dashboard.html`: Above the product grid in `?status=erased`, display a responsive management bar with storage metrics and buttons to empty expired or all trash.
   - Enforce zero horizontal overflow on OPPO A74 mobile viewports (`320×711` and `360×800`).
6. **Bilingual Localization & Comprehensive Tests (`locale/`, `tests/`)**:
   - Spanish translations in `locale/es/LC_MESSAGES/django.po` and compile to `.mo`.
   - Automated tests in `tests/test_trash_retention_and_cleanup.py` asserting storage mocks, cascade safety, audit tombstones, dry-run CLI, and responsive layouts.

---

## Phase 46: Pallet Tracking & Sticky Intake Attribution

### Overview
Introduce a `Pallet` domain model representing acquired liquidation pallets or lots, managed via a dedicated Manager-only interface (`/pallets/`), integrated seamlessly into the mobile-first intake flow (`/intake/`) via session-based sticky selection (eliminating repetitive typing for warehouse staff), and attributed on the staging product workspace (`/products/<pk>/`) and Django Admin.

### Technical Architecture
1. **Domain Layer & Schema (`inventory/models.py`, `inventory/migrations/`)**:
   - `Pallet` model:
     - `number`: `PositiveIntegerField(unique=True, db_index=True)`
     - `received_date`: `DateField(default=timezone.localdate, db_index=True)`
     - `purchase_price`: `DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)`
     - `estimated_value`: `DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)`
     - `notes`: `TextField(blank=True, default="")`
     - `created_by`: `ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)`
     - `created_at`, `updated_at`: timestamps
   - `Product.pallet`:
     - `ForeignKey("Pallet", null=True, blank=True, on_delete=models.SET_NULL, related_name="products")`
     - Non-destructive cascade: Deleting a pallet sets `product.pallet = None`.
2. **Forms & Session Sticky Logic (`inventory/forms.py`)**:
   - `PalletForm`:
     - ModelForm for `Pallet` (`number`, `received_date`, `purchase_price`, `estimated_value`, `notes`).
     - Includes validation for positive values.
   - `ProductIntakeForm`:
     - Add `pallet` `ModelChoiceField(queryset=Pallet.objects.order_by("-number"), required=False, empty_label=_("— No Pallet (Individual Item) —"))`.
     - Custom label formatting: `Pallet #<number> (<received_date>)` — strictly hides `purchase_price` and `estimated_value` from non-managers.
   - `ProductUpdateForm`:
     - Include `pallet` in fields for managers to reassign or unset pallets.
3. **Views & Routing (`inventory/views.py`, `inventory/urls.py`, `inventory/permissions.py`)**:
   - `pallets_view(request)`:
     - `@login_required`, `@manager_required`.
     - GET: List all pallets with annotated `product_count=Count("products", filter=Q(products__is_deleted=False))`, plus pre-filled form with `number = (Pallet.objects.aggregate(Max("number"))["number__max"] or 0) + 1` and `received_date = timezone.localdate()`.
     - POST: Validates and saves new `Pallet`, redirects with flash message.
   - `pallet_edit_view(request, pk)`:
     - `@login_required`, `@manager_required`.
     - GET/POST to update existing pallet details.
   - `pallet_delete_view(request, pk)`:
     - `@login_required`, `@manager_required`, `@require_POST`.
     - Deletes pallet, leaves products intact (`product.pallet = None`), redirects with flash message.
   - `product_intake_view(request)`:
     - Pre-selects pallet: reads `request.session.get("last_intake_pallet_id")`. If missing or invalid, defaults to latest `Pallet.objects.order_by("-number").first().pk` (if pallets exist). If explicitly `"none"`, leaves empty.
     - On successful form submit, updates `request.session["last_intake_pallet_id"] = product.pallet_id or "none"`.
4. **Templates & UI (`pallets.html`, `pallet_edit.html`, `intake.html`, `product_detail.html`, `base.html`)**:
   - `inventory/templates/inventory/pallets.html`:
     - Responsive manager view (cards on mobile, table on desktop) with auto-numbering creation form, reception date, item counts, financial details, edit/delete actions.
   - `inventory/templates/inventory/pallet_edit.html`:
     - Clean edit form for pallet attributes.
   - `inventory/templates/inventory/intake.html`:
     - Add Pallet selector above field notes. Mobile-optimized (`text-base sm:text-sm`).
   - `inventory/templates/inventory/product_detail.html`:
     - Display pallet badge in product header and info blocks; allow manager to edit via staging form.
   - `inventory/templates/inventory/base.html`:
     - Add `📦 Pallets` navigation link in top navbar, visible only to managers (`can_manage`).
5. **Localization & Automated Tests (`locale/`, `tests/`)**:
   - Spanish translations in `locale/es/LC_MESSAGES/django.po` compiled to `.mo`.
   - Comprehensive test suite in `tests/test_pallet_tracking.py`: model constraints, cascade safety, sticky intake session behavior, manager vs. assistant permission firewalls, and mobile viewport tests.


---

## Phase 47: Dashboard Pallet Filter & Visual Card Attribution (`dashboard-pallet-filter`)

### Technical Design
1. **Backend Query & Filter Handling (`inventory/views.py`)**:
   - Read `pallet_filter = request.GET.get("pallet", "").strip()` in `dashboard_view`.
   - Apply filter to `products` QuerySet:
     - `pallet_filter == "none"`: `products = products.filter(pallet__isnull=True)`
     - `pallet_filter.isdigit()`: `products = products.filter(pallet_id=int(pallet_filter))`
   - Apply filter to `counts_qs` so status tab counters (`Ready`, `Published`, `Draft`, `Sold`, etc.) dynamically reflect counts for the active pallet filter:
     - `if pallet_filter == "none": counts_qs = counts_qs.filter(pallet__isnull=True)`
     - `elif pallet_filter.isdigit(): counts_qs = counts_qs.filter(pallet_id=int(pallet_filter))`
   - Fetch pallet choices and unassigned metric for the dropdown:
     - `available_pallets = Pallet.objects.annotate(products_count=Count("products", filter=Q(products__is_deleted=False))).order_by("-number")`
     - `unassigned_products_count = Product.objects.filter(is_deleted=False, pallet__isnull=True).count()`
   - Add `pallet_filter`, `available_pallets`, and `unassigned_products_count` to template context.
2. **Dashboard UI & Filter Bar Integration (`inventory/templates/inventory/dashboard.html`)**:
   - In Secondary Filter Bar:
     - Add `palletFilterForm` beside `platformFilterForm` with `select[name="pallet"]` and `onchange="this.form.submit()"`.
     - Options:
       - `All Pallets` (`""`)
       - `— Standalone / No Pallet — (count)` (`"none"`)
       - `Pallet #X (YYYY-MM-DD) (count)` (`"<id>"`)
     - Forward active `status`, `q`, `platform`, `channel` via hidden inputs.
     - Update `platformFilterForm` and search form to forward active `pallet` via hidden input.
     - Update "Clear All Filters" button to reset `pallet_filter`.
     - Update status tabs to append `&pallet={{ pallet_filter }}` when active.
3. **Product Card Badge Attribution (`inventory/templates/inventory/dashboard.html`)**:
   - In the card image overlay badge container:
     - Render `📦 Pallet #{{ product.pallet.number }}` badge if `product.pallet` exists, styled with `text-indigo-900 bg-indigo-50 border border-indigo-200/90 shadow-xs`.
     - Standalone products display no extra badge.
4. **Bilingual Localization & Comprehensive Test Suite (`locale/`, `tests/`)**:
   - Add Spanish translations to `locale/es/LC_MESSAGES/django.po` and compile with `compile_locales`.
   - Extend `tests/test_pallet_tracking.py` covering pallet filtering (`all`, specific ID, `none`), filter composability, tab count scoping, card badge rendering, and financial confidentiality.
   - Verify zero horizontal overflow on low-DPI OPPO A74 mobile viewports (`360×800` & `320×711`).

---

## Phase 48: ClauseGuard — Cost-Optimized Multi-Platform Policy Compliance (`clauseguard-policy-compliance`)

### Overview
Implement a two-stage, cost-optimized policy compliance engine (**ClauseGuard**) that evaluates cataloged products against platform-specific Terms & Conditions (Wallapop, Vinted, eBay, Milanuncios, and Rápido Pack Storefront) without uploading full legal documents on every request. Combines hybrid URL/raw-text policy syncing on `MarketplaceSite` + atomic `PolicyClause` vectors stored in SQLite, a `<5ms` zero-token Stage 1 local filter on manual saves, and a Stage 2 multimodal evaluation & auto-sanitizing copywriter piggybacked onto `identify_intake_product` and `generate_product_listing` (plus an on-demand `/products/<pk>/verify-compliance/` endpoint for managers).

### Technical Design
1. **Domain Layer & Schema (`inventory/models.py`, `inventory/migrations/`, `inventory/admin.py`)**:
   - Add enums `PolicySeverity` (`CRITICAL`, `HIGH`, `MEDIUM`), `ComplianceVerdict` (`APPROVED`, `MANUAL_REVIEW`, `REJECTED`), and `ComplianceStage` (`STAGE_1_LEXICAL`, `STAGE_1_SAFE`, `STAGE_2_PIGGYBACK`, `STAGE_2_TARGETED`).
   - Extend `MarketplaceSite` with `policy_url`, `policy_raw_text`, `policy_content_hash`, and `policy_last_synced_at`.
   - Create `PolicyClause` model (`code`, `site` [nullable for global], `category`, `severity`, `title_es`, `title_en`, `description_es`, `description_en`, `hard_block_keywords`, `embedding_vector`, `is_active`, `updated_at`) with localized properties (`localized_title`, `localized_description`).
   - Extend `Product` with orthogonal advisory fields: `compliance_status`, `compliance_risk_score`, `compliance_stage`, `compliance_report` (`JSONField`), and `compliance_checked_at`.
   - In `Product.save()`: When text fields (`raw_note`, `ai_title`, `ai_description`) change on creation or manual edit (and not explicitly bypassed by a Stage 2 save), synchronously execute `evaluate_stage1_local(product)` (`<5ms`, 0 network calls) to keep advisory compliance state accurate.
   - Register `PolicyClauseAdmin` and update `MarketplaceSiteAdmin` and `ProductAdmin` in `inventory/admin.py`.
2. **Compliance Engine & Policy Sync Service (`inventory/services/compliance_service.py`, `inventory/management/commands/sync_marketplace_policies.py`)**:
   - `ensure_default_policy_clauses()`: Idempotently seeds 12 curated bilingual (`es`/`en`) policy clauses covering global and platform-specific rules (Wallapop, Vinted, eBay, Milanuncios, Rápido Pack) with deterministic `hard_block_keywords`.
   - `compute_embedding_vector(text)` & `cosine_similarity(vec_a, vec_b)`: Computes semantic embeddings via Gemini `text-embedding-004` / `gemini-embedding-001` when configured, with a deterministic normalized n-gram/lexical vector fallback when offline or in tests.
   - `evaluate_stage1_local(product_or_text, category_slug="", top_k=3)`:
     - Scans text against `hard_block_keywords` and ranks active `PolicyClause` records via cosine + lexical similarity.
     - Returns `verdict`, `risk_score`, `stage`, `top_clauses` (top 3 for Stage 2 prompt injection), `matched_clauses`, `platform_matrix`, and token-savings `telemetry` (`tokens_used: 0` vs `naive_baseline_tokens: 12000`).
   - `sync_site_policy(site, force=False)`: Fetches `site.policy_url` (with graceful fallback to `site.policy_raw_text` if blocked by anti-bot challenge or offline), computes SHA-256 hash, and uses `gemini-flash-latest` to extract ALL distinct, granular `PolicyClause` rows (no artificial rule cap) when content changes.
   - `sync_marketplace_policies` CLI command (`--site`, `--force`, `--dry-run`).
3. **Stage 2 Piggybacked AI & Targeted Verification (`inventory/services/ai_service.py`, `inventory/views.py`, `inventory/urls.py`)**:
   - **Intake Pre-flight (`identify_intake_product`)**: Inject top-3 Stage 1 clauses and extend `IntakePreflightSchema` with compact pass/fail fields (`compliance_passed`, `violated_clause_codes`, `compliance_flags`), resolving rule citations locally in `merge_stage2_compliance_result`.
   - **Listing Copywriting (`generate_product_listing`)**: Inject only the top 3 Stage 1 candidate clauses (~150 tokens) into the prompt so Gemini **auto-sanitizes** generated copy (avoiding prohibited therapeutic claims or brand keyword stuffing) and returns compact pass/fail fields (`compliance_passed`, `violated_clause_codes`, `sanitized_note`) inside `ProductListingSchema`. Persist full locally resolved report in `generate_ai_view`.
   - **On-Demand Manager Verification (`product_verify_compliance_view`, `POST /products/<pk>/verify-compliance/`)**: Runs Stage 1 + targeted `gemini-flash-latest` Stage 2 check (`TargetedComplianceCheckSchema` returning only `passed` + `violated_clause_codes`, zero explanation output tokens) without overwriting the manager's custom `ai_title` or `ai_description`.
4. **User Interface & OPPO A74 Mobile Ergonomics (`intake.html`, `dashboard.html`, `product_detail.html`)**:
   - `intake.html`: Render `#intakeComplianceAlert` inside `#aiIdentifyBanner` when pre-flight detects visual or note compliance risks.
   - `dashboard.html`: Add `?compliance=flagged` filter toggle in the Secondary Filter Bar (`flagged_compliance_count`) and compact advisory badge (`🛡️ Review · <score>`) on flagged product cards.
   - `product_detail.html`: Render `#clauseGuardCard` showing verdict badge, `0–100` Risk Score, Stage 1 vs Stage 2 resolution indicator, Token Savings telemetry (`Saved 98.8% tokens`), Per-Platform Compatibility Matrix (`Rápido Pack`, `Wallapop`, `Vinted`, `eBay`, `Milanuncios`), violated clause citations, sanitization notes, and the manager `🛡️ Verify Compliance` button.
5. **Bilingual Localization & Comprehensive Test Suite (`locale/`, `tests/test_clauseguard_compliance.py`)**:
   - Add Spanish/English translations in `locale/` and compile `.mo` catalogs.
   - Author unit, integration, permission, and responsive viewport tests in `tests/test_clauseguard_compliance.py`.

---

## Phase 49: ClauseGuard Stage 1 Local Compliance Optimization & Precision Overhaul (`clauseguard-stage1-optimization`)

### Overview
Eliminate Stage 1 false negatives (currently 9/15 missed on plural and synonym variations) and false positives (currently 15/17 benign second-hand items falsely flagged on compound phrases and negations), wire deterministic `Product.category` policy mapping into Stage 1, replace the noisy 96-dim hashed character-trigram ranking with stemmed token-overlap + category/keyword signals, and replace per-keyword regex compilation with a cached precompiled matcher (`297.8 ms` → `< 0.5 ms` at 3,600 keywords).

### Architecture Decisions
1. **Strong vs. Weak Keywords (`hard_block_keywords` vs `weak_keywords`) + `exception_phrases`**:
   - *Decision*: Add `weak_keywords` (`JSONField`) and `exception_phrases` (`JSONField`) to `PolicyClause`.
   - *Rationale*: Unambiguous terms (`arma de fuego`, `escopeta`, `falsificación`, `copia exacta`, `batería hinchada`) belong in `hard_block_keywords` and can immediately trigger `REJECTED` (92/100) on `CRITICAL` clauses. Ambiguous single words (`pistola`, `pirata`, `falso`, `tabaco`, `whisky`, `mascota`, `insulina`, `nicotina`, `llanta`, `nevera`, `ropa interior`, `bombona`) belong in `weak_keywords`: a single weak hit caps at `MANUAL_REVIEW` (never `REJECTED` 92/100) while promoting the clause into Stage 2 top-3 so AI resolves the context. `exception_phrases` (`pistola de silicona`, `pistola de masaje`, `pistola de agua`, `pistola de pintura`, `disfraz de pirata`, `barco pirata`, `falso techo`, `color tabaco`, `vaso de whisky`, `nevera para insulina`, `cama para mascota`, `transportin`, `llanta de bicicleta`, `funda para dni`, `pastillero`) mask benign spans before matching.
2. **Lightweight Spanish/English Plural Stemmer + 3-Token Negation Window**:
   - *Decision*: Normalize and stem tokens `>= 4` chars (strip trailing `-es` after consonants, `-ces` → `-z`, or trailing `-s` with an invariant-stem allowlist) on both haystacks and clause keywords, and suppress hits preceded within 1–3 tokens (within the same clause/sentence) by negation markers (`no`, `ni`, `sin`, `no es`, `no son`, `nunca`, `libre de`, `not`, `without`, `free`, `non`).
   - *Rationale*: Recovers 7/9 plural false negatives (`réplicas`, `medicamentos`, `baterías hinchadas`, `perfumes abiertos`, `vapers`, `cachorros`, `taladros`) and eliminates negation false positives (`"no es réplica ni falso"`, `"líquido sin nicotina"`) in `< 0.1 ms` with zero external NLP dependencies.
3. **Category-Aware Stage 1 Rules & `Product.save()` Category Change Hook**:
   - *Decision*: Wire `CATEGORY_CLAUSE_MAP` in `compliance_service.py` so `Product.category.slug` (`electrodomesticos`, `construccion-y-reformas`, `motor-y-accesorios`, `tecnologia-y-electronica`, `industria-y-agricultura`, etc.) directly flags category-restricted platforms (e.g., `VT-202` on Vinted) and boosts domain-relevant clauses into Stage 2 top-3. Track `_initial_category_id` in `Product.__init__()` and `Product.save()` so changing `category` triggers Stage 1 re-evaluation, while preserving `STAGE_2_TARGETED` clearance when neither text nor category introduces a violation.
   - *Rationale*: `evaluate_stage1_local` previously accepted `category_slug` as a dead parameter and `Product.save()` ignored `category_id` edits.
4. **Replace 96-Dim MD5 Trigram Hash with Stemmed Token Overlap + Precompiled Matcher Cache**:
   - *Decision*: Replace the 96-bucket MD5 character-trigram ranking in Stage 1 with stopword-filtered stemmed content-token overlap + category/keyword boost (`strong_hit * 3.0 + weak_hit * 1.5 + category_boost * 1.2 + token_overlap`), and cache pre-stemmed clause matchers in memory invalidated via `post_save`/`post_delete` on `PolicyClause` and `(count, max(updated_at))`.
   - *Rationale*: Eliminates 96-bucket hash collisions (`0.464` false similarity on `"Silla de oficina ergonómica"`) and avoids Python's 512-entry `re` cache thrashing at scale (`297.8 ms` → `< 0.5 ms`).
5. **Sync Keyword Guardrails & `audit_policy_keywords` Management Command**:
   - *Decision*: Filter out generic catalog stopwords and `< 4` char single tokens during `sync_site_policy`, and add `python manage.py audit_policy_keywords` to scan existing catalog products and report noisy clauses/keywords (`> 5%` match rate).
   - *Rationale*: Prevents Gemini policy sync from injecting overly broad single-word triggers into production.

### Dependency Graph
```
Task 179: PolicyClause Schema (weak_keywords, exception_phrases) + Curated Seed Vocabulary + Migration 0027
    │
    ├── Task 180: Stemmed, Negation-Aware, Precompiled Stage 1 Engine + Category Signal + Product.save() Hook
    │       │
    │       └── Task 182: Table-Driven 32-Case Accuracy & Latency Regression Suite + Bilingual Catalogs
    │
    └── Task 181: Policy Sync Keyword Guardrails + `audit_policy_keywords` CLI Command
```

### Risks and Mitigations
| Risk | Impact | Mitigation |
|------|--------|------------|
| Over-stemming short Spanish words (`gas` → `ga`, `gris` → `gri`, `tenis` → `teni`) causing false matches | Medium | Only stem tokens with `len >= 4` and maintain an explicit `_INVARIANT_STEMS` set (`gas`, `gris`, `pais`, `seis`, `tres`, `dos`, `mas`, `plus`, `tenis`, `chasis`, `crisis`, `dosis`, `tesis`, `gafas`, `alicates`). |
| Existing databases already ran migration `0026` and wouldn't pick up updated `DEFAULT_POLICY_CLAUSES_SEED` keywords | High | Add data migration `0027` (and update `ensure_default_policy_clauses(sync_defaults=True)`) to backfill `hard_block_keywords`, `weak_keywords`, and `exception_phrases` on the 12 default clauses. |
| Changing `category` on a product previously cleared via `STAGE_2_TARGETED` could unnecessarily wipe Stage 2 clearance | Medium | Record `stage2_cleared_text_hash` in `compliance_report`; if text hash is unchanged and the new category triggers no category rule violation, preserve `STAGE_2_TARGETED` clearance. |

---

## Phase 50: Product Detail Tabbed Workspace Redesign & Audit Log Deprioritization

### Architectural Decisions
1. **4-Tab Category Switcher (`#detailWorkspaceTablist`)**:
   - *Decision*: Replace the 7-card vertically stacked right/left column sprawl on `/products/<pk>/` with a single-row horizontal tablist (`role="tablist"`, `overflow-x-auto flex-nowrap whitespace-nowrap no-scrollbar`) containing 4 category tabs: `Listing & Pricing` (`tab-listing`), `Channels & Storefront` (`tab-channels`), `Notes & Doubts` (`tab-notes`), and `Policy & Compliance` (`tab-compliance`).
   - *Rationale*: Eliminates vertical scroll fatigue while keeping every category 1 click away, with live counter/status badges on each tab and zero *apilación* on `320×711` / `360×800` OPPO A74 viewports.
2. **Unified Staging Form Wrapper (`#productStagingForm`)**:
   - *Decision*: Wrap both Tab 1 (`Listing & Pricing`) and Tab 2 (`Channels & Storefront` — specifically the `Public Storefront & Taxonomy` controls) inside the single `<form method="post" id="productStagingForm">` with a shared Save footer bar (`#stagingFormSaveBar`).
   - *Rationale*: Switching between Tab 1 and Tab 2 never loses unsaved edits, and unlocked mobile access to `Public Storefront & Taxonomy` (`category`, `condition`, `is_public`, `is_featured`, `is_reserved`) works seamlessly with a single Save action or `Ctrl+S` / `Cmd+S`.
3. **Searchable Hidden Tab Panels (`hidden="until-found"` + `beforematch`)**:
   - *Decision*: Use `hidden="until-found"` on inactive `[role="tabpanel"]` elements with a child styling wrapper and a `beforematch` listener (`modern-web-guidance: tabs` & `search-hidden-content`).
   - *Rationale*: Allows native browser Find-in-Page (`Ctrl+F`) to match text inside inactive tabs and automatically switch to the matching tab while keeping all panels in the DOM for server-rendered tests.
4. **Extreme Deprioritization of Lifecycle State Log (`#status-history-section`)**:
   - *Decision*: Move `#status-history-section` out of the main 2-column grid to the bottom of the page as a quiet, collapsed-by-default native `<details id="status-history-disclosure">` footer drawer with a compact single-line-per-event timeline.
   - *Rationale*: State transition logs are archival telemetry rarely consulted during daily staging; collapsing them at the footer saves ~350px of vertical height while keeping them 1 click away.
5. **Progressive Disclosure for "Add More Photos" (`#detailAddPhotosDisclosure`)**:
   - *Decision*: Wrap `#detailPhotoUploadContainer` inside `<details id="detailAddPhotosDisclosure">` (collapsed by default when `product.images.exists` is `True`, auto-opened when `product.images.count == 0` or when files are selected/dragged).
   - *Rationale*: Cuts left-column height by ~45% on products that already have photos while preserving 1-tap camera/gallery upload ergonomics.

---

## Phase 51: Product Origins & Providers Co-Living with Pallets (`feat/product-origins-providers`)

### Overview
Extend the Phase 46 `Pallet` tracking architecture with a `Provider` hierarchy (`Provider → Pallet → Product` and direct `Provider → Product` for walk-in buyouts and loose wholesale lots), Manager-only per-item `acquisition_cost` for non-pallet items, a single sticky `<optgroup>` Origin picker on `/intake/`, a unified Pallets & Providers ROI Hub at `/pallets/`, composable `?provider=` filtering on `/dashboard/`, and strict financial privacy for Assistants and the Public Storefront.

### Architecture Decisions
1. **Cascading Hierarchy & Golden Sync Invariant (`inventory/models.py`)**:
   - *Decision*: Add `Provider` (`ProviderType`: `WHOLESALER`, `WALK_IN`, `OTHER`) and add nullable `provider = ForeignKey(Provider, on_delete=SET_NULL)` to both `Pallet` and `Product`, plus nullable `Product.acquisition_cost`.
   - *Rationale*: Querying all products from a provider works in a single `Product.objects.filter(provider=...)` lookup without complex `Q(provider=...) | Q(pallet__provider=...)` branching, while `Product.save()` and `Pallet.save()` guarantee `product.provider == product.pallet.provider` whenever `product.pallet` is assigned.
2. **Seeded Single Walk-In Provider (`Compra en Tienda / Particular`)**:
   - *Decision*: Pre-seed one `WALK_IN` provider via migration (`0028`/`0029`) rather than creating `Provider` rows per individual walk-in citizen.
   - *Rationale*: Keeps the mobile intake `<select>` compact and fast on `320×711` / `360×800` screens while storing individual seller details in product notes.
3. **Zero Double-Counting Provider ROI Aggregation (`inventory/services/origin_service.py` or `views.py`)**:
   - *Decision*: Provider Total Cost sums `Pallet.purchase_price` across the provider's pallets plus `Product.acquisition_cost` **only** where `pallet__isnull=True` and `is_deleted=False`.
   - *Rationale*: Prevents double-counting if a standalone item with an `acquisition_cost` is later moved onto a pallet with a bulk `purchase_price`.
4. **Unified Sticky Origin Picker with Full Legacy Compatibility (`inventory/forms.py`, `inventory/views.py`, `intake.html`)**:
   - *Decision*: Render `#id_origin` (`OriginChoiceField` with `<optgroup>` for Active Pallets `pallet:<id>` and Direct Providers `provider:<id>`) on `/intake/`, persisted via `request.session["last_intake_origin"]`, while keeping `pallet` legacy POST / `last_intake_pallet_id` support in `ProductIntakeForm` & `product_intake_view`.
   - *Rationale*: Gives assistants a 1-tap single dropdown for both pallets and direct origins without breaking existing unit tests or session expectations.
5. **Manager-Only Cost Firewall & Storefront Isolation**:
   - *Decision*: Keep `Product.acquisition_cost`, `Pallet.purchase_price`, `Pallet.estimated_value`, and `/pallets/` (`Provider` CRUD + ROI metrics) strictly gated behind `is_manager` (`@manager_required`), and strip `provider_id`, `pallet_id`, `acquisition_cost` from `storefront/views.py` `SAFE_PUBLIC_PRODUCT_FIELDS` / `_sanitize_public_product()`.
   - *Rationale*: Protects commercial margins and supplier identities from assistants and public shoppers.

---

## Phase 52: Unified Forgiving & Multi-Field Product Search (`feat/product-search-improvements`)

### Overview
Upgrade product search across both the internal Staging Dashboard (`/dashboard/`) and the Public Storefront (`/tienda/`) into a forgiving, multi-token, multi-field search engine using zero-dependency SQLite and Django ORM primitives. Eliminates Spanish accent mismatches (`camara` ↔ `cámara`), non-ASCII uppercase/lowercase mismatches (`CÁMARA` ↔ `cámara`, `NIÑO` ↔ `niño`), multi-word order failures (`"taladro bosch"`), and blind spots in searchable product attributes while scoping dashboard status tab counters to the active search query.

### Technical Design
1. **Scoped SQLite Deterministic Unicode Case & Accent Folding (`inventory/services/search_service.py`, `inventory/apps.py`)**:
   - Implement `fold_search_text(text: str) -> str` with an ASCII `.lower()` fast path and `unicodedata.normalize("NFKD", text.casefold())` with combining marks stripped.
   - Implement `sqlite_unaccent_like(pattern, value, escape=None) -> bool` with a C-speed substring fast path for standard `%term%` queries and an `@lru_cache` regex fallback for arbitrary wildcard/escape patterns.
   - Register 2-arg and 3-arg `unaccent_like` scalar functions on every SQLite connection via `connection_created` in `inventory/apps.py` (leaving SQLite's global `like` intact), and expose custom lookup `UnaccentIContains` (`__unaccent_icontains`) registered on `CharField` and `TextField` (falling back to standard `icontains` on non-SQLite backends).
2. **Multi-Token `AND` Engine, Smart Shorthands & Scope Firewall (`inventory/services/search_service.py`)**:
   - Extend `build_search_query(query_str: str, scope: str = "internal") -> Q` to tokenize multi-word input (preserving quoted phrases `"..."` verbatim while normalizing unquoted shorthands) and combine token conditions with `AND`.
   - Parse smart shorthands (both compact and spaced, including trailing `€`):
     - Exact Product ID / Reference: `#42`, `# 42`, `ref:42`, `Ref: 42`, `ref.#0042`, `ref #42` → `Q(pk=42)`.
     - Pallet shorthand (internal scope): `pale:5`, `palet:5`, `pallet:5`, `Pallet 5`, `Palé 5`, `pale#5`, `pallet#5` → `Q(pallet__number=5)`.
     - Price range shorthands: `<20`, `<20 €`, `<=20`, `> 50`, `>=50`, `15..50`, `15..50 €`, `15 - 50 €` → `Q(sale_price__...)`.
   - Expand field coverage by scope:
     - `scope="internal"`: `ai_title`, `raw_note`, `ai_description`, `category__name`, `category__name_en`, `provider__name`, `pallet__name`, `pallet__notes`, `sold_channel_notes`, `sold_marketplace__name`, `Exists(ProductClarification)` (`question` / `answer`), `Exists(ProductListingLink)` (`site__name` / `url`), integer `pk` / `pallet__number` match, and date patterns (`YYYY-MM-DD`, `DD/MM/YYYY`, `YYYY-MM`, `YYYY`).
     - `scope="public"`: Strictly `ai_title`, `ai_description`, `category__name`, `category__name_en`, and integer `pk` / `#Ref` match (zero leakage of internal notes, providers, pallets, costs, sale notes, or clarifications).
3. **Search-Scoped Dashboard Counters, Cross-Tab Recovery & Storefront Integration (`inventory/views.py`, `storefront/views.py`, `inventory/templates/inventory/dashboard.html`)**:
   - Apply `build_search_query(search_query, scope="internal")` to both `products` (`.distinct()`) and `counts_qs` in `dashboard_view`.
   - Compute `search_other_tabs` when the current status tab has 0 matches for `search_query` while other tabs contain matching items, and render clickable cross-tab recovery pills in the `dashboard.html` empty state.
   - Wire `build_search_query(search_query, scope="public")` into `storefront/views.py` (`catalog_view`).
4. **Bilingual Translations & Comprehensive Test Suite (`locale/`, `tests/test_product_search.py`, `tests/test_pagination_search.py`)**:
   - Localize new search hint/recovery strings in `locale/es/LC_MESSAGES/django.po` and `locale/en/LC_MESSAGES/django.po` and compile via `compile_locales`.
   - Author unit, integration, security firewall, and localization tests in `tests/test_product_search.py`.

---

## Test Suite Audit, Speed & Reliability Plan (`fix/test-suite-speed-and-quality`)

### Goals
1. **Sub-2m Full Suite Execution**: Use `MD5PasswordHasher` when `IS_TESTING` is True and migrate invariant fixtures in `TestCase` suites to `setUpTestData()` + `force_login()`.
2. **Zero `/media/` 404s & Clean Working Tree**: Serve `default_storage` under `MEDIA_URL` when `IS_TESTING` is True so Playwright browser tests verify real rendered images (`naturalWidth > 0`), and isolate test screenshots/temp files into `TemporaryDirectory()` unless `SAVE_TEST_SCREENSHOTS=1`.
3. **Deterministic, Portable Browser Suites**: Centralize Chrome -> Chromium fallback launch and non-essential font blocking in `tests/helpers.py`, share browser instances per `StaticLiveServerTestCase` class, replace `wait_for_timeout`/`networkidle` stalls with deterministic waits, and eliminate redundant browser suites & noisy `print()` logs.
4. **Semantic Regression Assertions**: Replace brittle JS source-code and multi-utility Tailwind class substring assertions with semantic DOM, ARIA, regex, and computed-style checks.

---

## Phase 53: Resilient Gemini Model Discovery, Effort Control & Self-Healing Routing (`fix/gemini-api-version-v1beta`)

### Overview
Prevent Gemini SDK/API version shifts, deprecated model names, and excessive thinking-token overhead across all 4 AI workflows (`identify_intake_product`, `generate_product_listing`, `verify_product_compliance_ai`, and `sync_site_policy`) while giving Store Managers live model discovery and effort control in Django Admin.

### Technical Design
1. **Domain Model & Migration (`inventory/models.py`, `inventory/migrations/0030_aipromptconfiguration_model_routing_and_thinking.py`)**:
   - Add `ThinkingLevel` (`MINIMAL = "minimal"`, `LOW = "low"`, `MEDIUM = "medium"`, `HIGH = "high"`).
   - Upgrade `AIPromptConfiguration.model_name` default to `"gemini-4-hydrogen"`.
   - Add `thinking_level` (`default=ThinkingLevel.LOW`), `intake_model_name`, `compliance_model_name`, and `policy_sync_model_name` (`blank=True, default=""`) to `AIPromptConfiguration`.
   - Data migration updates existing unmodified `"gemini-2.5-flash"` active configurations to `"gemini-4-hydrogen"`.
2. **Model Discovery, Effort Clamping & Self-Healing Fallback (`inventory/services/compliance_service.py`, `inventory/services/ai_service.py`, `inventory/services/policy_sync_service.py`)**:
   - `get_gemini_http_options()` pins `api_version="v1beta"`.
   - `resolve_thinking_config(model_name, thinking_level)` clamps `"minimal"` to `"LOW"` on models that do not support `MINIMAL` (`gemini-4-*`, `gemini-3.8-flash`, `gemini-2.5-*`, `gemini-flash-latest`), preventing `400 INVALID_ARGUMENT` errors while cutting `gemini-4-hydrogen` thinking tokens by >60%.
   - `fetch_available_gemini_models(force_refresh=False)` queries `client.models.list()`, filters for multimodal JSON-compatible models (excluding TTS, image-gen, audio, live, robotics, computer-use, deep-research, antigravity, gemma), caches in Django cache (`1h`), and falls back to `STATIC_FALLBACK_MODELS`.
   - `generate_content_with_fallback(...)` retries `404 NOT_FOUND` / `400 INVALID_ARGUMENT` errors across `[configured_model, "gemini-4-hydrogen", "gemini-3.8-flash", "gemini-flash-latest"]` without retrying `429`/`401`/`403` or network timeouts.
3. **Django Admin Live Selector & Refresh Action (`inventory/admin.py`)**:
   - `AIPromptConfigurationAdminForm` renders dynamic `<select>` widgets for `model_name`, `intake_model_name`, `compliance_model_name`, and `policy_sync_model_name` populated from `fetch_available_gemini_models()`, preserving any custom model value already saved.
   - Add `refresh_gemini_models_action` and `/admin/inventory/aipromptconfiguration/refresh-models/` endpoint + button to force-refresh the live model catalog from Google AI.

---

## Phase 54: Action Progress & Non-Blocking Loading Feedback System (`feat/action-progress-loading-feedback`)

### Overview
Provide uniform, non-blocking, accessible loading progress across long-running AI calls (staged labels, `tabular-nums` elapsed timers, layout-matched shimmer skeletons) and regular form submissions (`data-loading-text` + `pageshow` bfcache restoration) down to `320×711` / `360×800` OPPO A74 viewports without external dependencies.

### Technical Design
1. **Global Declarative Feedback Engine (`inventory/templates/inventory/base.html`)**:
   - Add GPU-composited `@keyframes appShimmer` (`transform: translateX(...)`) and `.app-shimmer-bar` rules respecting `@media (prefers-reduced-motion: reduce)`.
   - Expose `window.AppFeedback`:
     - `setButtonLoading(btn, loadingText)` / `resetButtonLoading(btn)` / `resetAll()` (captures `dataset.originalHtml`, renders compact inline `animate-spin` SVG + `min-w-0` text, sets `aria-busy="true"`, queues `btn.disabled = true` via `setTimeout(..., 0)` so submitter `name`/`value` pairs serialize properly).
     - `createStagedProgressController({ containerEl, labelEl, timerEl, stages })` driving `1s` `tabular-nums` elapsed clock and timed message updates with full timer cleanup.
   - Attach delegated `document` `submit` listener ignoring `e.defaultPrevented`, awaiting `data-confirm-message` modal approvals, and preventing duplicate POST submits via `form.dataset.appSubmitting`.
   - Attach `window.addEventListener('pageshow', ...)` calling `AppFeedback.resetAll()` so Back/Forward navigation never leaves disabled buttons.
2. **Intake AI Pre-Flight Staged Skeleton (`inventory/templates/inventory/intake.html`)**:
   - Add `#aiIdentificationSkeleton` (`role="status"`, `aria-live="polite"`, `aria-busy="true"`) with SVG spinner, `#aiIdentifyStageText`, `#aiIdentifyElapsed` (`0s`), and title/attributes/MSRP/Resale shimmer placeholders directly above `#aiAdvisoryBanner` (preserving low-DPI streamlined header without `#identifyHelpText`), plus non-blocking error banner in `#aiAdvisoryBanner` on fetch catch.
   - Hook `createStagedProgressController` into `setFormState('identifying')` and `finally` cleanup (`identifyBtn` handler); wire `data-loading-text` on `#submitBtn`.
3. **Product Detail AI Skeleton & Uniform Action Buttons (`inventory/templates/inventory/product_detail.html`, `dashboard.html`, `pallets.html`, `pallet_edit.html`, `provider_edit.html`)**:
   - Add `#aiGeneratingSkeleton` inside `#workspacePanelListing` triggered alongside `AppFeedback.setButtonLoading` in `#aiForm` submit handler (`#aiBtn` SVG spinner + staged progress + live timer).
   - Annotate action submit buttons (`#verifyComplianceBtn`, `#btnSaveListingChanges`, `#btnUploadDetailPhotos`, clarification forms, restore/delete/link modal submits, trash cleanup, pallet/provider forms) with localized `data-loading-text`, and invoke `AppFeedback.setButtonLoading(this)` in `#btnProceedActionConfirm` before `pendingConfirmForm.submit()`.
4. **Bilingual Localization & Verification (`locale/`, `tests/test_action_loading_feedback.py`, `CHANGELOG.md`)**:
   - Translate new UI labels (`es`/`en`), compile `.mo` via `manage.py compile_locales`, verify template rendering + Playwright interactions (including delayed `/intake/identify/` skeleton, `#aiForm` skeleton, cancelled vs. confirmed `data-confirm-message`, `pageshow` reset, and `360×800` / `320×711` zero overflow).

---

## Phase 55: Public Store Shelf Redesign & Astro Frontpage Alignment (`redesign_store_shelf`)

### Overview
Retire the redundant Django corporate landing page (`home.html`) now handled by Astro at `https://rapidopackvalencia.es`, make the Store Shelf the root public view (`/` & `/tienda/`), synchronize the public design system (`#ffffff`/`#f4f6f8`, `#111820`, `#059652`, `Outfit`, `Plus Jakarta Sans`, `JetBrains Mono`), and declutter shelf cards by removing repetitive per-card WhatsApp/action buttons while keeping WhatsApp primary and external store links prominent on Product Detail and the bottom Store Shelf banner. Internal `inventory/` workflows remain untouched.

### Technical Design
1. **Storefront Context & Routing (`storefront/context_processors.py`, `storefront/views.py`)**:
   - Expose `astro_landing_url` (`https://rapidopackvalencia.es`) and `active_marketplace_sites` in `storefront_config`.
   - Enrich `_sanitize_public_product` with in-memory `savings_pct` and `active_listing_links`; enrich `catalog_view` with `canonical_url`, `local_business_json_ld`, and `active_marketplace_sites`; delegate `home_view` directly to `catalog_view`; delete `storefront/templates/storefront/home.html`.
2. **Public Shell & Shelf Templates (`storefront/templates/storefront/`)**:
   - Synchronize `base_public.html` tokens, fonts, top accent bar, Astro-linked header navigation, WhatsApp CTA (`bg-[#25D366] text-slate-950`), and dark `#111820` footer.
   - Redesign `catalog.html` into a compact `01 // ESTANTERÍA ONLINE` editorial header, unified search + `#categoryRail` + compact filter bar, 4-col/2-col/1-col shelf grid, and `02 // CONTACTO Y OTRAS TIENDAS` dark `#111820` bottom banner.
   - Redesign `_product_card.html` into button-free shelf items with `1:1` `#f4f6f8` pedestal, `-XX% PVP` / `FEATURED` (`bg-amber-400 text-slate-950`) / `RESERVED` / `SOLD` badges, condition pill, subtle `W`/`V`/`M` indicators, `JetBrains Mono` category + `Ref. #`, and clickable `<h3><a>` title.
   - Refresh `product_detail.html`, `_purchase_box.html`, `_how_to_buy_modal.html`, `how_to_buy.html`, and `legal_page.html` to match the new visual tokens.
3. **Bilingual Localization, Automated Tests & Live Browser Check**:
   - Update `locale/es/LC_MESSAGES/django.po` and run `manage.py compile_locales`.
   - Update `tests/test_storefront.py`, `tests/test_i18n.py`, and `tests/test_browser_daily_workflow.py` and verify full `manage.py test`, `manage.py check`, `ruff check .`, and Playwright desktop/mobile browser rendering.

---

## Phase 56: Storefront Top Bar & Logo Parity with `rapidopackvalencia.es` (`redesign_store_shelf`)

### Overview
Align `base_public.html`'s `<header>` pixel-for-pixel with `https://rapidopackvalencia.es` (self-hosted official logo `logo-rapido-pack-valencia.png`, `h-28 sm:h-32 lg:h-36`, `INICIO / PAQUETERÍA / OUTLET / CONTACTO`, `xl:` live status indicator, `640 39 74 34` phone pill, and `<details>` mobile drawer) so shoppers perceive zero visual discontinuity between Astro and Django. Relocate `ES | EN` language switching to the footer and keep `"How to buy"` + `"WhatsApp"` inside the Store Shelf (`catalog.html`) and footer.

### Technical Design
1. **Static Logo & Header Context (`storefront/static/storefront/img/logo-rapido-pack-valencia.png`, `storefront/context_processors.py`)**:
   - Bundle the official `916×641` PNG logo in `storefront/static/storefront/img/`.
   - Expose `store_phone_display` (`"640 39 74 34"`), `store_phone_href` (`"tel:640397434"`), `store_is_open`, and localized `store_live_status_label` (computed against `Europe/Madrid` store schedule) from `storefront_config`.
2. **Astro-Parity Header & Footer Language Switcher (`storefront/templates/storefront/base_public.html`, `catalog.html`)**:
   - Render the exact `rapidopackvalencia.es` `<header>` and native `<details id="mobileNavDrawer">` drawer (with `Escape` and outside-click dismissal).
   - Place the `ES | EN` language switcher and `bg-[#25D366] text-slate-950` WhatsApp CTA in the dark `#111820` footer, and add `"How to buy"` + `"WhatsApp"` CTAs cleanly inside the `01 //` shelf header in `catalog.html`.
3. **Localization, Tests & Live Browser Parity Check**:
   - Update `locale/` `.po`/`.mo` catalogs, update `tests/test_storefront.py`, `tests/test_i18n.py`, and `tests/test_browser_daily_workflow.py`, run full `manage.py test` + `ruff check .`, and visually inspect desktop (`1440×900`) + mobile (`360×800`, closed & open drawer).




---

## Phase 57: Dashboard Configurable Page Size Selector (20 / 50 / 100) (`feat/dashboard-page-size-selector`)

### Overview
Add a whitelisted `20 / 50 / 100` products-per-page selector (`#perPageSelector`) inside a compact above-grid results bar (`#dashboardResultsBar`) on `/dashboard/`, backed by `?per_page=` URL parameters and Django session persistence (`request.session["dashboard_per_page"]`), full filter/search composability, constant `O(1)` SQL image prefetching + lazy thumbnail loading for 100-item pages, and `plugin:demolab` (`gemini-frontend-design`) UI craft. The public storefront (`/tienda/`, `PUBLIC_PAGE_SIZE = 20`) remains strictly out of scope and untouched.

### Architecture Decisions & `plugin:demolab` (`gemini-frontend-design`) Craft
1. **Strict Whitelist & Session Memory (`inventory/views.py`)**:
   - Define `PAGE_SIZE = 20`, `ALLOWED_PAGE_SIZES: tuple[int, ...] = (20, 50, 100)`, `DASHBOARD_PER_PAGE_SESSION_KEY = "dashboard_per_page"`, and `_resolve_dashboard_page_size(request) -> int`.
   - When `?per_page=` is a valid whitelisted integer (`20`, `50`, or `100`), apply it and persist to `request.session["dashboard_per_page"]` (writing only when changed).
   - When `?per_page=` is missing, non-numeric, or outside `(20, 50, 100)`, ignore it cleanly without error and fall back to a valid saved session preference or `PAGE_SIZE` (`20`). Malformed `per_page` params are stripped from pagination/navigation query strings.
   - Clicking `20` explicitly navigates to `?per_page=20...`, overwriting any previously stored `50` or `100` session preference.
2. **Zero-N+1 Scaling for 100-Item Pages (`inventory/models.py`, `inventory/views.py`, `dashboard.html`)**:
   - Update `Product.primary_image` to inspect `getattr(self, "_prefetched_objects_cache", None)` and compute `min(images, key=lambda img: (img.order, img.id))` in memory when `"images"` is prefetched, guaranteeing identical ordering semantics to `.order_by("order", "id").first()` with zero extra SQL queries.
   - Update `dashboard_view` to use `Prefetch("images", queryset=ProductImage.objects.order_by("order", "id"))`.
   - In `dashboard.html`, cache `{% with primary_img=product.primary_image %}` once per card, replace `{{ product.images.count }}` with `{{ product.images.all|length }}`, and add `{% if forloop.counter > 4 %}loading="lazy"{% endif %} decoding="async"` on card `<img>` tags to keep LCP fast and mobile memory bounded on 100-card views.
3. **Query & Filter Composability (`inventory/views.py`, `dashboard.html`)**:
   - Build `per_page_base_query` (`request.GET.copy()` minus `page` and `per_page`) so switching page size always resets to page 1 while preserving `status`, `q`, `platform`, `pallet`, `provider`, `channel`, `sync`, and `compliance`.
   - Normalize `query_string` for bottom pagination links (omitting `per_page` when `20`, keeping `per_page=<n>` when non-default, stripping malformed `per_page`).
   - Preserve `per_page` across status tabs, secondary filter forms (`search`, `platform`, `pallet`, `provider`), tertiary sub-filter pills (`sync`, `channel`), policy alert toggle, cross-tab recovery links, and "Clear filters" when `per_page != default_page_size`; never trigger the "Clear filters" button solely because a non-default `per_page` is active.
4. **UI Craft (`plugin:demolab` / `gemini-frontend-design` + `modern-web-guidance`)**:
   - Render `#dashboardResultsBar` directly above the product grid whenever `paginator.count > 0` (even when all results fit on 1 page) as a clean hairline utility strip (`border-b border-slate-200/80 pb-3`) on the page canvas rather than a nested card-in-card box, keeping bottom navigation (`Previous`, elided pages, `Next`) inside `{% if page_obj.has_other_pages %}` below the grid.
   - Render `#perPageSelector` (`role="group"`, `aria-label="{% trans 'Products per page' %}"`) as a connected segmented pill toggle (`20 | 50 | 100`) instead of separate bordered buttons, applying `tabular-nums`, sentence-case `Per page:` / `Por página:` label, `text-sm` (`14px`, `>= 13px`) above-the-fold sizing, WCAG AA contrast (`>= 4.5:1`), `min-h-[36px] min-w-[42px]` touch targets, and explicit transition properties (`transition-[background-color,color,box-shadow] duration-150 ease-out motion-reduce:transition-none`, never `transition-all`).
   - Consult `modern-web-guidance` before implementing HTML/CSS UI updates in Task 211.
   - Visually inspect rendered desktop (`1440×900`) and mobile (`390×844`, `360×800`, `320×711`) screenshots in both EN and ES.

### Dependency Graph
```text
Task 210 (Backend Whitelist, Session Memory & Zero-N+1 Prefetch)
    └── Task 211 (Above-Grid Results Bar, Connected Segmented Selector & Lazy Thumbnails)
            └── Task 212 (ES/EN Localization, Unit/Query/Playwright Tests, Visual Audit & Changelog)
                    └── Checkpoint 57 (Quality Gate & Merge Approval Request)
```

### Risks and Mitigations
| Risk | Impact | Mitigation |
|---|---|---|
| Session preference traps user at `50`/`100` if `20` pill omits `per_page` | Med | All three pill links explicitly pass `?per_page=<size>` (`20`, `50`, or `100`) so clicking `20` resets session back to `20`. |
| Django `blocktrans` placeholder mismatch (`%(count)s` vs `%(count)d`) drops Spanish translation | Med | Standardize on `%(count)s` across template, PRD, and `.po` catalogs, verified in ES unit tests. |
| N+1 SQL queries spike to ~300+ queries at 100 items/page | High | Cache-aware `Product.primary_image`, ordered `Prefetch`, `images.all\|length`, locked down by `assertNumQueries` equality test between 20 and 100 products. |
| Narrow OPPO A74 (`320×711`) horizontal overflow with expanded Spanish labels | High | Stack `#dashboardResultsBar` (`flex-col sm:flex-row`) with `min-w-0` and assert `scrollWidth <= clientWidth` in Playwright at `360×800` and `320×711`. |
| Public storefront `/tienda/` pagination accidentally altered | Med | Keep `storefront/views.py` (`PUBLIC_PAGE_SIZE = 20`) untouched and verify existing storefront tests remain 100% green. |

### Open Questions
- None — placement (above grid + bottom nav), persistence (URL + Django session), and control style (segmented pill buttons `20 | 50 | 100`) were approved by the user.


---

## Phase 58: PWA Dashboard Launch & Backend-Only Installability (`feat/pwa-dashboard-backend-only`)

### Overview
Configure the installed PWA (`manifest_view` in `inventory/views.py`) to launch directly into `/dashboard/` (`"start_url": "/dashboard/"`, `"id": "/dashboard/"`, `"scope": "/"`), restrict `<link rel="manifest">` and iOS standalone install meta tags strictly to authenticated backend users on `/dashboard/` (using the browser's native install prompt only), ensure zero PWA install metadata or Service Worker registration on all public storefront routes (`storefront/`) and unauthenticated `/login/`, keep Service Worker (`/sw.js`) registration active across authenticated backend pages for Web Push notifications, open navbar/drawer Storefront links in a new tab (`target="_blank" rel="noopener noreferrer"`), and update default push fallback URLs in `sw.js` and `push_service.py` to `"/dashboard/"` per [`docs/prds/PRD-pwa-dashboard-launch-and-backend-only-install.md`](file:///C:/Users/Jose/antigravity/epic-tesla/docs/prds/PRD-pwa-dashboard-launch-and-backend-only-install.md).

### Architecture Decisions
1. **Manifest Launch Target & Stable Identity (`inventory/views.py`):**
   - Add `"id": "/dashboard/"`, update `"start_url": "/dashboard/"`, and keep `"scope": "/"` so sibling backend routes (`/intake/`, `/products/<pk>/`, `/pallets/`) stay in seamless standalone mode without an in-app browser URL bar.
   - Keep `GET /manifest.json` returning HTTP `200 OK` (`application/manifest+json`) without `@login_required` redirects, because browsers fetch linked manifests without credentials by default.
2. **Dashboard-Only Installability Head Block (`inventory/templates/inventory/base.html`, `inventory/templates/inventory/dashboard.html`):**
   - Extract `<link rel="manifest" href="{% url 'inventory:manifest' %}">` and iOS standalone meta tags (`apple-mobile-web-app-capable`, `apple-mobile-web-app-status-bar-style`, `apple-mobile-web-app-title`) out of `base.html` into an empty `{% block pwa_install_head %}{% endblock %}`.
   - Override `{% block pwa_install_head %}` exclusively in `dashboard.html` wrapped in `{% if user.is_authenticated %}` so both Managers and Assistants get native browser installability strictly on `/dashboard/`, with no custom in-page install button UI.
   - Keep standard tab/bookmark metadata (`<meta name="theme-color">`, `<link rel="apple-touch-icon">`, `<link rel="icon">`) in `base.html`.
3. **Auth-Gated Service Worker & Surface Isolation (`inventory/templates/inventory/base.html`, `storefront/`):**
   - Gate `/sw.js` registration (`scope: '/'`) and `setAppBadge` / `clearAppBadge` sync in `base.html` behind `{% if user.is_authenticated %}` so Web Push (`🔔 Enable Alerts`) keeps working across `/dashboard/`, `/intake/`, `/products/<pk>/`, and `/pallets/`, while unauthenticated `/login/` and all public `storefront/` routes emit zero `<link rel="manifest">`, zero standalone meta tags, and zero Service Worker registration.
   - Keep `storefront/` runtime views and templates untouched (`base_public.html` already emits no manifest or SW).
4. **Storefront Escape Hatch & Push Fallback Consistency (`base.html`, `sw.js`, `push_service.py`):**
   - Add `target="_blank" rel="noopener noreferrer"` to both the desktop navbar Storefront link and mobile drawer Storefront link (`#mobile-link-storefront`) in `inventory/templates/inventory/base.html` so tapping Storefront from inside an installed standalone PWA opens the public catalog in a browser tab instead of navigating the PWA window into the storefront.
   - Update default fallback push URLs in `inventory/templates/inventory/sw.js` (`payload.url` and `notificationclick` `targetPath`) and `inventory/services/push_service.py` (`send_push_to_subscription`, `send_push_to_user`, `send_push_to_group`) from `"/"` to `"/dashboard/"`.

### Dependency Graph
```text
Task 213 (Manifest Dashboard Target, Explicit ID & Push Fallback URLs)
    └── Task 214 (Dashboard-Only Manifest Head Block, Auth-Gated SW & Storefront New-Tab Links)
            └── Task 215 (Unit, Role, Surface-Isolation & Playwright E2E Tests + Changelog)
                    └── Checkpoint 58 (Zero-Failure Quality Gate & Merge Approval Request)
```

### Risks and Mitigations
| Risk | Impact | Mitigation |
|---|---|---|
| Protecting `/manifest.json` with `@login_required` breaks credential-less browser manifest fetches | High | Keep `/manifest.json` HTTP `200 OK` JSON and gate installability via `<link rel="manifest">` emission strictly on authenticated `/dashboard/`. |
| Narrowing SW scope to `/dashboard/` stalls `navigator.serviceWorker.ready` on `/intake/` and `/products/<pk>/`, breaking Push subscription | High | Keep SW `scope: "/"` gated behind `{% if user.is_authenticated %}` in `base.html`. |
| Staff clicking Storefront inside installed PWA (`scope: "/"`) traps the standalone window on `/` | Med | Add `target="_blank" rel="noopener noreferrer"` on desktop and mobile (`#mobile-link-storefront`) Storefront links. |
| Devices that previously installed the PWA may cache legacy `start_url: "/"` | Med | Declare explicit `"id": "/dashboard/"` to cleanly separate app identity; document one-time reinstall caveat on rollout. |
| Existing `test_base_template_renders_pwa_meta_and_push_toggles` asserts `rel="manifest"` on `/intake/` (and manual script `verify_workday_all_cases.py` checks `/login/`) | Med | Update `tests/test_pwa_push.py` to enforce the full PRD Section 5.2 surface matrix; leave legacy manual script `verify_workday_all_cases.py` out of scope unless requested. |

### Open Questions
- None — all design decisions confirmed by the user.


---

## Phase 59: On-Demand AI Web Research & Grounded Product Identification (`feat/ai-web-research-identification`)

### Overview
Add an opt-in **Web Research Mode** (`🌐 Web Research (AliExpress / Web)`) in the Manager's Staging Workspace (`/products/<pk>/`) backed by Gemini Built-in Google Search Grounding (`types.Tool(google_search=types.GoogleSearch())`), persistent `Product.ai_research_data` (`JSONField`), grounded MSRP/resale benchmark updates, and clickable reference links per [`docs/prds/PRD-ai-web-research-identification.md`](file:///C:/Users/Jose/antigravity/epic-tesla/docs/prds/PRD-ai-web-research-identification.md).

### Architecture Decisions
1. **Domain Model & Admin (`inventory/models.py`, `inventory/migrations/0031_product_ai_research_data.py`, `inventory/admin.py`):**
   - Add `Product.ai_research_data = models.JSONField(default=dict, blank=True)` to persist brand, model, technical specs, executed search queries, validated reference URLs, search hint, and timestamp.
   - Expose `ai_research_data` read-only in `ProductAdmin`.
2. **Resilient Google Search Grounding (`inventory/services/compliance_service.py`, `inventory/services/ai_service.py`):**
   - Extend `generate_content_with_fallback(..., use_web_search: bool = False)` to attach `types.Tool(google_search=types.GoogleSearch())` only when enabled, preserving identical config for existing fast-mode callers.
   - Self-heal `400 INVALID_ARGUMENT` errors combining `tools` + `response_mime_type="application/json"` by retrying with prompt-enforced JSON schema + Google Search Grounding, and harden `parse_gemini_response_dict()` to strip Markdown code fences and surrounding prose.
   - Add `extract_grounding_metadata()` validating all chunk/reference URLs against `HTTP_URL_VALIDATOR` (`http`/`https`) and deduplicating by URL.
   - Expand `ProductListingSchema` with optional `identified_brand`, `identified_model`, `technical_specs`, `estimated_retail_price`, `estimated_resale_price`, and `reference_urls`.
3. **Staging Workspace UX & Security (`inventory/views.py`, `inventory/templates/inventory/product_detail.html`):**
   - Update `generate_ai_view` to read `use_web_search` and `search_hint`, refresh `estimated_retail_price` / `estimated_resale_price` (never overwriting `sale_price`), persist `ai_research_data`, and emit a localized confirmation toast.
   - Add `#id_use_web_search` toggle, progressive-disclosure `#id_search_hint` (`text-base sm:text-sm`), dynamic staged progress skeleton stages, and `#aiWebResearchCard` in Tab 1 (`Listing`) keeping zero horizontal overflow on OPPO A74 (`360×800`, `320×711`).

### Dependency Graph
```text
Task 216 (Domain Model Product.ai_research_data, Migration 0031 & Admin Exposure)
    └── Task 217 (Gemini Google Search Grounding, Self-Healing JSON Fallback & AI Service Extraction)
            └── Task 218 (Manager Staging Toolbar Toggle, Search Hint, View Persistence & Insights Card)
                    └── Task 219 (Bilingual ES/EN Translations, Unit/View Tests & Changelog)
                            └── Checkpoint 59 (Zero-Failure Quality Gate & Merge Approval Request)
```

### Risks and Mitigations
| Risk | Impact | Mitigation |
|---|---|---|
| Gemini model rejects `tools=[GoogleSearch]` with `response_mime_type="application/json"` | High | Automatic self-healing retry in `generate_content_with_fallback()` using prompt-enforced JSON + Search Grounding + fence stripping, plus ungrounded fallback if needed. |
| Untrusted URLs or prompt injection via `search_hint` | High | Validate every URL with `HTTP_URL_VALIDATOR` (`http`/`https`) and wrap `search_hint` (`[:200]`) in `<untrusted_search_hint>` guard tags. |
| Mobile horizontal overflow or iOS zoom on `#id_search_hint` / `#aiWebResearchCard` | Med | Apply `text-base sm:text-sm`, `min-w-0`, `flex-wrap`, `break-words`, and `>= 12px` typography across toolbar and research card. |

### Open Questions
- None — design and scope confirmed by the user.



---

## Phase 60: Multi-Tenant SaaS MVP, Feature Flags, Parameterized AI Credits & Prompt Firewall (`saas_feature_flags_mvp`)

### Overview
Transform the single-store **2ndHand Staging Hub** into the **Rápido Pack SaaS MVP** (`rapidopack.es`) using **Direction B (`APP_MODE` Twin Deployment)** from one unified codebase and Docker image per [`docs/prds/PRD-saas-feature-flags-mvp.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/saas_feature_flags_mvp/docs/prds/PRD-saas-feature-flags-mvp.md). `APP_MODE=storefront` (default) preserves the physical store (`rapidopackvalencia.es`, Tenant #1 with all features unlocked) with zero regressions, while `APP_MODE=saas` serves a lean bilingual SaaS landing page (`/`), Turnstile + Mailjet email-verified self-registration, isolated PostgreSQL (`DATABASE_URL`), tenant-prefixed OCI storage, a decoupled Entitlements Engine + Parameterized AI Credit Wallet (`50` base active products, `100` base credits, `1` intake / `1` copywriting / `1` compliance / `3` web search), visible locked-feature `FeatureDemandEvent` telemetry, a dedicated `/platform-admin/` Superadmin control plane, and a hardened AI prompt-injection firewall.

### Architecture Decisions
1. **Twin-Deployment Runtime (`config/settings.py`, `config/urls.py`, `config/urls_saas.py`):**
   - Controlled via `APP_MODE` (`storefront` default vs. `saas`) and `SAAS_HOSTS`.
   - Under `APP_MODE=saas`, `GET /` renders the bilingual SaaS landing page (`HTTP 200 OK` so Docker `HEALTHCHECK` passes cleanly), physical storefront routes (`/tienda/`, `/como-comprar/`, `/go/whatsapp/`, `/go/link/`) return `404`, and physical store `GTM_CONTAINER_ID`, store address, and storefront navbar links are suppressed.
2. **PostgreSQL & Mailjet Parity (`requirements.txt`, `config/settings.py`, `inventory/services/search_service.py`):**
   - Add `psycopg[binary]>=3.2.0,<4.0.0` to `requirements.txt` for PostgreSQL (`DATABASE_URL`), while retaining SQLite for `APP_MODE=storefront` and fast unit tests.
   - Implement `UnaccentIContains.as_postgresql` using native SQL `translate(LOWER(...))` so managed PostgreSQL instances work without `SUPERUSER` `unaccent` extension privileges.
   - Configure **Mailjet** SMTP (`in-v3.mailjet.com:587`, TLS via `MAILJET_API_KEY`, `MAILJET_SECRET_KEY`, `DEFAULT_FROM_EMAIL`) for verification and password resets, falling back automatically to `console`/`locmem` in `DEBUG`/`IS_TESTING`.
3. **Multi-Tenant Isolation & Tenant #1 Backfill (`inventory/models.py`, `inventory/middleware.py`, `inventory/services/push_service.py`):**
   - Introduce `Organization` and `OrganizationMembership` (`owner`, `manager`, `assistant`).
   - Add non-null `organization` FKs via two-step nullable → Tenant #1 (`"Rápido Pack"`) backfill → non-null migration on `Product`, `Pallet`, `Provider`, and `IntakeBatchSession` (plus nullable `organization` snapshot on `ProductStatusLog`), replacing global `unique=True` on `Pallet.number` and `Provider.name`/`slug` with per-organization `UniqueConstraint`s.
   - Scope `ProductImage` upload paths to `tenants/<org_id>/products/%Y/%m/`, add `ProductQuerySet.for_organization(org)`, resolve `request.organization` in `OrganizationContextMiddleware`, and scope `context_processors.notifications`, `push_service.py`, and `intake_batch_service.py` strictly per tenant.
4. **Three-Tier Role Boundary (`inventory/permissions.py`):**
   - Separate **Platform Superadmin** (`is_platform_admin`: `is_superuser`/`is_staff`, allowed on `/admin/` and `/platform-admin/`) from **Tenant Owner / Manager** (`is_staff=False, is_superuser=False`, `OrganizationMembership.role in ('owner', 'manager')`, strictly blocked from `/admin/` and `/platform-admin/`) and **Tenant Assistant**.
5. **Entitlements, Parameterized AI Credits & Stripe Seam (`inventory/services/entitlements_service.py`):**
   - Model `Plan`, Stripe-ready `Subscription` (nullable `stripe_customer_id`, `stripe_subscription_id`, `stripe_price_id`, `billing_provider`, `status`, `current_period_start`, `current_period_end`), `OrganizationFeatureOverride`, and `AICreditLedger`.
   - Enforce `max_active_products = 50` (non-deleted, non-sold) and atomic `select_for_update` + `F()` credit deductions (`1` intake, `1` copywriting, `1` compliance verify, `3` web search), automatically refunding credits if `AIServiceError` occurs.
6. **Hardened AI Prompt-Injection Firewall (`inventory/services/prompt_firewall.py`, `ai_service.py`, `compliance_service.py`):**
   - Refactor `identify_intake_product` to use Gemini's native `system_instruction` parameter, replace case-sensitive tag stripping with case-insensitive `strip_xml_tag_ci`, fence `raw_note`, `search_hint`, and `ProductClarification.question`/`.answer` inside explicit untrusted XML data tags with length/count caps, add anti-visual-injection instructions, prevent LLM overrides of Stage 1 ClauseGuard hard-block matches (`prevent_hard_block_clear`) when injection signatures trigger, enforce per-user burst rate-limiting before deducting credits, and log detections to `PromptAbuseLog`.
7. **Visible Locked-Feature Telemetry & Mobile Ergonomics (`views_saas.py`, `views_platform_admin.py`, templates):**
   - Render disabled premium features (`ai_pricing`, `ai_web_search`, `ai_policy_analyzer`, `inventory_pallets`, `team_assistants`) as visible `🔒 Pro` affordances logging `FeatureDemandEvent` + opening accessible `#featurePaywallModal` (`role="dialog"`).
   - Apply `|unlocalize` on numeric override inputs, `text-base sm:text-sm` (`>=16px` mobile inputs), and `min-w-0 flex-wrap` across all new SaaS and `/platform-admin/` templates for zero horizontal overflow on OPPO A74 (`360×800` & `320×711`).

### Dependency Graph & Task Index
```text
Sub-Phase 60A (Foundation: Prompt Firewall & Multi-Tenant Core)
├── Task 221 (Prompt Firewall Service, Native Intake System Instruction & PromptAbuseLog)
│       └── Task 222 (PromptAbuseLog Admin & Adversarial Firewall Tests)
├── Task 223 (PostgreSQL psycopg, UnaccentIContains.as_postgresql, APP_MODE & Mailjet SMTP)
└── Task 224 (Organization & Membership Schema, Per-Org Constraints & Tenant #1 Backfill)
        └── Task 225 (OrganizationContextMiddleware, Role Boundaries & Scoped Push/Badges)
                └── Task 226 (Strict View/Form Tenant Scoping & Cross-Tenant IDOR Tests)
                        └── Checkpoint 60A

Sub-Phase 60B (Entitlements, Parameterized AI Credits & SaaS Identity)
└── Task 227 (Plan, Subscription, Override, AICreditLedger & entitlements_service)
        └── Task 228 (Server-Side Quota, Burst Rate-Limit & Atomic Credit Enforcement in Views)
                └── Task 229 (APP_MODE=saas URLs, Turnstile Register, Mailjet Verify & Password Reset)
                        └── Task 230 (Bilingual SaaS Landing/Auth Templates & Auth Isolation Tests)
                                └── Checkpoint 60B

Sub-Phase 60C (Visible Paywalls, Platform Superadmin Dashboard & Release Gate)
└── Task 231 (Visible Locked-Feature UI, Credit Badges & FeatureDemandEvent Telemetry)
        └── Task 232 (Platform Superadmin Control Plane /platform-admin/ & Tests)
                └── Task 233 (Bilingual ES/EN Catalogs, Changelog & Post-Implementation Audit)
                        └── Checkpoint 60 (Quality Gate & Merge Approval Request)
```

### Parallelization Opportunities
- **Independent work:** `Task 221`/`222` (`ai-prompt-firewall`) and `Task 223` (PostgreSQL/Mailjet/`APP_MODE` settings) touch disjoint files (`prompt_firewall.py`/`ai_service.py` vs. `requirements.txt`/`settings.py`/`search_service.py`) and can be verified independently.
- **Sequential constraints:** Schema migrations (`0032` in Task 221, `0033` in Task 224, `0034` in Task 227) must run strictly in order so Django migration history remains linear without merge migrations.

### Risks and Mitigations
| Risk | Impact | Mitigation |
|---|---|---|
| Global `unique=True` on `Pallet.number` or `Provider.name`/`slug` collides across tenants | High | Replace with per-organization `UniqueConstraint(fields=["organization", ...])` in migration `0033` and validate uniqueness per org in `forms.py`. |
| Cross-tenant leakage via Web Push alerts, navbar badge counts, or ZIP downloads | High | Scope `notifications` context processor, `push_service.py`, `intake_batch_service.py`, and every `get_object_or_404` queryset via `for_organization(request.organization)`; lock with `test_tenant_isolation.py`. |
| Managed PostgreSQL lacks `SUPERUSER` for `CREATE EXTENSION unaccent` | Med | Implement `UnaccentIContains.as_postgresql` using standard SQL `translate(LOWER(...))` with zero extension dependencies. |
| Failed Gemini API calls burn a tenant's monthly AI credits | High | Wrap AI calls with atomic credit deduction (`consume_credits`) + automatic `refund_credits` on `AIServiceError`, verified by unit tests. |
| Docker `HEALTHCHECK` (`curl -f http://127.0.0.1:8000/`) fails under `APP_MODE=saas` | High | Ensure `GET /` (`saas_landing_view`) always returns `HTTP 200 OK` without redirecting anonymous healthcheck requests. |
| Spanish locale decimal formatting wipes numeric inputs in `/platform-admin/` overrides | Med | Apply `{% load l10n %}` and `|unlocalize` on all `<input type="number">` override values (`AGENTS.md` Section 4). |
| Horizontal overflow on OPPO A74 (`360×800` & `320×711`) on SaaS landing or Superadmin tables | Med | Use `min-w-0`, `flex-wrap`, responsive card layouts / `overflow-x-auto` tables, `text-base sm:text-sm` inputs, and Tier 2 Playwright browser verification. |

### Open Questions
- None — specification and capability map approved by the user in Step 2.

---

## Sub-Phase 60D: SaaS Plan Management & Dynamic Landing (`saas_feature_flags_mvp`)

### Overview
Enable Platform Superadmins to create, edit (bilingual EN/ES names & descriptions, monthly EUR pricing, product/seat/photo caps, monthly AI credits, parameterized credit weights, and all 7 canonical feature flags), clone, publish/unpublish (`is_public`), and safely activate/deactivate (`is_active`) subscription plans directly inside `/platform-admin/plans/` without raw JSON, while migrating existing subscribers atomically when disabling a plan and driving `saas/landing.html` from live active+public database records per [`docs/prds/PRD-saas-plan-management.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/saas_feature_flags_mvp/docs/prds/PRD-saas-plan-management.md).

### Architecture Decisions
1. **Plan Bilingual & Rollout Visibility Fields (`inventory/models.py`, Migration `0035`):**
   - Add `name_es`, `description_es`, `is_public` (`default=False`), and `display_order` (`default=10`) to `Plan`; order by `["display_order", "monthly_price_eur", "id"]`; expose `get_localized_name()` and `get_localized_description()`.
   - Seed launch defaults cleanly: `free-trial` (`is_active=True, is_public=True, is_default=True`), `solo-pro` (`is_active=False, is_public=False`), `shop-team` (`is_active=False, is_public=False`), and `unlimited` (`is_active=True, is_public=False, is_unlimited=True`). Migration `0035` preserves any plan that already holds active subscriptions.
2. **Non-Clobbering Seeding & Default Lookup (`entitlements_service.py`, `seed_saas_plans.py`):**
   - Switch `seed_default_plans(reset=False)` to `Plan.objects.get_or_create(...)` by default so runtime edits survive deploys/re-seeds, adding an explicit `--reset` flag on `manage.py seed_saas_plans`.
   - Fix `get_default_plan(is_internal_store=False)` to resolve `is_default=True, is_active=True, is_unlimited=False` first.
3. **Atomic Force-Migration & Guardrails (`inventory/services/plan_service.py`):**
   - Disabling a plan locks the plan, active alternatives, and linked `Subscription` rows via `select_for_update()`. If subscribers exist, requires a distinct active non-unlimited `target_plan`, migrates subscriptions cleanly, keeps current-period `ai_credits_balance` by default unless `sync_credits=True` (recording an `AICreditLedger` `plan_migration_sync` entry), and promotes `is_default` when the disabled plan was default.
   - Blocks disabling `is_unlimited` or the last remaining active non-unlimited plan, and blocks marking inactive or `is_unlimited` plans `is_public=True`.
4. **Superadmin `/platform-admin/plans/` Console & Adaptive Landing (`views_platform_plans.py`, `views_saas.py`, templates):**
   - Expose 7 `@platform_admin_required` views (`plans`, `new`, `edit`, `toggle-active`, `toggle-public`, `set-default`, `clone`), responsive OPPO A74-safe templates with `|unlocalize` numeric inputs, native `<dialog id="disablePlanModal">`, and centered adaptive 1/2/3+ column cards on `saas/landing.html` with live `default_plan` hero values.

---

## Sub-Phase 60E: High-Conversion Wallapop SaaS Landing Page, Frictionless Inline Signup & Meta Pixel (`saas_feature_flags_mvp`)

### Overview
Transform `APP_MODE=saas` `GET /` (`saas/landing.html`) into a focused, ES-first + EN bilingual conversion funnel tailored to active Wallapop sellers per [`docs/prds/PRD-saas-landing-redesign.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/saas_feature_flags_mvp/docs/prds/PRD-saas-landing-redesign.md), featuring an interactive HTML/CSS dual-tab smartphone mockup, 3 benefits, 3-step *Cómo funciona* (`De tu móvil a Wallapop`), future Vinted/webstore callout (*especiales de lanzamiento*), live Phase 60D dynamic Plans cards, a frictionless inline signup form (`#registro`) with optional monthly product volume tier (`Organization.monthly_volume_tier`, migration `0036`), 3 sharpened FAQs, and sanitized one-shot Meta Pixel `PageView` / `CompleteRegistration` tracking (`META_PIXEL_ID`).

### Architecture Decisions
1. **Lead Qualification Schema (`inventory/models.py`, Migration `0036`, `/platform-admin/`):**
   - Add `MonthlyVolumeTier` (`less_than_15`, `15_to_50`, `more_than_50`) and `Organization.monthly_volume_tier` (`blank=True, default=""`, `db_index=True`), exposed in `OrganizationAdmin` and surfaced cleanly on `/platform-admin/` (`dashboard.html`, `organization_detail.html`).
2. **Frictionless Signup Compatibility (`inventory/forms.py`, `inventory/views_saas.py`):**
   - Make `SaaSRegistrationForm.workspace_name` optional (defaulting cleanly to `full_name` when omitted from `#registro` inline signup) and add optional `monthly_volume_tier`.
   - When `source=landing` fails validation/submission, re-render `saas/landing.html` cleanly with `scroll_to_register=True` and preserved user inputs + inline alerts without losing dynamic plans or FAQs.
3. **Sanitized One-Shot Meta Pixel (`config/settings.py`, `context_processors.py`, `saas/_meta_pixel.html`):**
   - Validate `META_PIXEL_ID` strictly with `re.fullmatch(r"\d{5,25}", ...)` in both `settings.py` and `saas_context()` (returning `""` in `APP_MODE=storefront`).
   - Store `request.session["fire_meta_complete_registration"] = True` upon successful registration and pop it once in `verify_email_pending_view` so `fbq('track', 'CompleteRegistration')` fires exactly once per signup and never on refresh or resend.
4. **Directive-Aligned Responsive Funnel & Interactive Mockup (`inventory/templates/saas/landing.html`):**
   - Render all 7 sections cleanly down to OPPO A74 `360×800` and `320×711` with `text-base sm:text-sm` form inputs, `>= 44px`/`48px` buttons, WCAG AA contrast, and vanilla JS tab switching on `#heroPhoneMockup`.


---

## Sub-Phase 60F: Rápido Pack Brand Identity, Logos, Favicons & Unified Color Palette (`saas_feature_flags_mvp`)

### Overview
Roll out the official **Rápido Pack** visual identity (transparent `logo-mark.png` & `logo-full.png`, full favicon/PWA icon suite, and the 6-token Navy `#0D1B3E` / Turquoise `#12B3B0` / Mint `#3FE8A3` / White `#FFFFFF` / Ultra-Light Gray `#F7FAFC` / Slate `#4A5568` palette from `Color_pallete_rapido.pdf`) across the SaaS landing page, SaaS auth screens, internal workspace templates, Platform Superadmin, Django Admin, and `manifest.json` per [`docs/prds/PRD-saas-brand-identity-and-palette.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/saas_feature_flags_mvp/docs/prds/PRD-saas-brand-identity-and-palette.md), while keeping the physical `storefront/` (`rapidopackvalencia.es`) 100% isolated.

### Architecture & Design Decisions
1. **Pillow Logo & Favicon Pipeline (`inventory/static/inventory/img/`, `inventory/static/inventory/icons/`):**
   - Corner flood-fill white background removal + 1px anti-alias feathering + tight crop -> transparent `logo-mark.png` (`512px` max) and `logo-full.png` (`800px` max width).
   - Regenerate `icon-512.png`, `icon-192.png`, `apple-touch-icon.png` (`180×180`), `favicon-32x32.png` (`32×32`), and `favicon.ico` (`16×16`/`32×32`) from `logo-mark.png`.
   - Update `manifest_view` (`theme_color: "#0D1B3E"`, `background_color: "#F7FAFC"`, `short_name: "Rápido Pack"`, `name: "Rápido Pack — Inventory & AI Staging"`) and `sw.js`.
2. **WCAG 2.1 AA Palette Pairing & Dark-Surface Logo Rule:**
   - Primary CTAs (`#3FE8A3` Mint) strictly paired with `#0D1B3E` Deep Navy text (`10.7:1` AAA).
   - Small light-surface links/tags use accessible `#0A7B79` darkened teal (`5.14:1` AA) alongside `#12B3B0` icons/borders and `#4A5568` body prose (`7.5:1` AAA).
   - Dark `#0D1B3E` surfaces wrap `logo-full.png` inside a crisp `#FFFFFF` pill container so `RÁPIDO` navy lettering retains full legibility.
   - Internal operational status badges (`amber` pending/doubts/drafts, `rose` blocked/delete/errors, `sky` published) remain distinct alongside brand chrome.
3. **Responsive Internal Navbar (`inventory/templates/inventory/base.html`) & Storefront Isolation:**
   - `logo-full.png` on `sm:`+ (`>= 640px`) and `saas/landing.html`, compact `logo-mark.png` + tight wordmark on `< 640px` OPPO A74 (`320×711`, `360×800`) to guarantee zero nav wrapping or horizontal overflow.
   - Zero changes to `storefront/`.

---

## Sub-Phase 60G: SaaS Landing Revamp (Direction B) & Legal Trust Pages (`saas_feature_flags_mvp`)

### Overview
Revamp `APP_MODE=saas` `GET /` ([`inventory/templates/saas/landing.html`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/saas_feature_flags_mvp/inventory/templates/saas/landing.html)) using **Direction B (Unified Volume-Driven Product Showcase)** alongside real bilingual `/privacy/` and `/terms/` routes powered by env-configurable legal metadata, per [`docs/ideas/saas-landing-revamp.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/saas_feature_flags_mvp/docs/ideas/saas-landing-revamp.md) and [`docs/prds/PRD-saas-landing-revamp-and-legal.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/saas_feature_flags_mvp/docs/prds/PRD-saas-landing-revamp-and-legal.md).

### Architecture & Design Decisions
1. **Env-Driven Legal Metadata (`config/settings.py`, `inventory/context_processors.py`, `.env.example`):**
   - Configure `SAAS_SUPPORT_EMAIL` (`soporte@rapidopack.es`), `SAAS_LEGAL_ENTITY` (`Rápido Pack`), `SAAS_LEGAL_TAX_ID` (`""`), and `SAAS_LEGAL_ADDRESS` (`España`), injected into templates alongside `SAAS_DOMAIN` via `saas_context()`.
2. **Bilingual Legal Pages (`config/urls_saas.py`, `inventory/views_saas.py`, `inventory/templates/saas/{privacy,terms}.html`):**
   - Mount `privacy/` (`saas_privacy`) and `terms/` (`saas_terms`) exclusively in `config/urls_saas.py` guarded by `_require_saas_mode()` (`200 OK` in `APP_MODE=saas`, `404` in `APP_MODE=storefront`).
   - Disclose real subprocessors cleanly (Mailjet SMTP, Google Gemini Vision API, Cloudflare Turnstile, OCI/cloud storage, optional Meta Pixel) and clarify zero-bot assisted publishing & non-affiliation with Wallapop S.L. / Vinted.
3. **Direction B 6-Band Landing & RGPD Links (`saas/landing.html`, `saas/register.html`):**
   - Replace the 2-row mobile sticky header with a compact single-row bar (`logo-mark.png` `< sm`, `logo-full.png` `sm:+`).
   - Upgrade Hero `#heroPhoneMockup` `#tabMockupAi` to a concrete Before→After demo (`2 créditos: 1 id + 1 redacción` + copy/link buttons).
   - Delete duplicate *Benefits* grid and merge value + concrete mechanics into one 3-step visual tour (`De tu móvil a Wallapop`).
   - Add Dark Navy `#0D1B3E` unified 3-pill volume/credit/capability switcher (`#volumeGrowthSection`) covering Free Trial vs. Pro/Team capabilities (`AI pricing`, `ClauseGuard`, `Pallets ROI`, `Team Assistants`, upcoming Vinted + webstore).
   - Keep Phase 60D live DB plan rendering intact while complementing the launch single-plan view (`public_plan_count == 1`) with non-priced *Próximamente* preview tiers (`Plan Pro`, `Plan Equipo`) showing *"Precio de lanzamiento próximamente"*, collapsed 5-item FAQs, RGPD consent links on `#registro` & `/register/`, and clean trust/legal footer without *"Staging"* jargon. Zero DB migrations and zero `storefront/` changes.

---

## Sub-Phase 60H: Plan-Gated Notifications & Subscriber Account Dashboard (`saas_feature_flags_mvp`)

### Overview
Execute the approved two-module capability map (`plan-notifications` → `subscriber-account`) per [`docs/prds/PRD-plan-notifications.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/saas_feature_flags_mvp/docs/prds/PRD-plan-notifications.md) and [`docs/prds/PRD-subscriber-account-dashboard.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/saas_feature_flags_mvp/docs/prds/PRD-subscriber-account-dashboard.md).

### Architecture & Design Decisions
1. **Shared Schema & Backfill (`inventory/models.py`, Migration `0037`):**
   - Append `"push_notifications"` to `CANONICAL_FEATURE_FLAGS`.
   - Add `validate_optional_phone` (7–15 digit international/local validation) and `UserProfile` (`user` 1-to-1, `phone`, `pending_email`, `pending_email_requested_at`, `updated_at`), plus `get_or_create_user_profile(user)`.
   - Generate Migration `0037_user_profile_and_plan_notifications.py` with idempotent `RunPython` backfill populating `Plan.feature_flags["push_notifications"]` (`True` for `shop-team`/`is_unlimited=True`, `False` otherwise when absent).
2. **Module 1 (`plan-notifications`):**
   - Seed `push_notifications` defaults (`False` on `free-trial` and `solo-pro`; `True` on `shop-team` and `unlimited`) in `DEFAULT_PLANS_SPEC` + metadata in `FEATURE_FLAG_META`.
   - Enforce `has_feature(org, "push_notifications")` inside `push_subscribe_view` and `push_test_view` (`403 Forbidden`), leave `push_unsubscribe_view` open, short-circuit server push dispatchers (`push_service.py`, `intake_batch_service.py`) returning `0`, expose `push_feature_enabled` in `pwa_push`, and hide desktop/mobile navbar push controls cleanly in `base.html` when disabled.
3. **Module 2 (`subscriber-account`):**
   - Add `inventory/views_account.py` + 7 `/account/...` routes (`account_dashboard`, profile/phone update with Owner-only workspace rename, `update_session_auth_hash` password change, and Mailjet-verified `TimestampSigner` 24h email change with Resend/Cancel & conditional username sync).
   - Add clickable navbar username link (`1024px+` compact link + `1280px+` username) + mobile drawer link in `base.html`, `inventory/templates/inventory/account.html` (OPPO A74 compliant), optional `phone` on `SaaSRegistrationForm` + `saas/register.html` (landing unchanged), `UserProfileInline` on `CustomUserAdmin`, and member `phone` visibility/creation on `/platform-admin/organizations/<id>/`. Zero changes to `storefront/`.

---

## Sub-Phase 60I: Turnstile Auth Hardening & Superadmin User Credentials (`saas_feature_flags_mvp`)

### Overview
Execute the two-module Phase 60I capability map (`turnstile-auth-hardening` → `superadmin-user-credentials`) per [`docs/prds/PRD-turnstile-auth-hardening.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/saas_feature_flags_mvp/docs/prds/PRD-turnstile-auth-hardening.md) and [`docs/prds/PRD-superadmin-user-credentials.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/saas_feature_flags_mvp/docs/prds/PRD-superadmin-user-credentials.md).

### Architecture & Design Decisions
1. **Module 1 (`turnstile-auth-hardening`):**
   - Extend `config/settings.py` (`TURNSTILE_ENV_REQUESTED`), register `inventory.W001` in `inventory/checks.py` + `inventory/apps.py`, and add `get_turnstile_config_status()` + `expected_action` binding in `verify_turnstile_token()` (`inventory/services/turnstile_service.py`).
   - Add `TURNSTILE_LANGUAGE` (`es`/`en`) to `context_processors.turnstile` and `CustomAdminSite.each_context`; standardize widget rendering via `inventory/templates/inventory/_turnstile_widget.html` (`data-action`, `data-language`, `data-size="flexible"`, narrow-mobile safe).
   - Harden `TurnstileValidationMixin` (`login`, `admin_login`), `SaaSRegistrationForm` (`register`), new `TurnstilePasswordResetForm` + `CustomPasswordResetView` (`password_reset`), and `verify_email_resend_view` (`verify_resend`), preserving submitted `username`/`email` on error re-render and exposing read-only Turnstile status on `/platform-admin/`.
2. **Module 2 (`superadmin-user-credentials`):**
   - Add shared service `inventory/services/user_credentials_service.py` (`CredentialUpdateError`, `admin_update_user_email`, `admin_set_user_password`) enforcing `is_superuser`, `<= 150` char + case-insensitive email/username uniqueness, conditional `username` sync, stale `UserProfile.pending_email` cleanup, `validate_password` / 16-char random temporary password generation, and automatic target session invalidation on password update.
   - Add org-scoped `@platform_admin_required` + `@require_POST` endpoints (`platform_admin_update_member_email_view`, `platform_admin_set_member_password_view`) and accessible per-member `<details>` forms in `platform_admin/organization_detail.html`, plus Django Admin `CustomUserAdmin.save_model` email/username sync & `pending_email` cleanup. Zero DB migrations and zero `storefront/` changes.

---

## Sub-Phase 60J: Superadmin-Only Footer Build Info & Clean Copyright Footer (`saas_feature_flags_mvp`)

### Overview
Execute `footer-debug-superadmin-only` per [`docs/prds/PRD-footer-debug-superadmin-only.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/saas_feature_flags_mvp/docs/prds/PRD-footer-debug-superadmin-only.md).

### Architecture & Design Decisions
1. **Context Processor Gate (`inventory/context_processors.py`):** Update `build_info(request)` to return `{"build_info": get_build_info()}` strictly when `user and user.is_authenticated and user.is_superuser`; return `{"build_info": None}` otherwise.
2. **Template Footer Cleanup (`inventory/templates/inventory/base.html`):** Render localized `#footer-copyright` (`© <year> {{ SAAS_BRAND_NAME|default:"Rápido Pack" }}. All rights reserved.`) for all visitors/users, remove `"Inventory & AI Staging Hub • Powered by Django & Gemini Vision"`, and render `#footer-build-time`, `#footer-build-sha`, and `#footer-build-env` strictly inside `{% if user.is_authenticated and user.is_superuser and build_info %}`.
3. **Tests & Translations:** Add ES/EN `"All rights reserved."` entry, align `tests/test_build_info.py` and `tests/test_browser_daily_workflow.py` (`manager_daily` non-superuser check), and keep `0` DB migrations and `0` `storefront/` changes.

---

## Sub-Phase 60K: Configurable AI Photo Limit & SaaS Landing Marketplaces Copy (`saas_feature_flags_mvp`)

### Overview
Execute the approved two-module Phase 60K capability map (`ai-photo-analysis-limit` → `saas-landing-marketplaces-copy`) per [`docs/prds/PRD-ai-photo-analysis-limit.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/saas_feature_flags_mvp/docs/prds/PRD-ai-photo-analysis-limit.md) and [`docs/prds/PRD-saas-landing-marketplaces-copy.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/saas_feature_flags_mvp/docs/prds/PRD-saas-landing-marketplaces-copy.md).

### Architecture & Design Decisions
1. **Schema & Data Migration (`inventory/models.py`, `inventory/migrations/0038_plan_max_ai_photos_and_copy_sync.py`):**
   - Add `max_ai_photos_per_product` (`PositiveIntegerField(default=3)`) on `Plan` and `max_ai_photos_per_product_override` (`PositiveIntegerField(null=True, blank=True)`) on `OrganizationFeatureOverride`.
   - Include an idempotent `RunPython` migration step updating uncustomized `free-trial` descriptions (`"Herramienta ligera y directa..."` / `"Lightweight, direct tool..."`), syncing `solo-pro` (`ai_web_search=False`, removing web search from description) and `shop-team` (`ai_web_search=True`) when matching prior default values.
2. **Module 1 (`ai-photo-analysis-limit`):**
   - Expose `"max_ai_photos_per_product"` in `DEFAULT_PLANS_SPEC`, `get_limit()`, and `get_entitlement_snapshot()` (`entitlements_service.py`), plus CRUD + validation (`1..20`) in `plan_service.py`.
   - Wire `max_ai_photos_per_product` in `views_platform_plans.py`, `plan_form.html`, `plans_list.html`, `views_platform_admin.py` (with `1..20` validation), and `organization_detail.html`.
   - Enforce the limit uniformly in `intake_view` / `intake_identify_view` (`inventory/views.py`), `intake.html` (`maxAiPhotos` client slice), `identify_intake_product`, `generate_product_listing`, and count-agnostic `PREFLIGHT_*_INSTRUCTION` prompts (`inventory/services/ai_service.py`).
3. **Module 2 (`saas-landing-marketplaces-copy`):**
   - Update `DEFAULT_PLANS_SPEC` (`entitlements_service.py`) and `_annotate_landing_plan` (`views_saas.py`) to expose base-feature checks (`base_feature_labels`) on starter plans so Free Trial shows concrete `✓` capabilities cleanly.
   - Update `inventory/templates/saas/landing.html` and `inventory/templates/saas/_legal_base.html` to replace Wallapop/Vinted references with `Marketplaces`, make manual copy-paste/no-bots crystal clear, move AI Web Research from Pro to Team, reframe starter positioning as a lightweight direct tool (`herramienta ligera y directa`, removing `básico`/`base`), and add `"Custom AI descriptions tailored for major marketplaces"` preview copy to Pro. Preserve `terms.html` non-affiliation legal names and keep `storefront/` untouched.

---

## Sub-Phase 60L: Plan Feature Surface Gating & Superuser-Only Token Metrics (`saas_feature_flags_mvp`)

### Overview
Execute the approved two-module Phase 60L capability map (`pallets-and-team-feature-gating` → `channels-storefront-and-token-visibility`) per [`docs/prds/PRD-pallets-and-team-feature-gating.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/saas_feature_flags_mvp/docs/prds/PRD-pallets-and-team-feature-gating.md) and [`docs/prds/PRD-channels-storefront-and-token-visibility.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/saas_feature_flags_mvp/docs/prds/PRD-channels-storefront-and-token-visibility.md). Zero DB migrations and zero `storefront/` edits.

### Architecture & Design Decisions
1. **Module 1 (`pallets-and-team-feature-gating`):**
   - **Intake (`inventory/views.py`, `inventory/forms.py`, `intake.html`):** Pass `can_use_pallets = has_feature(org, "inventory_pallets")`, hide `Product Origin` (`id_origin`) on `/intake/`, skip sticky `last_intake_origin` session prefill/persistence, and ignore `origin` in `ProductIntakeForm` when `inventory_pallets=False` while leaving underlying nullable DB columns ready for plan upgrades.
   - **Dashboard (`inventory/views.py`, `dashboard.html`):** Compute `can_use_pallets` in `dashboard_view`; omit pallet/provider queries and query filters (`?pallet=`, `?provider=`) and hide `#palletFilterForm` and `#providerFilterForm` when `False`.
   - **Product Detail & Data Preservation (`inventory/views.py`, `inventory/forms.py`, `product_detail.html`):** Hide `#product-pallet-badge`, `#product-provider-badge`, `form.pallet`, `form.provider`, and `#acquisitionCostFieldGroup` (`form.acquisition_cost`) when `can_use_pallets=False`. Preserve stored `pallet`, `provider`, and `acquisition_cost` values inside `ProductUpdateForm.clean()` when hidden so upgrades/downgrades are lossless.
   - **Notes Tab (`inventory/views.py`, `product_detail.html`):** Expose `can_use_team = has_feature(org, "team_assistants")`; hide the Manager dual switcher and `#panelAskDoubt` when `False` (rendering `#panelDirectNote` directly), and gate `product_add_clarification_view` behind `_require_feature(request, org, "team_assistants", ...)` while leaving `product_add_direct_clarification_view` open.
2. **Module 2 (`channels-storefront-and-token-visibility`):**
   - **Channels Storefront Gating (`inventory/views.py`, `inventory/forms.py`, `product_detail.html`):** Expose `can_use_storefront = has_feature(org, "public_storefront")`. Hide Storefront Preview link, Storefront Category (`category`), Visible in Storefront (`is_public`), Featured (`is_featured`), `public_reference`, and Views/WhatsApp/Platform Clicks counters when `False`. Render **Condition State** + **Reserved (⏳)** side-by-side (`sm:grid-cols-2`) with `<input type="hidden" name="reserved_condition_controls_present" value="1">`, and preserve `category`/`is_public`/`is_featured` inside `ProductUpdateForm.clean()`.
   - **Superuser-Only Token Telemetry (`inventory/views.py`, `product_detail.html`):** Gate `#clauseGuardTokenSavings` in `product_detail.html` and the `"· %(saved)s%% tokens saved"` portion of `verify_compliance_view`'s flash message strictly behind `request.user.is_superuser`.


---

## Sub-Phase 60M: SaaS Landing "Ready-to-Publish Under Your Control" Positioning (`saas_feature_flags_mvp`)

### Overview
Apply the refined positioning agreed in [`docs/ideas/saas-ready-to-sell-positioning.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/saas_feature_flags_mvp/docs/ideas/saas-ready-to-sell-positioning.md) (`1 + 2 + 6`) across `inventory/templates/saas/landing.html`, `inventory/views_saas.py` (`BASE_STARTER_FEATURE_LABELS`), `locale/es/LC_MESSAGES/django.po`, and regression tests with zero DB migrations and zero `storefront/` changes.


---

## Sub-Phase 60N: SaaS Meta Pixel Controls & Landing Funnel Events (`saas_feature_flags_mvp`)

### Overview
Execute the two-module Phase 60N capability map (`meta-pixel-config` → `meta-pixel-landing-events`) per [`docs/prds/PRD-saas-meta-pixel-controls-and-events.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/saas_feature_flags_mvp/docs/prds/PRD-saas-meta-pixel-controls-and-events.md). Follows `AGENTS.md` non-destructive rules (`APP_MODE=storefront` always suppresses Meta Pixel before hitting DB; zero `storefront/` modifications).

### Architecture & Design Decisions
1. **Module 1 (`meta-pixel-config`):**
   - **Settings & `.env` Fallback (`config/settings.py`, `.env.example`):** Add `META_PIXEL_ENABLED = os.getenv('META_PIXEL_ENABLED', 'True').lower() in ('true', '1', 't', 'yes')` alongside numeric-validated `META_PIXEL_ID`.
   - **Database Singleton (`inventory/models.py`, Migration `0039`):** Add `PlatformAnalyticsSettings` (`singleton_key` unique default `"default"`, `meta_pixel_id` validated via `RegexValidator(r"^$|^[0-9]{5,25}$")`, `meta_pixel_enabled_override` nullable `BooleanField(null=True, blank=True, default=None)`, `updated_by`, `updated_at`), with classmethod `get_solo()`. Register in `manager_admin_site` (`inventory/admin.py`).
   - **Cached Resolution & Cache Invalidation (`inventory/services/marketing_service.py`):**
     - `sanitize_meta_pixel_id(raw)` strictly enforces `^[0-9]{5,25}$`.
     - `resolve_meta_pixel_config()` immediately returns inactive state when `IS_SAAS_MODE=False` (0 SQL queries), otherwise checks Django cache (`saas:meta_pixel_config:v1`) backed by `PlatformAnalyticsSettings.objects.filter(singleton_key="default").first()` plus fallback to `settings.META_PIXEL_ID` and `settings.META_PIXEL_ENABLED`.
     - `update_meta_pixel_settings(enabled, pixel_id, user)` & `reset_meta_pixel_settings_to_env(user)` update DB cleanly and call `invalidate_meta_pixel_cache()`. Register cache invalidation on `PlatformAnalyticsSettings` `save()`/`delete()`.
   - **Context & Platform Control Plane UI (`inventory/context_processors.py`, `inventory/views_platform_admin.py`, `inventory/urls.py`, `platform_admin/dashboard.html`):**
     - Inject `META_PIXEL_ID` and `META_PIXEL_ENABLED` in `saas_context()`.
     - Add `@platform_admin_required` + `@require_POST` view `platform_admin_update_meta_pixel_view` at `/platform-admin/marketing/meta-pixel/` supporting save (`enabled` toggle + numeric `meta_pixel_id`) and reset-to-`.env` actions (`action=reset`).
     - Render `#platformMetaPixelStatusBadge` beside `#platformTurnstileStatusBadge` and add a compact OPPO A74-safe Meta Pixel configuration card on `/platform-admin/`.
2. **Module 2 (`meta-pixel-landing-events`):**
   - **Snippet Guard (`inventory/templates/saas/_meta_pixel.html`):** Update guard to `{% if IS_SAAS_MODE and META_PIXEL_ENABLED and META_PIXEL_ID %}`. Preserve `PageView` + one-shot `CompleteRegistration` (with `{ status: true }`), expose `window.RP_META_PIXEL_ACTIVE = true;` or call `window.fbq` directly via a guarded helper inside `landing.html`.
   - **Deduplicated SaaS Landing Funnel Events (`inventory/templates/saas/landing.html`):**
     - Add `data-meta-cta="..."` attributes on signup CTAs (`#navStartFreeBtn`, `#ctaStartFree`, and Free/Pro/Team card `#registro` links).
     - `ViewContent`: fires once per page load on `#tabMockupAi` interaction, `#volumeModeTabs` selection, or `#planes` entering viewport (`IntersectionObserver`, threshold `0.25`) — payload `{ content_name: 'saas_landing_value', content_category: source }` (no PII).
     - `Lead`: fires once per page load on any `[data-meta-cta]` click OR first `focusin` inside `#landingRegisterForm` (or `submit` fallback if neither fired yet) — payload `{ content_name: source }` (no PII).
     - Never fires if `typeof fbq !== 'function'`.
3. **Localization, Tests, Audit & Release Gates:**
   - Add Spanish translations to `locale/es/LC_MESSAGES/django.po` (`compile_locales`), create `tests/test_meta_pixel.py`, update `CHANGELOG.md` and `tasks/todo.md`, pass all 5 CLI gates (`ruff`, `check`, `compile_locales`, `makemigrations --check --dry-run`, full `manage.py test`), and pass Tier 1 (`code-reviewer`) + Tier 2 (`browser` across `1440×900`, `390×844`, `360×800`, `320×711`).


---

## Sub-Phase 60O: SaaS Landing UX Refinements, Plan Comparison Matrix & Multi-Page Mobile Overflow Audit (`saas_landing_page_updates`)

### Overview
Execute Phase 60O per [`docs/prds/PRD-saas-landing-updates.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/saas_landing_page_updates/docs/prds/PRD-saas-landing-updates.md) with zero DB migrations and zero `storefront/` modifications.

### Architecture & Design Decisions
1. **Unified Plan Enabled vs. Disabled Feature Checklists (`inventory/views_saas.py`, `inventory/templates/saas/landing.html`):**
   - Define `PREVIEW_PRO_ENABLED_FLAGS` (`{"ai_pricing", "ai_policy_analyzer", "marketplace_sync", "push_notifications"}`) and `PREVIEW_TEAM_ENABLED_FLAGS` (all 7 non-internal `FEATURE_FLAG_META` keys excluding `public_storefront`), plus `_build_plan_feature_rows()`.
   - Attach `plan.feature_rows` (ordered `BASE_STARTER_FEATURE_LABELS` + non-internal `FEATURE_FLAG_META` rows with `key`, `label`, `enabled`) to every dynamic plan in `_annotate_landing_plan()` (preserving `enabled_feature_labels` and `base_feature_labels` for backward compatibility) and attach `preview_pro_feature_rows` / `preview_team_feature_rows` in `_build_landing_context()`.
   - Render the identical checklist structure across dynamic DB plan cards and launch-phase Pro/Team preview cards with `✓` enabled vs. `✕` disabled (WCAG AA `>= 4.5:1` muted `#4A5568`) and `sr-only` localized `"Included:"` / `"Not included:"` labels.
2. **Hero Mockup, Anti-Bot Copy & Mobile Volume Visibility (`inventory/templates/saas/landing.html`):**
   - Simplify `#heroPhoneMockup` to show **Before → After AI** directly (removing `#tabMockupInventory`, `#tabMockupAi`, `#mockupPanelInventory`, and dead mockup tab-switching JS).
   - Update Hero `<h1>`, Hero trust micro-copy, and Step 3 cues in-place to highlight zero-bot, block-safe publishing without adding text volume.
   - Add `hidden md:block` to `<section id="volumeGrowthSection">` so it is hidden below `768px`.
3. **Multi-Page Mobile Overflow Audit (`390×844`, `360×800`, `320×711`, EN & ES):**
   - Add automated Playwright sweep (`tests/test_mobile_overflow_audit.py`) across all public SaaS/auth routes (`/`, `/register/`, `/login/`, `/verify-email/pending/`, `/password-reset/`, `/privacy/`, `/terms/`) and core authenticated workspace routes (`/dashboard/`, `/intake/`, `/products/<pk>/`, `/pallets/`, `/account/`, `/platform-admin/`, `/platform-admin/plans/`) checking `document.documentElement.scrollWidth <= document.documentElement.clientWidth`.
   - Fix every overflowing element in affected templates and verify 100% pass across all 3 mobile viewports in EN & ES.
4. **Localization, Tests, Changelog & Tier 2 Audit:**
   - Update `locale/es/LC_MESSAGES/django.po` (`compile_locales`), update/extend `tests/test_saas_auth.py` and `tests/test_mobile_overflow_audit.py`, update `CHANGELOG.md`, run all CLI gates (`ruff`, `check`, `compile_locales`, `makemigrations --check --dry-run`, full `manage.py test`), and execute `.agents/skills/post-impl-audit/SKILL.md` Tier 2 (`code-reviewer` + live `browser` across `1440×900`, `390×844`, `360×800`, `320×711`).


---

## Sub-Phase 60P: Simplified AI Listings UX & Subtle Visual Fuel Gauge (`saas_landing_page_updates`)

### Overview
Implement [`docs/prds/PRD-simplify-ai-credits.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/saas_landing_page_updates/docs/prds/PRD-simplify-ai-credits.md) on `saas_landing_page_updates` with zero backend metering changes, zero `/platform-admin/` credit control changes, and zero `storefront/` changes.

### Architecture & Design Decisions
1. **Derived Display Metrics & Data Migration (`entitlements_service.py`, Migration `0040`, `views_saas.py`):**
   - `compute_ai_listing_metrics()` derives `standard_listing_cost`, `estimated_monthly_ai_listings`, `estimated_remaining_ai_listings`, `ai_capacity_percent`, and `ai_capacity_level` (`healthy`, `low`, `exhausted`, `unlimited`).
   - `get_entitlement_snapshot()` merges these keys + `current_period_end` without changing existing credit balance/weight keys.
   - `DEFAULT_PLANS_SPEC["free-trial"]` + idempotent Migration `0040` replace `"100 monthly AI credits"` / `"100 créditos de IA al mes"` with `"up to ~50 AI listings per month"` / `"hasta ~50 anuncios con IA al mes"`.
2. **Landing & Signup (`landing.html`, `register.html`):**
   - Remove the 3-column *Credit Math* strip; replace `"credits"`/`"cr"` across Hero, `#heroPhoneMockup`, Step 1, `#volumeGrowthSection`, Plan `<dl>`, FAQ #2, and `register.html` with `AI listings / month` / `anuncios con IA / mes`.
3. **Calm Workspace Fuel Gauge (`base.html`, `dashboard.html`, `intake.html`, `account.html`, `product_detail.html`, `entitlement_denied.html`):**
   - Hide `#navAiCapacityAlert` in sticky navbar above `20%` remaining; surface amber/rose warning pill at `low`/`exhausted`.
   - Remove `#intakeCreditCostPill` and its JS ticker from `intake.html`.
   - Render `#dashboardAiGauge` (`%` visual bar) on `/dashboard/`, `#accountAiCapacityCard` (`%`, `~listings`, bar, reset date, Fair Use note) on `/account/`, `Deep AI` cue on Web Research in `product_detail.html`, and unlimited-manual-editing reassurance on `entitlement_denied.html`.

---

### Uniform Landing Plan Cards Refinement (`uniform-plan-cards`)
- Fold `active products` and `AI listings / month` into 2 bold capacity bullets at the top of `feature_rows` (qualitative copy on Coming Soon Pro/Team previews), remove the DB-only `<dl>` table from `landing.html`, align price (`min-h-[40px]`) and desktop description (`md:min-h-[60px]`) slots across all 3 cards, order feature flags canonically (`LANDING_FEATURE_ORDER`), and partition enabled (`✓`) rows above a dashed hairline divider (`starts_unavailable_group`) with all unavailable (`✕`) rows grouped at the bottom.

---

## Phase 60Q: SaaS Google Analytics (GA4) Admin Controls & Landing Tracking

### Overview
Implement [`docs/prds/PRD-saas-google-analytics.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/saas_landing_page_updates/docs/prds/PRD-saas-google-analytics.md) on `feat/saas-google-analytics` with strict SaaS-only isolation (`IS_SAAS_MODE=True`), shared singleton DB persistence (`PlatformAnalyticsSettings`), `.env` fallback (`GA4_ENABLED`, `GA4_MEASUREMENT_ID`), and full acquisition funnel parity across `/platform-admin/`, `/`, `/register/`, and `/verify-email/pending/`.

### Implementation Sequence
1. **Domain Model, Migration, Settings, Service & Admin (`config/settings.py`, `.env.example`, `inventory/models.py`, Migration `0041`, `inventory/services/marketing_service.py`, `inventory/admin.py`):**
   - Add `GA4_ENABLED` + sanitized `GA4_MEASUREMENT_ID` (`^G-[A-Z0-9]{6,20}$`), extend `PlatformAnalyticsSettings` with `ga4_enabled_override` and `ga4_measurement_id` (uppercase normalized in `clean()`/`save()`), reuse the single `META_PIXEL_CONFIG_CACHE_KEY` snapshot for `resolve_ga4_config()` (0 DB queries when `IS_SAAS_MODE=False`), add independent `update_ga4_settings()` / `reset_ga4_settings_to_env()`, and expose fields in `PlatformAnalyticsSettingsAdmin`.
2. **Context Processor, View & Routing (`inventory/context_processors.py`, `inventory/views_platform_admin.py`, `inventory/urls.py`):**
   - Expose `GA4_MEASUREMENT_ID` and `GA4_ENABLED` in `saas_context()`, inject `ga4_config` into `platform_admin_dashboard_view`, and mount `POST /platform-admin/marketing/google-analytics/` (`@platform_admin_required`, `@require_POST`).
3. **Platform Admin UI, `gtag.js` Partial & Funnel Events (`platform_admin/dashboard.html`, `saas/_google_analytics.html`, `saas/landing.html`, `saas/register.html`, `saas/verify_email_pending.html`):**
   - Add `#platformGa4StatusBadge` and `#ga4ConfigSection` mirroring `#metaPixelConfigSection`, render `_google_analytics.html` across all 3 SaaS acquisition templates (`page_view` + one-shot `sign_up`), and dispatch deduplicated zero-PII `view_item` and `generate_lead` events in `saas/landing.html`.
4. **Translations, Tests, Changelog & Tier 2 Audit (`locale/es/LC_MESSAGES/django.po`, `tests/test_google_analytics.py`, `CHANGELOG.md`, `tasks/todo.md`):**
   - Add comprehensive unit, permission, isolation (`assertNumQueries(0)`), and funnel tests, compile Spanish translations, pass all CLI gates, and complete Tier 2 live code + browser verification.

---

## Phase 60R: Unified Plan Quota Bar (Direction C — 67% Threshold)

### Overview
Implement [`docs/prds/PRD-unified-plan-quota-bar.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/saas_landing_page_updates/docs/prds/PRD-unified-plan-quota-bar.md) on `feat/unified-plan-quota-bar` with zero DB migrations, zero `/account/` changes, zero internal quota enforcement changes, and zero `storefront/` modifications.

### Implementation Sequence
1. **Derived Bottleneck Metrics (`inventory/services/entitlements_service.py`):**
   - Add `PLAN_QUOTA_NOTICE_THRESHOLD = 67`, `PLAN_QUOTA_LOW_THRESHOLD = 80`, and `compute_plan_quota_metrics()` computing `plan_quota_used_pct` (`max(products_used_pct, ai_used_pct)`), `plan_quota_products_used_pct`, `plan_quota_ai_used_pct`, `plan_quota_bottleneck` (`products | ai | both | None`), `plan_quota_level` (`normal | notice | low | exhausted | unlimited`), and `show_intake_quota_bar` (`>= 67%`).
   - Integrate into `get_entitlement_snapshot()` reusing the single active product count query (keeping 3 SQL queries total and retaining all pre-existing keys).
2. **Direction C Shared UI & Templates (`_plan_quota_bar.html`, `base.html`, `dashboard.html`, `intake.html`):**
   - Create OPPO A74-safe (`320×711` / `360×800`) clickable partial `_plan_quota_bar.html` linking to `/account/` (`compact` & `banner` variants, accessible `role="progressbar"`, bottleneck hints only at `>= 80%`, zero em-dashes, explicit `transition-colors`).
   - Remove `#navProductQuotaPill`, `#navAiCapacityAlert`, and `#mobileDrawerAiGauge` + mobile product pill from `base.html`.
   - Replace `#saasUsageStrip` / `#dashboardAiGauge` on `dashboard.html` with always-visible `#dashboardPlanQuotaBar`, and render `#intakePlanQuotaBar` on `intake.html` strictly when `show_intake_quota_bar` (`>= 67%`) is true.
3. **Localization, Tests, Changelog & Tier 2 Audit (`locale/es/LC_MESSAGES/django.po`, `tests/test_unified_plan_quota.py`, `tests/test_entitlements_credits.py`, `tests/test_mobile_overflow_audit.py`, `CHANGELOG.md`):**
   - Compile Spanish translations, add comprehensive unit/view/query-count tests, update existing navbar-pill assertions and Playwright mobile overflow checks, pass all CLI gates, and complete Tier 2 `code-reviewer` + live `browser` audit across `1440×900`, `390×844`, `360×800`, and `320×711`.

---

## Phase 60S: Keyword-Only Stage 1 Policy Check (Direction B)

### Overview
Implement [`docs/prds/PRD-keyword-stage1-policy-check.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/saas_landing_page_updates/docs/prds/PRD-keyword-stage1-policy-check.md) on `feat/keyword-stage1-policy-check` with zero extra Gemini calls/credits, zero `storefront/` modifications, strict prompt-injection fallback parity, and superuser-only keyword visibility.

### Implementation Sequence
1. **Domain Model, Migration & Admin (`inventory/models.py`, Migration `0042`, `inventory/admin.py`):**
   - Add `Product.ai_policy_keywords` (`JSONField(default=list, blank=True)`), track `_initial_ai_policy_keywords` in `Product.__init__` / `Product.save()`, and expose read-only in `ProductAdmin`.
2. **Service Layer (`inventory/services/compliance_service.py`, `inventory/services/ai_service.py`):**
   - Add `MAX_POLICY_KEYWORDS = 8`, `MAX_POLICY_KEYWORD_LENGTH = 60`, `sanitize_policy_keywords()`, keyword-only `evaluate_stage1_local(keywords=..., include_raw_note_on_keywords=...)`, `evaluate_stage1_local_for_product()` with `detect_prompt_injection_patterns()` fallback, and updated `_compute_product_text_hash()`.
   - Add `product_keywords: list[str]` to `IntakePreflightSchema` and `ProductListingSchema`, invert `/intake/` recognition so Stage 1 runs post-vision on canonical keywords rather than pre-vision `raw_note`, bake anti-colloquialism + restricted-trait rules into `PREFLIGHT_*_INSTRUCTION` and Pass 2 copywriting, and wire `prompt_firewall` safety nets cleanly.
3. **Forms, Views & Superuser-Only UI (`inventory/forms.py`, `inventory/views.py`, `intake.html`, `product_detail.html`):**
   - Wire hidden `ai_policy_keywords` on `ProductIntakeForm` & `intake.html`, refresh on `generate_ai_view`, and render read-only `#clauseGuardPolicyKeywords` / `#intakePolicyKeywordsDebug` strictly when `request.user.is_superuser=True`.
4. **Tests, Translations, Changelog & Tier 2 Audit (`tests/test_keyword_stage1_policy.py`, `tests/test_clauseguard_compliance.py`, `locale/es/LC_MESSAGES/django.po`, `CHANGELOG.md`):**
   - Compile Spanish translations, add comprehensive regression tests, pass all CLI quality gates, and complete Tier 2 `code-reviewer` + live `browser` verification across `1440×900`, `390×844`, `360×800`, and `320×711`.

---

## Phase 60T: Plan Feature Toggles & SaaS Landing Copy Alignment

### Overview
Implement [`docs/prds/PRD-plan-toggles-and-landing-copy.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/saas_landing_page_updates/docs/prds/PRD-plan-toggles-and-landing-copy.md) (`SPEC.md` item 77) on `feat/plan-toggles-and-landing-copy` with zero `storefront/` changes, preserving `prompt_firewall` protection and silent `ProductStatusLog` DB writes even when UI/plan flags are disabled.

### Implementation Sequence
1. **Domain Flags, Seed Rename & Migration (`inventory/models.py`, `inventory/services/entitlements_service.py`, `inventory/migrations/0043_plan_toggles_and_business_rename.py`):**
   - Register `initial_policy_check` and `product_audit_log` in `CANONICAL_FEATURE_FLAGS`, gate `Product.save()` Stage 1 evaluation when the org lacks `initial_policy_check`, update `DEFAULT_PLANS_SPEC` (`free-trial=False`, `solo-pro=True`, `shop-team` -> `"Business"` / `"Negocios"` with both `True`), and add idempotent Migration `0043`.
2. **Service & View Gating (`inventory/services/plan_service.py`, `inventory/services/ai_service.py`, `inventory/views.py`, `inventory/views_saas.py`):**
   - Register both flags in `FEATURE_FLAG_META` (exposed in `/platform-admin/plans/`, org overrides, `/account/`, excluded from public landing cards via `LANDING_EXCLUDED_FEATURE_FLAGS`), add `run_stage1_check` to AI intake/copywriting while keeping `prompt_firewall` active, remove `"push_notifications"` from `PREVIEW_PRO_ENABLED_FLAGS`, update `BASE_STARTER_FEATURE_LABELS` copy-paste label, and gate `intake_identify_view`, `dashboard_view`, `product_detail_view` (including conditional `status_logs` prefetch), and `generate_ai_view`.
3. **Templates & UI (`landing.html`, `dashboard.html`, `intake.html`, `product_detail.html`):**
   - Update Business/Negocios naming and replace all `"1-tap"` / `"one tap"` / `"un toque"` landing strings cleanly; hide dashboard/intake/detail compliance widgets when `can_use_compliance=False` (with safe JS fallback on `?tab=compliance`) and hide `#status-history-disclosure` when `can_use_product_audit_log=False`.
4. **Spanish Translations, Tests, Changelog & Tier 2 Audit (`locale/es/LC_MESSAGES/django.po`, `tests/test_plan_toggles_and_landing_copy.py`, `tests/test_ai_photo_limit_and_landing.py`, `tests/test_saas_auth.py`, `CHANGELOG.md`):**
   - Compile `.mo` catalog, pass all CLI quality gates (`APP_MODE=saas` and `storefront`), and complete Tier 2 `code-reviewer` + live `browser` critique across `1440×900`, `390×844`, `360×800`, and `320×711`.

---

## Phase 60U: SaaS Google Tag Manager Replacement & Public Funnel Tracking (`feat/saas-google-tag-manager`)

### Overview
Implement [`docs/prds/PRD-saas-google-tag-manager.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/saas_landing_page_updates/docs/prds/PRD-saas-google-tag-manager.md) (`SPEC.md` item 78) on `feat/saas-google-tag-manager`, replacing direct SaaS GA4 (`gtag.js`) with live-configurable Google Tag Manager (`GTM-XXXXXXX`) across all 6 public SaaS pages while keeping Meta Pixel and `storefront/` (`GTM-PGBXBVXJ`) completely isolated.

### Implementation Sequence
1. **Settings, Domain Model, Migration `0044` & Admin (`.env.example`, `config/settings.py`, `inventory/models.py`, Migration `0044`, `inventory/admin.py`):**
   - Replace `GA4_ENABLED`/`GA4_MEASUREMENT_ID` with `SAAS_GTM_ENABLED` & sanitized `SAAS_GTM_CONTAINER_ID` (`^GTM-[A-Z0-9]{4,20}$`), keeping `GTM_CONTAINER_ID` intact for storefront isolation.
   - Replace `ga4_enabled_override`/`ga4_measurement_id` on `PlatformAnalyticsSettings` with `gtm_enabled_override` and `gtm_container_id` via forward Migration `0044_platformanalyticssettings_gtm`, and expose them in `PlatformAnalyticsSettingsAdmin`.
2. **Service, Context Processor, View & Routing (`inventory/services/marketing_service.py`, `inventory/context_processors.py`, `inventory/views_platform_admin.py`, `inventory/urls.py`):**
   - Replace GA4 resolvers/mutators with `sanitize_gtm_container_id()`, `resolve_gtm_config()`, `update_gtm_settings()`, and `reset_gtm_settings_to_env()` (0 DB queries when `IS_SAAS_MODE=False`).
   - Expose `SAAS_GTM_CONTAINER_ID` / `SAAS_GTM_ENABLED` in `saas_context`, pass `gtm_config` to `/platform-admin/`, and replace `POST /platform-admin/marketing/google-analytics/` with `POST /platform-admin/marketing/google-tag-manager/` (`platform_admin_update_gtm`).
3. **Templates, 6-Page GTM Embeds & Zero-PII `dataLayer` (`_gtm_head.html`, `_gtm_body.html`, `base.html`, `landing.html`, `register.html`, `verify_email_pending.html`, `login.html`, `_legal_base.html`, `platform_admin/dashboard.html`):**
   - Remove `saas/_google_analytics.html`, add guarded `saas/_gtm_head.html` & `saas/_gtm_body.html` + `{% block extra_body_start %}` in `base.html`, mount across all 6 public SaaS routes, convert landing/signup funnel events to zero-PII `dataLayer.push(...)` (`view_item`, `generate_lead`, one-shot `sign_up`), and replace `#platformGa4StatusBadge`/`#ga4ConfigSection` with `#platformGtmStatusBadge`/`#gtmConfigSection`.
4. **Spanish Translations, Automated Tests, CI Sync & Changelog (`locale/es/LC_MESSAGES/django.po`, `tests/test_google_tag_manager.py`, `.github/workflows/ci.yml`, `CHANGELOG.md`):**
   - Translate GTM strings and compile `.mo`, replace `tests/test_google_analytics.py` with comprehensive `tests/test_google_tag_manager.py`, sync `ci.yml` (`Gate 3b-2b`, `Gate 6a`, `Gate 6b`), and pass all CLI quality gates.
5. **Tier 2 Post-Implementation Audit & Merge Readiness Packet (`.agents/skills/post-impl-audit/SKILL.md`):**
   - Complete fresh `code-reviewer` + live `browser` critique across `1440×900`, `390×844`, `360×800`, and `320×711` on `/`, `/register/`, `/login/`, `/privacy/`, `/terms/`, and `/platform-admin/`, resolve any findings, clean up audit artifacts, and present Merge Readiness Packet for user approval.

---

## Phase 60V: Subscriber Feedback — Email Reply-To Shortcut (`subscriber_feedback_feature`)

### Overview
Implement [`docs/prds/PRD-subscriber-feedback.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/subscriber_feedback_feature/docs/prds/PRD-subscriber-feedback.md) (`SPEC.md` item 79) on `subscriber_feedback_feature`, enabling any authenticated SaaS subscriber (Owner, Manager, or Assistant) to submit bug/friction/idea feedback from a lightweight native `<dialog>` with silent diagnostic context, DB-first persistence, `SAAS_SUPPORT_EMAIL` `Reply-To` email dispatch (plus Owner fallback contact), and `/platform-admin/feedback/` triage while staying completely hidden/disabled in `storefront` mode.

### Implementation Sequence
1. **Domain Model, Migration `0045` & Django Admin (`inventory/models.py`, `inventory/migrations/0045_subscriberfeedback.py`, `inventory/admin.py`):**
   - Add `FeedbackCategory` (`bug`, `friction`, `idea`), `FeedbackStatus` (`open`, `resolved`), and `SubscriberFeedback` with silent diagnostic snapshot fields, submitter contact snapshot, `email_sent` flag, `admin_notes`, resolution audit fields, and composite indexes (`idx_sub_feedback_status_dt`, `idx_sub_feedback_org_dt`).
   - Generate forward Migration `0045_subscriberfeedback` and register `SubscriberFeedbackAdmin` on `manager_admin_site`.
2. **Feedback Service (`inventory/services/feedback_service.py`):**
   - Implement `consume_feedback_rate_limit()` (`5 / 15 min` per user), `sanitize_page_url()`, `sanitize_viewport()`, `build_whatsapp_url()`, `resolve_owner_contact()`, `submit_subscriber_feedback()` (validating inputs, resolving server-side tenant/plan/role/commit/contact snapshot, persisting DB row *before* calling email dispatch), and `send_feedback_support_email()` targeting `settings.SAAS_SUPPORT_EMAIL` with `reply_to=[submitter_email]` and single-line header-safe subjects.
3. **Views & Routing (`inventory/views_feedback.py`, `inventory/views_platform_admin.py`, `inventory/urls.py`):**
   - Add `POST /api/feedback/` (`submit_feedback_view`, `@login_required`, `@require_POST`, `404` when `not IS_SAAS_MODE`, `429` on rate limit, `400` on validation error, `201` on success).
   - Add `GET /platform-admin/feedback/` (`platform_admin_feedback_list_view`, `@platform_admin_required`, single `.aggregate()` counts, bulk Owner contact lookup with 0 N+1 queries, `Paginator`), `POST /platform-admin/feedback/<int:feedback_id>/update/` (`platform_admin_feedback_update_view`), and `open_feedback_count` on `platform_admin_dashboard_view`.
4. **Templates & Mobile-First UI (`inventory/templates/inventory/base.html`, `inventory/templates/platform_admin/dashboard.html`, `inventory/templates/platform_admin/feedback_list.html`):**
   - Read `gemini-frontend-design` first.
   - Add SaaS-gated triggers (`#nav-feedback-btn`, `#mobile-link-feedback`, `#footer-feedback-btn`) and native `<dialog id="subscriberFeedbackModal">` in `base.html` (`text-base sm:text-sm`, 3 tap chips, live char count, async `fetch` POST, inline `role="alert"`/`role="status"` confirmation banner).
   - Add `💬 Feedback` header CTA + open badge to `platform_admin/dashboard.html` and build OPPO A74 `360×800` / `320×711` safe `platform_admin/feedback_list.html`.
5. **Bilingual Translations, Automated Tests, Changelog & Tier 2 Audit (`locale/es/LC_MESSAGES/django.po`, `tests/test_subscriber_feedback.py`, `CHANGELOG.md`):**
   - Add Spanish translations and run `compile_locales`, write `tests/test_subscriber_feedback.py`, update `CHANGELOG.md`, pass all CLI quality gates (`ruff`, `check`, `makemigrations --check --dry-run`, `compile_locales`, full `manage.py test`), and complete Tier 2 `post-impl-audit` (`code-reviewer` + 4-viewport live `browser` critique) before requesting merge approval.

---

## Phase 61: Stripe Subscriptions, Basic Free Trials, Internal Plan Migration & Sandbox Billing Test Bench (Wave 1) (`stripe_subscription_trials_setup`)

### Overview
Implement [`docs/prds/PRD-stripe-subscriptions-wave1.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/stripe_subscription_trials_setup/docs/prds/PRD-stripe-subscriptions-wave1.md) (`SPEC.md` item 80) on `stripe_subscription_trials_setup` (branched on top of `simplify_saas_landing_page`), delivering self-service Stripe-hosted Checkout subscriptions, a parameterized card-upfront **Basic (€9.90/mo + 21% IVA)** 14-day trial with 20 non-recharging trial AI credits, repeat-trial email-hash anti-abuse (`TrialRedemption`), idempotent webhook lifecycle (`StripeWebhookEvent`), a `PENDING_CHECKOUT` onboarding gate, standalone Platform Admin **Migrate Workspaces**, and a Sandbox-locked `/platform-admin/billing-lab/` Test Bench—while remaining completely disabled in `APP_MODE=storefront` with zero `storefront/` edits.

### Architecture Seams & Implementation Sequence
1. **Dependencies & Config Seam (`requirements.txt`, `config/settings.py`, `.env.example`):**
   - Add `stripe>=11.0.0,<15.0.0` (exact pin verified against PyPI / environment install) and expose `STRIPE_SECRET_KEY`, `STRIPE_PUBLISHABLE_KEY`, `STRIPE_WEBHOOK_SECRET`, `STRIPE_IVA_TAX_RATE_ID`, and `STRIPE_PORTAL_CONFIGURATION_ID` in `config/settings.py` + `.env.example`.
2. **Domain Schema, Migration `0047` & Django Admin (`inventory/models.py`, `inventory/migrations/0047_stripe_subscriptions_and_trials.py`, `inventory/admin.py`):**
   - Extend `Plan` (`trial_period_days`, `trial_ai_credits`, `stripe_coupon_id`, `promo_badge_en`, `promo_badge_es`), `SubscriptionStatus` (`PENDING_CHECKOUT`), and `Subscription` (`trial_end`, `cancel_at_period_end`, `has_used_trial`, `last_paid_invoice_id`).
   - Add `TrialRedemption` (permanent `email_hash` ledger) and `StripeWebhookEvent` (`event_id` unique, `StripeWebhookStatus`, sanitized `payload_summary`, composite index `idx_stripe_evt_status_dt`).
   - Migration `0047` grandfathers `free-trial` (`is_default=False, is_public=False`, zero credit recharge) and creates/seeds paid `basic` (`€9.90/mo`, `trial_period_days=14`, `trial_ai_credits=20`, `is_default=True, is_active=True, is_public=True`).
   - Register `TrialRedemptionAdmin` and `StripeWebhookEventAdmin` on `manager_admin_site`.
3. **Plan Service, Standalone Migration & Entitlements (`inventory/services/plan_service.py`, `inventory/services/entitlements_service.py`):**
   - Support new trial & offer fields in `create_plan()` / `update_plan()` / `clone_plan()`.
   - Add `migrate_plan_workspaces()` (non-disabling source plan, optional credit sync, hard guard against silent local-only overwrites of active `billing_provider=STRIPE` subscriptions unless explicitly detached).
   - Update `DEFAULT_PLANS_SPEC` and `get_or_create_subscription()` / `get_entitlement_snapshot()` for `basic`, `PENDING_CHECKOUT` (0 credits), `trial_end`, `cancel_at_period_end`, and `has_used_trial`.
4. **Stripe Billing, Anti-Abuse & Idempotent Webhooks (`inventory/services/stripe_service.py`):**
   - Canonical email normalization (`canonicalize_email`, `hash_trial_email`), `is_trial_eligible()`, `record_trial_redemption()`.
   - `create_checkout_session()` (card upfront, 21% IVA `default_tax_rates`, `billing_address_collection="required"`, `tax_id_collection={"enabled": True}`, mutually exclusive `discounts` coupon vs. `allow_promotion_codes=True`, bilingual `locale`).
   - `create_portal_session()`, `sync_checkout_session()`, `verify_plans_against_stripe()`, and `process_stripe_webhook()` handling `checkout.session.completed`, `invoice.paid` (with €0 trial-invoice guard + `last_paid_invoice_id` idempotency), `invoice.payment_failed`, `customer.subscription.updated`, `customer.subscription.deleted`, and `customer.subscription.trial_will_end` reminder email.
5. **Views, `PENDING_CHECKOUT` Gate & Routing (`inventory/views_billing.py`, `inventory/views_saas.py`, `inventory/views.py`, `inventory/permissions.py`, `inventory/urls.py`):**
   - Public webhook `POST /webhooks/stripe/` (`@csrf_exempt`, `@require_POST`, `404` when `not IS_SAAS_MODE`).
   - Subscriber routes `/billing/subscribe/`, `POST /billing/checkout/`, `/billing/success/`, `POST /billing/portal/`.
   - Registration (`register_view`) provisions `PENDING_CHECKOUT` + `0` AI credits when `default_plan.monthly_price_eur > 0`, and workspace gate redirects `PENDING_CHECKOUT` tenants on operational views to `/billing/subscribe/` (HTTP `402` JSON on AI endpoints).
6. **Platform Admin & Subscriber UI (`views_platform_plans.py`, `views_platform_billing.py`, templates):**
   - Read `gemini-frontend-design` before editing templates.
   - Extend `plan_form.html` & `plans_list.html` with trial/offer fields (`|unlocalize`) and standalone `<dialog id="migratePlanModal">`.
   - Build `platform_admin/billing_lab.html` (`/platform-admin/billing-lab/`) with `SANDBOX` vs. `LIVE` indicator, readiness checks, Stripe Price/Coupon parity verifier, `sk_test_`-locked scratch Checkout/Portal/Reset tools, and Webhook Inspector.
   - Build `saas/billing_subscribe.html` and update `landing.html`, `register.html`, `account.html`, `_paywall_modal.html`, and `base.html` with `+ 21% IVA` disclosures, offer badges, repeat-trial notices, trial countdown banner, and Customer Portal controls—all OPPO A74 `360×800` & `320×711` compliant.
7. **Localization, Comprehensive Tests, Changelog & Tier 2 Post-Impl Audit:**
   - Complete `locale/es/LC_MESSAGES/django.po` + `compile_locales`, author `tests/test_stripe_billing.py`, update any legacy `free-trial` test fixtures affected by `basic` default plan, update `CHANGELOG.md`, pass all CLI quality gates, and execute `.agents/skills/post-impl-audit/SKILL.md` Tier 2 before requesting merge approval.

---

## Phase 62 & 63: SaaS Auth Cloudflare Turnstile Completion & Early Trial Conversion (`feat/saas-turnstile-and-early-trial-conversion`)

### Overview
Implement [`docs/prds/CAPABILITY-MAP-saas-turnstile-and-early-trial.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/stripe_subscription_trials_setup/docs/prds/CAPABILITY-MAP-saas-turnstile-and-early-trial.md), [`docs/prds/PRD-saas-auth-turnstile.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/stripe_subscription_trials_setup/docs/prds/PRD-saas-auth-turnstile.md), and [`docs/prds/PRD-early-trial-conversion.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/stripe_subscription_trials_setup/docs/prds/PRD-early-trial-conversion.md) (`SPEC.md` items 81 & 82) with zero DB migrations and zero `storefront/` edits.

### Architecture Decisions & Vertical Slices
1. **Module 1 — `saas-auth-turnstile` (`Task 335`–`Task 336`):**
   - Add `TurnstileSetPasswordForm(SetPasswordForm)` (`turnstile_action = "password_reset_confirm"`, per-IP throttle `pw_reset_confirm:<ip>`, fail-closed `validate_form_turnstile()`) and `CustomPasswordResetConfirmView` wired at `reset/<uidb64>/<token>/`.
   - Embed Cloudflare Turnstile in `saas/password_reset_confirm.html`, add localized inline expired/error/timeout status + reset UI inside `inventory/_turnstile_widget.html`, and update `saas/privacy.html` to include account/password recovery.
2. **Module 2 — `early-trial-conversion` (`Task 337`–`Task 339`):**
   - Extract `_apply_paid_invoice_to_subscription()` in `inventory/services/stripe_service.py` shared between `_handle_invoice_paid` and `end_trial_and_pay_now(organization)` (`trial_end="now"`, `proration_behavior="none"`, `cancel_at_period_end=False`, draft `finalize_invoice()`, `pay()`, and `303` `hosted_invoice_url` redirect on 3DS/SCA `CardError` or `open` invoice) with strict `last_paid_invoice_id` idempotency.
   - Expose `can_end_trial_early` and `trial_credits_exhausted` in `entitlements_service.py`, add `@manager_required` `POST /billing/end-trial/` (`billing_end_trial_view`), and add Sandbox-only `POST /platform-admin/billing-lab/end-trial/` (`platform_admin_billing_test_end_trial_view`).
   - Build semantic `<dialog id="endTrialConfirmModal">` (`saas/_end_trial_modal.html`) with generic payment copy (zero `"Stripe"` wording to customers), upgrade `#accountTrialBanner` in `account.html`, replace `"Current Active Plan"` on active trials in `billing_subscribe.html`, surface trialing quota hints in `_plan_quota_bar.html` & `entitlement_denied.html`, and add `#endSandboxTrialBtn` in `platform_admin/billing_lab.html`.
3. **Localization, Tests, Changelog & Tier 2 Audit (`Task 340`–`Task 342`):**
   - Complete EN/ES translations in `locale/es/LC_MESSAGES/django.po` + `compile_locales`, add full unit + Playwright responsive tests (`1440×900`, `390×844`, `360×800`, `320×711`) in `tests/test_turnstile.py`, `tests/test_saas_auth.py`, `tests/test_stripe_billing.py`, and `tests/test_entitlements_credits.py`, update `CHANGELOG.md`, pass all 5 CLI quality gates, and execute Tier 2 `post-impl-audit` (`code-reviewer` + live bilingual 4-viewport `browser` audit).

### Dependency Graph
```text
Task 335 (TurnstileSetPasswordForm + CustomPasswordResetConfirmView + URL Wiring)
    └── Task 336 (Widget Expiry/Error UX + Privacy Copy + Auth Turnstile Tests)
            └── Checkpoint 62 (saas-auth-turnstile Verified)
                    └── Task 337 (Stripe end_trial_and_pay_now & Shared Idempotent Helper + Entitlements Flags)
                            └── Task 338 (Billing End-Trial View & Sandbox Billing Lab Test Trigger)
                                    └── Task 339 (Subscriber Confirmation Dialog, Trial-Exhausted Banners & Quota Cues)
                                            └── Task 340 (ES/EN Localization + Comprehensive Tests)
                                                    └── Task 341 (Changelog + Task Sign-Off + Full CLI Gates)
                                                            └── Task 342 (Tier 2 Audit & Merge Readiness Packet)
```

### Risks and Mitigations
| Risk | Impact | Mitigation |
|---|---|---|
| Synchronous `Invoice.pay()` AND webhook `invoice.paid` both fire for the same first invoice | High | Share `_apply_paid_invoice_to_subscription()` under `select_for_update()` guarded by `last_paid_invoice_id == invoice_id`. |
| EU 3DS/SCA `CardError` leaves trial ended without payment | High | Catch `(CardError, InvalidRequestError)`, re-retrieve invoice, redirect `303` to `hosted_invoice_url` without pre-granting monthly credits; retry path handles existing `open` invoice gracefully. |
| Turnstile widget callbacks break when multiple widgets or blocked external scripts occur | Med | Lookup sibling `.rp-turnstile-status` relative to widget element and guard JS handler registration with `window.__rpTurnstileHandlersBound`. |

### Open Questions
- None — all product, tax, credit, and Billing Lab decisions confirmed by the user.
