# PRD: Channels Storefront Controls & Superuser-Only Token Metrics (Phase 60L — Module 2)

## 1. Objective & Scope

### Problem Statement
1. **Channels Tab Storefront Controls & Metrics (`product_detail.html`, `ProductUpdateForm`)**:
   Even on plans without an active Public Storefront (`public_storefront=False`, e.g. `free-trial` and `solo-pro`), `#storefrontTaxonomySection` inside the Channels tab currently displays:
   - **Storefront Category** (`form.category`)
   - **Visible in Public Storefront** (`form.is_public`)
   - **Featured (⭐)** (`form.is_featured`)
   - **Conversion & Analytics Counters** (`#metric-views-count`, `#metric-whatsapp-clicks`, `#metric-platform-clicks`)
   Hiding those public-storefront controls must preserve **Condition State** (`form.condition`) and **Reserved (⏳)** (`form.is_reserved`) with clean, balanced responsive layout across desktop and OPPO A74 (`320×711` / `360×800`), AND must still allow toggling `is_reserved` (on AND off!) without accidentally clearing any previously stored `category`, `is_public`, or `is_featured` metadata.
2. **ClauseGuard Token Usage Telemetry (`product_detail.html`, `verify_compliance_view`)**:
   The Policies (`ClauseGuard`) tab shows `#clauseGuardTokenSavings` (`"Tokens: X vs ~Y full T&C · Saved Z%"`), and `verify_compliance_view` (`views.py`) displays `"· Z% tokens saved"` in its flash toast to regular tenant managers and staff. AI token telemetry is internal engineering/cost instrumentation and should be visible **strictly to authenticated `is_superuser=True` users**.

### Capability Overview (`Phase 60L`)
1. **Gate Storefront Taxonomy, Visibility Flags & Analytics behind `public_storefront` (`has_feature(org, "public_storefront")`)**:
   - **Template & Header Preview (`inventory/views.py`, `product_detail.html`)**:
     - Pass `can_use_storefront = has_feature(org, "public_storefront")` to `product_detail_view`.
     - Gate the Storefront Preview header link (`product.get_public_url`) cleanly behind `can_use_storefront and not IS_SAAS_MODE`.
     - Inside `#storefrontTaxonomySection` (`product_detail.html`):
       - **Always render** (when any workspace edits Condition/Reserved): clean section title (`"Catalog Classification & Status"` when `not can_use_storefront`, `"Public Storefront & Taxonomy (Rápido Pack)"` when `can_use_storefront`), **Condition State** (`form.condition`, expanding cleanly to full width or 2 balanced cols alongside **Reserved (⏳)** instead of leaving dead empty grid columns), and **Reserved (⏳)** (`form.is_reserved`, cleanly framed card/row with generous tap target >= 44px on mobile & desktop, including `<input type="hidden" name="reserved_condition_controls_present" value="1">`).
       - **Render ONLY when `can_use_storefront=True`**: `product.public_reference`, **Storefront Category** (`form.category`), **Visible in Public Storefront** (`form.is_public`), **Featured (⭐)** (`form.is_featured`), `<input type="hidden" name="storefront_controls_present" value="1">`, and the 3-card **Public Views / WhatsApp Clicks / Platform Clicks** analytics row (`#metric-views-count`, `#metric-whatsapp-clicks`, `#metric-platform-clicks`).
   - **Form Preservation & Uncheck Support (`inventory/forms.py`)**:
     - Separate `reserved_condition_controls_present` (checking `is_reserved` / `condition`) from `storefront_controls_present` (checking `category`, `is_public`, `is_featured`) in `ProductUpdateForm.clean()`.
     - When `not can_use_storefront` (or `"storefront_controls_present" not in self.data`), preserve `self.instance.category`, `self.instance.is_public`, and `self.instance.is_featured`, while honoring `form.is_reserved` (`True`/`False`) and `form.condition` normally.
2. **Restrict ClauseGuard Token Metrics to `is_superuser=True` (`product_detail.html`, `views.py`)**:
   - In `product_detail.html`, wrap `#clauseGuardTokenSavings` inside `{% if request.user.is_superuser %}...{% endif %}` so non-superuser managers/assistants still see the compliance stage indicator cleanly without internal token economics.
   - In `verify_compliance_view` (`inventory/views.py`), include `"· %(saved)s%% tokens saved"` in the flash notification **only** when `request.user.is_superuser` is `True`; render clean `"ClauseGuard check completed: %(status)s (Risk %(score)s/100)."` otherwise.

---

## 2. Out of Scope
- Enabling `public_storefront` on `shop-team` at launch (`DEFAULT_PLANS_SPEC` keeps `public_storefront=False` until synced webstore launches; `unlimited` / Tenant #1 keeps `public_storefront=True`).
- Changing the public customer catalog under `storefront/`.

---

## 3. Acceptance Criteria
1. **Non-Storefront Plans (`public_storefront=False`)**:
   - `/products/<pk>/` Channels tab hides Storefront Category, Visible in Public Storefront, Featured (⭐), `public_reference`, and Views / WhatsApp Clicks / Platform Clicks counters.
   - Condition State and Reserved (⏳) render cleanly aligned without orphan grid gaps or horizontal overflow down to `320×711`.
   - Toggling Reserved (`True` -> `False` and `False` -> `True`) persists cleanly on POST while preserving prior `category`, `is_public`, and `is_featured` DB values.
2. **Storefront Plans (`public_storefront=True`, e.g. Tenant #1 / `unlimited` or Team with flag enabled)**:
   - Storefront Category, Visible in Public Storefront, Featured (⭐), Reserved (⏳), and all 3 view/click analytics cards remain visible and editable.
3. **Token Visibility Security**:
   - Authenticated non-superusers (Managers & Assistants) never see `#clauseGuardTokenSavings` or token counts in `product_detail.html` or flash messages from `POST /products/<pk>/verify-compliance/`.
   - Authenticated `is_superuser=True` retains both `#clauseGuardTokenSavings` and token savings in the flash message.
4. **Quality Gates**: Zero overflow across Desktop, `390×844`, `360×800`, and `320×711`; ES/EN translations compiled; `ruff`, `manage.py check`, and full `manage.py test` pass 100%.
