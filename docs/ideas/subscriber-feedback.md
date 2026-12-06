# Subscriber Feedback — Email Reply-To Shortcut (v1)

## Problem Statement
**How might we** let any logged-in SaaS subscriber (Owner, Manager, or Assistant — including mid-intake on a `320×711` OPPO A74) report a bug or workflow friction in under 15 seconds with automatic diagnostic context, while allowing the platform operator to triage in `/platform-admin/` and reply directly from their normal email inbox or WhatsApp without building a heavy support system?

## Recommended Direction
Build a **lean, native Django feedback modal paired with an email `Reply-To` workflow and a minimal `/platform-admin/` triage log** (zero third-party widgets or extra subscriptions). When running in SaaS mode (`IS_SAAS_MODE=True`), any authenticated subscriber can open a lightweight native `<dialog>` from the desktop nav/footer or `#mobile-nav-drawer` without leaving their current page or losing unsaved intake/form state. They pick one of three 1-tap category chips (**Bug / Error**, **Workflow Friction**, **Idea / Suggestion**), write a short message, and submit to see an immediate in-app confirmation banner.

Behind the scenes, the backend persists a `SubscriberFeedback` record first (so an SMTP hiccup can never lose feedback) along with a silent diagnostic snapshot: current URL path, `Organization`, active `Plan`, membership role, browser viewport, `User-Agent`, and `build_info.commit_short`. It then dispatches a best-effort Django `EmailMessage` to `SAAS_SUPPORT_EMAIL` (`soporte@rapidopack.es`) with `reply_to=[user.email]` plus the submitter's `UserProfile.phone` (and the Organization Owner's contact details as fallback when an Assistant submits). The operator replies directly from their inbox or WhatsApp and flips status (`Open` → `Resolved`) with an optional internal note inside `/platform-admin/feedback/`.

## Confirmed Product & Architecture Decisions

| Dimension | Confirmed Decision |
|---|---|
| **Deployment Scope** | `IS_SAAS_MODE=True` only (UI triggers hidden and endpoints disabled/`404` in `storefront` single-store mode) |
| **Target Audience** | All authenticated SaaS subscriber users (Owners, Managers, and Assistants — including mobile intake) |
| **Submitter Confirmation** | In-app confirmation banner/toast only (no auto-confirmation email sent to the submitter) |
| **Notification Recipient** | Existing `SAAS_SUPPORT_EMAIL` (`soporte@rapidopack.es`) only (no extra env var) |
| **Loop Closure** | Email `Reply-To: <user.email>` + clickable `UserProfile.phone` / WhatsApp link + Organization Owner contact fallback; lightweight `Open` / `Resolved` triage log in `/platform-admin/feedback/` |
| **Mobile Ergonomics** | OPPO A74 `360×800` & `320×711` safe (`text-base sm:text-sm` inputs, native `<dialog>`, zero top-bar crowding) |

## Key Assumptions to Validate
- [ ] **Subscribers will notice and use a drawer/nav feedback trigger when something breaks** — *Test:* Compare in-app submission volume during the first 30 days against ad-hoc WhatsApp/email complaints received outside the app.
- [ ] **Text + silent diagnostic context is enough to reproduce most bugs without screenshots** — *Test:* Track how often we have to reply asking *"can you send a screenshot?"* across the first 10 bug reports; if >30%, add optional 1-photo WebP upload in v2.
- [ ] **`Reply-To` email + phone fallback actually reaches Assistants** — *Test:* Check how many submissions come from Assistants with valid emails/phones vs. unreachable accounts; if replies bounce or go unseen, add an in-app notification badge in v2.
- [ ] **`SAAS_SUPPORT_EMAIL` is actively monitored** — *Test:* Confirm real inbox delivery/forwarding in production before launch so no subscriber report sits unread.

## MVP Scope

**In:**
- **Entry points (`inventory/templates/inventory/base.html`):** Compact feedback trigger in desktop nav/footer + `#mobile-nav-drawer` (rendered only when `IS_SAAS_MODE=True` for authenticated subscriber roles; styled cleanly for `360×800` and `320×711` with zero horizontal overflow).
- **Capture modal:** Native `<dialog>` submitting asynchronously via `fetch` POST (preserving current page & unsaved form state), with 3 category chips (`bug`, `friction`, `idea`), required short message (`max_length` bounded), accessible inline confirmation/error banner (`role="alert"`), and `text-base sm:text-sm` mobile inputs.
- **Silent diagnostic snapshot:** Current URL path, `Organization`, active `Plan` slug, membership role, viewport (`WxH`), `User-Agent`, and `build_info.commit_short`.
- **Persistence & abuse protection (`inventory/models.py`):** `SubscriberFeedback` model (`status`: `open` / `resolved`, `admin_notes`, `email_sent` boolean, timestamps) + per-user burst rate limit to prevent accidental double-taps or Mailjet quota burn.
- **Email alert (`config/settings.py` `SAAS_SUPPORT_EMAIL`):** Best-effort `EmailMessage` to `SAAS_SUPPORT_EMAIL` with `reply_to=[user.email]` (when available), full diagnostic context, submitter's `UserProfile.phone`, and Organization Owner contact fallback. Database persistence succeeds even if SMTP fails (errors logged and surfaced via `email_sent=False`).
- **Platform Admin triage (`inventory/views_platform_admin.py`):** Lightweight list under `/platform-admin/feedback/` with status/category filters, 1-click `Open` / `Resolved` toggle, internal note field, and open-feedback counter on `/platform-admin/`.
- **Bilingual ES/EN & quality gates:** Full `gettext` / `{% trans %}` coverage in `locale/es/LC_MESSAGES/django.po`, unit/view tests covering SaaS-mode gating, tenant/role attribution, DB-first + email fallback, rate limiting, and OPPO A74 viewport verification.

**Out (for v1):**
- Everything listed in **Not Doing (and Why)** below.

## Not Doing (and Why)
- **In-app reply threads & subscriber `/account/` ticket history** — Doubles UI, notification, and state-management complexity before feedback volume justifies it; email `Reply-To` + WhatsApp/phone handles early volume cleanly.
- **Screenshot / file uploads** — Adds OCI S3 storage, retention cleanup, and mobile picker edge cases; wait until real bug reports prove text + silent context isn't enough.
- **Error-banner "Report this problem" auto-hooks & client JS error ring buffer** — Useful v2 upgrade if submission rates are low, but unnecessary wiring for v1.
- **Auto-confirmation email to the submitter** — Keeps Mailjet usage minimal and avoids bouncing/spamming dummy Assistant addresses; the in-app confirmation banner gives immediate feedback.
- **Public / shared feedback board & upvoting** — Encourages bike-shedding and exposes multi-tenant subscribers to each other; `FeatureDemandEvent` already tracks passive feature demand.
- **Anonymous / public storefront feedback** — Invites spam (requiring Turnstile/moderation) and solves a different problem than authenticated subscriber workflow friction.
- **External SaaS widgets (Canny, Tally, Intercom)** — Adds recurring cost, third-party scripts, cookie/privacy surface, and hurts OPPO A74 load/layout ergonomics.

## Next Steps
- Confirm readiness to move into **Step 2 of `AGENTS.md`**: draft the technical PRD in `docs/prds/PRD-subscriber-feedback.md` and update `SPEC.md`.
