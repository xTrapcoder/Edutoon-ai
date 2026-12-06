# Installing EduToon AI on an office computer

One computer runs the whole application for the person sitting at it: web app, API, job worker,
database, file storage, the AI model and the narration voices. Nothing is sent to a paid service.

For one shared server used by many employees, read [deployment.md](deployment.md) first.

**How far this guide is verified:** on 6 December the versions, file names, scripts and setting names
below were compared with the repository. The installation has **not** been rehearsed on a clean
computer or on another office laptop.

## 1. What the computer needs

Only one computer has been measured: Intel i7-12700H (14 cores, 20 threads), 16 GB RAM, NVIDIA
RTX 3050 Ti Laptop GPU (4 GB), Windows 11. Treat other figures as advice, not as tested limits.

|           | Minimum (not verified below the tested machine)             | Advised              |
| --------- | ----------------------------------------------------------- | -------------------- |
| Windows   | 10 or 11, 64-bit                                            | 11                   |
| Processor | 8 threads                                                   | 12 cores or more     |
| Memory    | 16 GB                                                       | 32 GB                |
| Free disk | 25 GB to install and run                                    | 60 GB or more        |
| GPU       | none (the AI model then runs on the processor, much slower) | NVIDIA, 8 GB or more |
| Network   | needed once, to download programs and models (about 12 GB)  |                      |

Memory is the tight resource. While a script is being written the local model and Windows swap
space can together take more than 20 GB; on the 16 GB test machine free disk fell by 8 GB during a
run for that reason alone. Close other large programs before generating a video.

## 2. Programs to install

Docker Desktop (and the Windows Subsystem for Linux it needs) require **administrator rights**:
ask IT. The others can usually be installed per user.

| Program                          | Version tested          | Install command (PowerShell)          |
| -------------------------------- | ----------------------- | ------------------------------------- |
| Git                              | 2.49                    | `winget install Git.Git`              |
| Node.js                          | 22.23 (22 or newer)     | `winget install OpenJS.NodeJS.LTS`    |
| pnpm                             | 11.24.0                 | `npm install -g pnpm@11.24.0`         |
| uv (installs Python 3.12 itself) | 0.12                    | `winget install astral-sh.uv`         |
| FFmpeg with libx264              | 9.0.2 (Gyan full build) | `winget install Gyan.FFmpeg`          |
| Docker Desktop                   | engine 29.9             | `winget install Docker.DockerDesktop` |
| Ollama                           |                         | `winget install Ollama.Ollama`        |

Close and reopen PowerShell afterwards so the new programs are found.

Docker runs the three data services from `docker-compose.yml`: PostgreSQL 16 with pgvector
(`pgvector/pgvector:pg16`, port 5433), Redis 7 (`redis:7-alpine`, port 6379) and MinIO file storage
(ports 9000 and 9001). None of them needs a separate installation.

**Licences to settle before installing on company computers:** Docker Desktop is free only for
companies with fewer than 250 employees **and** under US $10 million annual revenue; larger
companies need paid Docker subscriptions. The narration voices, Piper and this FFmpeg build have
their own licence questions: see [admin-and-security.md](admin-and-security.md).

## 3. Get the source code

From the **company's private** repository (never a public one):

```powershell
git clone <company-private-repository-address> C:\EduToon
cd C:\EduToon
```

All later commands start in this folder.

## 4. Settings

### 4.1 Passwords for the database and file storage (before the first start)

Create a file named `.env` in the project folder with two passwords of your own (letters and
digits, 12 characters or more):

```text
EDUTOON_POSTGRES_PASSWORD=choose-one
EDUTOON_MINIO_PASSWORD=choose-another
```

Postgres keeps the password it was first created with. Changing this file later does not change it.

### 4.2 API settings

```powershell
Copy-Item .env.example apps\api\.env
notepad apps\api\.env
```

Set these lines (the other lines keep their defaults):

| Setting                               | Value                                                                |
| ------------------------------------- | -------------------------------------------------------------------- |
| `DATABASE_URL`, `DATABASE_DIRECT_URL` | replace the password in the address with `EDUTOON_POSTGRES_PASSWORD` |
| `STORAGE_SECRET_ACCESS_KEY`           | the `EDUTOON_MINIO_PASSWORD` value                                   |
| `AI_BACKEND`                          | `local`                                                              |
| `LLM_MODEL`                           | `qwen2.5:7b-instruct`                                                |
| `SCRIPT_LLM_MODEL`                    | `qwen2.5:7b-instruct`                                                |
| `EMBEDDING_MODEL`                     | `bge-m3`                                                             |
| `MAX_CLAIMS_PER_TOPIC`                | `8`                                                                  |
| `LOCAL_WORKSPACE_OWNER_EMAIL`         | leave empty                                                          |

The two cloud API keys must keep their placeholder text; a local installation never uses them.

### 4.3 Web settings

```powershell
Copy-Item apps\web\.env.local.example apps\web\.env.local
```

Nothing needs changing for use without sign-in on one computer. For company sign-in see
[admin-and-security.md](admin-and-security.md).

### 4.4 Which database a new installation uses (checked 6 December 2026)

**A new installation starts empty, in the database named `edutoon`.** No test project, user or
file from the development laptop is in it.

| Database (names only, no passwords) | What it is | Reaches a new installation? |
| --- | --- | --- |
| `edutoon` | The application's one configured database: `POSTGRES_DB` in `docker-compose.yml`, the `DATABASE_URL` and `DATABASE_DIRECT_URL` lines of `.env.example`, the default of every script (`backup-edutoon.ps1 -Database`). A new Docker volume creates it empty (`infra/docker/postgres/init.sql` only adds two extensions) and `alembic upgrade head` (0025) creates the tables. No migration inserts data. | **Yes, empty.** This is the company's starting database. |
| `edutoon_handover` | **A test database, not the company database.** It holds the pasted-text acceptance runs and the candidate video of 5 and 6 December (3 pasted-text projects and one PDF check). Nothing in the repository (compose file, `.env.example`, settings, scripts, migrations) names it or creates it; it exists only inside this laptop's Docker volume. | No |
| `edutoon_qa`, `edutoon_audit_render` | Test databases of the UI-QA launchers and of an audit; `edutoon_qa` is created by `apps/api/scripts/_qa_database.py` and has "no switch back" to the normal database. | No |
| three `edutoon_migration_test_*` | Leftovers of migration tests; empty. | No |

The vaccines, bridges and keyword test projects are **not** in `edutoon_handover`. They are in this
laptop's `edutoon` (October to November 2026: "How vaccines work", "Bridges", keyword and
"topic only" projects, 50 projects in all) and in `edutoon_qa` (keyword-limit checks). They reach
another computer only if someone copies this laptop's Docker volume, restores a backup of its
`edutoon` database, or copies its `apps\api\.env` (a development file that names a personal
address; use `.env.example`, as step 4.2 says). **Do none of those for a company installation**
unless the company has decided to inherit this laptop's data and reviewed it first: this laptop's
`edutoon` holds test projects, 18 anonymous visitor sessions and four named accounts.

Backups made with `scripts\backup-edutoon.ps1` default to `-Database edutoon`. A backup of
`edutoon_handover` is evidence of the handover runs and is not a starting point for the company.

**Not verified:** a clean installation was not carried out (see the start of this guide), so
"starts empty" rests on the configuration, the migrations, the startup scripts and the empty
migration-test databases, not on a rehearsal. **Not decided:** whether the company wants to start
empty (the default and the recommendation) or to bring any of this laptop's projects across.

## 5. Install

Start Docker Desktop, then:

```powershell
pnpm install
```

```powershell
docker compose up -d --wait postgres redis minio
```

```powershell
docker compose up minio-init
```

```powershell
cd apps\api; uv sync; uv run alembic upgrade head; cd ..\..
```

Narration voices (British and Indian English, about 60 MB each):

```powershell
cd apps\api; uv run python scripts/download_piper_voices.py; cd ..\..
```

AI models (about 6 GB):

```powershell
ollama pull qwen2.5:7b-instruct
```

```powershell
ollama pull bge-m3
```

## 6. Check the computer

```powershell
powershell -ExecutionPolicy Bypass -File scripts\check-laptop.ps1
```

Every `FAIL` line says what to do. The check installs and changes nothing.

## 7. Start and verify

```powershell
powershell -ExecutionPolicy Bypass -File scripts\start-edutoon.ps1
```

1. Open <http://localhost:8000/health>: `status`, `database`, `redis`, `storage` and `worker` must all say `ok`.
2. Open <http://localhost:3000>.
3. Make a test video: [user-guide.md](user-guide.md), "Your first video", with a short pasted text.

To stop what the start script started:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\stop-edutoon.ps1
```

The data services keep running until `docker compose stop` (never with `down -v`). For backups,
updates and problems, see [operations.md](operations.md).
