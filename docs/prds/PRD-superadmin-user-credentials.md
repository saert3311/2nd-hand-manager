# Spec: Superadmin Manual User Credential Management (`superadmin-user-credentials`)

- **Module ID:** `superadmin-user-credentials`
- **Depends On:** `—` (Layer 0)
- **Phase:** 60I (`saas_feature_flags_mvp`)
- **Build Order:** `turnstile-auth-hardening` → `superadmin-user-credentials`

---

## 1. Objective

Enable platform superadmins (`is_superuser=True`) to manually change a managed user's email address and reset/set their password immediately—both from inline member controls on `/platform-admin/organizations/<org_id>/` and cleanly synced inside Django Admin (`CustomUserAdmin`)—without requiring the user to confirm via email, while maintaining strict username-email consistency, session invalidation on password changes, and cross-tenant isolation.

### User Stories
- **Platform Superadmin on `/platform-admin/organizations/<org_id>/`:** Can expand an accessible management panel on any member row (Owner, Manager, Assistant) to manually set a new email address or enter a new password (or generate a temporary random password displayed once in the flash message) when assisting subscribers locked out of an inbox or typoed emails.
- **Platform Superadmin in Django Admin (`/admin/auth/user/<id>/change/`):** When editing a user's `email` manually and saving, automatically keeps `username` synchronized if `username` previously matched `old_email` and clears any stale `UserProfile.pending_email`.
- **Managed Subscriber:** After a superadmin resets their password, existing active sessions are automatically invalidated by Django's rotated password session hash so they must sign in with the new password cleanly.

---

## 2. Tech Stack & Architecture

- **Framework:** Django `5.2 LTS`, Python `3.13`, Tailwind CSS (no new Python dependencies, no DB migrations)
- **Shared Service Layer (`inventory/services/user_credentials_service.py`):**
  - Define domain exception `CredentialUpdateError(Exception)` carrying translated validation/authorization errors.
  - **`admin_update_user_email(target_user, new_email: str, *, acting_user) -> str`:**
    1. Enforces `acting_user` is active `is_superuser`; denies non-superusers cleanly (`CredentialUpdateError`).
    2. Normalizes `new_email = (new_email or "").strip().lower()`. Validates format via `EmailValidator` and length `<= 150` (`auth.User.username` `VARCHAR(150)` safety on PostgreSQL).
    3. Rejects no-op when `new_email == (target_user.email or "").strip().lower()`.
    4. Inside `with transaction.atomic():` locks `target_user` (`select_for_update()`): verifies case-insensitive uniqueness across `User.objects.filter(Q(email__iexact=new_email) | Q(username__iexact=new_email)).exclude(pk=target_user.pk).exists()`.
    5. Updates `target_user.email = new_email`; if `old_email` was non-empty and `(target_user.username or "").strip().lower() == old_email.lower()`, also updates `target_user.username = new_email` (converting `IntegrityError` cleanly into `CredentialUpdateError`).
    6. Clears any pending self-service verification state (`UserProfile.pending_email = ""`, `pending_email_requested_at = None`) via `get_or_create_user_profile(target_user)`.
    7. Records a structured audit log entry (`logger.info`) with acting admin ID, target user ID, and old/new email (never passwords).
  - **`admin_set_user_password(target_user, raw_password: str | None = None, *, acting_user, generate_random: bool = False) -> str`:**
    1. Enforces `acting_user` is active `is_superuser`.
    2. If `generate_random` (or blank when random generation is requested via dedicated toggle/option): generates `password = secrets.token_urlsafe(12)`. Otherwise strips outer whitespace only if non-empty and validates `len >= 8` plus Django `validate_password(password, user=target_user)` (raising `CredentialUpdateError` with clear validator messages on failure).
    3. Saves via `target_user.set_password(password)` and `target_user.save(update_fields=["password"])` (updating `auth.User.password` hash automatically invalidates all active browser sessions on next request via Django `SessionAuthenticationMiddleware`).
    4. If `acting_user.pk == target_user.pk` and called in a request view, document/call `update_session_auth_hash`? Wait: org member actions block editing other superusers and self-lockout is avoided cleanly, or if superadmin edits self via Django Admin `PasswordChangeForm` already handles it. Still, log audit event without plaintext password.
- **Platform Control Plane Endpoints & UI (`inventory/views_platform_admin.py`, `inventory/urls.py`, `inventory/templates/platform_admin/organization_detail.html`):**
  - Mount two `@platform_admin_required` + `@require_POST` routes scoped to `org_id` + `user_id` membership:
    1. `POST /platform-admin/organizations/<int:org_id>/members/<int:user_id>/update-email/` (`platform_admin_update_member_email_view`)
    2. `POST /platform-admin/organizations/<int:org_id>/members/<int:user_id>/set-password/` (`platform_admin_set_member_password_view`)
  - Strict IDOR / scope checks in both views:
    - Confirm `OrganizationMembership.objects.filter(organization=org, user_id=user_id, is_active=True)` exists (preventing a request for `/organizations/3/members/99/` from touching a user outside org `3`).
    - Reject modifying `target_user.is_superuser` from org member credential forms (`_require` editing superadmins only via Django Admin or dedicated self `/account/`), preventing accidental platform lockout.
  - UI in `platform_admin/organization_detail.html`:
    - Inside each member row, provide an accessible `<details>` disclosure toggle (`Manage credentials` / `Gestionar credenciales`) containing two compact forms:
      - **Email form:** `<input type="email" name="new_email" maxlength="150" value="{{ m.user.email }}" required>` + submit button (`Save Email` / `Guardar correo`).
      - **Password form:** `<input type="password" name="new_password" minlength="8">` + optional checkbox/submit (`Auto-generate temporary password` / `Generar contraseña temporal` when blank or checked) + submit button (`Update Password` / `Actualizar contraseña`). If auto-generated, display the one-time temporary password in the success banner just like `platform_admin_add_member_view`.
    - Strictly OPPO A74 `320×711` / `360×800` safe (`text-base sm:text-sm`, `min-h-[44px]`, `min-w-0`, zero horizontal overflow, WCAG AA contrast, zero `transition-all`).
- **Django Admin Synchronization (`inventory/admin.py` `CustomUserAdmin.save_model`):**
  - Override `CustomUserAdmin.save_model(self, request, obj, form, change)` so when `change=True` and `email` changed (detected cleanly by checking DB `old_email` or `form.initial.get("email")`):
    - Normalize `obj.email = (obj.email or "").strip().lower()`.
    - If `old_email` was non-empty and `(obj.username or "").strip().lower() == old_email.lower()` and `len(obj.email) <= 150` and not conflicting with another user's `username`, update `obj.username = obj.email` cleanly.
    - Clear any stale `UserProfile.pending_email` and `pending_email_requested_at` for `obj` inside the save flow.
- **Database Migrations:** None (`0` migrations).
- **Storefront Isolation:** Zero edits inside `storefront/`.

---

## 3. Commands

```powershell
# Lint & Django system check
C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\ruff.exe check .
C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\python.exe manage.py check

# Compile ES/EN translations
C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\python.exe manage.py compile_locales

# Run targeted credential management tests + full suite
C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\python.exe manage.py test tests.test_superadmin_credentials tests.test_saas_admin_control_plane tests.test_subscriber_account
C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\python.exe manage.py test
```

---

## 4. Project Structure

```text
inventory/
  services/user_credentials_service.py           -> CredentialUpdateError, admin_update_user_email, admin_set_user_password
  views_platform_admin.py                        -> platform_admin_update_member_email_view, platform_admin_set_member_password_view
  urls.py                                        -> Org-scoped member credential update routes
  admin.py                                       -> CustomUserAdmin email/username sync + pending_email clear on save
  templates/platform_admin/
    organization_detail.html                     -> Accessible per-member <details> email & password forms
tests/
  test_superadmin_credentials.py                 -> Service, platform-admin auth/IDOR, session invalidation, Django Admin tests
```

---

## 5. Code Style & Patterns

```python
with transaction.atomic():
    locked_user = User.objects.select_for_update().get(pk=target_user.pk)
    if User.objects.filter(Q(email__iexact=normalized) | Q(username__iexact=normalized)).exclude(
        pk=locked_user.pk
    ).exists():
        raise CredentialUpdateError(_("Another account is already using that email address."))
    old_email = (locked_user.email or "").strip()
    locked_user.email = normalized
    update_fields = ["email"]
    if old_email and (locked_user.username or "").strip().lower() == old_email.lower():
        locked_user.username = normalized
        update_fields.append("username")
    locked_user.save(update_fields=update_fields)
```

---

## 6. Testing Strategy

- **Service & Concurrency Tests (`tests/test_superadmin_credentials.py`):**
  - Rejects non-superuser acting users, invalid email syntax, emails `> 150` chars, no-op identical emails, and duplicate email/username collisions.
  - Updates `email`, syncs `username` only when `username == old_email`, leaves custom non-email `username` intact, and clears `UserProfile.pending_email` + `pending_email_requested_at`.
  - Validates weak passwords (`< 8` chars, common passwords) cleanly, applies valid passwords + auto-generated random passwords, and proves an existing logged-in `self.client` session for `target_user` is logged out on next request (`302` redirect to `/login/`) after `admin_set_user_password`.
- **View Permission, Scope & UI Tests (`tests/test_superadmin_credentials.py`):**
  - Non-superadmin owners/managers/staff receive `403` on both endpoints.
  - Cross-org IDOR attempt (`/platform-admin/organizations/<org_a>/members/<org_b_user>/...`) returns `404` and mutates nothing.
  - Modifying another `is_superuser` account via org member endpoint is blocked safely.
  - Django Admin user change form syncs `username` cleanly when `email` is edited and clears stale `pending_email`.
- **Live Browser Viewport Audit (`320×711`, `360×800`, `390×844`, `1440×900`):**
  - Verify `/platform-admin/organizations/<id>/` member credential `<details>` toggle, inputs, and buttons render with zero horizontal overflow and live email/password update round-trips succeed cleanly.

---

## 7. Boundaries

- **Always do:** Enforce `@platform_admin_required` (`is_superuser`) + `@require_POST` + org-membership check on every mutation; wrap email updates in `transaction.atomic()`; validate password strength cleanly; keep ES/EN translations in sync.
- **Ask first:** Never allow tenant Owners or non-superadmin Managers to change another user's email or password; never send automated password-reset/notification emails unless requested.
- **Never do:** Log plaintext passwords; leave stale `pending_email` tokens active after admin email override; modify `storefront/`.

---

## 8. Success Criteria

1. Superadmins can immediately change any managed org member's email or password (manual or generated) from `/platform-admin/organizations/<org_id>/` and edit user emails cleanly in Django Admin with automatic `username` sync and `pending_email` cleanup.
2. Active browser sessions belonging to the updated user are invalidated upon admin password change, and cross-org / non-superuser / invalid inputs fail cleanly with informative messages.
3. Zero `storefront/` changes, zero DB migrations, zero horizontal overflow down to `320×711`, and 100% passing quality gates.

---

## 9. Open Questions

- None (all credential update behavior & surface decisions confirmed by the user; ready for review/approval before Phase 2).
