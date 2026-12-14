# Spec: Early Trial Conversion & First-Invoice Payment (`early-trial-conversion`)

- **Module ID:** `early-trial-conversion`
- **Capability Map:** [`docs/prds/CAPABILITY-MAP-saas-turnstile-and-early-trial.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/stripe_subscription_trials_setup/docs/prds/CAPABILITY-MAP-saas-turnstile-and-early-trial.md)
- **Depends On:** `—`
- **Phase:** 63 (`feat/saas-turnstile-and-early-trial-conversion`)
- **Predecessor Spec:** [`docs/prds/PRD-stripe-subscriptions-wave1.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/stripe_subscription_trials_setup/docs/prds/PRD-stripe-subscriptions-wave1.md)

---

## 1. Objective

Enable Workspace Owners/Managers on an active Stripe `TRIALING` subscription (such as the Essential 14-day trial with 20 non-recharging trial AI credits) to voluntarily end their trial early and pay their first recurring invoice (`9.90 € + 21% IVA`) **anytime during the trial** — especially after consuming all trial credits — so they immediately unlock their full monthly AI credit allowance (`100` credits) and transition cleanly to `ACTIVE` status without waiting 14 days.

### Confirmed Product Rules
1. **Eligibility Window:** Available **anytime during an active Stripe `TRIALING` subscription** (not restricted solely to `ai_credits_balance == 0`, though surfaced most prominently when trial credits reach `0`).
2. **Scope & Permissions:** Restricted to Workspace Owners/Managers (`@manager_required`) on `SubscriptionStatus.TRIALING` with `billing_provider == BillingProvider.STRIPE` and a valid `stripe_subscription_id` (`is_unlimited=False`). Legacy `free-trial` and `MANUAL` plans do not expose this action.
3. **Credit Semantics:** On paid invoice settlement, `ai_credits_balance` resets to the plan's full monthly allowance (`plan.monthly_ai_credits`, e.g., `100`) and `ai_credits_used_period = 0` — unused trial credits do **not** roll over or stack on top.
4. **3DS / SCA & Payment Failure Handling:** If Stripe requires Strong Customer Authentication (3D Secure) or cannot immediately pay the invoice on the saved payment method (`status="open"` + `hosted_invoice_url`), redirect the user (`303 See Other`) to Stripe's hosted invoice payment page (`hosted_invoice_url`) so they can authenticate or update their card and settle the invoice; the existing `invoice.paid` webhook then activates `ACTIVE` and unlocks monthly credits.
5. **Customer-Facing Copy Boundary:** Zero `"Stripe"` branding in customer-facing templates or user-visible error messages (use generic online payment wording per Phase 61 generic-copy convention).

### User Stories
- **Essential Trial Subscriber who exhausted their 20 trial AI credits on day 2:** Sees a high-contrast trial banner on `/account/`, `/billing/subscribe/`, and quota-exhausted notices offering **"Activate Full Plan Now"** (`9.90 € + 21% VAT` / `IVA`), opens an accessible confirmation dialog reviewing the immediate charge and `100` monthly AI credits unlock, confirms once, and is immediately upgraded to `ACTIVE` with `100` credits (or redirected to the hosted invoice page if their bank requires 3DS).
- **Essential Trial Subscriber who still has trial credits remaining:** Can already convert early from `#accountTrialBanner` on `/account/` or the Essential card on `/billing/subscribe/` whenever they choose to lock in full monthly capacity.
- **Sourcing Assistant in a trialing workspace whose trial credits hit `0`:** Sees clear non-billing guidance instructing them to ask their workspace manager/owner to activate the full plan, and receives `403` if attempting to invoke `POST /billing/end-trial/`.

---

## 2. Tech Stack & Architecture

- **Framework & SDK:** Django `5.2 LTS`, Python `3.13`, `stripe` Python SDK (`inventory/services/stripe_service.py`), Tailwind CSS, Vanilla HTML `<dialog>`.
- **Stripe Early-Conversion Service (`inventory/services/stripe_service.py`):**
  - Extract shared idempotent helper `_apply_paid_invoice_to_subscription(locked_sub, *, org, stripe_sub, invoice_id: str, amount_paid: int, early_conversion: bool = False) -> tuple[bool, int]`:
    - Used by **both** `_handle_invoice_paid` webhook processing and synchronous `end_trial_and_pay_now()` settlement inside `with transaction.atomic(): ... select_for_update()`.
    - Guarantees idempotency via `locked_sub.last_paid_invoice_id == invoice_id`: whichever settles first (synchronous return from `pay()` or asynchronous `invoice.paid` webhook) unlocks `monthly_ai_credits` **exactly once** and logs `AICreditLedger(action_key="stripe_cycle_reset", ...)`.
  - Add `end_trial_and_pay_now(organization) -> dict`:
    1. Validate `IS_SAAS_MODE`, `is_stripe_configured()`, non-unlimited `Subscription` in `SubscriptionStatus.TRIALING` with `billing_provider == BillingProvider.STRIPE` and non-empty `stripe_subscription_id` (otherwise raise `StripeBillingError` with user-friendly generic copy).
    2. Call `stripe.Subscription.modify(sub.stripe_subscription_id, trial_end="now", proration_behavior="none", cancel_at_period_end=False, expand=["latest_invoice"], idempotency_key=f"end_trial_now:{sub.pk}:{sub.stripe_subscription_id}", api_key=secret_key)`.
       - Note on Stripe `trial_end="now"` + idempotency: if a customer previously clicked **End Trial**, landed on `hosted_invoice_url` for 3DS, backed out, and clicked again, Stripe may return an already-`active`/`past_due`/`trialing` subscription with an `open` `latest_invoice`; inspect `latest_invoice` cleanly rather than failing if `invoice.status == "open"`!
    3. Resolve `latest_invoice` (retrieve via `stripe.Invoice.retrieve(latest_invoice_id, api_key=secret_key)` if returned as an ID string):
       - If `invoice.status == "draft"`: call `stripe.Invoice.finalize_invoice(invoice_id, api_key=secret_key)`.
       - If `invoice.status == "open"`: attempt `stripe.Invoice.pay(invoice_id, api_key=secret_key)` inside `try ... except (stripe.CardError, stripe.InvalidRequestError)`. On `CardError` or `InvalidRequestError`, re-retrieve `invoice = stripe.Invoice.retrieve(invoice_id, api_key=secret_key)` to inspect updated `status` and `hosted_invoice_url`.
    4. Branch on `invoice.status`:
       - If `"paid"`: refresh `stripe_sub = stripe.Subscription.retrieve(sub.stripe_subscription_id, api_key=secret_key)` if needed, call `_apply_paid_invoice_to_subscription(..., early_conversion=True)` atomically, and return `{"outcome": "paid", "invoice_id": invoice_id, "hosted_invoice_url": None, "subscription": updated_sub}`.
       - If `"open"` and `hosted_invoice_url` (validated HTTP/HTTPS URL) exists: sync non-credit fields (`trial_end`, `cancel_at_period_end=False`, `current_period_start/end` if present — **do not** grant monthly credits or overwrite `ai_credits_balance` yet) and return `{"outcome": "action_required", "invoice_id": invoice_id, "hosted_invoice_url": hosted_invoice_url, "subscription": sub}`.
       - Otherwise raise `StripeBillingError(_("Unable to finalize the first invoice automatically. Please check your payment method in the billing portal."))`.
- **Entitlements Snapshot (`inventory/services/entitlements_service.py`):**
  - Add boolean flags to `get_entitlement_snapshot()`:
    - `"can_end_trial_early"`: `sub.billing_provider == BillingProvider.STRIPE and bool(sub.stripe_subscription_id) and sub.status == SubscriptionStatus.TRIALING and not plan.is_unlimited`
    - `"trial_credits_exhausted"`: `sub.status == SubscriptionStatus.TRIALING and int(sub.ai_credits_balance) <= 0`
- **Views & Routing (`inventory/views_billing.py`, `inventory/urls.py`):**
  - Add `path("billing/end-trial/", billing_end_trial_view, name="billing_end_trial")` (`@manager_required`, `@require_POST`, `_require_saas_mode()`).
  - Resolve safe return redirect target (`inventory:billing_subscribe` when `next == "subscribe"`, otherwise `inventory:account_dashboard`).
  - Handle `"paid"` -> success flash message (`_("Your %(plan)s subscription is now active and %(credits)s monthly AI credits have been unlocked.")`) -> redirect to `inventory:account_dashboard`.
  - Handle `"action_required"` -> `HttpResponseRedirect(result["hosted_invoice_url"], status=303)`.
  - Handle `"already_active"` -> info flash -> redirect to `inventory:account_dashboard`.
  - Handle `StripeBillingError` -> error flash -> redirect safely.
  - Extend `billing_subscribe_view`: compute `is_current_trial_plan` on `plan_cards` (`is_current_plan and sub.status == SubscriptionStatus.TRIALING and sub.billing_provider == BillingProvider.STRIPE and bool(sub.stripe_subscription_id)`) and `stripe_configured`.
  - **Sandbox Billing Lab Test Trigger (`inventory/views_platform_billing.py`, `inventory/urls.py`, `platform_admin/billing_lab.html`):**
    - Add `POST /platform-admin/billing-lab/end-trial/` (`platform_admin_billing_test_end_trial_view`, `@platform_admin_required`, `@require_POST`, `_require_saas_mode()`, `_require_sandbox_mode()`), invoking `end_trial_and_pay_now(sandbox_org)` on the Sandbox scratch workspace (handling `"paid"`, `"action_required"` `303` redirect to `hosted_invoice_url`, `"already_active"`, and `StripeBillingError`).
    - Render `#endSandboxTrialBtn` (**"Test End Trial Now"**) inside the Sandbox card on `platform_admin/billing_lab.html`, disabled unless `sandbox_sub and sandbox_sub.status == 'trialing' and sandbox_sub.stripe_subscription_id`.
- **UI Templates (Mobile-First, OPPO A74 `360×800` & `320×711`, Bilingual EN/ES, Zero `"Stripe"` Public Copy):**
  - `inventory/templates/saas/_end_trial_modal.html`: Reusable semantic `<dialog id="endTrialConfirmModal" closedby="any">` summarizing:
    - Plan name (`{{ entitlements.plan_localized_name|default:entitlements.plan_name }}`)
    - Immediate invoice amount (`{{ entitlements.monthly_price_eur }} € + 21% VAT` / `IVA`)
    - Immediate unlock of `{{ entitlements.monthly_ai_credits }}` monthly AI credits (trial credits do not stack) & new monthly billing anchor starting today.
    - Explicit POST submit button (`#confirmEndTrialSubmitBtn` -> `{% url 'inventory:billing_end_trial' %}`) + Cancel button.
  - `inventory/templates/inventory/account.html`:
    - Upgrade `#accountTrialBanner` when `entitlements.trial_credits_exhausted` (`bg-amber-50 border-amber-300 text-amber-950` + urgent heading `"Trial AI credits used up — activate your full plan now"`), keeping calm `#E6F8F7` style when credits remain.
    - Render `#openEndTrialModalBtn` inside `#accountTrialBanner` whenever `can_manage and entitlements.can_end_trial_early` (clicking opens `#endTrialConfirmModal` via `showModal()`), and include `_end_trial_modal.html`.
  - `inventory/templates/saas/billing_subscribe.html`:
    - For `card.is_current_trial_plan`: replace dead-end `"Current Active Plan"` box with a `"Current Trial Plan"` badge plus `#openEndTrialSubscribeBtn` (`"End Trial & Activate Now"`) when `can_manage` and `stripe_configured`, opening `#endTrialConfirmModal` (`next="subscribe"`).
  - `inventory/templates/inventory/_plan_quota_bar.html` & `inventory/templates/inventory/entitlement_denied.html`:
    - When `org_entitlements.subscription_status == 'trialing'` and AI credits are exhausted (`ai_capacity_level == 'exhausted'` or `denied_code == 'insufficient_credits'`): show trial-specific callout text (for Managers: inviting them to activate their full plan now to unlock monthly credits immediately via `/account/`; for Assistants: instructing them to contact their workspace owner/manager).
- **Database Migrations:** None (`0` migrations).
- **Storefront Isolation:** Zero edits inside `storefront/`.

---

## 3. Commands

```powershell
# 1. Lint & Style Check (Ruff)
C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\ruff.exe check .

# 2. Django System Check
C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\python.exe manage.py check

# 3. Migration Consistency Check
C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run

# 4. Compile Bilingual Translation Catalogs
C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\python.exe manage.py compile_locales

# 5. Targeted Billing & Entitlements Test Suites
Remove-Item Env:\APP_MODE -ErrorAction SilentlyContinue
C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\python.exe manage.py test tests.test_stripe_billing tests.test_entitlements_credits

# 6. Full Automated Test Suite (zero failures required)
C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\python.exe manage.py test
```

---

## 4. Project Structure

```text
inventory/
  services/
    stripe_service.py                              -> Shared _apply_paid_invoice_to_subscription() + end_trial_and_pay_now()
    entitlements_service.py                        -> Add can_end_trial_early and trial_credits_exhausted to get_entitlement_snapshot()
  views_billing.py                                 -> Add billing_end_trial_view (POST) & expose is_current_trial_plan on billing_subscribe_view
  views_platform_billing.py                        -> Add platform_admin_billing_test_end_trial_view (POST Sandbox-only)
  urls.py                                          -> Register billing_end_trial and platform_admin_billing_test_end_trial
  templates/
    saas/_end_trial_modal.html                     -> Semantic <dialog> confirming immediate charge & monthly credit unlock
    saas/billing_subscribe.html                    -> Render "End Trial & Activate Now" button on trialing card + include modal
    inventory/account.html                         -> Upgrade #accountTrialBanner CTA + include modal
    inventory/_plan_quota_bar.html                 -> Trial-exhausted prompt when subscription_status == 'trialing'
    inventory/entitlement_denied.html              -> Trial-exhausted helper link to /account/ for managers
    platform_admin/billing_lab.html                -> Add #endSandboxTrialBtn ("Test End Trial Now") in Sandbox card
locale/es/LC_MESSAGES/
  django.po & django.mo                            -> Bilingual ES strings for modal, banners, & flash messages
tests/
  test_stripe_billing.py                           -> Early conversion service, idempotency, 3DS redirect, RBAC, UI & Playwright viewport tests
  test_entitlements_credits.py                     -> Snapshot flags & trial-exhausted quota copy tests
```

---

## 5. Code Style

```python
def end_trial_and_pay_now(organization) -> dict:
    """
    Terminates an active Stripe TRIALING subscription immediately (`trial_end='now'`),
    attempts collection of the first recurring invoice, and either unlocks full monthly
    AI credits idempotently or returns a Stripe `hosted_invoice_url` for 3DS/SCA action.
    """
    if not getattr(settings, "IS_SAAS_MODE", False):
        raise StripeBillingError(_("Online billing is only active in SaaS mode."))

    secret_key = _require_secret_key()
    sub = get_or_create_subscription(organization)
    if (
        sub.billing_provider != BillingProvider.STRIPE
        or not (sub.stripe_subscription_id or "").strip()
        or sub.plan.is_unlimited
    ):
        raise StripeBillingError(_("Early plan activation is only available for online trial subscriptions."))

    if sub.status == SubscriptionStatus.ACTIVE:
        return {"outcome": "already_active", "invoice_id": None, "hosted_invoice_url": None, "subscription": sub}
    if sub.status not in (SubscriptionStatus.TRIALING, SubscriptionStatus.PAST_DUE):
        raise StripeBillingError(_("Your workspace does not have an active trial eligible for early activation."))
```

- Enforce `select_for_update()` inside `transaction.atomic()` when transitioning `Subscription` state and creating `AICreditLedger` entries.
- Use `HTTP_URL_VALIDATOR` (or strict `https://` check) before redirecting to `hosted_invoice_url`.
- Never render `"Stripe"` in public/subscriber UI text; use generic wording (*"secure payment page"*, *"first monthly invoice"*, *"online payment"*).
- Ensure `endTrialConfirmModal` works cleanly at `360×800` and `320×711` with `w-[calc(100%-1.5rem)]`, `min-h-[44px]` buttons, and zero `alert()`/`confirm()`.

---

## 6. Testing Strategy

1. **Stripe Early Conversion Service & Webhook Idempotency (`tests/test_stripe_billing.py`):**
   - Immediate `paid` settlement: mocks `Subscription.modify(trial_end="now", ...)` returning an already-paid `latest_invoice` -> moves `sub.status` to `ACTIVE`, resets `ai_credits_balance` from `20` (or `0` or `12`) to `100` (`monthly_ai_credits`), sets `last_paid_invoice_id`, clears `cancel_at_period_end=False`, and writes one `AICreditLedger("stripe_cycle_reset", ...)` row.
   - Draft invoice settlement: mocks `latest_invoice.status == "draft"` -> calls `Invoice.finalize_invoice()` then `Invoice.pay()` -> unlocks `100` credits on `"paid"`.
   - Webhook replay after synchronous settlement: replays `_handle_invoice_paid` with the same `invoice_id` -> `summary["dedup"] == "already_applied"`, zero second credit grant or ledger duplicate.
   - EU 3DS / `CardError` fallback: mocks `Invoice.pay()` raising `stripe.CardError` while retrieved invoice stays `open` with `hosted_invoice_url` -> returns `outcome="action_required"`, view returns `303` redirect to `hosted_invoice_url`, subscription credits remain unchanged until `invoice.paid` webhook arrives.
   - Untrusted URL defense & invalid state guards: rejects non-`TRIALING` / `MANUAL` / `free-trial` / `is_unlimited` workspaces cleanly with `StripeBillingError`.
2. **View RBAC, UI Templates & Responsive Checks (`tests/test_stripe_billing.py`, `tests/test_entitlements_credits.py`):**
   - `POST /billing/end-trial/` returns `404` when `IS_SAAS_MODE=False`, `403` for `assistant`, `405` on `GET`, and enforces `@login_required`.
   - `/account/` and `/billing/subscribe/` display `#openEndTrialModalBtn` / `#openEndTrialSubscribeBtn` + `#endTrialConfirmModal` for trialing Owners/Managers (both when `credits > 0` and urgently when `credits == 0`), hide them for Assistants and `ACTIVE`/`free-trial` workspaces, render zero `"Stripe"` words, and translate cleanly in ES (`Activar plan completo ahora`, `IVA`, etc.).
   - Playwright check across `1440×900`, `390×844`, `360×800`, and `320×711` opens `#endTrialConfirmModal` on `/account/` and asserts zero horizontal overflow (`scrollWidth <= clientWidth`).

---

## 7. Boundaries

- **Always do:**
  - Keep credit unlocking strictly idempotent across synchronous `pay()` and asynchronous `invoice.paid` webhooks via `last_paid_invoice_id`.
  - Keep customer-facing copy free of `"Stripe"` wording.
  - Run all 5 mandatory quality gates (`ruff`, `check`, `makemigrations --check --dry-run`, `compile_locales`, full `manage.py test`) and Tier 2 live browser audit before requesting merge.
- **Ask first:**
  - Whether to also expose an optional *"Test End Trial Now"* shortcut inside internal `/platform-admin/billing-lab/`.
  - Merging into `master` or pushing `origin/master`.
- **Never do:**
  - Stack/roll over remaining trial credits on top of `monthly_ai_credits` (confirmed rule: reset to monthly allowance).
  - Charge a subscription or convert credits without an explicit confirmation dialog click.
  - Touch `storefront/` files or commit `.env`/Stripe keys.

---

## 8. Success Criteria

- [ ] A workspace Owner/Manager in `TRIALING` status on a Stripe-backed plan (with `20` credits or `0` credits remaining) can convert early from `/account/` or `/billing/subscribe/` via an accessible confirmation `<dialog>` and `POST /billing/end-trial/`.
- [ ] Synchronous invoice payment sets `status=ACTIVE`, clears `cancel_at_period_end`, resets `ai_credits_balance` to `plan.monthly_ai_credits` (`100` for Essential), records a single `AICreditLedger` entry, and ignores duplicate `invoice.paid` webhook delivery.
- [ ] If payment requires 3DS/SCA or updated card confirmation, `POST /billing/end-trial/` returns a `303` redirect to Stripe's `hosted_invoice_url` without pre-granting monthly credits.
- [ ] Zero `"Stripe"` strings appear in customer-facing templates or user-visible error messages in EN or ES.
- [ ] Platform Admin Sandbox Billing Lab exposes `"Test End Trial Now"` (`POST /platform-admin/billing-lab/end-trial/`) locked to `is_stripe_test_mode()` and `@platform_admin_required`.
- [ ] All UI banners, buttons, and `<dialog>` render with `0` horizontal overflow at `1440×900`, `390×844`, `360×800`, and `320×711`, and 100% of automated tests pass.

---

## 9. Open Questions

- Resolved: `"Test End Trial Now"` helper approved for `/platform-admin/billing-lab/` in Sandbox mode.
