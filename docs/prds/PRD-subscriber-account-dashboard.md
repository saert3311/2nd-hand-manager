# Spec: Subscriber Account Dashboard & User Phone Profile (`subscriber-account`)

- **Module ID:** `subscriber-account`
- **Depends On:** `plan-notifications` (displays resolved canonical plan entitlements including `push_notifications`)
- **Phase:** 60H (`saas_feature_flags_mvp`)
- **Related Capability Map Order:** `plan-notifications` → `subscriber-account`

---

## 1. Objective

Provide authenticated subscribers with a self-service account dashboard (`/account/`) to inspect their workspace, active subscription plan, active product quota, monthly AI credits, and enabled features; edit their profile name, workspace name (Owners), and phone number; change their password without dropping their session; and update their email address safely through a verified confirmation link sent to the new address. Additionally capture optional `phone` during self-registration (`/register/` only) and surface `phone` inside Django Admin and `/platform-admin/`.

### User Stories
- **Subscriber (Owner / Manager / Assistant):** Opens `/account/` via the desktop navbar username link or mobile drawer `👤 Account` link to see current workspace details, plan usage (`products`, `AI credits`, `team seats`, enabled feature summary), and edit full name and optional phone number.
- **Organization Owner:** Can also update their organization/workspace display name from the Account Dashboard.
- **Security-Conscious User:** Changes password using current password + Django `AUTH_PASSWORD_VALIDATORS` with immediate session preservation (`update_session_auth_hash`).
- **Email-Changing Subscriber:** Enters current password + new email address, sees a pending confirmation banner with Resend/Cancel buttons, receives a signed Mailjet verification email at the *new* inbox, and completes the switch only upon clicking that link (keeping `username` synced when `username == old_email`).
- **Platform Operator / Superadmin:** Sees user `phone` numbers inside Django Admin (`UserAdmin`) and `/platform-admin/organizations/<id>/` (member table + optional phone when provisioning members).

---

## 2. Tech Stack & Interfaces

### Data Model (`inventory/models.py`, Migration `0037`)
```python
class UserProfile(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="profile",
    )
    phone = models.CharField(
        max_length=32,
        blank=True,
        default="",
        verbose_name=_("Phone Number"),
    )
    pending_email = models.EmailField(
        blank=True,
        default="",
        verbose_name=_("Pending Email Address"),
    )
    pending_email_requested_at = models.DateTimeField(
        null=True,
        blank=True,
    )
    updated_at = models.DateTimeField(auto_now=True)
```
- Helper `get_or_create_user_profile(user)` safely returns or creates `UserProfile` without raising `RelatedObjectDoesNotExist`. Migration `0037` creates initial `UserProfile` rows for existing users lazily or via data step.
- **Phone Validation (`validate_optional_phone`):** Allows empty string `""`; when provided, trims whitespace, permits leading `+`, digits, spaces, parentheses, hyphens, and requires `7 <= digit_count <= 15` (rejects letters or malformed strings with localized `ValidationError`).

### URL Routes (`inventory/urls.py`, Views in `inventory/views_account.py`)
| Method & Path | Route Name | Auth & Protection | Responsibility |
|---|---|---|---|
| `GET /account/` | `inventory:account_dashboard` | `@login_required` | Render account overview, plan/quota/credit summary, pending-email banner, and Profile, Password, Email forms |
| `POST /account/profile/` | `inventory:account_update_profile` | `@login_required`, `@require_POST` | Update `user.first_name`, `profile.phone`, and (`OWNER` / superadmin only) `organization.name` |
| `POST /account/password/` | `inventory:account_change_password` | `@login_required`, `@require_POST` | Validate current password + Django validators; save new password & call `update_session_auth_hash` |
| `POST /account/email/` | `inventory:account_request_email_change` | `@login_required`, `@require_POST` | Verify current password + uniqueness + burst rate-limit; save `pending_email`; send signed token link (`max_age=86400s`) to **new** email |
| `GET /account/email/confirm/<token>/` | `inventory:account_confirm_email_change` | Public signed token | Validate `TimestampSigner(salt="saas-email-change")` (`uid`, `new_email`, `old_email_hash`) + `pending_email` match + atomic uniqueness check; apply `user.email = new_email` and sync `user.username = new_email` iff `user.username.lower() == old_email.lower()` |
| `POST /account/email/resend/` | `inventory:account_resend_email_change` | `@login_required`, `@require_POST` | Rate-limited resend of signed confirmation email to `profile.pending_email` |
| `POST /account/email/cancel/` | `inventory:account_cancel_email_change` | `@login_required`, `@require_POST` | Clear `pending_email` & `pending_email_requested_at` |

### Forms & Integration Surfaces
- `AccountProfileForm`, `AccountPasswordForm` (wrapping/styling Django `PasswordChangeForm` conventions cleanly with `text-base sm:text-sm` OPPO A74 inputs & show/hide toggles), and `AccountEmailChangeForm` (`inventory/forms.py`).
- `SaaSRegistrationForm` (`inventory/forms.py`): add optional `phone` field (`required=False`), rendered ONLY on `inventory/templates/saas/register.html` (landing `#registro` stays unchanged), persisted on `UserProfile` inside `register_view` (`views_saas.py`).
- `inventory/templates/inventory/base.html`: desktop navbar links `{{ user.username }}` directly to `{% url 'inventory:account_dashboard' %}` (keeping compact `max-w-[120px] truncate` and single-row desktop width); mobile drawer (`#mobile-nav-drawer`) adds `👤 Account` link cleanly without adding top-bar buttons.
- `inventory/admin.py`: attach `UserProfileInline` (`phone`, `pending_email`) to `CustomUserAdmin`.
- `inventory/views_platform_admin.py` & `platform_admin/organization_detail.html`: show member `phone` in the organization member table and accept optional `phone` in `platform_admin_add_member_view`.

---

## 3. Commands

```powershell
# Lint & Django system check
.venv\Scripts\ruff.exe check .
.venv\Scripts\python.exe manage.py check

# Migrations & verification
.venv\Scripts\python.exe manage.py makemigrations
.venv\Scripts\python.exe manage.py migrate
.venv\Scripts\python.exe manage.py makemigrations --check --dry-run

# Translations & tests
.venv\Scripts\python.exe manage.py compile_locales
.venv\Scripts\python.exe manage.py test tests.test_subscriber_account tests.test_saas_auth tests.test_platform_admin
.venv\Scripts\python.exe manage.py test
```

---

## 4. Project Structure

```text
inventory/
  models.py                              → UserProfile + validate_optional_phone + get_or_create_user_profile
  migrations/0037_*.py                   → UserProfile schema + Plan backfill
  forms.py                               → AccountProfileForm, AccountPasswordForm, AccountEmailChangeForm, SaaSRegistrationForm.phone
  views_account.py                       → /account/ dashboard, profile, password, signed email change/confirm/resend/cancel
  views_saas.py                          → Persist optional phone on /register/
  views_platform_admin.py                → Surface & save member phone in /platform-admin/organizations/<id>/
  admin.py                               → UserProfileInline on CustomUserAdmin
  urls.py                                → 7 /account/ routes
  templates/inventory/base.html          → Desktop username link + mobile drawer Account link
  templates/inventory/account.html       → Responsive Rápido Pack branded account dashboard (OPPO A74 320x711 safe)
  templates/saas/register.html           → Render optional phone field
  templates/platform_admin/organization_detail.html → Display/add member phone
tests/
  test_subscriber_account.py             → Profile, phone validation, password, signed email change/hijack/expiry, quotas, registration phone, Admin/Platform Admin tests
```

---

## 5. Code Style & Security Pattern

```python
signer = TimestampSigner(salt=EMAIL_CHANGE_SALT)
try:
    payload = signer.unsign_object(token, max_age=EMAIL_CHANGE_MAX_AGE_SECONDS)
except (BadSignature, SignatureExpired):
    messages.error(request, _("This email verification link is invalid or has expired."))
    return redirect("inventory:account_dashboard")
```

- Enforce `text-base sm:text-sm` (`>= 16px` mobile) on all inputs, `min-h-[44px]`/`48px` buttons, explicit CSS transitions (no `transition-all`), `#3FE8A3` CTAs with `#0D1B3E` text, and `min-w-0` + `break-words` for `360×800` and `320×711` OPPO A74 viewports.
- Never allow a non-owner Assistant or Manager to rename someone else's `Organization`.
- Bind email confirmation tokens to `uid`, `new_email`, and current `email` hash so re-using an old link after completing or cancelling a change fails cleanly.

---

## 6. Testing Strategy

- **Unit & Validation Tests:** `validate_optional_phone` valid E.164/spaced numbers vs. invalid short/alpha strings; `get_or_create_user_profile` idempotency.
- **Security & Auth Integration Tests:** Unauthenticated redirect on `/account/`; password change rejects wrong current password & preserves active session on success; email change rejects wrong password, duplicate `email`/`username` collisions, invalid/expired/tampered/replayed `TimestampSigner` tokens, confirms old email stays active until link clicked, syncs `username` iff `username == old_email`, and handles Resend/Cancel + rate limits.
- **Role & Admin Tests:** Assistant can edit own profile/phone/password/email but cannot rename `Organization`; Owner can rename `Organization`; `/register/` saves optional `phone` while landing `#registro` stays unchanged; Django Admin & `/platform-admin/` expose `phone`; `storefront/` untouched.
- **Live Browser Audit (`320×711`, `360×800`, `390×844`, `1024×768`, `1440×900`):** Zero overflow, crisp typography & palette, single-row desktop header, accessible password/email feedback.

---

## 7. Boundaries

- **Always:** Require current password on both password and email changes; isolate `username` updates to email-based usernames; verify `storefront/` zero diffs; pass all 5 CLI gates (`ruff`, `check`, `compile_locales`, `makemigrations --check --dry-run`, full `manage.py test`).
- **Ask First:** Changing `AUTH_USER_MODEL`, auto-merging accounts across duplicate emails, or adding SMS OTP verification to phone numbers.
- **Never:** Trust an unverified email change immediately in `User.email`; log raw passwords or verification tokens; render `Account` links or `/account/` content to unauthenticated users.

---

## 8. Success Criteria

- [ ] Authenticated subscribers can access `/account/` from both desktop navbar and mobile drawer and view their workspace, role, plan caps, AI credit balance, and enabled features.
- [ ] Profile updates persist full name, validated optional `phone`, and (Owners only) workspace name cleanly.
- [ ] Password change enforces current password + validators and keeps the user logged in.
- [ ] Email change verifies current password, mails a signed 24h link to `pending_email`, keeps old email until confirmed, updates `email` (and `username` when matched), and supports Resend/Cancel cleanly.
- [ ] Optional `phone` is editable on `/account/`, `/register/` (without modifying landing `#registro`), Django Admin, and `/platform-admin/organizations/<id>/`.
- [ ] Zero horizontal overflow on `/account/` and `/register/` down to `320×711` and `360×800`, and `storefront/` has zero changes.

---

## 9. Open Questions

- None blocking Phase 2 planning.
