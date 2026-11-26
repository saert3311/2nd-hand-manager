# Concept Brief: SaaS Plan Management & Dynamic Landing (Phase 60D)

## Problem Statement
Platform Superadmins can currently customize per-tenant overrides in `/platform-admin/`, but cannot create, configure (names, bilingual descriptions, pricing, caps, monthly AI credits, credit weights, and enabled feature flags), or enable/disable subscription **Plan** templates without editing raw JSON in Django Admin. Furthermore, `seed_default_plans()` overwrites live admin edits via `update_or_create()`, `get_default_plan()` checks `code="free-trial"` ahead of `is_default=True`, and `saas/landing.html` hardcodes plan descriptions, starter limits (`50` / `100`), and a fixed 3-column grid that looks lopsided when launching with only the Basic plan active.

## Target Audience
- **Platform Superadmin (Rápido Pack Operator):** Launches with only the Basic (`free-trial`) plan active and public, tweaks plan limits, AI credits, credit weights, and feature flags dynamically from `/platform-admin/plans/`, and rolls out superior tiers (`solo-pro`, `shop-team`, or custom private/public plans) at runtime without code changes or redeploys.
- **Prospective SaaS Visitors (`rapidopack.es`):** Always see accurate, bilingual (ES/EN) live plan limits and a balanced centered pricing layout whether 1, 2, or 3+ public plans are active.

## Core Solution (Direction A — Lean Plan Manager + Safe Force-Migration)
1. **Bilingual & Visibility Schema (`Plan` additions, Migration `0035`)**:
   - Add `name_es`, `description_es`, `is_public` (separates *"usable in system"* `is_active` from *"shown on `rapidopack.es` landing"* `is_public`), and `display_order`, plus `get_localized_name()` / `get_localized_description()` helpers.
   - Seed launch-ready rollout defaults: `free-trial` (`is_active=True, is_public=True, is_default=True`), `solo-pro` (`is_active=False, is_public=False`), `shop-team` (`is_active=False, is_public=False`), `unlimited` (`is_active=True, is_public=False, is_unlimited=True`).
   - Fix `seed_default_plans()` to be non-clobbering (`get_or_create`, with opt-in `--reset` on `manage.py seed_saas_plans`) and fix `get_default_plan()` to honor `is_default=True, is_active=True, is_unlimited=False` first.
2. **Transactional Plan Service (`inventory/services/plan_service.py`) & Guardrails**:
   - Clean service operations: `create_plan`, `update_plan`, `set_plan_active`, `set_plan_public`, `set_default_plan`, `clone_plan`.
   - **Mandatory Force-Migration on Disable:** Disabling a plan with `0` subscribers disables immediately; disabling a plan with `>= 1` subscribers requires picking an active non-unlimited `target_plan` and migrates all subscribers atomically inside `transaction.atomic()`. Migrated tenants keep their current-period `ai_credits_balance` by default, with an optional `sync_credits` checkbox to reset their balance to the target plan's monthly allowance (recording an `AICreditLedger` `plan_migration_sync` entry).
   - **Hard Safety Guardrails:** `unlimited` cannot be disabled, deleted, or made public; the last remaining active non-unlimited plan cannot be disabled; disabling the current `is_default=True` plan promotes the migration target (or another active non-unlimited plan); inactive plans cannot be marked `is_public=True`.
3. **Superadmin `/platform-admin/plans/` UI (No Raw JSON)**:
   - Plan Directory (`/platform-admin/plans/`), Create/Edit Form (`/platform-admin/plans/new/`, `/platform-admin/plans/<id>/`), quick toggle POST actions (`Enable/Disable`, `Publish/Hide`, `Set Default`, `Clone`), and a native `<dialog id="disablePlanModal">` for force-migrating active subscribers.
4. **Adaptive Dynamic Public Landing (`saas/landing.html`)**:
   - Hero allowance box & subcopy reflect live `default_plan` values; plan cards use localized DB copy without hardcoded `plan.code` branches inside an adaptive `1 / 2 / 3+` centered grid.

## Explicitly Not Doing
- External HTTP REST / webhook API endpoints or API tokens for plans (runtime toggles live cleanly in `/platform-admin/` + `plan_service.py`).
- Separate `PlanAuditLog` database model (standard Django messages + existing `AICreditLedger` handle feedback & credit sync traceability).
- Stripe Checkout / Stripe Price API auto-sync (preserving editable `stripe_price_id` string field for future Phase 61 Stripe wiring).
- Hard-deleting plans (`Plan` deactivation + forced tenant migration preserves foreign-key integrity cleanly).
- Bulk credit-sync on regular plan edits (balance sync is scoped strictly to the explicit optional checkbox during force-migration).

## Success Criteria
- Fresh environment renders only the Basic (`Free Trial` / `Prueba Gratis`) plan on `rapidopack.es` in a centered responsive layout with zero horizontal overflow down to `320×711`.
- Superadmin can edit EN/ES plan names, descriptions, pricing, caps, monthly credits, parameterized credit weights, and all 7 canonical feature flags from `/platform-admin/plans/`.
- Disabling a plan with subscribers requires a valid active target plan, migrates subscribers atomically, optionally syncs credits with ledger audit, and promotes `is_default` cleanly.
- 100% pass across `ruff check .`, `manage.py check`, `compile_locales`, `makemigrations --check --dry-run`, full test suite, and Tier 1 + Tier 2 post-implementation audits.
