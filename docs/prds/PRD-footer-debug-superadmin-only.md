# Spec: Superadmin-Only Footer Build Info & Clean Copyright Footer (`footer-debug-superadmin-only`)

- **Module ID:** `footer-debug-superadmin-only`
- **Depends On:** `—` (Single-capability feature; Phase 0 skipped)
- **Phase:** 60J (`saas_feature_flags_mvp`)

---

## 1. Objective

Hide internal compilation/debug metadata (`#footer-build-time`, `#footer-build-sha`, `#footer-build-env`) and internal framework/stack wording (`"Inventory & AI Staging Hub • Powered by Django & Gemini Vision"`) from the footer of `inventory/templates/inventory/base.html` for all non-superadmin users (anonymous visitors and normal authenticated users such as Assistants, Tenant Owners, Managers, and non-superuser `is_staff` accounts), displaying clean localized copyright information instead—while preserving the build/commit/environment diagnostics exclusively for authenticated `is_superuser=True` users.

### User Stories
- **Anonymous Visitor (`/login/`, `/register/`, `/password-reset/`, `/verify-email/pending/`):** Sees a clean branded copyright footer (`© <year> Rápido Pack. Todos los derechos reservados.` / `All rights reserved.`) with zero commit SHAs, build timestamps, environment badges (`DEV`/`STAGING`/`PROD`), or stack details (`Django`, `Gemini Vision`).
- **Normal Authenticated Subscriber / Staff Member (`is_superuser=False` — Assistant, Tenant Owner, Manager, non-superuser Staff):** Sees only the clean copyright footer across `/dashboard/`, `/intake/`, `/pallets/`, `/products/<pk>/`, and `/account/`.
- **Platform Superadmin (`is_superuser=True`):** Sees the copyright footer plus the existing debug/deployment metadata row (`#footer-build-time`, `#footer-build-sha`, `#footer-build-env`) across internal pages and `/platform-admin/` for quick release/container verification.

---

## 2. Tech Stack & Architecture

- **Framework:** Django `5.2 LTS`, Python `3.13`, Tailwind CSS (no new dependencies, `0` DB migrations)
- **Defense-in-Depth Gate (`inventory/context_processors.py`):**
  - Update `build_info(request)` in `inventory/context_processors.py`:
    - Inspect `user = getattr(request, "user", None)`.
    - Strictly return `{"build_info": get_build_info()}` **only when** `user and user.is_authenticated and user.is_superuser`.
    - Return `{"build_info": None}` for all anonymous requests and non-superuser accounts so internal SHA/environment metadata is never injected into template context for non-superadmins.
  - Keep `version_service.get_build_info()` and `clear_build_info_cache()` intact (`inventory/services/version_service.py` stays clean and focused on resolving metadata).
- **Footer Template (`inventory/templates/inventory/base.html`):**
  - Replace the unconditionally exposed `"Rápido Pack • Inventory & AI Staging Hub • Powered by Django & Gemini Vision"` copy with a clean localized copyright line rendered for all users:
    ```html
    <div id="footer-copyright" class="text-xs sm:text-sm text-[#4A5568]">
      &copy; {% now "Y" %} {{ SAAS_BRAND_NAME|default:"Rápido Pack" }}. {% trans "All rights reserved." %}
    </div>
    ```
  - Render the debug metadata row (`#footer-build-time`, `#footer-build-sha`, `#footer-build-env`) **strictly** inside `{% if user.is_authenticated and user.is_superuser and build_info %}`.
- **Alignment with Existing Suites:**
  - `tests/test_build_info.py`:
    - `test_context_processor` verifies `build_info` is `None` for anonymous and normal authenticated requests, and populated for `is_superuser=True`.
    - `FooterTemplateRenderingTestCase` verifies `/login/` (anonymous) and `/dashboard/` for Assistant / Owner / Manager / non-superuser Staff render `#footer-copyright` cleanly without `#footer-build-time`, `#footer-build-sha`, `#footer-build-env`, or `"Powered by Django"`; while `is_superuser=True` renders both `#footer-copyright` and `#footer-build-*` (including ES/EN localization).
  - `tests/test_browser_daily_workflow.py` (`line 393`): update `manager_daily` (non-superuser) footer assertion from `#footer-build-time` to `#footer-copyright` + `#footer-build-time` absence.
- **Public Storefront & SaaS Landing (`storefront/`, `saas/landing.html`, `saas/_legal_base.html`):**
  - `saas/landing.html` and `saas/_legal_base.html` do not extend `inventory/base.html` and already omit build metadata; `storefront/` remains `0` edits.
- **Database Migrations:** None (`0` migrations).

---

## 3. Commands

```powershell
# Lint & Django system check
C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\ruff.exe check .
C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\python.exe manage.py check

# Compile ES/EN translations
C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\python.exe manage.py compile_locales

# Run targeted build info & workflow tests + full suite
C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\python.exe manage.py test tests.test_build_info tests.test_browser_daily_workflow
C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\python.exe manage.py test
```

---

## 4. Project Structure

```text
inventory/
  context_processors.py              -> build_info(request) gated strictly to is_superuser=True
  templates/inventory/base.html      -> #footer-copyright for all users; #footer-build-* strictly for is_superuser
locale/
  es/LC_MESSAGES/django.po|.mo       -> "All rights reserved." ES translation
  en/LC_MESSAGES/django.po|.mo       -> "All rights reserved." EN entry
tests/
  test_build_info.py                 -> Anonymous, normal user (assistant/owner/staff), and superuser footer & context coverage
  test_browser_daily_workflow.py     -> Updated non-superuser footer expectation (#footer-copyright visible, #footer-build-time absent)
```

---

## 5. Code Style & Patterns

```python
def build_info(request):
    """
    Expose compilation timestamp, Git commit SHA, version, and environment metadata
    strictly to authenticated superadmins (`is_superuser=True`).
    """
    user = getattr(request, "user", None)
    if not (user and getattr(user, "is_authenticated", False) and getattr(user, "is_superuser", False)):
        return {"build_info": None}

    from inventory.services.version_service import get_build_info

    return {"build_info": get_build_info()}
```

---

## 6. Testing Strategy

- **Unit & Context Processor Tests (`tests/test_build_info.py`):**
  - Confirm `version_service.get_build_info()` behavior remains unchanged for env/file/git fallback.
  - Confirm `build_info(request)` returns `{"build_info": None}` for anonymous requests and authenticated non-superusers (even when `is_staff=True` or org `OWNER`/`MANAGER`), and returns the full dict for `is_superuser=True`.
- **Template & Permission Tests (`tests/test_build_info.py`, `tests/test_browser_daily_workflow.py`):**
  - Verify `/login/`, `/register/`, and `/dashboard/` for non-superusers render `#footer-copyright` (`© <year> Rápido Pack` + translated `All rights reserved.`/`Todos los derechos reservados.`) and contain **zero** occurrences of `#footer-build-time`, `#footer-build-sha`, `#footer-build-env`, `"Powered by Django"`, or commit SHA / `"DEV"`/`"STAGING"`/`"PROD"` debug badges.
  - Verify `is_superuser=True` sees both `#footer-copyright` and `#footer-build-time`, `#footer-build-sha`, `#footer-build-env` across ES and EN.
- **Live Browser Viewport Audit (`320×711`, `360×800`, `390×844`, `1440×900`):**
  - Confirm copyright footer and superadmin build footer render cleanly without horizontal overflow or contrast issues.

---

## 7. Boundaries

- **Always do:** Gate `build_info` both in context processor and template (`is_superuser` only); keep ES/EN translations compiled; run all 5 CLI quality gates + Tier 1/Tier 2 audits.
- **Ask first:** Never expose commit SHAs or environment badges to non-superuser roles without explicit approval; never alter `storefront/` files.
- **Never do:** Hardcode personal/company copyright strings outside `SAAS_BRAND_NAME` + localized `"All rights reserved."`; leave `"Powered by Django & Gemini Vision"` visible to normal users.

---

## 8. Success Criteria

1. Anonymous users and all non-superadmin accounts (`Assistant`, `Tenant Owner`, `Manager`, `is_staff` non-superuser) see ONLY the clean copyright footer (`#footer-copyright`) and receive `build_info=None` in context across every template inheriting `base.html`.
2. Authenticated superadmins (`is_superuser=True`) retain `#footer-build-time`, `#footer-build-sha`, and `#footer-build-env` alongside the copyright line.
3. Zero `storefront/` changes, zero DB migrations, zero horizontal overflow down to `320×711`, and 100% passing quality gates.

---

## 9. Open Questions

- Copyright format assumed as `© <Year> Rápido Pack. All rights reserved.` / `Todos los derechos reservados.` using `SAAS_BRAND_NAME`; let me know if you want a custom legal entity name (`SAAS_LEGAL_ENTITY`) or different wording before I move to planning & implementation.
