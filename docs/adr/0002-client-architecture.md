# ADR 0002: Native client architecture

- Status: Accepted
- Date: 29 November 2026
- Source: [BEAST Android APK & Windows EXE Client Specification v1.0](../specifications/BEAST_Android_Windows_Client_Specification_v1_0.docx)

## Context

The responsive dashboard and installable PWA remain valid clients, but the specification defines a full mobile companion and a full desktop command centre. Native clients need platform-specific storage, notification, lifecycle and accessibility behaviour that a browser cannot provide reliably.

The Lenovo Ubuntu server already owns authentication, conversations, planning, policy, approval, task state, memory, audit and notifications. That must not be duplicated inside either client.

## Decision

- Android is implemented as a native Kotlin + Jetpack Compose APK.
- Windows is implemented as a Tauri 2 + React/TypeScript EXE.
- Both clients consume the existing authenticated FastAPI contract. Missing capabilities are added to the backend and tested before clients expose them.
- The server remains the only source of truth, policy engine and approval authority. Clients render server-reported state and never maintain authoritative copies.
- The PWA and browser dashboard remain supported interim clients.
- Production distribution is deferred: initial artifacts are unsigned/debug builds. Signing identities and update channels are configured locally and never committed.
- Web Push remains the PWA delivery path. Native Android uses Firebase Cloud Messaging with server-held tokens and server-only credentials. Windows uses native notifications while the desktop app is running, with a documented inbox-reconciliation strategy when closed.
- Server, API and client versions plus capability lists are exchanged safely. Unsupported capabilities produce an explicit explanation.
- Task, approval and execution history are centralised so the same task ID and audit correlations appear on every client.
- Disconnected running tasks are reconciled before any dangerous retry; success is never assumed.

## Consequences

- Rust/Cargo and the Android SDK are required for native builds and are bootstrapped through [docs/TOOLCHAIN.md](../TOOLCHAIN.md).
- Database changes follow [docs/MIGRATION_SAFETY.md](../MIGRATION_SAFETY.md); downgrade alone is not considered complete recovery.
- No provider key, VAPID private key, FCM server credential, database credential or device-agent credential is placed in either app package.
- HTTPS certificate validation is mandatory, access tokens stay out of URLs, and SSE streams use bearer headers, cancellation, reconnect and idempotency keys.
- The Windows desktop installer contains only the desktop client. The device agent is a separate, explicitly enrolled installation.
- Automation remains limited to the registered tool registry, central policy engine, exact plan previews, approval records and enrolled agents. No client or AI model may execute arbitrary commands.
- The frozen implementation sequence is [docs/CLIENT_PLAN.md](../CLIENT_PLAN.md).
