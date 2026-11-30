# PRD: Rápido Pack SaaS Landing Revamp (Direction B) & Legal Trust Pages (Phase 60G)

- **Status:** Approved
- **Phase:** 60G (`saas_feature_flags_mvp`)
- **Idea One-Pager:** [`docs/ideas/saas-landing-revamp.md`](../ideas/saas-landing-revamp.md)
- **Target Audience:** Active Spanish Wallapop resellers (15–100 items/month) with a visible scale path for high-volume sellers and secondhand shops (50–500+ items/month)
- **Schema Impact:** Zero DB migrations (`APP_MODE=saas` only; `storefront/` untouched)

---

## 1. Problem & Audit Findings

A live UX and content review of the Phase 60E/60F landing page identified three structural conversion bottlenecks:
1. **Redundant Copy (~35–40% duplication):** A standalone 3-card *Benefits* section duplicated the 3-step *How It Works* grid back-to-back, *"no bots / 1-by-1 safe"* appeared 5 times (including nearly verbatim in FAQ 1), and *"50 active products / 100 credits / no credit card"* repeated 4 times across adjacent lines.
2. **Missing Workflow & Credit Mechanics:** Sellers could not see *how* raw phone photos + brief notes become a structured listing, *what* assisted 1-by-1 publishing actually does on Wallapop, *how* 100 monthly AI credits translate into real catalog throughput, or what Pro/Team capabilities exist (`AI pricing comps`, `ClauseGuard`, `Pallets ROI`, `Team seats`), while the single active Free Trial card sat isolated on desktop.
3. **Missing Legal Trust & Mobile Chrome Efficiency:** The sticky mobile header wrapped onto 2 rows (~110px tall), FAQs opened expanded by default, the footer contained internal *"Staging"* wording, and neither `/privacy/` nor `/terms/` existed in `config/urls_saas.py`.

---

## 2. Functional Requirements

### 2.1 Configuration & Context (`config/settings.py`, `inventory/context_processors.py`, `.env.example`)
Add four optional environment variables safe for public disclosure and customizable per deployment:
- `SAAS_SUPPORT_EMAIL` (default: `'soporte@rapidopack.es'`)
- `SAAS_LEGAL_ENTITY` (default: `SAAS_BRAND_NAME`, `'Rápido Pack'`)
- `SAAS_LEGAL_TAX_ID` (default: `''` — rendered cleanly only when non-empty)
- `SAAS_LEGAL_ADDRESS` (default: `'España'`)

All four plus `SAAS_DOMAIN` are exposed cleanly via `inventory.context_processors.saas_context(request)`. Document safe defaults in `.env.example`.

### 2.2 Bilingual Legal Routes (`config/urls_saas.py`, `inventory/views_saas.py`)
- `GET /privacy/` → `saas_privacy_view` (`name="saas_privacy"`, renders `saas/privacy.html`, `status=200`)
- `GET /terms/` → `saas_terms_view` (`name="saas_terms"`, renders `saas/terms.html`, `status=200`)
- Both views call `_require_saas_mode()` so they return `404` when `APP_MODE=storefront`.
- `/privacy/` accurately discloses controller metadata (`SAAS_LEGAL_ENTITY`, optional `SAAS_LEGAL_TAX_ID`, `SAAS_LEGAL_ADDRESS`, `SAAS_SUPPORT_EMAIL`), collected data, RGPD Art. 6 bases, real platform subprocessors (Mailjet SMTP, Google Gemini Vision API, Cloudflare Turnstile, Cloud/OCI storage, optional Meta Pixel), retention/deletion rules, and AEPD rights.
- `/terms/` accurately states service scope, non-affiliation with Wallapop S.L. or Vinted, user responsibility for assisted 1-by-1 publishing, verification & quota rules, user ownership of photos/catalog data, acceptable use, and Spanish jurisdiction.

### 2.3 Direction B Landing Architecture (`inventory/templates/saas/landing.html`)
1. **Compact Single-Row Responsive Header (`>= 44px` controls):**
   - Renders `logo-mark.png` (`32×32`) on `< sm` (`320×711`, `360×800`) and `logo-full.png` (`36px`) on `sm:+`, paired with compact `EN`/`ES` switcher, `Sign In` / `Iniciar Sesión`, and `Start Free` / `Empezar Gratis` (`#3FE8A3` Mint bg with `#0D1B3E` Navy text) on **one horizontal row** across all viewports.
2. **Band 1 — Hero with Before → After Proof:**
   - Tight headline, crisp subheadline, primary Mint CTA scrolling to `#registro`, ONE single non-duplicated trust line, and the live `default_plan` summary line.
   - `#heroPhoneMockup`: `#tabMockupInventory` (live stock states) + `#tabMockupAi` showing explicit **Input (Raw phone photo + 5-word note)** → **Output (Structured SEO title, description, price, `2 créditos` badge, and honest 1-tap `Copiar título` / `Copiar texto` / `Guardar enlace`)**.
3. **Band 2 — 3-Step Real Workflow Tour (`De tu móvil a Wallapop`, replaces redundant Benefits):**
   - Visual mini-UI previews for Step 1 (*Captura en móvil*: 10 photos, crop/rotate/WebP + note → AI draft), Step 2 (*Panel de control real*: live status pills *Borrador · Precio · Listo · Publicado · Vendido*, PWA mobile/desktop sync, *"Deja de llevar tus ventas a ciegas"*), and Step 3 (*Publicación asistida 1 a 1*: transparent mechanics explaining 1-tap title/text copy, photo pack, live link tracking, out-of-sync alerts, zero bots).
4. **Band 3 — Dark Navy (`#0D1B3E`) Unified Volume & Growth Switcher (`#volumeGrowthSection`):**
   - 3-pill accessible tab selector (`< 15` · `15–50` · `50+ / Tienda` items/month) dynamically computing monthly AI credit needs (`2 cr/item`), estimated hours saved, recommended tier, and relevant free vs. built-in Pro/Team modules (`AI pricing comps`, `AI web research`, `ClauseGuard`, `Pallets & Suppliers ROI`, `Team Assistants + ❓ Dudas`, upcoming Vinted + synchronized webstore), plus clean bold *especiales de lanzamiento* highlight (no unlinked fake underline).
5. **Band 4 — 3-Column Plan Comparison & Credit Rules (`{% if plans %}`):**
   - Compact 3-bullet *"Cómo funcionan los créditos"* explainer bar (`1 cr identificación` · `1 cr redacción IA` · `Reinicio mensual automático`).
   - Preserves `public_plan_count == 0` suppression and Phase 60D live `is_active=True, is_public=True` DB plan cards. When `public_plan_count == 1` (default launch state), complements the live starter plan card cleanly with balanced **Plan Pro** and **Plan Equipo** *Próximamente* preview cards showing **`Precio de lanzamiento próximamente`** (**no EUR price amounts** and keeping private DB plan codes/names unexposed until published).
6. **Band 5 — Inline `#registro` + RGPD Links (also in `saas/register.html`):**
   - Preserves zero-friction 3 required fields + optional `monthly_volume_tier` + Turnstile + concise RGPD consent line linking to `{% url 'saas_privacy' %}` and `{% url 'saas_terms' %}`.
7. **Band 6 — 5 Collapsed Sharp FAQs + Trust/Legal Footer:**
   - Five collapsed `<details>` answering (1) exact 1-by-1 Wallapop workflow & account safety, (2) monthly AI credit rules, (3) mobile PWA & photo handling without needing a computer, (4) photo-to-inventory workflow vs. standalone ChatGPT, and (5) data ownership, RGPD privacy, and account deletion.
   - Footer (`#0D1B3E`) removes *"Staging"* jargon, keeps white-pill `logo-full.png`, displays `SAAS_SUPPORT_EMAIL` (`soporte@rapidopack.es`), and links `/privacy/`, `/terms/`, `/login/`, `#registro`.

---

## 3. Non-Functional & Quality Guardrails

- **OPPO A74 & WCAG 2.1 AA Compliance:** Zero horizontal overflow down to `320×711` and `360×800`, `text-base sm:text-sm` form inputs, `#3FE8A3` strictly paired with `#0D1B3E` Navy text, no `transition-all`, `@media (prefers-reduced-motion: reduce)` honored.
- **`storefront/` Isolation:** Zero diffs in `storefront/` (`rapidopackvalencia.es`).
- **Zero-Failure Gate:** `ruff check .`, `manage.py check`, `manage.py compile_locales`, `manage.py makemigrations --check --dry-run`, full `manage.py test`, plus Tier 1 `code-reviewer` and Tier 2 live `browser` audit across `1440×900`, `1024×768`, `390×844`, `360×800`, and `320×711`.
