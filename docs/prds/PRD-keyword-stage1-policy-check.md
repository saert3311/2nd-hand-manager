# PRD: Keyword-Only Stage 1 Policy Check — Direction B (Phase 60S)

## 1. Objective & Scope

### Problem Statement
ClauseGuard Stage 1 (`evaluate_stage1_local`) currently suffers from two false-positive drivers:
1. During `/intake/` recognition (`identify_intake_product`), Stage 1 scans free-form `raw_note` *before* Gemini inspects the photos, injecting guessed clauses and letting noisy text hits persist across `STAGE_2_PIGGYBACK`.
2. Downstream (`generate_product_listing` and `Product.save()` -> `evaluate_stage1_local_for_product`), Stage 1 concatenates `ai_title + ai_description + raw_note + category_name`, causing everyday second-hand items (e.g., *pistola de masaje*, *cuchilla de batidora*, *batería incluida*) to trigger policy alarms on harmless prose.

### Users & Core Goals
- **Assistants & Managers (Daily Cataloging / Staging):** Benefit from near-zero ClauseGuard false positives across `/intake/`, `Product.save()`, and AI listing generation at **0 extra Gemini API calls or AI credits**, with internal policy keywords hidden from normal UI.
- **Platform Superusers (`is_superuser=True`):** Can inspect the extracted canonical Stage 1 policy keywords read-only in `#intakePolicyKeywordsDebug` (`/intake/`), `#clauseGuardPolicyKeywords` (`/products/<pk>/` ClauseGuard tab), and Django Admin (`ProductAdmin`) for rapid debugging.
- **Security Invariant:** Retain full Phase 60 prompt-injection protection so adversarial `raw_note` payloads automatically re-enable raw-text scanning and block `compliance_passed=true` overrides.

---

## 2. Architecture & Design Decisions (Direction B)

### Canonical Keywords Schema, Sanitization & Domain Persistence
- **Model & Migration (`inventory/models.py`, Migration `0042`):**
  - Add `Product.ai_policy_keywords = models.JSONField(default=list, blank=True)` and track `_initial_ai_policy_keywords` in `Product.__init__` / `Product.save()` so updates trigger Stage 1 re-evaluation and never falsely preserve stale Stage 2 clearance.
  - Expose `"ai_policy_keywords"` read-only in `ProductAdmin`.
- **Sanitizer (`inventory/services/compliance_service.py`):**
  - Export `MAX_POLICY_KEYWORDS = 8`, `MAX_POLICY_KEYWORD_LENGTH = 60`, and `sanitize_policy_keywords(raw)`.
  - Accepts `list`/`tuple` or JSON array string, strips protected XML delimiter tags (`strip_xml_tag_ci`), collapses whitespace, truncates each keyword to `60` chars, deduplicates accent-insensitively (`normalize_text`), and caps at `8` terms.

### Inverted `/intake/` Recognition, Keyword-Only Stage 1 & Firewall Fallback
1. **`evaluate_stage1_local(..., keywords=None, include_raw_note_on_keywords=False)`:**
   - When `clean_keywords` is non-empty, tokenize `". ".join(clean_keywords)` (isolating sentence boundaries so negations never bleed across distinct keywords) and evaluate **strictly** against those keywords (+ `category_slug` for marketplace rules like Vinted `VT-202`), setting `report["stage1_mode"] = "keywords"`.
   - When `include_raw_note_on_keywords=True` (prompt injection detected), append `raw_note` (`report["stage1_mode"] = "keywords_with_firewall_fallback"`).
   - When `clean_keywords` is empty (e.g. AI intake skipped), fall back cleanly to `title + description + raw_note + category_name` (`report["stage1_mode"] = "prose_fallback"`).
   - Store `policy_keywords` and `stage1_mode` inside `compliance_report`, and hash keywords inside `_compute_product_text_hash()`.
2. **Intake Inversion (`inventory/services/ai_service.py` — `IntakePreflightSchema` & `identify_intake_product`):**
   - Remove the pre-vision `evaluate_stage1_local(raw_note=...)` call and `TOP-3 CLAUSEGUARD` pre-injection.
   - Add `product_keywords: list[str]` to `IntakePreflightSchema` with canonical anti-colloquialism rules baked permanently into `PREFLIGHT_ES_INSTRUCTION` and `PREFLIGHT_EN_INSTRUCTION` (use `"masajeador de percusión"` / `"atornillador de impacto"` / `"aplicador térmico de silicona"` for harmless tools; always explicitly include genuinely restricted traits like `"réplica airsoft"`, `"arma"`, `"medicamento con receta"`, `"cosmético abierto"`, `"batería hinchada"`, `"falsificación"`).
   - Immediately after Gemini responds, run `evaluate_stage1_local(title=..., raw_note=..., category_slug=..., keywords=policy_keywords, include_raw_note_on_keywords=bool(matched_abuse_rules))` and merge with `merge_stage2_compliance_result(..., prevent_hard_block_clear=bool(matched_abuse_rules))`.
3. **Copywriting Refresh (`ProductListingSchema` & `generate_product_listing` / `generate_ai_view`):**
   - Add `product_keywords: list[str]` to `ProductListingSchema` so AI copywriting refreshes `Product.ai_policy_keywords` whenever clarified details or skipped-intake photos provide better context (`refreshed_keywords = sanitize_policy_keywords(data.get("product_keywords")) or existing_keywords`).

### Forms, Views & Superuser-Only Telemetry UI
- `ProductIntakeForm`: add hidden `ai_policy_keywords` (`#id_ai_policy_keywords`) parsed via `clean_ai_policy_keywords()`, populated in `intake.html` JS on `/intake/identify/` success and cleared if all photos are removed.
- `intake.html` (`#intakePolicyKeywordsDebug`) & `product_detail.html` (`#clauseGuardPolicyKeywords`): strictly gated behind `request.user.is_superuser` (plus view-level defense in depth passing empty list for non-superusers), styled OPPO A74-safe (`320×711` / `360×800`, `min-w-0 max-w-full break-words`, WCAG AA contrast, zero em-dashes).

---

## 3. Non-Goals
- Editable keyword UI for managers or assistants.
- Extra Gemini API calls or changes to credit billing / `PolicyClause` DB schema.
- Changes to `storefront/` or deterministic `CATEGORY_FLAG_MAP` rules (`VT-202`).
