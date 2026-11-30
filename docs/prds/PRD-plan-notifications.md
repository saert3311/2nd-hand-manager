# Spec: Plan-Gated Web Push Notifications (`plan-notifications`)

- **Module ID:** `plan-notifications`
- **Depends On:** `—` (Layer 0)
- **Phase:** 60H (`saas_feature_flags_mvp`)
- **Related Capability Map Order:** `plan-notifications` → `subscriber-account`

---

## 1. Objective

Control Web Push notification access (`push_notifications`) per SaaS subscription `Plan` and per-organization `OrganizationFeatureOverride`, enabling push notifications by default for `shop-team` and `unlimited` (Tenant #1) while keeping `free-trial` and `solo-pro` clean and uncluttered without push controls.

### User Stories
- **Platform Superadmin:** Can toggle `push_notifications` on any plan in `/platform-admin/plans/` (or grant/revoke it per organization in `/platform-admin/organizations/<id>/`).
- **Free Trial / Solo Pro Subscriber:** Does not see Web Push toggle or test buttons in the desktop or mobile navbar (`base.html`), and receives an HTTP `403 Forbidden` JSON error if calling `/api/push/subscribe/` or `/api/push/test/`.
- **Shop & Team / Unlimited Subscriber:** Sees the existing desktop `#push-toggle-btn` / `#push-test-btn` and mobile drawer push toggle cleanly, can subscribe/unsubscribe/test alerts, and receives live clarification doubt, intake batch, and out-of-sync push alerts.
- **Downgraded Subscriber:** Can still call `/api/push/unsubscribe/` to clean up stale browser registrations even after losing the `push_notifications` entitlement, while server-side push dispatchers skip sending alerts to organizations lacking `push_notifications`.

---

## 2. Tech Stack & Boundaries Across Layers

- **Framework:** Django `5.2 LTS`, PostgreSQL / SQLite, `pywebpush` (VAPID Web Push)
- **Canonical Feature Key:** `"push_notifications"` appended to `CANONICAL_FEATURE_FLAGS` in `inventory/models.py`
- **Plan Metadata & Defaults:**
  - Added to `FEATURE_FLAG_META` (`inventory/services/plan_service.py`)
  - Added to `DEFAULT_PLANS_SPEC` (`inventory/services/entitlements_service.py`):
    - `free-trial`: `False`
    - `solo-pro`: `False`
    - `shop-team`: `True`
    - `unlimited`: `True`
- **Schema & Backfill Migration (`0037`):** Adds `push_notifications` into existing DB `Plan.feature_flags` JSON rows without overwriting explicitly toggled values (`True` for `shop-team` and `is_unlimited=True`; `False` otherwise when key absent).
- **Entitlement & Dispatcher Contract:**
  - `inventory/views.py`: `push_subscribe_view` and `push_test_view` resolve `request.organization` (falling back via `resolve_user_organization(request.user)`) and check `has_feature(org, "push_notifications")`; if `False`, return HTTP `403` JSON (`{"error": ..., "feature": "push_notifications"}`). `push_unsubscribe_view` stays accessible regardless of plan status.
  - `inventory/services/push_service.py`: `send_push_to_user` and `send_push_to_group` short-circuit returning `0` if `has_feature(resolved_org, "push_notifications")` is `False` (resolving `resolve_user_organization(user)` cleanly when `organization is None` on `send_push_to_user`).
  - `inventory/services/intake_batch_service.py`: batch processor checks `has_feature(session.organization, "push_notifications")` cleanly before dispatching consolidated push alerts.
- **Navbar Visibility (`inventory/context_processors.py`, `inventory/templates/inventory/base.html`):**
  - `pwa_push(request)` adds `"push_feature_enabled": has_feature(org, "push_notifications")` (`False` for unauthenticated requests or org-less non-staff users; `True` when unlocked).
  - `inventory/templates/inventory/base.html` wraps desktop `#push-toggle-btn` / `#push-test-btn`, mobile drawer `#mobile-push-toggle-btn` / `#mobile-push-test-btn`, and client-side push initialization behind `{% if push_feature_enabled %}` so disabled plans show no push buttons and zero `🔒 Pro` paywall chrome.

---

## 3. Commands

```powershell
# Lint & Django system check
.venv\Scripts\ruff.exe check .
.venv\Scripts\python.exe manage.py check

# Generate & apply migration, verify zero drift
.venv\Scripts\python.exe manage.py makemigrations
.venv\Scripts\python.exe manage.py migrate
.venv\Scripts\python.exe manage.py makemigrations --check --dry-run

# Compile locales & run targeted + full test suite
.venv\Scripts\python.exe manage.py compile_locales
.venv\Scripts\python.exe manage.py test tests.test_pwa_push tests.test_entitlements_credits tests.test_plan_management
.venv\Scripts\python.exe manage.py test
```

---

## 4. Project Structure

```text
inventory/
  models.py                      → CANONICAL_FEATURE_FLAGS += ("push_notifications",)
  migrations/0037_*.py           → Backfill Plan.feature_flags["push_notifications"]
  services/entitlements_service.py → DEFAULT_PLANS_SPEC push_notifications defaults
  services/plan_service.py       → FEATURE_FLAG_META entry for push_notifications
  services/push_service.py       → Entitlement check before sending user/group push
  services/intake_batch_service.py → Tenant push entitlement check before batch send
  context_processors.py          → pwa_push exposes push_feature_enabled
  views.py                       → 403 gate on push_subscribe_view & push_test_view
  templates/inventory/base.html  → Hide navbar push UI cleanly when not push_feature_enabled
tests/
  test_plan_notifications.py     → Entitlement, dispatcher, API 403, UI hiding & admin override tests
```

---

## 5. Code Style & Patterns

```python
org = getattr(request, "organization", None)
if org is None:
    org, _ = resolve_user_organization(request.user)
if org is not None and not has_feature(org, "push_notifications"):
    return JsonResponse(
        {
            "error": _("Push notifications are not enabled on your current plan."),
            "feature": "push_notifications",
        },
        status=403,
    )
```

- Reuse `has_feature()` from `inventory.services.entitlements_service`; never duplicate override/plan resolution logic.
- Guard all user-facing strings with `gettext` / `{% trans %}` and update both `es` and `en` catalogs.

---

## 6. Testing Strategy

- **Unit Tests:** Verify `DEFAULT_PLANS_SPEC` (`free-trial=False`, `solo-pro=False`, `shop-team=True`, `unlimited=True`), `normalize_feature_flags`, migration `0037` backfill preservation, and `send_push_to_user` / `send_push_to_group` / `send_out_of_sync_notification` returning `0` without invoking `pywebpush` when `push_notifications=False`.
- **View & Integration Tests:** Verify `/api/push/subscribe/` and `/api/push/test/` return `403` when `push_notifications=False` and `200`/`503` when enabled (or overridden to `True` in `/platform-admin/`); verify `/api/push/unsubscribe/` remains `200` regardless; verify `/dashboard/` hides `#push-toggle-btn` when disabled and renders it when enabled; verify Tenant #1 remains enabled by default.
- **Playwright / Browser Check:** Confirm desktop navbar (`1024×768` & `1440×900`) and mobile drawer (`360×800`, `320×711`) stay aligned cleanly both with and without push controls.

---

## 7. Boundaries

- **Always:** Gate at both template (`push_feature_enabled`) and backend API/service layers; keep `unsubscribe` open; keep `storefront/` untouched.
- **Ask First:** Changing default `push_notifications` inclusion on `free-trial` or `solo-pro` after launch, or adding an upgrade paywall badge in place of hiding.
- **Never:** Delete existing `PushSubscription` rows automatically on plan downgrade, or expose Web Push prompts/controls to anonymous or storefront visitors.

---

## 8. Success Criteria

- [ ] `push_notifications` is controllable in `/platform-admin/plans/` and `/platform-admin/organizations/<id>/` without raw JSON edits.
- [ ] New `free-trial` and `solo-pro` plans seed with `push_notifications: false`; `shop-team` and `unlimited` seed with `push_notifications: true`.
- [ ] Navbar (`base.html`) omits all Web Push controls when `push_feature_enabled` is `False` (zero `🔒 Pro` push pill shown).
- [ ] `POST /api/push/subscribe/` and `POST /api/push/test/` return `403` when disabled; `POST /api/push/unsubscribe/` returns `200`; server dispatchers skip disabled orgs cleanly.
- [ ] Zero regressions in existing `tests.test_pwa_push`, `tests.test_plan_management`, and `tests.test_entitlements_credits`.

---

## 9. Open Questions

- None blocking Phase 2 planning.
