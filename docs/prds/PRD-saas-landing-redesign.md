# Spec / PRD: High-Conversion Wallapop SaaS Landing Page, Frictionless Signup & Meta Pixel (Phase 60E)

## 1. Objective & Scope

### Problem Statement
The initial Phase 60B/60D SaaS landing page (`inventory/templates/saas/landing.html`) was built as a broad generic preview rather than a focused paid-acquisition funnel for active Wallapop sellers. It also sends anonymous visitors to a separate 4-field `/register/` page (requiring an upfront store/workspace name), captures no seller monthly volume segmentation, and lacks Meta Pixel (`CompleteRegistration`) event wiring for Meta Ads conversion optimization.

### Goals & User Stories
1. **Active Wallapop Sellers (`rapidopack.es` Visitors):**
   - Immediately understand the core value proposition: manage an organized mobile inventory first, let AI generate authentic product-grounded titles and descriptions, and publish safely one by one to Wallapop with zero mass-automation bots.
   - See an interactive mobile mockup demonstrating both the organized Inventory Panel (*Panel de Inventario*) and the AI-generated listing card (*Ficha IA*), followed by concrete benefits, 3-step workflow, future Vinted/webstore roadmap callout, live dynamic Plans powered by `/platform-admin/plans/`, a zero-friction inline signup form (`#registro`), and objection-busting FAQs.
2. **Founder / Platform Operator (`Rápido Pack`):**
   - Increase registration conversion rate by placing a 3-required-field inline signup form (`Nombre`, `Correo electrónico`, `Contraseña`) plus an optional 1-click lead qualification dropdown (*¿Cuántos productos sueles gestionar al mes?*) directly on `GET /`.
   - Segment new leads in `/platform-admin/` (`Organization.monthly_volume_tier`: `less_than_15`, `15_to_50`, `more_than_50`) to measure casual sellers vs. resellers and shops.
   - Measure Meta Ads ROI accurately via an optional numeric `META_PIXEL_ID` env setting that fires `PageView` on SaaS landing/auth screens and fires `CompleteRegistration` **exactly once** upon signup completion (`/verify-email/pending/`).

### Page Blueprint (Top to Bottom, Bilingual ES-first + EN)
All copy renders cleanly in both Spanish (`es`, primary directive copy verbatim/polished per PDF) and English (`en`) via Django `i18n`.

1. **Minimal SaaS Top Bar:** Brand logo + `SAAS_BRAND_NAME` (`Rápido Pack`), `EN | ES` language switcher (`set_language`), `Sign In` / `Iniciar sesión`, and CTA `Empezar gratis` / `Start Free` scrolling to `#registro` (or `Go to Workspace` when authenticated).
2. **Section 1 — Cabecera Principal (Hero):**
   - Top label: *"NUEVA HERRAMIENTA PARA VENDEDORES ACTIVOS DE WALLAPOP"* (EN: *"NEW TOOL FOR ACTIVE WALLAPOP SELLERS"*).
   - **H1:** *"Controla tu inventario, redacta anuncios con IA de verdad y publica en Wallapop sin poner en riesgo tu cuenta."*
   - **Subtitle:** *"Organiza todos tus artículos en un único panel de control desde tu móvil, deja que nuestra IA cree títulos y descripciones que venden por ti y publica uno a uno de forma rápida, segura y sin bots masivos."*
   - **Primary CTA (`#ctaStartFree`):** `[ Empezar mi prueba gratuita ahora ]` (`#059652`, `min-h-[48px]`, scrolls to `#registro`).
   - **Trust Micro-Copy:** *"Sin tarjeta de crédito · Configuración en 1 minuto · 100 % seguro para tus valoraciones"* + dynamic starter note pulling `default_plan` (`display_name`, `max_active_products|default_if_none:50`, `monthly_ai_credits|default_if_none:100`).
   - **Right-Hand Visual (below hero copy on mobile):** Interactive HTML/CSS **Smartphone Mockup** (`role="region"`, zero blurred PNGs, instant LCP, bilingual ES/EN) with an accessible 2-tab switch between:
     - **Tab A — Panel de Inventario:** Realistic mobile list of staged items with status badges (`Listo`, `Publicado`, `Pendiente`), prices, and credit counter.
     - **Tab B — Ficha generada por IA:** Structured persuasive Wallapop title + description preview ready for 1-tap copy/publish.
3. **Section 2 — Bloque de Beneficios (`Por qué los vendedores activos están cambiando su forma de publicar`):**
   - **Pillar 1 — Tu propio centro de mando (Inventario):** *"Deja de llevar tus ventas a ciegas. Carga primero tus artículos en la app y ten casi el 100 % de tu catálogo controlado, ordenado y listo para gestionar desde un solo panel en tu móvil."*
   - **Pillar 2 — IA enfocada al producto real:** *"Olvídate de textos genéricos de relleno que no convencen a nadie. Nuestra inteligencia artificial analiza tu artículo y redacta títulos y descripciones trabajados al detalle sin desgaste mental."*
   - **Pillar 3 — Velocidad real sin riesgo de bloqueos:** *"Cero bots masivos que ponen en peligro tu perfil y tus valoraciones. Publicas uno a uno desde tu panel de forma asistida, ágil y totalmente segura para tu cuenta de Wallapop."*
4. **Section 3 — Bloque "Cómo funciona" (`De tu móvil a Wallapop` — honoring strikethrough removing *"en 3 pasos sin pensar"*):**
   - **Step 1 — Sube tu producto a tu panel:** *"Añade los datos básicos y deja que la IA redacte al instante un título y una descripción listos para vender."*
   - **Step 2 — Mantén tu stock bajo control:** *"Tu artículo queda guardado y organizado en tu inventario privado para que nunca pierdas el rastro de lo que tienes."*
   - **Step 3 — Publica rápido en Wallapop:** *"Con un toque llevas la información lista a Wallapop, publicas de forma segura y pasas al siguiente producto."*
5. **Section 4 — Bloque de Visión de Futuro (distinct tinted/accented callout block):**
   - **Title:** *"Esto es solo el principio: crece con nosotros"*
   - **Copy:** *"Hoy puedes empezar a profesionalizar tus ventas en Wallapop con nuestra versión de lanzamiento. Muy pronto activaremos la conexión directa con Vinted y la posibilidad de generar tu propia tienda web sincronizada con tu inventario, todo gestionado desde este mismo panel. Regístrate hoy y asegúrate condiciones **especiales de lanzamiento** cuando activemos las nuevas funciones."* (with visual emphasis on *especiales de lanzamiento* per PDF underline).
6. **Section 5 — Dynamic Plans Block (Phase 60D Continuity, directly before registration):**
   - Driven live by `Plan.objects.filter(is_active=True, is_public=True, is_unlimited=False)` ordered by `display_order, monthly_price_eur, id`, rendered in an adaptive `1 / 2 / 3+` centered grid (`display_name`, `display_description`, `max_active_products`, `monthly_ai_credits`, `max_seats`, enabled Pro flags). Card CTAs focus/scroll smoothly to `#registro`. Omitted cleanly when `public_plan_count == 0`.
7. **Section 6 — Inline Registration Form (`#registro`, `Activa tu acceso gratuito hoy`):**
   - Frictionless form (`POST {% url 'inventory:register' %}` with hidden `<input type="hidden" name="source" value="landing">`):
     1. **Nombre** (`full_name`, required)
     2. **Correo electrónico** (`email`, required)
     3. **Contraseña** (`password`, required, min 8 chars + Show/Hide toggle)
     4. **Optional Dropdown:** *¿Cuántos productos sueles gestionar al mes?* (`monthly_volume_tier`: `""` blank `"Prefiero no decirlo / Seleccionar (opcional)"`, `less_than_15` *"Menos de 15"*, `15_to_50` *"Entre 15 y 50"*, `more_than_50` *"Más de 50"*).
   - `workspace_name` is hidden/optional on inline signup; when omitted in `SaaSRegistrationForm`, cleanly defaults to `<full_name>` (e.g. `"Espacio de Laura"` / fallback slug) while `/register/` still supports optional/explicit `workspace_name` for full backward compatibility.
   - Cloudflare Turnstile widget rendered above the button when `TURNSTILE_ENABLED=True`.
   - Primary submit CTA: **`[ Crear mi cuenta gratis ]`** (`min-h-[48px]`).
   - Validation errors from `landing` submit either re-render on `saas/landing.html` (scrolling/focusing `#registro` cleanly with preserved field values & accessible `role="alert"` messages) OR preserve full `/register/` compatibility. Re-rendering inline errors directly on `saas/landing.html#registro` when `source=landing` keeps the user on the exact funnel without jarring page jumps!
8. **Section 7 — Preguntas Frecuentes (`FAQs`):**
   - **Q1:** *¿Es seguro para mi cuenta de Wallapop?* — *"Totalmente. No utilizamos bots ni sistemas de publicación masiva automatizada. Tú mantienes el control y publicas uno a uno de forma asistida, protegiendo tu perfil y tus valoraciones."*
   - **Q2 (per handwritten `RETOCAR SI Y NO`):** *¿Necesito usar ordenador?* — *"No es obligatorio, pero puedes usar ambos. Todo el proceso —desde fotografiar tus artículos y generar los textos con IA hasta publicar en Wallapop— funciona directamente desde tu móvil, y si prefieres gestionar tu catálogo o copiar anuncios en pantalla grande, tu panel también está sincronizado en cualquier navegador de ordenador."*
   - **Q3 (per handwritten `?` clarity improvement):** *¿En qué se diferencia esta IA de usar ChatGPT por mi cuenta?* — *"Nuestra IA analiza directamente las fotos de tu producto, redacta fichas estructuradas listas para compraventa y las guarda automáticamente en tu inventario junto a tus precios, estados y enlaces — sin tener que subir fotos manualmente, copiar prompts ni dar contexto en cada artículo."*

### Meta Pixel (`CompleteRegistration`) Architecture
- Setting `META_PIXEL_ID` in `config/settings.py`: stripped and validated strictly against `re.fullmatch(r"\d{5,25}", val)` (non-matching values ignored safely so no script injection is possible via env typo). Documented in `.env.example`.
- Exposed in `saas_context()` only when `IS_SAAS_MODE=True`. Never injected in `APP_MODE=storefront` or internal workspace routes.
- Partial `inventory/templates/saas/_meta_pixel.html`:
  - Included in `saas/landing.html`, `saas/register.html`, and `saas/verify_email_pending.html`.
  - Initializes `fbq('init', '{{ META_PIXEL_ID }}')` and tracks `PageView` plus `<noscript><img>` fallback.
  - When `fire_meta_complete_registration` context boolean is `True` (popped **once** via `request.session.pop("fire_meta_complete_registration", False)` inside `verify_email_pending_view`), triggers `fbq('track', 'CompleteRegistration');`. Refreshing or hitting resend does not double-fire.

---

## 2. Tech Stack & Executable Commands

- **Runtime & Stack:** Python 3.13+, Django 5.2, PostgreSQL (`APP_MODE=saas`) / SQLite (dev & tests), Tailwind CSS, Vanilla JS (zero external slider/accordion JS dependencies).
- **Commands (Windows PowerShell via master `.venv`):**

```powershell
# 1. Lint & Style Check
C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\ruff.exe check .

# 2. Django System Check
C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\python.exe manage.py check

# 3. Create & Apply Schema Migration 0036
C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\python.exe manage.py makemigrations inventory --name organization_monthly_volume_tier
C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\python.exe manage.py migrate

# 4. Compile Bilingual Translation Catalogs (.po -> .mo)
C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\python.exe manage.py compile_locales

# 5. Migration Drift Check
C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run

# 6. Targeted SaaS & Plan Tests + Full Suite
C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\python.exe manage.py test tests.test_saas_auth tests.test_plan_management tests.test_platform_admin
C:\Users\Jose\antigravity\epic-tesla\.venv\Scripts\python.exe manage.py test
```

---

## 3. Project Structure

```text
epic-tesla/
├── .env.example                                              # Document optional META_PIXEL_ID=
├── config/settings.py                                        # Parse & strictly numeric-validate META_PIXEL_ID
├── inventory/
│   ├── models.py                                             # MonthlyVolumeTier choices + Organization.monthly_volume_tier
│   ├── migrations/0036_organization_monthly_volume_tier.py   # Schema migration for monthly_volume_tier
│   ├── admin.py                                              # Expose monthly_volume_tier in OrganizationAdmin
│   ├── context_processors.py                                 # Expose META_PIXEL_ID exclusively when IS_SAAS_MODE=True
│   ├── forms.py                                              # Optional workspace_name + monthly_volume_tier in SaaSRegistrationForm
│   ├── views_saas.py                                         # Landing registration form, session Meta conversion flag, source=landing error handling
│   └── templates/
│       ├── saas/
│       │   ├── _meta_pixel.html                              # Guarded Meta Pixel PageView + CompleteRegistration snippet
│       │   ├── landing.html                                  # High-conversion 7-section layout + smartphone mockup + inline form + FAQs
│       │   ├── register.html                                 # Include monthly_volume_tier & _meta_pixel.html
│       │   └── verify_email_pending.html                     # Include _meta_pixel.html (fires CompleteRegistration once)
│       └── platform_admin/
│           ├── dashboard.html                                # Show lead monthly_volume_tier pill in tenant directory
│           └── organization_detail.html                      # Show lead monthly_volume_tier summary
└── tests/
    ├── test_saas_auth.py                                     # Inline registration, optional workspace_name, volume tier, Meta Pixel one-shot & storefront isolation
    ├── test_plan_management.py                               # Updated dynamic Plans & 0-quota landing assertions
    └── test_platform_admin.py                                # Volume tier visibility in /platform-admin/
```

---

## 4. Code Style & Key Patterns

```python
# config/settings.py — Strict numeric sanitization prevents script injection via env typos
raw_pixel_id = os.getenv("META_PIXEL_ID", "").strip()
META_PIXEL_ID = raw_pixel_id if re.fullmatch(r"\d{5,25}", raw_pixel_id) else ""
```

```python
# inventory/views_saas.py — One-shot CompleteRegistration session consumption
def verify_email_pending_view(request):
    _require_saas_mode()
    pending_email = (request.session.get("pending_verify_email") or "").strip()
    fire_complete_reg = bool(request.session.pop("fire_meta_complete_registration", False))
    return render(
        request,
        "saas/verify_email_pending.html",
        {
            "pending_email": pending_email,
            "fire_meta_complete_registration": fire_complete_reg,
            "require_admin_approval": getattr(settings, "REQUIRE_ADMIN_APPROVAL", False),
        },
    )
```

---

## 5. Testing Strategy

1. **Form & Signup Unit/Integration Tests (`tests/test_saas_auth.py`):**
   - Posting inline from `/` (`source=landing`) with `full_name`, `email`, `password`, and optional `monthly_volume_tier="15_to_50"` (without `workspace_name`) creates User + `Organization(monthly_volume_tier="15_to_50")` + `Subscription(free-trial)` + sends verification email and redirects to `/verify-email/pending/`.
   - Duplicate/invalid POST from `source=landing` re-renders `saas/landing.html` cleanly with inline `role="alert"` error inside `#registro`, preserving submitted inputs and dynamic plans/FAQs.
   - Direct `/register/` POST with explicit `workspace_name` remains 100% compatible.
2. **Meta Pixel Security & One-Shot Firing Tests (`tests/test_saas_auth.py`):**
   - When `IS_SAAS_MODE=True` and valid numeric `META_PIXEL_ID="123456789012345"`: `/` renders `fbq('init', '123456789012345')` + `PageView` (no `CompleteRegistration`); first visit to `/verify-email/pending/` after signup fires `fbq('track', 'CompleteRegistration')`; refreshing `/verify-email/pending/` omits `CompleteRegistration`.
   - Non-numeric `META_PIXEL_ID` (e.g., `123';alert(1)//`) is stripped/ignored (`""`).
   - `APP_MODE=storefront` (`/` and `/tienda/`) never renders any Meta Pixel script even if `META_PIXEL_ID` is set.
3. **Plan Compatibility & Platform Admin Tests (`tests/test_plan_management.py`, `tests/test_platform_admin.py`):**
   - All Phase 60D dynamic plan visibility (`is_active`/`is_public`), `|default_if_none:` 0-quota hero rendering, and localized ES/EN rendering tests stay green.
   - `/platform-admin/` displays `monthly_volume_tier` cleanly for qualifying beta leads.
4. **Live Browser Critique (Tier 2 Post-Impl Audit):**
   - Inspect `/` (ES & EN), `#registro`, smartphone mockup tab toggle, FAQ accordions, and `/verify-email/pending/` across `1440×900` (above & below fold), `390×844`, `360×800` (OPPO A74), and `320×711` with `scrollWidth <= clientWidth` and `0` console/network errors.

---

## 6. Boundaries & Success Criteria

### Boundaries
- **Always do:** Preserve bilingual ES/EN parity via `django.po` + `compile_locales`, maintain zero horizontal overflow down to `320×711` (`OPPO A74`), enforce `text-base sm:text-sm` (`>= 16px` mobile inputs) and `|default_if_none:` for zero-value metrics, run full `ruff`, `check`, `compile_locales`, `makemigrations --check`, `test`, and Tier 1 + Tier 2 post-impl audits before requesting merge.
- **Ask first:** Never merge into `master` or push `master` without explicit user confirmation.
- **Never do:** Never trust unsanitized env values in inline `<script>` tags, never use bots or break Turnstile/prompt-firewall boundaries, never double-fire `CompleteRegistration` on page refresh, and never leak Meta Pixel or SaaS landing copy onto `APP_MODE=storefront` routes.

### Success Criteria
- `GET /` (`APP_MODE=saas`) delivers every directive section from the user's 3-page guide (including handwritten edits) plus the dynamic Phase 60D Plans block and interactive smartphone mockup.
- Inline registration succeeds with `Nombre`, `Correo electrónico`, `Contraseña`, and optional `monthly_volume_tier` (`<15`, `15–50`, `>50`), persisting the tier on `Organization` and surfacing it in `/platform-admin/`.
- `META_PIXEL_ID` tracks `PageView` and one-shot `CompleteRegistration` safely in `APP_MODE=saas` only.
- Zero regressions across all existing suites (`751+` tests green) and `0` horizontal overflow at `1440×900`, `390×844`, `360×800`, and `320×711`.

### Open Questions
- None — all product, FAQ, mockup, plans, and Meta Pixel assumptions were confirmed prior to finalizing this spec.
