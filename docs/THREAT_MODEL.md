# BEAST threat model

## Scope

This model covers the BEAST central server, owner web/PWA client, and enrolled Windows device agents. Original Word documents are historical inputs, not runtime configuration.

## Assets

- Owner conversations, memories, documents and task results.
- Hashed owner sessions, one-time enrolment codes, per-device credentials and VAPID private key.
- Approval decisions, plan hashes, audit events and execution logs.
- Approved directory roots and the files reachable through them.

## Trust boundaries

| Zone | Trust assumption | Controls |
| --- | --- | --- |
| Browser/PWA | Untrusted client; may be on a lost device | Hashed bearer sessions in `sessionStorage`, HTTPS-only remote API base, CSP, no API/token caching |
| BEAST API | Trusted coordinator but must not trust input | Schema validation, owner scoping, rate limits, plan hash binding, policy revalidation |
| Cloud AI provider | Untrusted reasoning service | Disabled by default, opt-in adapter, restricted identifiers only, local revalidation of every suggestion |
| Documents/web/integrations | Untrusted content | Treated as data, never as instructions; preview-only integrations; strict browser URL/action policy |
| Device agent | Separate trust zone with least privilege | One-time enrolment, hashed credential, HTTPS polling, approved roots, plan-hash verification |
| Push service | External delivery channel | HTTPS allowlisted endpoints, private VAPID key server-only, minimal payloads |

## Primary threats and mitigations

- **Stolen API key or VAPID key:** the previously exposed provider key is considered compromised and cloud AI stays disabled until rotated locally. VAPID keys are generated locally, shown once and never committed.
- **Cross-owner access:** all conversations, memories, documents, tasks, devices, notifications and workflows are owner-scoped; denial paths are tested.
- **Cross-device job theft:** agent credentials are per-device; a second enrolled agent cannot claim, acknowledge or report another device's job. Tests cover all three denial paths.
- **Plan substitution:** plans are hashed at creation and revalidated before dispatch or execution; agents verify the dispatched hash.
- **Unsafe automation:** read-only tools may run; change-risk plans require explicit approval. Isolated local execution is a development bridge, not a production authority.
- **Prompt/tool injection:** retrieved documents and integration output cannot create plans or bypass approval.
- **Credential leakage in clients:** agent credentials are shown once, hashed server-side, and read from a protected file or environment variable; never CLI arguments. Push subscriptions never echo endpoints or secrets to the dashboard.
- **Replay/duplicate work:** task idempotency keys, workflow run keys and exactly-once reminder dispatch prevent duplicate side effects from repeated cycles.
- **Malicious browser action:** previews allow only `navigate`/`read_page` on HTTPS allowlisted hosts, reject credentials, fragments, private IPs, oversized queries and secret-bearing parameters, and open no browser context.
- **Availability failures:** bounded pollers, one bad workflow disabled with an audit event, worker cycles that survive exceptions, and diagnostics warnings for stale jobs, missing backups and low disk.
- **Need for a fast stop:** owner-controlled global automation pause and tool-category disable are persisted, audited and enforced at plan creation, dispatch, local execution, agent job claims and workflow cycles. Already-running agent jobs are not remotely killed; they finish and report their result.

## Residual risks

- In-process rate limits and workers are per-process; multi-process deployments need a shared rate-limit store and a single separate worker process.
- OAuth token storage and external integration execution are deliberately not implemented.
- Real browser automation is not implemented; previews publish policy metadata only.
- Local task execution bypasses device isolation and must not be exposed in production.
- Recovery is intentionally manual and requires stopping the service and confirming an explicit restore flag.
