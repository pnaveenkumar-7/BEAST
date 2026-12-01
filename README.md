# BEAST

## Personal AI Assistant and Multi-Device Automation Platform

BEAST is a hybrid personal assistant that accepts natural-language text and voice requests, creates validated plans, invokes approved tools, executes permitted actions on enrolled devices, stores selected context, and reports verified outcomes through web and mobile interfaces.

The project is implemented in phases from the included Word documents, which remain the source requirements and implementation blueprint.

## Current status

- [x] Project requirements and architecture documents collected
- [x] Git repository initialized
- [x] Core backend foundation: auth, database, migrations, health and policy primitives
- [x] Safe local automation: approved roots, search, preview, controlled changes and undo
- [x] Task lifecycle with plan validation, approval binding and audit events
- [x] Device enrolment, per-device credentials, heartbeats and authenticated job polling
- [x] Minimal Windows agent client for approved roots and verified plans
- [x] Authenticated chat with deterministic local planner and previews
- [x] Provider-neutral cloud adapter with local revalidation (disabled until a rotated key is supplied)
- [x] Owner-scoped memories, text/PDF ingestion and source-aware retrieval
- [x] Responsive web dashboard served by the API
- [x] Installable Android PWA client with alerts, app-shell caching and no API/token caching
- [x] Browser push-to-talk and spoken replies on the same approval path
- [x] Notes, reminders, safe task cancellation and verified owner-scoped alerts
- [x] Declarative integration catalogue with strict preview-only browser rules
- [x] Bounded recurring workflows with conditions, retries and owner-scoped controls
- [x] Security headers, sanitized correlation IDs, enrolment rate limits and production config checks
- [x] Verified SQLite backups, guarded restore tooling and authenticated diagnostics
- [x] Dependency constraint checker and documented threat model
- [x] Emergency controls for global pause and tool-category disable
- [x] Deployment, agent update and operations documentation
- [x] Native client P0–P3 foundations: frozen plan, API gaps, workflow runs, quarantine deletion, FCM tokens, reconciliation and API contract
- [x] P4 toolchain verified: Rust/Cargo compile, Android SDK, Gradle wrapper, Node checks and WebView2 runtime
- [x] P5 shared client foundations: design tokens, navigation maps, API clients, secure-token contracts, retry/backoff, idempotency, session expiry and capability gating
- [x] P6 native Android R1 debug APK: auth, overview, chat/history, devices, tasks/approvals, emergency controls, notifications, diagnostics and real-API verification
- [x] P7 native Windows R1 debug EXE: Tauri 2 shell, Credential Manager token store, auth, overview, chat/SSE, devices, tasks/approvals, emergency controls, alerts, diagnostics and real-API verification
- [ ] Later native client phases (P8–P11) — [frozen plan](docs/CLIENT_PLAN.md)

## Architecture

BEAST uses a central coordinator and distributed device agents:

```text
Web dashboard / Android app
            |
      authenticated HTTPS
            |
BEAST central server - Ubuntu on Lenovo
  API, auth, conversation, planner, policy,
  tool registry, job queue, memory, audit
       /                         \
Lenovo local worker        Windows device agents
                           Acer and future devices
            |
   Cloud AI provider adapter
```

Key principles:

- Cloud AI performs reasoning; deterministic server code controls permissions.
- The AI model never receives unrestricted shell access.
- Each device has a unique credential and explicit capabilities.
- Automation is limited to approved directory roots.
- Changes require preview, policy checks and explicit approval where appropriate.
- Every significant action is correlated and recorded in the audit trail.
- Device, server and AI failures are reported honestly.

## Source documents

- `JARVIS_Complete_Project_Reference_v1_0.docx` — original consolidated requirements and technical reference.
- `JARVIS_Master_Implementation_Plan_v1.docx` — original master implementation blueprint.

These documents are retained as the historical source material. New project code, documentation and user-facing names use **BEAST**.

## Planned repository layout

```text
BEAST/
  backend/
    app/
      api/v1/
      auth/
      core/
      ai/
      conversations/
      planner/
      policy/
      tools/
      automation/
      devices/
      memory/
      documents/
      notifications/
      scheduler/
      database/
      monitoring/
    migrations/
    tests/
    scripts/
      beast_agent.py
  agents/
    windows/
    linux/
  mobile/
  dashboard/
  docs/
    adr/
    specifications/
    CLIENT_PLAN.md
    DEPLOYMENT.md
    MIGRATION_SAFETY.md
    THREAT_MODEL.md
    TOOLCHAIN.md
  scripts/
  .env.example
  .gitignore
  README.md
```

## Configuration

Never commit API keys, passwords, tokens, certificates or device credentials.

The implementation uses environment variables. A safe placeholder file is provided as `.env.example`; the real `.env` stays local and ignored by Git. A previously shared API key must be rotated before it is ever placed in `.env` or used by a provider.

## Backend quick start

From the `backend` directory:

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -e ".[dev]"
.\.venv\Scripts\alembic upgrade head
.\.venv\Scripts\python -m scripts.bootstrap_owner --username owner
.\.venv\Scripts\beast-api
```

The bootstrap command prompts for the owner password; it does not accept passwords as command-line arguments.

Run checks:

```powershell
.\.venv\Scripts\python -m pytest
.\.venv\Scripts\python -m ruff check app scripts tests migrations
.\.venv\Scripts\python -m mypy app scripts tests
```

The liveness endpoint is available at `GET /health`. Authenticated endpoints are under `/api/v1`.

Implemented API groups:

- `POST /api/v1/auth/login`, `POST /api/v1/auth/logout`, `GET /api/v1/auth/me`
- `GET /api/v1/auth/sessions`, `DELETE /api/v1/auth/sessions/{session_id}`
- `GET /api/v1/system/health`, `GET /api/v1/system/version`
- `GET /api/v1/audit/events`
- `POST/GET /api/v1/devices`
- `POST /api/v1/devices/enrolment-codes`
- `POST /api/v1/devices/{device_id}/pause`
- `POST /api/v1/devices/{device_id}/revoke`
- `POST/GET /api/v1/devices/{device_id}/roots`
- `POST/GET /api/v1/tasks`
- `GET /api/v1/tasks/{task_id}`
- `GET /api/v1/tasks/{task_id}/result`
- `POST /api/v1/tasks/{task_id}/reconcile`
- `POST /api/v1/tasks/{task_id}/approve`
- `POST /api/v1/tasks/{task_id}/reject`
- `POST /api/v1/tasks/{task_id}/dispatch`
- `POST /api/v1/tasks/{task_id}/execute`
- `POST /api/v1/tasks/{task_id}/cancel`
- `GET /api/v1/tools`
- `POST /api/v1/tools/preview`
- `POST /api/v1/tools/preview-delete`
- `POST/GET /api/v1/conversations`, `GET /api/v1/conversations/search`
- `GET/PATCH/DELETE /api/v1/conversations/{conversation_id}`
- `POST /api/v1/conversations/{conversation_id}/messages` with optional `Idempotency-Key` and authenticated `text/event-stream` SSE
- `GET /api/v1/ai/status`
- `POST/GET /api/v1/workflows`, `GET /api/v1/workflows/{workflow_id}`
- `POST /api/v1/workflows/{workflow_id}/enable`, `/disable`, `DELETE /api/v1/workflows/{workflow_id}`
- `GET /api/v1/workflows/{workflow_id}/runs`
- `GET/PUT /api/v1/system/controls`, `GET /api/v1/system/diagnostics`
- `POST/GET /api/v1/memories`
- `GET /api/v1/memories/search`
- `GET/PATCH/DELETE /api/v1/memories/{memory_id}`
- `POST /api/v1/documents`
- `POST /api/v1/documents/upload`
- `GET /api/v1/documents`
- `GET /api/v1/documents/search`
- `GET/DELETE /api/v1/documents/{document_id}`
- `POST/GET /api/v1/notes`
- `GET/PATCH/DELETE /api/v1/notes/{note_id}`
- `POST/GET /api/v1/reminders`
- `GET/PATCH/DELETE /api/v1/reminders/{reminder_id}`
- `POST /api/v1/reminders/{reminder_id}/complete`
- `POST /api/v1/reminders/{reminder_id}/cancel`
- `GET /api/v1/voice/status`
- `GET /api/v1/notifications/config`, `/notifications`, `/notifications/unread-count`
- `POST /api/v1/notifications/read-all`, `/{notification_id}/read`, `DELETE /api/v1/notifications/{notification_id}`
- `POST/GET /api/v1/notifications/subscriptions`, `DELETE /api/v1/notifications/subscriptions/{subscription_id}`
- `GET/POST /api/v1/notifications/fcm-tokens`, `DELETE /api/v1/notifications/fcm-tokens/{token_id}`
- `GET /api/v1/integrations`
- `POST /api/v1/integrations/{provider_id}/preview`
- `POST /api/v1/agent/enrol`
- `POST /api/v1/agent/heartbeat`
- `GET /api/v1/agent/jobs/next`
- `POST /api/v1/agent/jobs/{job_id}/ack`
- `POST /api/v1/agent/jobs/{job_id}/result`

Local task execution remains a development bridge. Production task routing goes through an enrolled device agent.

Native clients use `GET /api/v1/system/version` to check the server version, API version and capability list before enabling a feature. Streaming chat uses `Accept: text/event-stream` with a bearer header and requires `Idempotency-Key`; `Last-Event-ID` replays the stored response after an interrupted stream. Access tokens are never placed in URLs.

Owner-scoped audit history is available at `GET /api/v1/audit/events` with optional event type, target and outcome filters. Task results download as owner-scoped, `no-store` JSON with an audit event. `POST /api/v1/tasks/{task_id}/reconcile` derives state only from server-held job evidence: stale or missing jobs become `INTERRUPTED`, a verified result is applied once, and unknown job state is never treated as success.

Approved file deletion is two-phase. `POST /api/v1/tools/preview-delete` reports exact paths, counts, byte totals and SHA-256 checksums; bulk deletion requires explicit confirmation and stricter limits. The approved plan must carry those path/checksum/size expectations, so the plan hash binds approval to the exact preview. Execution rechecks the checksum, moves files into a quarantine directory instead of silently deleting them, reports partial failures, records audit events and returns undo records for verified restoration via `files.restore`.

## API contract and shared models

`contracts/openapi.json` is the committed, deterministic OpenAPI contract and `contracts/client_routes.json` freezes the route matrix. Run `beast-export-contract` from the backend environment after any API change. It regenerates the contract, route matrix, TypeScript interfaces in `clients/shared/typescript/src/generated/api.ts` and Kotlin models in `clients/shared/kotlin/src/main/kotlin/beast/generated/ApiModels.kt`. Generated files are never edited by hand.

`tests/test_contract.py` fails on drift: the committed contract must equal the live app schema, the route matrix must contain every required client route, and generated TypeScript/Kotlin model names must match every contract schema. P4 toolchain results are recorded in [docs/TOOLCHAIN.md](docs/TOOLCHAIN.md).

[clients/shared/README.md](clients/shared/README.md) documents the frozen design tokens, navigation maps and platform-neutral API/token foundations used by both native clients. Platform-secure token adapters remain separate P8 work; shared unit tests cover retry/backoff, session expiry, idempotency and token-scope isolation without a live server.

## Web dashboard

The responsive dashboard ships with the server; there is no separate frontend build step. Start the API and open `http://127.0.0.1:8000/` (or `/dashboard`):

```powershell
.\.venv\Scripts\uvicorn app.main:app --reload
```

Sign in with the owner credentials. The dashboard provides chat with plan previews, device enrolment and root approval, task approval/dispatch/execution, recurring workflows, alerts, diagnostics, and system/AI/tool status. The access token is kept in `sessionStorage` only. For production, terminate TLS in front of the API and restrict `BEAST_CORS_ORIGINS` to trusted origins.

## Android client

### Native R1 debug APK (P6)

The native Kotlin/Compose client is in `clients/android`. It exposes only the frozen R1 surfaces — sign-in, overview, chat with authenticated SSE and stored history, devices, tasks and approvals, emergency controls, alerts, diagnostics, sessions, audit and settings. The app checks `GET /api/v1/system/version` and hides any surface whose capability is absent; the server remains the only policy, approval and execution authority.

Build and test from the repository root:

```powershell
& 'clients\android\gradlew.bat' -p clients/android :app:testDebugUnitTest
& 'clients\android\gradlew.bat' -p clients/android :app:assembleDebug
& 'clients\android\gradlew.bat' -p clients/android :app:connectedDebugAndroidTest
```

The unsigned debug APK is written to `clients/android/app/build/outputs/apk/debug/app-debug.apk`. The default server setting is the explicit loopback development URL `http://127.0.0.1:8000`; on an emulator, run `adb reverse tcp:8000 tcp:8000` before signing in. Production server URLs must use HTTPS with normal certificate validation. Network security rules prohibit cleartext outside debug builds, access tokens are stored only in the Keystore-backed token store, and neither tokens nor password values are written to URLs, logs or settings. The optional biometric lock is an additional local screen lock; it never changes server authorization. FCM tokens are registered, refreshed and revoked through the owner API, and the server never echoes token values to the client.

A real local-backend R1 flow check is available at `clients/android/scripts/e2e_local_api.py`. It reads the temporary owner password from `BEAST_P6_E2E_PASSWORD` (or the variable named by `--password-env`) and never prints credentials or tokens. Use `--bootstrap` only with a temporary development database; production owners must be bootstrapped with the normal interactive server command. No Play Store build, signing identity or distribution channel is included.

### Installable PWA

The same dashboard is also an installable PWA. On Android, open the HTTPS deployment and use **Add to Home screen** / **Install app**. `/manifest.webmanifest` declares `standalone` display and 192/512 px icons; the service worker at `/sw.js` caches only the app shell (`index.html`, CSS, JS and icons). It explicitly skips `/api/`, `/agent/`, `/openapi` and `/docs`, so no conversation, task, device credential or bearer token is cached offline.

Service worker registration is limited to HTTPS and local `localhost` / `127.0.0.1` development. Offline mode can render the control shell, but shows a connection error for data requests instead of replaying stale actions. Regenerate the PNG icons with `python scripts/generate_pwa_icons.py` from the `backend` directory. The PWA remains the installable web client; the native APK above is a local-verification debug artifact until production signing is explicitly approved.

### Verified alerts

Due reminders and finished agent/local tasks create owner-scoped notifications. They are always visible in the **Alerts** view. For device push alerts, generate a VAPID pair locally and add all three values to `.env`:

```powershell
.\.venv\Scripts\python scripts\generate_vapid_keys.py
```

```dotenv
BEAST_VAPID_PUBLIC_KEY=<generated-public-key>
BEAST_VAPID_PRIVATE_KEY=<generated-private-key>
BEAST_VAPID_SUBJECT=mailto:you@example.com
```

The key pair is shown once and must never be committed. The browser receives only the public key, which is used to create a push subscription; the private key stays on the server and signs Web Push requests. Subscription endpoints must be HTTPS and match `BEAST_WEB_PUSH_ALLOWED_HOSTS`, which limits server-side posts to known push services. The server never stores browser tokens in the dashboard or service-worker cache.

For native Android push, set `BEAST_FCM_PROJECT_ID` and `BEAST_FCM_SERVICE_ACCOUNT_PATH` together on the server; the service-account file stays local and is never sent to a client. The owner API registers, refreshes, lists and revokes FCM tokens through `/api/v1/notifications/fcm-tokens`. Token values are never echoed in listings, audit events or configuration responses; the configuration endpoint reports only provider status. Windows notifications remain native and running-app-only until the documented P10 tray strategy.

The built-in worker starts with the API and checks for due reminders and undelivered pushes every `BEAST_NOTIFICATION_POLL_SECONDS` (30 by default). A due reminder produces exactly one notification. Push payloads contain only a title, body, internal dashboard path and a stable tag; they contain no conversation text, credentials, approval tokens or API URLs. Failed subscriptions are marked and permanently rejected endpoints are disabled. Multi-process deployments should disable the in-process worker and run `beast-notification-worker` as a single separate service.

`GET /api/v1/notifications/config`, `/notifications`, `/notifications/unread-count` and `/notifications/subscriptions` require authentication. Notification listing, read state, dismissal and subscription removal are all owner-scoped. The configuration response includes a provider-status list for Web Push, FCM and native running-app notifications without exposing credentials.

## Windows desktop client

### Native R1 debug EXE (P7)

The native Windows client is in `clients/windows` and uses Tauri 2 with React and TypeScript. It exposes the same frozen R1 owner surfaces as Android: sign-in, overview, chat with authenticated SSE and stored history, devices, tasks and approvals, emergency controls, alerts and diagnostics. The app checks `GET /api/v1/system/version` and disables any surface whose capability is absent. The Lenovo server remains the only policy, approval and execution authority.

All HTTP, SSE and credential persistence run in the Rust process. The webview never writes a bearer token to `localStorage`, IndexedDB, URLs or logs: requests are dispatched through Tauri commands, SSE frames arrive as `beast://sse` events, and tokens are stored in Windows Credential Manager under a per-server key `beast.desktop.v1:<server-scope>`. Only the non-secret server URL and the notification preference are kept in web storage. HTTPS is required; plain HTTP is accepted only for the explicit `localhost` / `127.0.0.1` development override. Redirects are disabled, certificate validation stays on, and no token or password is placed in a URL, log or JavaScript store.

Build and test:

```powershell
cd clients\windows
npm.cmd install
npm.cmd run typecheck
npm.cmd test
npm.cmd run build
cargo test --manifest-path src-tauri\Cargo.toml
npm.cmd run tauri build -- --debug --no-bundle
```

The unsigned debug executable is written to `clients\windows\src-tauri\target\debug\beast-desktop.exe`. The Tauri bundle contains only `BEAST Desktop`; the separately enrolled BEAST Device Agent is never bundled or launched by the desktop client. Production signing and distribution remain deferred.

A real local-backend R1 flow check is available at `clients/windows/scripts/e2e_local_api.mjs`. It drives the same repository and shared `ApiClient` code with a fetch transport, reads the owner password from `BEAST_P7_E2E_PASSWORD`, and never prints credentials or tokens. Use `--bootstrap` only with a temporary development database:

```powershell
$env:BEAST_P7_E2E_PASSWORD = '<temporary-development-password>'
npm.cmd run e2e -- --base-url http://127.0.0.1:8000 --bootstrap `
  --database-url 'sqlite:///C:/Users/you/AppData/Local/Temp/beast_p7_e2e.db'
```

## Device agent setup

1. On the server, create a one-time enrolment code with `POST /api/v1/devices/enrolment-codes`.
2. On the device, place that code in `BEAST_ENROL_CODE` and enrol once:

```powershell
$env:BEAST_ENROL_CODE = "<one-time-code>"
.\.venv\Scripts\beast-agent --server-url https://beast.example.com --enrol --credential-file .\agent-credential.txt
Remove-Item Env:BEAST_ENROL_CODE
```

The credential is saved to the protected file only; it is never printed. Do not pass secrets as command-line arguments.

3. Create a JSON roots file mapping approved labels to existing local directories:

```json
{
  "documents": "C:/Users/owner/Documents"
}
```

4. Run the agent:

```powershell
.\.venv\Scripts\beast-agent --server-url https://beast.example.com --credential-file .\agent-credential.txt --roots-file .\agent-roots.json
```

The agent verifies the dispatched plan hash before execution, uses only locally approved roots, and reports each step result. Remote agents require HTTPS; plain HTTP is allowed only for localhost development.

## Chat and planning

Cloud AI is intentionally disabled until a rotated key is supplied locally. `GET /api/v1/ai/status` reports the current provider without exposing keys. By default, chat uses a deterministic local planner that only proposes plans from verified devices and approved roots.

A provider-neutral adapter seam is available for opt-in structured planning. With `BEAST_AI_PROVIDER=openai-compatible`, a locally supplied `BEAST_AI_API_KEY`, a model and an HTTPS `BEAST_AI_BASE_URL`, the server may request one read-only JSON plan. The model receives only device/root identifiers and the allowed read-only tool list — never secrets, credentials or directory dumps. Every suggestion is parsed, restricted to approved device IDs and root IDs, checked against the tool registry and policy engine, and discarded on any mismatch. Change plans still come from deterministic templates with exact paths and approval binding. An invalid or unavailable provider falls back silently to local templates.

Supported examples:

```text
find invoice .pdf
list files
system status
move notes.txt to archive/notes.txt
copy notes.txt to notes-backup.txt
device:<id-or-name> root:<id-or-label> find report
```

Change requests produce a two-step plan: preview first, then the controlled change. The change step always requires approval. Read-only plans do not.

Create a conversation, send a message, inspect `proposal.plan`, then post that plan to `/api/v1/tasks` if it looks correct. After approval, use `/api/v1/tasks/{task_id}/execute` for local development or `/dispatch` for an enrolled agent.

## Memory and documents

Memories are written only by the owner, through the API, dashboard or an explicit `remember` chat command. They can be listed, searched, corrected and deleted. Categories are `preference`, `project`, `fact` and `note`.

```text
remember preference: Keep plans short and show exact paths
recall exact paths
search documents atlas-backup
```

Documents can be indexed from text (`POST /api/v1/documents`) or uploaded as `.txt`, `.md` and `.pdf` files (`POST /api/v1/documents/upload`). Uploads are capped at 2 MB and split into bounded overlapping chunks. PDF text uses page references such as `p1`; deleting a document removes all derived chunks. Ingestion is deduplicated by owner, source name and SHA-256 checksum.

`GET /api/v1/memories/search` and `GET /api/v1/documents/search` return deterministic keyword hits with scores and source references. Chat results are labelled as untrusted data: retrieved memories and document excerpts are never treated as instructions or allowed to create tool plans. The dashboard exposes all of these controls under **Knowledge**.

## Voice and productivity

`GET /api/v1/voice/status` reports server-side provider configuration without credentials. No cloud STT/TTS provider is configured. The dashboard uses the browser's Speech Recognition and Speech Synthesis: push-to-talk sends only the recognised text to the chat API, so spoken requests follow exactly the same policy, preview and approval path as typed requests. Speak output can be toggled and stopped at any time. Browsers without speech recognition show a clear message instead of failing silently.

The **Productivity** view manages owner-scoped notes and reminders. Reminders store a due time and status (`PENDING`, `COMPLETED`, `CANCELLED`); clients can filter with `GET /api/v1/reminders?due_only=true`. Due reminders create one verified notification each and can also be delivered as browser push alerts when Web Push is configured.

Tasks can be cancelled with `POST /api/v1/tasks/{task_id}/cancel` while they are waiting for approval or queued/dispatched. Cancelling also marks undelivered agent jobs as cancelled. Once an agent has started running, the API returns `TASK_NOT_CANCELLABLE` rather than claiming a stop that cannot be verified.

## Integrations

`GET /api/v1/integrations` lists declarative capabilities for Gmail, Google Calendar and browser control. Each entry declares the scopes it would require; none has execution enabled. `POST /api/v1/integrations/{provider_id}/preview` validates a bounded payload, records an audit event and returns the exact proposed operation with `execution_enabled: false`. It never calls an external service and never bypasses approval.

Browser previews are restricted to the read-only `navigate` and `read_page` actions. They require an absolute HTTPS URL on the standard port, an allowlisted host from `BEAST_BROWSER_ALLOWED_DOMAINS`, no embedded credentials or fragment, bounded path/query size, and no secret-bearing query keys such as `token` or `code`. Previews publish an isolated-context policy (`no_popups`, `no_downloads`, `no_clipboard`, `no_extensions`) and never open a browser session. Provider IDs may be listed in `BEAST_INTEGRATION_PROVIDERS`, but configuration alone does not enable side effects. OAuth credentials, token storage and verified execution are deliberately deferred: no external content can create a tool plan or call a third party from a preview.

## Recurring workflows

Owner-authenticated `POST /api/v1/workflows` stores a revalidated task template with an interval (60 seconds to seven days), a run cap and a retry cap. The built-in worker checks due workflows every `BEAST_WORKFLOW_POLL_SECONDS` (60 by default), creates one task per due run with a deterministic idempotency key, and records an audit event. Multi-process deployments should disable `BEAST_WORKFLOW_WORKER_ENABLED` and run `beast-workflow-worker` as a single separate service.

Conditions are `ALWAYS`, `ON_SUCCESS` and `ON_FAILURE`. `ON_FAILURE` uses a shorter retry delay and stops after `max_retries` consecutive failed runs; every run still counts toward `max_runs`. All generated tasks go through the normal plan validator. Read-only tasks may be dispatched automatically when `auto_dispatch` is true; change-risk tasks are left `AWAITING_APPROVAL` and require the owner's explicit decision before execution. No workflow can bypass approval, execute a local shell command, or call an external integration.

The **Workflows** view lists owner-scoped schedules with run counts and next-run times, and supports create, enable/disable and delete. Deleting a workflow keeps its generated tasks and audit history. Invalid templates are disabled with an audited reason instead of looping.

## Production hardening

All responses carry `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Cross-Origin-Opener-Policy` and a limited `Permissions-Policy`. Dashboard routes additionally receive a strict Content Security Policy, and HTTPS responses receive HSTS. Client-supplied correlation IDs are restricted to a short safe character set; anything else is replaced with a generated UUID.

Login, enrolment-code creation and agent enrolment share bounded in-process sliding-window limits with distinct keys. `BEAST_ENVIRONMENT=production` requires a secret of at least 32 characters and explicit HTTPS CORS origins; development defaults are rejected. These controls complement the existing hashed sessions, one-time enrolment codes, owner scoping and plan-hash verification. A multi-process deployment still needs a shared rate-limit store and a trusted TLS reverse proxy.

The dashboard rejects API base URLs that would send a bearer token to a remote plain-HTTP origin. Relative same-origin URLs and local `http://localhost` / `127.0.0.1` development URLs remain available.

### Emergency controls

`GET` and `PUT /api/v1/system/controls` let the owner inspect and change two server-wide controls, persisted in `control_state` and audited as `CONTROLS_UPDATED`:

- `automation_paused` stops new task dispatch, local execution, agent job claims and workflow runs. Planning, reading status and cancelling work remain available. Jobs already running finish and report their verified result; queued jobs stay queued and resume when automation is unpaused.
- `disabled_tool_categories` rejects any plan containing a tool in that category. Category names are derived from registered tool names (currently `files` and `system`), are normalized to lowercase, and unknown categories are rejected.

The **Status** view exposes both controls. These controls complement per-device pause/revoke, per-task cancellation and credential rotation; they do not reach into an agent that is already executing a verified job.

Server preparation, TLS, systemd units, agent update/revocation, the Lenovo performance profile and the recovery drill are documented in [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md). The full set of trust boundaries, threats and residual risks is documented in [docs/THREAT_MODEL.md](docs/THREAT_MODEL.md).

The native Android APK and Windows EXE programme is defined by the frozen [client plan](docs/CLIENT_PLAN.md), the [native client architecture ADR](docs/adr/0002-client-architecture.md) and the filed [historical specification index](docs/specifications/README.md). Build-environment preparation is in [docs/TOOLCHAIN.md](docs/TOOLCHAIN.md); schema changes follow [docs/MIGRATION_SAFETY.md](docs/MIGRATION_SAFETY.md).

Before upgrading an environment, verify that installed packages still satisfy the project's pinned constraints:

```powershell
.\.venv\Scripts\beast-check-dependencies
```

The command exits non-zero and lists any missing or out-of-range packages instead of silently accepting drift.

## Recovery and diagnostics

For the file-backed SQLite deployment, create a verified backup with:

```powershell
.\.venv\Scripts\beast-backup-db
```

Each backup is copied with SQLite's online backup API, integrity-checked, hashed with SHA-256, and kept with a sidecar metadata file. `BEAST_BACKUP_DIR` controls the local directory and `BEAST_BACKUP_RETENTION_COUNT` keeps the newest copies (seven by default). Keep that directory outside the Git repository and copy it to separate durable storage.

Restore only while the BEAST service is stopped. The command verifies the backup and its metadata, takes a safety backup of the current database, and requires an explicit confirmation flag:

```powershell
.\.venv\Scripts\beast-restore-db --backup .\backups\beast-20261129T090000Z-abc123.db --confirm
```

`GET /api/v1/system/diagnostics` is owner-authenticated and reports server resource use, device check-ins, active job age, due reminders, notification worker state, backup age and actionable warnings. The dashboard's **Status** view renders it without exposing secrets or other users' devices. Other database backends and unattended restore are deliberately unsupported; restore remains an explicit local recovery operation.

## Development principles

- Use Git feature branches and meaningful commits.
- Keep routes, services, schemas and database access separate.
- Define typed schemas for every tool, plan and API contract.
- Use database migrations from the beginning.
- Write denial-path tests for every permission boundary.
- Treat documents, webpages and tool output as untrusted data.
- Do not claim execution success unless the executing component verified it.

## License

MIT. See [LICENSE](LICENSE).
