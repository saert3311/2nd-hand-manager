# Uniform Landing Plan Cards (Capacity Bullets + Bottom-Grouped Unavailable Features)

## Problem Statement
**How might we** give all 3 plan cards in `inventory/templates/saas/landing.html` an identical, balanced vertical structure—folding plan limits (`active products`, `AI listings / month`, `seats`) cleanly into the bullet list without locking unannounced Pro/Team numbers, while grouping all unavailable (`✕`) capabilities cleanly at the bottom so visitors grasp tier differences in 3 seconds?

---

## Recommended Direction ("1 + 2": Uniform 2-Limit Top Bullets + Bottom-Grouped Unavailable Items)
Combine a single 4-zone vertical card layout (eliminating the DB-only `<dl>` table and aligning price/description slots across all cards) with 2 bold capacity bullets at the top, tier-ordered enabled (`✓`) features next, a subtle dashed hairline divider, and all unavailable (`✕`) features grouped at the bottom:

1. **Header + badge** (`Available now` / `Coming Soon`)
2. **Price slot** (`min-h-[40px] flex items-baseline`) — aligns `0.00 € / month` and `Launch pricing coming soon`
3. **Description slot** (`md:min-h-[60px]`) — aligns the checklist top hairline across all 3 cards on desktop without adding dead whitespace on narrow mobile viewports (`320×711` / `360×800`)
4. **Unified 13-row checklist (`_plan_feature_list.html`):**
   - **2 bold capacity bullets (`✓`, `is_limit=True`):**
     - *Free Trial (DB):* `50 active products`, `Up to ~50 AI listings / month`
     - *Pro Plan (Coming Soon):* `Higher active product capacity`, `Higher monthly AI listings`
     - *Team Plan (Coming Soon):* `High-volume shop catalog capacity`, `High-volume monthly AI listings`
   - **Included features (`✓`)** ordered naturally by tier (`Starter → Pro → Team`), with `Team & Assistant Seats` dynamically showing `(up to N seats)` when `max_seats > 1`
   - **Dashed hairline divider** (`border-t border-dashed border-slate-200`, omitted on Team where 0 items are disabled)
   - **Unavailable features (`✕`)** grouped at the bottom (`#4A5568` WCAG AA contrast, strikethrough, `sr-only` `"Not included:"`)

---

## Key Assumptions to Validate
- [ ] **Grouping `✕` items at the bottom makes tier differences clearer than interleaving `✓`/`✕` items** — *Validate visually on `1440×900` and `360×800`.*
- [ ] **Omitting `"1 user seat"` on Free/Pro does not create ambiguity** because `✕ Team & Assistant Seats` at the bottom clearly communicates single-user scope.
- [ ] **Equal 13-row card heights improve horizontal scanning and scroll-to-signup conversion.**

---

## MVP Scope
- Backend row ordering & capacity builders in `inventory/views_saas.py` (`LANDING_FEATURE_ORDER`, `_build_capacity_rows`, `_build_plan_feature_rows`, `_annotate_landing_plan`, `_build_landing_context`).
- Template alignment in `inventory/templates/saas/landing.html` and `inventory/templates/saas/_plan_feature_list.html`.
- Bilingual Spanish strings (`locale/es/LC_MESSAGES/django.po` + `.mo`), regression tests (`tests/test_saas_auth.py`), and `CHANGELOG.md`.

---

## Not Doing (and Why)
- **Not locking unannounced numeric limits on Coming Soon Pro/Team cards** — Keeps launch pricing/quota flexibility before Pro/Team subscriptions open.
- **Not duplicating `"1 user seat"` at the top alongside `✕ Team & Assistant Seats`** — Keeps every card concise at 13 crisp rows with zero redundant lines.
- **Not adding a DB migration** — Pure presentation change over existing `Plan` fields.

---

## Open Questions
- None (converged directly from `/idea-refine` Phases 1–2).
