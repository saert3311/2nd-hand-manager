# Capability Map: SaaS Auth Turnstile & Early Trial Conversion

- **Initiative:** Protect all SaaS authentication/recovery entry points with Cloudflare Turnstile and allow active trialing subscribers to convert early and pay their first invoice immediately.
- **Branch:** `feat/saas-turnstile-and-early-trial-conversion`
- **Phases:** Phase 62 (`saas-auth-turnstile`), Phase 63 (`early-trial-conversion`)

| Module id | Responsibility | Depends on | Specification |
|---|---|---|---|
| `saas-auth-turnstile` | Cloudflare Turnstile audit, `/reset/<uidb64>/<token>/` confirmation protection, widget expiry/error UX, privacy notice update, and E2E multi-viewport tests across SaaS login, registration, and recovery forms | `—` | [`docs/prds/PRD-saas-auth-turnstile.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/stripe_subscription_trials_setup/docs/prds/PRD-saas-auth-turnstile.md) |
| `early-trial-conversion` | Self-service "End trial & pay now" flow for `TRIALING` Essential workspaces (`trial_end="now"`, immediate invoice finalization/charge, 3DS/SCA `hosted_invoice_url` redirect, idempotent monthly credit unlock) | `—` | [`docs/prds/PRD-early-trial-conversion.md`](file:///C:/Users/Jose/.gemini/antigravity/worktrees/epic-tesla/stripe_subscription_trials_setup/docs/prds/PRD-early-trial-conversion.md) |

## Build Order

```text
saas-auth-turnstile  ──→  early-trial-conversion
```

*(Both modules have zero mutual dependencies or cycles; `saas-auth-turnstile` is implemented and verified first, followed by `early-trial-conversion`.)*
