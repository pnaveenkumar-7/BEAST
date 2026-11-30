# BEAST shared client foundation

This directory holds platform-neutral inputs and logic used by both native clients. The Lenovo server remains the only policy engine, approval authority and source of truth. Shared code must never cache provider keys, VAPID private keys, FCM server credentials, device credentials or access tokens in source, packages, logs or URLs.

## Canonical data

| File | Purpose |
| --- | --- |
| `design/tokens.json` | Hybrid colour, spacing, radius, typography and accessibility constants. `accessibility.minTouchTargetDp` is 48 and font scaling/reduced motion must be respected by both platforms. |
| `navigation/routes.json` | Route IDs, path templates, platform availability, required server capabilities and session requirements. |
| `typescript/src/generated/api.ts` | Generated TypeScript models from `contracts/openapi.json`. Never edit by hand. |
| `kotlin/src/main/kotlin/beast/generated/ApiModels.kt` | Generated Kotlin models from the same contract. Never edit by hand. |

Run `beast-export-contract` from `backend` after any API change, then rerun the contract-drift tests before changing shared client code.

## Platform-neutral modules

Both language implementations provide the same foundation:

- API client with HTTPS-only base URL validation (explicit loopback-only development override), bearer headers, no tokens in URLs or logs.
- Retry/backoff with injectable sleep, clock and randomness; retries are limited to transient statuses and network failures.
- Operation-keyed idempotency so a retried write reuses the same `Idempotency-Key`.
- Token-store interface and scope isolation. Real Android Keystore and Tauri secure-storage adapters are implemented in later platform phases; the shared test store is not a secure implementation.
- Session-expiry handling on `401`, including token clearing and an explicit callback.
- Backend error-code mapping that reads `details.code` from `BEASTError` responses.
- Version/capability gating against `GET /api/v1/system/version`.
- Offline connectivity state machine (`ONLINE`, `OFFLINE`, `RECONNECTING`).
- Typed design-token and navigation accessors.

## Verification

From the repository root:

```powershell
cd clients\shared\typescript
npm.cmd run typecheck
npm.cmd test

cd ..\..\..
& clients\android\gradlew.bat -p clients/shared/kotlin test
```

These unit tests do not require a live Lenovo server, Rust toolchain, Android emulator or signing identity. Platform builds and end-to-end server flows remain later phase gates.
