# Spec / PRD: SaaS Landing UX Refinements, Plan Comparison Matrix & Multi-Page Mobile Overflow Audit (Phase 60O)

## 1. Objective & Scope

### Problem Statement
Visitors evaluating **Rápido Pack** on the public SaaS landing page (`inventory/templates/saas/landing.html`) currently encounter five UX gaps:
1. **Plan cards lack side-by-side feature contrast:** Free Trial, Pro, and Team cards list only positive bullets in varying formats, making it hard to see at a glance which capabilities are included (`✓`) vs. unlocked only in higher plans (`✕`).
2. **Hero smartphone mockup hides the AI transformation behind a second tab:** Opening on an `Inventory Panel` tab hides the core **Before → After AI** value proposition until the visitor clicks tab 2.
3. **Mobile overflow risk across SaaS and workspace pages:** Narrow Android viewports such as the **OPPO A74** (`360×800` and zoomed/low-DPI `320×711`) as well as `390×844` have not yet been swept end-to-end across all public SaaS/auth routes and core authenticated workspace screens in both Spanish (`es`) and English (`en`).
4. **Anti-bot / anti-blocking positioning is buried in FAQ #1:** Marketplace sellers worry first about account bans from automated bots; the Hero `<h1>`, Hero trust micro-copy, and Step 3 card should state anti-bot safety directly without inflating text volume.
5. **Sales volume switcher adds vertical bulk on mobile:** `#volumeGrowthSection` adds long scrolling on small screens before visitors reach the plans and registration form.

### Confirmed Decisions & Detailed Requirements

#### 1.1 Unified Enabled vs. Disabled Feature Checklists on Plan Cards
- **Scope (`inventory/views_saas.py`, `inventory/templates/saas/landing.html`):**
  - Every plan card on the landing page—both dynamic DB plans in `plans` AND the static `Pro Plan` / `Team Plan` Coming Soon preview cards rendered when `public_plan_count == 1`—must display the exact same unified, ordered capability checklist so visitors immediately compare what is **enabled (`✓`)** vs. **disabled (`✕`, dimmed/muted)** across plans.
  - Ordered checklist composition:
    1. Starter capabilities from `BASE_STARTER_FEATURE_LABELS` (always enabled across all plans):
       - AI photo identification & structured listing copy
       - Mobile camera intake + WebP optimization
       - Live stock pipeline (Draft, Ready, Published, Sold)
       - 1-tap ready listing kit for any Marketplace
    2. Non-internal feature flags from `FEATURE_FLAG_META` (excluding `public_storefront`), in canonical order:
       - `ai_pricing` — AI Pricing Estimates
       - `ai_policy_analyzer` — ClauseGuard AI Policy Check
       - `ai_web_search` — AI Web Research
       - `inventory_pallets` — Pallets & Suppliers ROI
       - `marketplace_sync` — Marketplace Link Sync
       - `team_assistants` — Team & Assistant Seats
       - `push_notifications` — Web Push Notifications
  - **Context contract (`inventory/views_saas.py`):**
    - `_annotate_landing_plan(plan, active_lang)` attaches `plan.feature_rows` as an ordered list of `{"key": str, "label": str, "enabled": bool}` dictionaries (marking all starter rows `enabled=True` and each non-internal `FEATURE_FLAG_META` row according to `bool(flags.get(key))`), while preserving `plan.base_feature_labels` and `plan.enabled_feature_labels` for backward compatibility.
    - When `public_plan_count == 1`, `_build_landing_context` also provides `preview_pro_feature_rows` and `preview_team_feature_rows` built from the exact same `BASE_STARTER_FEATURE_LABELS` and `FEATURE_FLAG_META` source:
      - **Pro Plan preview:** Starter rows + `ai_pricing`, `ai_policy_analyzer`, `marketplace_sync`, `push_notifications` enabled (`✓`); `ai_web_search`, `inventory_pallets`, `team_assistants` disabled (`✕`).
      - **Team Plan preview:** Starter rows + all 7 non-internal flags enabled (`✓`).
  - **Visual & accessibility rules:**
    - Enabled items render with teal checkmark (`✓`, `#0A7B79` / `#12B3B0`) and crisp `#0D1B3E` / `#4A5568` text.
    - Disabled items render with muted cross (`✕`) and dimmed `#4A5568` / `text-slate-500` contrast meeting WCAG 2.1 AA (`>= 4.5:1` on white, never faint `text-slate-300`/`400`) plus screen-reader-only localized status text (`sr-only`: `"Included:"` / `"Not included:"`).

#### 1.2 Hero Smartphone Mockup — Before → After AI Only
- **Scope (`inventory/templates/saas/landing.html`):**
  - Remove the 2-tab `role="tablist"` (`#tabMockupInventory`, `#tabMockupAi`) and `#mockupPanelInventory` completely.
  - Remove dead mockup tab-switching JS (`selectMockupTab`, `invTab`, `aiTab`) while retaining Meta Pixel `ViewContent` tracking if applicable on scroll/volume/plans.
  - Render the **Before → After AI** showcase directly inside `#heroPhoneMockup` below the phone top chrome:
    - Compact top header bar inside the phone screen (`✨ Before → After AI`).
    - **Before** card: `📷 Your quick input` · `3 WebP` + raw seller note (`"bosch 12v funciona bien 2 bat + cargador"`).
    - **After** card: `✨ AI Output · 2 credits` · `65 €`, structured title (`Bosch GSR 12V-15 Professional Cordless Drill + 2 Batteries & Case`), concise product-grounded description, and bottom status bar (`Ready kit + WebP photos` / `Listing ready · 1 tap`).
  - Must fit cleanly with zero horizontal overflow down to `320×711`.

#### 1.3 Mobile View Overflow Audit & Remediation Across All Pages
- **Target viewports (in both `es` and `en`):**
  - `390×844` (standard iPhone mobile)
  - `360×800` (OPPO A74 standard CSS viewport)
  - `320×711` (OPPO A74 low-DPI / Android display zoom)
- **Pages in scope:**
  - **Public SaaS & Auth pages:** `/`, `/register/`, `/login/`, `/verify-email/pending/`, `/password-reset/`, `/privacy/`, `/terms/`.
  - **Core Authenticated Workspace pages:** `/dashboard/`, `/intake/`, `/products/<pk>/`, `/pallets/`, `/account/`, `/platform-admin/`, `/platform-admin/plans/`.
- **Invariants:**
  - `document.documentElement.scrollWidth <= document.documentElement.clientWidth` on every audited page at `390×844`, `360×800`, and `320×711`.
  - Zero clipped buttons, truncated interactive labels, or overlapping header/card controls.
  - Interactive inputs remain `>= 16px` (`text-base sm:text-sm`) on viewports `<= 640px`, tap targets remain `>= 44px`, and flex/grid children use `min-w-0`, `flex-wrap`, and `break-words` where needed.
  - Remediate any overflow findings directly in the affected templates and verify via automated Playwright/browser sweeps.

#### 1.4 Anti-Bot / Anti-Blocking Messaging Without Adding Text Volume
- **Scope (`inventory/templates/saas/landing.html`, `locale/es/LC_MESSAGES/django.po`):**
  - Replace existing phrasing in-place (zero new paragraphs, banners, or bullet blocks):
    - **Hero `<h1>`:**
      - EN: `"Control your inventory, create real AI listings, and sell on Marketplaces without bots or account blocks."`
      - ES: `"Controla tu inventario, crea anuncios con IA de verdad y vende en Marketplaces sin bots ni bloqueos."`
    - **Hero trust micro-copy line:**
      - EN: `"No credit card · 1-minute setup · Zero bots, zero risk of account blocks"`
      - ES: `"Sin tarjeta · Listo en 1 minuto · Cero bots, cero riesgo de bloqueos"`
    - **Step 3 top cue & bottom bullet:**
      - Cue EN / ES: `"Anti-bot · 1 tap"` / `"Anti-bots · 1 toque"`
      - Bullet EN / ES: `"No automated bots: publish safely without risking blocks"` / `"Sin bots automáticos: publica seguro sin riesgo de bloqueos"`
  - Keep **FAQ #1** aligned with the same anti-bot, account-safe positioning.

#### 1.5 Hide Sales Volume Section on Mobile Viewports
- **Scope (`inventory/templates/saas/landing.html`):**
  - Add `hidden md:block` to `<section id="volumeGrowthSection" ...>` so the dark-navy monthly sales volume switcher is hidden on mobile viewports (`< 768px`, covering `320×711`, `360×800`, and `390×844`) and visible on tablet/desktop (`>= 768px`).
  - Desktop header navigation (`#landingSectionNav`) is already `hidden lg:flex`, so mobile visitors will not encounter any anchor link pointing to a hidden section.

---

## 2. Tech Stack & Executable Commands

- **Stack:** Python 3.13+, Django 5.2, Tailwind CSS (CDN on public SaaS templates), Vanilla JavaScript, polib (`compile_locales`), Ruff, Playwright / Django `StaticLiveServerTestCase`.
- **Commands (Windows PowerShell via `.venv\Scripts\...`):**

```powershell
# 1. Lint & style check
.venv\Scripts\ruff.exe check .

# 2. Django system check
.venv\Scripts\python.exe manage.py check

# 3. Compile bilingual translation catalogs (.po -> .mo)
.venv\Scripts\python.exe manage.py compile_locales

# 4. Run targeted SaaS & mobile responsive tests
.venv\Scripts\python.exe manage.py test tests.test_saas_auth

# 5. Run full automated test suite
.venv\Scripts\python.exe manage.py test
```

---

## 3. Project Structure

```text
saas_landing_page_updates/
├── docs/prds/PRD-saas-landing-updates.md        # This specification
├── SPEC.md                                      # Phase 60O summary entry
├── inventory/
│   ├── views_saas.py                            # feature_rows + preview_pro/team_feature_rows builders
│   └── templates/
│       ├── saas/
│       │   ├── landing.html                     # Plan checklists, Before->After mockup, anti-bot copy, hidden md:block volume section, mobile overflow fixes
│       │   └── ...                              # Any auth/legal SaaS templates adjusted during mobile overflow sweep
│       ├── registration/login.html              # Audited for mobile overflow (fixed if needed)
│       ├── inventory/*.html                     # Core workspace pages audited for mobile overflow (fixed if needed)
│       └── platform_admin/*.html                # Platform admin pages audited for mobile overflow (fixed if needed)
├── locale/es/LC_MESSAGES/
│   ├── django.po                                # Spanish translations for updated anti-bot & plan checklist strings
│   └── django.mo                                # Compiled catalog
└── tests/
    └── test_saas_auth.py                        # Unit, view, localization, and mobile overflow assertions
```

---

## 4. Code Style & UI Constraints

- **Plan checklist template pattern (`inventory/templates/saas/landing.html`):**

```django
<ul class="mt-4 pt-3 border-t border-slate-200 space-y-1.5 text-xs sm:text-sm">
  {% for row in plan.feature_rows %}
  <li class="flex items-start gap-2 min-w-0 {% if row.enabled %}text-[#0D1B3E]{% else %}text-[#4A5568] opacity-75{% endif %}">
    <span class="{% if row.enabled %}text-[#0A7B79]{% else %}text-[#4A5568]{% endif %} font-bold shrink-0" aria-hidden="true">
      {% if row.enabled %}✓{% else %}✕{% endif %}
    </span>
    <span class="sr-only">
      {% if row.enabled %}{% trans "Included:" %}{% else %}{% trans "Not included:" %}{% endif %}
    </span>
    <span class="break-words {% if not row.enabled %}line-through decoration-slate-400{% endif %}">
      {{ row.label }}
    </span>
  </li>
  {% endfor %}
</ul>
```

*(Note: during implementation/visual review, evaluate whether muted `opacity-75` without strikethrough or subtle strikethrough reads cleaner on `320×711` while keeping `>= 4.5:1` contrast.)*

- **UI Surface & Design Rules:**
  - Respect Gemini DemoLab (`gemini-frontend-design`) typography/hierarchy/transition rules (explicit CSS transition properties, `prefers-reduced-motion`, zero decorative eyebrows/clutter) while preserving SaaS brand tokens (`#0D1B3E`, `#3FE8A3`, `#12B3B0`, `#F7FAFC`, `Outfit` + `Plus Jakarta Sans`) and internal workspace conventions.
  - Enforce OPPO A74 low-DPI & narrow mobile rules (`360×800` and `320×711`): `min-w-0`, `flex-wrap`, `break-words`, `>= 16px` mobile inputs, `>= 44px` touch targets, `|unlocalize` on numeric form values.

---

## 5. Testing Strategy

- **Django View & Template Tests (`tests/test_saas_auth.py`):**
  - Assert `_build_landing_context` attaches identical ordered `feature_rows` keys to every DB plan (`plans`) as well as `preview_pro_feature_rows` and `preview_team_feature_rows` (including `✓` enabled and `✕` disabled states).
  - Assert `#heroPhoneMockup` renders `Before → After AI` directly and does **not** render `#tabMockupInventory` or `#mockupPanelInventory`.
  - Assert `#volumeGrowthSection` carries `hidden` and `md:block` responsive visibility classes.
  - Assert anti-bot / anti-blocking copy appears in both English (`en`) and Spanish (`es`) responses.
- **Mobile Overflow & Visual Verification (`390×844`, `360×800`, `320×711`):**
  - Run automated Playwright / live browser checks across all public SaaS/auth pages (`/`, `/register/`, `/login/`, `/verify-email/pending/`, `/password-reset/`, `/privacy/`, `/terms/`) and core authenticated workspace pages (`/dashboard/`, `/intake/`, `/products/<pk>/`, `/pallets/`, `/account/`, `/platform-admin/`, `/platform-admin/plans/`) verifying `scrollWidth <= clientWidth` and zero clipped or overlapping controls.
  - Follow `post-impl-audit` Tier 2 live browser critique across Desktop (above & below fold) and mobile viewports before requesting merge.

---

## 6. Boundaries

- **Always:**
  - Follow `AGENTS.md` workflow (`docs/prds/` → `SPEC.md` → `tasks/plan.md` & `tasks/todo.md` → incremental commits → bilingual `.po`/`.mo` + tests + `CHANGELOG.md` → Step 5.5 `post-impl-audit` → Step 6 Merge Readiness Packet).
  - Wrap all new/changed user-facing strings in `{% trans %}` / `_()` / `_lazy()` and compile `.mo` via `manage.py compile_locales`.
  - Pass `ruff check .`, `manage.py check`, `manage.py compile_locales`, and 100% of `manage.py test`.
- **Ask First:**
  - Any merge into `master`, fast-forward, tag creation, or push to `origin/master`.
  - Any database schema migration or modification to `storefront/` templates/views.
- **Never:**
  - Create database migrations for this landing/UI update (pure view context, template, CSS, localization, and test changes).
  - Touch `storefront/` files (out of scope for SaaS landing and staff workspace audit).
  - Commit `.env`, secrets, or SQLite backup archives.

---

## 7. Success Criteria

- [ ] Every plan card (DB plans and launch-phase Pro/Team previews) displays the unified ordered checklist with clear `✓` enabled and `✕` disabled indicators and accessible `sr-only` labels.
- [ ] Hero `#heroPhoneMockup` shows only the **Before → After AI** showcase (no Inventory Panel tab or panel).
- [ ] `#volumeGrowthSection` is hidden on mobile (`hidden md:block`) and visible on `md+` screens, with no broken mobile navigation links.
- [ ] Hero `<h1>`, Hero trust micro-copy, and Step 3 card communicate anti-bot / anti-blocking protection concisely without adding text volume (verified in both EN and ES).
- [ ] Zero horizontal overflow (`scrollWidth <= clientWidth`) and zero clipped controls across all public SaaS/auth pages and core authenticated workspace pages at `390×844`, `360×800`, and `320×711` in both EN and ES.
- [ ] `ruff check .`, `manage.py check`, `manage.py compile_locales`, and `manage.py test` pass 100%, and `post-impl-audit` passes with zero unresolved findings.

---

## 8. Open Questions

1. **Exact Anti-Bot Copy Wording (EN & ES):** Confirm the proposed concise strings in Section 1.4 (e.g., EN `"Control your inventory, create real AI listings, and sell on Marketplaces without bots or account blocks."` / ES `"Controla tu inventario, crea anuncios con IA de verdad y vende en Marketplaces sin bots ni bloqueos."`) match your desired brand tone.
2. **Launch Preview Pro vs. Team Feature Split:** Confirm whether **Pro Plan** (`public_plan_count == 1`) should show `ai_pricing`, `ai_policy_analyzer`, `marketplace_sync`, and `push_notifications` as enabled (`✓`) while reserving `ai_web_search`, `inventory_pallets`, and `team_assistants` for **Team Plan** (`✕` on Pro, `✓` on Team).
