# BEAST deployment and operations guide

This guide covers the first-release topology: one Lenovo Ubuntu Server host running the central service and one Windows device agent on the Acer. The same steps apply to additional enrolled Linux or Windows devices once their OS-specific adapters exist.

## 1. Topology and trust

```text
Android PWA / browser --HTTPS--> TLS reverse proxy --127.0.0.1:8000--> BEAST API
                                                               |-- SQLite + backups
                                                               |-- notification/workflow workers
Acer Windows agent --HTTPS poll--> BEAST API (outbound only)
```

- The API binds `0.0.0.0:8000`; expose it only through a TLS reverse proxy on the Lenovo and block direct internet access to port 8000 with the host firewall.
- Agents poll outbound. No inbound port must be opened on the Acer. Remote agents must use HTTPS; plain HTTP works only for `localhost` development.
- All clients authenticate. Browser tokens stay in `sessionStorage`; device credentials stay in a protected file or `BEAST_AGENT_CREDENTIAL` on the device, never in CLI arguments.
- Original `.docx` files are historical inputs. Do not copy them into the runtime data directory or expose them over HTTP.

## 2. Lenovo server preparation

```bash
sudo apt update && sudo apt upgrade -y
sudo adduser --disabled-password beast
sudo mkdir -p /opt/beast /var/lib/beast/backups
sudo chown -R beast:beast /opt/beast /var/lib/beast
sudo ufw allow OpenSSH
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp
sudo ufw enable
```

Install Python 3.12 and create the environment as the `beast` user:

```bash
python3.12 -m venv /opt/beast/backend/.venv
/opt/beast/backend/.venv/bin/python -m pip install -e "/opt/beast/backend[dev]"
```

Terminate TLS with Caddy, nginx or another maintained reverse proxy using a certificate from a trusted CA. Forward `/` to `127.0.0.1:8000` and set `BEAST_CORS_ORIGINS` to the exact HTTPS origin(s) of the dashboard.

## 3. Production configuration

Create `/opt/beast/backend/.env` with mode `0600` and owner `beast`. Never commit it.

| Variable | Production value |
| --- | --- |
| `BEAST_ENVIRONMENT` | `production` (rejects development defaults) |
| `BEAST_SECRET_KEY` | Unique random secret of at least 32 characters |
| `BEAST_CORS_ORIGINS` | Comma-separated HTTPS origins, e.g. `https://beast.example.com` |
| `BEAST_DATABASE_URL` | `sqlite:////var/lib/beast/beast.db` |
| `BEAST_BACKUP_DIR` | `/var/lib/beast/backups` (outside Git, preferably mirrored off-host) |
| `BEAST_ACCESS_TOKEN_TTL_MINUTES` | Shortest practical value (default 60) |
| `BEAST_NOTIFICATION_WORKER_ENABLED` / `BEAST_WORKFLOW_WORKER_ENABLED` | `true` for one process; set one or both to `false` if running dedicated workers |
| `BEAST_NOTIFICATION_POLL_SECONDS` / `BEAST_WORKFLOW_POLL_SECONDS` | Raise on very constrained hosts (defaults 30 / 60) |
| `BEAST_TASK_STALE_MINUTES` | Age after which a running job is reconciled as interrupted (default 30) |
| `BEAST_VAPID_*` | Optional; all three values or none, private key local-only |
| `BEAST_FCM_PROJECT_ID` / `BEAST_FCM_SERVICE_ACCOUNT_PATH` | Optional native push pair; set both together, service-account file local-only |
| `BEAST_AI_API_KEY` | Leave unset while the previously exposed key is considered compromised |

Startup validation rejects a default short secret and any non-HTTPS CORS origin. Verify installed package constraints with `/opt/beast/backend/.venv/bin/beast-check-dependencies` after every upgrade.

Bootstrap the owner once; the password is prompted for, never passed as an argument:

```bash
cd /opt/beast/backend
.venv/bin/alembic upgrade head
.venv/bin/beast-bootstrap-owner --username owner
```

## 4. Systemd services

Run all workers in one process on the 4 GB Lenovo unless a measured bottleneck justifies splitting them.

```ini
# /etc/systemd/system/beast-api.service
[Unit]
Description=BEAST central API
After=network-online.target

[Service]
Type=simple
User=beast
WorkingDirectory=/opt/beast/backend
ExecStart=/opt/beast/backend/.venv/bin/beast-api
Restart=on-failure
RestartSec=5
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ReadWritePaths=/var/lib/beast /opt/beast/backend/data

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now beast-api
curl -fsS https://beast.example.com/health
```

For multi-process deployments, disable the corresponding in-process worker and run exactly one of each dedicated service:

```ini
# /etc/systemd/system/beast-workers.service
[Unit]
Description=BEAST dedicated workers
After=network-online.target

[Service]
Type=simple
User=beast
WorkingDirectory=/opt/beast/backend
ExecStart=/bin/sh -c 'while true; do /opt/beast/backend/.venv/bin/beast-notification-worker & /opt/beast/backend/.venv/bin/beast-workflow-worker & wait; done'
Restart=on-failure
NoNewPrivileges=true

[Install]
WantedBy=multi-user.target
```

## 5. Acer Windows agent

1. In the dashboard, enrol the device and approve only the minimum roots needed for the first release. The enrolment code is one-time and short-lived.
2. Store the code only for the enrol command and remove it from the environment afterwards:

   ```powershell
   $env:BEAST_ENROL_CODE = "<one-time-code>"
   .\.venv\Scripts\beast-agent --server-url https://beast.example.com --enrol --credential-file C:\ProgramData\BEAST\agent-credential.txt
   Remove-Item Env:BEAST_ENROL_CODE
   ```

3. Restrict the credential file to the agent account (`icacls` with a single authorized user), and create a roots file containing only existing directories. Run the agent with `--credential-file` and `--roots-file`.
4. Confirm the device appears online in the dashboard with its reported version and capabilities. Validate one read-only `system.metrics` task end to end before approving any file change.

The agent checks the plan hash, enforces its local roots and reports each step. It never receives arbitrary shell commands.

## 6. Agent update and revocation

- The agent reports `agent_version` on every heartbeat; the dashboard shows it with device status. Record the deployed version in your change log.
- Install updates from a pinned internal artifact or wheel with a verified checksum. Confirm the new version in the heartbeat before sending change-risk work, and roll back by reinstalling the previous pinned artifact if the heartbeat regresses.
- To revoke a device: use the dashboard's **Revoke** action, which invalidates credentials and cancels queued/in-flight jobs. Delete the local credential file. To re-enrol, create a new one-time code and repeat section 5.
- For a suspected compromise, first pause automation in **Status → Emergency controls**, then revoke the device and rotate any server-side secrets. Review audit events for the device before resuming.

## 7. Performance profile for the Lenovo

Baseline assumptions: 4 GB RAM, older dual-core CPU and an HDD. Measure before promising response times.

- Keep one API process with both lightweight workers. Avoid local LLM hosting and concurrent file scans.
- Keep notification and workflow poll intervals at or above their defaults; raise them if CPU stays high.
- Search is bounded by tool limits; prefer narrow approved roots over broad directory trees.
- Keep `BEAST_BACKUP_RETENTION_COUNT` modest (seven by default) and copy backups off-host on a schedule.
- Watch `GET /api/v1/system/diagnostics` for CPU/memory/disk, online devices, active job age, due reminders, worker state, backup age and warnings. Investigate any stale job or missing backup warning before adding features.
- Cloud inference is disabled until a rotated key is supplied locally. The deterministic local planner remains the fallback and does not need an outbound model call.

## 8. Backup and recovery drill

Perform this drill before the first real deployment and monthly afterwards:

```bash
/opt/beast/backend/.venv/bin/beast-backup-db
# copy the newest verified .db and .db.json off-host, then:
sudo systemctl stop beast-api
/opt/beast/backend/.venv/bin/beast-restore-db --backup /path/to/verified.db --confirm
sudo systemctl start beast-api
curl -fsS https://beast.example.com/health
```

Restore refuses to run without `--confirm`, verifies the SHA-256 sidecar and takes a safety backup first. Treat the copied backup set as sensitive data.

## 9. Known limitations

- Cloud planning requires a rotated provider key configured locally; every suggestion is still revalidated by server policy.
- The Android client is an installable PWA, not a native Play Store application.
- OAuth token storage and external integration execution are not implemented; integrations are declarative previews only.
- Browser previews publish a strict isolated-context policy but open no browser context; GUI/computer-use automation is not implemented.
- Local task execution is a development bridge. Production work must be dispatched to an enrolled agent.
- Global pause stops new work; it cannot terminate an agent that is already executing a verified job. Use revocation plus a new enrolment code to remove that agent.
