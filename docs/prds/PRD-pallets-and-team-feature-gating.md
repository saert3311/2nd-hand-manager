# PRD: Pallets/Origin & Team Clarification Gating (Phase 60L — Module 1)

## 1. Objective & Scope

### Problem Statement
Plans without team/warehouse modules (`free-trial`, `solo-pro`, i.e. `inventory_pallets=False` and `team_assistants=False`) currently still display warehouse-specific UI and filters:
1. **Intake (`intake.html`, `product_intake_view`)**: Renders the `Product Origin` dropdown (`id_origin`) and pre-fills sticky `last_intake_origin` even when the organization has no access to Pallets & Providers (`inventory_pallets=False`).
2. **Dashboard Filters (`dashboard.html`, `dashboard_view`)**: Because `unassigned_products_count > 0` and `no_provider_count > 0`, both the **Pallet** filter (`#palletFilterForm`) and **Provider/Origin** filter (`#providerFilterForm`) still appear even on solo plans without Pallets & Suppliers.
3. **Product Detail Listing Form & Header (`product_detail.html`, `ProductUpdateForm`)**: Always displays `#product-pallet-badge`, `#product-provider-badge`, `Origin Pallet` (`id_pallet`), `Origin Provider` (`id_provider`), and `Acquisition Cost (€)` (`#acquisitionCostFieldGroup` / `id_acquisition_cost`).
4. **Product Detail Notes Tab (`product_detail.html`, `product_add_clarification_view`)**: Always renders the Manager dual-mode tab switcher (`Add Direct Note` vs `Ask Assistant (Doubt)` / `#panelAskDoubt`) even when multi-seat assistants (`team_assistants=False`) are not included in the plan.

Hiding those controls must also be **upgrade-safe**: if a workspace creates products on a solo plan and later upgrades to a Team plan (or temporarily downgrades and re-upgrades), no prior `pallet`, `provider`, or `acquisition_cost` values may be lost or overwritten.

### Capability Overview (`Phase 60L`)
1. **Gate Origin & Acquisition Cost behind `inventory_pallets` (`has_feature(org, "inventory_pallets")`)**:
   - **Intake (`inventory/views.py`, `inventory/forms.py`, `inventory/templates/inventory/intake.html`)**:
     - Pass `can_use_pallets = has_feature(org, "inventory_pallets")` to `intake.html` (`can_use_pallets` boolean flag).
     - Hide the `Product Origin` block in `intake.html` when `can_use_pallets=False`.
     - In `product_intake_view`, skip sticky `last_intake_origin` session read/write when `can_use_pallets=False`.
     - In `ProductIntakeForm`, enforce `allow_origin = has_feature(self.organization, "inventory_pallets")` so hidden/unauthorized POST `origin`/`pallet` values are ignored cleanly without erroring, keeping `pallet=None`, `provider=None` so future plan upgrades immediately unlock origin attribution cleanly.
   - **Dashboard Filters (`inventory/views.py`, `inventory/templates/inventory/dashboard.html`)**:
     - Pass `can_use_pallets = has_feature(org, "inventory_pallets")` into `dashboard_view` context.
     - When `can_use_pallets=False`, skip querying `available_pallets`, `available_providers`, `unassigned_products_count`, `no_provider_count`, ignore `?pallet=` and `?provider=` GET query filters, strip them from filter/reset query links in `dashboard.html`, and hide `#palletFilterForm` and `#providerFilterForm`.
   - **Product Detail & Safe Persistence (`inventory/views.py`, `inventory/forms.py`, `inventory/templates/inventory/product_detail.html`)**:
     - Expose `can_use_pallets` in `product_detail_view`.
     - When `can_use_pallets=False`, hide `#product-pallet-badge`, `#product-provider-badge`, `form.pallet`, `form.provider` (`providerAutoSyncHint` + JS listener guard), and `#acquisitionCostFieldGroup` (`form.acquisition_cost`).
     - **Upgrade/Downgrade Data Preservation**: In `ProductUpdateForm.clean()`, when `not has_feature(self.organization, "inventory_pallets")` (or controls omitted), restore `cleaned_data["pallet"]`, `cleaned_data["provider"]`, and `cleaned_data["acquisition_cost"]` from `self.instance` so saving edits on a solo/downgraded plan NEVER wipes stored warehouse/cost metadata.
2. **Gate "Ask Assistant (Doubt)" behind `team_assistants` (`has_feature(org, "team_assistants")`)**:
   - **Notes Tab (`inventory/views.py`, `inventory/templates/inventory/product_detail.html`)**:
     - Pass `can_use_team = has_feature(org, "team_assistants")` to `product_detail_view`.
     - When `can_use_team=False`, hide the Manager dual-mode switcher (`#tabBtnDirectNote` / `#tabBtnAskDoubt`) and `#panelAskDoubt`, showing `#panelDirectNote` ("Add Direct Note") directly by default. Any historical `pending_clarifications` / `resolved_clarifications` already attached to the item remain readable cleanly.
   - **Backend Guard (`product_add_clarification_view` in `inventory/views.py`)**:
     - Enforce `has_feature(org, "team_assistants")`; deny unentitled POSTs cleanly (`403` / friendly error redirect without modifying `product.status` or creating a `PENDING` clarification), while `product_add_direct_clarification_view` remains enabled for all plans.

---

## 2. Out of Scope
- Removing existing `pallet`, `provider`, or `clarifications` database columns/relationships (preserved for seamless tier upgrades).
- Modifying `storefront/` public catalog or `Plan` default seed flags (`shop-team` and `unlimited` already have `inventory_pallets=True` and `team_assistants=True`; `free-trial` and `solo-pro` have both `False`).

---

## 3. Acceptance Criteria
1. **Free Trial / Solo Pro (`inventory_pallets=False`, `team_assistants=False`)**:
   - `/intake/` renders without `id_origin`, and creating a product works cleanly with `pallet=None, provider=None`.
   - `/dashboard/` hides `#palletFilterForm` and `#providerFilterForm`.
   - `/products/<pk>/` hides pallet/provider header badges, `Origin Pallet`, `Origin Provider`, and `Acquisition Cost (€)`, AND updating title/price/notes preserves any previously stored `pallet`, `provider`, and `acquisition_cost` in DB.
   - `/products/<pk>/` Notes tab shows Direct Note directly without `#tabBtnAskDoubt` or `#panelAskDoubt`, and `POST /products/<pk>/clarifications/add/` is rejected when `team_assistants=False` while `add-direct/` succeeds.
2. **Team / Unlimited (`inventory_pallets=True`, `team_assistants=True`) & Plan Upgrade Path**:
   - Upgrading an organization's plan from `free-trial` to `shop-team` immediately surfaces Intake `id_origin`, Dashboard Pallet/Provider filters, Detail Pallet/Provider/Acquisition Cost fields (with prior saved data intact), and Ask Assistant Doubt mode.
3. **Quality Gates**: Zero horizontal overflow on Desktop, `390×844`, `360×800`, and `320×711`; EN & ES locales compiled; all Django tests + `ruff` + `check` pass.
