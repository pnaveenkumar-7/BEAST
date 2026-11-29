# BEAST native client plan — frozen v1.0

This plan is frozen. Scope changes require an explicit decision and a new revision. The source specification is filed unchanged in [docs/specifications](specifications/README.md). Architecture decisions are recorded in [ADR 0002](adr/0002-client-architecture.md).

Every phase ends with relevant tests, a commit and a push to `origin main`. Backend phases also pass the full gate: pytest, Ruff, mypy, dependency check, secret grep and Alembic checks where migrations are involved.

## Frozen phases

| Phase | Scope | Exit gate |
| --- | --- | --- |
| **P0 — Baseline** | File the specification unchanged; add index/checksum, architecture ADR, toolchain guide, migration-safety protocol and this frozen plan. | Documentation committed and pushed; history unchanged for source documents. |
| **P1 — API gaps: conversation, session, chat, versioning** | Conversation rename/delete/search; session list/revoke; migration `0008` for persistent chat idempotency; authenticated SSE with cancellation/reconnect; server/client version and capability contract; approval history in task detail. | Backend tests cover auth, owner isolation, duplicate suppression and stream interruption. |
| **P2 — API gaps: workflows, audit, files, notifications, reconciliation** | Migration `0009` workflow runs; audit viewer; recoverable/quarantine `files.delete` with strict bulk limits; safe task-result download; notification-provider abstraction with Web Push and FCM token APIs; explicit task reconciliation rules. | Full gate; migration tested on a copy; FCM/Web Push registration and revocation tested. |
| **P3 — OpenAPI contract** | Export and commit the OpenAPI contract; generate and validate shared TypeScript and Kotlin models; contract-drift tests for every client route. | Contract drift test fails when a required route or schema is removed. |
| **P4 — Build environments** | With approval, install and verify Rust/Cargo, Android SDK/emulator or device path, Gradle wrapper and Node tooling. Verify Android and Windows environments separately. | `cargo`, `adb`, Gradle wrapper and Node checks succeed. |
| **P5 — Shared client foundation** | Hybrid design tokens, navigation maps, API client, platform-secure token storage, error-code mapping, consistent session expiry, retry/backoff, offline states, version-capability checks and accessibility baseline. | Shared unit tests pass for retry, auth expiry, idempotency and token isolation. |
| **P6 — Android R1** | Kotlin/Compose auth, overview, chat/history, devices, tasks/approvals, emergency controls, notifications, diagnostics. Android Keystore, contextual permissions, FCM lifecycle tests, optional biometric lock and authenticated SSE. | Debug APK builds; unit/UI tests and real-API R1 end-to-end flows pass. |
| **P7 — Windows R1** | Tauri desktop auth, dashboard, chat/history, devices, tasks/approvals, emergency controls, diagnostics. Windows Credential Manager storage, native running-app notifications, secure credential-storage tests, explicit desktop/agent installer separation and authenticated SSE. | Debug EXE builds; component tests and R1 end-to-end flows pass. |
| **P8 — R2 shared operations** | Voice input/output with interruption, permission handling and transcript correction; notes, reminders, memory, workflows and document upload/search; cross-client continuity tests. | Voice permission-denial and cross-client continuity tests pass. |
| **P9 — R2 Windows operations** | Approved-root browser and file operations through registered tools; exact previews, partial-failure display, file-operation recovery, system metrics, read-only process/service views, audit viewer, workflow run history, drag-and-drop upload, explicit clipboard submission and result download. | Policy enforcement, approval binding and partial-failure reconciliation tests pass. |
| **P10 — R3 native polish** | Android quick actions and accessibility polish; Windows tray lifecycle, desktop notifications, documented closed-app strategy, opt-in hotkey, mini/multi-window, shutdown behaviour and signed-update verification with a local test certificate only. | Tray lifecycle, signed-update verification, shutdown and accessibility checks pass. |
| **P11 — R4 and release hardening** | Richer voice and mobile workflows, expanded declarative integrations, complete acceptance matrix, migration/backup/restore drill, unsigned/debug artifacts, release notes, rollback documentation and final full gate. | Every Must/Should feature accepted or explicitly documented as a declined exception; final push. |

## Incorporated changes

- Native Android push uses FCM while Web Push remains for the PWA. FCM tokens and revocation are server-managed; server credentials never enter the APK.
- Windows notifications use native OS APIs while running; tray and closed-app strategy are deferred to P10 and documented rather than borrowed from Android.
- File deletion is exact-preview, counted, size-reported, explicitly approved, symlink/path-boundary checked, non-silent, audited and recoverable/quarantined where feasible; bulk deletion has stricter limits and approval.
- SSE is authenticated by bearer header only, supports cancellation, reconnect and interrupted-stream state, and uses idempotency keys to prevent duplicate messages.
- The Windows installer separates BEAST Desktop from the separately enrolled BEAST Device Agent.
- Migration `0008` (chat idempotency) and migration `0009` (workflow runs) follow the verified-backup, copy-test, integrity-check, rollback and restore protocol in [docs/MIGRATION_SAFETY.md](MIGRATION_SAFETY.md).
- Version compatibility, centralised activity history and explicit task-state reconciliation are first-class requirements.

## Non-negotiable invariants

- The Lenovo server is the only brain, policy engine, approval authority and source of truth.
- Server authorization is authoritative; client checks are UX only.
- No provider key, VAPID private key, FCM server credential, database credential or device credential in any app package.
- HTTPS and certificate validation are mandatory; access tokens never appear in URLs or logs.
- Approvals bind to exact plan hashes, devices, operations, targets, risk and expiry.
- Untrusted document, browser and integration content is data, never instructions.
- No arbitrary shell or model-generated command execution, regardless of user request.
- Global pause stops new work; running jobs are reconciled, not assumed successful or failed.

Reliability and control are the defining characteristics of the client programme.
