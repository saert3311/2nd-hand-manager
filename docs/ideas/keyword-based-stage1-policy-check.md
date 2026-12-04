# Keyword-Only Stage 1 Policy Check (Direction B — Canonical Product Keywords + Superuser Telemetry)

## Problem Statement
How might we extract clean, canonical, product-defining keywords inside the existing `/intake/` Gemini identification call (and refresh them during AI copywriting) and run ClauseGuard Stage 1 (`evaluate_stage1_local`) strictly against those structured keywords—instead of noisy free-form `raw_note` and `ai_description` prose—so everyday second-hand items stop triggering false positives at **0 extra API calls or AI credits**, while keeping prompt-injection defenses and superuser observability intact?

## Recommended Direction
Adopt **Direction B (Post-Recognition Canonical Keywords + Firewall Fallback + Copywriting Refresh + Superuser-Only Visibility)**:

1. **Invert `/intake/` Recognition Order (`identify_intake_product`):**
   - Stop running `evaluate_stage1_local(raw_note=...)` *before* Gemini sees the photos during `/intake/` (saving ~150 wasted prompt tokens of guessed clauses and eliminating pre-vision false-positive lock-in in `STAGE_2_PIGGYBACK`).
   - Add `product_keywords: list[str]` (3–8 concise, canonical, non-colloquial terms) to `IntakePreflightSchema` and bake clear canonical-naming rules permanently into `PREFLIGHT_*_INSTRUCTION`:
     - Emit neutral, unambiguous nouns identifying what the item actually is (e.g., *"masajeador de percusión"* instead of *"pistola de masaje"*, *"atornillador de impacto"* instead of *"pistola de impacto"*).
     - Explicitly include compliance-relevant traits when genuinely present in photos or notes (e.g., *"réplica airsoft"*, *"medicamento con receta"*, *"cosmético abierto"*, *"batería hinchada"*, *"falsificación"*).
   - Immediately *after* Gemini responds, run `evaluate_stage1_local(keywords=product_keywords, category_slug=raw_cat)` deterministically in `<5ms` (`0` extra LLM calls or credits).
2. **Persist & Reuse Downstream (`Product.ai_policy_keywords` + Copywriting Refresh):**
   - Add `Product.ai_policy_keywords` (`JSONField(default=list, blank=True)`) and pass extracted keywords via a hidden input on `/intake/` (`ProductIntakeForm`).
   - Update `evaluate_stage1_local()` and `evaluate_stage1_local_for_product()` to accept `keywords: list[str]`: when non-empty, Stage 1 scans **only** those keywords (+ `category_slug` for marketplace compatibility like Vinted `VT-202`), completely ignoring noisy `raw_note` and `ai_description` prose. When empty (e.g. user skipped AI intake), fall back seamlessly to `title + raw_note`.
   - Include `product_keywords: list[str]` in `ProductListingSchema` so clicking **"Generate AI Listing"** (especially after new clarification answers or skipped intake AI) refreshes `Product.ai_policy_keywords` automatically in the same API call.
3. **Automatic Prompt-Injection Safety Net (`prompt_firewall.py`):**
   - For 99.9% of honest uploads, `raw_note` prose is never scanned by Stage 1 when `product_keywords` exist.
   - If `record_prompt_abuse()` flags `raw_note` (or clarifications) as a prompt-injection attempt (`is_suspicious=True`), automatically include `raw_note` alongside `product_keywords` in Stage 1 so adversarial inputs cannot trick Gemini into emitting harmless decoy keywords.
4. **Backend-Only for Users, Visible for Superusers (`is_superuser=True`):**
   - Keep `ai_policy_keywords` 100% hidden from regular SaaS users, managers, and assistants on `/intake/` and `/products/<pk>/`.
   - Render read-only keyword chips (`#clauseGuardPolicyKeywords`) strictly for `request.user.is_superuser` inside the ClauseGuard tab on `/products/<pk>/` (matching `#clauseGuardTokenSavings` from Phase 60L) and read-only in Django Admin (`ProductAdmin`).

## Key Assumptions to Validate
- [ ] **Canonical prompting eliminates common Spanish/English false positives without losing real recall:** Build an automated fixture suite testing tricky benign items (*pistola de masaje*, *pistola de silicona*, *cuchilla de batidora*, *taladro con batería*) alongside genuine prohibited items (*pistola airsoft*, *ibuprofeno*, *perfume abierto*, *batería hinchada*).
- [ ] **Canonical keywords match `PolicyClause` trigger vocabularies:** Verify that seeded `DEFAULT_POLICY_CLAUSES_SEED` keywords/stems still fire reliably on the exact restricted-item descriptors instructed in `PREFLIGHT_*_INSTRUCTION`.
- [ ] **Zero regression on prompt-injection firewall tests:** Confirm `tests/test_prompt_firewall.py` and `tests/test_compliance.py` stay 100% green under the conditional `is_suspicious` fallback.
- [ ] **`text_hash` invalidation stays accurate:** Ensure `_compute_product_text_hash` incorporates `keywords` so refreshed keywords properly invalidate stale compliance reports.

## MVP Scope
**In Scope:**
- `Product.ai_policy_keywords` (`JSONField(default=list, blank=True)`) + Django migration + read-only display in `ProductAdmin`.
- `product_keywords: list[str]` (sanitized, deduplicated, capped at max 8 terms <= 60 chars each) in `IntakePreflightSchema` and `ProductListingSchema` + canonical anti-colloquialism prompt instructions in EN & ES.
- `evaluate_stage1_local(keywords=...)` & `evaluate_stage1_local_for_product()` keyword-only matching with automatic fallback when `keywords` is empty or `prompt_firewall` flags `raw_note`.
- Hidden `ai_policy_keywords` JSON field wiring on `ProductIntakeForm` & `intake.html` (kept out of visible non-superuser UI).
- Superuser-only (`request.user.is_superuser`) read-only `#clauseGuardPolicyKeywords` display inside ClauseGuard on `product_detail.html` (OPPO A74 `320×711` / `360×800` safe, bilingual EN/ES).
- Comprehensive unit/integration tests + `CHANGELOG.md` + ES translations.

**Out of Scope:**
- Editable keyword UI for managers or assistants.
- Changes to Stage 2 AI targeted verification (`verify_product_compliance_ai`) billing/credits or `PolicyClause` DB schema.
- Changes to `storefront/` or `CATEGORY_FLAG_MAP` marketplace rules (e.g., Vinted `VT-202`).

## Not Doing (and Why)
- **Scanning `raw_note` + `ai_description` alongside `product_keywords` on normal items** — Reintroduces the exact prose false positives we are eliminating.
- **Showing keywords to regular managers/assistants** — Adds internal ClauseGuard jargon to daily screens; superuser-only visibility gives full diagnostic power with zero UX clutter.
- **Adding a separate LLM call for keyword extraction** — Piggybacking on `IntakePreflightSchema` and `ProductListingSchema` costs 0 extra calls, 0 extra latency, and 0 extra credits.
- **Removing `category_slug` from Stage 1** — Platform-specific eligibility (like Vinted disallowing appliances/power tools) depends on category mapping, not prose keywords.

## Open Questions
- Confirm passing `product_keywords` back through `/intake/` via hidden `<input id="id_ai_policy_keywords">` (matching `ai_title` and `estimated_retail_price`, completely invisible to users) vs. temporary session storage.
- Confirm capping `product_keywords` at **max 8 canonical terms** (each <= 60 chars) to keep Stage 1 and LLM schemas compact.
