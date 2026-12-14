# Spec: SaaS Auth Cloudflare Turnstile Audit & Completion (`saas-auth-turnstile`)

- **Module ID:** `saas-auth-turnstile`
- **Capability Map:** [`docs/prds/CAPABILITY-MAP-saas-turnstile-and-early-trial.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/stripe_subscription_trials_setup/docs/prds/CAPABILITY-MAP-saas-turnstile-and-early-trial.md)
- **Depends On:** `—`
- **Phase:** 62 (`feat/saas-turnstile-and-early-trial-conversion`)
- **Predecessor Spec:** [`docs/prds/PRD-turnstile-auth-hardening.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/stripe_subscription_trials_setup/docs/prds/PRD-turnstile-auth-hardening.md)

---

## 1. Objective

Complete and harden Cloudflare Turnstile protection across every public SaaS authentication, registration, and user account recovery entry point so automated bots cannot abuse login, registration, email-verification resend, password reset request, or the final password reset confirmation endpoint, while giving human users clear bilingual feedback if a challenge expires or fails to load.

### What Already Exists vs. What Remains
- **Already wired:** `/login/` (`CustomLoginView` + `TurnstileAuthenticationForm`, `action="login"`), `/admin/login/` (`TurnstileAdminAuthenticationForm`, `action="admin_login"`), `/register/` and `/` `#registro` (`SaaSRegistrationForm`, `action="register"`), `/password-reset/` (`TurnstilePasswordResetForm`, `action="password_reset"`), `/verify-email/resend/` (`verify_email_resend_view`, `action="verify_resend"`), fail-closed `verify_turnstile_token()` + `inventory.W001` system check, and read-only status indicator on `/platform-admin/`.
- **Gaps closed by this spec:**
  1. **`/reset/<uidb64>/<token>/` (`PasswordResetConfirmView`):** Currently unprotected; add server-side Turnstile verification (`TurnstileSetPasswordForm`, `action="password_reset_confirm"`), per-IP burst throttling, and widget embedding in `saas/password_reset_confirm.html`.
  2. **Client-side Turnstile UX (`_turnstile_widget.html`):** Currently renders `<div class="cf-turnstile">` with no feedback when a token expires (`data-expired-callback`), errors (`data-error-callback`), times out (`data-timeout-callback`), or succeeds (`data-callback`). Add an accessible, zero-overflow bilingual inline status/retry banner (`role="status"` / `role="alert"`) and optional script-load fallback.
  3. **Privacy notice accuracy (`saas/privacy.html`):** Update line 64 from *"Protects registration and login forms..."* to include account and password recovery.
  4. **End-to-end SaaS auth verification:** Expand unit + Playwright E2E coverage across all SaaS auth forms (`/login/`, `/register/`, `/password-reset/`, `/reset/<uidb64>/<token>/`, `/verify-email/resend/`) under `TURNSTILE_ENABLED=True` (dummy pass/fail keys) and `TURNSTILE_ENABLED=False` across `1440×900`, `390×844`, `360×800`, and `320×711`.

### User Stories
- **User resetting password via email link (`/reset/<uidb64>/<token>/`):** Sees the responsive Cloudflare Turnstile widget above **Save New Password** when `TURNSTILE_ENABLED=True`, and cannot complete a token-based password reset without a valid `password_reset_confirm`-scoped challenge.
- **User whose Turnstile challenge expires or errors on any auth page:** Sees an accessible inline bilingual message explaining that security verification expired or failed to load (with a lightweight widget reset trigger) instead of hitting an opaque server rejection after submitting.
- **SaaS visitor with `TURNSTILE_ENABLED=False` (local dev or emergency kill-switch):** Submits `/login/`, `/register/`, `/password-reset/`, `/reset/<uidb64>/<token>/`, and `/verify-email/resend/` cleanly with zero widget markup or blocked submits.

---

## 2. Tech Stack & Architecture

- **Framework & Runtime:** Django `5.2 LTS`, Python `3.13`, Tailwind CSS, Vanilla HTML/JS (no third-party JS dependencies).
- **Environment Configuration (`config/settings.py`, `.env.example`):**
  - Existing variables unchanged: `TURNSTILE_ENABLED`, `TURNSTILE_SITE_KEY`, `TURNSTILE_SECRET_KEY`, `TURNSTILE_TIMEOUT` (`5.0`).
  - Runtime fail-closed activation: `TURNSTILE_ENABLED = TURNSTILE_ENV_REQUESTED and bool(TURNSTILE_SITE_KEY and TURNSTILE_SECRET_KEY)`.
  - System check `inventory.W001` (`inventory/checks.py`) warns on misconfiguration.
- **Server-Side Confirmation Protection:**
  - `inventory/forms.py`: Add `TurnstileSetPasswordForm(SetPasswordForm)` with `turnstile_action = "password_reset_confirm"`, reusing `extract_validated_client_ip(self.request)` + `validate_form_turnstile(self.data, remote_ip=remote_ip, expected_action=self.turnstile_action)` and per-IP burst rate limit (`PASSWORD_RESET_RATE_LIMIT_ATTEMPTS`, `pw_reset_confirm:<ip>`), validating Turnstile prior to `super().clean()` and preserving `request` access. Note: `SetPasswordForm.__init__(self, user, *args, **kwargs)` takes `user` first, so `TurnstileSetPasswordForm.__init__(self, user, *args, request=None, **kwargs)` pops `request` cleanly without breaking `super().__init__(user, *args, **kwargs)`.
  - `inventory/views_saas.py`: Add `CustomPasswordResetConfirmView(auth_views.PasswordResetConfirmView)` specifying `form_class = TurnstileSetPasswordForm`, `template_name = "saas/password_reset_confirm.html"`, `success_url = reverse_lazy("inventory:password_reset_complete")`, overriding `get_form_kwargs()` to pass `kwargs["request"] = self.request` (note: Django calls `self.get_form()` inside `form_valid()` / `get_context_data()` only when `validlink=True`).
  - `inventory/urls.py`: Route `path("reset/<uidb64>/<token>/", CustomPasswordResetConfirmView.as_view(), name="password_reset_confirm")`.
  - Render non-field errors (`form.non_field_errors`) prominently in `saas/password_reset_confirm.html` inside an accessible `role="alert"` box so Turnstile or rate-limit errors display clearly alongside field errors.
- **Client-Side Widget UX (`inventory/templates/inventory/_turnstile_widget.html`):**
  - Keep `min-w-0 w-full flex flex-col items-center` container with `overflow-x-auto` guard for `320×711` viewports.
  - Attach `data-callback`, `data-expired-callback`, `data-error-callback`, and `data-timeout-callback` handlers scoped per widget instance (supporting pages that may include Turnstile cleanly via unique DOM IDs or relative container lookup without global ID collisions).
  - Surface a subtle `role="status"` / `role="alert"` feedback element inside the widget wrapper only when expired/errored/timed-out, localized in EN & ES, and clear it on `data-callback` success. Never leak raw exception text or block offline/Playwright environments where external `challenges.cloudflare.com` is blocked or mocked.
- **Database Migrations:** None (`0` migrations).
- **Storefront Isolation:** Zero edits inside `storefront/`.

---

## 3. Commands

```powershell
# 1. Lint & Style Check (Ruff)
C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\ruff.exe check .

# 2. Django System Check (including inventory.W001 security check)
C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\python.exe manage.py check

# 3. Migration Consistency Check
C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run

# 4. Compile Bilingual Translation Catalogs
C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\python.exe manage.py compile_locales

# 5. Targeted Turnstile & Auth Test Suites
Remove-Item Env:\APP_MODE -ErrorAction SilentlyContinue
C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\python.exe manage.py test tests.test_turnstile tests.test_saas_auth tests.test_auth

# 6. Full Automated Test Suite (zero failures required)
C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\python.exe manage.py test
```

---

## 4. Project Structure

```text
inventory/
  forms.py                                         -> Add TurnstileSetPasswordForm(SetPasswordForm) with action="password_reset_confirm"
  views_saas.py                                    -> Add CustomPasswordResetConfirmView passing request to form kwargs
  urls.py                                          -> Wire CustomPasswordResetConfirmView at reset/<uidb64>/<token>/
  templates/
    inventory/_turnstile_widget.html               -> Add accessible bilingual expired/error/timeout/success callbacks
    saas/password_reset_confirm.html               -> Load Cloudflare Turnstile API script, render widget, show non_field_errors
    saas/privacy.html                              -> Mention account & password recovery alongside login/registration
locale/es/LC_MESSAGES/
  django.po & django.mo                            -> Bilingual ES strings for widget expiry/error UX and privacy copy
tests/
  test_turnstile.py                                -> Password reset confirm Turnstile enforcement, dummy keys, action mismatch, & E2E viewports
  test_saas_auth.py                                -> SaaS registration/login/reset Turnstile integration & privacy copy assertions
```

---

## 5. Code Style

```python
class TurnstileSetPasswordForm(SetPasswordForm):
    """Password reset confirmation form protected by Cloudflare Turnstile and per-IP throttling."""

    turnstile_action = "password_reset_confirm"

    def __init__(self, user, *args, request=None, **kwargs):
        self.request = request
        super().__init__(user, *args, **kwargs)

    def clean(self):
        remote_ip = extract_validated_client_ip(self.request)
        rate_limit = getattr(settings, "PASSWORD_RESET_RATE_LIMIT_ATTEMPTS", 5)
        rate_window = getattr(settings, "PASSWORD_RESET_RATE_LIMIT_WINDOW_SECONDS", 300)
        rate_key = f"pw_reset_confirm:{remote_ip or 'local'}"
        attempts = cache.get(rate_key, 0)
        if attempts >= rate_limit:
            raise forms.ValidationError(
                _("Too many password reset attempts. Please wait a few minutes and try again."),
                code="rate_limited",
            )

        try:
            validate_form_turnstile(
                self.data,
                remote_ip=remote_ip,
                expected_action=self.turnstile_action,
            )
            return super().clean()
        finally:
            _increment_rate_limit(rate_key, rate_window)
```

- Conform to Ruff (`line-length = 120`, rules `E, F, I, W`).
- Wrap every user-facing string in `_()` / `{% trans %}` and compile `locale/es/LC_MESSAGES/django.mo`.
- Keep all form controls `>= 16px` (`text-base sm:text-sm`) on viewports `<= 640px`, `min-h-[44px]`/`min-h-[48px]`, and zero horizontal overflow at `360×800` and `320×711`.

---

## 6. Testing Strategy

1. **Unit & Integration (`tests/test_turnstile.py`, `tests/test_saas_auth.py`):**
   - `GET /reset/<uidb64>/<token>/` (valid link) renders `#cf-turnstile` / `.cf-turnstile` with `data-action="password_reset_confirm"` when `TURNSTILE_ENABLED=True` and omits it when `TURNSTILE_ENABLED=False`.
   - `POST /reset/<uidb64>/<token>/` with missing token, dummy fail secret (`DUMMY_SECRET_ALWAYS_FAIL`), or mismatched action rejects cleanly with `role="alert"` error without changing the user's password or invalidating the reset token prematurely.
   - `POST /reset/<uidb64>/<token>/` with dummy pass secret (`DUMMY_SECRET_ALWAYS_PASS`) and valid passwords completes the password reset and redirects to `/reset/done/`.
   - Audit assertions verifying `/login/`, `/register/`, `/password-reset/`, `/verify-email/resend/`, and `/reset/<uidb64>/<token>/` all include Turnstile markup when enabled and preserve typed email/username on Turnstile failure.
   - Bilingual EN/ES verification of client-side expired/error strings in `_turnstile_widget.html` and updated `saas/privacy.html`.
2. **Playwright Multi-Viewport E2E (`1440×900`, `390×844`, `360×800`, `320×711`):**
   - Render `/login/`, `/register/`, `/password-reset/`, `/verify-email/pending/`, and `/reset/<uidb64>/<token>/` with `TURNSTILE_ENABLED=True` (`SITE_KEY = "1x00000000000000000000AA"`), asserting zero horizontal overflow (`scrollWidth <= clientWidth`), non-clipped inputs (`>= 16px` font-size), and triggered expiry/error feedback visibility when callbacks fire.

---

## 7. Boundaries

- **Always do:**
  - Validate Turnstile fail-closed on every protected `POST` handler before side effects (emails, password changes, login checks).
  - Run `compile_locales`, `ruff`, `manage.py check`, `makemigrations --check --dry-run`, and full `manage.py test` after final edits.
- **Ask first:**
  - Requiring Turnstile on authenticated account settings forms (`/account/password/`, `/account/email/`) — explicitly out of scope unless requested.
  - Merging into `master` or pushing `origin/master`.
- **Never do:**
  - Commit real `TURNSTILE_SECRET_KEY` or `.env` values.
  - Modify `storefront/` templates or routes.
  - Skip or weaken existing Turnstile or auth tests.

---

## 8. Success Criteria

- [ ] All 6 SaaS auth/recovery forms (`/login/`, `/admin/login/`, `/register/` + `/` `#registro`, `/password-reset/`, `/verify-email/resend/`, `/reset/<uidb64>/<token>/`) enforce fail-closed action-bound Turnstile verification when `TURNSTILE_ENABLED=True`.
- [ ] `_turnstile_widget.html` displays accessible, localized status/retry feedback on token expiration, network error, or timeout, clearing upon challenge completion.
- [ ] `saas/privacy.html` accurately documents Turnstile protection for registration, login, and account recovery in EN and ES.
- [ ] Playwright multi-viewport checks (`1440×900`, `390×844`, `360×800`, `320×711`) pass with `0` horizontal overflow across all SaaS auth/recovery views.
- [ ] `ruff check .`, `manage.py check`, `makemigrations --check --dry-run`, `compile_locales`, and 100% of `manage.py test` pass with zero errors.

---

## 9. Open Questions

- None blocking; confirm approval to move to Phase 2 (`tasks/plan.md` & `tasks/todo.md`).
