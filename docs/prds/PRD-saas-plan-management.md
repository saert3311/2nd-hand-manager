# PRD: SaaS Plan Management & Dynamic Landing (Phase 60D)

## 1. Objective & Scope

### Problem Statement
While Tenant #1 and pilot SaaS tenants can already have per-organization overrides edited in `/platform-admin/organizations/<id>/`, Platform Superadmins cannot manage subscription **Plan** templates without raw JSON edits in Django Admin. In addition:
1. `seed_default_plans()` uses `update_or_create()`, clobbering manual Superadmin edits to plan limits, credits, feature flags, or active state on re-seed.
2. `get_default_plan()` checks `code="free-trial"` before `is_default=True, is_active=True`, preventing designation of a new default signup plan.
3. `Plan` lacks Spanish localized `name_es` / `description_es` fields and lacks an `is_public` switch separate from `is_active` for rolling out tiers gradually or keeping private pilot/VIP plans off the public `rapidopack.es` landing page.
4. `saas/landing.html` hardcodes starter limits (`50` / `100`), plan descriptions by slug, and a fixed 3-column grid.

### Capability Overview (`Phase 60D`)
1. **Plan Schema Evolution (Migration `0035`)**:
   - Add `name_es`, `description_es`, `is_public` (`default=False`), and `display_order` (`default=10`) to `Plan`, update default ordering to `["display_order", "monthly_price_eur", "id"]`, and expose `get_localized_name(lang=None)` and `get_localized_description(lang=None)`.
   - Seed launch rollout state cleanly: `free-trial` (`is_active=True, is_public=True, is_default=True`), `solo-pro` (`is_active=False, is_public=False`), `shop-team` (`is_active=False, is_public=False`), `unlimited` (`is_active=True, is_public=False, is_unlimited=True`). Data migration disables unsubscribed `solo-pro`/`shop-team` plans safely without touching any plan already assigned to a `Subscription`.
2. **Core Entitlements Fixes (`entitlements_service.py` & `seed_saas_plans.py`)**:
   - Make `seed_default_plans(reset=False)` non-clobbering (`get_or_create` by default; opt-in `--reset` CLI flag on `manage.py seed_saas_plans`).
   - Fix `get_default_plan(is_internal_store=False)` to prioritize `Plan.objects.filter(is_default=True, is_active=True, is_unlimited=False)` before fallback plans.
3. **Transactional Plan Service (`inventory/services/plan_service.py`)**:
   - Exposes `PlanValidationError`, `FEATURE_FLAG_META` (for all 7 `CANONICAL_FEATURE_FLAGS`: `ai_pricing`, `ai_web_search`, `ai_policy_analyzer`, `inventory_pallets`, `marketplace_sync`, `team_assistants`, `public_storefront`), `CREDIT_WEIGHT_META` (for all 4 `DEFAULT_CREDIT_WEIGHTS`: `intake_identify`, `copywriting`, `verify_compliance`, `web_search_research`), `create_plan()`, `update_plan()`, `set_plan_active()`, `set_plan_public()`, `set_default_plan()`, and `clone_plan()`.
   - Enforces mandatory force-migration when disabling a plan with active subscribers (`target_plan` active, non-unlimited, `target_plan.pk != plan.pk`), preserving subscriber `ai_credits_balance` by default unless `sync_credits=True` (which logs `AICreditLedger(action_key="plan_migration_sync")`), and automatically promoting the target/fallback active plan if the disabled plan was `is_default=True`.
   - Blocks disabling `is_unlimited` plans or the last active non-unlimited plan, and blocks marking `is_unlimited` or inactive plans `is_public=True`.
4. **Superadmin `/platform-admin/plans/` Console (`views_platform_plans.py`, `templates/platform_admin/`)**:
   - Structured HTML controls (no raw JSON), OPPO A74-safe (`360×800` & `320×711`, `min-w-0`, `flex-wrap`, `text-base sm:text-sm`, `|unlocalize` on numeric inputs), native `<dialog id="disablePlanModal">` for subscriber migration, and navigation links from `/platform-admin/` and `organization_detail.html`.
5. **Dynamic Adaptive Public Landing (`views_saas.py`, `saas/landing.html`)**:
   - Filters public landing cards by `is_active=True, is_public=True, is_unlimited=False`, resolves `default_plan = get_default_plan(False)`, drives hero allowance values & card copy dynamically from DB values, and adapts grid columns cleanly for `1`, `2`, or `3+` public plans.

---

## 2. URLs Added (under `inventory:` namespace)
- `GET /platform-admin/plans/` (`platform_admin_plans`)
- `GET, POST /platform-admin/plans/new/` (`platform_admin_plan_create`)
- `GET, POST /platform-admin/plans/<int:plan_id>/` (`platform_admin_plan_edit`)
- `POST /platform-admin/plans/<int:plan_id>/toggle-active/` (`platform_admin_plan_toggle_active`)
- `POST /platform-admin/plans/<int:plan_id>/toggle-public/` (`platform_admin_plan_toggle_public`)
- `POST /platform-admin/plans/<int:plan_id>/set-default/` (`platform_admin_plan_set_default`)
- `POST /platform-admin/plans/<int:plan_id>/clone/` (`platform_admin_plan_clone`)

All 7 endpoints are strictly gated by `@platform_admin_required` (`403` for non-superadmins) and POST-only actions enforce `@require_POST` (`405` on GET).
