# PRD: Subscriber Feedback — Email Reply-To Shortcut (Phase 60V)

- **Module ID:** `subscriber-feedback`
- **Phase:** `60V`
- **Branch:** `subscriber_feedback_feature`
- **Idea Ref:** [subscriber-feedback.md](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/subscriber_feedback_feature/docs/ideas/subscriber-feedback.md)
- **Migration:** `0045_subscriberfeedback`

---

## 1. Objective & Scope

### Problem Statement
In `APP_MODE=saas` (`IS_SAAS_MODE=True`), subscribers (Owners, Managers, and Assistants—often operating mid-intake on narrow, low-DPI Android viewports such as the OPPO A74 `360×800` / `320×711`) have no fast, in-app channel to report bugs, workflow friction, or suggestions without leaving their active page or losing unsaved form state. Meanwhile, ad-hoc external messages arrive without diagnostic context (active URL path, workspace/plan, role, viewport, or deployed build SHA). We need a lean, zero-dependency feedback loop that lets any logged-in SaaS subscriber submit actionable feedback in under 15 seconds while letting the platform operator triage reports in `/platform-admin/feedback/` and reply directly from their standard email inbox or WhatsApp.

### Confirmed Scope Decisions
1. **SaaS-Only Gating (`IS_SAAS_MODE=True`):** All UI triggers (`#nav-feedback-btn`, `#mobile-link-feedback`, `#footer-feedback-btn`, `#subscriberFeedbackModal`) and `POST /api/feedback/` are strictly active when `IS_SAAS_MODE=True`. In single-store mode (`IS_SAAS_MODE=False`), triggers are hidden in templates, `POST /api/feedback/` returns HTTP `404`, and **0 extra DB queries** run on storefront or staff pages. Zero edits to `storefront/`.
2. **All Authenticated SaaS Subscribers:** Owners, Managers, and Assistants (including mobile `/intake/`) can open the feedback `<dialog>` from any authenticated workspace page without navigating away or losing unsaved intake/form input.
3. **In-App Confirmation Only:** Successful submission (`HTTP 201`) renders an accessible inline confirmation banner inside `<dialog>`; **no** auto-confirmation email is sent to the submitter.
4. **Single Support Recipient (`SAAS_SUPPORT_EMAIL`):** Best-effort Django `EmailMessage` is dispatched exclusively to `settings.SAAS_SUPPORT_EMAIL` (`soporte@rapidopack.es`, reusing the existing env var—no new env var added) with `reply_to=[submitter_email]` (when valid), clickable `UserProfile.phone` / `https://wa.me/<digits>` link, and **Organization Owner fallback contact** (name, email, phone/WhatsApp) whenever a non-Owner (e.g., Assistant) submits.
5. **DB-First Persistence & Lightweight `/platform-admin/feedback/` Triage:** `SubscriberFeedback` is always persisted to the database *before* attempting email delivery so SMTP errors never lose a report (`email_sent=False` is logged and surfaced in admin). Platform admins manage `Open` / `Resolved` status and internal `admin_notes` in `/platform-admin/feedback/` and Django Admin (`manager_admin_site`).

### Users & Core Goals
- **SaaS Subscriber (Owner, Manager, or Assistant):** Opens the feedback `<dialog>` from desktop nav/footer or `#mobile-nav-drawer`, taps one of three category chips (`Bug / Error`, `Workflow Friction`, `Idea / Suggestion`), types a short message, submits asynchronously without losing form state, and receives immediate in-app confirmation.
- **Platform Superadmin (`is_platform_admin`):** Receives an immediate diagnostic email in `SAAS_SUPPORT_EMAIL` with one-click `Reply-To` or WhatsApp (`wa.me`) follow-up (including Owner fallback for Assistants), and triages open reports (`Open` → `Resolved` + internal notes) in `/platform-admin/feedback/`.

---

## 2. Tech Stack, Schema & Interfaces

### Runtime & Dependencies
- **Framework:** Python 3.13, Django 5.x, Tailwind CSS, native HTML5 `<dialog>` (`closedby="any"` + outside-click fallback), Django `EmailMessage` (Mailjet SMTP in SaaS production; locmem/console in dev & tests). Zero new third-party packages.

### Data Model (`inventory/models.py`, Migration `0045_subscriberfeedback.py`)
```python
class FeedbackCategory(models.TextChoices):
    BUG = "bug", _("Bug / Error")
    FRICTION = "friction", _("Workflow Friction")
    IDEA = "idea", _("Idea / Suggestion")


class FeedbackStatus(models.TextChoices):
    OPEN = "open", _("Open")
    RESOLVED = "resolved", _("Resolved")
```

`SubscriberFeedback(models.Model)`:
- `organization`: `ForeignKey(Organization, null=True, blank=True, on_delete=models.SET_NULL, related_name="feedback_entries")`
- `user`: `ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="feedback_entries")`
- `category`: `CharField(max_length=20, choices=FeedbackCategory.choices, default=FeedbackCategory.BUG, db_index=True)`
- `message`: `TextField(max_length=2000)`
- `status`: `CharField(max_length=20, choices=FeedbackStatus.choices, default=FeedbackStatus.OPEN, db_index=True)`
- **Silent Diagnostic Snapshot:**
  - `page_url`: `CharField(max_length=500, blank=True, default="")`
  - `plan_code`: `CharField(max_length=60, blank=True, default="")`
  - `user_role`: `CharField(max_length=32, blank=True, default="")`
  - `viewport`: `CharField(max_length=32, blank=True, default="")`
  - `user_agent`: `CharField(max_length=300, blank=True, default="")`
  - `build_commit`: `CharField(max_length=40, blank=True, default="")`
- **Submitter Contact Snapshot:**
  - `submitter_email`: `EmailField(blank=True, default="")`
  - `submitter_phone`: `CharField(max_length=32, blank=True, default="")`
- **Dispatch & Triage:**
  - `email_sent`: `BooleanField(default=False)`
  - `admin_notes`: `TextField(blank=True, default="", max_length=2000)`
  - `resolved_at`: `DateTimeField(null=True, blank=True)`
  - `resolved_by`: `ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="resolved_feedback_entries")`
  - `created_at`: `DateTimeField(auto_now_add=True, db_index=True)`
  - `updated_at`: `DateTimeField(auto_now=True)`
- **Meta:**
  - `ordering = ["-created_at"]`
  - `indexes`:
    - `models.Index(fields=["status", "-created_at"], name="idx_sub_feedback_status_dt")`
    - `models.Index(fields=["organization", "-created_at"], name="idx_sub_feedback_org_dt")`

### Service Layer (`inventory/services/feedback_service.py`)
- **Constants:**
  - `FEEDBACK_MIN_LENGTH = 5`
  - `FEEDBACK_MAX_LENGTH = 2000`
  - `FEEDBACK_RATE_LIMIT = 5`
  - `FEEDBACK_RATE_WINDOW = 900` (15 minutes)
- **Functions:**
  - `consume_feedback_rate_limit(user_id: int) -> bool`: Per-user cache burst limiter using key `feedback_submit:{user_id}` (matching `views_account.py`).
  - `sanitize_page_url(raw_url: str | None, referer: str | None = None) -> str`: Accepts only relative paths starting with `/`; extracts path + query from same-origin `Referer` if `raw_url` is empty; strips control chars; rejects `javascript:`, `data:`, and protocol-relative `//`; truncates to 500 chars.
  - `sanitize_viewport(raw_viewport: str | None) -> str`: Enforces strict regex `^\d{2,5}x\d{2,5}$`, returning `""` otherwise.
  - `build_whatsapp_url(phone: str) -> str`: Extracts digits via `re.sub(r"\D+", "", phone)` and returns `https://wa.me/{digits}` iff `7 <= len(digits) <= 15`, else `""`.
  - `resolve_owner_contact(organization, exclude_user_id=None) -> dict | None`: Finds active `OrganizationMembership` with `role=OrganizationRole.OWNER` (`select_related("user", "user__profile")`) so non-Owner submissions include fallback Owner name, email, phone, and WhatsApp URL.
  - `submit_subscriber_feedback(*, request, category: str, message: str, page_url: str = "", viewport: str = "") -> SubscriberFeedback`: Validates `category` against `FeedbackCategory.values` and trimmed `message` (`5 <= len <= 2000`, raising `ValidationError` on invalid input); resolves `organization`, `plan_code`, `user_role`, `submitter_email`, `submitter_phone`, `user_agent`, and `build_commit` strictly server-side; persists `SubscriberFeedback` first; then invokes `send_feedback_support_email(feedback, owner_contact=...)` inside `try/except Exception` (logging errors, updating `email_sent=True` only on success).
  - `send_feedback_support_email(feedback: SubscriberFeedback, *, owner_contact: dict | None = None) -> bool`: Formats a single-line sanitized subject (`[Rápido Pack Feedback][<Category Label>] <Org or User>` with `\r`/`\n` stripped), plain-text body containing message, submitter contact + `wa.me` link, Owner fallback contact (when applicable), diagnostic snapshot (`page_url`, `plan_code`, `user_role`, `viewport`, `build_commit`, `user_agent`), and direct `/platform-admin/feedback/` URL; sends via Django `EmailMessage(to=[settings.SAAS_SUPPORT_EMAIL], from_email=settings.DEFAULT_FROM_EMAIL, reply_to=[submitter_email] if valid else None)`.

### URL Routes & Views (`inventory/urls.py`, `inventory/views_feedback.py`, `inventory/views_platform_admin.py`)
| Method & Path | Route Name | Auth & Protection | Responsibility |
|---|---|---|---|
| `POST /api/feedback/` | `inventory:submit_feedback` | `@login_required`, `@require_POST` | Returns `404` JSON if `not settings.IS_SAAS_MODE`; parses JSON or form body; enforces `consume_feedback_rate_limit` (`429`); validates & saves via `submit_subscriber_feedback` (`400` on `ValidationError`); returns `201` `{"ok": True, "id": fb.pk, "message": _("Thanks! Your feedback was sent to our support team.")}` |
| `GET /platform-admin/feedback/` | `inventory:platform_admin_feedback_list` | `@platform_admin_required` | Filters by `?status=open\|resolved\|all` (default `open`) and `?category=all\|bug\|friction\|idea`; single `.aggregate()` for `open`, `resolved`, `total`; `select_related("organization", "user", "resolved_by")` + bulk Owner contact map (0 N+1 queries); `Paginator` (25/page) |
| `POST /platform-admin/feedback/<int:feedback_id>/update/` | `inventory:platform_admin_feedback_update` | `@platform_admin_required`, `@require_POST` | Updates `admin_notes` (bounded to 2000 chars) and/or toggles `status` (`open` / `resolved`, setting or clearing `resolved_at` & `resolved_by`); flashes confirmation; redirects back preserving validated filter query params |
- `platform_admin_dashboard_view`: adds lightweight `open_feedback_count` (`SubscriberFeedback.objects.filter(status=FeedbackStatus.OPEN).count()`) for the header CTA badge on `platform_admin/dashboard.html`.

### Templates & UI
- **`inventory/templates/inventory/base.html` (strictly inside `{% if user.is_authenticated and IS_SAAS_MODE %}`):**
  - Desktop navbar trigger `#nav-feedback-btn` (`💬` + `hidden xl:inline` `"Feedback"`, next to `#nav-account-link` without crowding single-row desktop layout).
  - Mobile drawer link `#mobile-link-feedback` inside `#mobile-menu` (`min-h-[44px]`, closes drawer before opening modal).
  - Footer trigger `#footer-feedback-btn` inside `<footer>` (`min-h-[44px]`).
  - Native `<dialog id="subscriberFeedbackModal">` following `featurePaywallModal` (`closedby="any"` + outside-click fallback): 3 tap chips (`bug`, `friction`, `idea`, `min-h-[44px]`, `flex-wrap`, `min-w-0`), `<textarea>` (`text-base sm:text-sm`, `maxlength="2000"`, live character count), inline `role="alert"` / `role="status"` feedback banner, submit button with loading spinner (`data-loading-text`), async `fetch` POST sending `category`, `message`, `page_url: window.location.pathname + window.location.search`, `viewport: window.innerWidth + 'x' + window.innerHeight` without disturbing underlying form inputs.
- **`inventory/templates/platform_admin/dashboard.html`:**
  - Header CTA link `💬 Feedback` to `{% url 'inventory:platform_admin_feedback_list' %}` with open-count pill badge when `open_feedback_count > 0`.
- **`inventory/templates/platform_admin/feedback_list.html`:**
  - OPPO A74 `360×800` & `320×711` safe triage workspace: SaaS-only notice when `not IS_SAAS_MODE`, 3-card KPI strip (`Open`, `Resolved`, `Total`), status + category filter controls, feedback cards with category/status badges, message, tenant org link, plan/role chips, `mailto:` + `tel:` + `wa.me` links, Owner fallback contact strip (for Assistant submissions), diagnostic chips (`page_url`, `viewport`, `build_commit`, `email_sent` badge), internal `admin_notes` form + 1-click `Mark Resolved` / `Reopen` button.

### Django Admin (`inventory/admin.py`)
- Register `SubscriberFeedbackAdmin` on `manager_admin_site` with `list_display`, `list_filter`, `search_fields`, read-only snapshot fields, and editable `status` / `admin_notes`.

---

## 3. Security, Privacy & Mobile Ergonomics

- **Server-Side Attribution:** Client requests only supply `category`, `message`, `page_url`, and `viewport`. `user`, `organization`, `plan_code`, `user_role`, `submitter_email`, `submitter_phone`, `user_agent`, and `build_commit` are always derived server-side.
- **Injection & Abuse Protection:** Strip `\r`/`\n` from email subjects to prevent SMTP header injection; validate `reply_to` addresses via `validate_email`; reject unsafe URLs (`javascript:`, `data:`, `//`); enforce per-user cache rate limit (`5 / 15 min`, HTTP `429`).
- **Low-DPI & Mobile Safety (OPPO A74 `360×800` & `320×711`):** Zero horizontal overflow (`scrollWidth <= clientWidth`), `text-base sm:text-sm` inputs (no iOS Safari auto-zoom), no sub-12px micro-fonts, `min-w-0` / `flex-wrap` / `break-words` for Spanish text expansion, `>= 4.5:1` WCAG AA contrast, and no native `alert()`/`confirm()`.

---

## 4. Verification, Translations & Quality Gates

- **Localization:** Wrap all user-facing strings in `gettext` / `gettext_lazy` and `{% trans %}` / `{% blocktrans %}`; update `locale/es/LC_MESSAGES/django.po` and compile via `.venv\Scripts\python.exe manage.py compile_locales`.
- **Automated Tests (`tests/test_subscriber_feedback.py`):** Cover model defaults/indexes, service sanitization (`sanitize_page_url`, `sanitize_viewport`, `build_whatsapp_url`), `resolve_owner_contact`, DB-first persistence when SMTP raises, SaaS-only gating (`404` & hidden UI + 0 queries when `IS_SAAS_MODE=False`), burst rate limit (`429`), auth + `@platform_admin_required` RBAC, N+1 query guard on `/platform-admin/feedback/`, status/notes updates & safe redirects, Django Admin registration, and ES/EN rendering.
- **CLI & Audit Gates:** Pass `.venv\Scripts\ruff.exe check .`, `manage.py check`, `manage.py makemigrations --check --dry-run`, `manage.py compile_locales`, full `manage.py test`, plus Tier 2 `.agents/skills/post-impl-audit/SKILL.md` (`code-reviewer` + 4-viewport live `browser` critique).
