# Task List: Secondhand Inventory & Staging App

## Phase 1: Foundation & Domain Layer

### Task 1: Environment Setup & Project Scaffolding
**Description:** Initialize the Python virtual environment, install required dependencies (`Django`, `pillow`, `google-genai`, `python-dotenv`, `ruff`), and scaffold the base Django project configuration with media/static settings.
**Acceptance criteria:**
- [x] Dependencies documented in `requirements.txt` and installed in `.venv`.
- [x] Django project initialized (`config/` and `manage.py`).
- [x] `settings.py` configured with `MEDIA_ROOT`, `MEDIA_URL`, `STATIC_URL`, templates, and `.env` loading.
- [x] `.env.example` created with placeholders for `SECRET_KEY`, `DEBUG`, and `GEMINI_API_KEY`.
**Verification:**
- [x] Command succeeds: `python manage.py check`
**Dependencies:** None
**Files likely touched:**
- `requirements.txt`
- `.env.example`
- `manage.py`
- `config/settings.py`
- `config/urls.py`
**Estimated scope:** Medium (3-5 files)

---

### Task 2: Domain Models, Migrations & Admin Registration
**Description:** Implement `Product` and `ProductImage` models according to the specification, create and apply migrations, and register them in Django Admin with list displays and image inlines.
**Acceptance criteria:**
- [x] `Product` model created with `raw_note`, `ai_title`, `ai_description`, `sale_price` (Decimal, €), `is_sold`, `sold_at`, and timestamps.
- [x] `ProductImage` model created with foreign key to `Product`, `image` field, `order`, and upload path.
- [x] Initial migrations created and applied to SQLite database.
- [x] Django Admin registered with `ProductAdmin` (including `ProductImageInline`).
**Verification:**
- [x] Command succeeds: `python manage.py makemigrations --check --dry-run`
- [x] Unit tests pass: `python manage.py test tests.test_models`
**Dependencies:** Task 1
**Files likely touched:**
- `inventory/models.py`
- `inventory/admin.py`
- `inventory/migrations/0001_initial.py`
- `tests/test_models.py`
**Estimated scope:** Medium (3-4 files)

---

### Task 3: Image Service for Pillow WebP Conversion & Validation
**Description:** Create `services/image_service.py` to handle automated image orientation correction, conversion to `.webp` with quality compression, and validation for size (<= 10MB) and quantity (<= 10).
**Acceptance criteria:**
- [x] `convert_to_webp(uploaded_file)` correctly strips EXIF orientation and exports a `.webp` `ContentFile`.
- [x] Uploaded image extensions and mime types validated.
- [x] Unit tests verify that JPEG/PNG uploads are converted to valid WebP format and saved.
**Verification:**
- [x] Unit tests pass: `python manage.py test tests.test_image_service`
**Dependencies:** Task 2
**Files likely touched:**
- `inventory/services/image_service.py`
- `tests/test_image_service.py`
**Estimated scope:** Small (2 files)

---

## Checkpoint 1: Foundation
- [x] `python manage.py check` reports no issues.
- [x] Migrations applied to SQLite database cleanly.
- [x] Model tests and image conversion tests pass.

---

## Phase 2: Authentication & Assistant Intake (Vertical Slice 1)

### Task 4: Authentication & Role Setup
**Description:** Set up authentication routes (login, logout) and helper decorators/mixins to differentiate between `assistants` (intake & catalog view) and `managers` (full staging, AI, pricing, and admin permissions).
**Acceptance criteria:**
- [x] Standard login/logout views and templates styled with Tailwind.
- [x] Role check utility (`is_manager`, `is_assistant`) or group definitions configured.
- [x] Automatic post-login redirection based on role (assistants to `/intake/`, managers to `/dashboard/`).
**Verification:**
- [x] Unit tests pass: `python manage.py test tests.test_auth`
**Dependencies:** Task 3
**Files likely touched:**
- `inventory/views/auth_views.py` (or `inventory/views.py`)
- `inventory/templates/registration/login.html`
- `inventory/templates/inventory/base.html`
- `tests/test_auth.py`
**Estimated scope:** Medium (3-4 files)

---

### Task 5: Mobile-First Product Intake Flow
**Description:** Implement `/intake/` route and template optimized for mobile phones, featuring multi-image capture, instant JavaScript client previews, raw notes input, and backend WebP image saving.
**Acceptance criteria:**
- [x] `ProductIntakeForm` accepts multiple image uploads and `raw_note`.
- [x] Clean, mobile-friendly interface with large buttons and responsive thumbnail preview grid.
- [x] Form submission converts images to `.webp` and creates `Product` + `ProductImage` records.
- [x] Success notification and quick reset for rapid back-to-back cataloging.
**Verification:**
- [x] Unit tests pass: `python manage.py test tests.test_intake`
- [x] Manual test: Upload 3 test images and raw note, verify WebP files saved in `media/products/`.
**Dependencies:** Task 4
**Files likely touched:**
- `inventory/forms.py`
- `inventory/views.py`
- `inventory/templates/inventory/intake.html`
- `tests/test_intake.py`
**Estimated scope:** Medium (4 files)

---

## Checkpoint 2: Intake Slice
- [x] Assistant can log in and submit photos + notes from `/intake/`.
- [x] Uploaded photos are stored as `.webp` on disk.
- [x] Tests for auth and intake pass.

---

## Phase 3: Manager Dashboard & Photo ZIP Bundle (Vertical Slice 2)

### Task 6: Manager Catalog Dashboard
**Description:** Create the main catalog dashboard (`/` or `/dashboard/`) with search, filter tabs (`All`, `Active`, `Sold`), and responsive product summary cards displaying primary photo, title/raw note preview, price in `€`, and status badges.
**Acceptance criteria:**
- [x] Dashboard displays grid of products with primary thumbnail, date, notes/title, price, and status.
- [x] Filter by status (`all`, `active`, `sold`) and search query filtering by notes/title.
- [x] Quick link to product staging detail page and mobile intake.
**Verification:**
- [x] Unit tests pass: `python manage.py test tests.test_dashboard`
**Dependencies:** Task 5
**Files likely touched:**
- `inventory/views.py`
- `inventory/templates/inventory/dashboard.html`
- `tests/test_dashboard.py`
**Estimated scope:** Small to Medium (3 files)

---

### Task 7: Product Detail Staging View & In-Memory ZIP Download
**Description:** Build the product staging detail view (`/products/<pk>/`) with photo gallery and implement a streaming ZIP download endpoint to package all product `.webp` images into a single download.
**Acceptance criteria:**
- [x] Staging page displays full image gallery, preserved raw field notes, and current status.
- [x] "Download Photos (.ZIP)" button calls `/products/<pk>/download-zip/` and returns an in-memory `.zip` containing all images named `product_<id>_img_<index>.webp`.
- [x] Access restricted to authenticated users.
**Verification:**
- [x] Unit tests pass: `python manage.py test tests.test_zip_download`
**Dependencies:** Task 6
**Files likely touched:**
- `inventory/views.py`
- `inventory/templates/inventory/product_detail.html`
- `tests/test_zip_download.py`
**Estimated scope:** Medium (3 files)

---

## Checkpoint 3: Catalog & Asset Management Slice
- [x] Dashboard displays catalog accurately with working search and status filters.
- [x] Staging detail view shows gallery and preserved raw notes.
- [x] ZIP download returns a valid ZIP archive of all `.webp` images.

---

## Phase 4: Gemini Multimodal AI & Sales Tracking (Vertical Slice 3)

### Task 8: Gemini Multimodal Vision Service
**Description:** Implement `services/ai_service.py` to send product photos and raw notes to Google Gemini Flash, requesting structured JSON containing an SEO-friendly marketplace title and sales description.
**Acceptance criteria:**
- [x] `generate_product_listing(product)` builds multimodal prompt with image bytes and `product.raw_note`.
- [x] Uses Gemini structured JSON output schema (`title`, `description`).
- [x] Gracefully handles missing API keys, network failures, or unparseable responses with clear errors.
- [x] Unit tests with mocked Gemini responses verify prompt construction and error handling.
**Verification:**
- [x] Unit tests pass: `python manage.py test tests.test_ai_service`
**Dependencies:** Task 7
**Files likely touched:**
- `inventory/services/ai_service.py`
- `tests/test_ai_service.py`
**Estimated scope:** Small to Medium (2-3 files)


---

### Task 9: AI Generation UI, One-Click Copy & Sales Tracking
**Description:** Wire up the "Generate AI Listing" button on the staging page, provide one-click copy buttons for title and description, and add controls to update `sale_price` (in `€`) and toggle `is_sold`.
**Acceptance criteria:**
- [x] "Generate AI Listing" button invokes the AI service and populates `ai_title` and `ai_description` (without altering `raw_note`).
- [x] One-click "Copy Title" and "Copy Description" buttons with visual feedback ("Copied!").
- [x] Sales form allows updating `sale_price` and marking the item sold/unsold.
- [x] Marking as sold sets `is_sold=True` and records `sold_at` timestamp.
**Verification:**
- [x] Full test suite passes: `python manage.py test`
- [x] Code formatting check passes: `ruff check .`
**Dependencies:** Task 8
**Files likely touched:**
- `inventory/views.py`
- `inventory/templates/inventory/product_detail.html`
- `inventory/static/js/staging.js`
- `tests/test_views.py`
**Estimated scope:** Medium (4 files)

---

## Checkpoint 4: Complete End-to-End Workflow
- [x] All unit and integration tests pass (`python manage.py test`).
- [x] Complete flow verified:
  1. Assistant uploads photos and raw note via mobile intake.
  2. Manager views item in dashboard and opens staging view.
  3. Manager generates AI listing, copies title/description, and downloads photo ZIP.
  4. Manager enters sale price in `€` and marks item as sold.

---

## Phase 5: Multi-Language (i18n) Support

### Task 10: Django i18n Configuration & Windows-Friendly PO/MO Compiler
**Description:** Configure Django i18n settings (add `LocaleMiddleware`, `LANGUAGES`, `LOCALE_PATHS`, `USE_I18N = True`), add `polib` to `requirements.txt`, install it, configure `set_language` URL, and implement a custom `compile_locales` management command using `polib` to compile `.po` files to `.mo` on Windows without GNU gettext binaries.
**Acceptance criteria:**
- [x] `polib` added to `requirements.txt` and installed in `.venv`.
- [x] `config/settings.py` configured with `LocaleMiddleware`, `LANGUAGES = [('en', 'English'), ('es', 'Spanish')]`, `LANGUAGE_CODE = 'en'`, `LOCALE_PATHS = [BASE_DIR / 'locale']`.
- [x] `config/urls.py` includes `path('i18n/', include('django.conf.urls.i18n'))`.
- [x] `inventory/management/commands/compile_locales.py` created and tested to compile `.po` into `.mo`.
**Verification:**
- [x] Command succeeds: `python manage.py check`
- [x] Command succeeds: `python manage.py compile_locales`
**Dependencies:** Task 9
**Files likely touched:**
- `requirements.txt`
- `config/settings.py`
- `config/urls.py`
- `inventory/management/commands/compile_locales.py`
**Estimated scope:** Medium (4 files)

---

### Task 11: UI Translation Coverage (Templates, Forms, Views, Navbar Switcher & Spanish Catalog)
**Description:** Mark all static UI strings in templates, forms, models, and views with gettext hooks. Add an accessible manual language toggle in the navbar. Create `locale/es/LC_MESSAGES/django.po` with complete, accurate Spanish translations for all marked strings, and compile to `django.mo`.
**Acceptance criteria:**
- [x] Templates (`base.html`, `login.html`, `intake.html`, `dashboard.html`, `product_detail.html`) use `{% load i18n %}` and `{% trans %}` / `{% blocktrans %}`.
- [x] Navigation header contains a clean language switcher toggle (`[🇬🇧 EN | 🇪🇸 ES]`).
- [x] Form labels, help texts, validation error messages, and flash notifications wrapped with `gettext_lazy` / `gettext`.
- [x] Complete Spanish catalog written in `locale/es/LC_MESSAGES/django.po` and compiled to binary `django.mo`.
**Verification:**
- [x] Command succeeds: `python manage.py compile_locales`
**Dependencies:** Task 10
**Files likely touched:**
- `inventory/templates/inventory/base.html`
- `inventory/templates/inventory/intake.html`
- `inventory/templates/inventory/dashboard.html`
- `inventory/templates/inventory/product_detail.html`
- `inventory/templates/registration/login.html`
- `inventory/forms.py`
- `inventory/views.py`
- `locale/es/LC_MESSAGES/django.po`
**Estimated scope:** Large (8 files)

---

### Task 12: Localized Gemini AI Prompting & i18n Automated Testing
**Description:** Update `services/ai_service.py` to adapt its system instructions to the active user language (generating Spanish title & description when in Spanish session), and create a comprehensive automated test suite `tests/test_i18n.py`.
**Acceptance criteria:**
- [x] `generate_product_listing(product, language=...)` adapts system prompt to output Spanish listing copy when `language == 'es'`.
- [x] `tests/test_i18n.py` validates:
  - Browser sending `Accept-Language: es` receives Spanish UI on login, intake, dashboard, and detail pages.
  - Browser sending `Accept-Language: en` or other languages falls back cleanly to English.
  - Form validation errors and flash messages render in the expected language.
  - Manual switcher sets language cookie and overrides browser header.
  - AI prompt language selection works correctly.
- [x] All 39 existing tests plus all new i18n tests pass (51 total tests).
- [x] Code formatting check passes: `ruff check .`
**Verification:**
- [x] Unit tests pass: `python manage.py test tests.test_i18n`
- [x] Full test suite passes: `python manage.py test`
- [x] Linter passes: `ruff check .`
**Dependencies:** Task 11
**Files likely touched:**
- `inventory/services/ai_service.py`
- `tests/test_ai_service.py`
- `tests/test_i18n.py`
**Estimated scope:** Medium (3 files)

---

## Checkpoint 5: Multi-Language Verification
- [x] All unit and integration tests pass (`python manage.py test`).
- [x] Code passes `ruff check .`.
- [x] Browser language detection and manual language switcher verified end-to-end.

---

## Phase 6: Oracle Cloud Infrastructure Object Storage Integration

### Task 13: Dependency Installation & OCI Storage Backend Configuration
**Description:** Add `django-storages` and `boto3` to `requirements.txt`, install in `.venv`, configure `config/settings.py` with `STORAGES` dictionary pointing to OCI S3-compatible backend (or test fallback when unconfigured), and update `.env.example` with documented OCI environment variables (`OCI_STORAGE_ACCESS_KEY`, `OCI_STORAGE_SECRET_KEY`, `OCI_STORAGE_BUCKET_NAME`, `OCI_STORAGE_NAMESPACE`, `OCI_STORAGE_REGION`, `OCI_STORAGE_ENDPOINT_URL`).
**Acceptance criteria:**
- [x] `django-storages` and `boto3` added to `requirements.txt` and installed in `.venv`.
- [x] `config/settings.py` configures `STORAGES['default']` for OCI Object Storage when credentials are provided, with clean local/in-memory fallback when unconfigured or testing.
- [x] `.env.example` updated with OCI Object Storage configuration variables.
**Verification:**
- [x] Command succeeds: `python manage.py check`
**Dependencies:** Checkpoint 5
**Files likely touched:**
- `requirements.txt`
- `config/settings.py`
- `.env.example`
**Estimated scope:** Small (3 files)

---

### Task 14: In-Memory WebP Image Pipeline & Cloud Storage Integration
**Description:** Ensure that `inventory/services/image_service.py` processes WebP entirely in-memory using `io.BytesIO` / `ContentFile` so image saving directly streams to the configured storage backend. Ensure `ProductImage.image.url` generates cloud URLs. Ensure `product_download_zip_view` and `generate_product_listing` stream image bytes directly via `img_obj.image.open('rb')` without requiring local filesystem paths.
**Acceptance criteria:**
- [x] `process_and_convert_to_webp` converts and validates in-memory without creating temporary files on local disk.
- [x] `ProductImage.image` saves directly to the configured storage backend.
- [x] `product_download_zip_view` streams file bytes from cloud storage into the in-memory ZIP archive.
- [x] `ai_service.py` reads image bytes directly from cloud storage for Gemini Multimodal Vision analysis.
**Verification:**
- [x] Unit tests pass: `python manage.py test tests.test_image_service tests.test_zip_download`
**Dependencies:** Task 13
**Files likely touched:**
- `inventory/services/image_service.py`
- `inventory/views.py`
- `inventory/services/ai_service.py`
**Estimated scope:** Small (3 files)

---

### Task 15: Storage Integration Tests & Test Mocking
**Description:** Implement `tests/test_storage.py` validating that image uploads store files via the cloud storage backend, URL resolution builds the proper OCI endpoint, streaming ZIP and AI vision work with cloud-backed files, and no persistent files are written to local disk. Ensure all 51 existing tests continue passing without requiring live OCI credentials.
**Acceptance criteria:**
- [x] `tests/test_storage.py` tests OCI storage backend upload, retrieval, and URL generation.
- [x] Tests verify that `media/products/` remains empty after image creation.
- [x] All 51 existing tests plus new storage tests pass (57 total tests).
- [x] Linter passes: `ruff check .`.
**Verification:**
- [x] Unit tests pass: `python manage.py test tests.test_storage`
- [x] Full test suite passes: `python manage.py test`
- [x] Linter passes: `ruff check .`
**Dependencies:** Task 14
**Files likely touched:**
- `tests/test_storage.py`
**Estimated scope:** Small (1-2 files)

---

## Checkpoint 6: Oracle Object Storage Verification
- [x] All unit and integration tests pass (`python manage.py test`).
- [x] Code passes `ruff check .`.
- [x] Product images upload to OCI Object Storage bucket, leaving zero local disk files.

---

## Phase 7: Catalog Pagination & Multi-Field Search

### Task 16: Multi-Field Search Query & Date Parser Logic
**Description:** Implement robust multi-field search logic in `inventory/views.py` (or a dedicated `inventory/services/search_service.py` helper). The search must match across `ai_title`, `raw_note`, `ai_description`, and dynamically parse date inputs (ISO `YYYY-MM-DD`, slashed `DD/MM/YYYY`, `MM/DD/YYYY`, year-month `YYYY-MM`, and 4-digit year `YYYY`) to filter by `created_at__date` and `sold_at__date`.
**Acceptance criteria:**
- [x] Text search queries match `ai_title`, `raw_note`, and `ai_description`.
- [x] Date queries in `YYYY-MM-DD`, `DD/MM/YYYY`, `MM/DD/YYYY`, and `YYYY-MM` formats correctly match `created_at__date` and `sold_at__date`.
- [x] Non-date text queries do not raise parsing exceptions.
- [x] Query composition preserves existing status filtering (`all`, `active`, `sold`).
**Verification:**
- [x] Unit tests pass: `python manage.py test tests.test_pagination_search`
**Dependencies:** Checkpoint 6
**Files likely touched:**
- `inventory/views.py`
- `tests/test_pagination_search.py`
**Estimated scope:** Small (2 files)

---

### Task 17: Dashboard Server-Side Pagination & Query-Preserving UI Navigation
**Description:** Update `dashboard_view` in `inventory/views.py` to paginate catalog products at max 20 items per page (`PAGE_SIZE = 20`) using Django's `Paginator`. Update `inventory/templates/inventory/dashboard.html` to render products from `page_obj`, display a responsive pagination toolbar with Previous/Next buttons, item summary counter ("Showing X to Y of Z products"), and elided page numbering, ensuring that all navigation links preserve existing `q` and `status` query parameters.
**Acceptance criteria:**
- [x] Catalog listings cap at 20 products per page (`PAGE_SIZE = 20`).
- [x] Out-of-bounds or non-integer page requests fallback gracefully (`paginator.get_page`).
- [x] Template displays "Showing X to Y of Z products" summary count.
- [x] Previous and Next buttons render with appropriate disabled/active states.
- [x] Page links retain active search query and status filter in URL query strings.
- [x] Sourcing assistant `/intake/` recent uploads remains unpaginated (5 items).
**Verification:**
- [x] Visual verification and DOM structure inspection in browser.
- [x] Unit tests pass: `python manage.py test tests.test_pagination_search`
**Dependencies:** Task 16
**Files likely touched:**
- `inventory/views.py`
- `inventory/templates/inventory/dashboard.html`
**Estimated scope:** Medium (2 files)

---

### Task 18: i18n Translation & Comprehensive Unit/Integration Test Suite
**Description:** Update `locale/es/LC_MESSAGES/django.po` to provide natural Spanish translations for all new pagination and search labels (e.g. "Showing %(start)d to %(end)d of %(total)d products", "Previous", "Next", "Page %(current)d of %(total)d", search placeholder). Compile catalogs to `.mo` via `python manage.py compile_locales`. Implement full test suite in `tests/test_pagination_search.py` verifying pagination across multiple pages, boundary handling, date search, text search, combined filters, and Spanish rendering.
**Acceptance criteria:**
- [x] All new pagination strings marked with `{% trans %}` or `_()`.
- [x] Spanish translations added to `locale/es/LC_MESSAGES/django.po` and compiled to `django.mo`.
- [x] `tests/test_pagination_search.py` contains tests covering:
  - Catalog with >20 items paginating properly (page 1, page 2).
  - Out of range page numbers.
  - Search by title, raw note, description.
  - Search by date (ISO, European, Year-Month).
  - Combined search + status filter + pagination parameter preservation.
  - Spanish localized pagination UI rendering.
- [x] Full test suite passes: `python manage.py test`.
- [x] Linter passes: `ruff check .`.
**Verification:**
- [x] Command succeeds: `python manage.py compile_locales`
- [x] Full test suite passes: `python manage.py test`
- [x] Linter passes: `ruff check .`
**Dependencies:** Task 17
**Files likely touched:**
- `locale/es/LC_MESSAGES/django.po`
- `locale/es/LC_MESSAGES/django.mo`
- `tests/test_pagination_search.py`
**Estimated scope:** Medium (3 files)

---

## Checkpoint 7: Pagination & Search Verification
- [x] All unit and integration tests pass (`python manage.py test`).
- [x] Code passes `ruff check .`.
- [x] Catalog dashboard renders at max 20 items per page with query-preserving pagination links.
- [x] Multi-field search works for title, description, and date queries in English and Spanish.

---

## Phase 8: User Management & Django Admin Role Gating

### Task 19: Custom ManagerAdminSite & Role Gating
**Description:** Implement custom `ManagerAdminSite` subclassing `admin.AdminSite` in `inventory/admin.py` (or registering it in `config/urls.py`). Override `has_permission` to strictly enforce `is_manager(request.user)`. When an authenticated non-manager (such as an assistant) navigates to `/admin/`, return HTTP 403 Forbidden with a clear permission denied response. Customize admin branding headers (`site_header`, `site_title`, `index_title`).
**Acceptance criteria:**
- [x] Users in `managers` group or superusers can access `/admin/`.
- [x] Users in `assistants` group attempting to access `/admin/` receive HTTP 403 Forbidden.
- [x] Anonymous users accessing `/admin/` are directed to login.
- [x] Custom admin titles and headers are localized.
**Verification:**
- [x] Unit tests pass: `python manage.py test tests.test_admin_user_management`
**Dependencies:** Checkpoint 7
**Files likely touched:**
- `inventory/admin.py`
- `config/urls.py`
- `tests/test_admin_user_management.py`
**Estimated scope:** Small (3 files)

---

### Task 20: Enhanced CustomUserAdmin with Role Badges & Productivity Counts
**Description:** Customize `User` model administration in `inventory/admin.py` via `CustomUserAdmin` (inheriting from `django.contrib.auth.admin.UserAdmin`). Add `role_badge` column in `list_display`, `cataloged_items_count` column linking to items created by the user, custom role filter (`RoleListFilter`), automatic synchronization of `is_staff` when saving users (`save_model`), and quick admin actions to assign Assistant role, assign Manager role, and safely deactivate users (`is_active=False`).
**Acceptance criteria:**
- [x] User list displays role badges (`Superuser`, `Manager`, `Assistant`).
- [x] User list displays cataloged items count with optimized annotation query (no N+1).
- [x] Saving a user automatically sets `is_staff=True` if in `managers` and `is_staff=False` if only in `assistants`.
- [x] Admin actions `make_assistant`, `make_manager`, and `deactivate_users` execute properly.
- [x] Navigation bar admin link in `base.html` conditionally appears for managers (`can_manage` / `is_manager`).
**Verification:**
- [x] Unit tests pass: `python manage.py test tests.test_admin_user_management`
**Dependencies:** Task 19
**Files likely touched:**
- `inventory/admin.py`
- `inventory/templates/inventory/base.html`
- `tests/test_admin_user_management.py`
**Estimated scope:** Medium (3 files)

---

### Task 21: i18n Translations & Comprehensive Admin Test Suite
**Description:** Update `locale/es/LC_MESSAGES/django.po` to translate all custom admin role badges, column headers, action descriptions, and filter titles. Compile with `python manage.py compile_locales`. Implement full test suite in `tests/test_admin_user_management.py` verifying admin access gating (manager access, assistant 403, anonymous redirect), user creation, role assignment, deactivation, and catalog count display.
**Acceptance criteria:**
- [x] All new admin strings marked with `_()` and translated into Spanish in `django.po`.
- [x] `compile_locales` succeeds without error.
- [x] `tests/test_admin_user_management.py` covers:
  - Manager can log into admin.
  - Assistant gets 403 Forbidden on admin.
  - Role badges and cataloged counts rendered.
  - Actions `make_assistant`, `make_manager`, `deactivate_users` function properly.
  - Role synchronization on save.
- [x] Full test suite passes: `python manage.py test`.
- [x] Linter passes: `ruff check .`.
**Verification:**
- [x] Command succeeds: `python manage.py compile_locales`
- [x] Full test suite passes: `python manage.py test`
- [x] Linter passes: `ruff check .`
**Dependencies:** Task 20
**Files likely touched:**
- `locale/es/LC_MESSAGES/django.po`
- `locale/es/LC_MESSAGES/django.mo`
- `tests/test_admin_user_management.py`
**Estimated scope:** Medium (3 files)

---

## Checkpoint 8: User Management Verification
- [x] All unit and integration tests pass (`python manage.py test`).
- [x] Code passes `ruff check .`.
- [x] `/admin/` access is strictly gated to managers; assistants receive 403.
- [x] Custom user admin displays role badges, catalog counts, and handles role/deactivation actions.

---

## Phase 9: Dynamic AI Model & Prompt Configuration (Vertical Slice 6)

### Task 22: AIPromptConfiguration Domain Model, Migrations & Initial Seed
**Description:** Define the `AIPromptConfiguration` model in `inventory/models.py` with fields `language`, `model_name` (CharField default `"gemini-2.5-flash"`), `temperature` (FloatField default 0.3 with validators `0.0`–`1.0`), `system_instruction` (TextField), `is_active` (BooleanField default True), and audit timestamps. Implement custom `save()` logic enforcing Option A: saving an active config (`is_active=True`) automatically sets any other configuration for the same language to `is_active=False`. Generate schema migration and create data migration to seed the active defaults for Spanish and English.
**Acceptance criteria:**
- [x] `AIPromptConfiguration` model defined with all fields, validators, and localized verbose names.
- [x] Model `save()` method automatically deactivates other active configurations for the same language when `is_active=True`.
- [x] Schema migration generated and applied cleanly.
- [x] Data migration seeds active default records for `es` and `en` with current production prompts and model `gemini-2.5-flash`.
**Verification:**
- [x] Command succeeds: `python manage.py makemigrations --check --dry-run`
- [x] Command succeeds: `python manage.py migrate`
**Dependencies:** Checkpoint 8
**Files likely touched:**
- `inventory/models.py`
- `inventory/migrations/`
- `tests/test_models.py`
**Estimated scope:** Medium (3-4 files)

---

### Task 23: Django Admin Registration & Form Validation (AIPromptConfigurationAdmin)
**Description:** Register `AIPromptConfiguration` in `inventory/admin.py` under `ManagerAdminSite`. Provide structured fieldsets (`Model Parameters`, `Copywriting & Prompt Instructions`, `Status`), `list_display` (`language`, `model_name`, `temperature`, `is_active`, `updated_at`), list filters (`is_active`, `language`), search fields (`model_name`, `system_instruction`), and helpful admin guidance on how prompt instructions are safely embedded within the system output schema envelope.
**Acceptance criteria:**
- [x] `AIPromptConfigurationAdmin` registered on `admin.site` (which is `ManagerAdminSite`).
- [x] List view shows language, model name, temperature, active status, and updated timestamp.
- [x] Accessible strictly to managers; assistants denied via existing site permission gating.
- [x] Validation prevents temperature out of `[0.0, 1.0]`.
**Verification:**
- [x] Command succeeds: `python manage.py check`
- [x] Unit tests pass: `python manage.py test tests.test_admin_user_management`
**Dependencies:** Task 22
**Files likely touched:**
- `inventory/admin.py`
**Estimated scope:** Small (1 file)

---

### Task 24: AI Service Integration with Dynamic Lookup & Resilient Fallback
**Description:** Refactor `generate_product_listing(product, model_name=None, language="en")` in `inventory/services/ai_service.py` to dynamically fetch the active `AIPromptConfiguration` for the resolved language. If found, use configured `model_name` (unless explicitly overridden in kwargs), `temperature`, and `system_instruction`. If not found or if a database query error occurs, transparently fall back to hardcoded defaults without crashing. Merge user copywriting instructions into the immutable system envelope that injects `product.raw_note` and guarantees `ProductListingSchema` JSON output.
**Acceptance criteria:**
- [x] `generate_product_listing` dynamically queries `AIPromptConfiguration.objects.filter(language=..., is_active=True).first()`.
- [x] Passes dynamic model name to `client.models.generate_content(model=...)` and temperature to `types.GenerateContentConfig(temperature=...)`.
- [x] If no active DB record exists, seamlessly uses hardcoded defaults without raising exceptions.
- [x] Technical schema envelope and field note preservation remain completely intact.
**Verification:**
- [x] Unit tests pass: `python manage.py test tests.test_ai_service`
**Dependencies:** Task 22, Task 23
**Files likely touched:**
- `inventory/services/ai_service.py`
**Estimated scope:** Small (1-2 files)

---

### Task 25: i18n Translations & Comprehensive AI Configuration Test Suite
**Description:** Extract and translate all new user-facing and admin strings into Spanish in `locale/es/LC_MESSAGES/django.po` and compile catalogs with `python manage.py compile_locales`. Implement comprehensive automated tests in `tests/test_ai_service.py` and `tests/test_models.py` covering: dynamic model override, dynamic temperature forwarding, active config switching/demotion, empty/missing DB fallback, and admin access control. Ensure all repository checks pass.
**Acceptance criteria:**
- [x] All new model fields and admin labels translated in `django.po` and compiled to `django.mo`.
- [x] Unit tests verify:
  - Database config override for model, temperature, and instructions.
  - Automatic deactivation of existing configuration when a new one is set to active (Option A).
  - Resilient fallback to defaults when DB has no active configuration or raises an exception.
  - Temperature forwarded to GenAI config.
- [x] Full test suite passes: `python manage.py test`.
- [x] Linter passes: `ruff check .`.
**Verification:**
- [x] Command succeeds: `python manage.py compile_locales`
- [x] Full test suite passes: `python manage.py test`
- [x] Linter passes: `ruff check .`
**Dependencies:** Task 24
**Files likely touched:**
- `locale/es/LC_MESSAGES/django.po`
- `locale/es/LC_MESSAGES/django.mo`
- `tests/test_ai_service.py`
- `tests/test_models.py`
**Estimated scope:** Medium (3-4 files)

---

## Checkpoint 9: Dynamic AI Configuration Complete
- [x] All unit and integration tests pass (`python manage.py test`).
- [x] Code passes `ruff check .`.
- [x] Managers can configure Gemini model name, temperature, and prompt copy in `/admin/`.
- [x] Active config changes immediately reflect in listing generation.
- [x] Fallback ensures 100% resilience when database configuration is absent.

---

## Phase 10: Marketplace Sites & External Listing Links Tracking (Vertical Slice 7)

### Task 26: Marketplace Platforms & Listing Links Domain Models, Migrations & Initial Seed
**Description:** Implement `MarketplaceSite` (`name`, `slug`, `base_url`, `is_active`, `order`, timestamps) and `ProductListingLink` (`product`, `site`, `url`, `is_active`, timestamps) models in `inventory/models.py`. Configure unique constraint `(product, site)` on `ProductListingLink`, URL validation, ordering, and verbose names with `gettext_lazy`. Generate schema migration and create data migration seeding default platforms (Wallapop, Vinted, Milanuncios, eBay).
**Acceptance criteria:**
- [x] `MarketplaceSite` and `ProductListingLink` models created with required fields, constraints, and string representations.
- [x] Schema migration created and applied cleanly.
- [x] Data migration seeds active platforms: Wallapop (`https://es.wallapop.com`), Vinted (`https://www.vinted.es`), Milanuncios (`https://www.milanuncios.com`), and eBay (`https://www.ebay.es`).
**Verification:**
- [x] Command succeeds: `python manage.py makemigrations --check --dry-run`
- [x] Command succeeds: `python manage.py migrate`
**Dependencies:** Checkpoint 9
**Files likely touched:**
- `inventory/models.py`
- `inventory/migrations/`
**Estimated scope:** Medium (3-4 files)

---

### Task 27: Django Admin Integration (MarketplaceSiteAdmin & ProductListingLinkInline)
**Description:** Register `MarketplaceSite` in `inventory/admin.py` under `ManagerAdminSite`. Provide list display (`name`, `slug`, `base_url`, `is_active`, `order`, `links_count`), list editable (`is_active`, `order`), search fields (`name`, `slug`, `base_url`), and prepopulated slug from name. Register `ProductListingLinkInline` as a `TabularInline` in `ProductAdmin` to inspect and edit listing URLs directly on the product admin change page. Ensure assistant users are strictly denied access via site-level permission gating.
**Acceptance criteria:**
- [x] `MarketplaceSiteAdmin` registered under `admin_site` with list display, search, and ordering.
- [x] `ProductListingLinkInline` displayed within `ProductAdmin`.
- [x] Non-manager assistants cannot access `/admin/` or manipulate sites/links.
**Verification:**
- [x] Command succeeds: `python manage.py check`
**Dependencies:** Task 26
**Files likely touched:**
- `inventory/admin.py`
**Estimated scope:** Small (1 file)

---

### Task 28: Product Detail Page Listing Links Management (Form Handling & Template UI)
**Description:** Implement listing links management on the product detail staging page (`/products/<pk>/`). In `inventory/views.py`, prefetch product links and active sites, and handle link additions, updates, or removals (restricted to managers). Update `inventory/templates/inventory/product_detail.html` with a dedicated "Marketplace Links" card displaying active platforms, live link navigation (`target="_blank" rel="noopener noreferrer"`), one-click copy URL button, and manager-only edit/delete controls (with read-only view for assistants).
**Acceptance criteria:**
- [x] Product detail page displays an integrated card listing all active marketplace platforms.
- [x] Managers can add, update, and remove URLs for any active platform directly on the page.
- [x] Saved links provide direct clickable external links and one-click copy buttons.
- [x] Assistants have read-only visibility (can click links and copy URLs, but cannot edit or delete).
**Verification:**
- [x] Manual test: Staging page loads with active platforms, link is saved, copied, and opened in new tab.
**Dependencies:** Task 26, Task 27
**Files likely touched:**
- `inventory/forms.py`
- `inventory/views.py`
- `inventory/templates/inventory/product_detail.html`
**Estimated scope:** Medium (3 files)

---

### Task 29: i18n Translations & Comprehensive Test Suite for Marketplace Tracking
**Description:** Translate all new model fields, admin strings, and product detail UI elements into Spanish in `locale/es/LC_MESSAGES/django.po` and compile catalogs with `compile_locales`. Implement comprehensive tests in `tests/test_marketplace_sites.py` covering: model validation, unique constraint on `(product, site)`, seed migration data, admin permission gating, product detail view CRUD and role enforcement, and translation catalog integrity. Ensure full repository test suite and linter pass.
**Acceptance criteria:**
- [x] All new strings translated in `locale/es/` and compiled to binary `.mo`.
- [x] Comprehensive unit & integration tests written in `tests/test_marketplace_sites.py` covering models, admin, views, permissions, and validation.
- [x] Full test suite passes: `python manage.py test`.
- [x] Linter passes: `ruff check .`.
**Verification:**
- [x] Command succeeds: `python manage.py compile_locales`
- [x] Full test suite passes: `python manage.py test`
- [x] Linter passes: `ruff check .`
**Dependencies:** Task 28
**Files likely touched:**
- `locale/es/LC_MESSAGES/django.po`
- `locale/es/LC_MESSAGES/django.mo`
- `tests/test_marketplace_sites.py`
**Estimated scope:** Medium (3-4 files)

---

## Checkpoint 10: Marketplace Sites Tracking Complete
- [x] All unit and integration tests pass (`python manage.py test`).
- [x] Code passes `ruff check .`.
- [x] Managers can add and manage marketplace platforms in Django admin.
- [x] Product detail page displays marketplace listing links with external navigation and one-click copy.
- [x] Managers can edit/delete links, while assistants have read-only access.
- [x] All features localized in Spanish and English.

---

## Phase 11: Dashboard Marketplace Platform Filter (Vertical Slice 6)

### Task 30: Backend Filtering & Dynamic Platform Aggregation in `dashboard_view`
**Description:** Update `dashboard_view` in `inventory/views.py` to aggregate platforms that currently have active published links (`product_links__is_active=True`), extract the `platform` query parameter (`?platform=<slug>`), filter the product catalog using `listing_links__site__slug`, scope status counters (`total_count`, `active_count`, `sold_count`) to the selected platform, and ensure pagination preserves the `platform` parameter in `query_string`.
**Acceptance criteria:**
- [x] `available_platforms` queryset only includes `MarketplaceSite` records where `product_links__is_active=True` count > 0, annotated with `published_count`.
- [x] `platform_filter` parses `request.GET.get('platform')` and filters `products` by `listing_links__site__slug` with `.distinct()`.
- [x] Status counters (`total_count`, `active_count`, `sold_count`) dynamically update to count products matching the active platform filter.
- [x] Invalid or empty platform parameter cleanly defaults to all products without raising exceptions.
**Verification:**
- [x] Unit tests pass: `python manage.py test tests.test_marketplace_sites`
**Dependencies:** Checkpoint 10
**Files likely touched:**
- `inventory/views.py`
**Estimated scope:** Small (1 file)

---

### Task 31: Dashboard Template UI for Platform Selector & Multi-Filter Composition
**Description:** Add a responsive platform selector dropdown to the dashboard filter toolbar in `inventory/templates/inventory/dashboard.html`. The selector lists "All Platforms" / "Todas las plataformas" and each available platform with its count (`Name (count)`), auto-submits on change (`onchange="this.form.submit()"`), preserves active `status` and `q` search parameters, and ensures status tabs and search clear buttons preserve the selected platform.
**Acceptance criteria:**
- [x] Styled platform dropdown `<select>` rendered in the dashboard toolbar with Tailwind styling.
- [x] Options show platform name and published count (`Wallapop (12)`).
- [x] Selecting a platform auto-submits the form and refreshes the catalog.
- [x] Status tabs ("All", "Active", "Sold") preserve `&platform=<slug>` when clicked.
- [x] Search form preserves `<input type="hidden" name="platform" value="{{ platform_filter }}">`.
- [x] Pagination controls preserve `platform` across page changes.
**Verification:**
- [x] Manual check: Dashboard displays dropdown with counts, switching platform updates list and preserves status/search/pagination.
**Dependencies:** Task 30
**Files likely touched:**
- `inventory/templates/inventory/dashboard.html`
**Estimated scope:** Small (1 file)

---

### Task 32: i18n Translations & Comprehensive Automated Test Suite for Platform Filter
**Description:** Translate all new user-facing strings into Spanish in `locale/es/LC_MESSAGES/django.po` and compile catalogs. Implement comprehensive unit and integration tests in `tests/test_marketplace_sites.py` verifying: dynamic platform queryset (only platforms with published products), catalog filtering by platform, multi-filter composition with status and search, status counter scoping to platform, invalid platform slug handling, and pagination parameter retention. Document changes in `CHANGELOG.md`.
**Acceptance criteria:**
- [x] All new strings translated in `locale/es/` and compiled to `.mo`.
- [x] Comprehensive tests written covering platform query annotation, filter by platform, status tab scoping, search combinations, and pagination.
- [x] Full repository test suite passes: `python manage.py test`.
- [x] Linter passes: `ruff check .`.
- [x] `CHANGELOG.md` updated under `[Unreleased]`.
**Verification:**
- [x] Command succeeds: `python manage.py compile_locales`
- [x] Full test suite passes: `python manage.py test`
- [x] Linter passes: `ruff check .`
**Dependencies:** Task 31
**Files likely touched:**
- `locale/es/LC_MESSAGES/django.po`
- `locale/es/LC_MESSAGES/django.mo`
- `tests/test_marketplace_sites.py`
- `CHANGELOG.md`
**Estimated scope:** Medium (3-4 files)

---

## Checkpoint 11: Platform Filter Complete
- [x] Platform selector displays only platforms with active published links and their product count.
- [x] Catalog filters accurately by selected platform with instant auto-submit.
- [x] Status counters ("All", "Active", "Sold") dynamically update to reflect the scoped platform.
- [x] Filter state is retained across status tabs, search queries, and pagination.
- [x] Selecting "All Platforms" returns to the full catalog.
- [x] Full test suite and linter pass cleanly.

---

## Phase 12: Product Clarifications & Lifecycle States (Vertical Slice 8)

### Task 33: Domain Models & Migration for Lifecycle States & Clarifications
**Description:** Implement `ProductStatus` TextChoices (`DRAFT`, `AWAITING_INFO`, `READY`, `SOLD`, `BLOCKED`) and add `status` field to `Product` model. Maintain 100% backward compatibility by keeping `is_sold` property and database column synchronized on save. Create `ProductClarification` model with fields `product`, `category` (Choices: `MEASUREMENTS`, `TAG_COMPOSITION`, `FLAWS_CONDITION`, `MATERIAL_AUTHENTICITY`, `GENERAL`), `question`, `asked_by`, `answer`, `answered_by`, `status` (`PENDING`, `RESOLVED`), and timestamps. Register in Django admin with `ProductClarificationInline` and `ProductClarificationAdmin`. Create and apply migration `0007` populating status for existing products.
**Acceptance criteria:**
- [x] `Product.status` field created with choices `draft`, `awaiting_info`, `ready`, `sold`, `blocked` (default: `draft`, db_index=True).
- [x] `is_sold` column kept in sync: setting `is_sold=True` sets `status=ProductStatus.SOLD`; setting `status=ProductStatus.SOLD` sets `is_sold=True`.
- [x] `ProductClarification` model created with foreign keys to `Product` and `User`, category choices, and `status` (`pending`, `resolved`).
- [x] Django admin registered for `ProductClarification` and as an inline in `ProductAdmin`.
- [x] Migration applied cleanly to SQLite database.
**Verification:**
- [x] Command succeeds: `python manage.py makemigrations --check --dry-run`
- [x] Unit tests pass: `python manage.py test tests.test_clarifications`
**Dependencies:** Checkpoint 11
**Files likely touched:**
- `inventory/models.py`
- `inventory/admin.py`
- `inventory/migrations/0007_product_status_and_clarification.py`
- `tests/test_clarifications.py`
**Estimated scope:** Medium (3-4 files)

---

### Task 34: Global Notification Context Processor, Top Nav Badge & Mobile Intake Banner
**Description:** Create `inventory/context_processors.py` with `notifications(request)` returning `pending_clarifications_count`. Register it in `config/settings.py` template options. Update `inventory/templates/inventory/base.html` to display a high-visibility badge `❓ Dudas (X)` adjacent to navigation links for authenticated users when pending questions exist, linking to `/dashboard/?status=awaiting_info`. Add a dismissible alert banner to `inventory/templates/inventory/intake.html` informing assistants when items await their feedback.
**Acceptance criteria:**
- [x] Context processor `inventory.context_processors.notifications` returns `{"pending_clarifications_count": X}` for authenticated users.
- [x] Registered in `config/settings.py` `TEMPLATES['OPTIONS']['context_processors']`.
- [x] Top navigation renders `❓ Dudas (X)` when `pending_clarifications_count > 0`, linking to `{% url 'inventory:dashboard' %}?status=awaiting_info`.
- [x] Mobile intake screen (`/intake/`) renders an alert banner alerting assistants to pending questions.
**Verification:**
- [x] Unit tests pass: `python manage.py test tests.test_clarifications`
- [x] Manual check: Badge appears when a pending clarification is created and disappears when resolved.
**Dependencies:** Task 33
**Files likely touched:**
- `inventory/context_processors.py`
- `config/settings.py`
- `inventory/templates/inventory/base.html`
- `inventory/templates/inventory/intake.html`
- `tests/test_clarifications.py`
**Estimated scope:** Medium (4-5 files)

---

### Task 35: Product Detail Staging Q&A UI & Clarification Interaction Flow
**Description:** Enhance the product staging page (`/products/<pk>/`) to display a color-coded lifecycle status badge and a dedicated Clarification Q&A card. Managers can select category chips (*Medidas*, *Etiqueta*, *Defectos*, *Material*, *General*), enter questions, and submit, automatically transitioning product status to `AWAITING_INFO`. Assistants can view pending questions, submit answers via a mobile-friendly form, marking the clarification resolved. When all open questions for a product are answered, status automatically transitions to `READY`, and a visual callout prompts the manager: *"✨ Nuevos datos disponibles — Regenerar descripción con IA"*. Add a publishing gate warning on the marketplace links card if status is `AWAITING_INFO` or `BLOCKED`.
**Acceptance criteria:**
- [x] Product status badge rendered in header with color-coded states (`draft`, `awaiting_info`, `ready`, `sold`, `blocked`).
- [x] Managers can submit new clarification questions with category chips, shifting product status to `AWAITING_INFO`.
- [x] Assistants can submit answers to pending questions on `/products/<pk>/`, marking them `resolved`.
- [x] Answering the final pending question on a product automatically transitions its status to `READY`.
- [x] Staging page displays a prominent banner when resolved answers are ready for AI regeneration.
- [x] Marketplace links card displays a caution alert when product is in `AWAITING_INFO` or `BLOCKED` status.
**Verification:**
- [x] Unit & integration tests pass: `python manage.py test tests.test_clarifications`
**Dependencies:** Task 34
**Files likely touched:**
- `inventory/views.py`
- `inventory/forms.py`
- `inventory/templates/inventory/product_detail.html`
- `tests/test_clarifications.py`
**Estimated scope:** Medium (3-4 files)

---

### Task 36: Dashboard Status Filtering, Dynamic Status Counters & AI Prompt Integration
**Description:** Update `dashboard_view` in `inventory/views.py` to support filtering by `status=awaiting_info` and `status=blocked` alongside `all`, `active`, and `sold`. Scope status counters (`total_count`, `active_count`, `awaiting_info_count`, `sold_count`, `blocked_count`) dynamically to the active platform filter and search query. Update `inventory/templates/inventory/dashboard.html` status tab bar with badges. Update `generate_product_listing` in `inventory/services/ai_service.py` to format resolved clarifications into the Gemini prompt payload alongside `raw_note`.
**Acceptance criteria:**
- [x] Dashboard filters catalog by `status=awaiting_info` and `status=blocked`.
- [x] Status tab bar includes "Dudas pendientes" with scoped badge counter.
- [x] Status counters remain scoped to active platform filter (`?platform=<slug>`) and search query (`?q=<term>`).
- [x] `generate_product_listing` appends resolved clarification Q&As into the prompt context for Gemini Multimodal Vision.
**Verification:**
- [x] Unit & integration tests pass: `python manage.py test tests.test_clarifications`
**Dependencies:** Task 35
**Files likely touched:**
- `inventory/views.py`
- `inventory/templates/inventory/dashboard.html`
- `inventory/services/ai_service.py`
- `tests/test_clarifications.py`
**Estimated scope:** Medium (4 files)

---

### Task 37: i18n Translations, Documentation & Regression Testing
**Description:** Localize all new user-facing strings (statuses, categories, form labels, buttons, banners, badges) in Spanish (`locale/es/LC_MESSAGES/django.po`) and compile using `manage.py compile_locales`. Update `CHANGELOG.md` under `[Unreleased]`. Run full test suite and `ruff check .` to verify 0 regressions.
**Acceptance criteria:**
- [x] All new strings translated in `locale/es/` and compiled to `.mo`.
- [x] Full test suite passes: `python manage.py test`.
- [x] Linter passes with 0 warnings: `ruff check .`.
- [x] `CHANGELOG.md` updated with feature description under `[Unreleased]`.
**Verification:**
- [x] Command succeeds: `python manage.py compile_locales`
- [x] Full test suite passes: `python manage.py test`
- [x] Linter passes: `ruff check .`
**Dependencies:** Task 36
**Files likely touched:**
- `locale/es/LC_MESSAGES/django.po`
- `locale/es/LC_MESSAGES/django.mo`
- `CHANGELOG.md`
**Estimated scope:** Small (3 files)

---

## Checkpoint 12: Product Clarifications & Lifecycle States Complete
- [x] Product lifecycle state machine active (`draft`, `awaiting_info`, `ready`, `sold`, `blocked`).
- [x] Managers can submit categorized questions, changing product status to `awaiting_info`.
- [x] Top nav badge `❓ Dudas (X)` and mobile intake alert notify assistants of pending questions.
- [x] Assistants can answer questions from mobile on product page, auto-transitioning status to `ready`.
- [x] Manager is alerted to regenerate AI listing when new answers are available.
- [x] Gemini Vision prompt includes resolved clarifications in generated copy.
- [x] Dashboard filters products by `status=awaiting_info` and scopes counters.
- [x] Spanish and English translations active.
- [x] Full test suite and linter pass with 0 errors.

---

## Phase 13: Cloudflare Turnstile Bot & Login Protection

### Task 38: Turnstile Settings, Service & Global Context Processor
**Description:** Configure Turnstile environment variables and settings (`TURNSTILE_SITE_KEY`, `TURNSTILE_SECRET_KEY`, `TURNSTILE_ENABLED`, `TURNSTILE_TIMEOUT`) in `config/settings.py` and `.env.example`. Implement `inventory/services/turnstile_service.py` with `verify_turnstile_token(token, remote_ip=None)` enforcing fail-closed timeout policy and supporting official Cloudflare dummy test keys. Create `turnstile` context processor in `inventory/context_processors.py` and comprehensive unit tests in `tests/test_turnstile.py`.
**Acceptance criteria:**
- [x] Turnstile settings configured with safe defaults (`TURNSTILE_ENABLED=False` if keys omitted).
- [x] `verify_turnstile_token` returns `True` for valid tokens or Cloudflare pass dummy keys (`1x00000000000000000000AA`), and `False` on invalid tokens, timeouts (>5.0s), or 5xx responses.
- [x] Global context processor injects `TURNSTILE_SITE_KEY` and `TURNSTILE_ENABLED` across all templates.
- [x] Unit tests verify service logic, dummy keys, timeouts, and network exceptions offline.
**Verification:**
- [x] Unit tests pass: `python manage.py test tests.test_turnstile`
**Dependencies:** Checkpoint 12
**Files likely touched:**
- `config/settings.py`
- `.env.example`
- `inventory/services/turnstile_service.py`
- `inventory/context_processors.py`
- `tests/test_turnstile.py`
**Estimated scope:** Medium (4-5 files)

---

### Task 39: Public Login Protection (Form & Template)
**Description:** Create `TurnstileValidationMixin` and `TurnstileAuthenticationForm` in `inventory/forms.py` that validates the token during `clean()` before checking credentials. Update `CustomLoginView` in `inventory/views.py` to use `TurnstileAuthenticationForm`. Update `inventory/templates/registration/login.html` to load Cloudflare Turnstile script, render widget above submit button (`data-theme="light"`), and display localized Turnstile validation error messages.
**Acceptance criteria:**
- [x] When `TURNSTILE_ENABLED=True`, login submission without token or with invalid token fails validation.
- [x] Localized error messages display properly in `login.html`.
- [x] Valid Turnstile token authenticates assistants and managers successfully.
- [x] When `TURNSTILE_ENABLED=False`, login proceeds without requiring Turnstile.
**Verification:**
- [x] Integration tests pass: `python manage.py test tests.test_turnstile`
**Dependencies:** Task 38
**Files likely touched:**
- `inventory/forms.py`
- `inventory/views.py`
- `inventory/templates/registration/login.html`
- `tests/test_turnstile.py`
**Estimated scope:** Medium (4 files)

---

### Task 40: Django Admin Login Protection
**Description:** Implement `TurnstileAdminAuthenticationForm` in `inventory/forms.py` (inheriting from `TurnstileValidationMixin` and `AdminAuthenticationForm`). Set `ManagerAdminSite.login_form = TurnstileAdminAuthenticationForm` and pass `extra_context` in `inventory/admin.py`. Create `inventory/templates/admin/login.html` to render Turnstile script and widget above the admin submit button.
**Acceptance criteria:**
- [x] When `TURNSTILE_ENABLED=True`, `/admin/login/` renders Turnstile challenge widget with `data-theme="light"`.
- [x] Submitting admin login without token or with invalid token is rejected with validation error.
- [x] Submitting valid credentials and valid Turnstile token logs manager in to Django Admin.
- [x] When `TURNSTILE_ENABLED=False`, admin login operates without requiring Turnstile.
**Verification:**
- [x] Integration tests pass: `python manage.py test tests.test_turnstile`
**Dependencies:** Task 39
**Files likely touched:**
- `inventory/forms.py`
- `inventory/admin.py`
- `inventory/templates/admin/login.html`
- `tests/test_turnstile.py`
**Estimated scope:** Medium (4 files)

---

### Task 41: i18n Translations, Documentation & Regression Testing
**Description:** Add Spanish translations for Turnstile validation messages (*"Por favor, completa la verificación de seguridad."*, *"Error en la verificación de seguridad. Por favor, inténtalo de nuevo."*) in `locale/es/LC_MESSAGES/django.po` and compile using `compile_locales`. Update `CHANGELOG.md` under `[Unreleased]`. Run full test suite and `ruff check .` to verify 0 regressions.
**Acceptance criteria:**
- [x] Spanish translations compiled to `django.mo`.
- [x] Full automated test suite passes: `python manage.py test`.
- [x] Linter passes with 0 warnings: `ruff check .`.
- [x] `CHANGELOG.md` updated with Turnstile feature notes under `[Unreleased]`.
**Verification:**
- [x] Command succeeds: `python manage.py compile_locales`
- [x] Full test suite passes: `python manage.py test`
- [x] Linter passes: `ruff check .`
**Dependencies:** Task 40
**Files likely touched:**
- `locale/es/LC_MESSAGES/django.po`
- `locale/es/LC_MESSAGES/django.mo`
- `CHANGELOG.md`
**Estimated scope:** Small (3 files)

---

## Checkpoint 13: Cloudflare Turnstile Bot & Login Protection Complete
- [x] Both `/login/` and `/admin/login/` render Turnstile challenge when enabled.
- [x] Valid tokens allow seamless login for assistants and managers.
- [x] Missing/invalid tokens reject login with localized error messages.
- [x] Fail-closed policy protects against timeout and network errors.
- [x] Local dev and CI run cleanly with `TURNSTILE_ENABLED=False` or test dummy keys.
- [x] Full test suite (187 tests) passes with 0 regressions.
- [x] Code is formatted and passes Ruff linting.

---

## Phase 14: SQLite Automated Cloud Backup & Disaster Recovery (Vertical Slice 10)

### Task 42: DatabaseBackupLog Model, Migration & Model Tests
**Description:** Implement `DatabaseBackupLog` model in `inventory/models.py` tracking backup execution metrics (`filename`, `remote_path`, `file_size`, `duration_seconds`, `status`, `trigger_type`, `triggered_by`, `error_message`, `created_at`) with proper choices and verbose names. Generate and apply migration `0009_databasebackuplog`. Write unit tests in `tests/test_backup.py` verifying model instantiation, default values, string representation, ordering, and helper methods.
**Acceptance criteria:**
- [x] `DatabaseBackupLog` model defined with all required fields in `inventory/models.py`.
- [x] Migration generated and applied cleanly (`python manage.py makemigrations inventory`, `python manage.py migrate`).
- [x] Unit tests in `tests/test_backup.py` verify model attributes, field defaults, and `__str__`.
**Verification:**
- [x] Migration check succeeds: `python manage.py migrate`
- [x] Model tests pass: `python manage.py test tests.test_backup`
**Dependencies:** Checkpoint 13
**Files likely touched:**
- `inventory/models.py`
- `inventory/migrations/0009_databasebackuplog.py`
- `tests/test_backup.py`
**Estimated scope:** Small to Medium (3 files)

---

### Task 43: SQLite Hot-Backup, Compression & Cloud Upload Service
**Description:** Implement `inventory/services/backup_service.py` with `backup_database(retention_days=30, compress=True, local_only=False, dry_run=False, trigger_type='scheduled', triggered_by=None)`. Use SQLite native online backup API (`sqlite3.Connection.backup()`) to create hot snapshot, compress via `gzip` (`.sqlite3.gz`), upload to OCI Object Storage bucket under `backups/db/%Y/%m/` via Django storages/boto3, prune remote backups older than `retention_days`, record execution details in `DatabaseBackupLog`, and handle failures gracefully without raising unhandled exceptions. Configure backup settings (`DB_BACKUP_RETENTION_DAYS`, `DB_BACKUP_PREFIX`) in `config/settings.py` and `.env.example`.
**Acceptance criteria:**
- [x] `backup_database()` performs consistent hot backup using `sqlite3.Connection.backup()`.
- [x] Gzip compression reduces SQLite snapshot size and saves `.sqlite3.gz` archive.
- [x] Remote upload streams to OCI Object Storage when configured, or saves to local `backups/` directory when `local_only=True` or cloud storage unavailable.
- [x] Automated retention pruning deletes remote/local archives older than `retention_days`.
- [x] Every execution (success or failure) creates a corresponding `DatabaseBackupLog` record.
- [x] Settings `DB_BACKUP_RETENTION_DAYS` (default 30) and `DB_BACKUP_PREFIX` (default `backups/db/`) defined.
- [x] Unit tests with mocked storage test full backup flow, dry run, local mode, pruning, and error recovery.
**Verification:**
- [x] Service unit tests pass: `python manage.py test tests.test_backup`
**Dependencies:** Task 42
**Files likely touched:**
- `config/settings.py`
- `.env.example`
- `inventory/services/backup_service.py`
- `tests/test_backup.py`
**Estimated scope:** Medium (4 files)

---

### Task 44: Django Management Command `backup_db`
**Description:** Implement `inventory/management/commands/backup_db.py` exposing CLI options (`--retention-days <N>`, `--no-compress`, `--local-only`, `--dry-run`, `--quiet`). Wraps `backup_database()`, formats console output (or suppresses when `--quiet`), logs summary info, and returns exit code 0 on success and 1 on failure for cron/container scheduling.
**Acceptance criteria:**
- [x] `python manage.py backup_db` runs default hot backup and retention pruning with formatted console output.
- [x] Flags `--retention-days`, `--no-compress`, `--local-only`, `--dry-run`, and `--quiet` function as specified.
- [x] Exit code is 0 on successful backup and 1 on error.
- [x] Unit and command integration tests verify CLI invocation and options.
**Verification:**
- [x] Command tests pass: `python manage.py test tests.test_backup`
- [x] Command runs: `python manage.py backup_db --local-only --dry-run`
**Dependencies:** Task 43
**Files likely touched:**
- `inventory/management/commands/backup_db.py`
- `tests/test_backup.py`
**Estimated scope:** Small to Medium (2 files)

---

### Task 45: Django Admin Audit Log, On-Demand Backup & Failure Alert Banner
**Description:** Register `DatabaseBackupLog` in `inventory/admin.py` with `DatabaseBackupLogAdmin` (read-only logs, status badges, size formatting, duration, trigger type). Add top-bar action button to trigger "Crear copia de seguridad ahora" with intermediate confirmation view and flash feedback. Implement global failure alert banner in `inventory/templates/admin/base_site.html` (or admin template override) warning managers when the most recent backup status is `failed`.
**Acceptance criteria:**
- [x] `DatabaseBackupLogAdmin` displayed in `ManagerAdminSite` with colored status badges, human-readable file sizes (`KB`/`MB`), and read-only protection.
- [x] On-demand backup button with confirmation view triggers manual backup and logs `trigger_type='manual'`, associating `triggered_by=request.user`.
- [x] Prominent alert banner renders at the top of admin pages if the latest backup attempt failed.
- [x] Integration tests verify admin views, manual trigger flow, permission gating, and failure banner rendering.
**Verification:**
- [x] Admin tests pass: `python manage.py test tests.test_backup`
**Dependencies:** Task 44
**Files likely touched:**
- `inventory/admin.py`
- `inventory/templates/admin/`
- `tests/test_backup.py`
**Estimated scope:** Medium (3-4 files)

---

### Task 46: i18n Translations, Documentation & Full Regression Suite
**Description:** Add Spanish translations in `locale/es/LC_MESSAGES/django.po` for all backup-related model fields, status choices, admin labels, button texts, confirmation messages, and alert banners. Compile binary catalog using `python manage.py compile_locales`. Update `CHANGELOG.md` under `[Unreleased]`. Run full test suite and `ruff check .` to verify 0 regressions.
**Acceptance criteria:**
- [x] Spanish translations compiled to `django.mo`.
- [x] Full automated test suite passes: `python manage.py test`.
- [x] Linter passes with 0 warnings: `ruff check .`.
- [x] `CHANGELOG.md` updated with backup feature notes under `[Unreleased]`.
**Verification:**
- [x] Command succeeds: `python manage.py compile_locales`
- [x] Full test suite passes: `python manage.py test`
- [x] Linter passes: `ruff check .`
**Dependencies:** Task 45
**Files likely touched:**
- `locale/es/LC_MESSAGES/django.po`
- `locale/es/LC_MESSAGES/django.mo`
- `CHANGELOG.md`
**Estimated scope:** Small (3 files)

---

## Checkpoint 14: Automated SQLite Cloud Backup Complete
- [x] Hot backup creates consistent SQLite snapshots during active writes without locking.
- [x] Compressed `.sqlite3.gz` archives upload to OCI Object Storage bucket.
- [x] Retention lifecycle prunes backups older than 30 days.
- [x] CLI command `python manage.py backup_db` runs reliably with exit codes 0/1.
- [x] Managers can review backup logs and trigger on-demand backups in Django admin.
- [x] Prominent warning banner alerts managers if the last backup failed.
- [x] Local dev and offline CI work cleanly without cloud credentials.
- [x] Full test suite passes with 0 regressions.
- [x] Code is formatted and passes Ruff linting.

---

## Phase 15: Smart Intake Pre-flight: On-Demand Item Identification, Advisory Guidance & Direct Pricing

### Task 47: Optional Direct Sale Price on Intake Form
**Description:** Add an optional `sale_price` field to `ProductIntakeForm` in `inventory/forms.py` (matching `Product.sale_price` bounds: min 0.00, max 9,999,999.99). Render the field in `inventory/templates/inventory/intake.html` between field notes and submit button with Euro (`€`) prefix, mobile numeric inputmode, and clean placeholder. Update `product_intake_view` in `inventory/views.py` to persist `sale_price` directly to `product.sale_price` when provided. Add unit and view integration tests in `tests/test_intake.py`.
**Acceptance criteria:**
- [x] `ProductIntakeForm` exposes an optional `sale_price` field validating non-negative decimal numbers.
- [x] `intake.html` renders the `sale_price` input with Euro (`€`) prefix styling and responsive layout.
- [x] `product_intake_view` assigns `sale_price` to `product.sale_price` on save if provided, leaving it `None` if blank.
- [x] Unit and integration tests verify intake creation with and without `sale_price`.
**Verification:**
- [x] Focused tests pass: `python manage.py test tests.test_intake.ProductIntakeViewTests`
- [x] Linter passes: `ruff check .`
**Dependencies:** None (Task 46)
**Files likely touched:**
- `inventory/forms.py`
- `inventory/templates/inventory/intake.html`
- `tests/test_intake.py`
**Estimated scope:** Medium (3 files)

---

### Task 48: AI Vision Pre-flight Service & Pydantic Schema
**Description:** Implement `IntakePreflightSchema` and `identify_intake_product(images_bytes, raw_note, language)` in `inventory/services/ai_service.py`. Takes in-memory image bytes (sliced to the first 3 photos per approved Option A) and calls Google Gemini Multimodal Vision API (`gemini-2.5-flash`). Returns structured JSON with `identified_title`, `category`, `detected_attributes`, `missing_or_recommended_info` (list of missing tags/flaws/details), and `suggested_note`. Implement comprehensive error handling and offline mock unit tests in `tests/test_ai_service.py`.
**Acceptance criteria:**
- [x] `IntakePreflightSchema` defined with Pydantic for structured Gemini output.
- [x] `identify_intake_product()` queries Gemini Vision with system instructions tailored to detecting item identity and flagging missing inspection details.
- [x] Image list is capped to the first 3 photos (`images_bytes[:3]`) for rapid mobile response and reduced token usage.
- [x] Returns `{ "success": True, ... }` on success, or `{ "success": False, "error": "..." }` on API failure without raising unhandled exceptions.
- [x] Unit tests mock Gemini client and verify prompt creation, schema parsing, 3-photo truncation, and error fallback.
**Verification:**
- [x] Focused tests pass: `python manage.py test tests.test_ai_service`
**Dependencies:** Task 47
**Files likely touched:**
- `inventory/services/ai_service.py`
- `tests/test_ai_service.py`
**Estimated scope:** Small to Medium (2 files)

---

### Task 49: Asynchronous Pre-flight Endpoint
**Description:** Implement view `intake_identify_view(request)` at `POST /inventory/intake/identify/` in `inventory/views.py` and register the route in `inventory/urls.py`. Gated by `@login_required` (available to both Assistants and Managers). Validates uploaded image files, reads image bytes, calls `identify_intake_product()`, and returns a `JsonResponse`. Ensures CSRF protection and validates image format/count without writing temporary files to disk.
**Acceptance criteria:**
- [x] Route `POST /inventory/intake/identify/` (name: `inventory:intake_identify`) registered in `inventory/urls.py`.
- [x] Gated by `@login_required`; unauthenticated requests return redirect or 403.
- [x] Validates presence of at least 1 image file; returns HTTP 400 with helpful JSON error if empty.
- [x] Calls `identify_intake_product()` and returns JSON payload with detected title, category, missing info tips, and suggested notes.
- [x] Unit and integration tests verify view authorization, file validation, and JSON responses.
**Verification:**
- [x] Focused tests pass: `python manage.py test tests.test_views.IntakeIdentifyViewTests`
**Dependencies:** Task 48
**Files likely touched:**
- `inventory/views.py`
- `inventory/urls.py`
- `tests/test_views.py`
**Estimated scope:** Small to Medium (3 files)

---

### Task 50: Mobile Intake UI: On-Demand Identify Button, Loading State & Advisory Banner
**Description:** Update `inventory/templates/inventory/intake.html` to integrate the on-demand pre-flight workflow. Add a "🔍 Identificar producto" button disabled when 0 photos are selected and active when ≥1 photo is chosen. Add client-side JavaScript to dispatch asynchronous `fetch()` with `FormData` to `/inventory/intake/identify/`. Display a loading spinner and "Analizando fotos con IA..." while request is in flight. Render a non-blocking advisory alert banner above `raw_note` upon response displaying detected item name and missing detail tips. Include an "Añadir sugerencia a notas" button that smart-appends `suggested_note` to `raw_note` (fills if empty, appends on new line if notes exist). Form submit button remains active and unblocked at all times.
**Acceptance criteria:**
- [x] "🔍 Identificar producto" button toggles enabled/disabled state based on file input selection.
- [x] Clicking button initiates async fetch with loading feedback without freezing form inputs or submit button.
- [x] Advisory banner renders detected title and bulleted missing detail recommendations.
- [x] Clicking "Añadir sugerencia a notas" populates `raw_note` (fills if empty, appends on new line if existing notes present).
- [x] If identification fails or is skipped, assistant can continue and submit the intake form normally without disruption.
**Verification:**
- [x] Manual template verification & client script checks.
- [x] View tests verify template rendering and context variables: `python manage.py test tests.test_views`
**Dependencies:** Task 49
**Files likely touched:**
- `inventory/templates/inventory/intake.html`
- `tests/test_views.py`
**Estimated scope:** Medium (2 files)

---

### Task 51: i18n Translations, Documentation & Full Regression Suite
**Description:** Add Spanish translations in `locale/es/LC_MESSAGES/django.po` for all new UI strings, buttons, loading labels, placeholders, advisory banners, and error messages. Compile binary catalogs using `python manage.py compile_locales`. Update `CHANGELOG.md` under `[Unreleased]`. Run full test suite (`python manage.py test`) ensuring 0 regressions, and verify 0 Ruff lint issues.
**Acceptance criteria:**
- [x] Spanish translations compiled to `django.mo`.
- [x] `CHANGELOG.md` updated under `[Unreleased]` with Smart Intake Pre-flight and Direct Pricing details.
- [x] Full automated test suite passes: `python manage.py test`.
- [x] Linter passes with 0 warnings: `ruff check .`.
**Verification:**
- [x] Command succeeds: `python manage.py compile_locales`
- [x] Full test suite passes: `python manage.py test`
- [x] Linter passes: `ruff check .`
**Dependencies:** Task 50
**Files likely touched:**
- `locale/es/LC_MESSAGES/django.po`
- `locale/es/LC_MESSAGES/django.mo`
- `CHANGELOG.md`
**Estimated scope:** Small (3 files)

---

## Checkpoint 15: Smart Intake Pre-flight & Direct Pricing Complete
- [x] Assistant can enter an optional sale price in € during intake and it persists directly to `product.sale_price`.
- [x] "Identificar producto" button activates on photo selection and dispatches an async vision analysis.
- [x] Vision service analyzes up to the first 3 photos and identifies brand/model while detecting missing inspection details.
- [x] Advisory banner alerts the assistant to missing details (e.g. size tag, flaw photos) without blocking upload.
- [x] "Añadir sugerencia a notas" smart-appends AI suggestions to the raw notes textarea.
- [x] Intake form remains 100% functional and submittable whether identification is used, skipped, or fails.
- [x] All new UI strings display cleanly in Spanish and English.
- [x] Full automated test suite passes with 0 regressions.
- [x] Code is formatted and passes Ruff linting.

---

## Phase 16: Intake Form Async Protection, Double-Submit Prevention & Client-Side Validation

### Task 52: Accessible Client-Side File Validations & Price Bounds without alert()
**Description:** Implement client-side validation logic and accessible DOM alerts in `inventory/templates/inventory/intake.html`. Replace all native `window.alert()` calls with an accessible inline alert banner (`#intakeClientAlert`) using `role="alert"` and `aria-live="polite"`. Add validation on form submit when 0 photos are chosen, rendering the warning message, applying a temporary warning ring (`ring-2 ring-rose-300 border-rose-400 bg-rose-50/40`) to `#dropZone`, and scrolling smoothly to the dropzone. Add pre-upload validation when photos are selected: if more than 10 images are chosen, reject the selection, reset the file input, and show an inline alert; if any file exceeds 10MB (`file.size > 10 * 1024 * 1024`), reject the selection, reset the input, and show an inline alert with the offending filename and size in MB. Auto-clear the error ring and alert banner as soon as at least one valid image is selected (per approved Option A). Ensure `sale_price` bounds check on input.
**Acceptance criteria:**
- [x] Submitting with 0 photos displays `#intakeClientAlert` with accessible text and highlights `#dropZone` with warning ring and smooth scroll without native `alert()`.
- [x] Selecting >10 photos resets input, clears preview, and displays `#intakeClientAlert` without native `alert()`.
- [x] Selecting any file >10MB rejects the selection, resets input, and displays `#intakeClientAlert` with filename and calculated size in MB.
- [x] Selecting valid photos automatically removes any active error ring on `#dropZone` and hides `#intakeClientAlert`.
- [x] Price input is validated to prevent negative numbers or invalid values.
**Verification:**
- [x] Browser manual / automated check verifies inline alerts appear and disappear cleanly without `window.alert()`.
- [x] Django template syntax checks pass: `python manage.py check`
**Dependencies:** None (Task 51)
**Files likely touched:**
- `inventory/templates/inventory/intake.html`
**Estimated scope:** Small to Medium (1-2 files)

---

### Task 53: Form State Machine & Asynchronous Operation Blocking
**Description:** Implement an explicit client-side form state machine (`'idle'`, `'identifying'`, `'submitting'`) in `inventory/templates/inventory/intake.html`. When the assistant clicks "Identificar producto" (`#identifyBtn`), transition `formState` to `'identifying'`: disable `#identifyBtn` with spinner, disable `#submitBtn` (`opacity-60 cursor-not-allowed`) with a title tooltip (*"Espera a que finalice el análisis con IA..."*), and lock `#dropZone` / `#imageInput` (`pointer-events-none opacity-70`) so photos cannot be changed mid-analysis. When the pre-flight request completes (either success or failure), return `formState` to `'idle'`, re-enable `#submitBtn`, and restore interactivity to the dropzone. Add fail-safe recovery so network timeouts or fetch errors never leave the form permanently locked.
**Acceptance criteria:**
- [x] Clicking "Identificar producto" sets `formState = 'identifying'`.
- [x] While `identifying`, `#submitBtn` is disabled, has opacity reduced, and shows tooltip explaining AI analysis is in progress.
- [x] While `identifying`, `#dropZone` has `pointer-events-none` preventing image manipulation or replacement mid-request.
- [x] When identification resolves (success or error), `formState` returns to `'idle'`, re-enabling `#submitBtn` and `#dropZone`.
- [x] Unhandled fetch rejection or network timeout safely catches error and restores `formState = 'idle'`.
**Verification:**
- [x] Unit / view tests verify intake endpoint behavior: `python manage.py test tests.test_views.IntakeIdentifyViewTests`
- [x] Browser test script verifies submit button and dropzone are disabled during AI pre-flight.
**Dependencies:** Task 52
**Files likely touched:**
- `inventory/templates/inventory/intake.html`
**Estimated scope:** Small (1 file)

---

### Task 54: Double-Submit Prevention & Submit Loading State
**Description:** Add double-submit prevention to the intake form in `inventory/templates/inventory/intake.html`. Attach an interceptor to the form's `submit` event using a synchronous boolean latch (`let isSubmitting = false;`). When submit is triggered, run client-side validation; if validation fails, prevent submit and keep `isSubmitting = false`. If validation passes and `isSubmitting` is false, set `isSubmitting = true`, transition `formState` to `'submitting'`, disable `#submitBtn`, show an animated SVG spinner, update button label to *"Guardando producto..."*, disable `#identifyBtn`, and set `pointer-events-none` on the form container. If a second tap or click occurs while `isSubmitting` is true, immediately call `e.preventDefault()` and return false, eliminating duplicate POST requests and duplicate product records.
**Acceptance criteria:**
- [x] Double-clicking or repeatedly tapping `#submitBtn` dispatches only 1 HTTP POST request.
- [x] Valid submission immediately shows loading spinner and changes text to *"Guardando producto..."*.
- [x] `#identifyBtn` and form controls are locked (`pointer-events-none`) during submission.
- [x] If client validation fails before submission, `isSubmitting` remains false and buttons remain interactive.
**Verification:**
- [x] Automated browser / integration test confirms repeated clicks produce exactly one POST and one database record.
- [x] View tests pass: `python manage.py test tests.test_intake`
**Dependencies:** Task 53
**Files likely touched:**
- `inventory/templates/inventory/intake.html`
- `tests/test_intake.py`
**Estimated scope:** Small (2 files)

---

### Task 55: i18n Spanish Translations, Regression Tests & Playwright Browser Verification
**Description:** Add Spanish translations in `locale/es/LC_MESSAGES/django.po` for all new UI messages (0-photo alert, >10 photos alert, >10MB file alert, submit loading text, AI in-flight tooltip). Compile binary translation catalogs via `python manage.py compile_locales`. Update integration tests in `tests/test_intake.py` and `tests/test_views.py`. Run end-to-end browser verification script (`verify_intake_browser.py`) testing the full intake workflow, double-click protection, and async blocking in a real Chrome browser. Update `CHANGELOG.md` under `[Unreleased]`. Run full test suite and Ruff linter.
**Acceptance criteria:**
- [x] All new UI strings localized in `locale/es/LC_MESSAGES/django.po` and compiled to `django.mo`.
- [x] Unit & integration tests pass with 100% green: `python manage.py test`.
- [x] Real browser verification script runs and confirms double-click lock, async identify blocking, and validation alerts.
- [x] `CHANGELOG.md` updated under `[Unreleased]` with Phase 16 details.
- [x] Linter passes with 0 warnings: `ruff check .`.
**Verification:**
- [x] Command succeeds: `python manage.py compile_locales`
- [x] Full test suite passes: `python manage.py test`
- [x] Browser script succeeds: `python .gemini/antigravity/brain/b80e4db2-82cf-46b6-b07e-3885a650d010/scratch/verify_intake_browser.py`
- [x] Linter passes: `ruff check .`
**Dependencies:** Task 54
**Files likely touched:**
- `locale/es/LC_MESSAGES/django.po`
- `locale/es/LC_MESSAGES/django.mo`
- `tests/test_intake.py`
- `tests/test_views.py`
- `CHANGELOG.md`
**Estimated scope:** Medium (4-5 files)

---

## Checkpoint 16: Intake Form Async Protection & Client-Side Validation Complete
- [x] Double-clicking or rapid tapping on the submit button never creates duplicate product records.
- [x] Triggering AI identification disables the submit button and locks the dropzone until the analysis resolves.
- [x] Submitting with 0 photos highlights the dropzone and displays an accessible inline alert without native `alert()`.
- [x] Selecting >10 photos or any photo >10MB rejects the invalid batch and shows an accessible inline alert.
- [x] Selecting a valid photo auto-clears the dropzone error ring and alert banner.
- [x] All new UI strings display cleanly in Spanish and English.
- [x] Full test suite passes with 0 regressions, and real browser verification confirms the user experience.



---

## Phase 17: Responsive Mobile Navigation & Collapsible Hamburger Drawer

### Task 56: Responsive Mobile Header Refactor & Hamburger Toggle Button
**Description:** Refactor the top navigation bar in `inventory/templates/inventory/base.html` to establish clean separation between desktop and mobile navigation using Tailwind `md:` (768px). On mobile screens (`< md`), hide the inline navigation links and inline language switcher. Introduce a prominent 44×44px hamburger toggle button (`#mobile-menu-button`) on the right side of the mobile header with full ARIA attributes (`aria-expanded="false"`, `aria-controls="mobile-menu"`, `aria-label`). The button contains an animated/swappable SVG icon displaying three horizontal bars (☰) when closed and an "✕" when open. Display a compact urgent attention pill `❓ (X)` directly on the mobile top bar next to the hamburger button when `pending_clarifications_count > 0` (Decision 27). Ensure desktop viewports (`≥ md`) hide the hamburger button (`md:hidden`) and render the complete horizontal header.
**Acceptance criteria:**
- [x] On screens `< 768px`, the header renders only the brand logo (`📦 2ndHand Staging`), the optional doubts pill `❓ (X)`, and `#mobile-menu-button`.
- [x] `#mobile-menu-button` meets WCAG 2.1 AA with minimum 44×44px touch target.
- [x] `#mobile-menu-button` has `aria-expanded="false"`, `aria-controls="mobile-menu"`, and localized `aria-label`.
- [x] Desktop screens (`≥ 768px`) hide `#mobile-menu-button` (`md:hidden`) and show full horizontal navigation.
- [x] Existing navigation IDs, links, and test invariants (`badge-pending-clarifications`, `name="language"`, `value="en"`, `value="es"`, `"Sign Out"`) remain preserved.
**Verification:**
- [x] Template syntax check: `python manage.py check`
- [x] Existing view tests continue to pass: `python manage.py test tests.test_views`
**Dependencies:** Checkpoint 16
**Files likely touched:**
- `inventory/templates/inventory/base.html`
- `tests/test_views.py`
**Estimated scope:** Small (2 files)

---

### Task 57: Collapsible Mobile Drawer Navigation, Keyboard & Touch Interaction
**Description:** Implement the collapsible mobile drawer `#mobile-menu` in `inventory/templates/inventory/base.html` styled as a sticky dropdown accordion (`bg-white border-b border-slate-200 shadow-lg`) directly below the header (Decision 28). Inside the drawer, include:
1. User profile card with username and localized role badge (`👤 Conectado como: assistant (Asistente)`).
2. Primary workflow links: 📷 Nueva Entrada (`inventory:intake`, highlighted), 📊 Catálogo / Dashboard (`inventory:dashboard`), ❓ Dudas pendientes (`inventory:dashboard?status=awaiting_info`, with count badge), and ⚙️ Panel de Administración (`/admin/`, manager-only).
3. Full-width segmented bilingual language switcher (`🇬🇧 English` / `🇪🇸 Español`) utilizing existing `set_language` form endpoints and CSRF tokens.
4. Isolated high-contrast Sign Out button separated from primary links to prevent accidental taps.
Add lightweight vanilla JavaScript handling:
- Toggling `#mobile-menu` open/closed on button click.
- Updating `aria-expanded="true"` / `"false"` and swapping between hamburger (☰) and close (✕) SVG icons.
- Pressing `Escape` key immediately closes the drawer and restores focus to `#mobile-menu-button`.
- Tapping outside the mobile menu (click outside) closes the drawer.
- Window resize to `≥ md` automatically resets the drawer to closed.
**Acceptance criteria:**
- [x] `#mobile-menu` drawer smoothly expands and collapses below the sticky header.
- [x] Tapping `#mobile-menu-button` toggles menu visibility, updates `aria-expanded`, and swaps SVG icon.
- [x] Drawer contains all navigation links (Intake, Dashboard, Doubts, Admin for managers, Language Switcher, Sign Out) with min 44×44px touch targets.
- [x] Pressing `Escape` or clicking outside closes the drawer and restores focus.
- [x] Resizing window to `≥ 768px` automatically resets the drawer to closed state.
**Verification:**
- [x] Template syntax check: `python manage.py check`
- [x] Unit & view tests pass: `python manage.py test tests.test_views`
**Dependencies:** Task 56
**Files likely touched:**
- `inventory/templates/inventory/base.html`
- `tests/test_views.py`
**Estimated scope:** Medium (2 files)

---

### Task 58: i18n Spanish Translations, Comprehensive Unit/Integration Test Suite & Browser Verification
**Description:** Add Spanish translations in `locale/es/LC_MESSAGES/django.po` for all new UI messages and ARIA labels (`Open menu`, `Close menu`, `Mobile navigation`, `Signed in as`, `English`, `Spanish`). Compile binary translation catalogs via `python manage.py compile_locales`. Add automated view tests in `tests/test_views.py` and `tests/test_i18n.py` verifying the mobile menu markup, ARIA attributes, desktop vs mobile visibility classes, and bilingual switcher forms. Create and execute a real Chrome browser automation script (`verify_mobile_nav_browser.py`) testing the mobile viewport (iPhone 14, 390×844): verifying initial uncluttered header, opening drawer, clicking navigation links, testing `Escape` key dismissal, and verifying outside click dismissal. Update `CHANGELOG.md` under `[Unreleased]`. Run full test suite and Ruff linter.
**Acceptance criteria:**
- [x] All new UI and accessibility strings localized in `locale/es/LC_MESSAGES/django.po` and compiled to `django.mo`.
- [x] View and i18n test suites verify mobile menu elements, ARIA attributes, and language forms.
- [x] Real Chrome browser automation script runs on mobile viewport (390×844) and passes all assertions.
- [x] All 243+ unit and integration tests pass: `python manage.py test`.
- [x] Code passes linter check with 0 warnings: `ruff check .`.
- [x] `CHANGELOG.md` updated under `[Unreleased]` with Phase 17 details.
**Verification:**
- [x] Command succeeds: `python manage.py compile_locales`
- [x] Full test suite passes: `python manage.py test`
- [x] Browser script succeeds: `python .gemini/antigravity/brain/b80e4db2-82cf-46b6-b07e-3885a650d010/scratch/verify_mobile_nav_browser.py`
- [x] Linter passes: `ruff check .`
**Dependencies:** Task 57
**Files likely touched:**
- `locale/es/LC_MESSAGES/django.po`
- `locale/es/LC_MESSAGES/django.mo`
- `tests/test_views.py`
- `tests/test_i18n.py`
- `CHANGELOG.md`
**Estimated scope:** Medium (5 files)

---

## Checkpoint 17: Responsive Mobile Navigation Complete
- [x] On mobile viewports (< 768px), header displays only brand, optional doubts pill, and hamburger button.
- [x] Tapping hamburger button opens accessible dropdown drawer with all links, language switcher, and logout.
- [x] Keyboard `Escape` and outside click dismiss the drawer cleanly.
- [x] Desktop screens (≥ 768px) display full uncollapsed horizontal navigation without hamburger button.
- [x] All UI strings and ARIA labels are translated in Spanish and English.
- [x] Real browser mobile test passes 100%, and full test suite passes with 0 regressions.

---

## Phase 18: Intake Photo Preview Management, Deletion & FileList Synchronization

### Task 59: Client-Side Photo State Management, Cumulative Capture & DataTransfer Synchronization
**Description:** Implement client-side photo state management in `inventory/templates/inventory/intake.html`. Introduce an internal array `selectedFiles: File[]` representing the active list of chosen images. Implement cumulative photo capture: when the user selects or captures photos via the file input or drag-and-drop, newly selected valid photos (each ≤10MB) are appended to `selectedFiles` up to the maximum 10 images rather than replacing previously selected files (Decision 31). If the selection would exceed 10 images total, show an accessible inline warning banner and retain the first 10. Implement `syncFileInput()` which constructs an HTML5 `DataTransfer` object, populates it with all files from `selectedFiles`, and assigns `imageInput.files = dt.files`. Dynamically update the photo counter (`#photoCount`: `X / 10 selected`) and toggle the "Identificar producto" button state (`disabled = selectedFiles.length === 0`).
**Acceptance criteria:**
- [x] `selectedFiles` array tracks active files in memory.
- [x] Cumulative file selection appends new files up to 10 max without erasing previously captured photos.
- [x] Total count >10 displays inline warning and does not exceed 10 files.
- [x] Individual files >10MB are rejected with clear error alert.
- [x] `syncFileInput()` synchronizes `imageInput.files` via standard `DataTransfer`.
- [x] `#photoCount` displays accurate active count (`X / 10 selected`).
- [x] `#identifyBtn` is enabled when `selectedFiles.length > 0` and disabled when empty.
**Verification:**
- [x] Template syntax check: `python manage.py check`
- [x] Existing view tests continue to pass: `python manage.py test tests.test_views`
**Dependencies:** Checkpoint 17
**Files likely touched:**
- `inventory/templates/inventory/intake.html`
**Estimated scope:** Medium (1 file)

---

### Task 60: Interactive Preview Thumbnail Card, Accessible Deletion & State Guarding
**Description:** Refactor the thumbnail rendering logic in `inventory/templates/inventory/intake.html`. Render each photo in `#previewGrid` with an aspect-square container, an index badge `#N` at top-left, and an accessible delete button ("✕") at top-right. The delete button must provide a minimum 44×44px interactive touch target meeting WCAG 2.1 AA (using a 28×28px visual rose button with SVG cross), with `type="button"`, `aria-label="Remove photo #N"`, and `title="Remove photo"`. When clicked:
1. Prevent event propagation and default behavior so the parent dropzone file dialog does not trigger.
2. Remove file at index `i` from `selectedFiles`.
3. Call `syncFileInput()` to synchronize `imageInput.files`.
4. Re-render the preview grid, recalculating sequential badges (`#1`, `#2`, ...).
5. Update `#photoCount` text and `#identifyBtn` state.
6. If all photos are deleted (`selectedFiles.length === 0`), reset dropzone, hide `#previewContainer`, and reset `#photoCount`.
7. Retain any active AI identification advisory banner unless all photos are deleted (Decision 32).
8. Form state guarding: during `'identifying'` and `'submitting'` states, disable all delete buttons (`pointer-events-none opacity-50 cursor-not-allowed`) to prevent data race conditions mid-operation.
**Acceptance criteria:**
- [x] Each preview card displays an index badge `#N` and a top-right "✕" delete button.
- [x] Delete button meets 44×44px minimum touch target with explicit `aria-label="Remove photo #N"`.
- [x] Clicking "✕" removes only the specified photo without triggering the file dialog.
- [x] Remaining photos are dynamically re-indexed (`#1`, `#2`, ...) and `#photoCount` updates.
- [x] Deleting all photos resets dropzone, counter, and identify button.
- [x] Existing AI advisory card is preserved unless all photos are deleted.
- [x] Delete buttons are disabled/unclickable during `'identifying'` and `'submitting'` states.
**Verification:**
- [x] Template syntax check: `python manage.py check`
- [x] Unit & view tests pass: `python manage.py test tests.test_views`
**Dependencies:** Task 59
**Files likely touched:**
- `inventory/templates/inventory/intake.html`
**Estimated scope:** Medium (1 file)

---

### Task 61: i18n Spanish Translations, Automated Tests & Real Browser Verification
**Description:** Add Spanish translation strings for `"Remove photo"` / `"Eliminar foto"` and counter strings in `locale/es/LC_MESSAGES/django.po` and compile to `django.mo` via `python manage.py compile_locales`. Update and expand automated view tests in `tests/test_views.py` and `tests/test_intake.py` verifying template markup, delete button accessibility attributes, and successful form submissions with uploaded files. Create and execute a real Chrome browser automation test in scratch (`verify_intake_photo_management_browser.py`) testing:
1. Selecting 3 sample images.
2. Verifying 3 preview cards with badges `#1`, `#2`, `#3` and counter `3 / 10`.
3. Clicking delete on photo `#2`.
4. Verifying preview cards shrink to 2, badges re-index to `#1`, `#2`, and counter updates to `2 / 10`.
5. Filling out intake fields and submitting the form.
6. Verifying in the Django database that the created product has exactly 2 photos attached.
Update `CHANGELOG.md` under `[Unreleased]`. Run full test suite and Ruff linter.
**Acceptance criteria:**
- [x] All new strings localized in `locale/es/LC_MESSAGES/django.po` and compiled to `django.mo`.
- [x] Automated tests verify preview container structure, delete button ARIA labels, and intake submission.
- [x] Real Chrome browser automation script verifies deletion, re-indexing, and submission end-to-end.
- [x] All 248+ tests pass: `python manage.py test`.
- [x] Ruff linter reports 0 errors: `ruff check .`.
- [x] `CHANGELOG.md` updated under `[Unreleased]`.
**Verification:**
- [x] Command succeeds: `python manage.py compile_locales`
- [x] Full test suite passes: `python manage.py test`
- [x] Browser script succeeds: `python .gemini/antigravity/brain/b80e4db2-82cf-46b6-b07e-3885a650d010/scratch/verify_intake_photo_management_browser.py`
- [x] Linter passes: `ruff check .`
**Dependencies:** Task 60
**Files likely touched:**
- `locale/es/LC_MESSAGES/django.po`
- `locale/es/LC_MESSAGES/django.mo`
- `tests/test_views.py`
- `tests/test_intake.py`
- `CHANGELOG.md`
**Estimated scope:** Medium (5 files)

---

## Checkpoint 18: Intake Photo Preview Management Complete
- [x] Assistants can delete individual photos from preview cards without re-uploading the entire batch.
- [x] `imageInput.files` remains perfectly synchronized with client preview via standard `DataTransfer`.
- [x] Photo counter and sequential index badges (`#1`, `#2`, ...) update dynamically upon deletion.
- [x] Deleting all photos cleanly resets dropzone and disables identification button.
- [x] Delete buttons meet 44×44px touch target guidelines and are locked during async operations.
- [x] Real Chrome browser automation test passes end-to-end, and all unit tests pass with 0 regressions.

---

## Phase 19: Refined Product Lifecycle States, Dashboard Filtering & Intake AI Title Autofill

### Task 62: Domain Layer & State Machine Expansion
**Description:** Expand `ProductStatus` in `inventory/models.py` with `PRICE_PENDING = "price_pending"` and `PUBLISHED = "published"`. Implement `Product.compute_lifecycle_status()` with automatic state rules:
- `SOLD` if `self.is_sold or self.status == ProductStatus.SOLD`
- `BLOCKED` if `self.status == ProductStatus.BLOCKED`
- `AWAITING_INFO` if `self.clarifications.filter(status=ClarificationStatus.PENDING).exists()`
- `PUBLISHED` if `self.listing_links.filter(is_active=True).exists()`
- If no description (`not self.ai_description or not self.ai_description.strip()`): `DRAFT`
- If title and description, but price is None or `<= Decimal("0.00")`: `PRICE_PENDING`
- If title, description, and price `> Decimal("0.00")`: `READY`
Implement `sync_lifecycle_status()` on `Product` and connect signals on `ProductListingLink` (`post_save`, `post_delete`) and `ProductClarification` (`post_save`, `post_delete`) to trigger state recalculation. Generate and execute Django migration `0012_*.py`.
**Acceptance criteria:**
- [x] `ProductStatus` has `PRICE_PENDING` and `PUBLISHED` options with localized display names.
- [x] `compute_lifecycle_status()` handles all combinations of title, description, price, links, and clarifications.
- [x] `Product.save()` automatically updates status when not manually set to SOLD or BLOCKED.
- [x] Signals on `ProductListingLink` automatically set `PUBLISHED` on link save and revert to computed state on link delete.
- [x] Signals on `ProductClarification` revert from `AWAITING_INFO` to computed state (`PUBLISHED`, `READY`, `PRICE_PENDING`, `DRAFT`) when doubts are resolved.
- [x] Migration generated and applied cleanly: `python manage.py makemigrations && python manage.py migrate`.
**Verification:**
- [x] Command succeeds: `python manage.py makemigrations --check --dry-run`
- [x] Unit tests pass: `python manage.py test tests.test_lifecycle`
**Dependencies:** None
**Files likely touched:**
- `inventory/models.py`
- `inventory/migrations/0012_*.py`
- `tests/test_lifecycle.py`
**Estimated scope:** Medium (3 files)

---

### Task 63: Intake AI Vision Model Upgrade & Hidden Title Autofill
**Description:** Update `inventory/services/ai_service.py` so `identify_intake_product` uses model `gemini-flash-latest`. Update `ProductIntakeForm` in `inventory/forms.py` to include `ai_title` as a hidden input. Update `inventory/templates/inventory/intake.html` to render `{{ form.ai_title }}` and update the client-side `identifyBtn` handler to populate `document.getElementById('id_ai_title').value = data.identified_title` upon successful response. Update `ProductIntakeView` in `inventory/views.py` so `product.ai_title` is saved from the intake form.
**Acceptance criteria:**
- [x] `identify_intake_product` calls Google GenAI SDK with `model="gemini-flash-latest"`.
- [x] `ProductIntakeForm` includes `ai_title` field rendered with `HiddenInput`.
- [x] Client-side JS populates `#id_ai_title` when "Identificar producto" finishes.
- [x] Saving the intake form stores `ai_title` on the new `Product` instance, preventing generic title fallbacks.
**Verification:**
- [x] Unit & view tests pass: `python manage.py test tests.test_intake`
**Dependencies:** Task 62
**Files likely touched:**
- `inventory/services/ai_service.py`
- `inventory/forms.py`
- `inventory/templates/inventory/intake.html`
- `inventory/views.py`
- `tests/test_intake.py`
**Estimated scope:** Medium (4-5 files)

---

### Task 64: Dashboard Filtering, Status Counts & Staging UI Badges
**Description:** In `inventory/views.py` (`dashboard_view`), add query filtering for `status_filter == "price_pending"` and `status_filter == "published"`. Add `price_pending_count` to status counter aggregation scoped to active platform filters and search queries. In `inventory/templates/inventory/dashboard.html`, add the "Precio pendiente" button filter tab with counter badge `({{ price_pending_count }})`. In `inventory/templates/inventory/product_detail.html`, add badge styling for `PRICE_PENDING` (amber/orange badge) and `PUBLISHED` (cyan/blue badge).
**Acceptance criteria:**
- [x] Dashboard displays **"Precio pendiente"** tab between Active/Doubts with live count.
- [x] Clicking "Precio pendiente" filters catalog to items with title and description but missing price.
- [x] Counter for `price_pending_count` updates dynamically when platform or search filters are applied.
- [x] Product detail page renders distinct badges for `PRICE_PENDING` and `PUBLISHED`.
**Verification:**
- [x] View tests pass: `python manage.py test tests.test_dashboard`
**Dependencies:** Task 62, Task 63
**Files likely touched:**
- `inventory/views.py`
- `inventory/templates/inventory/dashboard.html`
- `inventory/templates/inventory/product_detail.html`
- `tests/test_dashboard.py`
**Estimated scope:** Medium (4 files)

---

### Task 65: i18n Localization, Unit & Regression Tests, and Real-Browser Verification
**Description:** Add Spanish translation strings for `"Price Pending"` / `"Precio pendiente"` and `"Published"` / `"Publicado"` in `locale/es/LC_MESSAGES/django.po` and compile to `django.mo`. Write comprehensive unit tests for all state transitions, view queries, and form saves. Execute full test suite (`python manage.py test`) ensuring all 281 tests pass with 0 regressions. Create and run a real Google Chrome verification script testing:
1. Intake form: clicking "Identificar producto" sets `ai_title` in background; item is saved in `DRAFT`.
2. Manager adds description: item auto-transitions to `PRICE_PENDING`.
3. Dashboard filter button "Precio pendiente" lists the item with live badge count.
4. Manager inputs price: item auto-transitions to `READY`.
5. Manager adds marketplace link: item auto-transitions to `PUBLISHED`.
6. Manager deletes link: item auto-reverts to `READY`.
**Acceptance criteria:**
- [x] All new strings localized in `locale/es/LC_MESSAGES/django.po` and compiled to `django.mo`.
- [x] Full automated test suite passes with 100% success (281 tests).
- [x] Real Chrome browser verification succeeds and captures screenshots for all lifecycle states.
**Verification:**
- [x] Command succeeds: `python manage.py compile_locales` (or `compilemessages`)
- [x] Full test suite passes: `python manage.py test`
- [x] Browser script succeeds: `python manage.py test tests.test_browser_lifecycle`
**Dependencies:** Task 62, Task 63, Task 64
**Files likely touched:**
- `locale/es/LC_MESSAGES/django.po`
- `locale/es/LC_MESSAGES/django.mo`
- `tests/test_lifecycle.py`
- `tests/test_browser_lifecycle.py`
**Estimated scope:** Medium (4 files)

---

## Checkpoint 19: Refined Product Lifecycle, Dashboard Filtering & Intake AI Title Complete
- [x] Product status machine implements `DRAFT`, `PRICE_PENDING`, `READY`, `PUBLISHED`, `AWAITING_INFO`, `SOLD`, `BLOCKED`.
- [x] State transitions are 100% automated on product save and link additions/deletions.
- [x] Intake pre-flight AI identification uses `gemini-flash-latest` and populates `ai_title` hidden input.
- [x] Catalog dashboard features a dedicated "Precio pendiente" filter tab with live counts.
- [x] Real Chrome browser verification script confirms end-to-end functionality.

---

## Phase 20: Installable PWA Support, VAPID Web Push Infrastructure & Live Signal Triggers

### Task 66: PWA Web App Manifest, App Icons, Meta Tags & Root Pass-Through Service Worker
**Description:** Generate branded PWA icons (`icon-192.png`, `icon-512.png`, `apple-touch-icon.png`) under `inventory/static/inventory/icons/`. Implement `manifest_view` (`/manifest.json`) and `service_worker_view` (`/sw.js`) in `inventory/views.py` and register root routes in `inventory/urls.py`. Create `inventory/templates/inventory/sw.js` with `install`, `activate`, a zero-cache pass-through `fetch` handler, a `push` event listener (rendering JSON notifications with `tag` collapsing and `navigator.setAppBadge`), and a `notificationclick` listener (focusing existing tab or opening deep-link URL). Add `<link rel="manifest">`, `theme-color`, Apple touch icon, and Service Worker registration script to `inventory/templates/inventory/base.html`.
**Acceptance criteria:**
- [x] `GET /manifest.json` returns `200 OK` with `Content-Type: application/manifest+json`, `display: "standalone"`, `scope: "/"`, and valid icon references.
- [x] `GET /sw.js` returns `200 OK` with `Content-Type: application/javascript`, `Service-Worker-Allowed: /`, and `Cache-Control: no-cache, no-store, must-revalidate`.
- [x] `/sw.js` implements pass-through `fetch` (no HTML/CSRF caching), `push`, and `notificationclick` listeners.
- [x] `base.html` includes `<link rel="manifest">`, `<meta name="theme-color" content="#059669">`, Apple PWA meta tags, and registers `/sw.js` on load.
**Verification:**
- [x] Unit tests pass: `.venv\Scripts\python.exe manage.py test tests.test_pwa_push`
**Dependencies:** None
**Files likely touched:**
- `inventory/views.py`
- `inventory/urls.py`
- `inventory/templates/inventory/sw.js`
- `inventory/templates/inventory/base.html`
- `inventory/static/inventory/icons/icon-192.png`
- `inventory/static/inventory/icons/icon-512.png`
- `inventory/static/inventory/icons/apple-touch-icon.png`
**Estimated scope:** Medium (5 files + static icons)

---

### Task 67: `PushSubscription` Model, VAPID Configuration, Key Generator Command & `push_service.py`
**Description:** Add `pywebpush>=2.0.1` to `requirements.txt`. Add `VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY`, `VAPID_CLAIMS_EMAIL`, and `PUSH_NOTIFICATIONS_LIVE_SIGNALS` to `config/settings.py` and `.env.example`. Implement the `PushSubscription` model in `inventory/models.py` (`user`, `endpoint` unique, `p256dh`, `auth`, `user_agent`, `is_active`, timestamps), generate and apply migration `0013_pushsubscription.py`, and register `PushSubscriptionAdmin` in `inventory/admin.py` with a `"Send test push notification"` admin action. Implement `inventory/management/commands/generate_vapid_keys.py` to generate ECDSA P-256 VAPID keys. Implement `inventory/services/push_service.py` with `is_push_configured()`, `send_push_to_subscription()`, `send_push_to_user()`, and `send_push_to_group()` including automatic pruning of expired subscriptions on HTTP `404`/`410 Gone`.
**Acceptance criteria:**
- [x] `PushSubscription` model and migration `0013_pushsubscription.py` created and applied cleanly.
- [x] `python manage.py generate_vapid_keys` outputs valid Base64URL `VAPID_PUBLIC_KEY` and `VAPID_PRIVATE_KEY` values.
- [x] `push_service.py` dispatches encrypted Web Push payloads via `pywebpush.webpush()` and automatically deletes subscriptions returning HTTP `404` or `410`.
- [x] `PushSubscriptionAdmin` accessible to Managers in Django Admin with `"Send test push notification"` action.
**Verification:**
- [x] Command succeeds: `.venv\Scripts\python.exe manage.py generate_vapid_keys`
- [x] Command succeeds: `.venv\Scripts\python.exe manage.py makemigrations --check --dry-run`
- [x] Unit tests pass: `.venv\Scripts\python.exe manage.py test tests.test_pwa_push`
**Dependencies:** Task 66
**Files likely touched:**
- `requirements.txt`
- `config/settings.py`
- `.env.example`
- `inventory/models.py`
- `inventory/migrations/0013_pushsubscription.py`
- `inventory/admin.py`
- `inventory/services/push_service.py`
- `inventory/management/commands/generate_vapid_keys.py`
**Estimated scope:** Medium (5-7 files)

---

### Task 68: Push Subscription JSON Endpoints, Navbar/Drawer Toggle UI & `.env`-Guarded Live Workflow Signals
**Description:** Implement authenticated JSON endpoints `push_subscribe_view` (`POST /api/push/subscribe/`), `push_unsubscribe_view` (`POST /api/push/unsubscribe/`), and `push_test_view` (`POST /api/push/test/`) in `inventory/views.py` and `inventory/urls.py`. Update `inventory/context_processors.py` to expose `VAPID_PUBLIC_KEY`, `PUSH_CONFIGURED`, and `user_has_push_subscription`. Add the `"🔔 Activar alertas"` / `"🔔 Alertas activas"` toggle button to both the desktop navbar and mobile drawer in `inventory/templates/inventory/base.html`, including client-side `PushManager.subscribe()` handling, iOS non-standalone detection hint, and `navigator.setAppBadge` synchronization. Wire live signal handlers in `inventory/models.py` guarded by `settings.PUSH_NOTIFICATIONS_LIVE_SIGNALS` for Clarification Doubts Q&A (`PENDING` -> notify `assistants`; `ANSWERED` -> notify `managers`) and Intake/Lifecycle bottlenecks (`DRAFT` creation and `PRICE_PENDING` transition -> notify `managers`).
**Acceptance criteria:**
- [x] `POST /api/push/subscribe/`, `/api/push/unsubscribe/`, and `/api/push/test/` authenticate the user, validate payloads, and manage `PushSubscription` records idempotently.
- [x] Desktop navbar (`#push-toggle-btn`) and mobile drawer (`#mobile-push-toggle-btn`) render the push toggle button and reflect active subscription state.
- [x] When `PUSH_NOTIFICATIONS_LIVE_SIGNALS=True`, creating a doubt notifies `assistants`, answering a doubt notifies `managers`, and new `DRAFT` or `PRICE_PENDING` transitions notify `managers`.
- [x] When `PUSH_NOTIFICATIONS_LIVE_SIGNALS=False`, signals do not dispatch push notifications.
**Verification:**
- [x] View and signal tests pass: `.venv\Scripts\python.exe manage.py test tests.test_pwa_push`
**Dependencies:** Task 66, Task 67
**Files likely touched:**
- `inventory/views.py`
- `inventory/urls.py`
- `inventory/context_processors.py`
- `inventory/models.py`
- `inventory/templates/inventory/base.html`
**Estimated scope:** Medium (5 files)

---

### Task 69: Bilingual Localization (`es`/`en`), Comprehensive Test Suite & Real Chrome Browser Verification
**Description:** Add Spanish translations for all new PWA and Push Notification UI strings (`Enable Alerts`, `Alerts Active`, `Send Test Push`, iOS Home Screen hint, notification titles/bodies) in `locale/es/LC_MESSAGES/django.po` and compile `django.mo` via `python manage.py compile_locales`. Write comprehensive unit, API, signal, and real Chrome browser tests in `tests/test_pwa_push.py`. Update `CHANGELOG.md`. Run `ruff check .` and the full test suite (`python manage.py test`).
**Acceptance criteria:**
- [x] All new strings translated in `locale/es/LC_MESSAGES/django.po` and compiled to `django.mo`.
- [x] `tests/test_pwa_push.py` covers manifest, service worker headers/scope, subscription CRUD endpoints, `410 Gone` pruning, `generate_vapid_keys`, `.env` signal triggers, and Chrome Service Worker registration.
- [x] Full test suite passes with 0 errors and `ruff check .` passes cleanly.
**Verification:**
- [x] Command succeeds: `.venv\Scripts\python.exe manage.py compile_locales`
- [x] Linter passes: `.venv\Scripts\ruff.exe check .`
- [x] Full test suite passes: `.venv\Scripts\python.exe manage.py test`
**Dependencies:** Task 66, Task 67, Task 68
**Files likely touched:**
- `locale/es/LC_MESSAGES/django.po`
- `locale/es/LC_MESSAGES/django.mo`
- `tests/test_pwa_push.py`
- `CHANGELOG.md`
**Estimated scope:** Medium (4 files)

---

## Checkpoint 20: Installable PWA Support, VAPID Web Push Infrastructure & Live Signal Triggers Complete
- [x] `/manifest.json` and root-scoped pass-through `/sw.js` are served and registered cleanly across pages.
- [x] PWA icons (`192x192`, `512x512`, `apple-touch-icon.png`) and meta tags are present in `base.html`.
- [x] `PushSubscription` model, admin action, `generate_vapid_keys` command, and `push_service.py` are implemented and verified.
- [x] Subscribe/unsubscribe/test JSON endpoints and navbar/drawer UI toggles work end-to-end.
- [x] `.env` flag `PUSH_NOTIFICATIONS_LIVE_SIGNALS` controls automatic signal-driven push alerts for Clarification Doubts and Draft/Price Pending bottlenecks.
- [x] All unit tests, browser tests, and Ruff lint checks pass with 0 regressions.

---

## Phase 21: Dashboard Status Toolbar Modernization & Apilación Prevention (Vertical Slice 17)

### Task 70: Horizontal Status Navigation Rail, Toolbar Decoupling & Multi-Viewport Anti-Apilación Verification
**Description:** Refactor [`inventory/templates/inventory/dashboard.html`](file:///C:/Users/Jose/antigravity/epic-tesla/inventory/templates/inventory/dashboard.html) to decouple the status navigation tabs from the action/filter toolbar (search input and platform selector). Enclose status tabs in an accessible `<nav role="tablist">` with horizontal scrolling (`overflow-x-auto`, `flex-nowrap`, `whitespace-nowrap`, hidden scrollbars) and smooth touch momentum scrolling (`-webkit-overflow-scrolling: touch`). Upgrade all status tab touch targets to $\ge 36\text{px}$ height with responsive padding and badge counters. Add Playwright multi-viewport responsive test `test_dashboard_responsive_tabs_no_apilation` in [`tests/test_dashboard_responsive.py`](file:///C:/Users/Jose/antigravity/epic-tesla/tests/test_dashboard_responsive.py) testing across 390px, 768px, 1024px, and 1440px viewports and asserting that all tabs share identical vertical offset ($\Delta \le 4\text{px}$) with zero apilación.
**Acceptance criteria:**
- [x] Status navigation tabs sit in a single horizontal scroll rail without wrapping or piling up vertically across mobile and tablet viewports.
- [x] Filter toolbar (search and platform select) is cleanly isolated beneath the status rail.
- [x] All tabs meet WCAG touch target standards ($\ge 36\text{px}$ mobile / $32\text{px}$ desktop).
- [x] Playwright multi-viewport automated test passes across 4 standard screen widths with audit screenshots captured in `browser_verification_screenshots/`.
**Verification:**
- [x] Test passes: `.venv\Scripts\python.exe manage.py test tests.test_dashboard_responsive`
**Dependencies:** None
**Files likely touched:**
- `inventory/templates/inventory/dashboard.html`
- `tests/test_dashboard_responsive.py`
**Estimated scope:** Small (2 files)

---

## Checkpoint 21: Dashboard Status Toolbar Modernization Complete
- [x] Horizontal scroll rail prevents tab apilación across mobile, tablet, laptop, and desktop viewports.
- [x] Status filter tab touch targets and counter badges satisfy WCAG standards.
- [x] Playwright multi-viewport responsive tests pass and screenshots are stored for visual audit.

---

## Phase 22: Responsive Mobile Typography & Form Readability Adaptation (Vertical Slice 18)

### Task 71: Standardize Mobile Typography Scale, Eliminate Microscopic Fonts & Prevent iOS Safari Auto-Zoom
**Description:** Audit and adapt typography across all key application templates ([`base.html`](file:///C:/Users/Jose/antigravity/epic-tesla/inventory/templates/inventory/base.html), [`dashboard.html`](file:///C:/Users/Jose/antigravity/epic-tesla/inventory/templates/inventory/dashboard.html), [`intake.html`](file:///C:/Users/Jose/antigravity/epic-tesla/inventory/templates/inventory/intake.html), [`product_detail.html`](file:///C:/Users/Jose/antigravity/epic-tesla/inventory/templates/inventory/product_detail.html), [`login.html`](file:///C:/Users/Jose/antigravity/epic-tesla/inventory/templates/registration/login.html)) and form widgets ([`inventory/forms.py`](file:///C:/Users/Jose/antigravity/epic-tesla/inventory/forms.py)). Eliminate sub-12px arbitrary font sizes (`text-[10px]`, `text-[11px]`) and static unscaled `text-xs` on primary content, buttons, labels, and badges. Enforce input font sizes $\ge 16\text{px}$ on mobile (`text-base sm:text-sm` and `@media (max-width: 640px) { input, select, textarea { font-size: 1rem !important; } }`) to prevent iOS Safari auto-zoom. Remove `maximum-scale=1.0, user-scalable=no` for WCAG 2.1 AA pinch-to-zoom compliance, and add `<meta name="text-scale" content="scale">` for OS dynamic type preferences. Add Playwright test `test_mobile_typography_and_input_font_sizes` in [`tests/test_dashboard_responsive.py`](file:///C:/Users/Jose/antigravity/epic-tesla/tests/test_dashboard_responsive.py) asserting computed input font-size $\ge 16\text{px}$ on 390x844 mobile viewport and capturing visual screenshots.
**Acceptance criteria:**
- [x] Arbitrary `text-[10px]` and `text-[11px]` classes eliminated; critical text scaled to `text-xs sm:text-sm` or `text-sm sm:text-base`.
- [x] All form inputs render at $\ge 16\text{px}$ on mobile screens preventing involuntary iOS Safari auto-zoom.
- [x] Viewport meta tag allows pinch-to-zoom up to 200% and `<meta name="text-scale" content="scale">` is active.
- [x] Full test suite (299 tests) passes cleanly and `ruff check .` passes with 0 issues.
- [x] Playwright assertions confirm computed font size $\ge 16\text{px}$ on mobile viewports.
**Verification:**
- [x] Full test suite passes: `.venv\Scripts\python.exe manage.py test`
- [x] Responsive tests pass: `.venv\Scripts\python.exe manage.py test tests.test_dashboard_responsive`
- [x] Linter passes: `.venv\Scripts\ruff.exe check .`
**Dependencies:** Task 70
**Files likely touched:**
- `inventory/templates/inventory/base.html`
- `inventory/templates/inventory/dashboard.html`
- `inventory/templates/inventory/intake.html`
- `inventory/templates/inventory/product_detail.html`
- `inventory/templates/registration/login.html`
- `inventory/forms.py`
- `tests/test_dashboard_responsive.py`
**Estimated scope:** Medium (7 files)

---

## Checkpoint 22: Responsive Mobile Typography & Form Readability Complete
- [x] All application views render legible, comfortably readable typography on smartphone screens.
- [x] Involuntary iOS Safari auto-zoom on form inputs is eliminated with computed font size $\ge 16\text{px}$.
- [x] Pinch-to-zoom and OS dynamic text scaling preferences are supported.
- [x] Automated unit and Playwright tests verify 100% compliance with zero regressions.

---

## Phase 23: Product State Change History & Audit Trail (Vertical Slice 19)

### Task 72: Domain Model `ProductStatusLog`, Helper Functions & Database Migration
**Description:** Implement `ProductStatusLog` model in `inventory/models.py` with fields: `product` (FK to `Product`, CASCADE), `from_status` (CharField choices, nullable), `to_status` (CharField choices), `changed_by` (FK to User, SET_NULL, nullable, blank), `trigger` (CharField, default=""), `notes` (TextField, default=""), and `created_at` (DateTimeField auto_now_add=True, db_index=True). Implement `log_status_change(product, from_status, to_status, user=None, trigger="", notes="")` helper function. Create and apply migration `0014_productstatuslog.py`.
**Acceptance criteria:**
- [x] `ProductStatusLog` model is defined with correct choices, indexes, and verbose names.
- [x] `log_status_change` helper creates immutable log entries and ignores no-op transitions (`from_status == to_status`).
- [x] Migration `0014_productstatuslog.py` created and applied cleanly.
- [x] Unit tests verify model constraints and log record creation.
**Verification:**
- [x] Command succeeds: `.venv\Scripts\python.exe manage.py makemigrations --check --dry-run`
- [x] Tests pass: `.venv\Scripts\python.exe manage.py test tests.test_status_history`
**Dependencies:** None
**Files likely touched:**
- `inventory/models.py`
- `inventory/migrations/0014_productstatuslog.py`
- `tests/test_status_history.py`
**Estimated scope:** Small (3 files)

---

### Task 73: Request User Context Capture Middleware & Automated Lifecycle Transition Logging
**Description:** Create `inventory/middleware.py` with `CurrentUserMiddleware` using Python's `contextvars` to thread-safely expose `get_current_user()` and `set_current_user(user)`. Register the middleware in `config/settings.py`. Hook into `Product.save()` and lifecycle transitions: detect when `initial_status != current_status`, capture acting user (explicit or from middleware), and invoke `log_status_change`. Update signals and methods (`mark_as_sold`, `mark_as_unsold`, `ProductListingLink` post_save/post_delete, `ProductClarification` post_save/post_delete) to pass appropriate triggers (`intake`, `pricing`, `staging_update`, `clarification_opened`, `clarification_resolved`, `marketplace_link_added`, `marketplace_link_removed`, `marked_sold`, `reverted_unsold`) and context notes.
**Acceptance criteria:**
- [x] `CurrentUserMiddleware` captures `request.user` during web requests and resets cleanly after response.
- [x] Transitions during `/intake/` log `None -> DRAFT` (or `READY`) attributed to the sourcing assistant.
- [x] Transitions during detail editing, doubt Q&A, and marketplace links log accurate `from_status`, `to_status`, `changed_by`, and `trigger`.
- [x] CLI/automated transitions without a request user safely record `changed_by=None` ("Sistema / Automático").
**Verification:**
- [x] Tests pass: `.venv\Scripts\python.exe manage.py test tests.test_status_history`
**Dependencies:** Task 72
**Files likely touched:**
- `inventory/middleware.py`
- `config/settings.py`
- `inventory/models.py`
- `tests/test_status_history.py`
**Estimated scope:** Medium (4 files)

---

### Task 74: Django Administration Read-Only Audit Changelist & Product Status Log Inline
**Description:** Register `ProductStatusLog` in `inventory/admin.py` with `ProductStatusLogAdmin` and `ProductStatusLogInline` inside `ProductAdmin`. Ensure complete immutability: disable add, change, and delete permissions (`has_add_permission=False`, `has_change_permission=False`, `has_delete_permission=False`). Provide list display with color-coded status badges, filters (`to_status`, `from_status`, `trigger`, `created_at`, `changed_by`), search across product ID/title/user/notes, and date hierarchy.
**Acceptance criteria:**
- [x] `ProductStatusLog` appears in Django Admin under Inventory.
- [x] Logs cannot be added, edited, or deleted via Django Admin.
- [x] `ProductStatusLogInline` renders historical timeline table on product edit pages.
- [x] Only store managers can access the changelist and inline.
**Verification:**
- [x] Tests pass: `.venv\Scripts\python.exe manage.py test tests.test_status_history`
**Dependencies:** Task 72
**Files likely touched:**
- `inventory/admin.py`
- `tests/test_status_history.py`
**Estimated scope:** Small (2 files)

---

### Task 75: Staging Product Detail UI Lifecycle Audit Trail Timeline Card
**Description:** Update `inventory/views.py` (`product_detail_view`) to prefetch and supply `status_logs` ordered by `-created_at`. In `inventory/templates/inventory/product_detail.html`, add a modern, accessible **"Historial de Estados"** timeline card displaying recent transitions. Show status badges for `from_status` $\to$ `to_status`, formatted timestamp, actor (username + role badge or System), trigger badge, and contextual note. Include a collapsible toggle if there are more than 4 entries.
**Acceptance criteria:**
- [x] Timeline card renders on `/products/<pk>/` with accurate historical transitions.
- [x] Shows who made the change (with role badge) and when (formatted localized timestamp).
- [x] Responsive design functions seamlessly across desktop and mobile ($390 \times 844$) screens.
- [x] Non-blocking and clean layout with zero layout shifts.
**Verification:**
- [x] Tests pass: `.venv\Scripts\python.exe manage.py test tests.test_status_history`
**Dependencies:** Task 72, Task 73
**Files likely touched:**
- `inventory/views.py`
- `inventory/templates/inventory/product_detail.html`
- `tests/test_status_history.py`
**Estimated scope:** Medium (3 files)

---

### Task 76: Bilingual Localization (`es`/`en`), Comprehensive Test Suite & Regression Check
**Description:** Add Spanish translation strings for all new model fields, triggers, admin titles, and timeline UI labels in `locale/es/LC_MESSAGES/django.po` and compile to `django.mo`. Write extensive unit and integration tests in `tests/test_status_history.py` covering all lifecycle permutation triggers, request user attribution, CLI/system fallback, Django admin inline, and UI rendering. Execute `ruff check .` and the full test suite (`python manage.py test`).
**Acceptance criteria:**
- [x] All new strings localized in Spanish and compiled with `python manage.py compile_locales`.
- [x] `tests/test_status_history.py` covers 100% of state change triggers and user attribution paths.
- [x] Full test suite (299+ tests) passes with 0 failures and 0 regressions.
- [x] `ruff check .` passes with 0 warnings.
**Verification:**
- [x] Command succeeds: `.venv\Scripts\python.exe manage.py compile_locales`
- [x] Linter passes: `.venv\Scripts\ruff.exe check .`
- [x] Full test suite passes: `.venv\Scripts\python.exe manage.py test`
**Dependencies:** Task 72, Task 73, Task 74, Task 75
**Files likely touched:**
- `locale/es/LC_MESSAGES/django.po`
- `locale/es/LC_MESSAGES/django.mo`
- `tests/test_status_history.py`
- `CHANGELOG.md`
**Estimated scope:** Medium (4 files)

---

## Checkpoint 23: Product State Change History & Audit Trail Complete
- [x] `ProductStatusLog` model and migration `0014_productstatuslog.py` applied.
- [x] `CurrentUserMiddleware` captures acting user during web requests; system fallback works when user is None.
- [x] All state transitions (`draft`, `price_pending`, `ready`, `published`, `awaiting_info`, `blocked`, `sold`) generate accurate log entries.
- [x] Product detail page displays an accessible visual audit timeline.
- [x] Django Admin provides an immutable read-only changelist and inline.
- [x] Full test suite passes with 0 regressions and `ruff check .` passes cleanly.

---

## Phase 24: Compilation & Docker Image Build Timestamp Display (Vertical Slice 20)

### Task 77: Version & Build Metadata Resolution Service (`inventory/services/version_service.py`)
**Description:** Create `inventory/services/version_service.py` with `get_build_info()`. Implement cascading resolution: (1) environment variables (`APP_BUILD_TIME`, `APP_BUILD_COMMIT`, `APP_VERSION`, `APP_ENV`), (2) filesystem check for baked Docker files (`/app/build_date.txt` and `/app/build_commit.txt` or project root), (3) Git fallback when running locally (`git log -1` and `git rev-parse --short HEAD`), and (4) default development fallback (`"Desarrollo local"` / `"Local Development"`). Cache the parsed result in memory so subsequent calls incur zero subprocess or disk I/O.
**Acceptance criteria:**
- [x] `get_build_info()` resolves build timestamp, short commit SHA, and environment badge.
- [x] Environment variables override filesystem and Git metadata.
- [x] In-memory caching avoids repetitive shell execution or disk reads.
- [x] Gracefully handles missing Git binaries, missing repo metadata, and empty environment variables without raising exceptions.
**Verification:**
- [x] Command succeeds: `.venv\Scripts\python.exe manage.py test tests.test_build_info`
**Dependencies:** None
**Files likely touched:**
- `inventory/services/version_service.py`
- `tests/test_build_info.py`
**Estimated scope:** Small (2 files)

---

### Task 78: Global Template Context Processor & Django Settings Registration
**Description:** Implement `build_info` context processor in `inventory/context_processors.py` that exposes the `build_info` dictionary to all Django templates. Add fallback settings in `config/settings.py` (`APP_BUILD_TIME`, `APP_BUILD_COMMIT`, `APP_VERSION`, `APP_ENV`) read from `os.getenv()`, and register `'inventory.context_processors.build_info'` in `TEMPLATES[0]['OPTIONS']['context_processors']`.
**Acceptance criteria:**
- [x] `inventory/context_processors.py` contains `build_info(request)`.
- [x] Context processor registered in `config/settings.py`.
- [x] `build_info` context dictionary is available in every template context (authenticated and unauthenticated).
**Verification:**
- [x] Command succeeds: `.venv\Scripts\python.exe manage.py check`
- [x] Tests pass: `.venv\Scripts\python.exe manage.py test tests.test_build_info`
**Dependencies:** Task 77
**Files likely touched:**
- `inventory/context_processors.py`
- `config/settings.py`
- `tests/test_build_info.py`
**Estimated scope:** Small (3 files)

---

### Task 79: Dockerfile & CI/CD Workflow Metadata Injection
**Description:** Update `Dockerfile` to accept `ARG BUILD_TIME=""`, `ARG BUILD_COMMIT=""`, and `ARG APP_VERSION="1.0.0"`, exporting them as `ENV APP_BUILD_TIME`, `ENV APP_BUILD_COMMIT`, and `ENV APP_VERSION`. Add a build step in `Dockerfile` that writes `/app/build_date.txt` automatically if `BUILD_TIME` was not provided, guaranteeing every `docker build .` captures the exact build execution timestamp. Update `.github/workflows/ci.yml` in both `docker-build-and-smoke-test` and `publish-image` jobs to pass dynamic `BUILD_TIME` and `BUILD_COMMIT` build arguments.
**Acceptance criteria:**
- [x] `Dockerfile` defines `ARG` and `ENV` for `BUILD_TIME`, `BUILD_COMMIT`, and `APP_VERSION`.
- [x] `Dockerfile` generates `/app/build_date.txt` at build time if `BUILD_TIME` is not supplied.
- [x] `.github/workflows/ci.yml` passes build timestamp and Git SHA during container build & push.
- [x] Non-root execution (`USER appuser`) and security constraints remain preserved.
**Verification:**
- [x] Command succeeds: `.venv\Scripts\ruff.exe check .`
- [x] Docker configuration check: syntax and schema verification
**Dependencies:** Task 77, Task 78
**Files likely touched:**
- `Dockerfile`
- `.github/workflows/ci.yml`
**Estimated scope:** Small (2 files)

---

### Task 80: Footer UI Modernization & Responsive Layout in `base.html`
**Description:** Modernize the application footer in `inventory/templates/inventory/base.html` to display the compilation metadata. Include: (1) the platform tagline/copyright, (2) an accessible, responsive horizontal flex rail containing `⏱️ Build: <build_time>` (`id="footer-build-time"`), `🔖 Commit: <commit_short>` (`id="footer-build-sha"`), and an environment status badge (`PROD`, `STAGING`, `DEV`). Ensure mobile responsiveness with `flex-wrap justify-center gap-x-2 gap-y-1` and `text-[11px] sm:text-xs`, preventing horizontal overflow on $390 \times 844$ viewports.
**Acceptance criteria:**
- [x] Footer renders build timestamp, commit hash, and environment badge across all pages (`/dashboard/`, `/intake/`, `/products/<pk>/`, `/login/`).
- [x] Elements feature standard DOM IDs (`#footer-build-time`, `#footer-build-sha`).
- [x] Layout flows seamlessly on mobile viewports without horizontal scrollbars or clipping.
- [x] Conforms to WCAG color contrast standards.
**Verification:**
- [x] Tests pass: `.venv\Scripts\python.exe manage.py test tests.test_build_info`
**Dependencies:** Task 77, Task 78
**Files likely touched:**
- `inventory/templates/inventory/base.html`
- `tests/test_build_info.py`
**Estimated scope:** Small (2 files)

---

### Task 81: Bilingual Localization, Comprehensive Unit Tests & Full Regression Check
**Description:** Add Spanish translation strings for `"Build:"`, `"Commit:"`, `"Development"`, `"Production"`, and `"Staging"` in `locale/es/LC_MESSAGES/django.po` and compile to `django.mo`. Write extensive unit tests in `tests/test_build_info.py` validating environment variable parsing, filesystem fallbacks, Git fallbacks, template rendering, and locale switching. Run `ruff check .` and the full regression suite (`python manage.py test`).
**Acceptance criteria:**
- [x] Spanish translations compiled in `django.mo`.
- [x] `tests/test_build_info.py` tests all fallback layers and template rendering.
- [x] Full test suite (314+ tests) passes with 0 failures and 0 errors.
- [x] `ruff check .` passes with 0 warnings.
**Verification:**
- [x] Command succeeds: `.venv\Scripts\python.exe manage.py compile_locales`
- [x] Linter passes: `.venv\Scripts\ruff.exe check .`
- [x] Full test suite passes: `.venv\Scripts\python.exe manage.py test`
**Dependencies:** Task 77, Task 78, Task 79, Task 80
**Files likely touched:**
- `locale/es/LC_MESSAGES/django.po`
- `locale/es/LC_MESSAGES/django.mo`
- `tests/test_build_info.py`
- `CHANGELOG.md`
**Estimated scope:** Medium (4 files)

---

## Checkpoint 24: Build Compilation & Version Info Complete
- [x] Build timestamp, commit SHA, and environment badge display properly in footer across all views and viewports.
- [x] Docker builds automatically bake in build metadata.
- [x] Local development cleanly falls back to Git commit information.
- [x] All unit and regression tests pass with 0 failures.
- [x] `ruff check .` passes cleanly.

---

## Phase 25: Intake AI Valuation & Reference Pricing (Vertical Slice 21)

### Task 82: Domain Model Expansion & Database Migration (`inventory/models.py`, `inventory/migrations/0015_product_estimated_prices.py`, `inventory/admin.py`)
**Description:** Add `estimated_retail_price` and `estimated_resale_price` decimal fields to the `Product` model in `inventory/models.py`. Both fields should allow `null=True, blank=True`, validate non-negative values up to `9999999.99` with `max_digits=10, decimal_places=2`, and provide translatable `verbose_name` and `help_text`. Generate migration `0015_product_estimated_prices.py` and apply it cleanly. Update `inventory/admin.py` to display the new fields in `ProductAdmin` list display and fieldsets.
**Acceptance criteria:**
- [x] `Product.estimated_retail_price` and `Product.estimated_resale_price` defined in `inventory/models.py`.
- [x] Migration `0015_product_estimated_prices.py` generated and applied cleanly to SQLite.
- [x] `ProductAdmin` in `inventory/admin.py` exposes both valuation fields in `list_display`, `fieldsets`, or `readonly_fields`.
- [x] Admin and model validations enforce non-negative values.
**Verification:**
- [x] Command succeeds: `.venv\Scripts\python.exe manage.py makemigrations --check --dry-run`
- [x] Command succeeds: `.venv\Scripts\python.exe manage.py migrate`
- [x] Model checks pass: `.venv\Scripts\python.exe manage.py check`
**Dependencies:** None
**Files likely touched:**
- `inventory/models.py`
- `inventory/migrations/0015_product_estimated_prices.py`
- `inventory/admin.py`
**Estimated scope:** Small (3 files)

---

### Task 83: AI Service Schema & Prompt Upgrade (`inventory/services/ai_service.py`, `inventory/views.py`)
**Description:** Update `IntakePreflightSchema` in `inventory/services/ai_service.py` to add `estimated_retail_price: Optional[float] = None` and `estimated_resale_price: Optional[float] = None` with descriptive field annotations. Update `PREFLIGHT_ES_INSTRUCTION` and `PREFLIGHT_EN_INSTRUCTION` to evaluate original new retail MSRP and realistic second-hand market value (Wallapop, Vinted, eBay in €), explicitly instructing the model to return `null` if the item is unbranded or impossible to estimate. Ensure `identify_intake_product()` rounds float values to 2 decimal places and handles nulls gracefully. Update `intake_identify_view` in `inventory/views.py` to pass both fields in the JSON response payload.
**Acceptance criteria:**
- [x] `IntakePreflightSchema` supports `estimated_retail_price` and `estimated_resale_price`.
- [x] Both Spanish and English preflight instructions guide Gemini to appraise new retail MSRP and used resale value in Euros (€).
- [x] `identify_intake_product()` returns clean float/Decimal values rounded to 2 decimal places, or `None` if unable to value.
- [x] `intake_identify_view` returns `estimated_retail_price` and `estimated_resale_price` in the JSON response dictionary.
**Verification:**
- [x] Unit tests pass: `.venv\Scripts\python.exe manage.py test tests.test_ai_service`
- [x] Linter passes: `.venv\Scripts\ruff.exe check inventory/services/ai_service.py inventory/views.py`
**Dependencies:** Task 82
**Files likely touched:**
- `inventory/services/ai_service.py`
- `inventory/views.py`
**Estimated scope:** Small (2 files)

---

### Task 84: Intake Form & Mobile UI Valuation Integration (`inventory/forms.py`, `inventory/templates/inventory/intake.html`)
**Description:** Update `ProductIntakeForm` in `inventory/forms.py` to include `estimated_retail_price` and `estimated_resale_price` using `forms.HiddenInput` widgets. In `inventory/templates/inventory/intake.html`, render `#advisoryValuationContainer` inside `#aiAdvisoryBanner` displaying cards for "PVP Nuevo (MSRP)" and "Reventa estimada". Beneath the target sale price input (`#id_sale_price`), render benchmark badges and a one-click button "✨ Usar precio de reventa estimado" (`#btnUseEstimatedResale`) that fills `#id_sale_price` with `data.estimated_resale_price` when clicked. Update the client-side JavaScript to populate the hidden fields upon receiving the preflight identification JSON.
**Acceptance criteria:**
- [x] `ProductIntakeForm` binds `estimated_retail_price` and `estimated_resale_price` as hidden inputs.
- [x] When the assistant clicks "Identificar producto", the valuation badges in `#advisoryValuationContainer` update with the formatted prices or hide gracefully if `null`.
- [x] Benchmark reference badges and `#btnUseEstimatedResale` button appear below `#id_sale_price`.
- [x] Clicking "Usar precio de reventa estimado" populates `#id_sale_price.value` with the detected resale price.
- [x] Submitting the intake form persists both values into the newly created `Product` record.
**Verification:**
- [x] Tests pass: `.venv\Scripts\python.exe manage.py test tests.test_intake`
- [x] Linter passes: `.venv\Scripts\ruff.exe check inventory/forms.py`
**Dependencies:** Task 82, Task 83
**Files likely touched:**
- `inventory/forms.py`
- `inventory/templates/inventory/intake.html`
**Estimated scope:** Medium (2 files)

---

### Task 85: Staging Product Detail View Reference Benchmarks (`inventory/templates/inventory/product_detail.html`)
**Description:** In `inventory/templates/inventory/product_detail.html`, inside the Pricing & Status section adjacent to the manager's `Sale Price (€)` input (`#id_sale_price`), render benchmark badges displaying: (1) `PVP Nuevo (MSRP): €XX.XX`, (2) `Reventa estimada: €YY.YY`, and (3) an optional discount-to-new percentage badge if both retail and sale price exist. For managers (`can_manage`), provide a quick-click pill "Aplicar reventa (€YY.YY)" that populates `#id_sale_price` without overwriting unless explicitly tapped. Gracefully display "—" if valuation is not available.
**Acceptance criteria:**
- [x] Product detail view displays benchmark badges `#ref-retail-price` and `#ref-resale-price` near `#id_sale_price`.
- [x] "Aplicar reventa" quick button populates `#id_sale_price` on click.
- [x] Layout remains responsive on mobile screens ($390 \times 844$) without horizontal scroll or layout shifts.
- [x] Graceful fallback displayed when valuation is null or unestimated.
**Verification:**
- [x] Unit tests pass: `.venv\Scripts\python.exe manage.py test tests.test_views`
- [x] Template validation: no unclosed tags or syntax errors.
**Dependencies:** Task 82, Task 83, Task 84
**Files likely touched:**
- `inventory/templates/inventory/product_detail.html`
**Estimated scope:** Small (1 file)

---

### Task 86: Bilingual Localization, Automated Unit & Integration Tests & Regression Verification (`locale/es/LC_MESSAGES/django.po`, `locale/es/LC_MESSAGES/django.mo`, `tests/test_ai_valuation.py`, `CHANGELOG.md`)
**Description:** Add Spanish translations for all new strings ("Estimated Retail Price (€)", "Estimated Resale Price (€)", "Est. New Retail (MSRP)", "Est. Used Resale", "Usar precio de reventa estimado", "Aplicar reventa", etc.) in `locale/es/LC_MESSAGES/django.po` and compile to `django.mo`. Create a dedicated test suite `tests/test_ai_valuation.py` covering: (1) Pydantic schema validation with valid floats, integer values, nulls, and missing fields; (2) Mock Gemini response in `identify_intake_product` parsing valuation; (3) `ProductIntakeForm` binding and saving `estimated_retail_price` and `estimated_resale_price`; (4) Product detail view rendering reference benchmarks; (5) Null valuation handling; (6) Validation limits (non-negative, max digits). Run `ruff check .` and the full regression test suite (323+ tests).
**Acceptance criteria:**
- [x] Spanish translations compiled in `django.mo`.
- [x] `tests/test_ai_valuation.py` covers schema validation, form binding, view rendering, and edge cases.
- [x] Full test suite (323+ tests) passes with 0 failures and 0 errors.
- [x] `ruff check .` passes cleanly with 0 warnings.
- [x] `CHANGELOG.md` updated documenting Phase 25 additions.
**Verification:**
- [x] Command succeeds: `.venv\Scripts\python.exe manage.py compile_locales`
- [x] Linter passes: `.venv\Scripts\ruff.exe check .`
- [x] Targeted test succeeds: `.venv\Scripts\python.exe manage.py test tests.test_ai_valuation`
- [x] Full test suite succeeds: `.venv\Scripts\python.exe manage.py test`
**Dependencies:** Task 82, Task 83, Task 84, Task 85
**Files likely touched:**
- `locale/es/LC_MESSAGES/django.po`
- `locale/es/LC_MESSAGES/django.mo`
- `tests/test_ai_valuation.py`
- `CHANGELOG.md`
**Estimated scope:** Medium (4 files)

---

## Checkpoint 25: Intake AI Valuation & Reference Pricing Complete
- [x] Model fields `estimated_retail_price` and `estimated_resale_price` migrated and registered in admin.
- [x] AI preflight scan parses and returns new MSRP and secondhand resale price estimates in € or null.
- [x] Intake mobile view displays reference valuation cards and provides one-click button to adopt resale price.
- [x] Staging product detail view displays reference benchmark badges beside manager sale price input with quick-apply action.
- [x] Bilingual localization compiled and verified.
- [x] All unit and regression tests pass with 0 failures.
- [x] `ruff check .` passes cleanly.

---

## Phase 26: Consolidated Intake Session Notifications & Debounced Alerts (Vertical Slice 22)

### Task 87: Domain Model `IntakeBatchSession`, `Product.batch_session` Foreign Key, Migration `0016_intake_batch_session.py` & Django Admin Registration (`inventory/models.py`, `inventory/migrations/0016_intake_batch_session.py`, `inventory/admin.py`)
**Description:** Implement the `IntakeBatchSession` domain model in `inventory/models.py` with fields: `assistant` (FK User), `started_at` (DateTimeField), `last_activity_at` (DateTimeField, db_index=True), `product_count` (PositiveIntegerField, default=1), `is_notified` (BooleanField, default=False, db_index=True), `closed_at` (DateTimeField, null=True, blank=True), and timestamps. Add compound indexes on `["is_notified", "last_activity_at"]` and `["assistant", "is_notified"]`. Add foreign key `batch_session = models.ForeignKey(IntakeBatchSession, null=True, blank=True, on_delete=models.SET_NULL, related_name="products")` to the `Product` model. Generate migration `0016_intake_batch_session.py` and apply it cleanly. Register `IntakeBatchSessionAdmin` in `inventory/admin.py` with `list_display`, `list_filter`, and a read-only tabular inline of associated products.
**Acceptance criteria:**
- [x] `IntakeBatchSession` model created with all required fields, indexes, and string representation.
- [x] `Product.batch_session` foreign key added with `on_delete=models.SET_NULL` and `related_name="products"`.
- [x] Migration `0016_intake_batch_session.py` generated and applied cleanly without errors.
- [x] `IntakeBatchSessionAdmin` registered in `manager_admin_site` with `ProductInline` and searchable assistant fields.
**Verification:**
- [x] Command succeeds: `.venv\Scripts\python.exe manage.py makemigrations --check --dry-run`
- [x] Command succeeds: `.venv\Scripts\python.exe manage.py migrate`
- [x] Django check passes: `.venv\Scripts\python.exe manage.py check`
**Dependencies:** None
**Files likely touched:**
- `inventory/models.py`
- `inventory/migrations/0016_intake_batch_session.py`
- `inventory/admin.py`
**Estimated scope:** Small (3 files)

---

### Task 88: Sourcing Session Service Engine & Configuration Settings (`config/settings.py`, `inventory/services/intake_batch_service.py`)
**Description:** Add `INTAKE_SESSION_DEBOUNCE_MINUTES` setting in `config/settings.py` (default: 15, reading from `os.getenv`). Create `inventory/services/intake_batch_service.py` implementing: (1) `get_debounce_minutes()` helper; (2) `record_product_intake(product, assistant=None)` to find an active un-notified session within the debounce window or instantiate a new session, increment `product_count`, update `last_activity_at`, and assign `product.batch_session`; (3) `process_pending_intake_batches(debounce_minutes=None, dry_run=False)` to query expired unnotified sessions (`is_notified=False` and `last_activity_at <= now - window`), format bilingual push notifications (`📦 Lote completado: %(count)s nuevos productos`), dispatch them to `ROLE_MANAGER` via `send_push_to_group`, and flag `is_notified=True` with `closed_at=now()`.
**Acceptance criteria:**
- [x] `INTAKE_SESSION_DEBOUNCE_MINUTES` defined in `config/settings.py` with integer fallback to 15.
- [x] `record_product_intake()` groups uploads within 15 minutes into the same `IntakeBatchSession` and sets `product.batch_session`.
- [x] Uploads occurring after the 15-minute window or after session closure initiate a new `IntakeBatchSession`.
- [x] `process_pending_intake_batches()` queries only unnotified expired sessions, formats title and body, dispatches push alerts, and marks sessions closed/notified idempotently.
- [x] `dry_run=True` reports what would be processed without mutating records or sending Web Push alerts.
**Verification:**
- [x] Unit tests pass: `.venv\Scripts\python.exe manage.py test tests.test_intake_batch_notifications`
- [x] Linter passes: `.venv\Scripts\ruff.exe check inventory/services/intake_batch_service.py config/settings.py`
**Dependencies:** Task 87
**Files likely touched:**
- `config/settings.py`
- `inventory/services/intake_batch_service.py`
**Estimated scope:** Small (2 files)

---

### Task 89: Lifecycle Post-Save Signal Refactoring & Urgent Alert Preservation (`inventory/models.py`, `tests/test_pwa_push.py`)
**Description:** Refactor `notify_managers_on_product_lifecycle_save` post-save signal in `inventory/models.py`. When a product is created in `ProductStatus.DRAFT`, suppress the immediate `send_push_to_group` call and instead invoke `record_product_intake(product=instance, assistant=instance.created_by)`. Opportunistically call `process_pending_intake_batches()` to clean up any past expired sessions. Crucially verify that immediate notifications for `PRICE_PENDING` and all `ProductClarification` question/answer signals remain instant and untouched. Update existing signal tests in `tests/test_pwa_push.py` to reflect the debounced batch behavior for draft products.
**Acceptance criteria:**
- [x] Creating a draft product no longer dispatches an immediate individual Web Push alert to managers.
- [x] The created draft product is assigned to the assistant's active `IntakeBatchSession`.
- [x] Immediate alerts for `PRICE_PENDING` still fire immediately when a product transitions to price pending.
- [x] Immediate alerts for clarification questions and resolved answers in `notify_assistant_on_clarification_save` and `notify_manager_on_clarification_answer` continue firing immediately.
- [x] Existing signal test in `tests/test_pwa_push.py` updated to verify debounced intake recording.
**Verification:**
- [x] Tests pass: `.venv\Scripts\python.exe manage.py test tests.test_pwa_push`
- [x] Linter passes: `.venv\Scripts\ruff.exe check inventory/models.py tests/test_pwa_push.py`
**Dependencies:** Task 87, Task 88
**Files likely touched:**
- `inventory/models.py`
- `tests/test_pwa_push.py`
**Estimated scope:** Small (2 files)

---

### Task 90: Management Command `process_intake_batches` for CLI & Automated Cron Execution (`inventory/management/commands/process_intake_batches.py`)
**Description:** Create `inventory/management/commands/process_intake_batches.py` exposing CLI command `python manage.py process_intake_batches`. Support `--debounce-minutes` (integer override) and `--dry-run` (simulation mode) options. The command executes `process_pending_intake_batches()` and outputs a clean, human-readable summary of processed sessions and dispatched push alerts to `stdout`.
**Acceptance criteria:**
- [x] Command `process_intake_batches` registered and callable via `manage.py`.
- [x] `--debounce-minutes` flag allows overriding the default inactivity window.
- [x] `--dry-run` flag executes in simulation mode without updating database records or dispatching push alerts.
- [x] Stdout reports the exact number of expired batches found and notifications sent.
**Verification:**
- [x] Command succeeds: `.venv\Scripts\python.exe manage.py process_intake_batches --dry-run`
- [x] Command succeeds: `.venv\Scripts\python.exe manage.py process_intake_batches --help`
**Dependencies:** Task 88
**Files likely touched:**
- `inventory/management/commands/process_intake_batches.py`
**Estimated scope:** Small (1 file)

---

### Task 91: Bilingual Translations, Comprehensive Automated Test Suite & Regression Verification (`locale/es/LC_MESSAGES/django.po`, `locale/es/LC_MESSAGES/django.mo`, `tests/test_intake_batch_notifications.py`, `CHANGELOG.md`)
**Description:** Add Spanish translations for all new strings ("Intake Batch Session", "Intake Batch Sessions", "Started At", "Last Activity At", "Product Count", "Is Notified", "Closed At", "📦 Lote completado: %(count)s nuevos productos", "📦 Lote completado: %(count)s productos catalogados por %(assistant)s", "Toca para revisar las prendas en el panel de staging.") in `locale/es/LC_MESSAGES/django.po` and compile to `django.mo`. Build a dedicated test suite `tests/test_intake_batch_notifications.py` covering: (1) sequential upload grouping into single session; (2) inactivity window debounce expiration; (3) single consolidated push dispatch with correct count and URL `/dashboard/?status=draft`; (4) idempotency (no duplicate dispatch on second pass); (5) independent session tracking per assistant; (6) creation of new session after previous session closed; (7) CLI command execution with `--dry-run` and live modes; (8) isolation ensuring clarifications and price pending alerts remain instant. Update `CHANGELOG.md` with Phase 26 details and verify full test suite (337+ tests).
**Acceptance criteria:**
- [x] Spanish translations compiled in `django.mo` with 0 fuzzy or missing entries.
- [x] Comprehensive test suite in `tests/test_intake_batch_notifications.py` passes 100%.
- [x] Full regression suite (337+ tests) passes with 0 failures and 0 errors.
- [x] `ruff check .` passes with 0 warnings.
- [x] `CHANGELOG.md` updated with Phase 26 release notes.
**Verification:**
- [x] Command succeeds: `.venv\Scripts\python.exe manage.py compile_locales`
- [x] Targeted tests pass: `.venv\Scripts\python.exe manage.py test tests.test_intake_batch_notifications`
- [x] Full test suite passes: `.venv\Scripts\python.exe manage.py test`
- [x] Linter passes: `.venv\Scripts\ruff.exe check .`
**Dependencies:** Task 87, Task 88, Task 89, Task 90
**Files likely touched:**
- `locale/es/LC_MESSAGES/django.po`
- `locale/es/LC_MESSAGES/django.mo`
- `tests/test_intake_batch_notifications.py`
- `CHANGELOG.md`
**Estimated scope:** Medium (4 files)

---

## Checkpoint 26: Consolidated Intake Session Notifications Complete
- [x] `IntakeBatchSession` model and migration `0016_intake_batch_session.py` applied cleanly and registered in admin.
- [x] Uploading consecutive products during intake groups them under one `IntakeBatchSession` without sending individual push alerts.
- [x] After 15 minutes of inactivity, a single consolidated push alert is dispatched to store managers with the accurate batch count.
- [x] Management command `process_intake_batches` operates reliably in live and dry-run modes.
- [x] Urgent clarification questions and price pending notifications continue to notify immediately without debouncing.
- [x] Bilingual localization compiled and verified.
- [x] All unit and regression tests pass with 0 failures.
- [x] `ruff check .` passes cleanly.

---

## Phase 27: Sale Channel Tracking on Sold Products (Vertical Slice 23)

### Task 92: Domain Model Expansion, Migrations & Admin Registration (`inventory/models.py`, `inventory/migrations/0017_product_sale_channel.py`, `inventory/admin.py`)
**Description:** Implement `SaleChannelType` text choices (`in_store`, `marketplace`, `other`) in `inventory/models.py`. Extend `Product` with `sold_channel_type` (CharField, choices, blank=True, db_index=True), `sold_marketplace` (ForeignKey to `MarketplaceSite`, null=True, blank=True, on_delete=models.SET_NULL, related_name="sold_products"), and `sold_channel_notes` (CharField, max_length=255, blank=True). Add `sale_channel_display` property/method. Update `mark_as_sold(self, price=None, user=None, channel_type=None, marketplace=None, notes=None, commit=True)` and `mark_as_unsold(self, user=None, commit=True)`. Generate and apply database migration `0017_product_sale_channel.py`. Register `sale_channel_display_col` in `ProductAdmin.list_display`, add `sold_channel_type` and `sold_marketplace` to `list_filter`, and add a dedicated fieldset for sale details in `inventory/admin.py`.
**Acceptance criteria:**
- [x] `SaleChannelType` choices defined in `inventory/models.py`.
- [x] `sold_channel_type`, `sold_marketplace`, and `sold_channel_notes` added to `Product` model.
- [x] `sale_channel_display` returns localized string for in-store, marketplace, and other.
- [x] `mark_as_sold` and `mark_as_unsold` methods handle channel fields.
- [x] Migration `0017_product_sale_channel.py` created and applied cleanly.
- [x] `ProductAdmin` renders sale channel columns, filters, and fieldset.
**Verification:**
- [x] Command succeeds: `.venv\Scripts\python.exe manage.py makemigrations inventory --check --dry-run`
- [x] Migration applied: `.venv\Scripts\python.exe manage.py migrate`
- [x] Unit tests pass: `.venv\Scripts\python.exe manage.py test tests.test_models`
**Dependencies:** None
**Files likely touched:**
- `inventory/models.py`
- `inventory/admin.py`
- `inventory/migrations/0017_product_sale_channel.py`
**Estimated scope:** Medium (3 files)

---

### Task 93: Form Validation & Lifecycle Channel Logic (`inventory/forms.py`)
**Description:** Update `ProductUpdateForm` in `inventory/forms.py` to include `sold_channel_type`, `sold_marketplace`, and `sold_channel_notes`. Implement conditional validation in `clean()`: when `is_sold=True` or `status=ProductStatus.SOLD`, `sold_channel_type` is required; when `sold_channel_type == 'marketplace'`, `sold_marketplace` is required; when `is_sold=False` and status is not `sold`, reset channel fields to blank/null.
**Acceptance criteria:**
- [x] Form fields `sold_channel_type`, `sold_marketplace`, and `sold_channel_notes` defined on `ProductUpdateForm`.
- [x] Marking product as sold without `sold_channel_type` raises validation error.
- [x] Choosing `marketplace` without `sold_marketplace` raises validation error on `sold_marketplace`.
- [x] Unchecking `is_sold` resets channel fields cleanly.
**Verification:**
- [x] Unit tests pass: `.venv\Scripts\python.exe manage.py test tests.test_intake`
**Dependencies:** Task 92
**Files likely touched:**
- `inventory/forms.py`
**Estimated scope:** Small (1 file)

---

### Task 94: Staging Product Detail UI Integration with Dynamic Selector & Quick-Picks (`inventory/views.py`, `inventory/templates/inventory/product_detail.html`)
**Description:** Update `product_detail_view` in `inventory/views.py` and template `inventory/templates/inventory/product_detail.html` to integrate the sale channel selector into the staging detail view. Progressive disclosure: when `#id_is_sold` checkbox is checked, display `#soldChannelContainer`. Provide 1-click quick-pick buttons for "🏪 Tienda física" and active published marketplace links (`product.listing_links.filter(is_active=True)`). When viewing an already sold product, render a prominent status badge displaying the channel, sale price, date, and notes. Update `ProductStatusLog` audit trail logging to incorporate sales channel info.
**Acceptance criteria:**
- [x] Checkbox `#id_is_sold` progressively shows/hides the sale channel inputs.
- [x] Quick-picker pills enable 1-click selection of In-Store and active published platforms.
- [x] Prominent badge displayed for sold products with channel, price, and timestamp.
- [x] Updating sold product through `product_detail_view` persists channel and creates informative `ProductStatusLog` entry.
**Verification:**
- [x] Targeted tests pass: `.venv\Scripts\python.exe manage.py test tests.test_views`
**Dependencies:** Task 92, Task 93
**Files likely touched:**
- `inventory/views.py`
- `inventory/templates/inventory/product_detail.html`
**Estimated scope:** Medium (2 files)

---

### Task 95: Dashboard Catalog Filtering & Product Card Channel Badges (`inventory/views.py`, `inventory/templates/inventory/dashboard.html`)
**Description:** Update `dashboard_view` in `inventory/views.py` to support channel sub-filtering when viewing the sold tab (`?status=sold&channel=in_store`, `?status=sold&channel=marketplace`, `?status=sold&channel=marketplace&platform=<slug>`). Calculate counts for channels (`in_store_count`, `marketplace_count`). In `inventory/templates/inventory/dashboard.html`, display sub-filter navigation pills and render channel badges on each sold product card (e.g. `🏪 Tienda`, `🌐 Wallapop`). Preserve search and pagination state across filters.
**Acceptance criteria:**
- [x] Sold product cards in dashboard display channel badge next to sold badge.
- [x] Sub-filter buttons/dropdown allow filtering sold products by In-Store, Marketplaces, or All Channels.
- [x] Counts accurately reflect total items per channel.
- [x] Pagination and search queries are preserved.
**Verification:**
- [x] Targeted tests pass: `.venv\Scripts\python.exe manage.py test tests.test_views`
**Dependencies:** Task 92, Task 94
**Files likely touched:**
- `inventory/views.py`
- `inventory/templates/inventory/dashboard.html`
**Estimated scope:** Medium (2 files)

---

### Task 96: Bilingual Localization, Comprehensive Automated Test Suite & Full Regression Check (`locale/es/LC_MESSAGES/django.po`, `locale/es/LC_MESSAGES/django.mo`, `tests/test_sale_channel.py`, `CHANGELOG.md`)
**Description:** Add Spanish translation entries in `locale/es/LC_MESSAGES/django.po` for all new tokens ("In-Store / Physical Store", "Online Marketplace", "Other / Direct Sale", "Sale Channel Type", "Sold Marketplace", "Sale Reference / Notes", "Please select where this product was sold.", "Please select the marketplace platform where the product was sold.", "Sold in-store", "Sold on %(marketplace)s", etc.) and compile to `django.mo`. Build a dedicated test suite `tests/test_sale_channel.py` validating: (1) model choices and `sale_channel_display`; (2) `mark_as_sold` and `mark_as_unsold`; (3) foreign key `SET_NULL` cascade safety; (4) form conditional validation errors and successes; (5) view POST execution and audit log creation; (6) dashboard filtering by channel with counts; (7) admin display and permissions. Update `CHANGELOG.md` under `## [Unreleased]`. Run full regression suite and linter.
**Acceptance criteria:**
- [x] Spanish translations compiled with 0 errors.
- [x] Test suite in `tests/test_sale_channel.py` passes 100%.
- [x] Full regression suite (349+ tests) passes with 0 failures and 0 errors.
- [x] `ruff check .` passes with 0 warnings.
- [x] `CHANGELOG.md` updated with Phase 27 entries.
**Verification:**
- [x] Command succeeds: `.venv\Scripts\python.exe manage.py compile_locales`
- [x] Targeted tests pass: `.venv\Scripts\python.exe manage.py test tests.test_sale_channel`
- [x] Full test suite passes: `.venv\Scripts\python.exe manage.py test`
- [x] Linter passes: `.venv\Scripts\ruff.exe check .`
**Dependencies:** Task 92, Task 93, Task 94, Task 95
**Files likely touched:**
- `locale/es/LC_MESSAGES/django.po`
- `locale/es/LC_MESSAGES/django.mo`
- `tests/test_sale_channel.py`
- `CHANGELOG.md`
**Estimated scope:** Medium (4 files)

---

## Checkpoint 27: Sale Channel Tracking Complete
- [x] `SaleChannelType` and sale channel fields on `Product` with migration `0017_product_sale_channel.py` applied cleanly.
- [x] Form validation strictly requires channel selection when marking products as sold.
- [x] Marketplace sales link to `MarketplaceSite` with `SET_NULL` protection.
- [x] Product detail staging view features dynamic channel selector with 1-click published platform shortcuts.
- [x] Catalog dashboard displays channel badges on cards and supports sub-filtering sold inventory by channel.
- [x] Spanish localization compiled and verified.
- [x] All unit and regression tests pass with 0 failures.
- [x] `ruff check .` passes cleanly.
- [x] `IntakeBatchSession` model and migration `0016_intake_batch_session.py` applied cleanly and registered in admin.
- [x] Uploading consecutive products during intake groups them under one `IntakeBatchSession` without sending individual push alerts.
- [x] After 15 minutes of inactivity, a single consolidated push alert is dispatched to store managers with the accurate batch count.
- [x] Management command `process_intake_batches` operates reliably in live and dry-run modes.
- [x] Urgent clarification questions and price pending notifications continue to notify immediately without debouncing.
- [x] Bilingual localization compiled and verified.
- [x] All unit and regression tests pass with 0 failures.
- [x] `ruff check .` passes cleanly.
---

## Phase 28: Product Soft-Delete, Archival & Erased Trash Category (Vertical Slice 33)

### Task 97: Domain Model Expansion, Migrations & Admin Registration (`inventory/models.py`, `inventory/migrations/0018_product_soft_delete.py`, `inventory/admin.py`)
**Description:** Add fields `is_deleted = models.BooleanField(default=False, db_index=True)`, `deleted_at = models.DateTimeField(null=True, blank=True)`, and `deleted_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="deleted_products")` to `Product`. Add helper methods `product.soft_delete(user=None, reason="")` and `product.restore(user=None)` maintaining original status and creating audit records in `ProductStatusLog`. Generate and execute migration `0018_product_soft_delete.py`. Register `is_deleted` and `deleted_at` in `ProductAdmin.list_display` and `list_filter`, and add admin actions `soft_delete_selected` and `restore_selected`.
**Acceptance criteria:**
- [x] `Product` has `is_deleted`, `deleted_at`, and `deleted_by` fields.
- [x] `product.soft_delete()` marks `is_deleted=True`, timestamps `deleted_at`, sets `deleted_by`, and writes a `ProductStatusLog` record.
- [x] `product.restore()` clears `is_deleted`, `deleted_at`, `deleted_by`, and writes a `ProductStatusLog` record.
- [x] Migration `0018_product_soft_delete.py` generated and applied cleanly.
- [x] `ProductAdmin` displays `is_deleted` and provides bulk soft-delete and restore actions.
**Verification:**
- [x] Migration applies: `.venv\Scripts\python.exe manage.py migrate`
- [x] Model tests pass: `.venv\Scripts\python.exe manage.py test tests.test_models`
**Dependencies:** None
**Files likely touched:**
- `inventory/models.py`
- `inventory/admin.py`
- `inventory/migrations/0018_product_soft_delete.py`
**Estimated scope:** Small-Medium (3 files)

---

### Task 98: Dedicated Action Views & URL Routing with Manager Role Protection (`inventory/views.py`, `inventory/urls.py`)
**Description:** Create `product_soft_delete_view(request, pk)` and `product_restore_view(request, pk)` in `inventory/views.py`. Restrict both views strictly to POST requests and store managers (`@manager_required`, `@login_required`). `product_soft_delete_view` soft-deletes the product, adds a success flash message, and redirects to the dashboard erased tab (`inventory:dashboard` with `?status=erased`). `product_restore_view` restores the product, adds a success flash message, and redirects to the product detail page (`inventory:product_detail`, pk=pk). Register routes `/products/<pk>/delete/` and `/products/<pk>/restore/` in `inventory/urls.py`.
**Acceptance criteria:**
- [x] `POST /products/<pk>/delete/` soft-deletes the product and redirects to `/dashboard/?status=erased`.
- [x] `POST /products/<pk>/restore/` restores the product and redirects to `/products/<pk>/`.
- [x] Non-POST requests return 405 Method Not Allowed.
- [x] Non-managers (assistants or unauthenticated users) are denied access (403 or redirect to login).
**Verification:**
- [x] Targeted view test passes.
**Dependencies:** Task 97
**Files likely touched:**
- `inventory/views.py`
- `inventory/urls.py`
**Estimated scope:** Small (2 files)

---

### Task 133: Product Detail Staging UI Integration with Confirmation Modal, Trash Indicator Banner & Restore Action (`inventory/templates/inventory/product_detail.html`)
**Description:** Update `inventory/templates/inventory/product_detail.html`: (1) For active (non-deleted) products, add an accessible "Mover a papelera" / "Move to Trash" button and an accessible modal dialog `#deleteProductModal` prompting for confirmation and submitting POST to `inventory:product_soft_delete`. (2) For erased (`is_deleted=True`) products, render a prominent warning banner at the top of the detail page indicating the item is in the trash and disabled, accompanied by a 1-click "Restaurar producto" / "Restore Product" button submitting POST to `inventory:product_restore`. (3) Ensure UI buttons and modals are only visible to managers (`can_manage`).
**Acceptance criteria:**
- [x] Product detail page displays "Move to Trash" button for active products when viewed by a manager.
- [x] Confirmation modal prompts user with cancel and confirm options.
- [x] Erased products show prominent warning banner and "Restore Product" button.
- [x] All elements conform to responsive styling and WCAG accessibility standards.
**Verification:**
- [x] Visual inspection and template rendering check.
**Dependencies:** Task 98
**Files likely touched:**
- `inventory/templates/inventory/product_detail.html`
**Estimated scope:** Medium (1 file)

---

### Task 134: Dashboard Catalog Filtering, Erased Tab Navigation Pill, Aggregate Count Isolation & Search Scoping (`inventory/views.py`, `inventory/templates/inventory/dashboard.html`)
**Description:** Update `dashboard_view` in `inventory/views.py` and `inventory/templates/inventory/dashboard.html`: (1) Filter out soft-deleted products (`is_deleted=False`) in all standard tabs (`all`, `active`, `draft`, `price_pending`, `ready`, `published`, `awaiting_info`, `sold`, `blocked`). (2) Calculate all standard status counts over non-deleted products (`is_deleted=False`). (3) Add `erased_count = Count("id", filter=Q(is_deleted=True), distinct=True)` to aggregate counts. (4) Add support for `status=erased` returning exclusively erased products (`is_deleted=True`). (5) Add `🗑️ Eliminados` / `🗑️ Trash` tab pill in `dashboard.html` with `erased_count` badge. (6) Scope multi-field search: global searches never return erased items; searching while on `status=erased` searches within erased items.
**Acceptance criteria:**
- [x] Erased items are excluded from `all`, `active`, `draft`, `ready`, `sold`, etc.
- [x] Standard count badges do not count erased items.
- [x] `?status=erased` displays only erased products.
- [x] `🗑️ Eliminados (N)` tab pill renders on the dashboard with live count.
- [x] Search isolates active vs. erased products appropriately.
**Verification:**
- [x] Targeted tests pass.
**Dependencies:** Task 97
**Files likely touched:**
- `inventory/views.py`
- `inventory/templates/inventory/dashboard.html`
**Estimated scope:** Medium (2 files)

---

### Task 135: Bilingual Localization, Comprehensive Automated Test Suite & Full Regression Check (`locale/es/LC_MESSAGES/django.po`, `locale/es/LC_MESSAGES/django.mo`, `tests/test_product_soft_delete.py`, `CHANGELOG.md`)
**Description:** Add Spanish translation entries in `locale/es/LC_MESSAGES/django.po` for all new strings ("Move to Trash", "Restore Product", "This product is in the trash", "Are you sure you want to move this product to the trash?", "Product successfully moved to trash.", "Product successfully restored to catalog.", "Erased", "Trash", etc.) and compile to `django.mo`. Build a dedicated test suite `tests/test_product_soft_delete.py` validating: (1) model soft-delete and restore methods with audit log logging; (2) delete and restore view endpoints with manager permissions and assistant rejection; (3) dashboard query exclusion in standard tabs and counts; (4) `status=erased` tab filtering and count; (5) search scoping isolation; (6) admin list display and actions. Update `CHANGELOG.md` under `## [Unreleased]`. Run full regression suite and linter.
**Acceptance criteria:**
- [x] Spanish translations compiled with 0 errors.
- [x] Test suite in `tests/test_product_soft_delete.py` passes 100%.
- [x] Full regression suite (368+ tests) passes with 0 failures and 0 errors.
- [x] `ruff check .` passes with 0 warnings.
- [x] `CHANGELOG.md` updated with Phase 28 entries.
**Verification:**
- [x] Command succeeds: `.venv\Scripts\python.exe manage.py compile_locales`
- [x] Targeted tests pass: `.venv\Scripts\python.exe manage.py test tests.test_product_soft_delete`
- [x] Full test suite passes: `.venv\Scripts\python.exe manage.py test`
- [x] Linter passes: `.venv\Scripts
uff.exe check .`
**Dependencies:** Task 97, Task 98, Task 99, Task 100
**Files likely touched:**
- `locale/es/LC_MESSAGES/django.po`
- `locale/es/LC_MESSAGES/django.mo`
- `tests/test_product_soft_delete.py`
- `CHANGELOG.md`
**Estimated scope:** Medium (4 files)

---

## Checkpoint 28: Product Soft-Delete Complete
- [x] `is_deleted`, `deleted_at`, `deleted_by` fields on `Product` with migration `0018_product_soft_delete.py` applied cleanly.
- [x] Dedicated delete and restore POST endpoints protected with manager permissions.
- [x] Product detail page provides accessible confirmation modal to trash items, and warning banner with 1-click restore for erased items.
- [x] Dashboard excludes erased items from all standard tabs and status counters.
- [x] Dedicated `?status=erased` tab displays soft-deleted items with live count badge.
- [x] Spanish localization compiled and verified.
- [x] All unit and regression tests pass with 0 failures.
- [x] `ruff check .` passes cleanly.


---

# Phase 29: Product Detail Clarifications Hub (Vertical Slice 25)

### Task 136: Domain Model Expansion (`is_direct_note`), Signal Logic Refactoring, Schema Migration (`0019_clarification_direct_note.py`), and Admin Registration (`inventory/models.py`, `inventory/migrations/0019_clarification_direct_note.py`, `inventory/admin.py`)
**Description:** Add `is_direct_note = models.BooleanField(default=False, db_index=True, verbose_name=_("Direct Note"))` to `ProductClarification` in `inventory/models.py`. Update the `sync_product_on_clarification_save` post-save signal: when `instance.is_direct_note=True`, bypass transitioning the product to `AWAITING_INFO` and bypass sending Web Push doubt alerts to assistants. In `inventory/admin.py`, update `ProductClarificationAdmin` to include `is_direct_note` in `list_display` and `list_filter`. Generate database migration `0019_clarification_direct_note.py` via `makemigrations` and apply it with `migrate`.
**Acceptance criteria:**
- [x] `ProductClarification` includes `is_direct_note` boolean field with `default=False`.
- [x] Migration `0019_clarification_direct_note.py` generated and applied cleanly.
- [x] Post-save signal skips `AWAITING_INFO` and assistant push alerts when `is_direct_note=True`.
- [x] `ProductClarificationAdmin` exposes `is_direct_note` in list display and filter.
- [x] Existing model tests pass with zero regressions.
**Verification:**
- [x] Command succeeds: `.venv\Scripts\python.exe manage.py makemigrations`
- [x] Command succeeds: `.venv\Scripts\python.exe manage.py migrate`
- [x] Targeted tests pass: `.venv\Scripts\python.exe manage.py test tests.test_models tests.test_clarifications`
**Dependencies:** None
**Files likely touched:**
- `inventory/models.py`
- `inventory/migrations/0019_clarification_direct_note.py`
- `inventory/admin.py`
**Estimated scope:** Small (3 files)

---

### Task 103: Service & Form Layer for Direct Clarifications & AI Copywriting Formatting (`inventory/forms.py`, `inventory/services/ai_service.py`)
**Description:** In `inventory/forms.py`, create `ProductDirectClarificationForm` allowing users to select `category` and submit `note` text (max 3000 chars, stripped, non-empty validation). In `inventory/services/ai_service.py`, update `generate_product_listing` so that direct notes are formatted cleanly for Gemini (`- [Category] Note: <note>` in English, `- [Categoría] Nota: <nota>` in Spanish), while preserving the Q&A question/answer format for standard manager doubts. Ensure unapplied clarifications callout indicator accounts for newly added direct notes.
**Acceptance criteria:**
- [x] `ProductDirectClarificationForm` cleanly validates category and note text.
- [x] Direct clarification notes format cleanly in `ai_service.py` prompt text.
- [x] Standard manager doubts maintain question/answer formatting.
- [x] Unit tests for form and prompt generation pass.
**Verification:**
- [x] Targeted tests pass: `.venv\Scripts\python.exe manage.py test tests.test_ai_service tests.test_forms`
**Dependencies:** Task 102
**Files likely touched:**
- `inventory/forms.py`
- `inventory/services/ai_service.py`
**Estimated scope:** Small (2 files)

---

### Task 104: Dedicated Action View (`product_add_direct_clarification_view`) & URL Routing with Multi-Role Permissions (`inventory/views.py`, `inventory/urls.py`)
**Description:** Implement `product_add_direct_clarification_view` at `/products/<pk>/clarifications/add-note/`. Protect with `@login_required` and `@require_POST`. Allow BOTH Store Managers and Sourcing Assistants to submit direct clarification notes. Validate the form, create `ProductClarification` with `is_direct_note=True`, `status=ClarificationStatus.RESOLVED`, `asked_by=request.user`, `answered_by=request.user`, and `answered_at=timezone.now()`. Ensure product status is NOT changed to `AWAITING_INFO`. Provide a success message and redirect back to `/products/<pk>/#clarifications-section`. Maintain manager-only restriction on `product_add_clarification_view` (Q&A doubts) and `product_delete_clarification_view`.
**Acceptance criteria:**
- [x] Endpoint `/products/<pk>/clarifications/add-note/` registered in `inventory/urls.py`.
- [x] POST request by assistant or manager creates a direct resolved clarification note.
- [x] Product status is unchanged (does not transition to `AWAITING_INFO`).
- [x] GET request or unauthenticated access is rejected/redirected.
- [x] Only managers can access standard doubt creation (`add_clarification`).
**Verification:**
- [x] Targeted tests pass: `.venv\Scripts\python.exe manage.py test tests.test_views tests.test_clarifications`
**Dependencies:** Task 102, Task 103
**Files likely touched:**
- `inventory/views.py`
- `inventory/urls.py`
**Estimated scope:** Small (2 files)

---

### Task 105: Product Detail Clarifications Hub UI with Dual-Mode Tabs, Responsive Styling & Accessibility (`inventory/templates/inventory/product_detail.html`)
**Description:** Redesign the `#clarifications-section` in `product_detail.html` in the Left Column (`lg:col-span-5`) directly below "Preserved Intake Notes". Apply `frontend-ui-engineering` guidelines:
1. For Managers: Provide an accessible tab/toggle control between `📝 Añadir nota directa` (Direct Clarification Note) and `❓ Preguntar a asistente` (Ask Assistant Doubt).
2. For Assistants: Expose the `📝 Añadir nota directa` form with category dropdown and note textarea, alongside pending doubts requiring answers.
3. Clarification List Items: Distinct visual treatment for direct notes vs resolved Q&A items, with category pills, author names, role badges (*Manager* / *Assistant*), and timestamps.
4. Mobile Ergonomics: Input font size `text-base sm:text-sm` (preventing iOS Safari auto-zoom) and minimum 44px button touch targets.
5. Deletion: Managers have an accessible delete button for any clarification item.
**Acceptance criteria:**
- [x] `#clarifications-section` renders in the left column below intake notes.
- [x] Manager view features dual-mode tab switcher (Direct Note vs Manager Doubt).
- [x] Assistant view exposes direct note form and pending doubts.
- [x] Direct notes and resolved Q&A items render with distinct badges and attribution.
- [x] Form inputs conform to iOS Safari zoom prevention (`text-base sm:text-sm`).
**Verification:**
- [x] Template validation: `.venv\Scripts\python.exe manage.py check`
- [x] Manual / live DOM inspection and responsiveness check.
**Dependencies:** Task 104
**Files likely touched:**
- `inventory/templates/inventory/product_detail.html`
**Estimated scope:** Medium (1 file)

---

### Task 106: Bilingual Localization, Comprehensive Automated Test Suite & Full Regression Check (`locale/es/LC_MESSAGES/django.po`, `locale/es/LC_MESSAGES/django.mo`, `tests/test_clarifications_hub.py`, `CHANGELOG.md`)
**Description:** Add Spanish translations in `locale/es/LC_MESSAGES/django.po` for all new strings ("Product Clarifications & Notes", "Direct Note", "Add Direct Note", "Clarification note saved successfully.", "Ask Assistant", etc.) and compile to `django.mo`. Build a dedicated test suite `tests/test_clarifications_hub.py` verifying: (1) direct note creation by manager and assistant; (2) product lifecycle status preservation; (3) permission enforcement (assistants can add direct notes, assistants cannot open Q&A doubts, only managers can delete); (4) AI copywriting prompt formatting for direct notes; (5) template rendering and Spanish localization. Update `CHANGELOG.md` under `## [Unreleased]`. Run full regression suite and linter.
**Acceptance criteria:**
- [x] Spanish translations compiled with 0 errors.
- [x] Test suite in `tests/test_clarifications_hub.py` passes 100%.
- [x] Full regression suite (378+ tests) passes with 0 failures and 0 errors.
- [x] `ruff check .` passes with 0 warnings.
- [x] `CHANGELOG.md` updated with Phase 29 entries.
**Verification:**
- [x] Command succeeds: `.venv\Scripts\python.exe manage.py compile_locales`
- [x] Targeted tests pass: `.venv\Scripts\python.exe manage.py test tests.test_clarifications_hub`
- [x] Full test suite passes: `.venv\Scripts\python.exe manage.py test`
- [x] Linter passes: `.venv\Scripts\ruff.exe check .`
**Dependencies:** Task 102, Task 103, Task 104, Task 105
**Files likely touched:**
- `locale/es/LC_MESSAGES/django.po`
- `locale/es/LC_MESSAGES/django.mo`
- `tests/test_clarifications_hub.py`
- `CHANGELOG.md`
**Estimated scope:** Medium (4 files)

---

## Checkpoint 29: Product Detail Clarifications Hub Complete
- [x] `is_direct_note` on `ProductClarification` with migration `0019_clarification_direct_note.py` applied cleanly.
- [x] Dedicated direct note action view accessible by both managers and assistants.
- [x] Direct notes save in `RESOLVED` status without transitioning product to `AWAITING_INFO`.
- [x] Product detail page provides accessible dual-mode controls (direct notes vs Q&A) in the left column under intake notes.
- [x] Gemini AI prompt incorporates both direct notes and resolved Q&A items.
- [x] Spanish localization compiled and verified.
- [x] All unit and regression tests pass with 0 failures.
- [x] `ruff check .` passes cleanly.


---

# Phase 30: Intake Mandatory Pre-flight Identification Gate (Vertical Slice 26)

### Task 107: Frontend UI State Machine, Save Button Gating & Reset Logic (`inventory/templates/inventory/intake.html`)
**Description:** Modify `/intake/` in `inventory/templates/inventory/intake.html` to enforce AI identification before saving.
1. Initialize `#submitBtn` with `disabled` attribute and disabled visual styles (`opacity-50 cursor-not-allowed bg-slate-300 text-slate-500 shadow-none hover:bg-slate-300`).
2. Add a dynamic helper paragraph `#submitHelpText` beneath the Save button informing the assistant: *"Identifica el producto con IA para habilitar el guardado"* / *"Identify product with AI first to enable saving"*.
3. Add client state variable `let hasIdentified = false;`.
4. In `setFormState('idle')`: check `hasIdentified` — if false, keep `#submitBtn` disabled; if true, enable `#submitBtn` with full emerald styling.
5. In `identifyBtn` click handler: upon response completion (both `data.success === true` and error/timeout fallback), set `hasIdentified = true` and transition `#submitBtn` to enabled with confirmation in `#submitHelpText`.
6. In photo preview deletion: if all photos are deleted (`selectedFiles.length === 0`), reset `hasIdentified = false`, hide the advisory banner, and disable `#submitBtn`.
7. In form `submit` event handler: verify `hasIdentified === true`; if false, prevent submission and render inline alert banner.
**Acceptance criteria:**
- [x] `#submitBtn` is disabled on page load and when photos are first selected.
- [x] `#submitHelpText` renders below the Save button explaining the requirement.
- [x] Triggering identification (success or error fallback) unlocks `#submitBtn`.
- [x] Deleting all photos resets `hasIdentified` to false and re-disables `#submitBtn`.
- [x] Form submit is intercepted and blocked if identification has not been run.
**Verification:**
- [x] Command succeeds: `.venv\Scripts\python.exe manage.py check`
- [x] Live DOM / template verification of button states and event handlers.
**Dependencies:** None
**Files likely touched:**
- `inventory/templates/inventory/intake.html`
**Estimated scope:** Small (1 file)

---

### Task 108: Bilingual Localization, Automated Test Suite & Full Regression Check (`locale/es/LC_MESSAGES/django.po`, `locale/es/LC_MESSAGES/django.mo`, `tests/test_intake_identification_gate.py`, `CHANGELOG.md`)
**Description:** Add Spanish translation entries in `locale/es/LC_MESSAGES/django.po` for new strings ("Identify product with AI first to enable saving", "Product identified — ready to save", "Please identify the product with AI before saving.", etc.) and compile to `django.mo`. Build a dedicated test suite `tests/test_intake_identification_gate.py` validating: (1) intake screen renders `#submitBtn` with `disabled` attribute initially; (2) `#submitHelpText` is present with localized text; (3) identify button has proper attributes and triggers; (4) submission with valid data persists; (5) regression check across all 392+ automated tests. Update `CHANGELOG.md` under `## [Unreleased]`.
**Acceptance criteria:**
- [x] Spanish translations compiled with 0 errors.
- [x] Test suite in `tests/test_intake_identification_gate.py` passes 100%.
- [x] Full regression suite (398 tests) passes with 0 failures and 0 errors.
- [x] `ruff check .` passes with 0 warnings.
- [x] `CHANGELOG.md` updated with Phase 30 entries.
**Verification:**
- [x] Command succeeds: `.venv\Scripts\python.exe manage.py compile_locales`
- [x] Targeted tests pass: `.venv\Scripts\python.exe manage.py test tests.test_intake_identification_gate`
- [x] Full test suite passes: `.venv\Scripts\python.exe manage.py test`
- [x] Linter passes: `.venv\Scripts\ruff.exe check .`
**Dependencies:** Task 107
**Files likely touched:**
- `locale/es/LC_MESSAGES/django.po`
- `locale/es/LC_MESSAGES/django.mo`
- `tests/test_intake_identification_gate.py`
- `CHANGELOG.md`
**Estimated scope:** Medium (4 files)

---

## Checkpoint 30: Intake Mandatory Identification Gate Complete
- [x] `#submitBtn` on `/intake/` initialized as disabled with guidance hint.
- [x] Identification required before `#submitBtn` becomes enabled.
- [x] Identification completion (or error fallback) unlocks `#submitBtn`.
- [x] Photo clearing resets gate state.
- [x] Spanish localization compiled and verified.
- [x] All unit and regression tests pass with 0 failures.
- [x] `ruff check .` passes cleanly.


---

# Phase 31: Photo Reordering in Intake and Detail Workspaces (Vertical Slice 27)

### Task 109: Backend Image Reordering API Endpoint & Permission Security (`inventory/views.py`, `inventory/urls.py`, `tests/test_photo_reordering.py`)
**Description:** Implement `product_reorder_images_view` at `POST /products/<pk>/images/reorder/`.
1. Protect with `@login_required`, `@manager_required`, and `@require_POST`.
2. Parse JSON payload `{ "image_ids": [id1, id2, ...] }`.
3. Validate that all IDs belong to `product.images` and length matches `product.images.count()`.
4. Update `ProductImage.order = idx` inside `transaction.atomic()`.
5. Return JSON `{ "success": True, "reordered_ids": [...] }`.
6. Write unit tests covering manager access, assistant 403 denial, unauthenticated redirects, invalid payload validation, and atomic database persistence.
**Acceptance criteria:**
- [x] Store managers can reorder existing product images via POST endpoint.
- [x] Assistants are blocked with HTTP 403 Forbidden.
- [x] Cross-product image ID injection is rejected with HTTP 400.
- [x] Incomplete ID lists are rejected with HTTP 400.
- [x] `ProductImage.order` is updated atomically.
**Verification:**
- [x] Command succeeds: `.venv\Scripts\python.exe manage.py test tests.test_photo_reordering`
**Dependencies:** None
**Files likely touched:**
- `inventory/views.py`
- `inventory/urls.py`
- `tests/test_photo_reordering.py`
**Estimated scope:** Small/Medium (3 files)

---

### Task 110: Intake Form Hybrid Photo Reordering (Buttons + Drag & Drop) (`inventory/templates/inventory/intake.html`)
**Description:** Enhance `/intake/` photo preview cards with mobile-first reordering controls and HTML5 drag-and-drop.
1. Render Move Left (`◀`), Move Right (`▶`), and "Set as Cover" (`⭐`) buttons on each preview card in `#previewGrid`.
2. Add HTML5 drag-and-drop handles and drop-zone indicators on desktop.
3. Add helper functions `reorderFile(fromIdx, toIdx)` and `setCoverPhoto(idx)`.
4. Call `syncFileInput()` on every reorder to synchronize `imageInput.files` via `DataTransfer`.
5. Render `#1` badge with special styling `⭐ #1 Portada` / `⭐ #1 Cover`.
6. Ensure identification gate status (`hasIdentified`) is preserved across reordering operations.
7. Include accessible ARIA labels on all reorder buttons.
**Acceptance criteria:**
- [x] Preview thumbnails can be moved left and right with tap/click buttons.
- [x] Any photo can be promoted to cover (#1) with a single click.
- [x] Desktop drag-and-drop reorders cards smoothly.
- [x] `imageInput.files` maintains the exact reordered sequence for form submit.
- [x] Identification gate remains unlocked if already run.
**Verification:**
- [x] Command succeeds: `.venv\Scripts\python.exe manage.py check`
**Dependencies:** None
**Files likely touched:**
- `inventory/templates/inventory/intake.html`
**Estimated scope:** Medium (1 file)

---

### Task 111: Product Detail Gallery Reordering UI & Live Cover Preview (`inventory/templates/inventory/product_detail.html`)
**Description:** Add photo reordering capabilities to the Photo Gallery Card on `/products/<pk>/` for managers.
1. For `can_manage=True`, render reordering controls (Move Left, Move Right, "Set as Cover", drag-and-drop handles) on thumbnails.
2. Provide a clean Reorder mode toggle button or intuitive inline buttons on thumbnails.
3. Connect controls to asynchronous `POST /products/<pk>/images/reorder/` using CSRF token.
4. On success, update `#mainImage` to display the new `#1` image and display an accessible toast notice.
5. On failure, revert DOM order to prior state and show accessible error message.
**Acceptance criteria:**
- [x] Store managers can reorder photos directly in the product detail view.
- [x] Promoting a photo to cover immediately updates the main featured photo preview.
- [x] Reordering persists to the database asynchronously.
- [x] Sourcing assistants see read-only gallery without reordering controls.
**Verification:**
- [x] Command succeeds: `.venv\Scripts\python.exe manage.py check`
**Dependencies:** Task 109
**Files likely touched:**
- `inventory/templates/inventory/product_detail.html`
**Estimated scope:** Medium (1 file)

---

### Task 112: Bilingual Localization, Automated Test Suite, E2E Verification & Changelog (`locale/es/LC_MESSAGES/django.po`, `locale/es/LC_MESSAGES/django.mo`, `tests/test_photo_reordering.py`, `CHANGELOG.md`)
**Description:** Add Spanish translation catalogs, expand automated tests, verify with linter, and document in `CHANGELOG.md`.
1. Add Spanish translations for new strings ("Move photo left", "Move photo right", "Set as cover photo", "Reorder photos", "Photo order saved successfully", etc.) in `django.po` and compile to `django.mo`.
2. Expand `tests/test_photo_reordering.py` to cover intake reordering attributes, detail view controls, permission gating, and localization.
3. Run full automated test suite (415 tests) and `ruff check .`.
4. Update `CHANGELOG.md` under `## [Unreleased]`.
**Acceptance criteria:**
- [x] Translations compiled with 0 errors.
- [x] Full automated test suite passes 100% (415 tests green).
- [x] `ruff check .` passes with 0 warnings.
- [x] `CHANGELOG.md` updated with Phase 31 entries.
**Verification:**
- [x] Command succeeds: `.venv\Scripts\python.exe manage.py compile_locales`
- [x] Targeted tests pass: `.venv\Scripts\python.exe manage.py test tests.test_photo_reordering`
- [x] Full test suite passes: `.venv\Scripts\python.exe manage.py test`
- [x] Linter passes: `.venv\Scripts\ruff.exe check .`
**Dependencies:** Tasks 109, 110, 111
**Files likely touched:**
- `locale/es/LC_MESSAGES/django.po`
- `locale/es/LC_MESSAGES/django.mo`
- `tests/test_photo_reordering.py`
- `CHANGELOG.md`
**Estimated scope:** Medium (4 files)

---

## Checkpoint 31: Photo Reordering Complete
- [x] Hybrid reordering (buttons + drag & drop) functional on `/intake/`.
- [x] Form submit persists images in the reordered order (`order=0, 1, 2...`).
- [x] Manager reordering functional on `/products/<pk>/` with instant persistence.
- [x] Main featured image dynamically updates to reflect new cover photo.
- [x] Assistant access is strictly read-only on detail page.
- [x] Spanish translations compiled and verified.
- [x] 100% test pass rate with 0 regressions.
- [x] `ruff check .` passes cleanly.

---

## Phase 32: Low-DPI Intake Photo Miniatures & Delete Controls Optimization

### Task 113: Intake Form High-Density Miniature Grid, Enhanced Delete Controls & Lightbox Modal (`inventory/templates/inventory/intake.html`)
**Description:** Optimize photo miniatures, delete controls, and thumbnail inspection in the mobile intake form.
1. Update `#previewGrid` from `grid-cols-2` to `grid-cols-3 sm:grid-cols-4 md:grid-cols-5 gap-2 sm:gap-2.5` to produce compact, proportional miniatures (~90px–115px square) on compact mobile screens.
2. Refactor the delete ('X') button: render a razor-sharp high-contrast visual badge (`w-6 h-6`, `bg-rose-600 hover:bg-rose-700`, `ring-1 ring-white/90`) with a bold cross (`stroke-width="3"`) to prevent blur and background blending on 1x DPI displays.
3. Streamline sequence and cover badges to compact pills (`text-[10px]`, `px-1.5 py-0.5`), leaving over 70% of the thumbnail surface unobstructed.
4. Streamline bottom reorder controls into a compact floating pill (`bg-slate-900/80 backdrop-blur-xs p-0.5 rounded-lg`).
5. Add an accessible tap-to-inspect Lightbox Modal (`#imagePreviewModal`) so warehouse assistants on small/low-DPI screens can click any thumbnail to inspect image sharpness, labels, and details full-size before submission.
**Acceptance criteria:**
- [x] Miniature cards render in 3 columns on viewports < 640px, keeping height compact.
- [x] Delete ('X') button is visually crisp, high-contrast, and unambiguous against all backgrounds.
- [x] Clicking a thumbnail opens the full-screen photo inspection modal without mutating form state.
- [x] Reordering, deleting, file sync (`DataTransfer`), and pre-flight gate remain fully functional.
**Verification:**
- [x] Command succeeds: `.venv\Scripts\python.exe manage.py check`
**Dependencies:** None
**Files likely touched:**
- `inventory/templates/inventory/intake.html`
**Estimated scope:** Medium (1 file)

---

### Task 114: Bilingual Localization, Automated Test Suite, Simulation Verification & Changelog (`locale/es/LC_MESSAGES/django.po`, `locale/es/LC_MESSAGES/django.mo`, `tests/test_intake_low_dpi.py`, `CHANGELOG.md`)
**Description:** Compile Spanish translations, write comprehensive automated tests for low-DPI adaptations, verify zero regressions across the full test suite and linter, and document in `CHANGELOG.md`.
1. Add Spanish translations for new strings ("Foto {x} de {total}", "Cerrar vista previa", "Toca para ampliar foto", etc.) in `django.po` and compile to `django.mo`.
2. Author `tests/test_intake_low_dpi.py` verifying grid classes, delete button contrast classes, lightbox modal structure, accessibility attributes, and localization.
3. Run full automated test suite and `ruff check .`.
4. Update `CHANGELOG.md` under `## [Unreleased]`.
**Acceptance criteria:**
- [x] Translations compiled with 0 errors.
- [x] New automated tests pass 100%.
- [x] Full test suite passes with zero regressions.
- [x] `ruff check .` passes with 0 warnings.
- [x] `CHANGELOG.md` updated with Phase 32 entries.
**Verification:**
- [x] Command succeeds: `.venv\Scripts\python.exe manage.py compile_locales`
- [x] Targeted tests pass: `.venv\Scripts\python.exe manage.py test tests.test_intake_low_dpi`
- [x] Full test suite passes: `.venv\Scripts\python.exe manage.py test`
- [x] Linter passes: `.venv\Scripts\ruff.exe check .`
**Dependencies:** Task 113
**Files likely touched:**
- `locale/es/LC_MESSAGES/django.po`
- `locale/es/LC_MESSAGES/django.mo`
- `tests/test_intake_low_dpi.py`
- `CHANGELOG.md`
**Estimated scope:** Medium (4 files)

---

## Checkpoint 32: Low-DPI Intake Photo Miniatures & Delete Controls Complete
- [x] 3-column compact grid deployed on `/intake/` on mobile viewports.
- [x] Delete ('X') button is high-contrast, crisp, and unambiguous on 1x DPI displays.
- [x] Miniatures feature tap-to-inspect lightbox modal for detail verification.
- [x] Existing reorder, file sync, and mandatory AI gate features remain intact.
- [x] Spanish translations compiled and verified.
- [x] 100% test pass rate with 0 regressions.
- [x] `ruff check .` passes cleanly.

---

## Phase 33: Published Product Modifications & Platform Sync Tracking

### Task 115: Domain Model Expansion, Change-Detection Triggers, Schema Migration & Admin (`inventory/models.py`, `inventory/migrations/0020_product_platform_sync.py`, `inventory/admin.py`)
**Description:** Implement the orthogonal platform sync fields, automated change-detection hooks, helper methods, database migration, and Django admin visibility.
1. Add `needs_platform_sync` (BooleanField, default False, db_index=True) and `last_platform_synced_at` (DateTimeField, null=True, blank=True) to `Product`.
2. Implement `mark_platform_synced(user)` method on `Product`, appending a `ProductStatusLog` entry (`trigger="platform_sync_cleared"`).
3. Implement change-detection logic: in `Product.save()`, if the product is published (or has active marketplace links) and `sale_price`, `ai_title`, or `ai_description` changed, automatically set `needs_platform_sync = True`.
4. Trigger `needs_platform_sync = True` when new clarifications are recorded or answered on a published item.
5. Create and apply database migration `0020_product_platform_sync.py`.
6. Register `needs_platform_sync` in `ProductAdmin` list display and filters in `inventory/admin.py`.
**Acceptance criteria:**
- [x] Model fields created with indexes and bilingual labels.
- [x] Schema migration applies cleanly with backward compatibility.
- [x] Changes to published product attributes flag `needs_platform_sync = True`.
- [x] `mark_platform_synced()` clears flag and records audit trail.
**Verification:**
- [x] Command succeeds: `.venv\Scripts\python.exe manage.py makemigrations --check --dry-run`
- [x] Command succeeds: `.venv\Scripts\python.exe manage.py check`
**Dependencies:** None
**Files likely touched:**
- `inventory/models.py`
- `inventory/admin.py`
- `inventory/migrations/0020_product_platform_sync.py`
**Estimated scope:** Medium (3 files)

---

### Task 116: Product Detail Photo Management: Upload Additional Photos & Individual Photo Deletion (`inventory/views.py`, `inventory/forms.py`, `inventory/urls.py`)
**Description:** Enable store managers to upload additional photos and delete individual photos directly from the Product Detail workspace (`/products/<pk>/`).
1. Support multi-photo upload in `product_detail_view` with Pillow WebP compression, enforcing total $\le 10$ photos and memory bounds.
2. Implement `product_delete_image_view` at `POST /products/<pk>/images/<image_id>/delete/` strictly restricted to managers, ensuring at least 1 image is retained.
3. Automatically set `needs_platform_sync = True` if the product is published when photos are added or deleted.
**Acceptance criteria:**
- [x] Managers can attach new photos to existing products in `/products/<pk>/`.
- [x] Uploaded photos are compressed to WebP and appended sequentially.
- [x] Managers can delete photos while preserving at least 1 photo.
- [x] Sourcing assistants cannot delete or upload photos in `/products/<pk>/`.
**Verification:**
- [x] Command succeeds: `.venv\Scripts\python.exe manage.py check`
**Dependencies:** Task 115
**Files likely touched:**
- `inventory/views.py`
- `inventory/urls.py`
- `inventory/forms.py`
**Estimated scope:** Medium (3 files)

---

### Task 117: 1-Click Platform Sync Clearance Action & Staging Workspace UI (`inventory/views.py`, `inventory/urls.py`, `inventory/templates/inventory/product_detail.html`)
**Description:** Implement the 1-click sync clearance action endpoint and integrate the alert banner and photo management controls in the Product Detail template.
1. Implement `product_mark_platform_synced_view` at `POST /products/<pk>/mark-synced/` with `@manager_required`, `@login_required`, `@require_POST`.
2. Add an accessible, high-contrast warning banner at the top of `/products/<pk>/` when `needs_platform_sync=True`, featuring the "Marcar plataformas como actualizadas" action button.
3. Add a photo upload dropzone and delete buttons on thumbnails in the Photo Gallery card for managers.
**Acceptance criteria:**
- [x] Prominent workspace banner renders when published product has pending updates.
- [x] Tapping "Marcar plataformas como actualizadas" clears the flag and displays a success notice.
- [x] Photo Gallery card provides upload dropzone and thumbnail delete controls for managers.
**Verification:**
- [x] Command succeeds: `.venv\Scripts\python.exe manage.py check`
**Dependencies:** Tasks 115, 116
**Files likely touched:**
- `inventory/views.py`
- `inventory/urls.py`
- `inventory/templates/inventory/product_detail.html`
**Estimated scope:** Medium (3 files)

---

### Task 118: Dashboard Catalog Sub-Filtering & Product Card Sync Badges (`inventory/views.py`, `inventory/templates/inventory/dashboard.html`)
**Description:** Implement sub-filter navigation under the "Publicados" dashboard tab and display visual sync badges on product cards.
1. Under `status=published`, render sub-filter navigation pills: "Todos" vs "⚠️ Desincronizados" (`?status=published&sync=out_of_sync`).
2. Compute `out_of_sync_count` efficiently in the main dashboard aggregate query.
3. Render an amber `⚠️ Actualizar plataformas` badge on product cards when `needs_platform_sync=True`.
**Acceptance criteria:**
- [x] Dashboard displays `?status=published&sync=out_of_sync` sub-filter with accurate count.
- [x] Only out-of-sync published products are returned when filter is active.
- [x] Product cards render visible amber indicators.
**Verification:**
- [x] Command succeeds: `.venv\Scripts\python.exe manage.py check`
**Dependencies:** Task 115
**Files likely touched:**
- `inventory/views.py`
- `inventory/templates/inventory/dashboard.html`
**Estimated scope:** Medium (2 files)

---

### Task 119: Bilingual Localization, Comprehensive Automated Test Suite, Full Regression & Changelog (`locale/es/LC_MESSAGES/django.po`, `locale/es/LC_MESSAGES/django.mo`, `tests/test_published_platform_sync.py`, `CHANGELOG.md`)
**Description:** Add Spanish translations, write comprehensive automated test suite, verify full regression and linter, and update `CHANGELOG.md`.
1. Add Spanish translations for all new strings in `django.po` and compile to `django.mo`.
2. Author `tests/test_published_platform_sync.py` covering model triggers, photo upload/delete, sync clearance, permissions, dashboard filtering, and localization.
3. Run full automated test suite (424+ tests) and `ruff check .`.
4. Update `CHANGELOG.md` under `## [Unreleased]`.
**Acceptance criteria:**
- [x] Translations compiled with 0 errors.
- [x] New automated tests pass 100%.
- [x] Full test suite passes with zero regressions.
- [x] `ruff check .` passes with 0 warnings.
- [x] `CHANGELOG.md` updated with Phase 33 entries.
**Verification:**
- [x] Command succeeds: `.venv\Scripts\python.exe manage.py compile_locales`
- [x] Targeted tests pass: `.venv\Scripts\python.exe manage.py test tests.test_published_platform_sync`
- [x] Full test suite passes: `.venv\Scripts\python.exe manage.py test`
- [x] Linter passes: `.venv\Scripts\ruff.exe check .`
**Dependencies:** Tasks 115, 116, 117, 118
**Files likely touched:**
- `locale/es/LC_MESSAGES/django.po`
- `locale/es/LC_MESSAGES/django.mo`
- `tests/test_published_platform_sync.py`
- `CHANGELOG.md`
**Estimated scope:** Medium (4 files)

---

## Checkpoint 33: Published Product Modifications & Platform Sync Complete
- [x] `needs_platform_sync` automatically triggers upon price, copy, photo, or clarification changes on published products.
- [x] Managers can upload additional photos and delete photos directly in `/products/<pk>/`.
- [x] Workspace renders prominent out-of-sync banner with 1-click sync clearance.
- [x] Dashboard provides `?status=published&sync=out_of_sync` sub-filtering with live counter.
- [x] Full bilingual Spanish/English localization compiled.
- [x] 100% test pass rate with 0 regressions.
- [x] `ruff check .` passes cleanly.


---

## Phase 34: Detail View Photo Upload Component System (Vertical Slice 30)

### Task 120: Detail View Photo Upload Component UI, Dropzone & Dual Capture Controls (`inventory/templates/inventory/product_detail.html`)
**Description:** Replace the rudimentary `<input type="file">` in `inventory/templates/inventory/product_detail.html` with a modern, mobile-first photo upload component modeled after `/intake/`:
1. Implement dashed drag-and-drop container (`#detailDropZone`) with active dragover styling and click delegation to the multi-file gallery input.
2. Provide high-contrast, touch-friendly dual action buttons:
   - Dedicated Camera trigger: `#btnTriggerDetailCamera` targeting `#detailCameraInput` (`accept="image/*" capture="environment"`).
   - Gallery picker trigger: `#btnTriggerDetailGallery` targeting `#detailImageInput` (`accept="image/*" multiple`).
3. Add event `stopPropagation()` to file inputs and label buttons to prevent double-invoking file choosers on Android and iOS.
4. Render live slot capacity indicator `#detailUploadSlotCount` showing available slots ($10 - N_{existing}$) and maximum total limit.
5. Include accessible inline compression indicator `#detailCompressionIndicator` (`aria-live="polite"`).
6. Scaffold pending thumbnail container `#detailPendingContainer` and grid `#detailPendingGrid`.
7. Configure upload form `#detailUploadForm` with hidden multi-file input `#detailFormImages` and upload submit button `#btnUploadDetailPhotos` (disabled when pending queue is empty).
**Acceptance criteria:**
- [x] Dropzone renders with dashed border, upload icon, and clear instructions when `can_manage = True` and existing photos $< 10$.
- [x] Dual action buttons render with 44px minimum tap targets.
- [x] Camera input has `capture="environment"` attribute.
- [x] Slot count accurately displays remaining slots ($10 - N_{existing}$).
- [x] Component is cleanly hidden when product already has 10 photos or for assistant users.
**Verification:**
- [x] Command succeeds: `.venv\Scripts\python.exe manage.py check`
**Dependencies:** Phase 33 complete
**Files likely touched:**
- `inventory/templates/inventory/product_detail.html`
**Estimated scope:** Medium (1 template file)

---

### Task 121: Client-Side WebP Compression Engine & Pre-Upload Thumbnail Queue (`inventory/templates/inventory/product_detail.html`)
**Description:** Author the client-side JavaScript engine for the detail view photo upload component:
1. Implement `compressImageFile(file, maxDimension=2560, quality=0.82)` with hardware EXIF orientation handling via `createImageBitmap` and `HTMLImageElement` fallback, exporting to `.webp` blob.
2. Implement `handleIncomingDetailFiles(filesList)`:
   - Validate individual 10MB file size limit.
   - Filter exact duplicate re-selections (`name` + `size`).
   - Dynamically compute remaining capacity ($10 - N_{existing} - N_{pending}$) and truncate excess files with user alert.
   - Update compression indicator during processing.
3. Render interactive pending thumbnail previews in `#detailPendingGrid`:
   - Thumbnail preview image with cover ratio.
   - Slot order badge (`+#`).
   - High-contrast delete button (✕) to remove individual photos from pending queue before upload.
   - Clear all button (`#btnClearDetailPending`).
4. Implement `syncDetailFileInput()` using `DataTransfer` to populate `#detailFormImages.files` and toggle `#btnUploadDetailPhotos` disabled state.
**Acceptance criteria:**
- [x] Dragging and dropping files onto `#detailDropZone` processes and adds them to pending queue.
- [x] Camera and gallery selections process and append to pending queue.
- [x] Client-side Canvas downscales files exceeding 2560px into WebP format.
- [x] Individual pending photos can be removed by tapping '✕' without losing other queued photos.
- [x] Submitting `#detailUploadForm` sends the processed WebP files to `product_upload_images_view`.
**Verification:**
- [x] Command succeeds: `.venv\Scripts\python.exe manage.py check`
**Dependencies:** Task 120
**Files likely touched:**
- `inventory/templates/inventory/product_detail.html`
**Estimated scope:** Medium (1 template file)

---

### Task 122: Bilingual Localization, Comprehensive Automated Test Suite, Verification & Changelog (`locale/es/LC_MESSAGES/django.po`, `locale/es/LC_MESSAGES/django.mo`, `tests/test_detail_photo_upload_component.py`, `CHANGELOG.md`)
**Description:** Add Spanish translations, author test suite, verify full regression, and update changelog:
1. Translate all new template strings into `locale/es/LC_MESSAGES/django.po` and compile to `django.mo` via `python manage.py compile_locales`.
2. Author `tests/test_detail_photo_upload_component.py` covering:
   - Component visibility: displayed for manager with $<10$ photos, hidden for assistants, hidden when 10 photos attached.
   - DOM attributes: `#detailCameraInput` has `capture="environment"`, `#detailImageInput` has `multiple` and `accept="image/*"`.
   - Remaining capacity calculation in template context and rendered text.
   - Form submission integration: uploading additional photos through `product_upload_images_view`.
   - Max 10 enforcement: attempting upload that exceeds capacity is rejected.
   - Platform sync trigger: uploading to published product sets `needs_platform_sync = True`.
   - Localization: verify Spanish and English rendered strings.
3. Run full automated test suite and Ruff linter.
4. Update `CHANGELOG.md` under `## [Unreleased]`.
**Acceptance criteria:**
- [x] Catalogs compiled with 0 errors via `compile_locales`.
- [x] Targeted tests in `test_detail_photo_upload_component.py` pass 100%.
- [x] Full test suite passes 100% with 0 regressions.
- [x] `ruff check .` passes with 0 warnings.
- [x] `CHANGELOG.md` updated with Phase 34 documentation.
**Verification:**
- [x] Command succeeds: `.venv\Scripts\python.exe manage.py compile_locales`
- [x] Targeted tests pass: `.venv\Scripts\python.exe manage.py test tests.test_detail_photo_upload_component`
- [x] Full test suite passes: `.venv\Scripts\python.exe manage.py test`
- [x] Linter passes: `.venv\Scripts\ruff.exe check .`
**Dependencies:** Tasks 120, 121
**Files likely touched:**
- `locale/es/LC_MESSAGES/django.po`
- `locale/es/LC_MESSAGES/django.mo`
- `tests/test_detail_photo_upload_component.py`
- `CHANGELOG.md`
**Estimated scope:** Medium (4 files)

---

## Checkpoint 34: Detail View Photo Upload Component Complete
- [x] Photo upload UI on `/products/<pk>/` matches the high-polish design of `/intake/`.
- [x] Desktop drag-and-drop on dashed dropzone works smoothly.
- [x] Dual mobile buttons trigger camera capture and multi-file gallery cleanly.
- [x] Client-side Canvas WebP compression (2560px) prevents memory crashes.
- [x] Pending thumbnail preview grid enables pre-upload photo inspection and removal.
- [x] Dynamic capacity counter enforces the 10-photo maximum ceiling.
- [x] Uploading photos to published products preserves `needs_platform_sync = True` tracking.
- [x] 100% automated test pass rate with 0 regressions and clean linter.

---

## Phase 35: Out-of-Sync Product Web Push Notifications (Vertical Slice 31)

### Task 123: Push Service Dispatcher & Notification Formatting (inventory/services/push_service.py)
**Description:** Implement send_out_of_sync_notification(product, trigger_reason=None) -> int in inventory/services/push_service.py. The function must:
1. Verify PUSH_NOTIFICATIONS_LIVE_SIGNALS is enabled (returning 0 if disabled).
2. Format localized title: _('⚠️ Product Out of Sync: %(title)s') % {'title': product.display_title}.
3. Format localized body: _('Modifications detected on published item. External platform listings require updating.').
4. Target ROLE_MANAGER via send_push_to_group().
5. Deep-link directly to /products/<pk>/.
6. Collapse repeated notifications per product with tag 'product-out-of-sync-{product.pk}'.
**Acceptance criteria:**
- [x] send_out_of_sync_notification defined with type annotations and docstring.
- [x] Returns 0 if PUSH_NOTIFICATIONS_LIVE_SIGNALS is False.
- [x] Targets ROLE_MANAGER (including staff and superusers).
- [x] Formats localized title, body, deep link, and tag.
**Verification:**
- [x] Command succeeds: .venv\Scripts\python.exe manage.py check
**Dependencies:** Checkpoint 34
**Files likely touched:**
- inventory/services/push_service.py
**Estimated scope:** Small (1 file)

---

### Task 124: Domain Model Edge-Transition Detection & Signal Receiver Integration (inventory/models.py)
**Description:** Implement state edge transition tracking on Product to detect when a published item becomes out of sync:
1. In Product.__init__: initialize self._initial_needs_platform_sync = self.needs_platform_sync.
2. In Product.save(): record self._previous_needs_platform_sync = getattr(self, '_initial_needs_platform_sync', False) before refreshing self._initial_needs_platform_sync = self.needs_platform_sync.
3. In 
otify_managers_on_product_lifecycle_save (post_save receiver for Product):
   - Check if instance.needs_platform_sync and not getattr(instance, '_previous_needs_platform_sync', False) and not instance.is_deleted.
   - Dispatch send_out_of_sync_notification(instance).
4. Ensure mark_platform_synced() clearing 
eeds_platform_sync to False does not dispatch out-of-sync push.
5. Ensure subsequent edits while 
eeds_platform_sync is already True do not send duplicate push notifications.
**Acceptance criteria:**
- [x] _initial_needs_platform_sync tracked on Product instance creation/fetch.
- [x] _previous_needs_platform_sync recorded during Product.save().
- [x] 
otify_managers_on_product_lifecycle_save sends out-of-sync notification strictly on False -> True transitions.
- [x] No notification sent when 
eeds_platform_sync is cleared (mark_platform_synced).
- [x] No notification sent on successive edits while 
eeds_platform_sync remains True.
- [x] No notification sent on unpublished or draft items.
- [x] No notification sent on soft-deleted items.
**Verification:**
- [x] Command succeeds: .venv\Scripts\python.exe manage.py check
**Dependencies:** Task 123
**Files likely touched:**
- inventory/models.py
**Estimated scope:** Small-Medium (1 file)

---

### Task 125: Bilingual Localization, Comprehensive Automated Test Suite, Full Regression & Changelog (locale/es/LC_MESSAGES/django.po, locale/es/LC_MESSAGES/django.mo, 	ests/test_out_of_sync_notifications.py, CHANGELOG.md)
**Description:** Add Spanish translations, author targeted automated tests, execute regression suite, and document in changelog:
1. Add Spanish translations for new push notification strings in django.po and compile to django.mo via python manage.py compile_locales.
2. Author 	ests/test_out_of_sync_notifications.py covering:
   - Direct service unit tests: send_out_of_sync_notification targets ROLE_MANAGER, formats payload, respects PUSH_NOTIFICATIONS_LIVE_SIGNALS.
   - Price change on published product (False -> True) dispatches notification.
   - Copy change (title or description) on published product (False -> True) dispatches notification.
   - Adding photo to published product (False -> True) dispatches notification.
   - Deleting photo from published product (False -> True) dispatches notification.
   - Reordering cover photo on published product (False -> True) dispatches notification.
   - Adding direct clarification note to published product (False -> True) dispatches notification.
   - Anti-spam: subsequent edit on already out-of-sync product (True -> True) does not re-dispatch.
   - Clearance: mark_platform_synced does not dispatch notification.
   - Re-sync cycle: edits after clearance trigger a fresh notification.
   - Gating: draft or unpublished items do not trigger notification.
   - Soft-delete: soft-deleted items do not trigger notification.
   - Bilingual localization tests: verify English and Spanish push messages.
3. Verify full automated test suite passes 100% and Ruff linter passes cleanly.
4. Document Phase 35 changes in CHANGELOG.md under ## [Unreleased].
**Acceptance criteria:**
- [x] Translations compiled with 0 errors via compile_locales.
- [x] Targeted tests in 	est_out_of_sync_notifications.py pass 100%.
- [x] Full test suite passes 100% with 0 regressions.
- [x] 
uff check . passes with 0 warnings.
- [x] CHANGELOG.md updated under ## [Unreleased].
**Verification:**
- [x] Command succeeds: .venv\Scripts\python.exe manage.py compile_locales
- [x] Targeted tests pass: .venv\Scripts\python.exe manage.py test tests.test_out_of_sync_notifications
- [x] Full test suite passes: .venv\Scripts\python.exe manage.py test
- [x] Linter passes: .venv\Scripts
uff.exe check .
**Dependencies:** Tasks 123, 124
**Files likely touched:**
- locale/es/LC_MESSAGES/django.po
- locale/es/LC_MESSAGES/django.mo
- 	ests/test_out_of_sync_notifications.py
- CHANGELOG.md
**Estimated scope:** Medium (4 files)

---

## Checkpoint 35: Out-of-Sync Product Web Push Notifications Complete
- [x] Store managers receive instant Web Push notifications when published items become out of sync.
- [x] Push payload includes localized title, informative body, deep link to /products/<pk>/, and collapsing tag.
- [x] Edge-transition detection fires strictly on False -> True transitions, preventing notification spam.
- [x] Platform sync clearance (mark_platform_synced) suppresses notifications.
- [x] Full bilingual localization in Spanish and English.
- [x] 100% automated test pass rate with 0 regressions and clean linter.

---

## Phase 36: Public Marketplace Storefront Transformation — Rápido Pack (`rapidopack.es`, Vertical Slice 32)

### Task 126: Domain Models (`Category`, `StorefrontConfiguration`, `ProductCondition`), `Product` & `ProductListingLink` Marketplace Fields, `ProductQuerySet.public_visible()`, Data Seed Migration (`0021_marketplace_storefront.py`), SQLite WAL Mode & Django Admin Registration
**Description:** Add `ProductCondition` choices (4 official states: `new_with_tags`, `very_good`, `good`, `vintage`), `Category` model (`name`, `name_en`, `slug`, `icon`, `order`, `is_active`), and `StorefrontConfiguration` singleton model (`store_name`, `store_domain`, `tagline_es`, `tagline_en`, `whatsapp_number`, `store_address`, `maps_url`, `opening_hours_es`, `opening_hours_en`, `contact_email`, `company_nif`) to `inventory/models.py`. Extend `Product` with `category`, `condition`, `is_public`, `is_featured`, `is_reserved`, `reserved_until`, `views_count`, `whatsapp_clicks`, plus helper properties `public_reference`, `slug`, and `get_public_url()`. Extend `ProductListingLink` with `clicks_count`. Implement `ProductQuerySet.public_visible()` with the 7-day `SOLD` social proof retention rule. Create migration `0021_marketplace_storefront.py` seeding the 12 official Rápido Pack categories and default `StorefrontConfiguration`. Enable SQLite `journal_mode=WAL` in `config/settings.py` (and `LANGUAGE_CODE = 'es'`) and register `CategoryAdmin`, `StorefrontConfigurationAdmin`, and updated `ProductAdmin` fields in `inventory/admin.py`.
**Acceptance criteria:**
- [x] `Category` model pre-seeded with the 12 official Rápido Pack categories and Material Symbols icons.
- [x] `StorefrontConfiguration` singleton model created with `get_solo()` helper and registered in Django Admin.
- [x] `Product` has `category`, `condition`, `is_public`, `is_featured`, `is_reserved`, `reserved_until`, `views_count`, `whatsapp_clicks`.
- [x] `ProductQuerySet.public_visible()` returns `READY`/`PUBLISHED` active items (`is_public=True`, `sale_price > 0`, non-empty `ai_title`) and `SOLD` items sold within the last 7 days.
- [x] Migration applies cleanly and `python manage.py check` succeeds.
**Verification:**
- [x] Command succeeds: `.venv\Scripts\python.exe manage.py migrate`
- [x] Command succeeds: `.venv\Scripts\python.exe manage.py check`
**Dependencies:** None
**Files likely touched:**
- `inventory/models.py`
- `inventory/migrations/0021_marketplace_storefront.py`
- `inventory/admin.py`
- `config/settings.py`
**Estimated scope:** Medium (4 files)

---

### Task 127: Gemini AI Taxonomy Auto-Classification, Staging Form/View/Template Controls & `classify_products` Backfill Command
**Description:** Extend `ProductListingSchema` and `IntakePreflightSchema` in `inventory/services/ai_service.py` so Gemini returns `category_slug` (constrained to the 12 official category slugs) and `condition` (constrained to the 4 official condition codes). Update `generate_ai_view` in `inventory/views.py` to auto-assign `product.category` and `product.condition` when generating AI copy. Update `ProductUpdateForm` (`inventory/forms.py`) and `inventory/templates/inventory/product_detail.html` + `dashboard.html` so Managers can view/edit `category`, `condition`, `is_public`, `is_featured`, `is_reserved`, see public view/click metrics (`views_count`, `whatsapp_clicks`, `link.clicks_count`), and open the public storefront page. Create `inventory/management/commands/classify_products.py` supporting heuristic keyword classification and `--use-ai` Gemini classification for existing products.
**Acceptance criteria:**
- [x] `ProductListingSchema` includes `category_slug` and `condition`, and `generate_ai_view` populates `product.category` and `product.condition`.
- [x] `ProductUpdateForm` and staging detail view allow editing `category`, `condition`, `is_public`, `is_featured`, `is_reserved` and display conversion click counters.
- [x] `python manage.py classify_products` classifies existing uncategorized products cleanly.
**Verification:**
- [x] Command succeeds: .venv\Scripts\python.exe manage.py classify_products
- [x] Tests pass: .venv\Scripts\python.exe manage.py test tests.test_ai_service tests.test_views
**Dependencies:** Task 126
**Files likely touched:**
- `inventory/services/ai_service.py`
- `inventory/forms.py`
- `inventory/views.py`
- `inventory/templates/inventory/product_detail.html`
- `inventory/management/commands/classify_products.py`
**Estimated scope:** Medium (5 files)

---

### Task 128: Dedicated `storefront` App Scaffolding, Context Processor, URL Routing (`/` Public Catalog vs `/staff/` Staff Redirect) & Stitch `base_public.html` Layout
**Description:** Create the `storefront` Django app (`storefront/apps.py`, `storefront/context_processors.py`, `storefront/urls.py`, `storefront/views.py`). Register `storefront.apps.StorefrontConfig` and `storefront.context_processors.storefront_config` in `config/settings.py`. Route `/` to `storefront:catalog` in `config/urls.py` and move `inventory:root` (`root_redirect_view`) to `/staff/` in `inventory/urls.py` (updating `tests/test_auth.py`). Build `storefront/templates/storefront/base_public.html` implementing the Stitch *Rápido Pack Curation System* (`Outfit` + `Hanken Grotesk` + Material Symbols Outlined, Primary Teal `#005c55`/`#0f766e`, Secondary Amber `#904d00`/`#fe932c`/`#F59E0B`, WhatsApp `#25D366`, Surface `#faf8ff`, sticky top announcement bar with Alfafar address/hours, search header, `ES | EN` language switcher, floating staff shortcut bar for logged-in staff, mobile bottom nav, and 3-column commercial footer).
**Acceptance criteria:**
- [x] `storefront` app registered and `storefront_config` context processor provides `store_config` and `nav_categories` to public templates.
- [x] `/` resolves to `storefront:catalog` (HTTP 200 for anonymous and authenticated users) and `/staff/` resolves to `inventory:root`.
- [x] `base_public.html` renders Stitch typography, color tokens, sticky header, staff bar (when logged in), and Alfafar footer without loading internal `sw.js` push scripts.
**Verification:**
- [x] Tests pass: `.venv\Scripts\python.exe manage.py test tests.test_auth`
**Dependencies:** Task 92
**Files likely touched:**
- `storefront/apps.py`
- `storefront/context_processors.py`
- `storefront/urls.py`
- `storefront/templates/storefront/base_public.html`
- `config/settings.py`
- `config/urls.py`
- `inventory/urls.py`
- `tests/test_auth.py`
**Estimated scope:** Medium (5 files)

---

### Task 129: Public Catalog Homepage (`/`), 12-Category Rail, Price & Condition Filter Bar, Sorting, Responsive 4-Col/2-Col Product Grid (`_product_card.html`), Alfafar Store Banner & *"Saber más"* Modal (`_how_to_buy_modal.html`)
**Description:** Implement `catalog_view` in `storefront/views.py` and `storefront/templates/storefront/catalog.html` + partials `_product_card.html` and `_how_to_buy_modal.html` matching the Stitch desktop and mobile catalog reference designs (`desktop_catalog_homepage.html` & `mobile_catalog_homepage.html`). Include compact hero + 4 trust badges, horizontal scrollable 12-category rail, price range quick pills (`Todos`, `Menos de 20 €`, `20 € – 50 €`, `Más de 50 €`), condition pills (4 official states), results counter, sort dropdown (`newest`, `featured`, `price_asc`, `price_desc`), 4-col desktop / 2-col mobile product grid supporting 4 visual card states (`AVAILABLE`, `⭐ DESTACADO`, `⏳ RESERVADO`, and `VENDIDO` social proof), query-preserving pagination, Alfafar physical store section, and interactive *"¿Cómo comprar en Rápido Pack Alfafar? (Saber más)"* modal.
**Acceptance criteria:**
- [x] `/` filters accurately by `q` (search), `category` (slug), `price` (`lt_20`, `20_50`, `gt_50`), `condition`, and `sort` (`newest`, `featured`, `price_asc`, `price_desc`).
- [x] `_product_card.html` renders 1:1 WebP image with lazy loading, `DESTACADO` / `RESERVADO` / `VENDIDO` badges, condition pill, category + `Ref. #<id>`, Euro price, and conversion row.
- [x] `_how_to_buy_modal.html` opens/closes cleanly via keyboard (`Escape`), backdrop click, and *"Saber más"* buttons.
**Verification:**
- [x] Command succeeds: `.venv\Scripts\python.exe manage.py check`
**Dependencies:** Task 94
**Files likely touched:**
- `storefront/views.py`
- `storefront/templates/storefront/catalog.html`
- `storefront/templates/storefront/partials/_product_card.html`
- `storefront/templates/storefront/partials/_how_to_buy_modal.html`
**Estimated scope:** Medium (4 files)

---

### Task 130: Public Product Detail View (`/p/<slug>-<pk>/`), 60/40 Gallery & Lightbox, Verification Certificate Box, Decoupled `_purchase_box.html` & Outbound Click Tracking (`/go/whatsapp/<pk>/`, `/go/link/<link_pk>/`)
**Description:** Implement `public_product_detail_view`, `go_whatsapp_view`, and `go_marketplace_link_view` in `storefront/views.py` along with `storefront/templates/storefront/product_detail.html` and `storefront/templates/storefront/partials/_purchase_box.html`, matching Stitch `product_detail_and_modal.html`. Support canonical slug redirect (302 to `/p/<product.slug>-<pk>/` if slug differs), atomic `views_count` increment, 60%/40% desktop layout (`lg:col-span-7` main 1:1 image with zoom modal + thumbnail strip + Rápido Pack Verification Certificate box; `lg:col-span-5` sticky `_purchase_box.html` with pre-filled WhatsApp CTA via `/go/whatsapp/<pk>/`, *"Saber más"* modal trigger, active Wallapop/Vinted/eBay tiles via `/go/link/<link_pk>/`, Alfafar pickup assurance card, and structured AI description), plus related products grid.
**Acceptance criteria:**
- [x] `/p/<slug>-<pk>/` returns 200 for `public_visible()` products and 404 for draft/private/expired-sold products.
- [x] `_purchase_box.html` adapts to `AVAILABLE`, `RESERVADO` (disabled primary CTA), and `VENDIDO` states.
- [x] `/go/whatsapp/<pk>/` atomically increments `whatsapp_clicks` and redirects to `https://wa.me/<phone>?text=...` with product title, `Ref. #<id>`, price, and URL.
- [x] `/go/link/<link_pk>/` atomically increments `link.clicks_count` and redirects to the active marketplace listing URL.
**Verification:**
- [x] Command succeeds: `.venv\Scripts\python.exe manage.py check`
**Dependencies:** Task 95
**Files likely touched:**
- `storefront/views.py`
- `storefront/urls.py`
- `storefront/templates/storefront/product_detail.html`
- `storefront/templates/storefront/partials/_purchase_box.html`
**Estimated scope:** Medium (4 files)

---

### Task 131: SEO & Legal Compliance: OpenGraph + WhatsApp Rich Previews, `Schema.org/Product` JSON-LD, `/sitemap.xml`, `/robots.txt` & RGPD/LSSI Legal Pages
**Description:** Add OpenGraph meta tags (`og:title`, `og:description`, `og:image`, `og:url`, `og:type="product"`, `product:price:amount`, `product:price:currency="EUR"`) and `Schema.org/Product` JSON-LD (`Offer` with `InStock`/`SoldOut` and `UsedCondition`) to `product_detail.html` and `catalog.html`. Implement `/sitemap.xml` (`sitemap_view`), `/robots.txt` (`robots_view`), and standard RGPD/LSSI legal pages (`/legal/aviso-legal/`, `/legal/privacidad/`, `/legal/cookies/`) using `storefront/templates/storefront/legal_page.html` populated with `StorefrontConfiguration` data (`Carrer del Comte Ronrée, 8, 46910 Alfafar, Valencia`).
**Acceptance criteria:**
- [x] Product detail page includes valid JSON-LD `Product` schema and OpenGraph tags for WhatsApp link previews.
- [x] `/sitemap.xml` lists `/` and all `public_visible()` product canonical URLs.
- [x] `/robots.txt` allows `/` and `/p/` while disallowing `/admin/`, `/dashboard/`, `/intake/`, `/products/`, `/login/`, `/go/`.
- [x] `/legal/aviso-legal/`, `/legal/privacidad/`, and `/legal/cookies/` return HTTP 200 with Rápido Pack legal text.
**Verification:**
- [x] Command succeeds: `.venv\Scripts\python.exe manage.py check`
**Dependencies:** Task 96
**Files likely touched:**
- `storefront/views.py`
- `storefront/urls.py`
- `storefront/templates/storefront/legal_page.html`
- `storefront/templates/storefront/product_detail.html`
**Estimated scope:** Medium (4 files)

---

### Task 132: Bilingual Localization (`es`/`en`), Comprehensive Storefront & Security Firewall Test Suite (`tests/test_storefront.py`) & Full Regression Verification
**Description:** Add Spanish/English translations in `locale/es/LC_MESSAGES/django.po` and `locale/en/LC_MESSAGES/django.po` and compile with `python manage.py compile_locales`. Write `tests/test_storefront.py` testing: (1) `public_visible()` visibility and 7-day `SOLD` retention; (2) `test_public_storefront_never_leaks_internal_notes_or_clarifications` verifying `raw_note`, `clarifications`, and `created_by` never appear in HTML, OpenGraph, JSON-LD, or sitemap; (3) category, condition, price, search, and sort filtering; (4) `DESTACADO`, `RESERVADO`, and `VENDIDO` rendering; (5) `/go/whatsapp/<pk>/` and `/go/link/<link_pk>/` click counters and redirects; (6) SEO (`sitemap.xml`, `robots.txt`, JSON-LD, OpenGraph) and legal pages; (7) AI taxonomy extraction and `classify_products` command. Update `CHANGELOG.md` and run `ruff check .` and full test suite.
**Acceptance criteria:**
- [x] `tests/test_storefront.py` passes 100% including the mandatory non-leak security test.
- [x] All existing tests + new storefront tests pass (`python manage.py test`) with 0 failures.
- [x] `ruff check .` passes with 0 warnings.
- [x] `CHANGELOG.md` updated.
**Verification:**
- [x] Command succeeds: `.venv\Scripts\python.exe manage.py compile_locales`
- [x] Command succeeds: `.venv\Scripts\ruff.exe check .`
- [x] Command succeeds: `.venv\Scripts\python.exe manage.py test`
**Dependencies:** Task 92, Task 93, Task 94, Task 95, Task 96, Task 97
**Files likely touched:**
- `tests/test_storefront.py`
- `locale/es/LC_MESSAGES/django.po`
- `locale/en/LC_MESSAGES/django.po`

---

## Checkpoint 27: Public Marketplace Storefront Complete
- [x] `Category`, `StorefrontConfiguration`, and `Product` marketplace fields migrated and seeded with the 12 official Rápido Pack categories.
- [x] `/` renders the Stitch-designed Rápido Pack marketplace homepage and `/p/<slug>-<pk>/` renders the 60/40 product detail view.
- [x] `public_visible()` enforces 7-day `SOLD` social proof retention and strict internal data firewall (`raw_note` and `clarifications` never exposed).
- [x] Direct WhatsApp and Wallapop/Vinted click tracking works and displays in Manager staging views.
- [x] OpenGraph, Schema.org JSON-LD, `sitemap.xml`, `robots.txt`, and RGPD/LSSI legal pages work cleanly.
- [x] All automated tests and `ruff check .` pass with 0 errors.

---

## Phase 37: Corporate Business Landing Page (`/`), Revised Marketplace URLs (`/tienda/`) & Staff Router (`/panel/`) (Vertical Slice 33)

### Task 133: Revised URL Routing, 301 Canonical Slug Redirect, Spanish Query Param Aliases & Navigation Updates
**Description:** Update `storefront/urls.py`, `storefront/views.py`, and `inventory/urls.py` to implement the revised URL map: `/` (`storefront:home`), `/tienda/` (`storefront:catalog`), `/tienda/categoria/<slug:category_slug>/` (`storefront:category`), `/tienda/producto/<slug:slug>-<int:pk>/` (`storefront:product_detail` with 301 permanent redirect on slug mismatch), `/como-comprar/` (`storefront:how_to_buy`), `/go/whatsapp/` (`storefront:go_whatsapp`), `/go/whatsapp/<int:pk>/` (`storefront:go_whatsapp_product`), `/go/link/<int:link_pk>/` (`storefront:go_listing`), `/aviso-legal/` (`storefront:legal_notice`), `/privacidad/` (`storefront:privacy`), `/cookies/` (`storefront:cookies`), and `/panel/` (`inventory:root`, preserving `name="root"`). Maintain backwards-compatible redirects/aliases for legacy paths (`/p/<slug>-<pk>/` $\to$ 301, `/legal/<slug>/`, `/staff/`). Support Spanish query parameters (`?estado=`, `?precio=`, `?orden=`) alongside existing internal parameters (`?condition=`, `?price=`, `?sort=`, `?category=`). Update navigation links in `base_public.html`, `catalog.html`, `product_detail.html`, and `inventory/templates/inventory/base.html`.
**Acceptance criteria:**
- [x] `/`, `/tienda/`, `/tienda/categoria/<slug>/`, `/tienda/producto/<slug>-<pk>/`, `/como-comprar/`, `/go/whatsapp/`, `/go/whatsapp/<pk>/`, `/go/link/<link_pk>/`, `/aviso-legal/`, `/privacidad/`, `/cookies/`, and `/panel/` resolve and respond with expected HTTP status codes.
- [x] Requesting `/tienda/producto/wrong-slug-<pk>/` returns HTTP 301 permanent redirect to `/tienda/producto/<canonical-slug>-<pk>/`.
- [x] `/tienda/` and `/tienda/categoria/<slug>/` filter and sort via both Spanish query params (`estado`, `precio`, `orden`) and English aliases (`condition`, `price`, `sort`).
**Verification:**
- [x] Command succeeds: `.venv\Scripts\python.exe manage.py check`
**Dependencies:** Checkpoint 36
**Files likely touched:**
- `storefront/urls.py`
- `storefront/views.py`
- `inventory/urls.py`
- `storefront/templates/storefront/base_public.html`
- `storefront/templates/storefront/catalog.html`
**Estimated scope:** Medium (5 files)

---

### Task 134: Corporate Business Landing Page (`/` — `home.html`), Local Stitch Assets, Top 4 *"Recién llegados"* & `LocalBusiness` JSON-LD
**Description:** Download and optimize the Stitch landing page hero and brand identity images into `inventory/static/img/storefront/`. Implement `home_view` in `storefront/views.py` querying the 4 newest available products (`Product.objects.public_visible().filter(is_sold=False, is_reserved=False).order_by("-created_at")[:4]` with `only(*SAFE_PUBLIC_PRODUCT_FIELDS)` and `prefetch_related` of images/links) and building `Schema.org/LocalBusiness` JSON-LD. Create `storefront/templates/storefront/home.html` faithfully implementing the Stitch landing page (`docs/stitch_references/landing_page.html`): split hero (`fetchpriority="high"` on LCP hero image per `modern-web-guidance`), carrier logo strip (`SEUR`, `GLS`, `InPost`, `Amazon Hub`, `Kanguro`, `DHL`, `Punto Pack Oficial`), 4 parcel service cards (`#paqueteria`, `#punto-pack`) + 3-step workflow, brand story (`#quienes-somos` / `#sobre-nosotros`) + 4 value cards, 4-column *"Recién llegados"* grid using `_product_card.html` + *"Ver toda la tienda →"* (`/tienda/`), trust stats band, Alfafar location & contact card (`#contacto`), and final CTA banner.
**Acceptance criteria:**
- [x] `GET /` (`storefront:home`) returns HTTP 200 with all 10 Stitch landing sections, `LocalBusiness` JSON-LD, and up to 4 newest available (`is_sold=False, is_reserved=False`) products.
- [x] Hero LCP image uses `fetchpriority="high"` without `loading="lazy"`; below-the-fold images use `loading="lazy"`.
- [x] `home_view` strictly enforces `SAFE_PUBLIC_PRODUCT_FIELDS` (never exposing `raw_note` or `clarifications`).
**Verification:**
- [x] Command succeeds: `.venv\Scripts\python.exe manage.py check`
**Dependencies:** Task 133
**Files likely touched:**
- `storefront/views.py`
- `storefront/templates/storefront/home.html`
- `inventory/static/img/storefront/hero_counter.webp`
- `inventory/static/img/storefront/shop_team.webp`
**Estimated scope:** Medium (4 files)

---

### Task 135: Standalone *"¿Cómo comprar?"* Page (`/como-comprar/`), Updated `/sitemap.xml` & `/robots.txt`
**Description:** Create `storefront/templates/storefront/how_to_buy.html` and `how_to_buy_view` in `storefront/views.py` serving `/como-comprar/` as a shareable, non-JS page containing the full *"¿Cómo comprar en Rápido Pack Alfafar?"* guide (24h WhatsApp hold, free in-store pickup at Carrer del Comte Ronrée 8, shipping via Wallapop/Vinted, payment methods, and FAQ). Update `sitemap_view` to include `/`, `/tienda/`, all 12 `/tienda/categoria/<slug>/` URLs, all `public_visible()` `/tienda/producto/<slug>-<pk>/` URLs, `/como-comprar/`, `/aviso-legal/`, `/privacidad/`, and `/cookies/`. Update `robots_view` to allow `/`, `/tienda/` and disallow `/admin/`, `/panel/`, `/dashboard/`, `/intake/`, `/products/`, `/login/`, `/api/`, and `/go/`.
**Acceptance criteria:**
- [x] `GET /como-comprar/` returns HTTP 200 with full purchase & pickup instructions and links to `/tienda/` and `/go/whatsapp/`.
- [x] `/sitemap.xml` includes `/`, `/tienda/`, `/tienda/categoria/<slug>/`, `/tienda/producto/<slug>-<pk>/`, `/como-comprar/`, and legal URLs.
- [x] `/robots.txt` disallows `/admin/`, `/panel/`, `/dashboard/`, `/intake/`, `/products/`, `/login/`, `/api/`, `/go/`.
**Verification:**
- [x] Command succeeds: `.venv\Scripts\python.exe manage.py check`
**Dependencies:** Task 133, Task 100
**Files likely touched:**
- `storefront/views.py`
- `storefront/templates/storefront/how_to_buy.html`
- `storefront/templates/storefront/partials/_how_to_buy_modal.html`
**Estimated scope:** Small to Medium (3 files)

---

### Task 136: Bilingual Localization (`es`/`en`), Updated Automated & Browser Test Suites, Linter & Full Regression Verification
**Description:** Add Spanish and English translations for all new landing page and `/como-comprar/` strings in `locale/es/LC_MESSAGES/django.po` and `locale/en/LC_MESSAGES/django.po` and compile via `python manage.py compile_locales`. Update `tests/test_storefront.py`, `tests/test_auth.py`, and `tests/test_browser_daily_workflow.py` to test the new `/` landing page (including `LocalBusiness` JSON-LD, 4 newest available products, and non-leak security firewall on `/`), `/tienda/`, `/tienda/categoria/<slug>/`, `/tienda/producto/<slug>-<pk>/` (including 301 canonical slug redirect), `/como-comprar/`, `/go/whatsapp/`, `/aviso-legal/`, `/privacidad/`, `/cookies/`, and `/panel/`. Update `CHANGELOG.md`, run `ruff check .`, and run the full test suite (`python manage.py test`).
**Acceptance criteria:**
- [x] Translations compiled with `python manage.py compile_locales`.
- [x] `tests/test_storefront.py`, `tests/test_auth.py`, and `tests/test_browser_daily_workflow.py` pass 100%.
- [x] Full test suite passes (`python manage.py test`) with 0 failures.
- [x] `ruff check .` passes with 0 warnings.
**Verification:**
- [x] `.venv\Scripts\python.exe manage.py compile_locales`
- [x] `.venv\Scripts\ruff.exe check .`
- [x] `.venv\Scripts\python.exe manage.py test`
**Dependencies:** Task 133, Task 100, Task 101
**Files likely touched:**
- `locale/es/LC_MESSAGES/django.po`
- `locale/en/LC_MESSAGES/django.po`
- `tests/test_storefront.py`
- `tests/test_auth.py`
- `tests/test_browser_daily_workflow.py`
- `CHANGELOG.md`
**Estimated scope:** Medium (5-6 files)

---

## Checkpoint 37: Corporate Landing Page & Revised URLs Complete
- [x] `/` renders the Stitch corporate business landing page with parcel carriers, services, brand story, 4 newest products, trust stats, Alfafar map/contact, and `LocalBusiness` JSON-LD.
- [x] `/tienda/` and `/tienda/categoria/<slug>/` serve the filterable marketplace catalog with Spanish and English query param support.
- [x] `/tienda/producto/<slug>-<pk>/` renders the 60/40 product detail page and 301 redirects non-canonical slugs.
- [x] `/como-comprar/` and `/aviso-legal/`, `/privacidad/`, `/cookies/` render cleanly.
- [x] `/panel/` routes staff (`name="root"` preserved).
- [x] Full automated test suite and `ruff check .` pass with 0 errors.

---

## Phase 38: Comprehensive Project Texts & Bilingual Localization Audit & Fixes (Vertical Slice 34)

### Task 137: Audit & Harmonize Template Text & Python Code to English Source `msgid`s
**Description:** Harmonize mixed Spanish/English `msgid`s across storefront templates (`storefront/templates/storefront/home.html`, `how_to_buy.html`, `_how_to_buy_modal.html`, `base_public.html`, `legal_page.html`, `_purchase_box.html`, etc.) and `storefront/views.py` to use clean, natural English `msgid`s following standard Django gettext conventions. Wrap any remaining hardcoded strings in `{% trans %}` or `_()`.
**Acceptance criteria:**
- [x] Storefront templates and views use English `msgid`s.
- [x] Any previously hardcoded customer-facing or staff-facing strings wrapped in translation tags.
- [x] No syntax errors or broken template tags.
**Verification:**
- [x] `.venv\Scripts\python.exe manage.py check`
**Dependencies:** None
**Files likely touched:**
- `storefront/templates/storefront/home.html`
- `storefront/templates/storefront/how_to_buy.html`
- `storefront/templates/storefront/base_public.html`
- `storefront/templates/storefront/legal_page.html`
- `storefront/templates/storefront/partials/_how_to_buy_modal.html`
- `storefront/templates/storefront/partials/_purchase_box.html`
- `storefront/views.py`
- `inventory/templates/inventory/product_detail.html`
- `inventory/templates/inventory/dashboard.html`
**Estimated scope:** Medium to Large (8-10 files)

---

### Task 138: Complete Bilingual Translation Catalogs (`es` and `en`)
**Description:** Update `locale/es/LC_MESSAGES/django.po` with 100% complete, verified Spanish translations for all English `msgid`s in the project (including newly harmonized storefront texts, `inventory/models.py`, `inventory/forms.py`, `inventory/views.py`, `inventory/services/image_service.py`, and `inventory/admin.py`). Fix the empty translation entry `'You have %(count)s product clarification awaiting your answer.'`. Create and populate `locale/en/LC_MESSAGES/django.po`. Compile both catalogs using `python manage.py compile_locales`.
**Acceptance criteria:**
- [x] `locale/es/LC_MESSAGES/django.po` contains 0 untranslated entries and 0 fuzzy entries.
- [x] `locale/en/LC_MESSAGES/django.po` created and populated.
- [x] `python manage.py compile_locales` successfully compiles both `.mo` catalogs without errors.
**Verification:**
- [x] `.venv\Scripts\python.exe manage.py compile_locales`
- [x] `.venv\Scripts\python.exe -c "import polib; po_es = polib.pofile('locale/es/LC_MESSAGES/django.po'); assert len(po_es.untranslated_entries()) == 0; print('ES Untranslated:', len(po_es.untranslated_entries()))"`
**Dependencies:** Task 137
**Files likely touched:**
- `locale/es/LC_MESSAGES/django.po`
- `locale/es/LC_MESSAGES/django.mo`
- `locale/en/LC_MESSAGES/django.po`
- `locale/en/LC_MESSAGES/django.mo`
**Estimated scope:** Medium (4 files)

---

### Task 139: Automated Bilingual Test Suites & Playwright Real-Browser Verification
**Description:** Extend `tests/test_i18n.py` and `tests/test_storefront.py` to assert that all storefront and staging endpoints render accurately in both Spanish (`es`) and English (`en`), verifying language switcher cookies and `Accept-Language` headers. Update `tests/test_browser_daily_workflow.py` with Playwright assertions in real Google Chrome verifying bilingual display and live language toggling.
**Acceptance criteria:**
- [x] `tests/test_i18n.py` tests storefront views (`/`, `/tienda/`, `/como-comprar/`, legal pages) in both `es` and `en`.
- [x] `tests/test_browser_daily_workflow.py` verifies bilingual rendering in real Chrome.
- [x] All automated tests pass 100% (`manage.py test`).
**Verification:**
- [x] `.venv\Scripts\python.exe manage.py test tests.test_i18n`
- [x] `.venv\Scripts\python.exe manage.py test tests.test_storefront`
- [x] `.venv\Scripts\python.exe manage.py test tests.test_browser_daily_workflow`
**Dependencies:** Task 138
**Files likely touched:**
- `tests/test_i18n.py`
- `tests/test_storefront.py`
- `tests/test_browser_daily_workflow.py`
**Estimated scope:** Medium (3 files)

---

### Task 140: Quality Gate, Changelog & Release Preparation
**Description:** Run full test suite, system check, translation compilation, and Ruff linter with 0 errors/warnings. Update `CHANGELOG.md` detailing the comprehensive bilingual localization audit. Prepare release notes and stop before merge to await user authorization.
**Acceptance criteria:**
- [ ] `python manage.py check` passes with 0 issues.
- [ ] `ruff check .` passes with 0 warnings.
- [ ] `python manage.py test` passes 100%.
- [ ] `CHANGELOG.md` updated.
- [ ] User approval requested before any merge into `master`.
**Verification:**
- [ ] `.venv\Scripts\ruff.exe check .`
- [ ] `.venv\Scripts\python.exe manage.py test`
**Dependencies:** Task 139
**Files likely touched:**
- `CHANGELOG.md`
- `tasks/todo.md`
**Estimated scope:** Small (2 files)

---

## Checkpoint 38: Comprehensive Project Texts & Bilingual Localization Complete
- [x] All storefront, staging, model, form, error, and admin texts follow standard English `msgid` convention.
- [x] Spanish catalog (`locale/es/LC_MESSAGES/django.po` and `.mo`) is 100% translated with 0 empty entries.
- [x] English catalog (`locale/en/LC_MESSAGES/django.po` and `.mo`) is present and cleanly compiled.
- [x] Chrome browser tests verify bilingual rendering across landing page, catalog, details, and modals.
- [x] 100% tests pass and clean linter.










---

# Phase 39: Comprehensive UI/UX Design System, Usability & Accessibility (WCAG 2.1 AA) Audit & Remediation (Vertical Slice 35)

Full audit specification: [`docs/prds/PRD-ui-ux-accessibility-audit.md`](../docs/prds/PRD-ui-ux-accessibility-audit.md)

## Task 141: Global App Shells, Skip Links, Landmarks, Typography (`rem` & `text-scale`), & Contrast Hardening
**Goal:** Establish WCAG 2.1 AA landmark navigation, skip links, relative `rem` typography, OS text-scale opt-in, mobile 16px input zoom prevention, and accessible header/footer contrast across the staff shell (`inventory/base.html`), public storefront shell (`storefront/base_public.html`), and login screen (`registration/login.html`).
**Acceptance Criteria:**
- [x] `[A-01]` Both `inventory/templates/inventory/base.html` and `storefront/templates/storefront/base_public.html` render a keyboard-focusable "Skip to main content" link (`<a href="#main-content" class="sr-only focus:not-sr-only ...">`) as the first interactive element in `<body>`, targeting `<main id="main-content" tabindex="-1">`.
- [x] `[A-02]` `<nav id="desktop-nav">` in `inventory/base.html` has `aria-label="{% trans 'Primary' %}"` to distinguish it from `#mobile-menu` and page-level `<nav>` landmarks.
- [x] `[A-03]` Mobile search wrapper in `storefront/base_public.html` includes `focus-within:ring-2 focus-within:ring-primary` so keyboard focus on the mobile search `<input>` is clearly visible.
- [x] `[A-11]` `#global-push-banner` and `.flash-message` alerts in `inventory/base.html` include proper live-region semantics (`role="status"` / `role="alert"`, `aria-live="polite"`) and accessible dismiss buttons (`aria-label="{% trans 'Dismiss notification' %}"`, `min-w-[36px] min-h-[36px]`).
- [x] `[V-01]` & `[U-04]` `registration/login.html` promotes its page heading to `<h1>`, adds `autocomplete="username"` and `autocomplete="current-password"` on `#id_username` / `#id_password`, and associates field/non-field errors via `role="alert"`.
- [x] `[V-03]`, `[V-05]`, `[V-06]`, `[V-09]`, `[V-10]` Replace invalid `py-0.2` with `py-0.5`, convert fixed `px` font-size tokens in `storefront/base_public.html` to `rem` (minimum `0.75rem`), add `<meta name="text-scale" content="scale">` and mobile `@media (max-width: 640px)` `16px` input font-size rule to `storefront/base_public.html`, remove `text-[10px]`/`text-[11px]` in `inventory/base.html`, and upgrade low-contrast footer/logo colors (`text-slate-400` -> `text-slate-500`, `text-secondary-container` `#fe932c` -> `text-[#b45309]` / `text-secondary`).
**Verification:**
- [x] `.venv\Scripts\python.exe manage.py check`
- [x] `.venv\Scripts\python.exe manage.py test tests.test_storefront tests.test_i18n`
**Dependencies:** None
**Files likely touched:**
- `inventory/templates/inventory/base.html`
- `storefront/templates/storefront/base_public.html`
- `inventory/templates/registration/login.html`
**Estimated scope:** Small (3 files)

---

## Task 142: Storefront Visual Contrast, Decorative Icon Hiding (`aria-hidden="true"`), Sticky Layout Offset & Touch Target Sizing
**Goal:** Remediate WCAG AA color contrast failures on WhatsApp/Condition badges, hide Material Symbols ligatures from screen readers across all storefront templates, fix the mobile sticky category bar overlap, and enlarge mobile filter/navigation touch targets.
**Acceptance Criteria:**
- [x] `[V-07]` All WhatsApp primary CTAs (`bg-[#25D366]`) across `storefront/templates/` use dark high-contrast text (`text-slate-950 font-bold`, **9.4:1** contrast) or dark accessible emerald (`bg-[#128C7E] text-white`, **>4.5:1** contrast), eliminating 2.10:1 white-on-neon-green contrast failures.
- [x] `[V-08]` Used condition badges in `storefront/templates/storefront/partials/_product_card.html` replace `bg-[#F59E0B] text-white` (2.15:1) with high-contrast `bg-amber-400 text-slate-950` or `bg-amber-700 text-white` (>= 4.5:1).
- [x] `[A-09]` Every decorative `<span class="material-symbols-outlined">...</span>` across `storefront/templates/` (`base_public.html`, `home.html`, `catalog.html`, `product_detail.html`, `how_to_buy.html`, `legal_page.html`, `_product_card.html`, `_purchase_box.html`, `_how_to_buy_modal.html`) includes `aria-hidden="true"`.
- [x] `[V-02]`, `[V-04]`, `[V-06]`, `[U-01]` Fix sticky category rail mobile top offset in `storefront/catalog.html` (`top-[148px] md:top-[108px]`), promote modal dialog titles (`#how-to-buy-modal-title`, `#lightbox-title`) from `<h3>` to `<h2>`, replace `text-[10px]`/`text-[11px]` with `text-xs`, and increase mobile touch target heights (`min-h-[36px]` / `min-h-[44px]`) on language switchers, category pills, and filter chips.
**Verification:**
- [x] `.venv\Scripts\python.exe manage.py test tests.test_storefront`
**Dependencies:** Task 141
**Files likely touched:**
- `storefront/templates/storefront/home.html`
- `storefront/templates/storefront/catalog.html`
- `storefront/templates/storefront/product_detail.html`
- `storefront/templates/storefront/how_to_buy.html`
- `storefront/templates/storefront/legal_page.html`
- `storefront/templates/storefront/partials/_product_card.html`
- `storefront/templates/storefront/partials/_purchase_box.html`
- `storefront/templates/storefront/partials/_how_to_buy_modal.html`
**Estimated scope:** Medium (8 files)

---

## Task 143: Staff Dashboard & Intake Accessibility: Heading Hierarchy, Micro-Font Elimination, Keyboard Focus & Lightbox Focus Management
**Goal:** Remediate heading skips, sub-12px micro-fonts, low-contrast amber badges, unassociated form labels, missing field error display, and modal focus management in `inventory/dashboard.html` and `inventory/intake.html`.
**Acceptance Criteria:**
- [x] `[V-02]` Fix skipped heading levels (`<h1>` -> `<h2>`) in `inventory/dashboard.html` (empty state heading) and `inventory/intake.html` (pending clarifications alert heading, recent uploads heading, and `#imageModalTitle`).
- [x] `[V-06]`, `[V-08]`, `[V-09]` Replace all `text-[10px]` and `text-[11px]` classes in `inventory/dashboard.html` and `inventory/intake.html` with `text-xs`, upgrade `bg-amber-500 text-white` badges to WCAG AA contrast (`bg-amber-600`/`bg-amber-700 text-white` or `bg-amber-400 text-slate-950`), and upgrade `text-slate-400` metadata labels to `text-slate-500`.
- [x] `[U-03]` & `[A-08]` Add `for="imageInput"` to the Photos `<label>` in `inventory/intake.html`, render `{{ form.raw_note.errors }}` and `{{ form.non_field_errors }}` with `role="alert"`, and replace `alt="thumb"` with descriptive alt text (`alt="{{ item.ai_title|default:item.raw_note|truncatechars:40 }}"`).
- [x] `[A-04]` Update `openImageModal()` and `closeImageModal()` in `inventory/intake.html` to move focus to `#closeImageModalBtn` on open, trap `Tab` focus inside `#imagePreviewModal`, and restore focus to the triggering button on close.
**Verification:**
- [x] `.venv\Scripts\python.exe manage.py test tests.test_views tests.test_dashboard_scopes`
**Dependencies:** Task 141
**Files likely touched:**
- `inventory/templates/inventory/dashboard.html`
- `inventory/templates/inventory/intake.html`
**Estimated scope:** Small (2 files)

---

## Task 144: Product Detail Workspace UX & Accessibility: Eliminate Native `alert()`/`confirm()`, Form Error Rendering, Explicit `<label for>` Associations & Keyboard Gallery Navigation
**Goal:** Bring `inventory/product_detail.html` into full compliance with `AGENTS.md` and WCAG 2.1 AA by replacing all 5 native `alert()`/`confirm()` calls with accessible dialogs/toasts, rendering inline field validation errors, associating all 9 unlabeled inputs/labels, and making the image gallery and modals keyboard-navigable.
**Acceptance Criteria:**
- [x] `[V-01]` & `[U-05]` Add a primary `<h1>` displaying the product title (`{{ product.ai_title|default:product.raw_note|truncatechars:70 }}`) and status context in the top header of `inventory/product_detail.html`.
- [x] `[U-02]` Remove all 4 native `confirm()` calls (delete photo, dismiss clarification, delete direct note, remove marketplace link) and 1 native `alert()` call (`copyToClipboard` empty state) in `inventory/product_detail.html`, replacing them with a reusable accessible confirmation modal (`role="dialog"`, `aria-modal="true"`, `Escape`/backdrop dismissal, focus trap + focus return) and inline accessible status feedback (`role="status"`).
- [x] `[U-03]` Render `form.non_field_errors`, `form.ai_title.errors`, `form.ai_description.errors`, `form.sale_price.errors`, `form.status.errors`, `form.sold_channel_type.errors`, `form.sold_marketplace.errors`, and `form.sold_channel_notes.errors` directly adjacent to their respective inputs with `role="alert"` and `aria-describedby`.
- [x] `[A-04]`, `[A-05]`, `[A-06]`, `[A-07]`, `[A-08]`, `[A-10]` Make `.gallery-view-trigger` keyboard-focusable (`<button type="button">` or `role="button" tabindex="0"` with `Enter`/`Space` support) and give images descriptive `alt` text; add `Escape`/backdrop dismissal and focus trap/restoration to `#deleteProductModal`; complete `aria-controls` / `role="tabpanel"` on `#tabBtnDirectNote` & `#tabBtnAskDoubt`; add `aria-expanded` to `#toggleStatusLogsBtn` and `aria-pressed` to `#toggleReorderModeBtn`; and add explicit `<label for="...">` or `aria-label` to all 9 unassociated inputs in Clarifications Hub, Sold Channel attribution, and Marketplace Links.
- [x] `[V-06]`, `[V-08]`, `[V-09]` Replace all `text-[10px]` and `text-[11px]` occurrences in `inventory/product_detail.html` with `text-xs`, and fix low-contrast amber badges (`bg-amber-500 text-white`).
**Verification:**
- [x] `.venv\Scripts\python.exe manage.py test tests.test_views tests.test_product_soft_delete tests.test_clarifications`
**Dependencies:** Task 141, Task 143
**Files likely touched:**
- `inventory/templates/inventory/product_detail.html`
- `inventory/forms.py`
**Estimated scope:** Medium (2 files)

---

## Task 145: Bilingual Localization (`es`/`en`), Automated Accessibility & UI Test Suite (`tests/test_ui_accessibility.py`), Linter & Full Regression Gate
**Goal:** Translate any newly introduced UI strings (`Skip to main content`, modal headings/buttons, aria-labels) in `locale/es/LC_MESSAGES/django.po` & `locale/en/LC_MESSAGES/django.po`, compile `.mo` catalogs, add an automated regression test suite (`tests/test_ui_accessibility.py`) verifying all 22 audit remediations, and pass the full quality gate.
**Acceptance Criteria:**
- [x] All new `{% trans %}` strings have complete Spanish and English entries in `locale/es/LC_MESSAGES/django.po` and `locale/en/LC_MESSAGES/django.po` and compile cleanly via `python manage.py compile_locales`.
- [x] New test suite `tests/test_ui_accessibility.py` asserts:
  - Presence of skip links (`href="#main-content"`) and `<main id="main-content">` on both `inventory/base.html` and `storefront/base_public.html`.
  - Presence of `<h1>` on login, dashboard, intake, product detail, storefront home, catalog, and product detail pages.
  - Absence of `text-[10px]`, `text-[11px]`, `py-0.2`, `confirm(`, and `alert(` across rendered templates.
  - Presence of `aria-hidden="true"` on Material Symbols icons in storefront templates.
  - Field-level validation error rendering on `product_detail.html` when invalid status/sale_price/sold_channel data is posted.
- [x] `CHANGELOG.md` and `tasks/todo.md` updated.
**Verification:**
- [x] `.venv\Scripts\python.exe manage.py compile_locales`
- [x] `.venv\Scripts\ruff.exe check .`
- [x] `.venv\Scripts\python.exe manage.py check`
- [x] `.venv\Scripts\python.exe manage.py test`
**Dependencies:** Task 141, Task 142, Task 143, Task 144
**Files likely touched:**
- `tests/test_ui_accessibility.py`
- `locale/es/LC_MESSAGES/django.po`
- `locale/en/LC_MESSAGES/django.po`
- `CHANGELOG.md`
- `tasks/todo.md`
- `tasks/plan.md`
**Estimated scope:** Medium (6 files)

---

## Checkpoint 39: UI/UX Design System, Usability & Accessibility Audit Remediation Complete
- [x] All 22 findings (`[V-01]`–`[V-10]`, `[U-01]`–`[U-05]`, `[A-01]`–`[A-11]`) in `docs/prds/PRD-ui-ux-accessibility-audit.md` are resolved and verified by automated tests.
- [x] Zero native browser `alert()` / `confirm()` calls remain in any template.
- [x] Zero sub-12px micro-font classes (`text-[10px]`, `text-[11px]`) or fixed `px` font-size tokens remain.
- [x] 100% of automated tests (`manage.py test`), Django checks (`manage.py check`), locale compilation (`manage.py compile_locales`), and Ruff checks (`ruff check .`) pass with zero warnings.


---

# Phase 41: On-Demand Mobile Photo Crop & Rotate in Intake

### Task 145: Vendor Cropper.js v1.6.2 & Upgrade Intake Lightbox with Crop & Rotate Controls (`inventory/static/inventory/vendor/`, `inventory/templates/inventory/intake.html`)
- [x] Vendor `cropper.min.js` and `cropper.min.css` (v1.6.2) in `inventory/static/inventory/vendor/`.
- [x] Add `.photo-edit-btn` (`✂️`) trigger on each 2-column preview card and initialize Cropper.js in `#imagePreviewModal` with `#rotateLeftBtn` (`↺ 90°`), `#rotateRightBtn` (`↻ 90°`), and `#applyCropBtn`.
- [x] Export cropped/rotated canvas to `.webp` (`max 2560px`, `0.82` quality), update `selectedFiles[idx]`, and call `syncFileInput()`.

### Task 146: Bilingual Localization, Tests & Mobile Responsive Verification (`locale/es/LC_MESSAGES/django.po`, `tests/test_intake_low_dpi.py`, `CHANGELOG.md`)
- [x] Add Spanish translations for crop/rotate UI strings and compile `.mo` catalogs.
- [x] Extend `tests/test_intake_low_dpi.py` and verify Playwright responsive tests (`320×711` and `360×800`).
- [x] Update `CHANGELOG.md` and pass `ruff check .`, `manage.py check`, and test suites.

---

# Phase 42: Marketplace Links Mobile Redesign: Active Listing Hub

### Task 147: View Context & Partitioned Listing Data (`inventory/views.py`)
- [x] In `product_detail_view`, calculate and supply `active_listing_links` and `unlinked_sites` in context alongside existing `site_links_data` (for backwards compatibility).
- [x] Verify manager permission enforcement and POST link handling in `product_manage_link_view`.

### Task 148: Active Listing Hub, Quick-Action Tiles & Progressive Disclosure Modals (`inventory/templates/inventory/product_detail.html`)
- [x] Replace cluttered marketplace rows with compact Active Listing Tiles: brand name, click badge, 1-tap copy button (`min-h-[40px]`), direct link (`↗ Ver`), and settings button (`⚙️`).
- [x] Implement empty state and progressive disclosure `[ ➕ Vincular Marketplace ]` button when unlinked sites exist.
- [x] Implement accessible `#addListingModal` for picking an unlinked site and pasting a URL.
- [x] Implement accessible `#editListingModal` for editing URL or deleting a link with CSRF and confirm prompt.
- [x] Ensure mobile touch targets `>= 40px` and zero horizontal overflow on `360×800` and `320×711` viewports.

### Task 149: Bilingual Translations, Automated Tests & Verification Gate (`locale/`, `tests/`, `CHANGELOG.md`)
- [x] Add Spanish and English translations in `locale/` and compile `.mo` catalogs via `compile_locales`.
- [x] Create automated test suite `tests/test_marketplace_links_mobile.py` covering context partitioning, active tiles, add modal, edit/delete modal, and permissions.
- [x] Update `tests/test_oppo_a74_responsive.py` with Playwright assertions for zero horizontal overflow and modal interaction.
- [x] Update `CHANGELOG.md`, run `ruff check .`, `manage.py check`, and test suite.

### Checkpoint 42: Marketplace Links Mobile Redesign Complete
- [x] Zero duplicate input boxes when listings exist.
- [x] Unlisted platforms take zero default vertical height; 100% accessible modals for adding/editing.
- [x] 100% of automated tests and responsive checks pass.



---

# Phase 43: Ready to Publish Dashboard Filter & Automated Phase Transition Revision

### Task 150: Domain Layer Lifecycle State Machine & Save Hook Hardening (`inventory/models.py`)
- [x] Refine `Product.compute_lifecycle_status()` to cleanly check `ai_title`, `ai_description`, `sale_price > 0`, pending doubts, and active platform links.
- [x] Fix `Product.save()` on existing products (`not is_adding`) so products never remain stuck in `AWAITING_INFO` once clarifications are resolved.
- [x] Connect `ProductImage` post-save and post-delete signals to re-sync lifecycle status.
- [x] Verification: `.venv\Scripts\python.exe manage.py test tests.test_lifecycle`

### Task 151: Clarification Views Status Calculation & Flash Message Alignment (`inventory/views.py`)
- [x] Remove hardcoded `product.status = ProductStatus.READY` in `product_answer_clarification_view` and `product_delete_clarification_view`.
- [x] Refresh product state from DB after clarification resolution/deletion and emit status-accurate feedback messages.
- [x] Verification: `.venv\Scripts\python.exe manage.py test tests.test_clarifications`

### Task 152: Dashboard Filter Replacement, Query Aggregation & Template UI (`inventory/views.py`, `inventory/templates/inventory/dashboard.html`)
- [x] In `dashboard_view`, support `?status=ready` as primary filter, preserve `?status=active` backward compatibility, filter by `status=ProductStatus.READY`, and calculate `ready_count` in aggregation.
- [x] In `inventory/templates/inventory/dashboard.html`, replace the `Active` tab in the segmented status rail with `✨ Ready to Publish` (`#tab-ready`, `({{ ready_count }})`).
- [x] Update product card badge from `✨ Ready` to `✨ Ready to Publish`.
- [x] Verification: `.venv\Scripts\python.exe manage.py test tests.test_dashboard`

### Task 153: Bilingual Translations, Automated Tests, Documentation & Quality Gate (`locale/`, `tests/`, `CHANGELOG.md`, `tasks/todo.md`)
- [x] Update `locale/es/LC_MESSAGES/django.po` and `locale/en/LC_MESSAGES/django.po` with `Ready to Publish` / `Listo para publicar` and compile `.mo` catalogs via `compile_locales`.
- [x] Update unit and integration tests in `tests/test_lifecycle.py`, `tests/test_dashboard.py`, and `tests/test_dashboard_responsive.py`.
- [x] Update `CHANGELOG.md` and check off tasks in `tasks/todo.md`.
- [x] Run full quality gate: `ruff check .`, `manage.py check`, `manage.py compile_locales`, and `manage.py test`.

### Checkpoint 43: Ready to Publish Filter & Automated Phase Transitions Complete
- [x] `Active` tab is replaced by `✨ Ready to Publish` (`?status=ready`) with accurate `({{ ready_count }})` count and `?status=active` aliasing.
- [x] Automatic phase transitions deterministically assign `DRAFT`, `PRICE_PENDING`, `AWAITING_INFO`, `READY`, `PUBLISHED`, `BLOCKED`, and `SOLD` without getting stuck in `AWAITING_INFO`.
- [x] 100% of automated tests pass, zero warnings in Ruff and Django checks, zero horizontal tab wrapping on OPPO A74 mobile viewports.

---

# Phase 44: Granular Out-of-Sync Change Tracking

### Task 154: Domain Layer & Schema: PlatformSyncReason, platform_sync_reasons & Model Methods (`inventory/models.py`, `inventory/migrations/`, `inventory/admin.py`)
- [x] Add `PlatformSyncReason` enum (`photos`, `title`, `description`, `price`, `other`).
- [x] Add `Product.platform_sync_reasons = models.JSONField(default=list, blank=True)`.
- [x] Add `Product.add_platform_sync_reasons(*reasons, user=None, commit=True)` with canonical sorting and duplicate deduplication.
- [x] Add `Product.platform_sync_reason_badges` property returning icon, code, and localized label.
- [x] Update `Product.save()` to detect changes on published products (`price`, `title`, `description`, `other` for `is_reserved`) and accumulate reasons into `platform_sync_reasons`.
- [x] Update `Product.mark_platform_synced()` to clear `platform_sync_reasons` to `[]`, set `needs_platform_sync = False`, and record the resolved reasons in `ProductStatusLog`.
- [x] Generate and apply migrations (`makemigrations` & `migrate`) and register in `inventory/admin.py`.
- [x] Verification: `.venv\Scripts\python.exe manage.py test tests.test_published_platform_sync`

### Task 155: Signal & Endpoint Integration for Image & Clarification Operations (`inventory/views.py`, `inventory/models.py`)
- [x] In `inventory/views.py`, update `product_upload_images_view`, `product_delete_image_view`, `product_reorder_images_view`, `product_edit_image_view`, and `product_detail_view` to call `product.add_platform_sync_reasons(PlatformSyncReason.PHOTOS, user=request.user)`.
- [x] In `inventory/models.py`, update `sync_product_on_clarification_save` to call `product.add_platform_sync_reasons(PlatformSyncReason.OTHER, user=acting_user)` when clarifications (doubts or direct notes) are opened or answered on published products.
- [x] Verification: `.venv\Scripts\python.exe manage.py test tests.test_published_platform_sync tests.test_clarifications`

### Task 156: Push Notification Enhancement (`inventory/services/push_service.py`)
- [x] In `send_out_of_sync_notification()`, format human-readable reason labels (e.g., `"Updated: Photos, Price"`) into the push body text.
- [x] Verification: `.venv\Scripts\python.exe manage.py test tests.test_out_of_sync_notifications`

### Task 157: User Interface & Mobile Badges (`inventory/templates/inventory/product_detail.html`, `inventory/templates/inventory/dashboard.html`)
- [x] In `product_detail.html`: Inside `#platformSyncBanner`, render distinct, tactile category badge pills (`📷 Photos`, `🏷️ Title`, `📝 Description`, `💰 Price`, `📌 Other`) using wrapping flex.
- [x] In `dashboard.html`: Display compact change category icons within the `⚠️ Update Platforms` badge with accessible tooltip and ARIA labels.
- [x] Verification: `.venv\Scripts\python.exe manage.py test tests.test_dashboard tests.test_dashboard_responsive`

### Task 158: Bilingual Translations, Automated Tests, Documentation & Quality Gate (`locale/`, `tests/`, `CHANGELOG.md`, `tasks/todo.md`)
- [x] Add Spanish translations in `locale/es/LC_MESSAGES/django.po` and compile `.mo` catalogs via `manage.py compile_locales`.
- [x] Author comprehensive test suite in `tests/test_published_platform_sync.py` covering all triggers, multi-edit accumulation, sync clearing, and responsive rendering on `320×711` & `360×800` (OPPO A74).
- [x] Update `CHANGELOG.md` under `## [Unreleased]`.
- [x] Run full quality gate: `ruff check .`, `manage.py check`, `manage.py compile_locales`, and `manage.py test`.

### Checkpoint 44: Granular Out-of-Sync Change Tracking Complete
- [x] Store Managers see exactly what was modified on published items across Detail Banner, Dashboard Cards, Push Alerts, and Audit Trail.
- [x] Edits across photos, title, description, price, and reservations/doubts accumulate deterministically without losing previous reasons.
- [x] 100% of automated tests pass, zero warnings in Ruff and Django checks, zero horizontal overflow on OPPO A74 mobile viewports.

---

# Phase 45: Trash Retention Policy & OCI Bucket Permanent Cleanup

### Task 159: Configuration & Domain Schema: Settings, ProductStatusLog Tombstone & Image File Delete Signal (`config/settings.py`, `.env.example`, `inventory/models.py`, `inventory/migrations/`)
- [x] Add `TRASH_RETENTION_DAYS = int(os.getenv("TRASH_RETENTION_DAYS", "30"))` in `config/settings.py` and document safe default in `.env.example`.
- [x] Update `ProductStatusLog`: set `product` ForeignKey to `on_delete=models.SET_NULL, null=True, blank=True`, and add `product_id_snapshot` and `product_title_snapshot`.
- [x] Attach `cleanup_product_image_file_on_delete` post-delete signal on `ProductImage` calling `default_storage.delete(instance.image.name)` to guarantee physical files are removed upon row deletion.
- [x] Generate and apply schema migration (`makemigrations inventory` & `migrate`).
- [x] Verification: `.venv\Scripts\python.exe manage.py check`

### Task 160: Trash Domain Service: Safe Storage Purge, Audit Tombstone & Expired Querying (`inventory/services/trash_service.py`)
- [x] Implement `purge_product_and_media(product, user=None) -> dict`: verifies `is_deleted=True`, deletes all physical files from `default_storage`, writes tombstone log in `ProductStatusLog`, and cascades product record deletion.
- [x] Implement `purge_expired_trash(days=None, dry_run=False, user=None) -> dict`: queries products where `deleted_at <= now - retention_days`, supports simulation in dry-run mode, and purges in execution mode.
- [x] Implement `empty_all_trash(user=None) -> dict`: purges all soft-deleted products.
- [x] Implement `get_trash_metrics() -> dict`: aggregates count of trash items, expired items, and attached photos.
- [x] Verification: `.venv\Scripts\python.exe manage.py test tests.test_trash_retention_and_cleanup`

### Task 161: Management Command for Scheduled Operations (`inventory/management/commands/purge_expired_trash.py`)
- [x] Implement `purge_expired_trash` command accepting `--days`, `--all`, `--dry-run`, and `--quiet`.
- [x] Output formatted statistics for operational execution and cron monitoring.
- [x] Verification: `.venv\Scripts\python.exe manage.py purge_expired_trash --dry-run`

### Task 162: View Endpoints & URL Routing (`inventory/views.py`, `inventory/urls.py`, `inventory/admin.py`)
- [x] Implement `product_permanent_delete_view(request, pk)`: `@login_required`, `@manager_required`, `@require_POST`, asserts `product.is_deleted`, calls `purge_product_and_media()`, and redirects with flash message.
- [x] Implement `dashboard_empty_trash_view(request)`: `@login_required`, `@manager_required`, `@require_POST`, supports `mode="expired"` or `mode="all"`, and redirects with flash message.
- [x] In `dashboard_view`, pass trash metrics to context when `status_filter == 'erased'`.
- [x] Update `inventory/urls.py` with routes for permanent delete and empty trash.
- [x] Update `inventory/admin.py` to display tombstoned status logs with snapshot titles when product is null.
- [x] Verification: `.venv\Scripts\python.exe manage.py test tests.test_trash_retention_and_cleanup`

### Task 163: User Interface & Mobile Viewports (`inventory/templates/inventory/product_detail.html`, `inventory/templates/inventory/dashboard.html`)
- [x] In `product_detail.html`: Inside `#erasedProductBanner`, add `#btnPermanentDelete` (red destructive styling) wired to `#actionConfirmModal` with explicit warning message.
- [x] In `dashboard.html`: In `?status=erased` tab, display responsive trash toolbar with storage metrics, "Empty Expired Trash", and "Empty All Trash" with modal confirmation.
- [x] Ensure full responsiveness down to `320px` width (OPPO A74 baseline) with zero horizontal overflow.
- [x] Verification: `.venv\Scripts\python.exe manage.py test tests.test_dashboard tests.test_dashboard_responsive`

### Task 164: Bilingual Translations, Automated Tests, Documentation & Quality Gate (`locale/`, `tests/`, `CHANGELOG.md`, `tasks/todo.md`)
- [x] Add Spanish translations in `locale/es/LC_MESSAGES/django.po` and compile `.mo` catalogs via `manage.py compile_locales`.
- [x] Author comprehensive automated test suite in `tests/test_trash_retention_and_cleanup.py` covering storage mocks, permissions, soft-delete precondition, dry-runs, tombstones, and Spanish localization.
- [x] Update `CHANGELOG.md` under `## [Unreleased]`.
- [x] Run full quality gate: `ruff check .`, `manage.py check`, `manage.py compile_locales`, and `manage.py test`.

### Checkpoint 45: Trash Retention Policy & OCI Bucket Permanent Cleanup Complete
- [x] Store Managers can permanently delete individual soft-deleted products from the detail workspace or empty trash in bulk from the dashboard.
- [x] All attached photos are deleted from OCI Object Storage bucket, freeing quota and preventing orphaned files.
- [x] Automated CLI command `purge_expired_trash` purges items older than 30 days.
- [x] Permanent audit tombstone survives in `ProductStatusLog`.
- [x] 100% of automated tests pass, zero linter warnings, zero horizontal overflow on OPPO A74 mobile viewports.

---

# Phase 46: Pallet Tracking & Sticky Intake Attribution

### Task 165: Domain Model Schema & Django Admin Registration (`inventory/models.py`, `inventory/migrations/`, `inventory/admin.py`)
- [x] Define `Pallet` model in `inventory/models.py` with `number`, `received_date`, `purchase_price`, `estimated_value`, `notes`, `created_by`, `created_at`, `updated_at`.
- [x] Add `pallet` `ForeignKey(Pallet, null=True, blank=True, on_delete=models.SET_NULL, related_name="products")` on `Product`.
- [x] Generate and apply schema migration (`makemigrations inventory` & `migrate`).
- [x] Register `PalletAdmin` in `manager_admin_site` with product count badge column, search, and filters.
- [x] Register `pallet` filter and column in `ProductAdmin`.
- [x] Verification: `.venv\Scripts\python.exe manage.py check` and `.venv\Scripts\python.exe manage.py migrate`.

### Task 166: Forms & Sticky Intake Session Logic (`inventory/forms.py`, `inventory/views.py`)
- [x] Implement `PalletForm` in `inventory/forms.py` with positive numeric validation and localized decimal handling.
- [x] Update `ProductIntakeForm` with `pallet` `ModelChoiceField`:
  - Queryset: `Pallet.objects.order_by("-number")`.
  - Empty label: `— {% trans "No Pallet (Individual Item)" %} —`.
  - Display label: `Pallet #<number> (<received_date>)` — zero financials exposed to non-managers.
- [x] Update `ProductUpdateForm` to include `pallet` field for manager staging updates.
- [x] Update `product_intake_view` to resolve default pallet from session (`last_intake_pallet_id`), falling back to latest pallet or none, and update session on submit.
- [x] Verification: `.venv\Scripts\python.exe manage.py check`.

### Task 167: Manager Pallet Management Views & Routing (`inventory/views.py`, `inventory/urls.py`, `inventory/permissions.py`)
- [x] Implement `pallets_view(request)`: `@login_required`, `@manager_required`. Lists pallets with product counts, auto-computes next pallet number `max(number) + 1` and today's date, processes new pallet creation.
- [x] Implement `pallet_edit_view(request, pk)`: `@login_required`, `@manager_required`. Edits existing pallet attributes.
- [x] Implement `pallet_delete_view(request, pk)`: `@login_required`, `@manager_required`, `@require_POST`. Non-destructively removes pallet (leaving products intact with `pallet=None`).
- [x] Wire URLs in `inventory/urls.py` (`pallets/`, `pallets/<pk>/edit/`, `pallets/<pk>/delete/`).
- [x] Add permission firewall ensuring sourcing assistants get 403 Forbidden on all `/pallets/` endpoints.
- [x] Verification: `.venv\Scripts\python.exe manage.py check`.

### Task 168: User Interface & Mobile Viewports (`inventory/templates/inventory/pallets.html`, `pallet_edit.html`, `intake.html`, `product_detail.html`, `base.html`)
- [x] Create `inventory/templates/inventory/pallets.html` with responsive design (OPPO A74 baseline `360×800` & `320×711`), creation form card, and pallet cards/table with item counts and financials.
- [x] Create `inventory/templates/inventory/pallet_edit.html` for editing pallet numbers, dates, and valuations.
- [x] Update `intake.html`: Add sticky Pallet selector dropdown above Field Notes with clean mobile styling.
- [x] Update `product_detail.html`: Display pallet badge in header and detail info, editable in manager staging form.
- [x] Update `base.html`: Add `📦 Pallets` in navbar for managers (`can_manage`).
- [x] Verify zero horizontal overflow on OPPO A74 mobile viewports (`320×711` and `360×800`).
- [x] Verification: Manual & responsive viewport tests.

### Task 169: Bilingual Translations, Comprehensive Automated Test Suite & Quality Gate (`locale/`, `tests/`, `CHANGELOG.md`, `tasks/todo.md`)
- [x] Add Spanish translations to `locale/es/LC_MESSAGES/django.po` and compile `.mo` catalogs via `manage.py compile_locales`.
- [x] Author comprehensive automated test suite in `tests/test_pallet_tracking.py` covering:
  - Model creation, unique number constraints, cascade safety (`SET_NULL`).
  - Pallet auto-increment numbering.
  - Manager vs Assistant permissions (assistant 403 on `/pallets/`, assistant cannot see financials).
  - Sticky intake session persistence (repeats previous pallet, remembers "No Pallet").
  - Staging product detail pallet assignment and update.
  - Spanish localization of all user-facing strings.
  - Mobile viewport rendering.
- [x] Update `CHANGELOG.md` under `## [Unreleased]`.
- [x] Check off all items in `tasks/todo.md`.
- [x] Run full quality gate: `ruff check .`, `manage.py check`, `manage.py compile_locales`, and `manage.py test`.

### Checkpoint 46: Pallet Tracking & Sticky Intake Attribution Complete
- [x] Store Managers can create, edit, and track liquidation pallets with received dates, purchase prices, and estimated values on `/pallets/`.
- [x] Warehouse staff can rapidly catalog intake items on `/intake/` linked to a pallet without re-typing the number for every item.
- [x] Sourcing assistants cannot access financial costs or pallet management screens.
- [x] Deleting a pallet non-destructively preserves all products with `pallet = None`.
- [x] 100% of automated tests pass, zero linter warnings, zero horizontal overflow on OPPO A74 mobile viewports.


---

# Phase 47: Dashboard Pallet Filter & Visual Card Attribution

### Task 170: Backend Query & Filter Handling in `dashboard_view` (`inventory/views.py`)
- [x] Parse `pallet_filter = request.GET.get("pallet", "").strip()` in `dashboard_view`.
- [x] Filter `products` QuerySet:
  - If `pallet_filter == "none"`: `products = products.filter(pallet__isnull=True)`
  - If `pallet_filter.isdigit()`: `products = products.filter(pallet_id=int(pallet_filter))`
- [x] Scope `counts_qs` aggregation by `pallet_filter` (`none` vs numeric id) so status pills (`Ready`, `Published`, `Draft`, etc.) reflect counts for the filtered pallet.
- [x] Query `available_pallets` annotated with non-deleted product count and `unassigned_products_count`.
- [x] Pass `pallet_filter`, `available_pallets`, and `unassigned_products_count` in template context.
- [x] Verification: `.venv\Scripts\python.exe manage.py check`.

### Task 171: Dashboard Secondary Filter Bar UI & Product Card Pallet Badge (`inventory/templates/inventory/dashboard.html`)
- [x] In Secondary Filter Bar:
  - Add `palletFilterForm` beside `platformFilterForm` with `select[name="pallet"]` and `onchange="this.form.submit()"`.
  - Provide options: "All Pallets", "— Standalone / No Pallet — (count)", and "Pallet #X (Date) (count)".
  - Forward active `status`, `q`, `platform`, `channel` via hidden inputs.
  - Forward `pallet` via hidden inputs in `platformFilterForm` and search form.
  - Update "Clear All Filters" button condition to check `pallet_filter`.
  - Update status tab links to preserve active `&pallet={{ pallet_filter }}`.
- [x] In Product Card:
  - Render `📦 Pallet #{{ product.pallet.number }}` badge in the photo overlay badge container when `product.pallet` exists.
  - Omit badge when `product.pallet` is null.
- [x] Ensure fluid flex wrapping on low-DPI Android viewports (`360×800` & `320×711`).
- [x] Verification: `.venv\Scripts\python.exe manage.py check`.

### Task 172: Bilingual Translations, Comprehensive Test Suite & Responsive Verification (`locale/`, `tests/test_pallet_tracking.py`, `tests/test_oppo_a74_responsive.py`)
- [x] Add Spanish translations in `locale/es/LC_MESSAGES/django.po` and compile `.mo` catalogs via `manage.py compile_locales`.
- [x] Author comprehensive automated unit/integration tests in `tests/test_pallet_tracking.py`:
  - Pallet filtering (`all`, specific pallet ID, `none`).
  - Composability with status tabs, search query, and platform filters.
  - Tab count scoping with active pallet filter.
  - Badge rendering on dashboard cards.
  - Strict financial confidentiality: verify purchase price and estimated value are never rendered in dropdown or card badges.
- [x] Extend `tests/test_oppo_a74_responsive.py` to verify dashboard with pallet filter on `360×800` and `320×711` viewports with zero horizontal overflow.
- [x] Verification: `.venv\Scripts\python.exe manage.py test tests.test_pallet_tracking`.

### Task 173: Documentation, Changelog & Full Quality Gate (`CHANGELOG.md`, `tasks/todo.md`)
- [x] Document Phase 47 changes in `CHANGELOG.md` under `## [Unreleased]`.
- [x] Check off all tasks in `tasks/todo.md`.
- [x] Execute complete quality gate: `ruff check .`, `python manage.py check`, `python manage.py compile_locales`, and `python manage.py test`.

### Checkpoint 47: Dashboard Pallet Filter & Visual Card Attribution Complete
- [x] Store Managers can filter the staging dashboard by specific liquidation pallets or unassigned items via a clean dropdown.
- [x] Status tab counters dynamically scope to the selected pallet.
- [x] Product cards in the grid display a tactile `📦 Pallet #X` origin badge.
- [x] Zero financial data leaked to sourcing assistants.
- [x] 100% of automated tests pass, zero linter warnings, zero horizontal overflow on OPPO A74 mobile viewports.

---

# Phase 48: ClauseGuard — Cost-Optimized Multi-Platform Policy Compliance

### Task 174: Domain Layer & Admin: PolicyClause, MarketplaceSite Sync Fields & Product Advisory Fields (`inventory/models.py`, `inventory/migrations/`, `inventory/admin.py`)
- [x] Add `PolicySeverity`, `ComplianceVerdict`, and `ComplianceStage` (`TextChoices`) to `inventory/models.py`.
- [x] Extend `MarketplaceSite` with `policy_url`, `policy_raw_text`, `policy_content_hash`, and `policy_last_synced_at`.
- [x] Define `PolicyClause` model (`code`, `site`, `category`, `severity`, `title_es`, `title_en`, `description_es`, `description_en`, `hard_block_keywords`, `embedding_vector`, `is_active`, `updated_at`) with `localized_title` and `localized_description` helpers.
- [x] Extend `Product` with advisory compliance fields (`compliance_status`, `compliance_risk_score`, `compliance_stage`, `compliance_report`, `compliance_checked_at`) and automatic Stage 1 evaluation hook in `Product.save()`.
- [x] Generate and apply migrations (`makemigrations inventory` & `migrate`).
- [x] Register `PolicyClauseAdmin` and update `MarketplaceSiteAdmin` and `ProductAdmin` in `inventory/admin.py`.
- [x] Verification: `.venv\Scripts\python.exe manage.py check` and `.venv\Scripts\python.exe manage.py migrate`.

### Task 175: ClauseGuard Two-Stage Service Engine & Policy Sync CLI (`inventory/services/compliance_service.py`, `inventory/management/commands/sync_marketplace_policies.py`)
- [x] Implement `ensure_default_policy_clauses()` seeding 12 bilingual (`es`/`en`) global and platform-specific rules (Wallapop, Vinted, eBay, Milanuncios, Rápido Pack Storefront) with `hard_block_keywords` and cached vectors.
- [x] Implement `compute_embedding_vector()`, `cosine_similarity()`, and `evaluate_stage1_local()` (local `<5ms` lexical + semantic clause matching, top-3 clause selection, per-platform compatibility matrix, and token-savings telemetry).
- [x] Implement `sync_site_policy()` supporting hybrid HTTP URL fetch + `policy_raw_text` fallback, SHA-256 content hash deduplication, and AI clause extraction.
- [x] Implement `sync_marketplace_policies` management command (`--site`, `--force`, `--dry-run`).
- [x] Verification: `.venv\Scripts\python.exe manage.py sync_marketplace_policies --dry-run`.

### Task 176: Stage 2 Piggybacked AI Integration & On-Demand Verify Endpoint (`inventory/services/ai_service.py`, `inventory/views.py`, `inventory/urls.py`)
- [x] Extend `IntakePreflightSchema` and `identify_intake_product()` in `ai_service.py` to detect visual and note compliance risks during the 3-photo intake pre-flight scan (0 extra API calls) and merge with Stage 1 results.
- [x] Extend `ProductListingSchema` and `generate_product_listing()` in `ai_service.py` to inject the top 3 Stage 1 candidate clauses (~150 tokens), auto-sanitize generated copy against prohibited claims, and return structured Stage 2 compliance telemetry.
- [x] Implement `verify_product_compliance_ai()` and `product_verify_compliance_view` (`POST /products/<pk>/verify-compliance/`) for manager on-demand re-verification without overwriting custom listing text.
- [x] Update `dashboard_view` in `inventory/views.py` to support `?compliance=flagged` filtering and compute `flagged_compliance_count`.
- [x] Verification: `.venv\Scripts\python.exe manage.py check`.

### Task 177: User Interface & OPPO A74 Mobile Ergonomics (`intake.html`, `dashboard.html`, `product_detail.html`)
- [x] In `intake.html`: Render `#intakeComplianceAlert` inside `#aiIdentifyBanner` displaying risk badge and detected visual/note policy warnings.
- [x] In `dashboard.html`: Add `?compliance=flagged` filter pill in the Secondary Filter Bar and compact advisory badges on flagged product cards.
- [x] In `product_detail.html`: Build `#clauseGuardCard` featuring verdict badge, `0–100` risk score, Stage 1 vs Stage 2 resolution indicator, Token Savings telemetry (`Used` vs `Naive Full-T&C`), Per-Platform Compatibility Matrix, violated clause citations, sanitization notes, and the manager `🛡️ Verify Compliance` button.
- [x] Ensure zero horizontal overflow across `320×711` and `360×800` OPPO A74 mobile viewports.
- [x] Verification: `.venv\Scripts\python.exe manage.py check`.

### Task 178: Bilingual Translations, Comprehensive Automated Test Suite & Quality Gate (`locale/`, `tests/test_clauseguard_compliance.py`, `CHANGELOG.md`, `tasks/todo.md`)
- [x] Add Spanish and English translations to `locale/es/LC_MESSAGES/django.po` and `locale/en/LC_MESSAGES/django.po`, and compile `.mo` catalogs via `manage.py compile_locales`.
- [x] Author `tests/test_clauseguard_compliance.py` covering Stage 1 lexical & vector matching, top-3 clause retrieval, token savings math, per-platform compatibility matrix, piggybacked intake & listing AI calls, auto-sanitizing copy, manual edit re-evaluation, hybrid URL/text policy sync, permissions, and OPPO A74 responsive layout.
- [x] Update `CHANGELOG.md` under `## [Unreleased]` and check off completed items in `tasks/todo.md`.
- [x] Run full quality gate: `ruff check .`, `manage.py check`, `manage.py compile_locales`, and `manage.py test`.

### Checkpoint 48: ClauseGuard Policy Compliance Complete
- [x] Products are automatically evaluated against global and platform-specific Terms & Conditions at intake, staging AI generation, and manual edits with ~95%+ token savings.
- [x] Sourcing assistants receive early visual/note warnings on `/intake/` without blocking uploads.
- [x] Store managers see per-platform compatibility (`Rápido Pack`, `Wallapop`, `Vinted`, `eBay`, `Milanuncios`), violated clause citations, auto-sanitized copy notes, and token telemetry on `/products/<pk>/`, plus `?compliance=flagged` filtering on `/dashboard/`.
- [x] 100% of automated tests pass, zero linter warnings, zero horizontal overflow on OPPO A74 mobile viewports.

---

# Phase 49: ClauseGuard Stage 1 Local Compliance Optimization & Precision Overhaul

### Task 179: PolicyClause Schema Upgrade (`weak_keywords`, `exception_phrases`), Migration `0027` & Expanded Seed Vocabulary (`inventory/models.py`, `inventory/migrations/`, `inventory/services/policy_clauses_seed.py`, `inventory/admin.py`)
**Description:** Extend `PolicyClause` with `weak_keywords` (`JSONField`) and `exception_phrases` (`JSONField`) so Stage 1 distinguishes unambiguous hard-block phrases from context-dependent single words and benign compound exceptions. Generate schema + data backfill migration `0027`, expose the new fields in `PolicyClauseAdmin`, and upgrade `DEFAULT_POLICY_CLAUSES_SEED` across all 12 global/platform clauses with missing real-world Spanish/English terms (`copia exacta`, `calidad aaa`, `cuchillo mariposa`, `balisong`, `pila abombada`, `huele a quemado`, `tester usado`, `sin precinto`, etc.), separated `weak_keywords`, and curated `exception_phrases`.
**Acceptance criteria:**
- [x] `PolicyClause` defines `weak_keywords` (`JSONField(default=list, blank=True)`) and `exception_phrases` (`JSONField(default=list, blank=True)`).
- [x] Migration `0027` applies cleanly and updates the 12 default `PolicyClause` rows with expanded `hard_block_keywords`, `weak_keywords`, and `exception_phrases`.
- [x] `ensure_default_policy_clauses()` populates and syncs `hard_block_keywords`, `weak_keywords`, and `exception_phrases` idempotently.
- [x] `PolicyClauseAdmin` displays and allows editing `hard_block_keywords`, `weak_keywords`, and `exception_phrases`.
**Verification:**
- [x] Migration check succeeds: `.venv\Scripts\python.exe manage.py makemigrations --check` and `.venv\Scripts\python.exe manage.py migrate`
- [x] System check passes: `.venv\Scripts\python.exe manage.py check`
**Dependencies:** Checkpoint 48
**Files likely touched:**
- `inventory/models.py`
- `inventory/migrations/0027_policyclause_weak_keywords_and_exception_phrases.py`
- `inventory/services/policy_clauses_seed.py`
- `inventory/admin.py`
**Estimated scope:** Medium (4 files)

---

### Task 180: Stemmed, Negation-Aware, Precompiled Stage 1 Matcher, Category Signal & `Product.save()` Hook (`inventory/services/compliance_service.py`, `inventory/models.py`)
**Description:** Overhaul `evaluate_stage1_local` in `inventory/services/compliance_service.py`:
1. Implement deterministic Spanish/English plural token stemmer (`stem_token`, `stem_phrase`) with an invariant-stem allowlist (`gas`, `gris`, `tenis`, `plus`, `gafas`, `alicates`, etc.).
2. Implement `exception_phrases` span masking and a 3-token pre-hit negation window (`no`, `ni`, `sin`, `no es`, `no son`, `nunca`, `libre de`, `not`, `without`, `free`, `non`) bounded by clause punctuation.
3. Score `hard_block_keywords` (strong) vs `weak_keywords` (weak): a single weak keyword hit caps at `MANUAL_REVIEW` (never `REJECTED` 92/100) while promoting the clause into Stage 2 top-3; strong `CRITICAL` hits or 2+ hits trigger `REJECTED`.
4. Wire `CATEGORY_CLAUSE_MAP` (`electrodomesticos`, `construccion-y-reformas`, `motor-y-accesorios` → `VT-202` Vinted restriction + top-3 domain boosts) and track `_initial_category_id` in `Product.__init__()` / `Product.save()` so category assignment re-evaluates Stage 1 while preserving `STAGE_2_TARGETED` clearance when `stage2_cleared_text_hash` is unchanged and no category violation exists.
5. Replace per-keyword regex compilation and the noisy 96-dim MD5 character-trigram ranking with a module-cached precompiled matcher (`_COMPILED_CLAUSE_CACHE`, invalidated on `PolicyClause` `post_save`/`post_delete` and `(count, max(updated_at))`) and stopword-filtered stemmed token overlap.
**Acceptance criteria:**
- [x] Plural forms (`réplicas`, `medicamentos`, `baterías hinchadas`, `perfumes abiertos`, `vapers`, `cachorros`, `taladros`) match singular clause keywords automatically.
- [x] Benign compound phrases (`Pistola de silicona`, `Pistola de masaje`, `Pistola de agua Nerf`, `Pistola de pintura`, `Disfraz de pirata`, `Barco pirata LEGO`, `Falso techo`, `Color tabaco`, `Vaso de whisky`, `Nevera para insulina`, `Cama para mascota`, `Llanta de bicicleta`, `Funda para DNI`, `Pastillero`) and negated phrases (`no es réplica ni falso`, `líquido sin nicotina`) evaluate to `APPROVED` (0 false positives).
- [x] Assigning `category` (`electrodomesticos`, `construccion-y-reformas`, `motor-y-accesorios`) to a product flags `VT-202` on Vinted (`MANUAL_REVIEW`) and updates compliance on `Product.save()`.
- [x] Stage 1 evaluation with 300 active clauses (3,600 keywords) completes in `< 5 ms` per product via the precompiled cache.
**Verification:**
- [x] Focused tests pass: `.venv\Scripts\python.exe manage.py test tests.test_clauseguard_compliance`
- [x] Linter passes: `.venv\Scripts\ruff.exe check .`
**Dependencies:** Task 179
**Files likely touched:**
- `inventory/services/compliance_service.py`
- `inventory/models.py`
**Estimated scope:** Medium (2 files)

---

### Checkpoint: After Tasks 179–180 (Core Stage 1 Engine & Schema Foundation)
- [x] Migration `0027` applied cleanly and default clauses updated.
- [x] Stage 1 benchmark probe (`scratch/stage1_probe.py`) achieves `0/15` false negatives and `0/17` false positives.
- [x] Existing `tests.test_clauseguard_compliance` suite passes with 0 regressions.

---

### Task 181: Policy Sync Keyword Guardrails & `audit_policy_keywords` Management Command (`inventory/services/policy_sync_service.py`, `inventory/management/commands/audit_policy_keywords.py`)
**Description:** Harden `sync_site_policy()` in `inventory/services/policy_sync_service.py` by extending `ExtractedClauseSchema` with `weak_keywords` and `exception_phrases`, and adding `sanitize_extracted_keywords()` to reject generic catalog stopwords (`ropa`, `usado`, `nuevo`, `caja`, `original`, `marca`, `envio`, `lote`, etc.) and overly short single-word triggers (`len < 4` unless in an explicit acronym allowlist like `dni`, `cbd`, `thc`, `tnt`). Create `inventory/management/commands/audit_policy_keywords.py` (`python manage.py audit_policy_keywords --threshold 0.05`) to test active `PolicyClause` keywords against catalog products and report noisy keywords/clauses exceeding the match threshold.
**Acceptance criteria:**
- [x] `ExtractedClauseSchema` and `sync_site_policy()` support and persist sanitized `hard_block_keywords`, `weak_keywords`, and `exception_phrases`.
- [x] `sanitize_extracted_keywords()` strips generic stopwords and `< 4` char single tokens while preserving valid acronyms (`dni`, `cbd`, `thc`, `tnt`) and multi-word phrases.
- [x] `python manage.py audit_policy_keywords` runs cleanly, reports per-clause/keyword match rates across non-deleted products, and flags noisy triggers above `--threshold`.
**Verification:**
- [x] CLI command runs: `.venv\Scripts\python.exe manage.py audit_policy_keywords`
- [x] Focused tests pass: `.venv\Scripts\python.exe manage.py test tests.test_clauseguard_compliance`
**Dependencies:** Task 180
**Files likely touched:**
- `inventory/services/policy_sync_service.py`
- `inventory/management/commands/audit_policy_keywords.py`
**Estimated scope:** Small to Medium (2 files)

---

### Task 182: Table-Driven Accuracy & Latency Regression Suite, Bilingual Translations & Changelog (`tests/test_clauseguard_compliance.py`, `locale/`, `CHANGELOG.md`, `SPEC.md`)
**Description:** Expand `tests/test_clauseguard_compliance.py` with a table-driven regression suite covering the 15 `SHOULD_FLAG` prohibited items and 17 `SHOULD_PASS` benign second-hand items, category-change re-evaluation tests, `STAGE_2_TARGETED` clearance preservation tests, sync keyword sanitization tests, `audit_policy_keywords` command tests, and a 300-clause (`3,600` keyword) `< 5 ms` performance benchmark test. Update `locale/es/` and `locale/en/` translations (`compile_locales`), `SPEC.md`, and `CHANGELOG.md`.
**Acceptance criteria:**
- [x] Table-driven test suite asserts `0/15` false negatives on `SHOULD_FLAG` and `0/17` false positives on `SHOULD_PASS`.
- [x] Unit tests verify category-triggered `VT-202` matching, `Product.save()` category change hook, `sanitize_extracted_keywords()`, `audit_policy_keywords` CLI output, and `< 5 ms` cached matcher latency at 300 clauses.
- [x] Bilingual catalogs compile cleanly (`python manage.py compile_locales`).
- [x] Full test suite (`python manage.py test`), Django system check (`python manage.py check`), and Ruff (`ruff check .`) pass with 0 errors.
**Verification:**
- [x] Focused tests pass: `.venv\Scripts\python.exe manage.py test tests.test_clauseguard_compliance`
- [x] Full test suite passes: `.venv\Scripts\python.exe manage.py test`
- [x] Linter & checks pass: `.venv\Scripts\ruff.exe check .` and `.venv\Scripts\python.exe manage.py check`
**Dependencies:** Task 180, Task 181
**Files likely touched:**
- `tests/test_clauseguard_compliance.py`
- `locale/es/LC_MESSAGES/django.po`
- `locale/en/LC_MESSAGES/django.po`
- `SPEC.md`
- `CHANGELOG.md`
**Estimated scope:** Medium (5 files)

---

### Checkpoint 49: ClauseGuard Stage 1 Local Compliance Optimization Complete
- [x] Stage 1 local check achieves 100% recall (`15/15`) on the plural/synonym prohibited corpus and 100% precision (`17/17` passed, `0` false positives) on the benign second-hand corpus.
- [x] Category-restricted items (`electrodomesticos`, `construccion-y-reformas`, `motor-y-accesorios`) automatically flag `VT-202` for Vinted even without keyword hits.
- [x] Stage 1 evaluation latency remains `< 5 ms` even with 300 synced clauses (`3,600` keywords).
- [x] Policy sync filters out noisy generic keywords, and `python manage.py audit_policy_keywords` audits catalog match rates.
- [x] 100% of automated tests, `manage.py check`, `compile_locales`, and `ruff check .` pass with zero warnings.

---

## Phase 50: Product Detail Tabbed Workspace Redesign & Audit Log Deprioritization

### Task 183: Tabbed Workspace Architecture, Progressive Photo Upload & Deprioritized Audit Footer (`inventory/templates/inventory/product_detail.html`)
**Description:** Redesign `inventory/templates/inventory/product_detail.html` following `/frontend-ui-engineering`, `/design-taste-frontend`, and `modern-web-guidance` (`tabs`, `content-first-noise-reduction`, `search-hidden-content`):
1. Organize the right-hand workspace into a 4-tab accessible category switcher (`#detailWorkspaceTablist`, `role="tablist"`) with `aria-selected` bottom border indicator, keyboard `ArrowLeft`/`ArrowRight`/`Home`/`End` navigation, URL hash deep-linking (`#tab-listing`, `#tab-channels`, `#tab-notes`, `#tab-compliance`, `#clarifications-section`), and `hidden="until-found"` + `beforematch` auto-tab activation.
2. Add high-agency UX improvements:
   - Compact dark-slate AI Copywriting command bar (`bg-slate-900`) replacing the oversized gradient banner.
   - **Listing Readiness Checklist Strip (`#listingReadinessChecklist`)** showing at-a-glance status for `Photos`, `Title & Copy`, `Sale Price`, and `Policy Check`.
   - **1-Tap "Copy Full Listing Pack" (`#btnCopyFullListingPack`)** button copying formatted `Title + Price + Description`.
   - **Live Character & Line Counters (`#titleCharCounter`, `#descCharCounter`)** in `font-mono tabular-nums`.
   - **Unsaved Changes Indicator (`#unsavedChangesBadge`)** & **`Ctrl+S` / `Cmd+S` Keyboard Save**.
   - Unlock `Public Storefront & Taxonomy` (`Rápido Pack`) and `Preserved Intake Notes` on mobile viewports inside their dedicated tabs (`Channels & Storefront` and `Notes & Doubts`).
3. Wrap `#detailPhotoUploadContainer` inside a progressive-disclosure `<details id="detailAddPhotosDisclosure">` drawer when photos already exist (auto-opening on file selection or dragover).
4. Relocate `#status-history-section` out of the main grid to the bottom of the page as a quiet, collapsed-by-default native `<details id="status-history-disclosure">` footer drawer with a compact single-line-per-event timeline.
**Acceptance criteria:**
- [x] `#detailWorkspaceTablist` renders 4 category tabs (`#tabBtnWorkspaceListing`, `#tabBtnWorkspaceChannels`, `#tabBtnWorkspaceNotes`, `#tabBtnWorkspaceCompliance`) with live badges and keyboard navigation.
- [x] Tab panels (`#workspacePanelListing`, `#workspacePanelChannels`, `#workspacePanelNotes`, `#workspacePanelCompliance`) use `hidden="until-found"` on inactive panels and auto-switch on `beforematch` or URL hash.
- [x] `#status-history-section` / `#status-history-disclosure` is collapsed by default at the bottom of the page.
- [x] `#btnCopyFullListingPack`, `#titleCharCounter`, `#descCharCounter`, `#listingReadinessChecklist`, and `#unsavedChangesBadge` function cleanly.
- [x] Zero horizontal overflow on OPPO A74 (`360×800` and `320×711`) and mobile (`390×844`) viewports.

---

### Task 184: Bilingual Translations, Unit/Browser Test Suite & Visual Verification (`locale/`, `tests/`, `CHANGELOG.md`)
**Description:** Add Spanish translations in `locale/es/LC_MESSAGES/django.po` for all new workspace tab labels, readiness checklist pills, copy full pack button, character counters, and collapsed audit trail summary. Compile binary `.mo` catalogs (`python manage.py compile_locales`). Create `tests/test_product_detail_tabs.py` and update existing Playwright/view tests (`tests/test_product_detail_mobile_ux.py`, `tests/test_oppo_a74_responsive.py`, `tests/test_browser_phase39_workflow.py`, `tests/test_browser_lifecycle.py`, `tests/test_browser_daily_workflow.py`) to verify tab switching, keyboard navigation, audit log deprioritization, and mobile responsiveness. Update `CHANGELOG.md`.
**Acceptance criteria:**
- [x] `python manage.py compile_locales` compiles cleanly with 0 untranslated or fuzzy strings.
- [x] `tests/test_product_detail_tabs.py` and all existing unit + Playwright browser tests pass (`python manage.py test`).
- [x] `python manage.py check` and `ruff check .` pass with 0 errors.

---

### Checkpoint 50: Product Detail Tabbed Workspace Redesign Complete
- [x] 4-tab accessible category switcher (`Listing & Pricing`, `Channels & Storefront`, `Notes & Doubts`, `Policy & Compliance`) live on `/products/<pk>/`.
- [x] Product state change history (`#status-history-disclosure`) moved to bottom of page and collapsed by default.
- [x] Staging Readiness Checklist, 1-Tap Copy Full Ad Pack, live character/line counters, unsaved changes indicator, and `Ctrl+S` save shortcut active.
- [x] 100% of unit and Playwright browser tests, `manage.py check`, `compile_locales`, and `ruff check .` pass with 0 errors.

---

## Phase 51: Product Origins & Providers Co-Living with Pallets

### Task 185: Domain Models, Golden Sync Invariant, Seed Migration & Admin (`inventory/models.py`, `inventory/migrations/`, `inventory/admin.py`)
**Description:** Add `ProviderType` and `Provider` model (`name`, `slug`, `provider_type`, `contact_info`, `notes`, `is_active`, `created_by`, timestamps), add `Pallet.provider` FK with cascade sync to its products on save, and add `Product.provider` FK + Manager-only `Product.acquisition_cost` with automatic `Pallet.provider → Product.provider` inheritance in `Product.save()`. Create schema migration and seed migration for `"Compra en Tienda / Particular"` (`WALK_IN`). Register `ProviderAdmin` and update `PalletAdmin` & `ProductAdmin` in `manager_admin_site`.
**Acceptance criteria:**
- [x] `Provider`, `Pallet.provider`, `Product.provider`, and `Product.acquisition_cost` migrate cleanly and seed `"Compra en Tienda / Particular"`.
- [x] Linking a `Product` to a `Pallet` automatically syncs `product.provider = pallet.provider`; changing `Pallet.provider` cascades to all linked products.
- [x] Deleting a `Provider` or `Pallet` uses `SET_NULL` without deleting products.
- [x] `ProviderAdmin`, `PalletAdmin`, and `ProductAdmin` expose origin fields exclusively to managers.
**Verification:**
- [x] `.venv\Scripts\python.exe manage.py makemigrations --check --dry-run`
- [x] `.venv\Scripts\python.exe manage.py check`

---

### Task 186: Forms, Intake Sticky Unified Origin Picker & Product Detail Staging (`inventory/forms.py`, `inventory/views.py`, `intake.html`, `product_detail.html`, `storefront/views.py`)
**Description:** Create `ProviderForm` and `OriginChoiceField` (`pallet:<id>`, `provider:<id>`, `""`), update `PalletForm` with optional `provider`, update `ProductIntakeForm` & `product_intake_view` to render the single sticky `#id_origin` `<optgroup>` dropdown (with `last_intake_origin` session persistence and backward-compatible `pallet` handling), and update `ProductUpdateForm` & `product_detail.html` to allow Managers to edit `pallet`, `provider`, and `acquisition_cost` (hidden from Assistants) and display `#product-provider-badge`. Harden `storefront/views.py` firewall against `provider_id`, `pallet_id`, and `acquisition_cost`.
**Acceptance criteria:**
- [x] `/intake/` renders a single sticky `#id_origin` dropdown with `<optgroup>` for Pallets and Direct Origins, never leaking costs.
- [x] Session remembers `pallet:<id>`, `provider:<id>`, or `none` across consecutive intake submissions.
- [x] `/products/<pk>/` lets Managers set `pallet`, `provider`, and `acquisition_cost`, while Assistants cannot see or edit `acquisition_cost`.
- [x] Storefront never exposes `provider`, `pallet`, or `acquisition_cost`.

---

### Task 187: Unified Pallets & Providers ROI Hub + Dashboard Filtering & Card Badges (`inventory/views.py`, `inventory/urls.py`, `inventory/services/search_service.py`, `pallets.html`, `pallet_edit.html`, `provider_edit.html`, `dashboard.html`)
**Description:** Upgrade `/pallets/` into a two-tab Manager hub (`?tab=pallets` and `?tab=providers`) with Provider creation, editing (`/pallets/providers/<pk>/edit/`), non-destructive deletion (`/pallets/providers/<pk>/delete/`), Pallet-to-Provider linking, and single-query/no-N+1 ROI calculations (Total Cost without double-counting, Realized Revenue, Net Margin, Active Stock Value, Pallet & Product counts). Add `?provider=<id>` / `?provider=none` filtering and `.product-card-provider-badge` pills to `/dashboard/` and `provider__name__icontains` to `build_search_query()`.
**Acceptance criteria:**
- [x] Managers can create, edit, and delete Providers and assign Providers to Pallets on `/pallets/` & `/pallets/<pk>/edit/`.
- [x] Provider ROI cards accurately sum Pallet `purchase_price` + standalone (`pallet__isnull=True`) `acquisition_cost` with zero double-counting.
- [x] `/dashboard/?provider=<id>` and `?provider=none` compose cleanly with status, pallet, platform, channel, compliance, and search filters.
- [x] Assistants receive `403` on all `/pallets/` and `/pallets/providers/...` endpoints and never see financial costs.

---

### Task 188: Bilingual Translations, Comprehensive Automated & OPPO A74 Responsive Tests, Changelog (`locale/`, `tests/`, `CHANGELOG.md`, `config/settings.py`)
**Description:** Add Spanish and English translations to `locale/es/LC_MESSAGES/django.po` and `locale/en/LC_MESSAGES/django.po`, compile with `manage.py compile_locales`, author comprehensive unit/integration/permission/ROI/privacy/localization tests in `tests/test_product_origins_providers.py`, update `tests/test_browser_daily_workflow.py` and `tests/test_oppo_a74_responsive.py` (`360×800` & `320×711` verification across `/pallets/?tab=providers`, `/intake/`, `/dashboard/`), and update `CHANGELOG.md`.
**Acceptance criteria:**
- [x] `python manage.py compile_locales` succeeds with zero untranslated strings.
- [x] `python manage.py test` passes 100% across all test suites including Playwright responsive checks.
- [x] `ruff check .` and `manage.py check` pass with 0 errors.

---

### Checkpoint 51: Product Origins & Providers Complete
- [x] `Provider → Pallet → Product` and direct `Provider → Product` hierarchies live with automatic sync and zero double-counting ROI.
- [x] Single sticky Origin dropdown active on `/intake/` with OPPO A74 (`360×800` & `320×711`) zero-overflow verification.
- [x] All automated tests, `manage.py check`, `compile_locales`, and `ruff check .` pass cleanly.

---

## Phase 52: Unified Forgiving & Multi-Field Product Search

### Task 189: Scoped SQLite Unicode Case/Accent Folding & Multi-Token Scoped Search Engine (`inventory/apps.py`, `inventory/services/search_service.py`)
**Description:** Implement `fold_search_text(text)` (with ASCII fast path), `sqlite_unaccent_like(pattern, value, escape=None)`, and the custom `UnaccentIContains` (`__unaccent_icontains`) lookup registered on `CharField` and `TextField` in `inventory/services/search_service.py`, registering 2-arg and 3-arg `unaccent_like` functions on SQLite connections in `inventory/apps.py` without altering global `__iexact` / `__icontains` semantics. Upgrade `build_search_query(query_str, scope="internal")` to support multi-word `AND` tokenization (preserving quoted phrases verbatim while normalizing unquoted compact and spaced shorthands `#42` / `# 42` / `Ref: 42` / `Ref. #0042`, `pale:5` / `Pallet 5` / `Palé 5`, `<20 €`, `> 50`, `15..50 €`, `15 - 50 €`), comprehensive internal field matching (`ai_title`, `raw_note`, `ai_description`, `category__name`, `category__name_en`, `provider__name`, `pallet__number`/`name`/`notes`, `sold_channel_notes`, `sold_marketplace__name`, `Exists(ProductClarification)`, `Exists(ProductListingLink(is_active=True))`, `pk`, and dates), and strict `scope="public"` field isolation (`ai_title`, `ai_description`, `category__name`, `category__name_en`, `pk`).
**Acceptance criteria:**
- [x] `__unaccent_icontains` matches accented and unaccented text (`camara` ↔ `cámara`) and Unicode case (`CÁMARA` ↔ `cámara`, `NIÑO` ↔ `niño`), while standard ORM `__iexact` / `__icontains` lookups stay strict outside search.
- [x] Multi-word queries (`"taladro bosch"`) match across fields in any word order via `AND` across tokens, while quoted phrases (`"taladro percutor"`) require contiguous substrings.
- [x] `scope="internal"` searches all staging, origin, clarification, active marketplace link, sale note, ID, and date fields without duplicating rows (`Exists` subqueries for 1-to-N relations).
- [x] `scope="public"` searches only public fields and never leaks internal notes, providers, pallets, or clarifications.
- [x] Smart shorthands (both compact and spaced, with optional `€`) filter accurately.
**Verification:**
- [x] `.venv\Scripts\python.exe manage.py test tests.test_pagination_search`

---

### Task 190: Search-Scoped Dashboard Tab Counters, Cross-Tab Recovery UI & Storefront Integration (`inventory/views.py`, `storefront/views.py`, `inventory/templates/inventory/dashboard.html`)
**Description:** Update `dashboard_view` in `inventory/views.py` to apply `build_search_query(search_query, scope="internal")` to both `products` (`.distinct()`) and `counts_qs` so all dashboard status tab counters dynamically reflect the active search query. Compute `search_other_tabs` when the active status tab has 0 matches for `search_query` while other tabs contain matches, and render clickable cross-tab recovery pills in the `dashboard.html` empty state. Update `catalog_view` in `storefront/views.py` to use `build_search_query(search_query, scope="public")`.
**Acceptance criteria:**
- [x] Searching on `/dashboard/?q=...` dynamically updates `total_count`, `ready_count`, `published_count`, `price_pending_count`, `awaiting_info_count`, `sold_count`, `blocked_count`, `erased_count`, and `flagged_compliance_count`.
- [x] When a search inside a specific tab (e.g., `?status=ready&q=...`) yields 0 results on that tab but matches exist in other tabs (e.g., `Sold` or `Trash`), `dashboard.html` renders clickable cross-tab recovery links.
- [x] `/tienda/?q=...` uses `build_search_query(search_query, scope="public")` for multi-word, case/accent-insensitive search.
**Verification:**
- [x] `.venv\Scripts\python.exe manage.py test tests.test_dashboard tests.test_storefront`

---

### Task 191: Bilingual Localization, Comprehensive Search Test Suite & Changelog (`locale/`, `tests/test_product_search.py`, `CHANGELOG.md`)
**Description:** Add Spanish and English translations for the cross-tab search recovery UI in `locale/es/LC_MESSAGES/django.po` and `locale/en/LC_MESSAGES/django.po` and compile via `python manage.py compile_locales`. Create `tests/test_product_search.py` covering Spanish accents and uppercase/lowercase Unicode folding, multi-word out-of-order search, internal field coverage (ID/Ref, Category, Pallet, Provider, Clarifications, Listing Links, Sale Notes, 4-digit ID vs. year), smart shorthands (`#ID`, `pale:N`, price ranges), search-scoped dashboard tab counts, cross-tab recovery links, and strict public storefront firewall non-leakage. Update `CHANGELOG.md`.
**Acceptance criteria:**
- [x] `python manage.py compile_locales` compiles cleanly with 0 untranslated strings.
- [x] `tests/test_product_search.py` and the full test suite (`python manage.py test`) pass 100%.
- [x] `ruff check .` and `python manage.py check` pass with 0 errors or warnings.

---

### Checkpoint 52: Unified Forgiving & Multi-Field Product Search Complete
- [x] Case-insensitive and Spanish accent-insensitive multi-token search active on `/dashboard/` and `/tienda/`.
- [x] Full attribute coverage (`#ID`/`Ref`, Category, Pallet, Provider, Clarifications, Sale Notes, Marketplace Links) and smart shorthands (`#ID`, `pale:N`, price ranges) active on `/dashboard/`.
- [x] Dashboard status tab counters scoped to active search query with cross-tab zero-results recovery links.
- [x] Public Storefront search strictly isolated from internal-only fields.
- [x] 100% of automated tests, `manage.py check`, `compile_locales`, and `ruff check .` pass cleanly.

---

## Test Suite Audit, Optimization & Reliability Improvements (`fix/test-suite-speed-and-quality`)

### Task 192: Shared Helpers, Fast Hashing & Testing Media Serving (`config/settings.py`, `config/urls.py`, `tests/helpers.py`)
- [x] Enable `MD5PasswordHasher` inside `if IS_TESTING:` in `config/settings.py`.
- [x] Serve `MEDIA_URL` safely from `default_storage` inside `elif settings.IS_TESTING:` in `config/urls.py` (`_serve_testing_media`) and assert `img.complete && img.naturalWidth > 0` in Playwright browser suites.
- [x] Add `tests/helpers.py` centralizing `make_test_image_bytes`, `make_test_image_file`, `create_user_with_group`, `create_role_users`, `get_test_artifact_dir`, `launch_test_browser`, `start_shared_browser`, `abort_nonessential_fonts`, and `assert_visible_images_loaded`.

### Task 193: Playwright Consolidation, Artifact Isolation & Determinism (`tests/`)
- [x] Direct test screenshots and sample images to `TemporaryDirectory` via `get_test_artifact_dir(..., repo_subdir=...)` unless `SAVE_TEST_SCREENSHOTS=1`, and remove unused `tmp_test_detail_images/` in `tests/test_detail_photo_upload_component.py`.
- [x] Replace `wait_for_load_state("networkidle")` and `wait_for_timeout` sleeps with deterministic Playwright `expect`, `wait_for_function`, `expect_navigation`, and `wait_for_selector` waits; remove noisy `print()` calls from browser suites; share one browser per class where multi-method.
- [x] Remove redundant `tests/test_browser_lifecycle.py` and trim `tests/test_dashboard_responsive.py` to tablet/desktop single-line tab-rail alignment checks (`768px`, `1024px`, `1440px`).

### Task 194: Semantic Assertions, `setUpTestData` Refactor & Quality Gate (`tests/`, `CHANGELOG.md`)
- [x] Replace brittle JS/Tailwind utility string checks with semantic DOM/ARIA checks in `tests/test_intake_identification_gate.py`, `tests/test_photo_reordering.py`, `tests/test_product_detail_tabs.py`, `tests/test_product_detail_mobile_ux.py`, `tests/test_intake_low_dpi.py`, and `tests/test_ui_accessibility.py`.
- [x] Convert high-volume invariant fixtures in `TestCase` suites to `setUpTestData()` and `force_login()`.
- [x] Run full `manage.py test`, `manage.py check`, `manage.py compile_locales`, and `ruff check .` with 0 failures/warnings.

---

## Phase 53: Resilient Gemini Model Discovery, Effort Control & Self-Healing Routing

### Task 195: Domain Model, Thinking Level Enum & Migration (`inventory/models.py`, `inventory/migrations/0030_aipromptconfiguration_model_routing_and_thinking.py`)
- [x] Add `ThinkingLevel` (`minimal`, `low`, `medium`, `high`) to `inventory/models.py`.
- [x] Update `AIPromptConfiguration.model_name` default to `"gemini-4-hydrogen"` and add `thinking_level` (`default="low"`), `intake_model_name`, `compliance_model_name`, and `policy_sync_model_name`.
- [x] Create and apply migration `0030_aipromptconfiguration_model_routing_and_thinking.py` (including data migration upgrading unmodified `"gemini-2.5-flash"` rows to `"gemini-4-hydrogen"`).

### Task 196: Capability-Filtered Model Discovery, Thinking Clamping & Self-Healing Fallback (`inventory/services/compliance_service.py`, `inventory/services/ai_service.py`, `inventory/services/policy_sync_service.py`)
- [x] Implement `resolve_thinking_config(model_name, thinking_level)` clamping `"minimal"` to `"LOW"` on models that do not support `MINIMAL`.
- [x] Implement `fetch_available_gemini_models(force_refresh=False)` with 1-hour Django cache, capability filtering (`generateContent` minus TTS/image/audio/live/robotics/gemma), and `STATIC_FALLBACK_MODELS`.
- [x] Implement `resolve_task_model_and_thinking(task, language)` and `generate_content_with_fallback(client, model, contents, config_kwargs, thinking_level)` across all 4 AI call sites (`generate_product_listing`, `identify_intake_product`, `verify_product_compliance_ai`, and `_extract_clauses_with_gemini`).

### Task 197: Manager Admin Live Model Selector & Catalog Refresh (`inventory/admin.py`, `inventory/templates/admin/`)
- [x] Add `AIPromptConfigurationAdminForm` with dynamic `<select>` widgets for `model_name`, `intake_model_name`, `compliance_model_name`, and `policy_sync_model_name` populated from `fetch_available_gemini_models()`.
- [x] Add `thinking_level` to `AIPromptConfigurationAdmin` `list_display` and `fieldsets`, plus a "Refresh Gemini Models from API" admin action and custom admin URL endpoint.

### Task 198: Bilingual Localization, Automated Tests & Changelog (`locale/`, `tests/`, `CHANGELOG.md`)
- [x] Add Spanish and English translations in `locale/` and compile via `manage.py compile_locales`.
- [x] Add unit & integration tests in `tests/test_ai_service.py`, `tests/test_models.py`, and `tests/test_clauseguard_compliance.py` covering `ThinkingLevel`, `resolve_thinking_config` clamping, `fetch_available_gemini_models` filtering, per-task model inheritance, Admin form choices/refresh, and `404`/`400` runtime fallback recovery.
- [x] Update `CHANGELOG.md` and pass `ruff check .`, `manage.py check`, `manage.py compile_locales`, and `manage.py test`.

---

## Phase 54: Action Progress & Non-Blocking Loading Feedback System

### Task 199: Global Declarative Feedback Engine & Shimmer Utilities (`inventory/templates/inventory/base.html`)
- [x] Add GPU-composited `.app-shimmer-bar` CSS keyframes with `@media (prefers-reduced-motion: reduce)` fallback in `base.html`.
- [x] Implement `window.AppFeedback` (`setButtonLoading`, `resetButtonLoading`, `resetAll`, `createStagedProgressController`) + delegated `submit` handler (`data-loading-text`, `e.defaultPrevented` & `data-confirm-message` awareness, deferred disable) + `pageshow` bfcache reset.

### Task 200: Intake Staged AI Skeleton & Progress Timer (`inventory/templates/inventory/intake.html`)
- [x] Add `#aiIdentificationSkeleton` (`role="status"`, `aria-live="polite"`, `aria-busy="true"`) matching `#aiAdvisoryBanner` height/grid structure with staged copy + `tabular-nums` elapsed counter (preserving streamlined low-DPI button row without `#identifyHelpText`).
- [x] Wire `createStagedProgressController` into `setFormState('identifying')` / `identifyBtn` handler and ensure `finally` cleanup on success, error, or network failure; add `data-loading-text` on `#submitBtn`.

### Task 201: Product Detail AI Skeleton & Uniform Action Buttons (`product_detail.html`, `dashboard.html`, `pallets.html`, `pallet_edit.html`, `provider_edit.html`)
- [x] Add `#aiGeneratingSkeleton` inside `#workspacePanelListing` and upgrade `#aiForm` submit feedback on `#aiBtn` with inline SVG spinner, staged progress steps, and `tabular-nums` elapsed timer.
- [x] Add localized `data-loading-text` across `#verifyComplianceBtn`, `#btnSaveListingChanges`, `#btnUploadDetailPhotos`, clarification forms, restore/delete/marketplace modal submits, trash/pallet/provider forms, and `#btnProceedActionConfirm` programmatic submit.

### Task 202: Bilingual Localization, Unit + Playwright Tests & Changelog (`locale/`, `tests/test_action_loading_feedback.py`, `CHANGELOG.md`)
- [x] Add Spanish and English translations in `locale/` and compile via `manage.py compile_locales`.
- [x] Add `tests/test_action_loading_feedback.py` verifying global `AppFeedback` markup/attributes, delayed `/intake/identify/` skeleton + elapsed timer, `#aiForm` skeleton, `data-confirm-message` modal cancel vs. confirm, `pageshow` bfcache restoration, and OPPO A74 (`360×800`, `320×711`) zero horizontal overflow.
- [x] Update `CHANGELOG.md` under `## [Unreleased]` and pass `ruff check .`, `manage.py check`, `manage.py makemigrations --check --dry-run`, `manage.py compile_locales`, and `manage.py test`.

---

## Phase 55: Public Store Shelf Redesign & Astro Frontpage Alignment (`redesign_store_shelf`)

### Task 203: Store Shelf Documentation & Specification (`docs/`, `SPEC.md`, `tasks/`)
- [x] Author `/idea-refine` one-pager in `docs/ideas/store-shelf-redesign.md` and PRD in `docs/prds/PRD-store-shelf-redesign.md`.
- [x] Update `SPEC.md`, `tasks/plan.md`, and `tasks/todo.md`.

### Task 204: Storefront Context, Views & Root Shelf Routing (`storefront/`)
- [x] Update `storefront/context_processors.py` to expose `astro_landing_url` (`https://rapidopackvalencia.es`) and `active_marketplace_sites`.
- [x] Update `storefront/views.py` (`_sanitize_public_product` with `savings_pct` and `active_listing_links`; `catalog_view` with `canonical_url`, `local_business_json_ld`, `active_marketplace_sites`; `home_view` delegating directly to `catalog_view`) and delete unused `storefront/templates/storefront/home.html`.

### Task 205: Public Shell & Store Shelf UI Redesign (`storefront/templates/storefront/`)
- [x] Update `base_public.html` with `rapidopackvalencia.es` tokens (`#ffffff`, `#f4f6f8`, `#e2e8f0`, `#111820`, `#059652`, `#047842`, `#ecfdf5`, `#6ee7b7`), fonts (`Outfit`, `Plus Jakarta Sans`, `JetBrains Mono`), Astro header links, WhatsApp CTA, and dark `#111820` footer.
- [x] Redesign `catalog.html` and `partials/_product_card.html` into the Minimalist Gallery Shelf with compact `01 //` editorial header, unified search + `#categoryRail` + filter strip, button-free shelf cards, and dark `#111820` `02 //` contact & other stores banner.
- [x] Refresh `product_detail.html`, `partials/_purchase_box.html`, `partials/_how_to_buy_modal.html`, `how_to_buy.html`, and `legal_page.html` while keeping all internal `inventory/` pages untouched.

### Task 206: Localization, Automated Tests & Browser Verification
- [x] Update `locale/es/LC_MESSAGES/django.po` and run `manage.py compile_locales`.
- [x] Update `tests/test_storefront.py`, `tests/test_i18n.py`, and `tests/test_browser_daily_workflow.py`; verify `ruff check .`, `manage.py check`, and 100% of `manage.py test` pass.
- [x] Verify desktop and mobile rendering in real browser via `browser` subagent and document release notes in `CHANGELOG.md`.

---

## Phase 56: Storefront Top Bar & Logo Parity with `rapidopackvalencia.es`

### Task 207: Official Logo Asset & Header Context (`storefront/static/`, `storefront/context_processors.py`)
- [x] Save `logo-rapido-pack-valencia.png` (`916×641`) in `storefront/static/storefront/img/`.
- [x] Extend `storefront/context_processors.py` with `store_phone_display`, `store_phone_href`, `store_is_open`, and localized `store_live_status_label` (`Europe/Madrid` schedule).

### Task 208: Astro-Parity Header, Mobile `<details>` Drawer & Footer Controls (`base_public.html`, `catalog.html`)
- [x] Replace `<header>` in `base_public.html` with the exact `rapidopackvalencia.es` header (`h-28 sm:h-32 lg:h-36`, `border-t-[3px] border-t-primary`, official `<img>` logo, `xl:` `#header-live-status`, `INICIO / PAQUETERÍA / OUTLET / CONTACTO`, `640 39 74 34` phone pill, and `<details id="mobileNavDrawer">` drawer).
- [x] Move the `ES | EN` language switcher into the dark `#111820` footer, apply `bg-[#25D366] text-slate-950` to the footer WhatsApp button, and add `"How to buy"` + `"WhatsApp"` pills into the `catalog.html` shelf header.

### Task 209: Localization, Automated Tests & Live Browser Parity Check
- [x] Update `locale/es/LC_MESSAGES/django.po` & `locale/en/LC_MESSAGES/django.po` and compile via `manage.py compile_locales`.
- [x] Update `tests/test_storefront.py`, `tests/test_i18n.py`, and `tests/test_browser_daily_workflow.py`; verify `ruff check .`, `manage.py check`, and 100% of `manage.py test` pass.
- [x] Visually inspect desktop (`1440×900`) and mobile (`360×800` closed & open drawer) in real browser and update `CHANGELOG.md`.




---

## Phase 57: Dashboard Configurable Page Size Selector (20 / 50 / 100) (`feat/dashboard-page-size-selector`)

### Task 210: Backend Page-Size Resolution, Session Memory & Zero-N+1 Image Prefetch
**Description:** Implement strict server-side whitelisting (`20`, `50`, `100`) with Django session persistence, normalized pagination/filter query strings, and cache-aware `ProductImage` prefetching in `inventory/models.py` and `inventory/views.py` so rendering 100 products maintains constant `O(1)` SQL query counts without touching the public storefront.
**Acceptance criteria:**
- [x] `Product.primary_image` checks `self._prefetched_objects_cache["images"]` (`min(..., key=lambda img: (img.order, img.id))`) when prefetched, falling back to `self.images.order_by("order", "id").first()` otherwise.
- [x] `inventory/views.py` defines `ALLOWED_PAGE_SIZES = (20, 50, 100)`, `DASHBOARD_PER_PAGE_SESSION_KEY = "dashboard_per_page"`, and `_resolve_dashboard_page_size(request) -> int` with strict whitelisting and session persistence.
- [x] `dashboard_view` prefetches ordered `ProductImage` rows (`Prefetch("images", queryset=ProductImage.objects.order_by("order", "id"))`), paginates with resolved `per_page`, and passes `per_page`, `allowed_page_sizes`, `default_page_size`, `per_page_base_query`, and normalized `query_string` (stripping `page` and invalid `per_page`).
- [x] Public storefront (`storefront/views.py`) remains untouched at `PUBLIC_PAGE_SIZE = 20`.
**Verification:**
- [x] `.venv\Scripts\python.exe manage.py check`
- [x] `.venv\Scripts\python.exe manage.py test tests.test_pagination_search tests.test_dashboard tests.test_models`
- [x] `.venv\Scripts\ruff.exe check inventory/models.py inventory/views.py`
**Dependencies:** None
**Files likely touched:**
- `inventory/models.py`
- `inventory/views.py`
**Estimated scope:** Small (2 files)

---

### Task 211: Above-Grid Results Bar, Connected Segmented Selector (`demolab` Craft) & Lazy Card Thumbnails
**Description:** Consult `modern-web-guidance` first, then build `#dashboardResultsBar` and the connected `20 | 50 | 100` segmented pill selector (`#perPageSelector`) directly above the product grid in `inventory/templates/inventory/dashboard.html`, propagate `per_page` across all dashboard tabs/forms/links when non-default, and optimize card thumbnails for 100-item pages.
**Acceptance criteria:**
- [x] Consult `modern-web-guidance` for segmented control and lazy image best practices prior to template changes.
- [x] Render `#dashboardResultsBar` directly above the product grid whenever `products` is non-empty (visible even on 1-page result sets; hidden when empty) as a clean hairline utility strip with `tabular-nums`, `text-sm` (`14px`) above-the-fold typography, and zero nested card-in-card clutter.
- [x] Render `#perPageSelector` (`role="group"`, `aria-label="{% trans 'Products per page' %}"`) as a connected segmented pill toggle (`20 | 50 | 100`) using `per_page_base_query`, `aria-current="true"` on the active option, `min-h-[36px] min-w-[42px]` touch targets, WCAG AA contrast (`>= 4.5:1`), and explicit `transition-[background-color,color,box-shadow] duration-150 ease-out motion-reduce:transition-none`.
- [x] Propagate `per_page` when `per_page != default_page_size` across status tabs, filter forms (`search`, `platform`, `pallet`, `provider`), sub-filters (`sync`, `channel`, `compliance`), clear-search, clear-filters, and cross-tab recovery links; keep "Clear filters" button visibility decoupled from `per_page`.
- [x] Optimize card rendering with `{% with primary_img=product.primary_image %}`, `{{ product.images.all|length }}`, `{% if forloop.counter > 4 %}loading="lazy"{% endif %} decoding="async"`, and `tabular-nums` on bottom pagination summary.
**Verification:**
- [x] `.venv\Scripts\python.exe manage.py test tests.test_dashboard tests.test_pagination_search`
- [x] Browser/manual check: Confirm `#dashboardResultsBar` and `#perPageSelector` render cleanly on both 1-page and multi-page result sets.
**Dependencies:** Task 210
**Files likely touched:**
- `inventory/templates/inventory/dashboard.html`
**Estimated scope:** Small (1 file)

---

### Task 212: Bilingual Localization (ES/EN), Automated Unit/Query/Playwright Tests, Visual Audit & Changelog
**Description:** Translate and compile new UI strings in Spanish and English, expand unit, query-count, role, and Playwright OPPO A74/desktop responsive tests, visually inspect rendered desktop and mobile screenshots per `plugin:demolab`, and document Phase 57 under `CHANGELOG.md`.
**Acceptance criteria:**
- [x] Add Spanish and English translations for `"Products per page"`, `"Per page:"`, and `"Show %(count)s products per page"` in `locale/*/LC_MESSAGES/django.po` and compile `.mo` via `manage.py compile_locales`.
- [x] Extend `tests/test_pagination_search.py` covering default `20`, `20/50/100` switching (with 105 products), session persistence & explicit reset to `20`, invalid `per_page` fallback & non-propagation, filter/search composability & page reset to 1, "Clear filters" preserving `per_page`, 1-page bar visibility & 0-item hiding, Manager + Assistant access, `assertNumQueries` equality between 20 and 100 items with images, lazy-loading attributes after card 4, and ES/EN localization.
- [x] Extend `tests/test_oppo_a74_responsive.py` (`360×800` & `320×711` in Spanish) and `tests/test_dashboard_responsive.py` (`768×1024`, `1024×768`, `1440×900`) verifying `#dashboardResultsBar` and `#perPageSelector` visibility, bounding-box fit, and zero horizontal overflow (`scrollWidth <= clientWidth`).
- [x] Visually inspect rendered desktop (`1440×900`) and mobile (`390×844`, `360×800`, `320×711`) screenshots and resolve any spacing, wrapping, or contrast issues.
- [x] Document Phase 57 in `CHANGELOG.md` under `## [Unreleased]`.
**Verification:**
- [x] `.venv\Scripts\python.exe manage.py compile_locales`
- [x] `.venv\Scripts\python.exe manage.py test tests.test_pagination_search tests.test_dashboard tests.test_oppo_a74_responsive tests.test_dashboard_responsive`
**Dependencies:** Task 211
**Files likely touched:**
- `locale/es/LC_MESSAGES/django.po`
- `locale/es/LC_MESSAGES/django.mo`
- `locale/en/LC_MESSAGES/django.po`
- `locale/en/LC_MESSAGES/django.mo`
- `tests/test_pagination_search.py`
- `tests/test_oppo_a74_responsive.py`
- `tests/test_dashboard_responsive.py`
- `CHANGELOG.md`
**Estimated scope:** Medium (5+ files, test & i18n bundle)

---

### Checkpoint 57: Phase 57 Complete & Quality Gate
- [x] `.venv\Scripts\ruff.exe check .` passes with 0 errors/warnings.
- [x] `.venv\Scripts\python.exe manage.py check` passes with 0 issues.
- [x] `.venv\Scripts\python.exe manage.py compile_locales` succeeds cleanly.
- [x] `.venv\Scripts\python.exe manage.py test` passes 100%.
- [x] Desktop & mobile (`1440×900`, `390×844`, `360×800`, `320×711`) screenshots visually verified with zero horizontal overflow.
- [ ] User approval requested before merging `feat/dashboard-page-size-selector` into `master`.


---

## Phase 58: PWA Dashboard Launch & Backend-Only Installability

### Task 213: Update Web App Manifest Launch Target, Explicit `id`, and Default Push Fallback URLs
**Description:** Update `manifest_view` (`/manifest.json`) so installed PWAs launch directly into `/dashboard/` with an explicit stable app `id`, and align default fallback push notification URLs in `sw.js` and `push_service.py` to `/dashboard/`.
**Acceptance criteria:**
- [x] `manifest_view` in `inventory/views.py` sets `"id": "/dashboard/"` and `"start_url": "/dashboard/"` while keeping `"scope": "/"` and returning HTTP `200 OK` (`application/manifest+json`) without auth redirects.
- [x] `inventory/templates/inventory/sw.js` defaults `payload.url` and `notificationclick` fallback `targetPath` to `"/dashboard/"` instead of `"/"`.
- [x] `inventory/services/push_service.py` updates default `url: str = "/dashboard/"` and `"url": url or "/dashboard/"` across `send_push_to_subscription`, `send_push_to_user`, and `send_push_to_group`.
**Verification:**
- [x] `.venv\Scripts\python.exe manage.py check`
- [x] `.venv\Scripts\ruff.exe check inventory/views.py inventory/services/push_service.py`
**Dependencies:** None
**Files likely touched:**
- `inventory/views.py`
- `inventory/templates/inventory/sw.js`
- `inventory/services/push_service.py`
**Estimated scope:** Small (3 files)

---

### Task 214: Restrict PWA Manifest & Standalone Tags to Authenticated Dashboard, Gate SW Registration, and Open Storefront Links in New Tab
**Description:** Isolate PWA installability exclusively to authenticated `/dashboard/` using a dedicated head block (browser native prompt only), gate `/sw.js` registration and App Badging behind `user.is_authenticated`, and configure Storefront nav links to open in a new tab without modifying `storefront/` runtime code.
**Acceptance criteria:**
- [x] `inventory/templates/inventory/base.html` replaces inline `<link rel="manifest">` and `apple-mobile-web-app-*` standalone meta tags with empty `{% block pwa_install_head %}{% endblock %}` while keeping `theme-color`, `apple-touch-icon`, and `icon-192.png` tab metadata.
- [x] `inventory/templates/inventory/dashboard.html` populates `{% block pwa_install_head %}` guarded by `{% if user.is_authenticated %}` with `<link rel="manifest" href="{% url 'inventory:manifest' %}">` and iOS standalone meta tags (`apple-mobile-web-app-capable`, `apple-mobile-web-app-status-bar-style`, `apple-mobile-web-app-title`), with zero custom install button UI.
- [x] `inventory/templates/inventory/base.html` wraps `/sw.js` registration (`scope: '/'`) and `setAppBadge` / `clearAppBadge` sync inside `{% if user.is_authenticated %}` so `/login/` registers no Service Worker while `/dashboard/`, `/intake/`, `/products/<pk>/`, and `/pallets/` retain Web Push support.
- [x] Desktop and mobile (`#mobile-link-storefront`) Storefront navigation links in `inventory/templates/inventory/base.html` include `target="_blank" rel="noopener noreferrer"`.
- [x] Public storefront pages (`storefront/templates/storefront/base_public.html` and children) emit zero `<link rel="manifest">`, zero standalone meta tags, and zero Service Worker registration for both anonymous and authenticated users.
**Verification:**
- [x] `.venv\Scripts\python.exe manage.py check`
- [x] Manual/template check confirming surface matrix compliance across `/dashboard/`, `/intake/`, `/login/`, `/`, `/tienda/`, and `/como-comprar/`.
**Dependencies:** Task 213
**Files likely touched:**
- `inventory/templates/inventory/base.html`
- `inventory/templates/inventory/dashboard.html`
**Estimated scope:** Small (2 files)

---

### Task 215: Expand Automated Unit, Surface-Isolation, and Playwright E2E Tests + Changelog
**Description:** Update and expand `tests/test_pwa_push.py` with comprehensive unit, role, surface-isolation, and Playwright real-browser tests verifying dashboard-only PWA installability, public storefront and `/login/` isolation, preserved backend Service Worker/Web Push behavior, Storefront `target="_blank"` links, and push fallback URLs; record Phase 58 in `CHANGELOG.md` and check off `tasks/todo.md`.
**Acceptance criteria:**
- [x] `PWAManifestAndServiceWorkerTests` asserts `"id": "/dashboard/"`, `"start_url": "/dashboard/"`, and `"scope": "/"` on `GET /manifest.json`, verifies `"/dashboard/"` defaults in `/sw.js` and `push_service.py`, and verifies the complete PRD Section 5.2 surface matrix across Manager & Assistant `/dashboard/`, `/intake/`, `/products/<pk>/`, `/pallets/`, `/login/`, and public `/`, `/tienda/`, `/como-comprar/` (anonymous & authenticated), plus `target="_blank" rel="noopener noreferrer"` on Storefront links.
- [x] `BrowserPWAServiceWorkerAndPushTests` verifies in Playwright Chromium that: (1) anonymous `/` and `/login/` have zero `link[rel="manifest"]` and `0` registered Service Workers; (2) authenticated `/dashboard/` has `link[rel="manifest"]` (`/manifest.json`), active `/sw.js` at root scope, and visible `#push-toggle-btn`; (3) authenticated `/intake/` has zero `link[rel="manifest"]` while retaining active `/sw.js` and `#push-toggle-btn`; and (4) authenticated `/` has zero `link[rel="manifest"]`.
- [x] Phase 58 is documented in `CHANGELOG.md` under `## [Unreleased]` and Tasks 213–215 are checked off in `tasks/todo.md`.
**Verification:**
- [x] `.venv\Scripts\python.exe manage.py test tests.test_pwa_push tests.test_storefront tests.test_auth -v 2`
- [x] `.venv\Scripts\ruff.exe check .`
- [x] `.venv\Scripts\python.exe manage.py check`
- [x] `.venv\Scripts\python.exe manage.py compile_locales`
**Dependencies:** Task 213, Task 214
**Files likely touched:**
- `tests/test_pwa_push.py`
- `CHANGELOG.md`
- `tasks/todo.md`
**Estimated scope:** Small (3 files)

---

### Checkpoint 58: Phase 58 Complete & Quality Gate
- [x] `.venv\Scripts\ruff.exe check .` passes with 0 errors/warnings.
- [x] `.venv\Scripts\python.exe manage.py check` passes with 0 issues.
- [x] `.venv\Scripts\python.exe manage.py compile_locales` succeeds cleanly.
- [x] `.venv\Scripts\python.exe manage.py test` passes 100%.
- [ ] User approval requested before merging `feat/pwa-dashboard-backend-only` into `master`.


---

## Phase 59: On-Demand AI Web Research & Grounded Product Identification (`feat/ai-web-research-identification`)

### Task 216: Domain Model `Product.ai_research_data`, Migration & Admin Exposure
**Description:** Add `ai_research_data` (`JSONField`) to `Product`, generate and apply migration `0031_product_ai_research_data.py`, and expose `ai_research_data` as a read-only field in `ProductAdmin`.
**Acceptance criteria:**
- [x] `Product.ai_research_data` added in `inventory/models.py` (`JSONField(default=dict, blank=True)`).
- [x] Migration `0031_product_ai_research_data.py` generated and applied cleanly.
- [x] `ProductAdmin.readonly_fields` includes `"ai_research_data"` in `inventory/admin.py`.
**Verification:**
- [x] `.venv\Scripts\python.exe manage.py makemigrations --check --dry-run`
- [x] `.venv\Scripts\python.exe manage.py check`
**Dependencies:** None
**Files likely touched:**
- `inventory/models.py`
- `inventory/migrations/0031_product_ai_research_data.py`
- `inventory/admin.py`

---

### Task 217: Gemini Google Search Grounding, Self-Healing JSON Fallback & AI Service Extraction
**Description:** Extend `generate_content_with_fallback()`, `parse_gemini_response_dict()`, and `extract_grounding_metadata()` in `inventory/services/compliance_service.py`, and expand `ProductListingSchema` and `generate_product_listing()` in `inventory/services/ai_service.py` to support optional web research (`use_web_search`, `search_hint`).
**Acceptance criteria:**
- [x] `extract_grounding_metadata()` extracts queries and `http`/`https`-validated deduplicated web sources with clean domain labels.
- [x] `parse_gemini_response_dict()` strips Markdown fences and recovers JSON objects from grounded text responses.
- [x] `generate_content_with_fallback(..., use_web_search=True)` attaches `types.Tool(google_search=types.GoogleSearch())`, self-heals `400 INVALID_ARGUMENT` JSON+tool combinations, falls back cleanly without breaking fast-mode (`use_web_search=False`), and never retries `429`/`401`/`403` errors.
- [x] `generate_product_listing()` injects localized web research instructions + sanitized `<untrusted_search_hint>`, returning `identified_brand`, `identified_model`, `technical_specs`, `estimated_retail_price`, `estimated_resale_price`, and `research_data`.
**Verification:**
- [x] `.venv\Scripts\python.exe manage.py test tests.test_ai_service`
- [x] `.venv\Scripts\ruff.exe check inventory/services/compliance_service.py inventory/services/ai_service.py`
**Dependencies:** Task 216
**Files likely touched:**
- `inventory/services/compliance_service.py`
- `inventory/services/ai_service.py`

---

### Task 218: Manager Staging Workspace Toggle, Search Hint, View Persistence & Insights Card
**Description:** Wire `use_web_search` and `search_hint` through `generate_ai_view` and `product_detail_view` in `inventory/views.py`, persisting `ai_research_data` and updating valuation benchmarks without touching `sale_price`. Render the toggle, hint input, staged progress messages, and `#aiWebResearchCard` in `inventory/templates/inventory/product_detail.html`.
**Acceptance criteria:**
- [x] `generate_ai_view` handles `use_web_search` and `search_hint`, updates `estimated_retail_price`/`estimated_resale_price` (never overwriting `sale_price`), persists `ai_research_data`, and shows distinct EN/ES flash feedback.
- [x] `product_detail.html` renders `#id_use_web_search`, progressive-disclosure `#id_search_hint` (`text-base sm:text-sm`), dynamic `#aiBtn` + skeleton stages, and `#aiWebResearchCard` in Tab 1 (`Listing`) with clickable `rel="noopener noreferrer"` links and zero overflow on `360×800` / `320×711`.
**Verification:**
- [x] `.venv\Scripts\python.exe manage.py check`
- [x] `.venv\Scripts\ruff.exe check inventory/views.py`
**Dependencies:** Task 217
**Files likely touched:**
- `inventory/views.py`
- `inventory/templates/inventory/product_detail.html`

---

### Task 219: Bilingual Translations, Automated Test Suite & Changelog
**Description:** Add Spanish translations in `locale/es/LC_MESSAGES/django.po`, compile locales, create `tests/test_ai_web_research.py` covering grounding, fallback, URL validation, view permissions, persistence, and ES/EN rendering, and document Phase 59 in `CHANGELOG.md`.
**Acceptance criteria:**
- [x] All new strings translated in `locale/es/LC_MESSAGES/django.po` and compiled cleanly via `manage.py compile_locales`.
- [x] `tests/test_ai_web_research.py` covers all grounding, self-healing, sanitization, view persistence, permission, and localized UI rendering cases.
- [x] `CHANGELOG.md` updated under `## [Unreleased] -> ### Added`.
**Verification:**
- [x] `.venv\Scripts\python.exe manage.py test tests.test_ai_web_research tests.test_ai_service`
- [x] `.venv\Scripts\python.exe manage.py compile_locales`
**Dependencies:** Task 218
**Files likely touched:**
- `locale/es/LC_MESSAGES/django.po`
- `locale/es/LC_MESSAGES/django.mo`
- `tests/test_ai_web_research.py`
- `CHANGELOG.md`

---

### Task 220: Research-Then-Write Two-Stage Pipeline & Native Prompt Consistency (Direction B)
**Description:** Separate Pass 1 fact research (`WebResearchFactsSchema`) from Pass 2 strict copywriting (`ProductListingSchema`), enforce native `config.system_instruction` and deterministic `seed`, eliminate Run-1/Run-2 ClauseGuard prompt drift, reuse persisted `ai_research_data` in Fast Mode, and guide `0.0–0.1` temperature in Admin.
**Acceptance criteria:**
- [x] `generate_content_with_fallback()` accepts native `system_instruction` and `seed` (with `400` strip retry), raising cleanly when grounded candidates exhaust so Pass 1 falls back to Pass 2.
- [x] `generate_product_listing()` isolates Pass 1 (`_research_product_facts`) from Pass 2, passes `AIPromptConfiguration.system_instruction` natively, sets deterministic `seed`, uses immutable `raw_note` + clarifications for Stage 1 prompt clauses (then re-evaluates Stage 1 on generated copy/category), and injects locked `<verified_product_facts>`.
- [x] `AIPromptConfigurationAdminForm` documents `0.0–0.1` temperature recommendation with localized ES/EN catalog and zero migrations.
- [x] `tests/test_ai_service.py` and `tests/test_ai_web_research.py` verify native `system_instruction`, `seed` self-healing, Run-1/Run-2 prompt invariance, and Fast Mode fact reuse.
**Verification:**
- [x] `.venv\Scripts\python.exe manage.py test tests.test_ai_web_research tests.test_ai_service tests.test_clauseguard_compliance`
- [x] `.venv\Scripts\ruff.exe check .`

---

### Checkpoint 59: Phase 59 Complete & Quality Gate
- [x] `.venv\Scripts\ruff.exe check .` passes with 0 errors/warnings.
- [x] `.venv\Scripts\python.exe manage.py check` passes with 0 issues.
- [x] `.venv\Scripts\python.exe manage.py compile_locales` succeeds cleanly.
- [x] `.venv\Scripts\python.exe manage.py test` passes 100%.
- [x] Mandatory Post-Implementation Audit (`.agents/skills/post-impl-audit/SKILL.md` Tier 1 + Tier 2) completed.
- [ ] User approval requested before merging `feat/ai-web-research-identification` into `master`.



---

## Phase 60: Multi-Tenant SaaS MVP, Feature Flags, Parameterized AI Credits & Prompt Firewall (`saas_feature_flags_mvp`)

### Sub-Phase 60A: Foundation — Prompt Firewall & Multi-Tenant Core

#### Task 221: Hardened AI Prompt-Injection Firewall & `PromptAbuseLog` (`ai-prompt-firewall`)
**Description:** Add `PromptAbuseLog` model and migration `0032_prompt_abuse_log.py` in `inventory/models.py`. Create `inventory/services/prompt_firewall.py` providing case-insensitive XML tag stripping (`strip_xml_tag_ci`), bounded text sanitization/fencing (`fence_untrusted_text`), fenced clarification formatting (`format_fenced_clarifications` with count/length caps), and heuristic prompt-injection pattern detection (`detect_prompt_injection_patterns`). Refactor `identify_intake_product()` and `generate_product_listing()` in `inventory/services/ai_service.py` to use native `system_instruction`, fence all untrusted notes/hints/clarifications, include anti-visual-injection directives, and log heuristic triggers to `PromptAbuseLog`. Update `merge_stage2_compliance_result()` in `inventory/services/compliance_service.py` so Stage 1 `CRITICAL`/`HIGH` deterministic hard-block hits cannot be overridden by LLM `compliance_passed=True` when untrusted injection signals are present.
**Acceptance criteria:**
- [x] `PromptAbuseLog` model and migration `0032_prompt_abuse_log.py` created and applied cleanly.
- [x] `identify_intake_product` sends instructions via native `config.system_instruction` and strips closing tags case-insensitively (`</UNTRUSTED_FIELD_NOTES>`).
- [x] `generate_product_listing` fences `ProductClarification.question` and `.answer` inside `<untrusted_clarifications>` with bounded caps.
- [x] Anti-visual-injection directive is present in intake and staging system instructions, and Stage 1 `hard_block_keywords` hits remain non-overridable on Stage 2 piggyback/injection attempts.
**Verification:**
- [x] `.venv\Scripts\python.exe manage.py makemigrations --check --dry-run`
- [x] `.venv\Scripts\python.exe manage.py check`
- [x] `.venv\Scripts\ruff.exe check inventory/models.py inventory/services/prompt_firewall.py inventory/services/ai_service.py inventory/services/compliance_service.py`
**Dependencies:** None
**Files likely touched:**
- `inventory/models.py`
- `inventory/migrations/0032_prompt_abuse_log.py`
- `inventory/services/prompt_firewall.py`
- `inventory/services/ai_service.py`
- `inventory/services/compliance_service.py`
**Estimated scope:** Medium (5 files)

---

#### Task 222: `PromptAbuseLog` Admin Registration & Adversarial Prompt Firewall Test Suite (`ai-prompt-firewall`)
**Description:** Register read-only `PromptAbuseLogAdmin` in `manager_admin_site` (`inventory/admin.py`) with `endpoint`, `was_blocked`, `created_at` filters. Build `tests/test_prompt_firewall.py` verifying case-insensitive XML breakout neutralization, fenced clarifications, native `system_instruction` invocation in `identify_intake_product`, non-overridable Stage 1 ClauseGuard hard-block rules, and `PromptAbuseLog` creation on injection payloads.
**Acceptance criteria:**
- [x] `PromptAbuseLogAdmin` registered read-only in `manager_admin_site`.
- [x] `tests/test_prompt_firewall.py` covers XML breakout, clarification injection, native `system_instruction`, Stage 1 non-override, and `PromptAbuseLog` recording.
**Verification:**
- [x] `.venv\Scripts\python.exe manage.py test tests.test_prompt_firewall tests.test_ai_service tests.test_clauseguard_compliance`
- [x] `.venv\Scripts\ruff.exe check inventory/admin.py tests/test_prompt_firewall.py`
**Dependencies:** Task 221
**Files likely touched:**
- `inventory/admin.py`
- `tests/test_prompt_firewall.py`
**Estimated scope:** Small (2 files)

---

#### Task 223: PostgreSQL Support, `APP_MODE` Settings & Mailjet SMTP Configuration (`tenant-core`)
**Description:** Add `psycopg[binary]>=3.2.0,<4.0.0` to `requirements.txt`. Extend `config/settings.py` and `.env.example` with `APP_MODE` (`storefront` default vs. `saas`), `SAAS_HOSTS`, `REQUIRE_ADMIN_APPROVAL`, `IS_SAAS_MODE` helper, Mailjet SMTP configuration (`in-v3.mailjet.com:587`, TLS via `MAILJET_API_KEY`, `MAILJET_SECRET_KEY`, `DEFAULT_FROM_EMAIL` with `console`/`locmem` fallback in `DEBUG`/`IS_TESTING`), and suppression of store-specific `GTM_CONTAINER_ID` when `APP_MODE=saas`. Implement `UnaccentIContains.as_postgresql` in `inventory/services/search_service.py` using standard SQL `translate(LOWER(...))` without requiring PostgreSQL `SUPERUSER` extensions.
**Acceptance criteria:**
- [x] `psycopg[binary]` listed in `requirements.txt` and `config/settings.py` parses `APP_MODE`, `SAAS_HOSTS`, `REQUIRE_ADMIN_APPROVAL`, and Mailjet SMTP settings cleanly.
- [x] `GTM_CONTAINER_ID` is suppressed in SaaS mode (`APP_MODE=saas`), while `APP_MODE=storefront` defaults preserve existing behavior 100%.
- [x] `UnaccentIContains.as_postgresql` compiles SQL `translate(LOWER(...))` without requiring `unaccent` extension.
**Verification:**
- [x] `.venv\Scripts\python.exe manage.py check`
- [x] `.venv\Scripts\ruff.exe check config/settings.py inventory/services/search_service.py`
**Dependencies:** None
**Files likely touched:**
- `requirements.txt`
- `config/settings.py`
- `.env.example`
- `inventory/services/search_service.py`
**Estimated scope:** Medium (4 files)

---

#### Task 224: `Organization` & `OrganizationMembership` Schema, Per-Org Constraints & Tenant #1 Backfill (`tenant-core`)
**Description:** Define `Organization` and `OrganizationMembership` (`owner`, `manager`, `assistant`) in `inventory/models.py` and add `organization` FKs to `Product`, `Pallet`, `Provider`, `IntakeBatchSession`, and `ProductStatusLog`. Replace global `unique=True` on `Pallet.number` and `Provider.name`/`slug` with per-organization `UniqueConstraint`s (`unique_org_pallet_number`, `unique_org_provider_name`, `unique_org_provider_slug`). Scope `ProductImage.image` `upload_to` via `product_image_upload_to` (`tenants/<org_id>/products/%Y/%m/<filename>`), add `ProductQuerySet.for_organization(org)`, and generate migration `0033_organization_and_tenant_scoping.py` (two-step backfill creating Tenant #1 `"Rápido Pack"` and assigning existing records + memberships). Update `inventory/services/origin_service.py` (`ensure_walkin_provider(organization=...)`) and register `OrganizationAdmin` / `OrganizationMembershipAdmin` in `inventory/admin.py`.
**Acceptance criteria:**
- [x] `Organization` and `OrganizationMembership` models created; `Product`, `Pallet`, `Provider`, and `IntakeBatchSession` have non-null `organization` FKs.
- [x] Migration `0033_organization_and_tenant_scoping.py` creates Tenant #1 (`Rápido Pack`) and backfills all existing records without data loss.
- [x] Two organizations can independently use `Pallet #1` and their own walk-in `Provider` without unique constraint collisions.
- [x] `ProductImage` saves new uploads under `tenants/<org_id>/products/%Y/%m/`.
**Verification:**
- [x] `.venv\Scripts\python.exe manage.py migrate`
- [x] `.venv\Scripts\python.exe manage.py makemigrations --check --dry-run`
- [x] `.venv\Scripts\python.exe manage.py test tests.test_models tests.test_product_origins`
**Dependencies:** Task 221, Task 223
**Files likely touched:**
- `inventory/models.py`
- `inventory/migrations/0033_organization_and_tenant_scoping.py`
- `inventory/services/origin_service.py`
- `inventory/admin.py`
**Estimated scope:** Medium (4 files)

---

#### Task 225: Tenant Context Middleware, Role Boundaries & Scoped Push/Badges (`tenant-core`)
**Description:** Add `OrganizationContextMiddleware` in `inventory/middleware.py` (registered in `config/settings.py` if needed or sharing middleware module) resolving `request.organization` and `request.org_membership` for authenticated users (blocking suspended/inactive organizations cleanly). Refactor `inventory/permissions.py` to separate `is_platform_admin(user)` (`is_superuser` / `is_staff`) from tenant `is_manager(user, organization=None)` (`owner` or `manager` membership, or legacy `managers` group), adding `@platform_admin_required`. Scope `notifications` in `inventory/context_processors.py`, `send_push_to_group` / `_get_default_badge_count` in `inventory/services/push_service.py`, and `record_product_intake` / `process_pending_intake_batches` in `inventory/services/intake_batch_service.py` strictly by `organization`.
**Acceptance criteria:**
- [x] `request.organization` resolves accurately per authenticated user; suspended/unapproved organizations are denied workspace access.
- [x] SaaS tenant owners (`is_staff=False`) pass `is_manager()` inside their workspace while failing `is_platform_admin()` and `ManagerAdminSite.has_permission()`.
- [x] Navbar unresolved clarification counts, Web Push targets, and `IntakeBatchSession` alerts never leak across organizations.
**Verification:**
- [x] `.venv\Scripts\python.exe manage.py test tests.test_auth tests.test_pwa_push tests.test_intake_batch_notifications`
- [x] `.venv\Scripts\ruff.exe check inventory/middleware.py inventory/permissions.py inventory/context_processors.py inventory/services/push_service.py inventory/services/intake_batch_service.py`
**Dependencies:** Task 224
**Files likely touched:**
- `inventory/middleware.py`
- `inventory/permissions.py`
- `inventory/context_processors.py`
- `inventory/services/push_service.py`
- `inventory/services/intake_batch_service.py`
**Estimated scope:** Medium (5 files)

---

#### Task 226: Strict View/Form Tenant Scoping & Cross-Tenant IDOR Test Suite (`tenant-core`)
**Description:** Scope all queries, `get_object_or_404` lookups, creations, and ZIP exports in `inventory/views.py` (dashboard, intake, product detail/edit/delete/restore/permanent-delete, image upload/delete/edit/reorder, clarifications, marketplace links, pallets, providers) and uniqueness/queryset checks in `inventory/forms.py` strictly to `request.organization` (returning `404` on cross-tenant PKs). Create `tests/test_tenant_isolation.py` testing cross-tenant IDOR prevention across every endpoint, search scoping, ZIP export, Web Push/badge isolation, Tenant #1 backfill integrity, and PostgreSQL `UnaccentIContains.as_postgresql` SQL generation.
**Acceptance criteria:**
- [x] Every workspace view and form in `inventory/views.py` and `inventory/forms.py` scopes strictly to `request.organization`.
- [x] Cross-tenant GET/POST requests to another org's products, images, clarifications, pallets, providers, or ZIP downloads return `404`.
- [x] `tests/test_tenant_isolation.py` passes 100%.
**Verification:**
- [x] `.venv\Scripts\python.exe manage.py test tests.test_tenant_isolation`
- [x] `.venv\Scripts\ruff.exe check inventory/views.py inventory/forms.py tests/test_tenant_isolation.py`
**Dependencies:** Task 225
**Files likely touched:**
- `inventory/views.py`
- `inventory/forms.py`
- `tests/test_tenant_isolation.py`
**Estimated scope:** Medium (3 files)

---

### Checkpoint 60A: Prompt Firewall & Multi-Tenant Core Verified
- [x] Prompt-injection firewall, native `system_instruction`, and non-overridable Stage 1 compliance pass `tests/test_prompt_firewall.py`.
- [x] Multi-tenant schema, Tenant #1 backfill, role separation, scoped notifications/push, and cross-tenant IDOR defenses pass `tests/test_tenant_isolation.py`.
- [x] Existing storefront and inventory regression suites pass (`manage.py test`, `manage.py check`, `ruff check .`).

---

### Sub-Phase 60B: Entitlements Engine, Parameterized AI Credits & SaaS Identity

#### Task 227: Entitlements Models, Parameterized `AICreditLedger`, Seed Command & Service (`entitlements-credits`)
**Description:** Add `Plan`, Stripe-ready `Subscription` (nullable `stripe_customer_id`, `stripe_subscription_id`, `stripe_price_id`, `billing_provider`, `status`, `current_period_start`, `current_period_end`, `ai_credits_balance`, `ai_credits_used_period`), `OrganizationFeatureOverride`, `AICreditLedger`, and `FeatureDemandEvent` in `inventory/models.py` with migration `0034_plans_subscriptions_and_credits.py` (seeding `free-trial` [`max_active_products=50`, `monthly_ai_credits=100`, `credit_weights={"intake_identify": 1, "copywriting": 1, "verify_compliance": 1, "web_search_research": 3}`], `solo-pro`, `shop-team`, and `unlimited` linked to Tenant #1). Create `inventory/management/commands/seed_saas_plans.py` and `inventory/services/entitlements_service.py` implementing `has_feature`, `get_limit`, `get_action_credit_cost`, `check_product_quota`, `consume_credits` (`select_for_update` + `F()`), `refund_credits`, `grant_credits`, and `get_entitlement_snapshot`. Add model/service unit tests in `tests/test_entitlements_credits.py`.
**Acceptance criteria:**
- [x] Migration `0034_plans_subscriptions_and_credits.py` creates all 5 models and assigns Tenant #1 to `unlimited` plan.
- [x] Base `free-trial` plan enforces `50` active products and `100` parameterized AI credits (`1` intake, `1` copywriting, `1` compliance, `3` web search), overridable via `OrganizationFeatureOverride`.
- [x] `consume_credits()` and `refund_credits()` update `Subscription.ai_credits_balance` atomically and append immutable `AICreditLedger` entries.
**Verification:**
- [x] `.venv\Scripts\python.exe manage.py migrate`
- [x] `.venv\Scripts\python.exe manage.py seed_saas_plans`
- [x] `.venv\Scripts\python.exe manage.py test tests.test_entitlements_credits`
**Dependencies:** Task 224
**Files likely touched:**
- `inventory/models.py`
- `inventory/migrations/0034_plans_subscriptions_and_credits.py`
- `inventory/services/entitlements_service.py`
- `inventory/management/commands/seed_saas_plans.py`
- `tests/test_entitlements_credits.py`
**Estimated scope:** Medium (5 files)

---

#### Task 228: Server-Side Quota, Burst Rate-Limit & AI Credit Enforcement Across Views (`entitlements-credits`)
**Description:** Enforce `check_product_quota` on product intake creation and product restore (`is_deleted=False, is_sold=False`), burst rate-limiting + atomic `consume_credits` (with automatic `refund_credits` on `AIServiceError`) in `intake_identify_view`, `generate_ai_view` (requiring `ai_web_search` and charging `web_search_research` weight when `use_web_search=True`), and `product_verify_compliance_view` (requiring `ai_policy_analyzer`). Strip MSRP/resale estimates when `ai_pricing` is `False`, gate `/pallets/` and origin creation on `inventory_pallets`, gate `marketplace_sync` clearance/UI flags cleanly, and expose `org_entitlements` in `inventory/context_processors.py`. Expand `tests/test_entitlements_credits.py` with view-level enforcement, quota boundary (`50` active products ignoring sold/erased), and credit rollback tests.
**Acceptance criteria:**
- [x] Reaching `max_active_products` blocks creating/restoring a 51st active product (`sold` and `erased` products do not count toward the cap).
- [x] Exhausted AI credits or disabled feature flags return clear HTTP `402`/`403` responses without invoking Gemini.
- [x] Failed Gemini API calls (`AIServiceError`) automatically refund deducted credits to `Subscription.ai_credits_balance`.
- [x] `org_entitlements` (flags, limits, remaining credits, active product count) is available in templates.
**Verification:**
- [x] `.venv\Scripts\python.exe manage.py test tests.test_entitlements_credits`
- [x] `.venv\Scripts\ruff.exe check inventory/views.py inventory/context_processors.py tests/test_entitlements_credits.py`
**Dependencies:** Task 226, Task 227
**Files likely touched:**
- `inventory/views.py`
- `inventory/context_processors.py`
- `tests/test_entitlements_credits.py`
**Estimated scope:** Medium (3 files)

---

#### Task 229: `APP_MODE=saas` URL Routing, Registration, Mailjet Verification & Password Reset (`saas-identity`)
**Description:** Create `config/urls_saas.py` (used by `config/urls.py` when `APP_MODE=saas`, omitting all `storefront/` routes so `/tienda/`, `/como-comprar/`, `/go/whatsapp/` return `404` and `GET /` serves `saas_landing_view` with `HTTP 200 OK`). Implement `SaaSRegistrationForm` in `inventory/forms.py` (Turnstile-validated, unique email, workspace name, password) and views in `inventory/views_saas.py` (`saas_landing_view`, `register_view`, `verify_email_pending_view`, `verify_email_confirm_view`, `verify_email_resend_view`, plus Django password reset views) wired into `inventory/urls.py`. Provision each new verified registrant with `is_staff=False`, a 1-seat `Organization` (`approval_status='pending'` when `REQUIRE_ADMIN_APPROVAL=True`), `OrganizationMembership(role='owner')`, default `free-trial` `Subscription`, and default walk-in `Provider`, sending verification links via Django's Mailjet SMTP backend.
**Acceptance criteria:**
- [x] When `APP_MODE=saas`, `GET /` returns `200 OK` with SaaS landing content and `/tienda/` returns `404`.
- [x] `/register/` validates Turnstile, creates an unverified user (`is_active=False`, `is_staff=False`), sends a signed Mailjet verification email, and provisions `Organization` + `Subscription` + `Provider`.
- [x] Clicking `/verify-email/<uidb64>/<token>/` activates the user (respecting `REQUIRE_ADMIN_APPROVAL`) and allows login; password reset views complete end-to-end.
**Verification:**
- [x] `.venv\Scripts\python.exe manage.py check`
- [x] `.venv\Scripts\ruff.exe check config/urls.py config/urls_saas.py inventory/urls.py inventory/forms.py inventory/views_saas.py`
**Dependencies:** Task 223, Task 227
**Files likely touched:**
- `config/urls.py`
- `config/urls_saas.py`
- `inventory/urls.py`
- `inventory/forms.py`
- `inventory/views_saas.py`
**Estimated scope:** Medium (5 files)

---

#### Task 230: Bilingual SaaS Landing & Auth Templates + `tests/test_saas_auth.py` (`saas-identity`)
**Description:** Consult `gemini-frontend-design` and `modern-web-guidance` skills, then build responsive, OPPO A74-safe (`360×800` & `320×711`, `text-base sm:text-sm` inputs, zero horizontal overflow) templates under `inventory/templates/saas/` (`landing.html`, `register.html`, `verify_email_pending.html`, `password_reset.html` + reset flow templates). Build `tests/test_saas_auth.py` testing `APP_MODE=saas` vs `APP_MODE=storefront` routing, registration + Turnstile validation, Mailjet outbox email verification & resend, password reset, `REQUIRE_ADMIN_APPROVAL`, and `403`/redirect isolation keeping SaaS Owners out of `/admin/` and `/platform-admin/`.
**Acceptance criteria:**
- [x] Bilingual SaaS landing page and auth screens render cleanly without horizontal overflow down to `320×711` and suppress Rápido Pack store GTM/address/storefront links.
- [x] `tests/test_saas_auth.py` verifies `APP_MODE` routing, Mailjet verification emails, password reset, approval toggle, and `/admin/` isolation.
**Verification:**
- [x] `.venv\Scripts\python.exe manage.py test tests.test_saas_auth tests.test_storefront`
- [x] `.venv\Scripts\ruff.exe check tests/test_saas_auth.py`
**Dependencies:** Task 229
**Files likely touched:**
- `inventory/templates/saas/landing.html`
- `inventory/templates/saas/register.html`
- `inventory/templates/saas/verify_email_pending.html`
- `inventory/templates/saas/password_reset.html`
- `tests/test_saas_auth.py`
**Estimated scope:** Medium (5 files)

---

### Checkpoint 60B: Entitlements, Credits & SaaS Identity Verified
- [x] Base `50` active product quota and parameterized atomic AI credit ledger pass `tests/test_entitlements_credits.py`.
- [x] `APP_MODE=saas` domain isolation, registration, Mailjet verification, password reset, and `/admin/` separation pass `tests/test_saas_auth.py`.
- [x] `APP_MODE=storefront` (`tests/test_storefront.py`) remains 100% green.

---

### Sub-Phase 60C: Visible Paywall Telemetry, Platform Superadmin Dashboard & Release Gate

#### Task 231: Visible Locked-Feature UI, Credit Badges & `FeatureDemandEvent` Telemetry (`superadmin-paywall`)
**Description:** Add `feature_demand_interest_view` (`POST /api/features/<slug:feature_key>/interest/`) in `inventory/views_saas.py` recording `FeatureDemandEvent(organization, user, feature_key, source_view)` and returning JSON for the paywall modal. Update `inventory/templates/inventory/base.html`, `intake.html`, `product_detail.html`, and `dashboard.html` to: (1) display live AI Credits (`⚡ X / Y`) and Active Products (`📦 A / B`) pills; (2) hide physical storefront links and `GTM_CONTAINER_ID` when `IS_SAAS_MODE=True`; (3) render visible `🔒 Pro` locked affordances on `ai_pricing`, `ai_web_search`, `ai_policy_analyzer`, and `inventory_pallets` that log demand and open accessible `#featurePaywallModal` (`role="dialog"`, no `alert()`/`confirm()`).
**Acceptance criteria:**
- [x] Clicking any locked feature affordance records a `FeatureDemandEvent` row and opens `#featurePaywallModal` cleanly across desktop and mobile (`360×800` & `320×711`).
- [x] Credit balance and active product usage pills reflect real-time organization state; `base.html` suppresses storefront links in SaaS mode.
- [x] Existing PWA/dashboard/intake workflows remain non-blocking and accessible.
**Verification:**
- [x] `.venv\Scripts\python.exe manage.py check`
- [x] `.venv\Scripts\python.exe manage.py test tests.test_entitlements_credits tests.test_pwa_push tests.test_dashboard`
**Dependencies:** Task 228, Task 230
**Files likely touched:**
- `inventory/views_saas.py`
- `inventory/templates/inventory/base.html`
- `inventory/templates/inventory/intake.html`
- `inventory/templates/inventory/product_detail.html`
- `inventory/templates/inventory/dashboard.html`
**Estimated scope:** Medium (5 files)

---

#### Task 232: Platform Superadmin Control Plane (`/platform-admin/`) & Tests (`superadmin-paywall`)
**Description:** Build `inventory/views_platform_admin.py`, register routes in `inventory/urls.py` (`/platform-admin/`, `/platform-admin/organizations/<int:org_id>/`, and POST actions for `update-entitlements`, `members/add`, `status`, and `purge`), and create responsive templates `inventory/templates/platform_admin/dashboard.html` and `organization_detail.html` (using `{% load l10n %}` + `|unlocalize` on numeric inputs, `text-base sm:text-sm`, and `role="dialog"` delete confirmation). Provide full visibility and live controls over tenants/users, active product counts, AI credit burn, plan assignment, boolean feature flag toggles, parameterized `monthly_ai_credits_override` / `max_active_products_override` / `credit_weights_override`, manual bonus credit grants (`AICreditLedger`), pilot shop Assistant creation/attachment, `FeatureDemandEvent` demand ranking, `PromptAbuseLog` inspection, account approval/suspension, and tenant + OCI media purge. Build `tests/test_platform_admin.py` covering `@platform_admin_required` (`403` for SaaS owners), overrides, credit grants, pilot assistant provisioning, demand ranking, and tenant purge.
**Acceptance criteria:**
- [x] `/platform-admin/` is strictly inaccessible (`403`) to Tenant Owners and Assistants and accessible to Platform Superadmins.
- [x] Superadmin can adjust parameterized AI credit allowances, grant/deduct credits, override `max_active_products` and credit weights, toggle feature flags, approve/suspend orgs, and attach Assistant seats for pilot shops.
- [x] `FeatureDemandEvent` leaderboard and `PromptAbuseLog` feed render accurate real-time data, and tenant purge deletes OCI objects safely.
- [x] `tests/test_platform_admin.py` passes 100%.
**Verification:**
- [x] `.venv\Scripts\python.exe manage.py test tests.test_platform_admin`
- [x] `.venv\Scripts\ruff.exe check inventory/views_platform_admin.py inventory/urls.py tests/test_platform_admin.py`
**Dependencies:** Task 222, Task 228, Task 231
**Files likely touched:**
- `inventory/views_platform_admin.py`
- `inventory/urls.py`
- `inventory/templates/platform_admin/dashboard.html`
- `inventory/templates/platform_admin/organization_detail.html`
- `tests/test_platform_admin.py`
**Estimated scope:** Medium (5 files)

---

#### Task 233: Bilingual ES/EN Translations, Changelog & Post-Implementation Audit (`superadmin-paywall`)
**Description:** Add Spanish and English message catalog entries in `locale/es/LC_MESSAGES/django.po` and `locale/en/LC_MESSAGES/django.po` for all new SaaS landing, registration, verification, paywall, AI credit, prompt firewall, and `/platform-admin/` strings; compile `.mo` catalogs with `manage.py compile_locales`. Update `CHANGELOG.md` under `## [Unreleased]` and check off `tasks/todo.md`. Run the full zero-failure quality gate (`ruff check .`, `manage.py check`, `manage.py compile_locales`, full `manage.py test`), then execute `.agents/skills/post-impl-audit/SKILL.md` (Tier 1 fresh `code-reviewer` subagent + Tier 2 live `browser` viewport audit across Desktop, `390×844`, `360×800`, `320×711` in EN and ES).
**Acceptance criteria:**
- [x] All user-facing strings translated in ES/EN and compiled cleanly (`compile_locales`) with zero fuzzy/missing regressions.
- [x] `CHANGELOG.md` updated and `tasks/todo.md` tasks checked off.
- [x] Full automated test suite (`manage.py test`), `manage.py check`, and `ruff check .` pass with 0 failures/warnings.
- [x] Post-implementation audit (Tier 1 + Tier 2 live browser critique across Desktop, `390×844`, `360×800`, `320×711`) passes and all Critical/Required/Must-fix findings are resolved.
**Verification:**
- [x] `.venv\Scripts\python.exe manage.py compile_locales`
- [x] `.venv\Scripts\ruff.exe check .`
- [x] `.venv\Scripts\python.exe manage.py check`
- [x] `.venv\Scripts\python.exe manage.py test`
**Dependencies:** Task 232
**Files likely touched:**
- `locale/es/LC_MESSAGES/django.po`
- `locale/es/LC_MESSAGES/django.mo`
- `locale/en/LC_MESSAGES/django.po`
- `CHANGELOG.md`
- `tasks/todo.md`
**Estimated scope:** Medium (5 files)

---

### Checkpoint 60: Phase 60 Complete, Post-Implementation Audit & Merge Readiness Packet
- [x] `.venv\Scripts\ruff.exe check .` passes with 0 errors/warnings.
- [x] `.venv\Scripts\python.exe manage.py check` passes with 0 issues.
- [x] `.venv\Scripts\python.exe manage.py compile_locales` succeeds cleanly.
- [x] `.venv\Scripts\python.exe manage.py test` passes 100% (including all 5 new SaaS test suites + all existing `storefront` and `inventory` suites).
- [x] Mandatory Post-Implementation Audit (`.agents/skills/post-impl-audit/SKILL.md` Tier 1 + Tier 2 live browser critique on Desktop, `390×844`, `360×800`, `320×711`) completed with Merge Readiness Packet presented.
- [ ] User approval requested before merging `saas_feature_flags_mvp` into `master`.

---

### Sub-Phase 60D: SaaS Plan Management & Dynamic Landing (`saas-plan-management`)

#### Task 234: Domain Schema (`Plan`), Migration `0035`, Core Fixes & `plan_service.py` (`saas-plan-management`)
**Description:** Add `name_es`, `description_es`, `is_public`, and `display_order` + `get_localized_name()`/`get_localized_description()` on `Plan`; create data+schema migration `0035_plan_management_fields.py`; fix `seed_default_plans(reset=False)` and `get_default_plan()` in `entitlements_service.py` + `--reset` option on `seed_saas_plans`; implement `inventory/services/plan_service.py` with full validation, force-migration on disable (preserving balance by default, optional `sync_credits` logged to `AICreditLedger`), `is_default` promotion, cloning, and hard guardrails; update `PlanAdmin`.
**Acceptance criteria:**
- [x] `Plan` stores ES/EN names & descriptions, `is_public`, and `display_order`.
- [x] `seed_default_plans()` is non-clobbering unless `reset=True`; `solo-pro` and `shop-team` seed as `is_active=False, is_public=False`.
- [x] `get_default_plan()` honors `is_default=True, is_active=True` first.
- [x] `plan_service` enforces forced migration on disable and blocks invalid/last-active/unlimited mutations.
**Verification:**
- [x] `C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\python.exe manage.py migrate`
- [x] `C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\python.exe manage.py check`

---

#### Task 235: Superadmin Plan Views, Landing Context, Templates & OPPO A74 UI (`saas-plan-management`)
**Description:** Build `inventory/views_platform_plans.py` and wire 7 `@platform_admin_required` routes in `inventory/urls.py`; update `platform_admin_org_detail_view` plan selector; update `saas_landing_view` and `saas/landing.html` for live `default_plan` hero card + centered adaptive `1/2/3+`-col localized plan grid; build `platform_admin/plans_list.html` (with native `<dialog id="disablePlanModal">`) and `plan_form.html` (`|unlocalize`, `text-base sm:text-sm`, 7 feature flag toggles, 4 credit weights) and add navigation link on `platform_admin/dashboard.html` & `organization_detail.html`.
**Acceptance criteria:**
- [x] All 7 `/platform-admin/plans/...` routes return `403` to non-superadmins and work cleanly for Platform Superadmins without raw JSON.
- [x] `saas/landing.html` shows only `is_active=True, is_public=True, is_unlimited=False` plans in adaptive layout with live hero limits.
- [x] All new templates maintain zero horizontal overflow at `360×800` and `320×711`.

---

#### Task 236: Plan Management Tests, ES/EN Locales, Changelog & Post-Impl Audit (`saas-plan-management`)
**Description:** Update `tests/test_platform_admin.py` for phased `solo-pro` launch defaults, build comprehensive `tests/test_plan_management.py`, translate all new strings in `locale/es/LC_MESSAGES/django.po`, compile locales (`compile_locales`), update `CHANGELOG.md`, pass full CLI quality gate (`ruff`, `check`, `compile_locales`, `makemigrations --check --dry-run`, `test`), and pass Tier 1 (`code-reviewer`) + Tier 2 (live `browser` across 4 viewports) post-implementation audits.
**Acceptance criteria:**
- [x] All automated CLI quality gates pass 100%.
- [x] Tier 1 fresh `code-reviewer` and Tier 2 live `browser` audits pass with all Critical/Required/Must-fix items resolved.
- [ ] Step 6 Merge Readiness Packet presented for user merge approval.

---

### Sub-Phase 60E: Wallapop-Focused SaaS Landing Funnel, Inline Signup & Meta Pixel (`saas-landing-redesign`)

#### Task 237: Monthly Volume Tier Schema, Migration `0036`, Frictionless Form & Meta Pixel Context
**Description:** Document `META_PIXEL_ID` in `.env.example`, parse & numeric-validate `META_PIXEL_ID` in `config/settings.py` and `inventory/context_processors.py` (`saas_context()`, `APP_MODE=saas` only), add `MonthlyVolumeTier` + `Organization.monthly_volume_tier` (`migration 0036`) + `OrganizationAdmin` filters, make `SaaSRegistrationForm.workspace_name` optional + add optional `monthly_volume_tier`, update `register_view` & `verify_email_pending_view` for `source=landing` error preservation and one-shot `fire_meta_complete_registration` session handling.
**Acceptance criteria:**
- [x] `Organization.monthly_volume_tier` accepts `""`, `less_than_15`, `15_to_50`, and `more_than_50` and migrates cleanly (`0036`).
- [x] Inline signup without `workspace_name` provisions `Organization` using `full_name` fallback and stores `monthly_volume_tier`.
- [x] `META_PIXEL_ID` ignores non-numeric values and returns `""` whenever `IS_SAAS_MODE=False`.
- [x] `fire_meta_complete_registration` session flag fires once on `/verify-email/pending/` and clears on refresh.

---

#### Task 238: Meta Pixel Partial, Platform Admin Lead Badges & 7-Section Landing Funnel UI
**Description:** Build `saas/_meta_pixel.html` and include in `landing.html`, `register.html`, and `verify_email_pending.html`; update `register.html` with optional `monthly_volume_tier` & optional workspace note; surface `monthly_volume_tier` badges in `platform_admin/dashboard.html` and `organization_detail.html`; redesign `saas/landing.html` with Hero + interactive HTML/CSS dual-tab smartphone mockup, 3 Benefits, 3-step *Cómo funciona* (`De tu móvil a Wallapop`), Future Vision (*especiales de lanzamiento*), dynamic Phase 60D Plans grid, `#registro` inline signup form, and 3 sharpened FAQs.
**Acceptance criteria:**
- [x] All 7 directive sections + Phase 60D dynamic Plans render cleanly with zero horizontal overflow down to `320×711` and `360×800`.
- [x] `#heroPhoneMockup` switches cleanly between Inventory Panel and AI Listing tabs with accessible ARIA tab attributes.
- [x] `/platform-admin/` displays tenant monthly product volume lead qualification tiers.

---

#### Task 239: ES/EN Directive Translations, Regression Tests, Changelog & Tier 1/2 Audit
**Description:** Translate all Phase 60E strings in `locale/es/LC_MESSAGES/django.po` (honoring exact Spanish PDF directive copy & handwritten annotations) and `locale/en/LC_MESSAGES/django.po`, compile via `compile_locales`, expand `tests/test_saas_auth.py` and `tests/test_platform_admin.py`, update `CHANGELOG.md`, pass all 5 CLI quality gates (`ruff`, `check`, `compile_locales`, `makemigrations --check`, `test`), and pass Tier 1 (`code-reviewer`) + Tier 2 (`browser` across 4 viewports) post-implementation audits.
**Acceptance criteria:**
- [x] All ES/EN translations compile cleanly (`manage.py compile_locales`).
- [x] All CLI quality gates pass 100% (`ruff`, `check`, `compile_locales`, `makemigrations --check`, full `manage.py test`).
- [x] Tier 1 fresh `code-reviewer` and Tier 2 live `browser` (`1440×900`, `390×844`, `360×800`, `320×711`) pass with all Required/Must-fix items resolved.
- [ ] Step 6 Merge Readiness Packet presented for user approval before merging into `master`.


---

## Sub-Phase 60F: Rápido Pack Brand Identity, Logos, Favicons & Unified Color Palette (`saas_feature_flags_mvp`)

#### Task 240: Transparent Brand Logos, Favicon/PWA Suite & Manifest Update
**Description:** Generate transparent RGBA UI logos (`logo-mark.png`, `logo-full.png`) and regenerate the complete favicon & PWA icon suite (`favicon.ico`, `favicon-32x32.png`, `apple-touch-icon.png`, `icon-192.png`, `icon-512.png`) from uploaded artwork using Pillow corner flood-fill + anti-alias edge feathering; visually inspect PNG outputs; update `manifest_view` (`inventory/views.py`), `sw.js`, and `dashboard.html` PWA title.
**Acceptance criteria:**
- [x] All 7 asset files exist under `inventory/static/inventory/img/` & `icons/` with verified dimensions and transparent UI logo backgrounds.
- [x] `/manifest.json` serves `theme_color="#0D1B3E"`, `background_color="#F7FAFC"`, `short_name="Rápido Pack"`.

---

#### Task 241: SaaS Landing, Base Navbar & Auth Screens Brand Rollout
**Description:** Wire favicons, `theme-color="#0D1B3E"`, `Plus Jakarta Sans`, Tailwind brand tokens, responsive Rápido Pack logos, and official Navy/Turquoise/Mint/Neutral palette across `saas/landing.html` (including dark `#0D1B3E` footer with white-pill logo + smartphone mockup), `inventory/base.html` (responsive full/mark navbar + updated JS push button state), `registration/login.html`, `saas/register.html`, `verify_email_pending.html`, `password_reset*.html`, and `inventory/forms.py`.
**Acceptance criteria:**
- [x] Every primary Mint CTA (`#3FE8A3`) uses `#0D1B3E` Navy text with zero contrast failures or `transition-all`.
- [x] Navbar stays single-line on `1024×768`+ and never overflows on `320×711` / `360×800`.

---

#### Task 242: Internal Workspace, Platform Admin & Django Admin Palette Rollout
**Description:** Apply Navy/Turquoise/Mint/Neutral tokens across `dashboard.html`, `intake.html`, `product_detail.html`, `pallets.html`, `pallet_edit.html`, `provider_edit.html`, `entitlement_denied.html`, `platform_admin/*.html`, `admin/base_site.html`, `admin/login.html`, and `inventory/admin.py` (`ManagerAdminSite` headers), preserving `|unlocalize`, `text-base sm:text-sm`, semantic amber/rose/sky operational status badges, and 100% `storefront/` isolation.
**Acceptance criteria:**
- [x] All 22 in-scope templates follow the unified Rápido Pack visual identity.
- [x] `git diff --name-only storefront/` is empty.

---

#### Task 243: Brand Identity Tests, Translations, Changelog & Tier 1/2 Audit
**Description:** Update affected existing test assertions (`test_pwa_push.py`, `test_views.py`, `test_admin_user_management.py`), add `tests/test_brand_identity.py`, update `django.po` + compile `.mo`, update `CHANGELOG.md`, run all 5 CLI quality gates (`ruff`, `check`, `compile_locales`, `makemigrations --check`, `test`), and pass Tier 1 (`code-reviewer`) + Tier 2 (`browser` across `1440×900`, `1024×768`, `390×844`, `360×800`, `320×711`) post-implementation audits.
**Acceptance criteria:**
- [x] All CLI quality gates pass 100% (`0` errors).
- [x] Tier 1 fresh `code-reviewer` and Tier 2 live `browser` audit pass with all Required/Must-fix findings resolved.
- [ ] Step 6 Merge Readiness Packet presented for user approval before merging into `master`.

---

## Sub-Phase 60G: SaaS Landing Revamp (Direction B) & Legal Trust Pages (`saas_feature_flags_mvp`)

#### Task 244: Legal Metadata Env Settings, Context Processor, Routes & Bilingual Templates
**Description:** Configure `SAAS_SUPPORT_EMAIL`, `SAAS_LEGAL_ENTITY`, `SAAS_LEGAL_TAX_ID`, and `SAAS_LEGAL_ADDRESS` in `config/settings.py` and `.env.example`, expose them with `SAAS_DOMAIN` in `saas_context()`, implement `_require_saas_mode()`-guarded `saas_privacy_view` & `saas_terms_view` in `inventory/views_saas.py` mounted at `/privacy/` and `/terms/` in `config/urls_saas.py`, and author responsive bilingual `saas/privacy.html` and `saas/terms.html` templates disclosing Mailjet, Gemini, Turnstile, storage, Meta Pixel, RGPD rights, and non-affiliation with Wallapop S.L./Vinted.
**Acceptance criteria:**
- [x] `/privacy/` and `/terms/` return HTTP `200` in ES and EN when `APP_MODE=saas` and HTTP `404` when `APP_MODE=storefront`.
- [x] Env overrides for legal entity, NIF/CIF, address, and support email render cleanly without placeholders.

---

#### Task 245: Direction B SaaS Landing Revamp & Signup RGPD Notice
**Description:** Rebuild `inventory/templates/saas/landing.html` cleanly into Direction B's 6 alternating bands (single-row mobile header with `logo-mark.png` `< sm`, Hero with interactive Before→After `#tabMockupAi` mockup, 3-step visual workflow tour deleting duplicate Benefits, `#0D1B3E` unified 3-pill Volume & Capability switcher `#volumeGrowthSection`, 3-column active + non-priced *Próximamente* preview tiers + credit explainer preserving Phase 60D DB plan behavior, `#registro` inline form + RGPD links, 5 collapsed sharp FAQs, and clean legal/support footer without `"Staging"` jargon) and add the RGPD legal links to `inventory/templates/saas/register.html`.
**Acceptance criteria:**
- [x] Single-row sticky header fits without wrapping at `320×711` and `360×800`; all 6 bands have zero horizontal overflow.
- [x] `#heroPhoneMockup` tabs and `#volumeGrowthSection` 3-pill selector switch states cleanly via accessible ARIA attributes without `transition-all` or `#3FE8A3` on white text.
- [x] `Solo Pro` / `Shop & Team` DB private-plan checks and `0`-plan fallback in `tests/test_plan_management.py` stay green.

---

#### Task 246: Phase 60G Translations, Regression Tests, Changelog & Full CLI Gates
**Description:** Translate all Phase 60G ES/EN strings in `locale/es/LC_MESSAGES/django.po` and `locale/en/LC_MESSAGES/django.po`, compile with `manage.py compile_locales`, extend `tests/test_saas_auth.py` with Direction B & `/privacy/` + `/terms/` assertions (including `storefront/` isolation), update `CHANGELOG.md`, and run all 5 CLI quality gates (`ruff`, `check`, `compile_locales`, `makemigrations --check --dry-run`, full `manage.py test`).
**Acceptance criteria:**
- [x] All ES/EN strings compile cleanly with `compile_locales`.
- [x] All 5 CLI quality gates pass 100% with zero warnings or migration diffs.

---

#### Task 247: Post-Implementation Audit (Tier 1 & Tier 2) & Merge Readiness Packet
**Description:** Pass Tier 1 (`code-reviewer` fusing `code-review-and-quality` + `ponytail-review`) and Tier 2 (live `browser` audit across `1440×900`, `1024×768`, `390×844`, `360×800`, and `320×711` on `/`, `/privacy/`, `/terms/`, `/register/`) audits, resolve any Critical/Required/Must-fix findings, clean up daemon server/stray files, confirm zero `storefront/` diff, and present the Step 6 Merge Readiness Packet for user merge approval.
**Acceptance criteria:**
- [x] Tier 1 fresh `code-reviewer` and Tier 2 live `browser` audit pass cleanly.
- [ ] Step 6 Merge Readiness Packet presented to user before merging into `master`.

---

## Sub-Phase 60H: Plan-Gated Notifications & Subscriber Account Dashboard (`saas_feature_flags_mvp`)

#### Task 248: Schema & Migration `0037` (`push_notifications` Flag & `UserProfile`)
**Description:** Append `"push_notifications"` to `CANONICAL_FEATURE_FLAGS`, add `validate_optional_phone`, `UserProfile` (`phone`, `pending_email`, `pending_email_requested_at`, `updated_at`), and `get_or_create_user_profile(user)` in `inventory/models.py`, update `DEFAULT_PLANS_SPEC` & `FEATURE_FLAG_META`, and create Migration `0037` with idempotent `Plan.feature_flags` backfill.
**Acceptance criteria:**
- [x] `push_notifications` defaults `False` on `free-trial` and `solo-pro`, `True` on `shop-team` and `unlimited`.
- [x] `UserProfile` migrates cleanly with `makemigrations --check --dry-run` passing and `validate_optional_phone` enforcing `7–15` digits when non-empty.

---

#### Task 249: Module `plan-notifications` (API, Dispatcher & Navbar Hiding)
**Description:** Enforce `has_feature(org, "push_notifications")` in `push_subscribe_view` and `push_test_view` (`403 Forbidden`), keep `push_unsubscribe_view` open, short-circuit `send_push_to_user`, `send_push_to_group`, `send_out_of_sync_notification`, and `process_intake_batches` for unentitled tenants, expose `push_feature_enabled` in `pwa_push`, and hide desktop/mobile navbar push buttons cleanly in `base.html`.
**Acceptance criteria:**
- [x] Disabled plans hide `#push-toggle-btn`, `#push-test-btn`, and mobile drawer push controls completely (zero paywall clutter) and receive `403` on `/api/push/subscribe/` & `/api/push/test/`.
- [x] `/platform-admin/plans/` & `/platform-admin/organizations/<id>/` toggle `push_notifications` cleanly without raw JSON.

---

#### Task 250: Module `subscriber-account` (`/account/` Dashboard, Email Verification & User Phone)
**Description:** Implement `AccountProfileForm`, `AccountPasswordForm`, `AccountEmailChangeForm`, and optional `phone` on `SaaSRegistrationForm` in `inventory/forms.py`; build `inventory/views_account.py` + 7 `/account/` routes in `inventory/urls.py`; author OPPO A74-safe `inventory/templates/inventory/account.html`; wire desktop & mobile navbar links in `base.html`; persist optional `phone` on `saas/register.html` / `register_view` (landing `#registro` unchanged); and expose `phone` in `CustomUserAdmin` and `/platform-admin/organizations/<id>/`.
**Acceptance criteria:**
- [x] `/account/` shows workspace/plan/quota/credits/enabled features and supports Profile+Phone updates, Password change (`update_session_auth_hash`), and verified 24h signed Email change with Resend/Cancel and synced email usernames.
- [x] Optional `phone` is editable on `/account/`, `/register/`, Django Admin, and `/platform-admin/organizations/<id>/`, with zero horizontal overflow at `320×711` / `360×800`.

---

#### Task 251: Phase 60H Translations, Regression Suites, Changelog & Full CLI Gates
**Description:** Add all ES/EN translations in `locale/` and compile via `compile_locales`, create `tests/test_plan_notifications.py` and `tests/test_subscriber_account.py`, update `CHANGELOG.md`, and pass all 5 CLI quality gates (`ruff`, `check`, `compile_locales`, `makemigrations --check --dry-run`, full `manage.py test`).
**Acceptance criteria:**
- [x] Zero untranslated Phase 60H UI strings across ES and EN.
- [x] All 5 CLI quality gates pass 100% with zero warnings or failures and zero `storefront/` diffs.

---

#### Task 252: Post-Implementation Audit (Tier 1 & Tier 2) & Merge Readiness Packet
**Description:** Run Tier 1 (`code-reviewer`) and Tier 2 (live `browser` across `1440×900`, `1024×768`, `390×844`, `360×800`, `320×711` on `/dashboard/`, `/account/`, `/register/`, `/platform-admin/`) audits, resolve findings, delete disposable test accounts/orgs and daemon server, verify `storefront/` untouched, and deliver the Step 6 Merge Readiness Packet.
**Acceptance criteria:**
- [x] Tier 1 fresh `code-reviewer` and Tier 2 live `browser` audit pass with all Critical/Required findings fixed.
- [ ] Step 6 Merge Readiness Packet presented for user approval before merging into `master`.

---

## Sub-Phase 60I: Turnstile Auth Hardening & Superadmin User Credentials (`saas_feature_flags_mvp`)

#### Task 253: Module `turnstile-auth-hardening` Backend, Check & Status
**Description:** Add `TURNSTILE_ENV_REQUESTED` in `config/settings.py`, `expected_action` verification & `get_turnstile_config_status()` in `inventory/services/turnstile_service.py`, `inventory.W001` system check in `inventory/checks.py` + `inventory/apps.py`, `TURNSTILE_LANGUAGE` in `context_processors.py` + `admin.py`, `TurnstilePasswordResetForm` in `inventory/forms.py`, and Turnstile enforcement in `verify_email_resend_view` (`inventory/views_saas.py`) + `CustomPasswordResetView`.
**Acceptance criteria:**
- [x] `verify_turnstile_token` rejects mismatched Cloudflare `action` payloads while keeping official dummy keys functional.
- [x] `manage.py check` raises `inventory.W001` when `TURNSTILE_ENABLED` env is truthy with blank keys, and `/password-reset/` + `/verify-email/resend/` enforce Turnstile cleanly.

---

#### Task 254: Module `turnstile-auth-hardening` Templates & Control Plane Visibility
**Description:** Extract shared responsive `inventory/templates/inventory/_turnstile_widget.html` (`data-action`, `data-language`, `data-size="flexible"`, narrow-mobile safe), wire across `registration/login.html`, `admin/login.html`, `saas/register.html`, `saas/landing.html`, `saas/password_reset.html`, and `saas/verify_email_pending.html` (preserving submitted `username`/`email` on error re-render), and surface read-only Turnstile status on `platform_admin/dashboard.html`.
**Acceptance criteria:**
- [x] All 5 auth forms render localized responsive Turnstile widgets with zero horizontal overflow at `320×711` / `360×800`.
- [x] `/login/` and `/password-reset/` retain user-entered identifier on Turnstile error re-render.

---

#### Task 255: Module `superadmin-user-credentials` Service, Platform Admin & Django Admin
**Description:** Implement `inventory/services/user_credentials_service.py` (`admin_update_user_email`, `admin_set_user_password`), add org-scoped superadmin-only endpoints (`platform_admin_update_member_email_view`, `platform_admin_set_member_password_view`) in `inventory/views_platform_admin.py` + `inventory/urls.py`, add per-member `<details>` controls in `platform_admin/organization_detail.html`, and sync `username` + `UserProfile.pending_email` on email edits in `CustomUserAdmin.save_model` (`inventory/admin.py`).
**Acceptance criteria:**
- [x] Superadmin email updates apply immediately with `<= 150` char uniqueness checks, `username == old_email` sync, and `pending_email` cleanup.
- [x] Superadmin manual/random password updates validate strength, invalidate active target sessions, block cross-org IDOR (`404`) and non-superusers (`403`), and never log plaintext passwords.

---

#### Task 256: Phase 60I Translations, Regression Suites, Changelog & Full CLI Gates
**Description:** Add ES/EN translations in `locale/` and compile via `compile_locales`, extend `tests/test_turnstile.py` and create `tests/test_superadmin_credentials.py`, update `CHANGELOG.md`, and pass all 5 CLI quality gates (`ruff`, `check`, `compile_locales`, `makemigrations --check --dry-run`, full `manage.py test`).
**Acceptance criteria:**
- [x] Zero untranslated Phase 60I strings across ES and EN.
- [x] All 5 CLI quality gates pass 100% with zero failures and zero Phase 60I `storefront/` diffs.

---

#### Task 257: Phase 60I Post-Implementation Audit (Tier 1 & Tier 2) & Merge Readiness Packet
**Description:** Execute Tier 1 (`code-reviewer`) and Tier 2 (live `browser` across `1440×900`, `390×844`, `360×800`, `320×711`) audits covering Turnstile auth forms and superadmin credential controls, resolve findings, delete disposable test rows and daemon server, verify `storefront/` untouched, and deliver the Step 6 Merge Readiness Packet.
**Acceptance criteria:**
- [x] Tier 1 fresh `code-reviewer` and Tier 2 live `browser` audit pass with all Critical/Required findings fixed.
- [ ] Step 6 Merge Readiness Packet presented for user approval before merging into `master`.

---

## Sub-Phase 60J: Superadmin-Only Footer Build Info & Clean Copyright Footer (`saas_feature_flags_mvp`)

#### Task 258: Gate Footer `build_info` Context Processor & Render Copyright Footer
**Description:** Update `build_info(request)` in `inventory/context_processors.py` to return `None` for anonymous and non-superuser accounts, and update `inventory/templates/inventory/base.html` to show `#footer-copyright` (`SAAS_BRAND_NAME`) to all users while rendering `#footer-build-*` strictly for `is_superuser=True`.
**Acceptance criteria:**
- [x] Anonymous visitors, Assistants, Owners, Managers, and non-superuser Staff see `#footer-copyright` and receive `build_info=None` with zero build/SHA/env/stack details.
- [x] Authenticated `is_superuser=True` users retain `#footer-build-time`, `#footer-build-sha`, and `#footer-build-env`.

---

#### Task 259: Phase 60J Translations, Tests, Changelog & All 5 CLI Gates
**Description:** Add `"All rights reserved."` ES/EN entries and compile via `compile_locales`, align and expand `tests/test_build_info.py` and `tests/test_browser_daily_workflow.py`, update `CHANGELOG.md`, and pass all 5 CLI gates (`ruff`, `check`, `compile_locales`, `makemigrations --check --dry-run`, full `manage.py test`).
**Acceptance criteria:**
- [x] ES and EN locales compile cleanly without warnings or missing footer strings.
- [x] All 5 CLI quality gates pass 100% with zero Phase 60J `storefront/` diffs.

---

#### Task 260: Phase 60J Post-Implementation Audit (Tier 1 & Tier 2) & Merge Readiness Packet
**Description:** Execute Tier 1 (`code-reviewer`) and Tier 2 (live `browser` across `1440×900`, `390×844`, `360×800`, `320×711` covering anonymous, normal user, and superadmin footers), resolve any findings, delete disposable test accounts and daemon server, and deliver Step 6 Merge Readiness Packet.
**Acceptance criteria:**
- [x] Tier 1 fresh `code-reviewer` and Tier 2 live `browser` audit pass cleanly.
- [ ] Step 6 Merge Readiness Packet presented for user approval before merging into `master`.

---

## Sub-Phase 60K: Configurable AI Photo Limit & SaaS Landing Marketplaces Copy (`saas_feature_flags_mvp`)

#### Task 261: Schema Migration & Entitlements/Plan Service Support for `max_ai_photos_per_product`
**Description:** Add `Plan.max_ai_photos_per_product` (`default=3`) and `OrganizationFeatureOverride.max_ai_photos_per_product_override` in `inventory/models.py`, update `DEFAULT_PLANS_SPEC` (`free-trial` lightweight copy, `solo-pro`/`shop-team` `ai_web_search` alignment, `max_ai_photos_per_product: 3`) + `get_limit`/`get_entitlement_snapshot` in `entitlements_service.py`, update `plan_service.py` (`1..20` validation on create/update/clone), and generate idempotent Migration `0038`.
**Acceptance criteria:**
- [x] `Plan.max_ai_photos_per_product` and `OrganizationFeatureOverride.max_ai_photos_per_product_override` migrate cleanly without clobbering customized plans.
- [x] `get_limit(org, "max_ai_photos_per_product")` honors org overrides ahead of plan values (`1..20`).

---

#### Task 262: Platform Admin Plan & Organization Override Dashboard Controls
**Description:** Wire `max_ai_photos_per_product` into `inventory/views_platform_plans.py`, `plan_form.html`, `plans_list.html`, `inventory/views_platform_admin.py`, and `organization_detail.html` (OPPO A74-safe inputs with `|unlocalize`, `min=1`, `max=20`, `text-base sm:text-sm`).
**Acceptance criteria:**
- [x] Superadmins can configure `Max AI Photos / Product` when creating, editing, or cloning a plan and inspect it on `/platform-admin/plans/`.
- [x] Superadmins can override `max_ai_photos_per_product_override` (`1..20`) per organization in `/platform-admin/organizations/<id>/`.

---

#### Task 263: Enforce Parameterized AI Photo Limit Across AI Service & Intake
**Description:** Update `identify_intake_product`, `generate_product_listing`, and `PREFLIGHT_*_INSTRUCTION` prompts in `inventory/services/ai_service.py`, plus `intake_view` / `intake_identify_view` (`inventory/views.py`) and `inventory/templates/inventory/intake.html` (`maxAiPhotos`) to enforce the plan/tenant AI photo cap uniformly.
**Acceptance criteria:**
- [x] Intake preflight (`identify_intake_product` & `intake.html` JS slice) and full listing copywriting (`generate_product_listing`) respect `get_limit(org, "max_ai_photos_per_product")` (default `3`).
- [x] Changing plan limits to e.g. `2` or `6` visibly adjusts the number of image parts sent to Gemini Vision without altering stored photo upload caps (`max_photos_per_product`).

---

#### Task 264: Update SaaS Landing Copy, Anti-Bot Manual Flow & Plan Checklists
**Description:** Update `inventory/views_saas.py` (`base_feature_labels` on starter plans), `inventory/templates/saas/landing.html`, and `inventory/templates/saas/_legal_base.html` to replace `Wallapop`/`Vinted` with `Marketplaces`, clarify manual copy-paste anti-bot mechanics, move AI web search from Pro to Team, add Free Trial base checks, reframe starter plan as a lightweight & direct tool, and add Pro custom marketplace descriptions copy (landing-only).
**Acceptance criteria:**
- [x] Zero `Wallapop` / `Vinted` strings appear on `landing.html` or `_legal_base.html` in EN or ES (`terms.html` legal disclaimers preserved; `storefront/` untouched).
- [x] Free Trial shows base `✓` items + lightweight/direct framing; Pro shows custom marketplace descriptions without web search; Team includes AI web search.

---

#### Task 265: Phase 60K Translations, Regression Tests, Changelog & All 5 CLI Quality Gates
**Description:** Add/update ES translations in `locale/es/LC_MESSAGES/django.po` and compile `.mo` via `compile_locales`, create/extend `tests/test_ai_photo_limit_and_landing.py` (and align existing plan/landing/AI tests), update `CHANGELOG.md`, mark completed tasks, and pass `ruff`, `check`, `compile_locales`, `makemigrations --check --dry-run`, and full `manage.py test`.
**Acceptance criteria:**
- [x] All new UI and plan strings compile cleanly in Spanish and English with zero untranslated gaps.
- [x] All 5 CLI gates pass 100% with zero `storefront/` modifications.

---

#### Task 266: Phase 60K Post-Implementation Audit (Tier 1 & Tier 2) & Merge Readiness Packet
**Description:** Run Tier 1 (`code-reviewer`) and Tier 2 (live `browser` audit across `1440×900`, `390×844`, `360×800`, and `320×711` covering `/`, `/platform-admin/plans/`, `/platform-admin/organizations/<id>/`, and `/intake/`), resolve any findings, clean disposable daemon/test artifacts, verify `storefront/` untouched, and present the Step 6 Merge Readiness Packet.
**Acceptance criteria:**
- [x] Tier 1 fresh `code-reviewer` and Tier 2 live `browser` audit pass with zero unresolved Critical/Required findings or horizontal overflow.
- [ ] Step 6 Merge Readiness Packet presented to user before merging into `master`.

---

## Sub-Phase 60L: Plan Feature Surface Gating & Superuser-Only Token Metrics (`saas_feature_flags_mvp`)

#### Task 267: Gate Intake Origin, Dashboard Pallets/Providers & Detail Origin/Cost Losslessly (`inventory/forms.py`, `inventory/views.py`)
**Description:** Add plan checks for `inventory_pallets` across `ProductIntakeForm`, `ProductUpdateForm`, `product_intake_view`, `dashboard_view`, and `product_detail_view`, skipping sticky origin and pallet/provider queries while preserving existing `pallet`, `provider`, and `acquisition_cost` fields on downgrade/upgrade.
**Acceptance criteria:**
- [x] Non-pallet plans omit origin assignment on intake and ignore pallet/provider dashboard filters without breaking future upgrades.
- [x] Saving edits in `ProductUpdateForm` on a non-pallet plan preserves any prior stored `pallet`, `provider`, and `acquisition_cost` values.

---

#### Task 268: Gate Storefront Controls (`public_storefront`), Ask Doubt (`team_assistants`) & Token Toast (`is_superuser`) in Backend
**Description:** Separate `reserved_condition_controls_present` from `storefront_controls_present` in `ProductUpdateForm.clean()`, enforce `team_assistants` in `product_add_clarification_view`, expose `can_use_storefront` / `can_use_team` in `product_detail_view`, and restrict `"tokens saved"` flash telemetry in `verify_compliance_view` to `request.user.is_superuser`.
**Acceptance criteria:**
- [x] Checking/unchecking `is_reserved` persists cleanly on non-storefront plans while preserving `category`, `is_public`, and `is_featured`.
- [x] `POST /products/<pk>/clarifications/add/` is blocked when `team_assistants=False` while `add-direct/` stays enabled; non-superusers see no token savings toast.

---

#### Task 269: Update Intake, Dashboard & Product Detail Templates (`intake.html`, `dashboard.html`, `product_detail.html`)
**Description:** Hide `id_origin` (`can_use_pallets`) in `intake.html`; hide `#palletFilterForm`/`#providerFilterForm` in `dashboard.html`; hide `#product-pallet-badge`, `#product-provider-badge`, `Origin Pallet`/`Provider`/`Acquisition Cost` (`can_use_pallets`), storefront preview + category/visible/featured + views/clicks counters (`can_use_storefront`) while polishing Condition + Reserved alignment, Ask Assistant tab/form (`can_use_team`), and `#clauseGuardTokenSavings` (`request.user.is_superuser`) in `product_detail.html`.
**Acceptance criteria:**
- [x] All 5 UI adjustments render cleanly across Desktop (`1440×900`) and OPPO A74 (`360×800` & `320×711`) with zero horizontal overflow or dead grid gaps.

---

#### Task 270: Phase 60L Translations, Regression Suite, Changelog & All 5 CLI Gates
**Description:** Add new ES translations in `locale/es/LC_MESSAGES/django.po` and run `compile_locales`, create `tests/test_feature_surface_gating.py` covering all 5 capabilities + preservation/superuser rules + upgrade flows, update `CHANGELOG.md`, mark completed tasks, and pass all 5 CLI quality gates (`ruff`, `check`, `compile_locales`, `makemigrations --check --dry-run`, full `manage.py test`).
**Acceptance criteria:**
- [x] ES/EN translations compile cleanly and all automated tests pass 100% with zero `storefront/` diffs.

---

#### Task 271: Phase 60L Post-Implementation Audit (Tier 1 & Tier 2) & Merge Readiness Packet
**Description:** Execute Tier 1 (`code-reviewer`) and Tier 2 (live `browser` audit across `1440×900`, `390×844`, `360×800`, `320×711` covering both starter plan UI and Team/Superuser UI across `/intake/`, `/dashboard/`, and `/products/<pk>/`), fix any findings, delete disposable test data and daemon, and present the Step 6 Merge Readiness Packet.
**Acceptance criteria:**
- [x] Tier 1 fresh `code-reviewer` and Tier 2 live `browser` audit pass cleanly with zero unresolved issues.
- [x] Step 6 Merge Readiness Packet presented to user before merging into `master`.

---

#### Task 272: Phase 60M Ready-to-Publish SaaS Landing Positioning, Localization, Tests & Tier 2 Audit
**Description:** Replace `"manual"` / `"copy & paste"` landing friction across Hero, Mockup, Step 3, Credit Strip, Volume Tier 1, `BASE_STARTER_FEATURE_LABELS`, and FAQs #2/#3 with `"1-tap ready listing kit under your control"` messaging (keeping transparent non-bot assurance inside FAQ #1), update ES `.po`/`.mo` + tests + docs, and pass Tier 2 audit + all 5 CLI gates.
**Acceptance criteria:**
- [x] `landing.html`, `views_saas.py`, `locale/es/LC_MESSAGES/django.po` (`compile_locales`), `tests/test_ai_photo_limit_and_landing.py`, and `tests/test_saas_auth.py` updated and verified green.
- [x] All 5 CLI gates + Tier 1 `code-reviewer` + Tier 2 `browser` audit pass cleanly and Merge Readiness Packet is presented for approval.


---

### Sub-Phase 60N Tasks: SaaS Meta Pixel Controls & Landing Funnel Events (`saas_feature_flags_mvp`)

#### Task 273: Add `.env` Toggle, `PlatformAnalyticsSettings` Model, Migration `0039` & Django Admin
**Description:** Document `META_PIXEL_ENABLED` in `.env.example`, parse `META_PIXEL_ENABLED` in `config/settings.py`, add `PlatformAnalyticsSettings` singleton model in `inventory/models.py` with numeric validator `^[0-9]{5,25}$` and cache invalidation on `save`/`delete`, generate Migration `0039`, and register `PlatformAnalyticsSettingsAdmin` in `inventory/admin.py`.
**Acceptance criteria:**
- [x] `PlatformAnalyticsSettings.get_solo()` resolves reliably, validates Tag ID strictly (`5–25` digits), and invalidates cached config on save/delete.
- [x] Migration `0039` applies cleanly and `makemigrations --check --dry-run` reports zero pending changes.

---

#### Task 274: Build `marketing_service.py`, `saas_context()` Wiring & `/platform-admin/` Controls UI
**Description:** Create `inventory/services/marketing_service.py` (`sanitize_meta_pixel_id`, `resolve_meta_pixel_config`, `update_meta_pixel_settings`, `reset_meta_pixel_settings_to_env`), inject `META_PIXEL_ID` and `META_PIXEL_ENABLED` in `inventory/context_processors.py`, mount `POST /platform-admin/marketing/meta-pixel/` (`platform_admin_update_meta_pixel_view`) in `inventory/urls.py` and `inventory/views_platform_admin.py`, and add `#platformMetaPixelStatusBadge` + Meta Pixel config card to `inventory/templates/platform_admin/dashboard.html`.
**Acceptance criteria:**
- [x] Superadmin can set/edit numeric Tag ID, toggle enable/disable, or reset to `.env` fallback live in `/platform-admin/`; non-superadmins are rejected cleanly (`403`/redirect).
- [x] `IS_SAAS_MODE=False` suppresses Meta Pixel immediately without querying DB.

---

#### Task 275: Upgrade `_meta_pixel.html` & Wire Landing Funnel Events (`ViewContent`, `Lead`, `PageView`, `CompleteRegistration`)
**Description:** Update `inventory/templates/saas/_meta_pixel.html` to check `IS_SAAS_MODE and META_PIXEL_ENABLED and META_PIXEL_ID`, preserve `PageView` and one-shot `CompleteRegistration`, add `data-meta-cta` tags on CTA links (`#navStartFreeBtn`, `#ctaStartFree`, plan card `#registro` links), and wire deduplicated zero-PII `ViewContent` (demo/volume/plans) and `Lead` (CTA click / `#landingRegisterForm` interaction) tracking in `inventory/templates/saas/landing.html`.
**Acceptance criteria:**
- [x] Enabling/disabling Meta Pixel toggles all `<script>`/`<noscript>` emission immediately without restarts.
- [x] `PageView`, `ViewContent`, `Lead`, and one-shot `CompleteRegistration` fire accurately on SaaS routes with zero PII and zero errors when disabled or blocked.

---

#### Task 276: Phase 60N Translations, Comprehensive Test Suite & Changelog
**Description:** Add Spanish translations in `locale/es/LC_MESSAGES/django.po` (`compile_locales`), create `tests/test_meta_pixel.py` covering env fallback, DB override/reset, numeric XSS rejection, storefront suppression, Platform Admin RBAC, cache invalidation, and landing/auth funnel events, update `CHANGELOG.md`, and run all 5 CLI quality gates (`ruff`, `check`, `compile_locales`, `makemigrations --check --dry-run`, full `manage.py test`).
**Acceptance criteria:**
- [x] `tests/test_meta_pixel.py`, `tests/test_saas_auth.py`, and the full `manage.py test` suite pass 100% with zero `storefront/` changes.

---

#### Task 277: Phase 60N Post-Implementation Audit (Tier 1 & Tier 2) & Merge Readiness Packet
**Description:** Run Tier 1 (`code-reviewer`) and Tier 2 (live `browser` audit across `1440×900`, `390×844`, `360×800`, `320×711` covering `/platform-admin/` Meta Pixel config form + `/` landing funnel `fbq` events enabled vs disabled), fix any findings, delete disposable test data and daemon, and present the Step 6 Merge Readiness Packet.
**Acceptance criteria:**
- [x] Tier 1 fresh `code-reviewer` and Tier 2 live `browser` audit pass cleanly with zero unresolved issues.
- [x] Step 6 Merge Readiness Packet presented to user before merging into `master`.


---

## Sub-Phase 60O: SaaS Landing UX Refinements, Plan Comparison Matrix & Multi-Page Mobile Overflow Audit (`saas_landing_page_updates`)

#### Task 278: Build Unified `feature_rows` Plan Matrix Context (`inventory/views_saas.py`)
**Description:** Add `PREVIEW_PRO_ENABLED_FLAGS`, `PREVIEW_TEAM_ENABLED_FLAGS`, and `_build_plan_feature_rows()` in `inventory/views_saas.py`, attach `plan.feature_rows` in `_annotate_landing_plan()` (preserving existing attributes), and expose `preview_pro_feature_rows` and `preview_team_feature_rows` in `_build_landing_context()`.
**Acceptance criteria:**
- [x] Every DB plan (`plans`) and both launch preview cards (`preview_pro_feature_rows`, `preview_team_feature_rows`) share the exact same ordered feature keys (`BASE_STARTER_FEATURE_LABELS` + all 7 non-internal `FEATURE_FLAG_META` keys) with accurate boolean `enabled` flags.

---

#### Task 279: Update `saas/landing.html` (Plan Checklists, Before → After Hero Mockup, Anti-Bot Copy, Mobile Volume Hide)
**Description:** Update `inventory/templates/saas/landing.html` to render `✓` / `✕` `feature_rows` across all plan cards with `sr-only` accessibility labels and WCAG AA contrast, simplify `#heroPhoneMockup` to Before → After AI only (removing `#tabMockupInventory`, `#mockupPanelInventory`, and dead tab JS), update Hero `<h1>`, trust line, and Step 3 cues with concise anti-bot copy, and add `hidden md:block` to `#volumeGrowthSection`.
**Acceptance criteria:**
- [x] Hero `<h1>`, trust line, and Step 3 highlight anti-bot / block-safe publishing concisely; `#heroPhoneMockup` shows only Before → After AI; `#volumeGrowthSection` is hidden on `<768px`; all plan cards render unified `✓`/`✕` checklists.

---

#### Task 280: Multi-Page Mobile Overflow Audit (`390×844`, `360×800`, `320×711`, EN & ES) & Remediation
**Description:** Create `tests/test_mobile_overflow_audit.py` using Playwright (`StaticLiveServerTestCase` in `IS_SAAS_MODE=True`) to sweep all public SaaS/auth pages (`/`, `/register/`, `/login/`, `/verify-email/pending/`, `/password-reset/`, `/privacy/`, `/terms/`) and core authenticated workspace pages (`/dashboard/`, `/intake/`, `/products/<pk>/`, `/pallets/`, `/account/`, `/platform-admin/`, `/platform-admin/plans/`) at `390×844`, `360×800`, and `320×711` in EN & ES, and fix any overflowing elements found in templates.
**Acceptance criteria:**
- [x] `document.documentElement.scrollWidth <= document.documentElement.clientWidth` passes on 100% of audited routes across `390×844`, `360×800`, and `320×711` in both EN and ES with zero `storefront/` edits.

---

#### Task 281: Bilingual Spanish Translations (`locale/es/LC_MESSAGES/django.po`) & `compile_locales`
**Description:** Add Spanish `msgstr` translations for all updated anti-bot strings and `"Included:"` / `"Not included:"` accessibility labels in `locale/es/LC_MESSAGES/django.po` and compile `django.mo`.
**Acceptance criteria:**
- [x] `manage.py compile_locales` succeeds with zero errors and Spanish responses render all updated strings cleanly.

---

#### Task 282: Automated Unit/View Tests, Changelog & CLI Quality Gates
**Description:** Update/extend `tests/test_saas_auth.py` to cover `feature_rows`, multi-plan dynamic `✓`/`✕` rendering, Before → After mockup without inventory tab, `hidden md:block` on `#volumeGrowthSection`, and EN/ES anti-bot copy; update `CHANGELOG.md`; and run `ruff check .`, `manage.py check`, `manage.py compile_locales`, `manage.py makemigrations --check --dry-run`, and `manage.py test`.
**Acceptance criteria:**
- [x] All 5 CLI quality gates and 100% of `manage.py test` pass cleanly.

---

#### Task 283: Step 5.5 Post-Implementation Audit (Tier 2) & Merge Readiness Packet
**Description:** Run Tier 2 post-implementation audit (fresh `code-reviewer` subagent with parent-prepared diff bundle + live `browser` subagent verification across `1440×900`, `390×844`, `360×800`, `320×711`), fix any blocking findings, clean up daemon/test state, and present the Step 6 Merge Readiness Packet before requesting merge approval.
**Acceptance criteria:**
- [x] Fresh `code-reviewer` and live `browser` audits pass cleanly with zero unresolved `Critical`/`Required`/`Must fix` items.


---

## Sub-Phase 60P: Simplified AI Listings UX & Subtle Visual Fuel Gauge (`saas_landing_page_updates`)

#### Task 284: Derived AI Listings Metrics, Snapshot Wiring & Idempotent Plan Copy Migration (`0040`)
**Description:** Add `compute_ai_listing_metrics()`, update `get_entitlement_snapshot()`, `InsufficientCreditsError`, and `DEFAULT_PLANS_SPEC["free-trial"]` in `inventory/services/entitlements_service.py`, create `inventory/migrations/0040_update_plan_ai_listings_copy.py`, and attach `estimated_monthly_ai_listings` in `inventory/views_saas.py`.
**Acceptance criteria:**
- [x] Metrics compute accurately for healthy, `<= 20%` low, `0%` exhausted, zero-cap, unlimited (`None`), and custom weights; Migration `0040` runs cleanly and idempotently.

---

#### Task 285: Replace Landing & Signup Credit Math with `AI listings / month`
**Description:** Remove the 3-column Credit Math strip and replace `"credits"`/`"cr"` copy across `inventory/templates/saas/landing.html` (Hero micro-copy, `#heroPhoneMockup`, Step 1, `#volumeGrowthSection`, Plan `<dl>`, FAQ #2) and `inventory/templates/saas/register.html` with dynamic `AI listings / month` / `anuncios con IA / mes`.
**Acceptance criteria:**
- [x] Zero customer-facing `"credits"` / `"créditos"` copy or Credit Math strip on landing/signup; dynamic `estimated_monthly_ai_listings` values update when plan credits change.

---

#### Task 286: Workspace Visual Fuel Gauge, Quiet Navbar Alert & Calm Exhausted Copy
**Description:** Update `base.html` (hide `#navAiCapacityAlert` when `healthy`, show amber/rose at `low`/`exhausted`; mobile drawer `%` pill), `dashboard.html` (`#dashboardAiGauge` `%` bar), `intake.html` (remove `#intakeCreditCostPill` + dead JS), `account.html` (`#accountAiCapacityCard` `%`, `~listings`, reset date, Fair Use note), `product_detail.html` (`Deep AI` cue), and `entitlement_denied.html` (capacity-reached + unlimited manual editing copy).
**Acceptance criteria:**
- [x] Healthy navbar shows no AI credit ticker; `/dashboard/` shows `#dashboardAiGauge` `%` bar; `/intake/` has no per-click cost pill; `/account/` shows `%`, `~listings`, and Fair Use note.

---

#### Task 287: Bilingual Spanish Translations (`locale/es/LC_MESSAGES/django.po`) & `compile_locales`
**Description:** Add Spanish `msgstr` translations using `anuncios con IA`, `Capacidad de IA mensual`, and `IA profunda` for all new/updated strings and compile `.mo` catalogs.
**Acceptance criteria:**
- [x] `manage.py compile_locales` succeeds cleanly and Spanish pages render all updated copy.

---

#### Task 288: Unit, View & Mobile Overflow Regression Tests
**Description:** Update `tests/test_plan_management.py` and `tests/test_saas_auth.py` and extend `tests/test_entitlements_credits.py`, `tests/test_saas_auth.py`, and `tests/test_subscriber_account.py` covering `compute_ai_listing_metrics`, landing/register, quiet navbar alert, `#dashboardAiGauge`, `#intakeCreditCostPill` removal, `#accountAiCapacityCard`, `Deep AI`, `entitlement_denied.html`, `/platform-admin/` preservation, and `test_mobile_overflow_audit.py`.
**Acceptance criteria:**
- [x] All unit, view, and Playwright mobile overflow tests pass across `390×844`, `360×800`, and `320×711` in EN & ES.

---

#### Task 289: Changelog & Full CLI Quality Gates
**Description:** Document Phase 60P in `CHANGELOG.md` and run `ruff check .`, `manage.py check`, `manage.py compile_locales`, `manage.py makemigrations --check --dry-run`, and full `manage.py test`.
**Acceptance criteria:**
- [x] All 5 CLI quality gates pass 100% with zero `storefront/` modifications.

---

#### Task 290: Phase 60P Post-Implementation Audit (Tier 2) & Unified Merge Readiness Packet
**Description:** Run fresh `code-reviewer` + live `browser` subagent (`1440×900`, `390×844`, `360×800`, `320×711` across `/`, `/dashboard/`, `/intake/`, `/account/`), fix any blocking findings, clean up daemon & `_audit_tmp_*` records, and present the unified Merge Readiness Packet before requesting merge approval.
**Acceptance criteria:**
- [x] Tier 2 audit passes with zero unresolved `Critical`/`Required`/`Must fix` findings.

---

#### Task 291: Backend Capacity Bullets & Bottom-Grouped Unavailable `feature_rows` (`inventory/views_saas.py`)
**Description:** Add `LANDING_FEATURE_ORDER` and `_build_capacity_rows()`, update `_build_plan_feature_rows()` to partition enabled (`✓`) rows above disabled (`✕`) rows with `starts_unavailable_group`, and show `(up to N seats)` when `max_seats > 1`.
**Acceptance criteria:**
- [x] All cards expose 13 uniformly ordered rows (`is_limit` capacity rows -> starter -> enabled flags -> disabled flags at bottom).

#### Task 292: Uniform Plan Card Templates, Spanish Translations & Regression Tests
**Description:** Remove `<dl>` from `landing.html`, align price/description heights across all 3 cards, render `is_limit` bolding and dashed divider in `_plan_feature_list.html`, compile Spanish translations, update `tests/test_saas_auth.py` and `CHANGELOG.md`, and pass all 5 CLI quality gates.
**Acceptance criteria:**
- [x] All 5 CLI quality gates and 100% of `manage.py test` pass.

#### Task 293: Tier 2 Audit on Uniform Plan Cards & Refresh Local Dev Server
**Description:** Restart local dev daemon with latest code, run `code-reviewer` + live `browser` subagent across `1440×900`, `390×844`, `360×800`, and `320×711` verifying equal card alignment and zero overflow, and present updated Merge Readiness Packet.
**Acceptance criteria:**
- [x] Tier 2 audit passes with zero unresolved `Critical`/`Required`/`Must fix` findings.

---

### Phase 60Q: SaaS Google Analytics (GA4) Admin Controls & Landing Tracking

#### Task 294: GA4 Settings, Singleton Model Extension, Migration `0041`, Service Helpers & Admin
**Description:** Document `GA4_ENABLED`/`GA4_MEASUREMENT_ID` in `.env.example`, parse them in `config/settings.py`, extend `PlatformAnalyticsSettings` (`ga4_enabled_override`, `ga4_measurement_id`) with Migration `0041`, implement `sanitize_ga4_measurement_id()`, `resolve_ga4_config()`, `update_ga4_settings()`, and `reset_ga4_settings_to_env()` in `inventory/services/marketing_service.py`, and update `PlatformAnalyticsSettingsAdmin`.
**Acceptance criteria:**
- [x] `PlatformAnalyticsSettings` validates `^G-[A-Z0-9]{6,20}$`, resets GA4 without clearing Meta Pixel overrides, and returns inactive with 0 DB queries when `IS_SAAS_MODE=False`.

#### Task 295: GA4 Context Processor & Platform Admin Update Endpoint
**Description:** Expose `GA4_MEASUREMENT_ID` and `GA4_ENABLED` in `saas_context()`, pass `ga4_config` to `platform_admin_dashboard_view`, and mount `@platform_admin_required` `@require_POST` `platform_admin_update_ga4_view` at `/platform-admin/marketing/google-analytics/`.
**Acceptance criteria:**
- [x] Save, toggle, invalid-ID rejection, and `reset` flows work cleanly with localized feedback and strict Superadmin-only access.

#### Task 296: Platform Admin GA4 Control UI, `_google_analytics.html` Partial & Funnel Events
**Description:** Add `#platformGa4StatusBadge` and `#ga4ConfigSection` to `platform_admin/dashboard.html`, create guarded `inventory/templates/saas/_google_analytics.html` (with `page_view` and one-shot `sign_up`), include it across `landing.html`, `register.html`, and `verify_email_pending.html`, and dispatch deduplicated zero-PII `view_item` and `generate_lead` events in `landing.html`.
**Acceptance criteria:**
- [x] GA4 renders only when `IS_SAAS_MODE and GA4_ENABLED and GA4_MEASUREMENT_ID` across all 3 SaaS funnel pages with zero PII and zero `storefront/` edits.

#### Task 297: GA4 Automated Tests, Spanish Translations & Changelog
**Description:** Add `tests/test_google_analytics.py`, update `locale/es/LC_MESSAGES/django.po` + compile `.mo`, document Phase 60Q in `CHANGELOG.md`, and pass all CLI quality gates.
**Acceptance criteria:**
- [x] `ruff check .`, `manage.py check` (`storefront`/`saas`), `manage.py check --deploy`, `makemigrations --check --dry-run`, `compile_locales`, and full `manage.py test` pass with zero errors.

#### Task 298: Phase 60Q Tier 2 Post-Implementation Audit & Merge Readiness Packet
**Description:** Complete fresh `code-reviewer` + live `browser` verification across `1440×900`, `390×844`, `360×800`, and `320×711` (`/platform-admin/` + SaaS `/`), fix any blocking findings, clean up temporary audit data/daemon, and present the Step 6 Merge Readiness Packet.
**Acceptance criteria:**
- [x] Tier 2 audit passes with zero unresolved `Critical`/`Required`/`Must fix` findings.

---

### Phase 60R: Unified Plan Quota Bar (Direction C — 67% Threshold)

#### Task 299: Derived Bottleneck Metrics in `entitlements_service.py`
**Description:** Add `PLAN_QUOTA_NOTICE_THRESHOLD = 67`, `PLAN_QUOTA_LOW_THRESHOLD = 80`, and `compute_plan_quota_metrics()` in `inventory/services/entitlements_service.py`, and integrate into `get_entitlement_snapshot()` without adding extra SQL queries or altering internal quota/credit enforcement or `/account/` metrics.
**Acceptance criteria:**
- [x] `compute_plan_quota_metrics()` returns accurate `% used`, `bottleneck` (`products | ai | both | None`), `level` (`normal | notice | low | exhausted | unlimited`), and `show_intake_quota_bar` across all boundaries (`0%`, `1%`, `66%`, `67%`, `79%`, `80%`, `99%`, `100%`, surplus credits, single-axis/full unlimited).

#### Task 300: Shared `_plan_quota_bar.html` Partial & Template Updates (`base.html`, `dashboard.html`, `intake.html`)
**Description:** Create `inventory/templates/inventory/_plan_quota_bar.html` (WCAG AA contrast, `role="progressbar"`, links to `/account/`, `compact` & `banner` variants, OPPO A74 `320×711` / `360×800` safe), remove duplicate quota pills (`#navProductQuotaPill`, `#navAiCapacityAlert`, `#mobileDrawerAiGauge`) from `base.html`, replace `#saasUsageStrip` with `#dashboardPlanQuotaBar` on `dashboard.html`, and render `#intakePlanQuotaBar` on `intake.html` strictly when `plan_quota_used_pct >= 67%`.
**Acceptance criteria:**
- [x] Navbar/drawer shows 0 quota pills, `dashboard.html` always displays `#dashboardPlanQuotaBar`, `intake.html` hides `#intakePlanQuotaBar` below `67%` and renders it at `>= 67%`, and unlimited plans render nothing.

#### Task 301: Spanish Translations, Unit/UI Tests & Changelog
**Description:** Add ES translations and run `compile_locales`, create `tests/test_unified_plan_quota.py`, update `tests/test_entitlements_credits.py` and `tests/test_mobile_overflow_audit.py`, update `CHANGELOG.md`, and run all CLI quality gates.
**Acceptance criteria:**
- [x] `ruff check .`, `manage.py check` + `check --deploy` (`storefront`/`saas`), `makemigrations --check --dry-run`, `compile_locales`, and full `manage.py test` pass 100%.

#### Task 302: Phase 60R Tier 2 Post-Implementation Audit & Merge Readiness Packet
**Description:** Complete fresh `code-reviewer` + live `browser` verification across `1440×900`, `390×844`, `360×800`, and `320×711` (`/dashboard/`, `/intake/`, `/account/` in EN & ES across `<67%`, `67%`, `85%`, `100%`), fix any blocking findings, clean up temporary audit data/daemon, and present Step 6 Merge Readiness Packet.
**Acceptance criteria:**
- [x] Tier 2 audit passes with zero unresolved `Critical`/`Required`/`Must fix` findings.

---

### Phase 60S: Keyword-Only Stage 1 Policy Check (Direction B)

#### Task 303: `Product.ai_policy_keywords`, Migration `0042` & `ProductAdmin`
**Description:** Add `Product.ai_policy_keywords` (`JSONField(default=list, blank=True)`), snapshot `_initial_ai_policy_keywords` in `Product.__init__` / `Product.save()` for compliance hash/recheck tracking, generate & apply Migration `0042`, and expose read-only in `ProductAdmin`.
**Acceptance criteria:**
- [x] Changing `ai_policy_keywords` triggers Stage 1 re-evaluation and invalidates stale Stage 2 clearance; `ProductAdmin` shows `ai_policy_keywords` read-only.

#### Task 304: Keyword-Only Stage 1 Service & Inverted Intake Pipeline
**Description:** Implement `sanitize_policy_keywords()` (`<= 8` terms, `<= 60` chars, XML-safe, accent-deduped), keyword-only `evaluate_stage1_local()` & `evaluate_stage1_local_for_product()` with `prompt_firewall` fallback on suspicious notes, add `product_keywords` + canonical anti-colloquialism rules to `IntakePreflightSchema` / `PREFLIGHT_*_INSTRUCTION` and `ProductListingSchema`, and invert `/intake/` recognition so Stage 1 runs after Gemini identifies the product.
**Acceptance criteria:**
- [x] Pre-vision `TOP-3 CLAUSEGUARD` guessing is removed from `/intake/`; noisy `raw_note`/`ai_description` no longer causes false positives when canonical `ai_policy_keywords` exist; adversarial prompt injections still trigger Stage 1 via firewall fallback.

#### Task 305: Forms, Views & Superuser-Only UI Telemetry
**Description:** Wire hidden `#id_ai_policy_keywords` in `ProductIntakeForm` & `intake.html`, refresh `Product.ai_policy_keywords` in `generate_ai_view`, and render read-only `#clauseGuardPolicyKeywords` in `product_detail.html` and `#intakePolicyKeywordsDebug` in `intake.html` strictly for `request.user.is_superuser=True`.
**Acceptance criteria:**
- [x] Regular managers and assistants never see policy keywords on `/intake/` or `/products/<pk>/`; superusers see clean OPPO A74-safe chips.

#### Task 306: Spanish Translations, Regression Tests & Changelog
**Description:** Compile Spanish translations (`compile_locales`), update `tests/test_clauseguard_compliance.py`, add `tests/test_keyword_stage1_policy.py`, update `CHANGELOG.md`, and run all CLI quality gates.
**Acceptance criteria:**
- [x] All CLI gates (`ruff`, `check`, `check --deploy`, `makemigrations --check --dry-run`, `compile_locales`, full `manage.py test`) pass 100%.

#### Task 307: Phase 60S Tier 2 Post-Implementation Audit & Merge Readiness Packet
**Description:** Complete fresh `code-reviewer` + live `browser` verification (`1440×900`, `390×844`, `360×800`, `320×711` across `/products/<pk>/` and `/intake/` for superuser vs. non-superuser), fix any blocking findings, clean up temporary audit data/daemon, and present Step 6 Merge Readiness Packet.
**Acceptance criteria:**
- [x] Tier 2 audit passes with zero unresolved `Critical`/`Required`/`Must fix` findings.

---

### Phase 60T: Plan Feature Toggles & SaaS Landing Copy Alignment

#### Task 308: Domain Flags (`initial_policy_check`, `product_audit_log`), `Product.save()` Gating & Migration `0043`
**Description:** Register `initial_policy_check` and `product_audit_log` in `CANONICAL_FEATURE_FLAGS`, gate `Product.save()` Stage 1 compliance evaluation behind `has_feature(org, "initial_policy_check")`, update `DEFAULT_PLANS_SPEC` (`shop-team` name `"Business"` / `"Negocios"` + defaults for both new flags), and generate/apply idempotent Migration `0043_plan_toggles_and_business_rename`.
**Acceptance criteria:**
- [x] `DEFAULT_PLANS_SPEC` sets `Free=False`, `Pro=True`, `Business=True`, `Unlimited=True` for both new flags and keeps `shop-team` slug intact while updating display names cleanly; Migration `0043` applies cleanly and idempotently.

#### Task 309: Service, Landing Context & View Gating (`plan_service.py`, `ai_service.py`, `views.py`, `views_saas.py`)
**Description:** Register both new flags in `FEATURE_FLAG_META`, update `ai_service.py` (`identify_intake_product`, `generate_product_listing`) with `run_stage1_check` while keeping `prompt_firewall` active, remove `"push_notifications"` from `PREVIEW_PRO_ENABLED_FLAGS`, update `BASE_STARTER_FEATURE_LABELS` copy-paste phrasing, exclude both backend toggles from landing cards (`LANDING_EXCLUDED_FEATURE_FLAGS`), and gate `intake_identify_view`, `dashboard_view`, `product_detail_view` (including conditional `status_logs` prefetch), and `generate_ai_view`.
**Acceptance criteria:**
- [x] Disabled plans skip Stage 1 evaluation (`prompt_firewall` preserved) and skip `status_logs` prefetch while keeping silent `ProductStatusLog` DB writes intact; Pro preview card disables Web Push while Business enables it; new flags appear in `/platform-admin/plans/` & `/account/` but not landing cards.

#### Task 310: Templates & Responsive UI Alignment (`landing.html`, `dashboard.html`, `intake.html`, `product_detail.html`)
**Description:** Rename `"Team Plan"` -> `"Business Plan"` and update `"Pro and Team"` references in `landing.html`; replace all `"1-tap"` / `"one tap"` / `"un toque"` landing phrases with length-matched *"ready to copy & paste in your favorite marketplace"* copy; hide `#complianceFilterBtn` / `.product-card-compliance-badge` (`dashboard.html`), intake Stage 1 compliance alert (`intake.html`), `#tabBtnWorkspaceCompliance` / `#clauseGuardCard` / `Policy Check` readiness tile (`product_detail.html`, with fallback when `?tab=compliance` is passed), and `#status-history-disclosure` (`product_detail.html`).
**Acceptance criteria:**
- [x] EN & ES SaaS landing render `"Business Plan"` / `"Plan Negocios"`, zero `"1-tap"` / `"one tap"` / `"un toque"` copy, and disabled Web Push on Pro; disabled workspace UI hides cleanly with zero orphan grid gaps or horizontal overflow down to `320×711`.

#### Task 311: Spanish Translations, Automated Tests, Changelog & CLI Quality Gates
**Description:** Update `locale/es/LC_MESSAGES/django.po` and run `compile_locales`, add comprehensive test coverage in `tests/test_plan_toggles_and_landing_copy.py`, update affected assertions in `tests/test_ai_photo_limit_and_landing.py` and `tests/test_saas_auth.py`, update `CHANGELOG.md`, and run all CLI quality gates (`ruff`, `check`, `check --deploy`, `makemigrations --check --dry-run`, `compile_locales`, full `manage.py test`).
**Acceptance criteria:**
- [x] All CLI quality gates pass 100% under both `APP_MODE=saas` and `APP_MODE=storefront` with zero errors.

#### Task 312: Phase 60T Tier 2 Post-Implementation Audit & Merge Readiness Packet
**Description:** Complete fresh `code-reviewer` + live `browser` verification across `1440×900` (above & below fold), `390×844`, `360×800`, and `320×711` (SaaS landing EN/ES, `/platform-admin/plans/`, `/dashboard/`, `/products/<pk>/`), fix any blocking findings, clean up temporary audit data/daemon, and present Step 6 Merge Readiness Packet.
**Acceptance criteria:**
- [x] Tier 2 audit passes with zero unresolved `Critical`/`Required`/`Must fix` findings.

---

### Phase 60U: SaaS Google Tag Manager Replacement & Public Funnel Tracking (`feat/saas-google-tag-manager`)

#### Task 313: Settings, `PlatformAnalyticsSettings` GTM Schema, Migration `0044` & Admin
**Description:** Replace `GA4_ENABLED` / `GA4_MEASUREMENT_ID` in `.env.example` and `config/settings.py` with `SAAS_GTM_ENABLED` & `SAAS_GTM_CONTAINER_ID` (`^GTM-[A-Z0-9]{4,20}$`), update `PlatformAnalyticsSettings` in `inventory/models.py` (`gtm_enabled_override`, `gtm_container_id`, `GTM_CONTAINER_ID_VALIDATOR`) keeping Meta Pixel intact, generate/apply forward Migration `0044_platformanalyticssettings_gtm`, and expose the GTM fields in `PlatformAnalyticsSettingsAdmin` (`inventory/admin.py`).
**Acceptance criteria:**
- [x] `config/settings.py` keeps `GTM_CONTAINER_ID=GTM-PGBXBVXJ` isolated for `storefront` while configuring `SAAS_GTM_ENABLED`/`SAAS_GTM_CONTAINER_ID` in SaaS mode.
- [x] Forward Migration `0044_platformanalyticssettings_gtm` cleanly replaces `ga4_*` columns with `gtm_*` columns on `PlatformAnalyticsSettings`.

#### Task 314: Marketing Service, Context Processor, Platform Admin View & Routing
**Description:** Replace GA4 helpers in `inventory/services/marketing_service.py` with `sanitize_gtm_container_id()`, `resolve_gtm_config()` (0 DB queries when `IS_SAAS_MODE=False`), `update_gtm_settings()`, and `reset_gtm_settings_to_env()`, expose `SAAS_GTM_CONTAINER_ID`/`SAAS_GTM_ENABLED` in `inventory/context_processors.py`, replace `platform_admin_update_ga4_view` & `/platform-admin/marketing/google-analytics/` with `platform_admin_update_gtm_view` & `/platform-admin/marketing/google-tag-manager/` (`inventory/views_platform_admin.py`, `inventory/urls.py`).
**Acceptance criteria:**
- [x] `/platform-admin/marketing/google-tag-manager/` enforces `@platform_admin_required` and `@require_POST` with `.env` fallback and independent GTM vs. Meta Pixel reset.
- [x] `resolve_gtm_config()` executes 0 DB queries when `IS_SAAS_MODE=False`.

#### Task 315: 6-Page SaaS GTM Templates, Zero-PII `dataLayer` Funnel Events & Platform Admin UI
**Description:** Delete `saas/_google_analytics.html`, add guarded `saas/_gtm_head.html` & `saas/_gtm_body.html`, add `{% block extra_body_start %}` in `inventory/templates/inventory/base.html`, mount GTM across all 6 public SaaS templates (`landing.html`, `register.html`, `verify_email_pending.html`, `registration/login.html`, `_legal_base.html`), replace landing `gtag('event', ...)` calls with deduplicated zero-PII `dataLayer.push` events (`view_item`, `generate_lead`, one-shot `sign_up`), and replace `#platformGa4StatusBadge`/`#ga4ConfigSection` with `#platformGtmStatusBadge`/`#gtmConfigSection` in `platform_admin/dashboard.html`.
**Acceptance criteria:**
- [x] All 6 public SaaS routes render official `<head>` + `<body>` `<noscript>` GTM markup strictly when `IS_SAAS_MODE and SAAS_GTM_ENABLED and SAAS_GTM_CONTAINER_ID`.
- [x] Zero GTM scripts appear on `storefront/` (including storefront `/login/`) or authenticated workspace routes; Meta Pixel remains untouched.

#### Task 316: Spanish Translations, Test Suite, CI Workflow Sync, Changelog & CLI Quality Gates
**Description:** Update `locale/es/LC_MESSAGES/django.po` and run `compile_locales`, replace `tests/test_google_analytics.py` with `tests/test_google_tag_manager.py`, update `.github/workflows/ci.yml` (`Gate 3b-2b`, `Gate 6a`, `Gate 6b`), document Phase 60U in `CHANGELOG.md`, and run all CLI quality gates (`ruff`, `check`, `--deploy` in both modes, `makemigrations --check --dry-run`, `compile_locales`, full `manage.py test`).
**Acceptance criteria:**
- [x] All CLI quality gates pass 100% under both `APP_MODE=storefront` and `APP_MODE=saas` with zero `storefront/` modifications.

#### Task 317: Phase 60U Tier 2 Post-Implementation Audit & Merge Readiness Packet
**Description:** Prepare Tier 1 diff bundle and run fresh `code-reviewer` + live `browser` critique across `1440×900` (above & below fold), `390×844`, `360×800`, and `320×711` on SaaS `/`, `/register/`, `/login/`, `/privacy/`, `/terms/`, and `/platform-admin/` (EN & ES), fix any blocking findings, clean up disposable audit data/daemon, and present Step 6 Merge Readiness Packet for user approval.
**Acceptance criteria:**
- [x] Tier 2 `code-reviewer` + 4-viewport live `browser` audit passes with zero unresolved `Critical`/`Required`/`Must fix` findings.

---

### Phase 60V: Subscriber Feedback — Email Reply-To Shortcut (`subscriber_feedback_feature`)

#### Task 318: Domain Model (`SubscriberFeedback`), Migration `0045` & Django Admin
**Description:** Define `FeedbackCategory`, `FeedbackStatus`, and `SubscriberFeedback` (with silent diagnostic snapshot, submitter contact snapshot, `email_sent`, `admin_notes`, resolution audit fields, and composite indexes) in `inventory/models.py`, generate/apply forward Migration `0045_subscriberfeedback`, and register `SubscriberFeedbackAdmin` on `manager_admin_site` (`inventory/admin.py`).
**Acceptance criteria:**
- [x] `SubscriberFeedback` persists all required fields and indexes cleanly (`makemigrations --check --dry-run` passes).
- [x] `SubscriberFeedbackAdmin` is registered on `manager_admin_site` with read-only snapshot fields and status/category filters.
**Verify:** `.venv\Scripts\python.exe manage.py makemigrations --check --dry-run` and `.venv\Scripts\python.exe manage.py check`.

#### Task 319: Feedback Service (`inventory/services/feedback_service.py`)
**Description:** Implement `consume_feedback_rate_limit()` (`5 / 15 min` per user), `sanitize_page_url()`, `sanitize_viewport()`, `build_whatsapp_url()`, `resolve_owner_contact()`, DB-first `submit_subscriber_feedback()`, and header-injection-safe `send_feedback_support_email()` targeting `SAAS_SUPPORT_EMAIL` with `reply_to=[submitter_email]` and Owner fallback contact (no auto-confirmation email to submitter).
**Acceptance criteria:**
- [x] `SubscriberFeedback` row is persisted even when SMTP raises an exception (`email_sent=False`, error logged).
- [x] Unsafe URLs (`javascript:`, `data:`, `//`), malformed viewports, and `\r`/`\n` email subject injection attempts are stripped/rejected.
**Verify:** `.venv\Scripts\python.exe manage.py test tests.test_subscriber_feedback`.

#### Task 320: Views & Routing (`POST /api/feedback/`, `/platform-admin/feedback/`)
**Description:** Create `inventory/views_feedback.py` (`submit_feedback_view` with `@login_required`, `@require_POST`, `404` when `not IS_SAAS_MODE`, `429` on burst limit, `400` on invalid input, `201` JSON), add `platform_admin_feedback_list_view` (single `.aggregate()` counts, bulk Owner contact lookup, `Paginator`), `platform_admin_feedback_update_view`, and `open_feedback_count` on `platform_admin_dashboard_view` in `inventory/views_platform_admin.py`, and wire URLs in `inventory/urls.py`.
**Acceptance criteria:**
- [x] `POST /api/feedback/` returns `404` when `IS_SAAS_MODE=False`, `429` when rate-limited, and `201` with DB row + email dispatch when `IS_SAAS_MODE=True`.
- [x] `/platform-admin/feedback/` enforces `@platform_admin_required` and avoids N+1 queries when rendering Owner fallback contacts.
**Verify:** `.venv\Scripts\python.exe manage.py test tests.test_subscriber_feedback`.

#### Task 321: Templates & Mobile-First UI (`base.html`, `platform_admin/dashboard.html`, `feedback_list.html`)
**Description:** Read `gemini-frontend-design` first. Add SaaS-only feedback triggers (`#nav-feedback-btn`, `#mobile-link-feedback`, `#footer-feedback-btn`) and native `<dialog id="subscriberFeedbackModal">` (3 tap chips, `text-base sm:text-sm`, inline `role="alert"`/`role="status"` confirmation, async `fetch` preserving page state) in `inventory/templates/inventory/base.html`, add header CTA + `open_feedback_count` badge in `platform_admin/dashboard.html`, and build OPPO A74 `360×800` / `320×711` safe `inventory/templates/platform_admin/feedback_list.html`.
**Acceptance criteria:**
- [x] Zero triggers or `<dialog>` markup render when `IS_SAAS_MODE=False` or unauthenticated, and zero `storefront/` files are modified.
- [x] All interactive controls meet `min-h-[44px]`, `text-base sm:text-sm`, and zero horizontal overflow down to `320×711`.
**Verify:** `.venv\Scripts\python.exe manage.py test tests.test_subscriber_feedback` and Playwright/live viewport checks.

#### Task 322: Spanish Translations, Test Suite, Changelog & Full CLI Quality Gates
**Description:** Add Spanish translations to `locale/es/LC_MESSAGES/django.po` and run `compile_locales`, implement comprehensive `tests/test_subscriber_feedback.py`, document Phase 60V in `CHANGELOG.md`, and pass all CLI quality gates (`ruff`, `check`, `makemigrations --check --dry-run`, `compile_locales`, full `manage.py test`).
**Acceptance criteria:**
- [x] 100% of `ruff check .`, `manage.py check`, `compile_locales`, and full `manage.py test` pass with zero errors or warnings.
**Verify:** `.venv\Scripts\ruff.exe check .`, `.venv\Scripts\python.exe manage.py check`, `.venv\Scripts\python.exe manage.py compile_locales`, `.venv\Scripts\python.exe manage.py test`.

#### Task 323: Phase 60V Tier 2 Post-Implementation Audit & Merge Readiness Packet
**Description:** Run `.agents/skills/post-impl-audit/SKILL.md` Tier 2 audit (fresh `code-reviewer` subagent + live `browser` critique across `1440×900` above/below fold, `390×844`, `360×800`, `320×711` on `/dashboard/`, `/intake/`, `/platform-admin/`, `/platform-admin/feedback/` in EN & ES), fix all blocking findings, clean up disposable audit data/daemon, and present Step 6 Merge Readiness Packet for user approval.
**Acceptance criteria:**
- [x] Tier 2 `code-reviewer` + 4-viewport live `browser` audit passes with zero unresolved `Critical`/`Required`/`Must fix` findings.

---

### Phase 61: Stripe Subscriptions, Basic Free Trials, Internal Plan Migration & Sandbox Billing Test Bench (Wave 1)

#### Task 324: Stripe SDK Dependency, Settings & `.env.example` Configuration Seam
**Description:** Install and pin the official `stripe` Python SDK in `requirements.txt` and `.venv`, wire `STRIPE_SECRET_KEY`, `STRIPE_PUBLISHABLE_KEY`, `STRIPE_WEBHOOK_SECRET`, `STRIPE_IVA_TAX_RATE_ID`, and `STRIPE_PORTAL_CONFIGURATION_ID` in `config/settings.py`, and document safe placeholder entries in `.env.example`.
**Acceptance criteria:**
- [x] `import stripe` succeeds in `.venv\Scripts\python.exe` and `requirements.txt` pins `stripe`.
- [x] `config/settings.py` reads all 5 `STRIPE_*` variables cleanly with empty-string defaults and zero secret exposure.
**Verify:** `.venv\Scripts\python.exe -c "import stripe; print(stripe.__version__)"` and `.venv\Scripts\python.exe manage.py check`.

#### Task 325: Domain Models, Migration `0047` & Django Admin (`Plan`, `Subscription`, `TrialRedemption`, `StripeWebhookEvent`)
**Description:** Extend `Plan` (`trial_period_days`, `trial_ai_credits`, `stripe_coupon_id`, `promo_badge_en`, `promo_badge_es`, helpers), `SubscriptionStatus` (`PENDING_CHECKOUT`), and `Subscription` (`trial_end`, `cancel_at_period_end`, `has_used_trial`, `last_paid_invoice_id`), create `TrialRedemption` and `StripeWebhookEvent` (`StripeWebhookStatus`, composite index), author forward idempotent Migration `0047_stripe_subscriptions_and_trials` (grandfathering `free-trial` and seeding paid `basic` €9.90 / 14d / 20 credits as default), and register `TrialRedemptionAdmin` + `StripeWebhookEventAdmin` on `manager_admin_site`.
**Acceptance criteria:**
- [x] `migrate` and `makemigrations --check --dry-run` succeed cleanly on fresh and pre-existing databases.
- [x] Existing `free-trial` plans are grandfathered (`is_default=False, is_public=False`) while `basic` (`€9.90`, `trial_period_days=14`, `trial_ai_credits=20`) is active, public, and default.
**Verify:** `.venv\Scripts\python.exe manage.py migrate` and `.venv\Scripts\python.exe manage.py makemigrations --check --dry-run`.

#### Task 326: Plan Service, Standalone Internal Plan Migration & Entitlements Alignment
**Description:** Update `inventory/services/plan_service.py` (`create_plan`, `update_plan`, `clone_plan`) for `trial_period_days` (`0..90`), `trial_ai_credits`, `stripe_coupon_id`, and `promo_badge_en/es`; implement standalone `migrate_plan_workspaces()` (non-disabling source plan, optional credit sync, mandatory guard against silently overwriting active `billing_provider=STRIPE` subscriptions unless `detach_stripe=True`); and align `inventory/services/entitlements_service.py` (`DEFAULT_PLANS_SPEC`, `get_or_create_subscription`, `get_entitlement_snapshot`).
**Acceptance criteria:**
- [x] `migrate_plan_workspaces()` moves selected or all workspaces atomically and blocks un-detached active Stripe tenants with `PlanValidationError`.
- [x] `get_entitlement_snapshot()` exposes `trial_end`, `cancel_at_period_end`, `has_used_trial`, `is_pending_checkout`, and `billing_provider`.
**Verify:** `.venv\Scripts\python.exe manage.py test tests.test_plan_management tests.test_entitlements_credits`.

#### Task 327: Stripe Billing, Trial Anti-Abuse & Idempotent Webhook Service (`inventory/services/stripe_service.py`)
**Description:** Implement `is_stripe_configured()`, `is_stripe_test_mode()`, `canonicalize_email()`, `hash_trial_email()`, `is_trial_eligible()`, `record_trial_redemption()`, `create_checkout_session()` (card upfront, 21% IVA `default_tax_rates`, `tax_id_collection`, `billing_address_collection`, mutually exclusive `discounts` vs. `allow_promotion_codes`), `create_portal_session()`, `sync_checkout_session()`, `verify_plans_against_stripe()`, and idempotent `process_stripe_webhook()` handling `checkout.session.completed`, `invoice.paid` (ignoring €0 trial invoices for monthly credit unlocks), `invoice.payment_failed`, `customer.subscription.updated`, `customer.subscription.deleted`, and `customer.subscription.trial_will_end`.
**Acceptance criteria:**
- [x] Gmail `+tag`/dot variants and email changes cannot claim a second Basic trial.
- [x] Webhook replay (`event_id` duplicate or `last_paid_invoice_id` duplicate) is strictly idempotent, and €0 trial start invoices never grant full `monthly_ai_credits`.
**Verify:** `.venv\Scripts\python.exe manage.py test tests.test_stripe_billing`.

#### Task 328: Subscriber Billing Views, `PENDING_CHECKOUT` Onboarding Gate & Webhook Endpoint
**Description:** Create `inventory/views_billing.py` (`stripe_webhook_view`, `billing_subscribe_view`, `billing_checkout_view`, `billing_success_view`, `billing_portal_view`), update `register_view()` in `inventory/views_saas.py` so new SaaS signups start in `PENDING_CHECKOUT` (`0` AI credits) when `default_plan.monthly_price_eur > 0`, enforce the `PENDING_CHECKOUT` workspace gate on operational routes and AI JSON endpoints (returning HTTP `402` JSON / redirect to `/billing/subscribe/` while leaving billing, account, legal, and logout open), and register routes in `inventory/urls.py` (`404` when `not IS_SAAS_MODE`).
**Acceptance criteria:**
- [x] Verified new SaaS users with `PENDING_CHECKOUT` cannot access `/dashboard/`, `/intake/`, or AI endpoints until Stripe Checkout finishes, and `APP_MODE=storefront` returns `404` on all `/billing/*` and `/webhooks/stripe/` routes with 0 extra DB queries.
**Verify:** `.venv\Scripts\python.exe manage.py test tests.test_stripe_billing tests.test_saas_auth`.

#### Task 329: Platform Admin Plan Trial/Offer Form, Standalone Migration Modal & Sandbox Billing Test Bench
**Description:** Read `gemini-frontend-design` first. Update `views_platform_plans.py`, `plan_form.html`, and `plans_list.html` to edit trial/offer attributes (`|unlocalize`) and trigger standalone **Migrate Workspaces** (`<dialog id="migratePlanModal">` -> `POST /platform-admin/plans/<plan_id>/migrate/`); create `inventory/views_platform_billing.py` and `inventory/templates/platform_admin/billing_lab.html` (`/platform-admin/billing-lab/`, Parity Check, Webhook Inspector, and `sk_test_`-locked scratch workspace Test Checkout/Portal/Reset); and link from `platform_admin/dashboard.html` and `plans_list.html`.
**Acceptance criteria:**
- [x] All Platform Admin billing/migration routes enforce `@platform_admin_required` (`403` otherwise), and interactive Sandbox simulation endpoints return `403` unless `is_stripe_test_mode()` is `True`.
- [x] Plan form, migration modal, and Billing Lab render cleanly on `1440×900`, `390×844`, `360×800`, and `320×711` with zero horizontal overflow.
**Verify:** `.venv\Scripts\python.exe manage.py test tests.test_stripe_billing tests.test_plan_management`.

#### Task 330: Subscriber & Landing UI Updates (`billing_subscribe.html`, `landing.html`, `register.html`, `account.html`, `_paywall_modal.html`)
**Description:** Read `gemini-frontend-design` first. Build `inventory/templates/saas/billing_subscribe.html` (showing active public plans with `+ 21% IVA`, offer badges, repeat-trial direct-pay notice, and Checkout launch buttons); update `landing.html` and `register.html` with explicit `+ 21% IVA` and offer badge support; add trial countdown banner, `cancel_at_period_end` / `past_due` notices, **"Manage Billing & Invoices"** Portal button, and **"Upgrade Plan"** CTA on `inventory/templates/inventory/account.html`; and wire `_paywall_modal.html` upgrade CTA to `/billing/subscribe/` in `IS_SAAS_MODE`. Ensure zero edits to `storefront/`.
**Acceptance criteria:**
- [x] Every price display includes explicit `+ 21% IVA` disclosure and OPPO A74 `360×800` / `320×711` layout has zero overflow or clipped controls.
**Verify:** `.venv\Scripts\python.exe manage.py test tests.test_stripe_billing tests.test_subscriber_account tests.test_mobile_overflow_audit`.

#### Task 331: Spanish Translations & Locale Compilation
**Description:** Wrap all new strings in Python (`gettext` / `gettext_lazy`) and templates (`{% trans %}` / `{% blocktrans %}`), add complete idiomatic Spanish translations to `locale/es/LC_MESSAGES/django.po`, and compile `.mo` catalogs with `manage.py compile_locales`.
**Acceptance criteria:**
- [x] Zero untranslated or fuzzy billing/trial/migration/lab strings remain in `locale/es/LC_MESSAGES/django.po`, and `compile_locales` completes cleanly.
**Verify:** `.venv\Scripts\python.exe manage.py compile_locales` and `.venv\Scripts\python.exe manage.py test tests.test_i18n`.

#### Task 332: Comprehensive Automated Test Suite (`tests/test_stripe_billing.py`) & Existing Test Alignment
**Description:** Create `tests/test_stripe_billing.py` covering mocked Stripe Checkout/Portal API calls, 21% IVA tax rate & NIF/CIF params, coupon vs. promo-code mutual exclusivity, canonical email-hash repeat-trial blocking, webhook signature verification + idempotency + €0 trial invoice guard + paid cycle credit reset + `past_due`/`canceled`/`trial_will_end`, `PENDING_CHECKOUT` workspace gating, standalone Internal Plan Migration + `STRIPE` drift guard, Sandbox-only lock on `/platform-admin/billing-lab/`, `IS_SAAS_MODE=False` isolation, and EN/ES UI assertions; align any existing SaaS tests expecting old `free-trial` default behavior.
**Acceptance criteria:**
- [x] All tests in `tests/test_stripe_billing.py` and existing SaaS/plan/account/mobile suites pass 100% with mocked Stripe SDK calls (zero live network calls in unit tests).
**Verify:** `.venv\Scripts\python.exe manage.py test tests.test_stripe_billing`.

#### Task 333: Changelog, Task Tracking & Full CLI Quality Gates
**Description:** Document Phase 61 in `CHANGELOG.md`, check off completed tasks in `tasks/todo.md`, and run all mandatory quality gates (`ruff check .`, `manage.py check`, `manage.py makemigrations --check --dry-run`, `manage.py compile_locales`, full `manage.py test`).
**Acceptance criteria:**
- [x] 100% of `ruff check .`, `manage.py check`, `makemigrations --check --dry-run`, `compile_locales`, and full `manage.py test` pass with zero errors or warnings.
**Verify:** `.venv\Scripts\ruff.exe check .`, `.venv\Scripts\python.exe manage.py check`, `.venv\Scripts\python.exe manage.py makemigrations --check --dry-run`, `.venv\Scripts\python.exe manage.py compile_locales`, `.venv\Scripts\python.exe manage.py test`.

#### Task 334: Phase 61 Tier 2 Post-Implementation Audit & Step 6 Merge Readiness Packet
**Description:** Execute `.agents/skills/post-impl-audit/SKILL.md` Tier 2 audit (fresh `code-reviewer` subagent with parent-prepared diff bundle + live `browser` viewport critique across `1440×900` above/below fold, `390×844`, `360×800`, `320×711` on `/`, `/register/`, `/billing/subscribe/`, `/account/`, `/platform-admin/plans/`, `/platform-admin/billing-lab/` in EN & ES), fix all blocking findings, clean up disposable audit state/daemon, and present Step 6 Merge Readiness Packet for explicit user merge approval.
**Acceptance criteria:**
- [x] Tier 2 `code-reviewer` and 4-viewport live `browser` audit pass with zero unresolved `Critical`/`Required`/`Must fix` findings.

---

## Phase 62: SaaS Auth Cloudflare Turnstile Audit & Completion (`saas-auth-turnstile`)

#### Task 335: Protect Password Reset Confirmation (`/reset/<uidb64>/<token>/`) With Fail-Closed Turnstile
**Description:** Import `SetPasswordForm` in `inventory/forms.py`, add `TurnstileSetPasswordForm(SetPasswordForm)` (`turnstile_action = "password_reset_confirm"`, per-IP rate limit `pw_reset_confirm:{ip}`, `validate_form_turnstile` prior to `super().clean()`), add `CustomPasswordResetConfirmView` in `inventory/views_saas.py` injecting `request` via `get_form_kwargs()`, wire it at `reset/<uidb64>/<token>/` in `inventory/urls.py`, and load Cloudflare Turnstile JS + `_turnstile_widget.html` + `form.non_field_errors` alert box in `inventory/templates/saas/password_reset_confirm.html`.
**Acceptance criteria:**
- [x] `POST /reset/<uidb64>/<token>/` rejects missing/failed/mismatched Turnstile tokens cleanly while keeping password reset working end-to-end with `DUMMY_SECRET_ALWAYS_PASS` or when `TURNSTILE_ENABLED=False`.
**Verify:** `C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\python.exe manage.py check` and `C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\ruff.exe check inventory/forms.py inventory/views_saas.py inventory/urls.py`.

#### Task 336: Turnstile Widget Expiry/Error UX, Privacy Notice Update & Auth Turnstile Tests
**Description:** Consult `gemini-frontend-design` first. Enhance `inventory/templates/inventory/_turnstile_widget.html` with localized inline status/retry UI for `data-callback`, `data-expired-callback`, `data-error-callback`, and `data-timeout-callback` (OPPO A74 `320×711` zero overflow), update `inventory/templates/saas/privacy.html` line 64 to cover account recovery alongside registration and login, add ES translations, and expand `tests/test_turnstile.py` + `tests/test_saas_auth.py` (including Playwright 4-viewport verification across auth pages with Turnstile enabled).
**Acceptance criteria:**
- [x] All 6 SaaS auth/recovery forms render Turnstile when enabled, show accessible bilingual retry feedback on challenge expiry/error, and pass multi-viewport checks with `0` horizontal overflow.
**Verify:** `C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\python.exe manage.py test tests.test_turnstile tests.test_saas_auth tests.test_auth`.

### Checkpoint 62: Module `saas-auth-turnstile` Verified
- [x] `tests.test_turnstile`, `tests.test_saas_auth`, and `tests.test_auth` pass 100%.

---

## Phase 63: Early Trial Conversion & First-Invoice Payment (`early-trial-conversion`)

#### Task 337: Stripe `end_trial_and_pay_now()`, Shared Idempotent Settlement & Entitlement Flags
**Description:** Refactor `_handle_invoice_paid` in `inventory/services/stripe_service.py` to call shared atomic `_apply_paid_invoice_to_subscription()`, implement `end_trial_and_pay_now(organization)` (`trial_end="now"`, `proration_behavior="none"`, `cancel_at_period_end=False`, `finalize_invoice()`, `pay()`, 3DS/SCA `hosted_invoice_url` `action_required` fallback, and strict `TRIALING`/`PAST_DUE` STRIPE guards), and expose `can_end_trial_early` and `trial_credits_exhausted` in `inventory/services/entitlements_service.py`.
**Acceptance criteria:**
- [x] Early conversion resets `ai_credits_balance` to `plan.monthly_ai_credits` (no rollover) idempotently across sync settlement and duplicate `invoice.paid` webhooks, and safely hands back `hosted_invoice_url` when 3DS/SCA action is needed.
**Verify:** `C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\python.exe manage.py test tests.test_stripe_billing tests.test_entitlements_credits`.

#### Task 338: Billing End-Trial Endpoint (`POST /billing/end-trial/`) & Sandbox Billing Lab Trigger
**Description:** Add `@manager_required` `POST` `billing_end_trial_view` in `inventory/views_billing.py`, expose `is_current_trial_plan` in `billing_subscribe_view`, add `@platform_admin_required` Sandbox-only `POST /platform-admin/billing-lab/end-trial/` (`platform_admin_billing_test_end_trial_view`) in `inventory/views_platform_billing.py`, register both routes in `inventory/urls.py`, and add `#endSandboxTrialBtn` in `inventory/templates/platform_admin/billing_lab.html`.
**Acceptance criteria:**
- [x] Owners/Managers can convert active trials (`paid` -> `/account/` success, `action_required` -> `303` `hosted_invoice_url`), Assistants receive `403`, non-SaaS returns `404`, and Billing Lab end-trial enforces `@platform_admin_required` + Sandbox lock.
**Verify:** `C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\python.exe manage.py check` and `C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\ruff.exe check inventory/views_billing.py inventory/views_platform_billing.py inventory/urls.py`.

#### Task 339: Confirmation Modal, Trial-Exhausted Banners & Quota Guidance UI
**Description:** Read `gemini-frontend-design` first. Build generic-payment-copy `<dialog id="endTrialConfirmModal">` (`inventory/templates/saas/_end_trial_modal.html`), wire `#openEndTrialModalBtn` and urgent `trial_credits_exhausted` banner styling on `inventory/templates/inventory/account.html`, replace dead-end `"Current Active Plan"` on active trials with `#openEndTrialSubscribeBtn` on `inventory/templates/saas/billing_subscribe.html`, and add trial-exhausted cues to `inventory/templates/inventory/_plan_quota_bar.html` and `inventory/templates/inventory/entitlement_denied.html` (OPPO A74 `360×800` & `320×711`, zero `"Stripe"` wording to customers, zero `storefront/` edits).
**Acceptance criteria:**
- [x] Confirmation dialog and banners render cleanly across Desktop, `390×844`, `360×800`, and `320×711` with zero horizontal overflow, zero `"Stripe"` customer strings, and Assistant non-billing copy preserved.
**Verify:** `C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\python.exe manage.py test tests.test_stripe_billing tests.test_entitlements_credits`.

#### Task 340: Bilingual EN/ES Translations & Comprehensive Phase 63 Tests
**Description:** Add all new Spanish strings to `locale/es/LC_MESSAGES/django.po` and compile `django.mo` via `manage.py compile_locales`; add comprehensive unit, webhook idempotency, 3DS redirect, RBAC, Billing Lab Sandbox, EN/ES UI, and Playwright 4-viewport tests in `tests/test_stripe_billing.py` and `tests/test_entitlements_credits.py`.
**Acceptance criteria:**
- [x] `compile_locales` compiles cleanly with zero missing non-admin template entries and 100% of targeted suites pass in both EN and ES.
**Verify:** `C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\python.exe manage.py compile_locales` and `C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\python.exe manage.py test tests.test_stripe_billing tests.test_entitlements_credits tests.test_i18n`.

#### Task 341: Changelog, Task Sign-Off & Full CLI Quality Gates
**Description:** Document Phase 62 (`saas-auth-turnstile`) and Phase 63 (`early-trial-conversion`) in `CHANGELOG.md`, check off `Task 335`–`Task 341` in `tasks/todo.md`, and pass all 5 mandatory CLI quality gates (`ruff check .`, `manage.py check`, `manage.py makemigrations --check --dry-run`, `manage.py compile_locales`, full `manage.py test`).
**Acceptance criteria:**
- [x] All 5 CLI checks pass 100% with zero errors or warnings.
**Verify:** `C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\ruff.exe check .`, `C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\python.exe manage.py check`, `C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run`, `C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\python.exe manage.py compile_locales`, `C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\python.exe manage.py test`.

#### Task 342: Tier 2 Post-Implementation Audit & Step 6 Merge Readiness Packet
**Description:** Execute `.agents/skills/post-impl-audit/SKILL.md` Tier 2 audit (fresh `code-reviewer` subagent + live bilingual 4-viewport `browser` audit with `TURNSTILE_ENABLED=True` dummy pass keys and Sandbox Stripe across `/login/`, `/register/`, `/password-reset/`, `/account/`, `/billing/subscribe/`, `/platform-admin/billing-lab/`), resolve any blocking findings, clean up daemon/scratch artifacts, and present the Step 6 Merge Readiness Packet before requesting `staging`/`master` merge actions.
**Acceptance criteria:**
- [x] Fresh `code-reviewer` (`30ed389a`) returns `APPROVE` after remediation (`437199e`).
- [x] Early-trial UI (`/account/`, `/billing/subscribe/`, `/dashboard/`, `/platform-admin/billing-lab/`, `#endTrialConfirmModal`) passes 4-viewport live browser audit + `894/894` Django/Playwright tests (`TurnstileMultiViewportPlaywrightTests` & `EarlyTrialModalResponsivePlaywrightTests`). Live `browser` subagent interaction with active Turnstile on `127.0.0.1:8019` stopped immediately on host `BOT_CHECK_DETECTED` safety guard (`tasks` verified via offline Playwright + dummy-key unit tests).
