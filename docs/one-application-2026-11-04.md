# One application: http://localhost:3000 (2026-11-04)

## Start / stop

```powershell
powershell -ExecutionPolicy Bypass -File scripts\start-edutoon.ps1   # Docker, migrations, API :8000, 2 workers, web :3000
powershell -ExecutionPolicy Bypass -File scripts\stop-edutoon.ps1    # stops only what the start script started
```

Open **http://localhost:3000**. No sign-in. Logs: `.run\*.log`. The script is idempotent: a part that already answers is
left alone. QA launchers (`apps/api/scripts/dev_qa_*.py`, `pnpm ... dev:qa*`) are test tools, not part of normal use.

| Part | Address | Configuration |
| --- | --- | --- |
| Web | :3000 | `apps/web/.env.local` -> `NEXT_PUBLIC_API_BASE_URL=http://localhost:8000` |
| API | :8000 | `apps/api/.env`, `AUTH_MODE=anonymous` (default), `ENVIRONMENT=development` |
| Database | Postgres :5433, **`edutoon`** | `DATABASE_URL` / `DATABASE_DIRECT_URL` (never `edutoon_qa`) |
| Redis / MinIO | :6379 / :9000 | `docker-compose.yml`; buckets `edutoon-uploads`, `edutoon-outputs`, `edutoon-segments`, `edutoon-assets` |
| Workers | 2 x `python -m edutoon.worker` | claim jobs with `FOR UPDATE SKIP LOCKED`; a second one means a long job does not hold up a short one |
| AI | Ollama :11434 (`AI_BACKEND=local`) | `qwen2.5:7b-instruct` etc. |

## Why the old projects were invisible, and how ownership works now

With sign-in switched off every browser is a new, empty guest, so projects made by signed-in accounts were (correctly)
unreachable. They were never lost: 16 belong to `<owner email>`, 36 to the UI QA stand-in (`ui-qa@example.test`).

`LOCAL_WORKSPACE_OWNER_EMAIL` (in `apps/api/.env`, default empty = off) names an **existing, active, signed-in account**.
A guest session works as that account's projects only when **all** of these hold (`domain.anonymous_session.local_workspace_applies`):
`ENVIRONMENT=development`, the caller is `127.0.0.1`/`::1`, and the request carries no proxy-forwarding header. It keeps the
account's id (so projects, files and audit history are its own) but with the `anonymous` role: **no administration, no
training screens**. A wrong or missing account changes nothing. Anyone not on this machine is an isolated guest as before.
The same identity is used by every browser on this machine and survives clearing site data; no schema change.

Two projects made by guests on this machine on 2026-11-04 were re-homed to that account (`projects.owner_id` only, backup
`edutoon-20261104-before-rehome.dump`), because a guest identity is replaced and the 30-day guest purge would have deleted them.

**Sign-in is recoverable:** `AUTH_MODE=clerk` (API) + `NEXT_PUBLIC_AUTH_MODE=clerk` (web, rebuild) restores Clerk sign-in; every
guest session then stops working and the workspace setting has no effect. Remove `LOCAL_WORKSPACE_OWNER_EMAIL` for a deployment.

## Backups (C:\Users\durge\edutoon-backups)

`edutoon-20261104-pre-restore.dump`, `edutoon_qa-20261104-pre-restore.dump`, `edutoon-20261104-before-rehome.dump`,
`api.env.2026-11-04-before-workspace.bak`.
