# Spec: Cloudflare Turnstile Auth Hardening (`turnstile-auth-hardening`)

- **Module ID:** `turnstile-auth-hardening`
- **Depends On:** `—` (Layer 0)
- **Phase:** 60I (`saas_feature_flags_mvp`)
- **Build Order:** `turnstile-auth-hardening` → `superadmin-user-credentials`

---

## 1. Objective

Prevent automated bot registrations, credential-stuffing logins, password-reset spam, and email-verification bombing across all public and staff authentication entry points by hardening the existing Cloudflare Turnstile integration (`login`, `admin_login`, `register`, landing `#registro`) and extending fail-closed Turnstile protection to `/password-reset/` and `/verify-email/resend/`.

### User Stories
- **Visitor / Subscriber signing up (`/` `#registro` or `/register/`):** Sees a responsive Cloudflare Turnstile widget matching the active page language (`es` or `en`) and cannot submit a signup without a valid `register`-scoped Turnstile token when `TURNSTILE_ENABLED` is active.
- **User signing in (`/login/` or `/admin/login/`):** Sees the Turnstile widget above submission; if Turnstile fails or expires, receives a clear accessible error banner while keeping their typed `username` intact instead of clearing the input.
- **User requesting password reset (`/password-reset/`) or verification resend (`/verify-email/resend/`):** Must pass a Turnstile challenge (`action="password_reset"` or `action="verify_resend"`) alongside IP/account rate limiting before any Mailjet email is dispatched.
- **Platform Superadmin:** Sees read-only Turnstile readiness (`Enabled` / `Misconfigured` / `Disabled` with key presence indicators, never exposing `TURNSTILE_SECRET_KEY`) on `/platform-admin/`, plus a startup/check warning (`inventory.W001`) when `TURNSTILE_ENABLED=True` in `.env` without both keys configured.

---

## 2. Tech Stack & Architecture

- **Framework:** Django `5.2 LTS`, Python `3.13` (`urllib.request` strict fail-closed verification), Tailwind CSS + Vanilla HTML/JS
- **Configuration (`config/settings.py` & `inventory/checks.py`):**
  - Existing `.env` keys remain canonical: `TURNSTILE_ENABLED`, `TURNSTILE_SITE_KEY`, `TURNSTILE_SECRET_KEY`, `TURNSTILE_TIMEOUT` (`5.0s`).
  - Keep fail-closed semantics: runtime `TURNSTILE_ENABLED` evaluates `True` only when env `TURNSTILE_ENABLED` is truthy **and** both `TURNSTILE_SITE_KEY` and `TURNSTILE_SECRET_KEY` are non-empty.
  - Register a Django System Check (`inventory.W001`, tagged `Tags.security`) in `inventory/checks.py` (imported in `InventoryConfig.ready()`) that emits a warning when the raw `TURNSTILE_ENABLED` env flag is truthy (`true`/`1`/`yes`) while either `TURNSTILE_SITE_KEY` or `TURNSTILE_SECRET_KEY` is blank—making silent misconfiguration immediately visible in `manage.py check` and container boot logs.
- **Action-Bound Siteverify Contract (`inventory/services/turnstile_service.py`):**
  - Extend `verify_turnstile_token(token: Optional[str], remote_ip: Optional[str] = None, expected_action: Optional[str] = None) -> bool`:
    - Preserves Cloudflare official dummy pass/fail key shortcuts (`DUMMY_SECRET_ALWAYS_PASS`, `DUMMY_SECRET_ALWAYS_FAIL`) for offline dev/test determinism.
    - For live Cloudflare siteverify JSON responses: requires `result.get("success") is True`, **and** when `expected_action` is provided, rejects mismatched `result.get("action")` values (logging a warning without trusting mismatched cross-form tokens).
- **Protected Entry Points & Actions:**
  1. `POST /login/` (`CustomLoginView` + `TurnstileAuthenticationForm`): `expected_action="login"`. Preserve entered `username` on error re-render in `inventory/templates/registration/login.html`.
  2. `POST /admin/login/` (`TurnstileAdminAuthenticationForm` in `inventory/admin.py` + `inventory/templates/admin/login.html`): `expected_action="admin_login"`.
  3. `POST /register/` & `/` `#registro` (`SaaSRegistrationForm` in `inventory/forms.py` + `register.html` + `landing.html`): `expected_action="register"`.
  4. `POST /password-reset/` (`TurnstilePasswordResetForm(PasswordResetForm)` in `inventory/forms.py` + `inventory/urls.py` + `saas/password_reset.html`): `expected_action="password_reset"`, validating Turnstile and per-IP/email throttle before Django dispatches reset emails. Preserves `email` input value on validation errors.
  5. `POST /verify-email/resend/` (`verify_email_resend_view` in `inventory/views_saas.py` + `saas/verify_email_pending.html`): `expected_action="verify_resend"`. Checks Turnstile **before** incrementing rate-limit/sending verification emails; re-renders `saas/verify_email_pending.html` with an accessible `role="alert"` error if Turnstile fails.
- **Responsive Widget & Locale Hygiene (`turnstile()` context processor & templates):**
  - `inventory/context_processors.py`: expose `"TURNSTILE_LANGUAGE": "es" if lang == "es" else "en"` alongside `TURNSTILE_SITE_KEY` and `TURNSTILE_ENABLED` cleanly via reusable partial `inventory/templates/inventory/_turnstile_widget.html` accepting `turnstile_action`.
  - `_turnstile_widget.html`: renders `<div class="cf-turnstile" data-sitekey="..." data-action="{{ turnstile_action }}" data-language="{{ TURNSTILE_LANGUAGE }}" data-theme="light" data-size="flexible">` (or compact fallback inside a `min-w-0 max-w-full overflow-x-auto flex justify-center` wrapper) so widgets fit `320×711` and `360×800` OPPO A74 viewports without horizontal overflow.
- **Platform Control Plane Status Card (`inventory/views_platform_admin.py` & `platform_admin/dashboard.html`):**
  - Surface a read-only security status pill (`Active`, `Misconfigured`, or `Disabled`, plus boolean key presence—never the secret key value) so superadmins can verify live Turnstile activation at a glance.
- **Database Migrations:** None (`0` migrations).
- **Storefront Isolation:** Zero edits inside `storefront/`.

---

## 3. Commands

```powershell
# Lint & Django system check (including inventory.W001 check)
C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\ruff.exe check .
C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\python.exe manage.py check

# Compile ES/EN translations
C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\python.exe manage.py compile_locales

# Run targeted Turnstile & auth suites + full suite
C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\python.exe manage.py test tests.test_turnstile tests.test_saas_auth tests.test_auth
C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\python.exe manage.py test
```

---

## 4. Project Structure

```text
inventory/
  checks.py                              -> Django system check inventory.W001 for incomplete Turnstile keys
  apps.py                                -> Import inventory.checks inside InventoryConfig.ready()
  context_processors.py                  -> Expose TURNSTILE_LANGUAGE ('es'/'en') & TURNSTILE_KEY_CONFIGURED
  services/turnstile_service.py          -> Action-verified verify_turnstile_token(..., expected_action=...)
  forms.py                               -> TurnstileValidationMixin action binding + TurnstilePasswordResetForm
  views_saas.py                          -> Turnstile enforcement in verify_email_resend_view
  urls.py                                -> Wire TurnstilePasswordResetForm into PasswordResetView
  templates/
    inventory/_turnstile_widget.html     -> Shared responsive widget partial (data-action, data-language)
    registration/login.html              -> Use partial (action='login') + preserve form.username.value
    admin/login.html                     -> Use partial (action='admin_login')
    saas/register.html                   -> Use partial (action='register')
    saas/landing.html                    -> Use partial (action='register')
    saas/password_reset.html             -> Add Turnstile script + partial (action='password_reset') + preserve email
    saas/verify_email_pending.html       -> Add Turnstile script + partial (action='verify_resend') + inline errors
    platform_admin/dashboard.html        -> Read-only Turnstile status indicator
tests/
  test_turnstile.py                      -> Action match/mismatch, password reset, resend, check W001 tests
  test_saas_auth.py                      -> Registration & resend Turnstile enforcement tests
```

---

## 5. Code Style & Patterns

```python
class TurnstileValidationMixin:
    turnstile_action: str | None = None

    def validate_turnstile(self, remote_ip: str | None) -> None:
        if not getattr(settings, "TURNSTILE_ENABLED", False):
            return
        token = self.data.get("cf-turnstile-response")
        if not token:
            raise forms.ValidationError(_("Please complete the security challenge."), code="turnstile_missing")
        if not verify_turnstile_token(token, remote_ip=remote_ip, expected_action=self.turnstile_action):
            raise forms.ValidationError(_("Security verification failed. Please try again."), code="turnstile_failed")
```

---

## 6. Testing Strategy

- **Unit & Service Tests (`tests/test_turnstile.py`):**
  - Verify `verify_turnstile_token(..., expected_action="login")` succeeds on matching `"action": "login"` and rejects mismatched `"action": "register"` cleanly.
  - Verify dummy pass/fail keys ignore live HTTP calls and remain functional.
  - Verify `inventory.W001` warning fires when `TURNSTILE_ENABLED` env is `"True"` with empty keys, and stays silent when disabled or properly configured.
- **Integration Tests (`tests/test_turnstile.py`, `tests/test_saas_auth.py`):**
  - Missing/invalid Turnstile token blocks `POST /login/`, `POST /admin/login/`, `POST /register/`, `POST /` (`#registro`), `POST /password-reset/`, and `POST /verify-email/resend/` without logging in, creating users, or queuing Mailjet emails (`mail.outbox == []`).
  - Failed `/login/` re-renders `<input name="username">` with the submitted username preserved.
- **Live Browser Viewport Audit (`320×711`, `360×800`, `390×844`, `1440×900`):**
  - Confirm Turnstile container renders without horizontal overflow across `/login/`, `/register/`, `/password-reset/`, `/verify-email/pending/`, and `/` `#registro`.

---

## 7. Boundaries

- **Always do:** Fail closed on Turnstile network/HTTP/timeout/action errors; keep secret key strictly server-side; validate with `ruff`, `check`, `compile_locales`, and `manage.py test`.
- **Ask first:** Never alter `TURNSTILE_ENABLED` semantics to fail-open without explicit user approval; never enable Turnstile automatically in test settings (`IS_TESTING` keeps existing test overrides explicit).
- **Never do:** Log `TURNSTILE_SECRET_KEY`; bypass Turnstile on password/resend/login forms; modify `storefront/`.

---

## 8. Success Criteria

1. All 5 public/staff auth surfaces (`/login/`, `/admin/login/`, `/register/` & `#registro`, `/password-reset/`, `/verify-email/resend/`) render localized responsive Turnstile widgets when `TURNSTILE_ENABLED=True` and reject missing/invalid/wrong-action tokens before evaluating auth side effects or sending emails.
2. `/login/` and `/password-reset/` preserve submitted username/email values when Turnstile fails, and `manage.py check` flags `inventory.W001` if `TURNSTILE_ENABLED` env is truthy with missing keys.
3. Zero `storefront/` changes, zero DB migrations, zero horizontal overflow down to `320×711`, and 100% passing quality gates.

---

## 9. Open Questions

- None (all Turnstile scope decisions confirmed by the user; ready for review/approval before Phase 2).
