# Spec / PRD: Rápido Pack Brand Identity, Logos, Favicons & Unified Color Palette (Phase 60F)

## 1. Objective & Scope

### Problem Statement
The SaaS landing page (`inventory/templates/saas/landing.html`), SaaS auth templates, internal workspace (`inventory/templates/inventory/*.html`), Platform Admin (`inventory/templates/platform_admin/*.html`), and Django Admin (`inventory/templates/admin/*.html`) still use generic placeholder emerald/slate branding (`📦 2ndHand Staging`, `#059669` / `#059652` theme color, generic PWA icons, and no favicon links on `landing.html`).

### Goals & Confirmed Decisions
1. **Brand Assets & Favicons (Generated via Pillow from User-Uploaded Source Artwork):**
   - **Source Icon Mark:** `C:/Users/Jose/.gemini/antigravity/brain/20457e43-78a3-474a-b666-13cf73e884b5/.user_uploaded/media_1795781103921_b33e27ac.jpg`
   - **Source Horizontal Full Lockup:** `C:/Users/Jose/.gemini/antigravity/brain/20457e43-78a3-474a-b666-13cf73e884b5/.user_uploaded/media_1795781103923_46826988.jpg`
   - **Transparent, Tightly Trimmed UI Logos (`inventory/static/inventory/img/`):**
     - `logo-mark.png`: Transparent RGBA PNG of the isometric box + mint arrow + AI sparkle mark (`512px` max dimension for crisp Retina rendering).
     - `logo-full.png`: Transparent RGBA PNG of the horizontal icon + stacked `RÁPIDO` navy / `PACK` mint wordmark (`800px` width).
   - **Favicons & PWA Icons (`inventory/static/inventory/icons/`):** Generated from the icon mark (centered with balanced padding on clean `#FFFFFF` background for high iOS/Android home-screen & dark-tab legibility; `favicon-32x32.png` and `favicon.ico` with crisp transparency/clean backing):
     - `favicon.ico` (multi-size `16×16` + `32×32`)
     - `favicon-32x32.png` (`32×32`)
     - `apple-touch-icon.png` (`180×180`)
     - `icon-192.png` (`192×192`, preserving existing PWA & Web Push filename/dimensions)
     - `icon-512.png` (`512×512`, preserving existing PWA & Web Push filename/dimensions)
   - **Asset Wiring Targets:**
     - `inventory/templates/saas/landing.html`: `favicon.ico`, `favicon-32x32.png`, `icon-192.png`, `apple-touch-icon.png`, `<meta name="theme-color" content="#0D1B3E">`.
     - `inventory/templates/inventory/base.html`: Same full favicon/touch-icon suite + `<meta name="theme-color" content="#0D1B3E">` (inherited by all internal, auth, and platform-admin pages).
     - `inventory/templates/admin/base_site.html`: Favicons + `#0D1B3E` / `#12B3B0` / `#3FE8A3` header accents + `logo-mark.png` brand lockup in `#site-name`.
     - `inventory/views.py` (`manifest_view`): `theme_color: "#0D1B3E"`, `background_color: "#F7FAFC"`, `name: "Rápido Pack — Inventory & AI Staging"`, `short_name: "Rápido Pack"`, icons pointing to `/static/inventory/icons/icon-192.png` and `/static/inventory/icons/icon-512.png`.

2. **Official Rápido Pack Color Palette (`Color_pallete_rapido.pdf`) + WCAG 2.1 AA Guardrails:**
   - **Paleta Principal:**
     - `#0D1B3E` (**Azul Marino "Rápido"** / `brand-navy`, hover `#162A5A`): Primary headings (`H1`, `H2`), main text, dark primary buttons, strong borders, browser `theme-color`, footer/dark callout surfaces.
     - `#12B3B0` (**Turquesa "SaaS / AI"** / `brand-teal`, soft wash `#E6F8F7`, accessible text shade `#0A7B79`): Subtitles, icons, AI feature accents, active focus rings, secondary tags. *WCAG AA Rule:* because `#12B3B0` on `#FFFFFF` is `2.74:1`, use `#12B3B0` for icons, borders, large badges, and dark-surface text, and pair with `#0A7B79` (`5.14:1` AA) or `#0D1B3E` (`16.7:1` AAA) for small text and links on `#FFFFFF` / `#F7FAFC`.
     - `#3FE8A3` (**Verde Menta "Publicar"** / `brand-mint`, hover `#2BD993`): Primary CTA buttons (*"Empezar mi prueba gratuita ahora"*, *"Crear mi cuenta gratis"*, primary submit/save/publish actions), success highlights, speed indicators. **Mandatory PDF Rule:** ALWAYS pair `#3FE8A3` buttons/badges with **`#0D1B3E` Deep Navy text** (`10.7:1` WCAG AAA contrast — never white text on mint).
   - **Tonos Neutros:**
     - `#FFFFFF` (**Blanco Puro**): Main page backgrounds, cards, modals, header surface.
     - `#F7FAFC` (**Gris Ultra Claro** / `brand-canvas`): Alternate landing sections (*Cómo funciona*, *Visión de futuro*), internal workspace page background, form input fills (`border-[#CBD5E1]` / `border-slate-300` for crisp low-DPI OPPO A74 contrast).
     - `#4A5568` (**Gris Texto / Slate** / `brand-body`): Body copy, explanations, secondary descriptions (`7.5:1` WCAG AAA on white).
   - **Typography:** `Plus Jakarta Sans` (+ `Outfit` display headings on `landing.html`), loaded cleanly in both `saas/landing.html` and `inventory/base.html`.
   - **Operational Status Badge Preservation:** Retain distinct semantic operational status colors on internal pages (`amber` for Pending/Draft/Doubts, `rose` for Blocked/Delete/Errors, `sky` for Published, `brand-mint` + `brand-navy` for Ready/Success/Active CTAs) so warehouse staff can scan product states instantaneously while all brand chrome, buttons, tabs, focus rings, cards, links, and AI badges follow Navy/Turquoise/Mint.

3. **Responsive Logo Placement:**
   - **Landing Page (`saas/landing.html`):** Full horizontal logo (`logo-full.png`) in top navbar (`h-8 sm:h-10 w-auto`) and footer (`h-8 w-auto` on light surface or crisp light pill container on dark `#0D1B3E` footer so `RÁPIDO` navy text stays legible).
   - **Internal Workspace Navbar (`inventory/base.html`):** Full horizontal logo (`logo-full.png`, `h-8 sm:h-9 w-auto`) on `sm:` / desktop (`>= 640px`), switching cleanly to compact `logo-mark.png` (`h-8 w-8`) + tight short `Rápido Pack` label (hidden on ultra-narrow `< 360px` when doubts pill is present, or compact `text-sm font-extrabold text-[#0D1B3E]`) so the sticky navbar **never wraps or overflows** on `320×711` / `360×800` OPPO A74 screens OR `1024×768` desktop screens (preserving single-line nav layout).
   - **Auth Screens (`registration/login.html`, `saas/register.html`, `saas/verify_email_pending.html`, `saas/password_reset*.html`):** Centered `logo-full.png` header above the auth card.

4. **Complete Template Surface Scope & Storefront Isolation:**
   - **In Scope (22 UI templates + `manifest_view`):**
     - `inventory/templates/saas/landing.html`, `register.html`, `verify_email_pending.html`, `password_reset.html`, `password_reset_done.html`, `password_reset_confirm.html`, `password_reset_complete.html`
     - `inventory/templates/registration/login.html`
     - `inventory/templates/inventory/base.html`, `dashboard.html`, `intake.html`, `product_detail.html`, `pallets.html`, `pallet_edit.html`, `provider_edit.html`, `entitlement_denied.html`
     - `inventory/templates/platform_admin/dashboard.html`, `organization_detail.html`, `plans_list.html`, `plan_form.html`
     - `inventory/templates/admin/base_site.html`, `admin/login.html`
     - `inventory/views.py` (`manifest_view`)
   - **Out of Scope (100% Isolated):** All `storefront/` templates, static files, and `rapidopackvalencia.es` assets remain completely untouched.

---

## 2. Tech Stack & Executable Commands

- **Runtime & Stack:** Python 3.13+, Django 5.2, Pillow (local logo/favicon asset pipeline), Tailwind CSS config tokens in `inventory/base.html` & `saas/landing.html`.
- **Commands (Windows PowerShell via master `.venv`):**

```powershell
# 1. Lint & Style Check
C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\ruff.exe check .

# 2. Django System Check
C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\python.exe manage.py check

# 3. Compile Bilingual Translation Catalogs (.po -> .mo)
C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\python.exe manage.py compile_locales

# 4. Migration Drift Check
C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run

# 5. Targeted Branding & PWA Tests + Full Suite
C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\python.exe manage.py test tests.test_brand_identity tests.test_pwa_push tests.test_saas_auth
C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\python.exe manage.py test
```

---

## 3. Project Structure

```text
epic-tesla/
├── docs/prds/PRD-saas-brand-identity-and-palette.md       # This formal specification
├── SPEC.md                                                 # Section 58 brand identity record
├── inventory/
│   ├── static/inventory/
│   │   ├── img/
│   │   │   ├── logo-mark.png                               # Transparent 512px RGBA icon mark
│   │   │   └── logo-full.png                               # Transparent 800px RGBA horizontal lockup
│   │   └── icons/
│   │       ├── favicon.ico                                 # Multi-size 16x16 + 32x32 favicon
│   │       ├── favicon-32x32.png                           # 32x32 PNG favicon
│   │       ├── apple-touch-icon.png                        # 180x180 iOS home-screen icon
│   │       ├── icon-192.png                                # 192x192 PWA / Web Push icon
│   │       └── icon-512.png                                # 512x512 PWA splash icon
│   ├── views.py                                            # manifest_view theme_color (#0D1B3E), background_color (#F7FAFC), name
│   └── templates/
│       ├── saas/                                           # landing, register, verify_email_pending, password_reset*
│       ├── registration/login.html                         # Login page with logo-full.png & brand palette
│       ├── inventory/                                      # base, dashboard, intake, product_detail, pallets, pallet_edit, provider_edit, entitlement_denied
│       ├── platform_admin/                                 # dashboard, organization_detail, plans_list, plan_form
│       └── admin/                                          # base_site.html, login.html
└── tests/
    ├── test_pwa_push.py                                    # Updated theme-color (#0D1B3E) assertions
    └── test_brand_identity.py                              # Asset integrity, dimensions, HTML refs, palette & storefront isolation tests
```

---

## 4. Design Token Contract (Tailwind Config + CSS Custom Properties)

| Semantic Token | Hex Value | Contrast / Pairing Rule | Primary Usage |
| :--- | :--- | :--- | :--- |
| `brand-navy` | `#0D1B3E` | Text on `#FFFFFF` (`16.7:1` AAA) or on `#3FE8A3` (`10.7:1` AAA) | H1/H2 headings, primary dark buttons, strong borders, browser `theme-color`, footer/callout dark surfaces |
| `brand-navy-hover` | `#162A5A` | White `#FFFFFF` text on hover | Hover/active state for dark primary buttons |
| `brand-teal` | `#12B3B0` | Icons, borders, large accents, text on `#0D1B3E` | SaaS/AI technology icons, active accents, focus rings, soft highlight borders |
| `brand-teal-dark` | `#0A7B79` | Text/links on `#FFFFFF` / `#F7FAFC` (`5.14:1` AA) | Accessible small link/badge/subtitle text on light surfaces |
| `brand-teal-wash` | `#E6F8F7` | Paired with `#0D1B3E` or `#0A7B79` text | Subtle AI callouts, icon chip containers, active selection tint |
| `brand-mint` | `#3FE8A3` | **ALWAYS** paired with `#0D1B3E` text (`10.7:1` AAA) | Primary CTA buttons (*"Empezar mi prueba gratuita ahora"*, *"Crear mi cuenta gratis"*, save/publish), success pills, speed markers |
| `brand-mint-hover` | `#2BD993` | Paired with `#0D1B3E` text | Hover/active state for primary Mint CTAs |
| `brand-surface` | `#FFFFFF` | Base card/surface background | Main white background, elevated cards, modals, light navbar |
| `brand-canvas` | `#F7FAFC` | Paired with `border-slate-300` (`#CBD5E1`) on inputs | Alternate landing bands, internal workspace canvas, form input backgrounds |
| `brand-body` | `#4A5568` | Text on `#FFFFFF` (`7.5:1` AAA) | Body copy, paragraphs, secondary helper descriptions |

**Dark-Surface Logo Treatment Rule:** Because `logo-full.png` uses dark `#0D1B3E` lettering for `RÁPIDO`, whenever the logo is rendered inside a dark `#0D1B3E` container (such as the landing footer), it MUST be placed inside a crisp `#FFFFFF` pill/badge container (`bg-white rounded-xl px-3.5 py-2 inline-flex`) so `RÁPIDO` retains full contrast and legibility.

---

## 5. Testing Strategy

1. **Asset Verification (`tests/test_brand_identity.py`):**
   - Verify `logo-mark.png`, `logo-full.png`, `favicon.ico`, `favicon-32x32.png`, `apple-touch-icon.png` (`180×180`), `icon-192.png` (`192×192`), and `icon-512.png` (`512×512`) exist and load cleanly via Pillow.
   - Verify `logo-mark.png` and `logo-full.png` are RGBA PNGs with transparent background corners (`alpha == 0`).
2. **HTML & Manifest Integration (`tests/test_brand_identity.py`):**
   - Verify `saas/landing.html`, `registration/login.html`, `inventory/dashboard.html`, `inventory/intake.html`, `inventory/pallets.html`, `platform_admin/dashboard.html`, `admin/login.html`, and `/manifest.json` reference the new logos, favicons, `#0D1B3E` theme-color, and official palette tokens (`#3FE8A3`, `#12B3B0`, `#0D1B3E`, `#F7FAFC`, `#4A5568`).
   - Verify `storefront/` remains isolated (physical store pages continue using `storefront/img/apple-touch-icon.png` and never load `inventory/icons/` or SaaS branding).
3. **Updated PWA Tests (`tests/test_pwa_push.py`):**
   - Update existing `theme-color` assertions (`#059669` → `#0D1B3E`) and keep icon dimension assertions passing.
4. **Tier 1 + Tier 2 Post-Implementation Audit:**
   - Fresh `code-reviewer` subagent audit on full `master...HEAD` bundle.
   - Live `browser` subagent audit across `1440×900` (above & below fold), `390×844`, `360×800` (OPPO A74), and `320×711` covering `/`, `/login/`, `/dashboard/`, `/intake/`, `/pallets/`, and `/platform-admin/` with `scrollWidth <= clientWidth` and zero console/network errors.

---

## 6. Boundaries & Success Criteria

### Boundaries
- **Always do:** Preserve bilingual ES/EN parity via `django.po` + `compile_locales`, keep `|unlocalize` on numeric inputs, keep `text-base sm:text-sm` (`>= 16px` mobile inputs), maintain zero horizontal overflow down to `320×711` / `360×800` (OPPO A74) and single-line desktop navbar at `1024×768`, meet WCAG 2.1 AA (`>= 4.5:1`), run `ruff`, `check`, `compile_locales`, `makemigrations --check --dry-run`, full `manage.py test`, and Tier 1 + Tier 2 audits before requesting merge.
- **Ask first:** Never merge into `master` or push `master` without explicit user approval (`AGENTS.md` Rule #1).
- **Never do:** Never touch `storefront/` physical store templates/assets, never pair white text with `#3FE8A3` mint CTA buttons (always `#0D1B3E`), never place dark-navy logo text directly on dark `#0D1B3E` surfaces without a white pill container, never skip Step 5.5 or self-review.

### Success Criteria
- Crisp transparent Rápido Pack logos (`logo-mark.png`, `logo-full.png`) and full favicon/PWA icon suite load cleanly across SaaS landing, auth screens, internal workspace, Platform Admin, and Django Admin.
- Every in-scope template reflects the official `#0D1B3E` / `#12B3B0` / `#3FE8A3` / `#FFFFFF` / `#F7FAFC` / `#4A5568` visual system with preserved semantic operational badges and accessible contrast.
- All automated tests pass cleanly and live browser inspection confirms zero horizontal overflow or layout regression at desktop and narrow Android (`320×711`, `360×800`) viewports.

### Open Questions
- None — all 3 architectural/visual questions (storefront isolation, semantic operational status badge retention, and responsive internal navbar logo strategy) were confirmed prior to finalizing this specification.
