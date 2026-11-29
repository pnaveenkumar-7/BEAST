# BEAST

## Personal AI Assistant and Multi-Device Automation Platform

BEAST is a hybrid personal assistant that accepts natural-language text and voice requests, creates validated plans, invokes approved tools, executes permitted actions on enrolled devices, stores selected context, and reports verified outcomes through web and mobile interfaces.

The project is currently in the design and foundation phase. The included Word documents are the source requirements and implementation blueprint.

## Current status

- [x] Project requirements and architecture documents collected
- [x] Git repository initialized
- [x] Core backend foundation: auth, database, migrations, health and policy primitives
- [x] Safe local automation: approved roots, search, preview, controlled changes and undo
- [x] Task lifecycle with plan validation, approval binding and audit events
- [ ] Windows device agent
- [ ] AI planning and conversation
- [ ] Memory and document retrieval
- [ ] Web dashboard
- [ ] Android application
- [ ] Voice system
- [ ] Integrations
- [ ] Production hardening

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
  agents/
    windows/
    linux/
  mobile/
  dashboard/
  docs/
    requirements/
    architecture/
    api/
    security/
    operations/
  scripts/
  .env.example
  .gitignore
  README.md
```

## Configuration

Never commit API keys, passwords, tokens, certificates or device credentials.

The implementation will use environment variables. A safe placeholder file will be provided as `.env.example`; the real `.env` stays local and ignored by Git.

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
- `GET /api/v1/system/health`
- `POST/GET /api/v1/devices`
- `POST/GET /api/v1/devices/{device_id}/roots`
- `POST/GET /api/v1/tasks`
- `GET /api/v1/tasks/{task_id}`
- `POST /api/v1/tasks/{task_id}/approve`
- `POST /api/v1/tasks/{task_id}/reject`
- `POST /api/v1/tasks/{task_id}/execute`
- `GET /api/v1/tools`

Local task execution is the development bridge until the Windows device agent is implemented. Production task routing must go through an enrolled device agent.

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
