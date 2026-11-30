# PRD: Configurable AI Photo Analysis Limit per Plan (Phase 60K)

## 1. Objective & Scope

### Problem Statement
Product image **storage** per item is already parameterized via `Plan.max_photos_per_product` (default `10`) and `OrganizationFeatureOverride.max_photos_per_product_override`, managed in `/platform-admin/plans/` and `/platform-admin/organizations/<id>/`.

However, the **number of photos actually sent to Gemini Multimodal Vision** is hardcoded in multiple layers:
1. **Intake Preflight Identification** (`identify_intake_product` & `intake_identify_view`): hardcodes `[:3]` in `inventory/templates/inventory/intake.html` (`files.slice(0, 3)`), `inventory/views.py` (`files[:3]`), `inventory/services/ai_service.py` (`valid_images = ...[:3]`), and prompt instructions (`"(hasta 3 fotos)"` / `"(up to 3 photos)"`).
2. **Full Listing Copywriting** (`generate_product_listing`): hardcodes `[:5]` (`list(product.images.all())[:5]`) in `inventory/services/ai_service.py`.

Platform Superadmins cannot tune how many photos AI inspects per plan (for example, allowing 3 photos on Free Trial to control Gemini token costs, 5 on Solo Pro, or higher limits on Team/custom plans) without modifying application code.

### Goals & Capability Overview (`Phase 60K`)
1. **Schema Extension (`inventory/models.py`, Migration `0038`)**:
   - Add `max_ai_photos_per_product = models.PositiveIntegerField(default=3, verbose_name=_("Max AI Photos per Product"))` on `Plan`.
   - Add `max_ai_photos_per_product_override = models.PositiveIntegerField(null=True, blank=True, verbose_name=_("Max AI Photos per Product Override"))` on `OrganizationFeatureOverride`.
   - Keep `default=3` across `DEFAULT_PLANS_SPEC` (`free-trial`, `solo-pro`, `shop-team`, `unlimited`) so behavior matches existing intake defaults on upgrade until tuned by a Superadmin in `/platform-admin/plans/`.
2. **Entitlements & Plan Service (`entitlements_service.py`, `plan_service.py`)**:
   - Resolve `get_limit(organization, "max_ai_photos_per_product")` with standard precedence: explicit `OrganizationFeatureOverride.max_ai_photos_per_product_override` -> `sub.plan.max_ai_photos_per_product`, respecting plan configuration identically for both SaaS tenants and `is_unlimited` plans (matching `max_photos_per_product` and `max_seats`).
   - Include `"max_ai_photos_per_product"` in `get_entitlement_snapshot(organization)`.
   - Expose `max_ai_photos_per_product` in `plan_service.py` (`_validate_plan_fields`, `create_plan`, `update_plan`, `clone_plan`), enforcing an integer range of **`1` to `20`** (`MIN = 1`, `MAX = 20`) to protect Gemini request payload bounds, and enforce the same `1..20` bounds on organization overrides so admins cannot set `0` or excessive AI photos.
3. **Platform Admin Plans & Tenant Override Dashboards**:
   - Add numeric input `Max AI Photos / Product` (`name="max_ai_photos_per_product"`, `min="1"`, `max="20"`, `step="1"`, `|unlocalize`, `text-base sm:text-sm`) to Section 2 of `platform_admin/plan_form.html` and parse it in `_extract_plan_form_payload` (`inventory/views_platform_plans.py`, default `"3"` on plan creation).
   - Display `AI Photos / Product` (`plan.max_ai_photos_per_product`) inside the quota strip of `platform_admin/plans_list.html`.
   - Add `Max AI Photos / Product Override` (`max_ai_photos_per_product_override`, `min="1"`, `max="20"`, placeholder showing active plan limit) to `platform_admin/organization_detail.html` and `platform_admin_update_entitlements_view` (`inventory/views_platform_admin.py`).
4. **Uniform AI Pipeline & Intake UI Enforcement**:
   - **Intake View & UI (`inventory/views.py`, `intake.html`)**: Inject `max_ai_photos` (`get_limit(org, "max_ai_photos_per_product") or 3`) into `intake_view` context and slice `files.slice(0, maxAiPhotos)` on the client before POSTing to `intake_identify_view`.
   - **Intake Endpoint (`intake_identify_view`)**: Resolve `max_ai_photos = max(1, get_limit(org, "max_ai_photos_per_product") or 3)`, read `files[:max_ai_photos]`, and forward `max_ai_photos=max_ai_photos` to `identify_intake_product`.
   - **Gemini AI Service (`inventory/services/ai_service.py`)**:
     - Update `identify_intake_product(..., max_ai_photos: int | None = None)` to slice `valid_images` to the resolved `max_ai_photos` (resolving via `max_ai_photos` or `get_limit(organization, "max_ai_photos_per_product")`, falling back cleanly to `3` when `None`).
     - Replace hardcoded `"3 fotos"` / `"3 photos"` text in `PREFLIGHT_ES_INSTRUCTION` and `PREFLIGHT_EN_INSTRUCTION` with count-agnostic instructions (`"las primeras fotos seleccionadas del producto"` / `"the first selected product photos"`).
     - Update `generate_product_listing(...)` to resolve `max_ai_photos = max(1, get_limit(effective_org, "max_ai_photos_per_product") or 3)` and slice `list(product.images.all())[:max_ai_photos]` instead of hardcoded `[:5]`.

---

## 2. Out of Scope
- Changing per-product **upload/storage** quota semantics (`Plan.max_photos_per_product` stays `10` default for storing photos on products).
- Modifying `storefront/` public pages.
- Charging extra AI credits per extra photo analyzed in this phase (credits stay tied to `credit_weights` actions).

---

## 3. Acceptance Criteria
1. **Model & Migration**: `Plan.max_ai_photos_per_product` (`PositiveIntegerField(default=3)`) and `OrganizationFeatureOverride.max_ai_photos_per_product_override` (`PositiveIntegerField(null=True, blank=True)`) migrate cleanly on SQLite without clobbering existing plans.
2. **Plan Dashboard CRUD**: Superadmins can create, edit, and clone plans with custom `max_ai_photos_per_product` values (`1`–`20`), view the configured value in `/platform-admin/plans/`, and set per-organization overrides in `/platform-admin/organizations/<id>/`. Invalid values (`< 1`, `> 20`, non-integer) return clear validation errors without corrupting data.
3. **Entitlements Precedence**: `get_limit(org, "max_ai_photos_per_product")` and `get_entitlement_snapshot(org)["max_ai_photos_per_product"]` return the org override when set, otherwise the assigned plan's `max_ai_photos_per_product`.
4. **Uniform AI Enforcement**:
   - Raising a plan's `max_ai_photos_per_product` to `6` causes both `identify_intake_product` (via `/intake/identify/`) and `generate_product_listing` to pass up to `6` image parts to Gemini Vision.
   - Lowering a plan or tenant override to `2` caps both AI steps to `2` image parts even when the product has `5+` stored `ProductImage` rows.
   - `intake.html` passes `max_ai_photos` cleanly to JS and slices uploaded preflight identification files to `maxAiPhotos` rather than hardcoded `3`.
5. **Localization & Quality Gates**: All new labels/errors translated in `en` and `es` (`compile_locales`), full Django test suite + `manage.py check` + `ruff check .` pass cleanly, and `/platform-admin/plans/` + `organization_detail.html` render without overflow on `360×800` and `320×711`.
