# Rápido Pack SaaS Landing Revamp & Legal Trust Foundation

## Problem Statement
How might we turn the Rápido Pack SaaS landing page (`rapidopack.es`) into a tight, zero-repetition product showcase that proves in 30 seconds exactly how an active Wallapop reseller goes from messy phone photos to a published, tracked listing — with transparent credit math, a visible Pro/Shop growth path, and real RGPD/legal trust pages — without overwhelming solo sellers?

## Recommended Direction
Adopt **Direction B — Unified Volume-Driven Product Showcase** plus real bilingual `/privacy/` and `/terms/` pages:

1. **Compact Single-Row Header + Before → After Hero:** Fix the 2-row sticky mobile header into a clean single-row bar (~60px) using `logo-mark.png` on `< sm` and `logo-full.png` on `sm:+`, and upgrade the Hero interactive smartphone mockup into an explicit **Before → After** proof (raw phone photo + 5-word note → structured Wallapop title, description, status, copy buttons, and exact `2 créditos` badge) so skeptics immediately see why this beats generic ChatGPT prompts.
2. **Delete Redundant Benefits → 1 Visual 3-Step Real Workflow Tour:** Remove the duplicate 3-card *Benefits* grid and replace *Benefits + How It Works* with one concrete walkthrough grounded in the actual app (`/intake/` → `/dashboard/` → `/products/<id>/`):
   - **Step 1 (Captura en móvil):** Multi-photo intake (up to 10 photos, crop/rotate/WebP), optional note, Gemini Vision identification & copywriting.
   - **Step 2 (Panel de control real):** Organized stock lifecycle (`Borrador`, `Precio pendiente`, `Listo`, `Publicado`, `Vendido`) with search, filters, and PWA mobile/desktop sync.
   - **Step 3 (Publicación asistida 1 a 1 — honest mechanics):** 1-tap copy title & description, ready-to-upload photo pack, saved live Wallapop URL, out-of-sync alerts, and zero mass bots.
3. **Dark Navy (`#0D1B3E`) Unified Volume & Growth Switcher:** One interactive 3-pill selector (`< 15` · `15–50` · `50+ / Tienda` artículos/mes) that dynamically updates:
   - Estimated monthly time saved & exact AI credit math (`1 cr identificación + 1 cr redacción = 2 cr por ficha completa`),
   - Relevant workflow & growth capabilities (solo Free Trial core vs. built-in Pro/Shop modules: AI pricing comps, AI web search, ClauseGuard policy checks, Pallets & Suppliers ROI, multi-seat Assistants + `❓ Dudas`, plus upcoming Vinted & synchronized webstore),
   - Recommended plan tier.
4. **3-Column Plan Comparison (No Locked Paid Prices):** Keep `Prueba Gratis (0 €)` active alongside **Plan Pro** and **Plan Equipo** preview cards badged *Próximamente* with *"Precio de lanzamiento próximamente"* (zero premature EUR price anchoring) plus a concise 3-line *"Cómo funcionan los créditos"* explainer. Live `is_active=True, is_public=True` DB plans still take over dynamically when published in `/platform-admin/plans/`.
5. **Frictionless `#registro` + Collapsed Sharp FAQs + Real Legal/Support Foundation:** Keep the inline signup form with an explicit RGPD consent notice linking to real bilingual `/privacy/` and `/terms/` pages (powered by `.env` legal variables defaulting to `soporte@rapidopack.es` and accurately disclosing Mailjet, Google Gemini, Cloudflare Turnstile, OCI storage, and optional Meta Pixel). Collapse 5 sharp non-repetitive FAQs by default and replace internal *"Staging"* footer copy with clean brand, support email, and legal links.

## Key Assumptions to Validate
- [ ] **Honest assisted-publish framing increases trust rather than hurting conversion** — verify signup conversion rate (`CompleteRegistration` via Meta Pixel) and Day-1 activation (first item created in `/intake/`).
- [ ] **Unified 3-pill volume selector clarifies credit math without causing mobile clutter** — verify zero horizontal overflow and clean interaction across `1440×900`, `1024×768`, `390×844`, `360×800`, and `320×711` via live `/browser` audit.
- [ ] **Previewing future Pro & Team capability tiers without EUR prices captures high-volume leads without anchoring pricing prematurely** — monitor `Organization.monthly_volume_tier == "more_than_50"` signups and `FeatureDemandEvent` clicks in `/platform-admin/`.
- [ ] **Env-parameterized `/privacy/` & `/terms/` satisfy baseline Spanish RGPD + LSSI-CE disclosure** — review populated `.env` legal entity/NIF/address values with the operator before opening paid traffic.

## MVP Scope
**In Scope (Zero DB migrations):**
- Revamp `inventory/templates/saas/landing.html` (Direction B 6-band layout, single-row mobile header, Before → After Hero mockup, 3-step honest workflow tour, `#0D1B3E` unified volume/capability switcher, 3-column active + *Próximamente* preview plans without paid prices, `#registro` RGPD notice, 5 collapsed FAQs, clean trust/legal footer).
- Add `saas_privacy_view` and `saas_terms_view` in `inventory/views_saas.py` guarded by `_require_saas_mode()`, mounted at `/privacy/` and `/terms/` in `config/urls_saas.py` with clean bilingual templates (`inventory/templates/saas/privacy.html` & `terms.html`).
- Add env-driven legal/support settings (`SAAS_SUPPORT_EMAIL`, `SAAS_LEGAL_ENTITY`, `SAAS_LEGAL_TAX_ID`, `SAAS_LEGAL_ADDRESS`) in `config/settings.py`, `inventory/context_processors.py`, and `.env.example`.
- Update `inventory/templates/saas/register.html` with the RGPD notice linking to `/privacy/` and `/terms/`.
- Full ES/EN translations (`django.po` + `compile_locales`), automated tests, and Tier 1 + Tier 2 live `/browser` verification.

## Not Doing (and Why)
- **No paid EUR prices on future Pro / Team preview cards** — keeps pricing flexibility until beta volume validates willingness-to-pay.
- **No live unauthenticated AI sandbox on the landing page** — prevents Gemini API quota abuse, bot scraping, and latency spikes before email verification.
- **No fake testimonials, user counters, or star ratings** — synthetic social proof destroys credibility with skeptical secondhand sellers.
- **No Stripe billing/checkout or Vinted API integration** — out of scope for the landing revamp; Phase 61+ handles billing once paid tiers activate.
- **No physical `storefront/` (`rapidopackvalencia.es`) changes** — strictly isolated from SaaS mode.

## Open Questions
- Before opening paid production traffic on `rapidopack.es`, populate `SAAS_LEGAL_ENTITY`, `SAAS_LEGAL_TAX_ID`, and `SAAS_LEGAL_ADDRESS` in production `.env`.
