# Migration and backup safety protocol

This protocol applies before any schema migration on the real Lenovo server: migration `0008` adds chat idempotency in P1 and migration `0009` adds workflow runs in P2. A database downgrade is a development convenience, not a complete recovery mechanism: a destructive migration may remove data that a downgrade cannot restore.

## Required sequence

1. **Create a verified backup on the running system.**

   ```powershell
   .venv\Scripts\beast-backup-db
   ```

   Confirm that the `.db` file and its `.db.json` SHA-256 sidecar were both produced. Treat the pair as sensitive data.

2. **Copy the backup off-host** into controlled storage before proceeding.

3. **Test the migration on a copy**, never directly on the live database first:

   ```powershell
   $env:BEAST_DATABASE_URL = "sqlite:///./data/migration_test.db"
   .venv\Scripts\python -m alembic current
   .venv\Scripts\python -m alembic upgrade head
   .venv\Scripts\python -m alembic current
   ```

4. **Verify existing data remains intact** after the copy migration. Compare row counts and representative owner-scoped records for users, devices, tasks, notes, reminders, documents, notifications and workflows against the pre-migration copy. Confirm that created_at/updated_at values and foreign-key relationships remain valid.

5. **Test rollback where safe.** For non-destructive migrations:

   ```powershell
   .venv\Scripts\python -m alembic downgrade -1
   .venv\Scripts\python -m alembic upgrade head
   ```

   If a migration deletes, rewrites or merges data, do not rely on downgrade alone. Re-copy the original backup and repeat from step 3.

6. **Test restoration from the verified backup** with the service stopped:

   ```powershell
   sudo systemctl stop beast-api
   .venv\Scripts\beast-restore-db --backup /path/to/verified.db --confirm
   sudo systemctl start beast-api
   ```

   Confirm `/health`, owner login and a representative read-only task after restart.

7. **Apply to the real server** only after steps 1–6 pass. Record the migration revision, backup identifier, checksum and verification result in the change log.

## Rules

- `beast-restore-db` always takes a safety backup and never runs without `--confirm`.
- Never edit a backup sidecar or reuse a backup whose checksum does not match.
- Never treat a successful downgrade as proof that data was preserved.
- Keep at least one verified pre-migration backup available until the next successful backup cycle after the change.

## P2 copy verification

On 2026-11-29, revision `0009` was replayed on a local SQLite copy: `0008 -> 0009 -> 0008 -> 0009`. `alembic check` reported no model drift at head; `PRAGMA integrity_check` and `PRAGMA foreign_key_check` passed; all pre-existing table row counts were unchanged. The new tables were `workflow_runs` and `fcm_tokens`. This development check does not replace the verified backup, off-host copy and restore drill required on the Lenovo server.
