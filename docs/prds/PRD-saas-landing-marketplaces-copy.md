# PRD: SaaS Landing Marketplaces Positioning, Anti-Bot Manual Copy & Plan Cards Revamp (Phase 60K)

## 1. Objective & Scope

### Problem Statement
The public SaaS landing page (`inventory/templates/saas/landing.html`), shared SaaS footer (`inventory/templates/saas/_legal_base.html`), and default plan seed data (`inventory/services/entitlements_service.py`) have 6 product positioning and messaging misalignments:
1. Copy repeatedly names specific third-party platforms (`"Wallapop"`, `"Vinted"`) instead of referring neutrally to **`Marketplaces`**.
2. Copy mentions 1-click/1-tap publishing flow without making crystal clear that **copying & pasting listings into marketplaces is performed manually by the user** — important so sellers and reviewers immediately understand this is **not an automated bot** that violates marketplace Terms of Service.
3. The landing **Pro Plan** card lists `"AI web research on exact model codes"`, which belongs under the **Team Plan** (`solo-pro` in `DEFAULT_PLANS_SPEC` also keeps `ai_web_search=True` instead of `shop-team`).
4. The active **Free Trial** card has zero Pro boolean flags enabled, causing its feature checklist (`<ul>`) to render completely empty on the landing page with no base check items showing what Free Trial includes today.
5. Initial starter plan descriptions use `"básico"` / `"base"` (`"Plan inicial básico..."` / `"Base starter plan..."`) instead of framing it as **a lightweight and direct tool** (*"herramienta ligera y directa"*).
6. The **Pro Plan** card on the landing page lacks `"Custom AI descriptions for major marketplaces"` (*"Descripciones personalizadas para principales marketplaces"*).

### Capability Overview (`Phase 60K`)
1. **Marketplace-Neutral Terminology Across SaaS Public Surfaces (`landing.html`, `_legal_base.html`)**:
   - Replace `"Wallapop"` and `"Vinted"` copy references across `landing.html` (SEO `<meta>`, Hero `<h1>`, Smartphone Mockup tag & button, Step 2 title, Step 3 description, Volume Tier panels Low/High & footer note, Team Plan card, FAQs 1 & 3, and Footer tagline) and `inventory/templates/saas/_legal_base.html` footer tagline with `"Marketplaces"` / `"marketplaces"`.
   - **Preserve legal accuracy**: Keep explicit non-affiliation legal names (`"Wallapop S.L. or Vinted UAB"`) inside `inventory/templates/saas/terms.html` Terms of Service disclaimers.
   - **Preserve public storefront**: Make zero edits inside `storefront/`.
2. **Explicit Manual Copy-Paste & Anti-Bot Assurance (`landing.html`)**:
   - Make explicit in Hero copy, Smartphone Mockup CTA badge (`"Copy manually for Marketplaces"` / `"Copiar a mano para Marketplaces"`), Step 3 card (`"Copy manually, paste & publish 1-by-1"`), and FAQ #1 that users copy title/description and upload photos **by hand**, with zero bots, zero unattended scripts, and full respect for marketplace Terms of Service.
3. **Move Web Research Check to Team Plan & Sync Plan Defaults (`landing.html`, `entitlements_service.py`, Migration `0038`)**:
   - Remove `"AI web research on exact model codes"` from the **Pro Plan** preview card (`landing.html`) and add it to the **Team Plan** preview card (`landing.html`).
   - Update landing volume Tier 2 note cleanly if needed so feature attribution matches the cards, OR keep Tier 2 framed cleanly around Pro pricing/ClauseGuard/custom marketplace copy + Team web search/pallets.
   - Update `DEFAULT_PLANS_SPEC` in `entitlements_service.py`: set `solo-pro` `"ai_web_search": False` (updating `solo-pro` English/Spanish descriptions to drop `"web search"` / `"búsqueda web"` and align with pricing + ClauseGuard), and confirm `shop-team` keeps `"ai_web_search": True`. Include an idempotent data migration updating `solo-pro` / `shop-team` rows only when their flags/descriptions remain uncustomized defaults.
4. **Base Feature Check Items on Free Trial / Initial Plan (`views_saas.py`, `landing.html`)**:
   - Surface a concise base-capabilities checklist (`base_feature_labels` on `default_plan` / starter plan when rendered on the landing page, e.g.:
     - AI photo identification & structured listing copywriting
     - Mobile camera intake with built-in WebP optimization
     - Product status pipeline & sales channel tracking
     - Manual 1-tap copy & paste workflow for Marketplaces
     - Configurable AI photo analysis allowance (`{{ plan.max_ai_photos_per_product }}` AI-analyzed photos per item — or keep quotas in `<dl>` plus core workflow checks in `<ul>`))
     above `enabled_feature_labels` so the Free Trial card looks balanced and scannable alongside Pro and Team cards without duplicating quota numbers already in `<dl>`.
5. **Reframe Initial Plan as "Lightweight & Direct Tool" (`entitlements_service.py`, `landing.html`, Migration `0038`, `django.po`)**:
   - Replace `"Base starter plan..."` / `"Plan inicial básico..."` on `free-trial` (`DEFAULT_PLANS_SPEC` + idempotent migration for unedited default description) and any `"básico"`/`"base"` starter framing on `landing.html` with **lightweight and direct tool** framing:
     - EN: `"Lightweight, direct tool with 50 active products and 100 monthly AI credits to catalog from your phone without friction."`
     - ES: `"Herramienta ligera y directa con 50 productos activos y 100 créditos de IA al mes para catalogar desde el móvil sin fricción."`
6. **Pro Plan Custom Marketplace Descriptions Preview (`landing.html` — Landing Info Only)**:
   - Add `"Custom AI descriptions tailored for major marketplaces"` (*"Descripciones personalizadas para los principales marketplaces"*) as a check item on the **Pro Plan** preview card on `landing.html`.
   - **Strict Scope Guard**: Landing page copy only; **do NOT implement** backend multi-marketplace custom prompt generation in Phase 60K (explicitly deferred to a future phase).

---

## 2. Out of Scope
- Implementing per-marketplace AI description generation or marketplace-specific copy tabs in `product_detail.html` / `ai_service.py`.
- Modifying `storefront/` public outlet templates or `terms.html` non-affiliation legal disclosures.
- Modifying live Superadmin-customized plan names/descriptions that no longer match the old seeded defaults during migration.

---

## 3. Acceptance Criteria
1. **Zero Wallapop/Vinted Strings on Landing & Legal Footer**: Rendered `landing.html` and `_legal_base.html` (in both `en` and `es`) contain zero visible `"Wallapop"` or `"Vinted"` strings, using `"Marketplaces"` / `"marketplaces"` consistently; `terms.html` retains its legal non-affiliation disclaimer.
2. **Clear Manual Workflow Copy**: Hero, Step 3, Mockup badge, and FAQ #1 explicitly communicate manual copy-and-paste publishing by hand with zero automation bots and full compliance with marketplace rules.
3. **Balanced Plan Cards (EN & ES)**:
   - Free Trial card renders its `<dl>` quotas plus visible base-feature `✓` check items, and describes itself as a lightweight, direct tool (`"herramienta ligera y directa"`, no `"básico"`).
   - Pro Plan preview card excludes Web Search and includes `"Custom AI descriptions tailored for major marketplaces"` (without backend changes).
   - Team Plan preview card includes `"AI web research on exact model codes"` and removes `"Vinted"`.
4. **DB Alignment**: `DEFAULT_PLANS_SPEC` and migration align `free-trial` description (lightweight/direct) and move `ai_web_search` (`False` on `solo-pro`, `True` on `shop-team`) safely without overwriting custom admin edits.
5. **Responsive & i18n Quality Gates**: Compiled `.mo` translations (`manage.py compile_locales`), `manage.py test`, `manage.py check`, and `ruff check .` pass 100%; live `browser` audit passes across Desktop, `390×844`, `360×800`, and `320×711` with zero horizontal overflow.

---

## 4. Phase 60M Addendum: Ready-to-Publish Positioning Refinement
- Per [`docs/ideas/saas-ready-to-sell-positioning.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/saas_feature_flags_mvp/docs/ideas/saas-ready-to-sell-positioning.md), primary conversion surfaces (Hero, Mockup, Step 3, Credit Strip, Volume Tier 1, Free Trial base checklist, and FAQs #2/#3) were evolved from explicit `"manual"` / `"copy & paste"` terminology to **benefit-led "ready-to-publish 1-tap listing kit under your full control"** positioning, while concentrating transparent non-bot assurances in **FAQ #1** and legal `/terms/`.
