# Running, backing up and updating EduToon AI

All commands run in PowerShell from the project folder.

## Human review is required before any teaching or training use

**Every generated script and video is a review-required draft. It is not verified educational
content.** Before a generated video is used for teaching or employee training, a human reviewer must
compare the generated script against the original source. The automatic grounding checks do not
guarantee factual accuracy: they can drop real information from your source and keep statements the
source does not support.

No video may be used for teaching or employee training until a named reviewer, who knows the
subject, has completed both stages below. **This is a company procedure; the software does not
enforce the comparison.** Approving a script is one confirmation click, and publishing a training
module checks that the script is approved, not that anyone compared it with the source.

**Stage 1: compare source and script in Script Studio, before selecting _Approve script_.**

1. Open the original document or pasted text beside Script Studio. Script Studio shows each section
   with the claims attached to it, not the source passages; the **Claims** page shows the passages.
2. Read every section against the source and check:
   - facts, names and cause-and-effect statements;
   - dates and figures;
   - conditions and exceptions ("only if", "subject to company policy");
   - qualifications ("best", "may", "some", "usually");
   - negations and opposite statements ("not", "never", "without", "raises" against "lowers");
   - associations: that each place, date, person, cause and example belongs to the subject the
     source gives it to (one run placed Manchester's factory towns "in India");
   - unsupported claims: anything the source does not say, including added reasons and examples.
3. Then read the source for what is **missing**. A fact that was never extracted, or was dropped,
   appears in no claim list. The topic-coverage report names omitted topics, not every lost fact.
4. If anything is wrong or missing that matters, **do not approve**. The wording cannot be edited:
   select _Write a new version_ and review the new one from the beginning. Script Studio offers that
   button before approval, not on an approved script, so finish the comparison first. If a fault is
   found after approval, do not use the video; start a new project.

**Stage 2: review the finished video, before it is shared or published.**

5. Watch and listen to the whole video, start to end. Check the slide text against the source,
   including the closing slide: a plain-text fallback slide shows at most three lines and cuts any
   line longer than 80 characters.
6. Record outside the application: reviewer, date, project, video file and decision.

A **Keywords Only** lesson has no source document: it is the model's general knowledge. A subject
expert must check every statement against a trusted independent reference, or it must not be used.

**Future improvement, not built:** Script Studio should enforce this review and record the
reviewer's identity and the date and time. Until then the record is kept by hand.

## Start and stop

```powershell
powershell -ExecutionPolicy Bypass -File scripts\start-edutoon.ps1
```

Starts Docker services, applies database migrations, then the API (port 8000), two job workers and
the web app (port 3000), each only if it is not already running. Logs are in `.run\`.

```powershell
powershell -ExecutionPolicy Bypass -File scripts\stop-edutoon.ps1
```

Stops what the start script started. Docker's services keep running; stop them with
`docker compose stop` (never `docker compose down -v`: **`-v` deletes the database and all files**).

Before stopping or restarting the computer, check that no video is being generated: a stopped job is
not resumed on its own (see "A job stays running").

## Health

- <http://localhost:8000/health> - all fields `ok`, `worker` included.
- `powershell -ExecutionPolicy Bypass -File scripts\check-laptop.ps1`

## Daily use

| Task                                                    | Where it is described                                                                                    |
| ------------------------------------------------------- | -------------------------------------------------------------------------------------------------------- |
| Sign-in for administrators and employees, inviting, roles | [admin-and-security.md](admin-and-security.md) (without sign-in, the dashboard opens straight away)      |
| Creating a project, uploading a PDF, entering keywords  | [user-guide.md](user-guide.md#your-first-video)                                                          |
| Script review and approval                              | [above](#human-review-is-required-before-any-teaching-or-training-use)                                   |
| Generating, playing and downloading a video             | [user-guide.md](user-guide.md#your-first-video)                                                          |
| Errors                                                  | [Common problems](#common-problems); [user-guide.md](user-guide.md#when-something-goes-wrong) for staff |

## Two things to know about two workers

Two workers mean a long job does not hold up a short one. Both use the same AI model, so two AI jobs
at once are each slower, and on a 16 GB computer they compete for memory. Advise staff to run one
generation at a time per computer.

## Backup

| What                                | Where it lives                                 | Covered by the backup script                                                                                               |
| ----------------------------------- | ---------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------- |
| Database (users, projects, scripts) | Docker volume `edutoon_postgres-data`          | yes                                                                                                                        |
| Uploaded PDFs, narration, videos    | Docker volume `edutoon_minio-data`             | yes                                                                                                                        |
| Voices                              | `apps\api\var\piper-voices`                    | yes                                                                                                                        |
| Source history                      | the Git repository                             | yes: all branches, and uncommitted work in `uncommitted\`                                                                  |
| Settings and passwords              | `.env`, `apps\api\.env`, `apps\web\.env.local` | the two app files with `-IncludeSecrets`, encrypted; keep the root `.env` and the passphrase in the company password store |
| AI models and container images      | Ollama, Docker                                 | names and versions only (`model-and-image-references.txt`) - download again                                                |

Stored files are those the chosen database refers to (`-Database`, default `edutoon`), each checked
after copying; `-AllFiles` copies whole buckets instead, unchecked. With Docker running and no video
being generated:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\backup-edutoon.ps1 -Destination E:\EduToonBackups -IncludeSecrets
```

You are asked for a passphrase for the settings file; without it that file cannot be opened.
Use storage the company has approved, never a personal cloud folder, and not the disk the
application runs on. Check free space first. `SHA256SUMS.txt` lists every file's checksum. To check
a copy again later:

```powershell
uv run --directory apps\api python scripts/backup_files.py --dest "E:\EduToonBackups\<folder>\files" --verify-only
```

## Restore (onto a new computer)

Install as in [install.md](install.md) up to and including `docker compose up minio-init`, with the
same passwords as the old computer. Then, with `B` set to the backup folder:

```powershell
$B = "E:\EduToonBackups\edutoon-backup-YYYYMMDD-HHMMSS"
```

Database, into the **empty** database of the new computer (do not run this over a database in use):

```powershell
docker compose cp "$B\edutoon.dump" postgres:/tmp/restore.dump
```

```powershell
docker compose exec -T postgres pg_restore -U edutoon -d edutoon --no-owner --exit-on-error /tmp/restore.dump
```

Stored files (copies what is missing; deletes nothing):

```powershell
docker compose run --rm --no-deps -v "${B}\files:/backup:ro" --entrypoint /bin/sh minio-init -c 'mc alias set local http://minio:9000 $MINIO_ROOT_USER $MINIO_ROOT_PASSWORD && for b in edutoon-uploads edutoon-assets edutoon-segments edutoon-outputs; do mc mirror /backup/$b local/$b; done'
```

Voices:

```powershell
Copy-Item "$B\piper-voices" apps\api\var\piper-voices -Recurse
```

Settings (asks for the passphrase; writes `apps\api\.env` and `apps\web\.env.local`, replacing any
there). Run it in the project folder:

```powershell
cmd /c "`"C:\Program Files\Git\usr\bin\openssl.exe`" enc -d -aes-256-cbc -pbkdf2 -iter 600000 -in `"$B\settings.tar.gz.enc`" | tar -xzf -"
```

Then apply any newer migrations and start: `scripts\start-edutoon.ps1`.

## Updating the application

1. Make sure no video is being generated, then run a backup.
2. `scripts\stop-edutoon.ps1`
3. `git pull`
4. `pnpm install`, then in `apps\api`: `uv sync` and `uv run alembic upgrade head`
5. `scripts\start-edutoon.ps1`, then check health and make a short test video.

A worker started before an update keeps running the old code until it is restarted.

## Logs, monitoring and upkeep

| Task                | What to do                                                                                                                                                                                              |
| ------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Collect logs        | Copy the `.run\` folder (API, web and worker logs, written by the start script) and `docker compose logs --since 24h > docker.log`. Logs can contain project titles: keep them in company storage. The next start overwrites them |
| Watch storage       | `Get-PSDrive C` for free space and `docker system df` for Docker's use (read only; never use `docker system prune` or `docker volume prune`). Keep at least 25 GB free before generating            |
| Backups             | At least weekly and before every update, to company storage; try a restore from time to time                                                                                                            |
| Dependency updates  | Install only what the lock files name (`pnpm install`, `uv sync`). Upgrading them is a developer's change: run all tests, and bump `RENDERER_VERSION` when Pillow or FreeType change                    |
| Access management   | **Users** page: invite, change role, suspend. Suspend people the day they leave. Keep few administrators                                                                                                |
| Security review     | Before first shared use and after any change to hosting: the checklist in [admin-and-security.md](admin-and-security.md#before-any-shared-or-server-installation)                                         |

## Routine clean-up (installations without sign-in)

In `apps\api`: `uv run python scripts/purge_anonymous_users.py --dry-run` counts visitors unseen for
30 days; without `--dry-run` it removes them **with their projects and files**.

## Common problems

| Problem                                             | Cause and remedy                                                                                                                                                                                                                                                    |
| --------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `docker` errors, database unreachable               | Open Docker Desktop and wait until it says it is running                                                                                                                                                                                                            |
| API does not start (port 8000 does not answer)      | Read `.run\api.log.err`. Usual causes: Docker not running, wrong database password in `apps\api\.env`, a migration not applied, or `AUTH_MODE=anonymous` with `ENVIRONMENT` other than development or test (refused on purpose)                                      |
| `/health` shows `database` not `ok`                 | `docker compose up -d --wait postgres`; check that both database addresses in `apps\api\.env` use the password Postgres was first created with                                                                                                                        |
| `/health` shows `redis` not `ok`                    | `docker compose up -d --wait redis`                                                                                                                                                                                                                                 |
| `/health` shows `storage` not `ok`                  | `docker compose up -d --wait minio`, then `docker compose up minio-init`; check `STORAGE_SECRET_ACCESS_KEY` against `EDUTOON_MINIO_PASSWORD`                                                                                                                         |
| A video generation step failed                      | Read the message on the project page, then `.run\worker1.log` and `.run\worker2.log`; fix the cause and select _Try again_. Finished narration and scenes are kept                                                                                                     |
| Rendering fails                                     | Run `scripts\check-laptop.ps1` (FFmpeg and ffprobe must be found, with libx264); check free disk; read the worker log                                                                                                                                              |
| Render refused: not enough free disk space          | Free space on the drive, then try again. The message gives the amount needed. Do not delete Docker volumes or project data to make room                                                                                                                              |
| Video has no sound                                  | Check the player and output device first. If the file itself is silent, generate the narration again and render again; check the voices folder `apps\api\var\piper-voices`                                                                                              |
| Sign-in fails, "not invited" or "account inactive"  | Invite the person, or reactivate them, on **Users**. If every sign-in fails, check the Clerk settings with `uv run python scripts/check_clerk.py` in `apps\api`                                                                                                      |
| Docker stops or turns read-only                     | Drive C is full. Free space, then restart Docker Desktop. Do not delete Docker volumes                                                                                                                                                                              |
| Free disk falls during generation                   | Windows swap grows while the AI model runs; it is returned after a restart of the computer                                                                                                                                                                          |
| `worker` is `offline`                               | Start the application again; read `.run\worker1.log.err`                                                                                                                                                                                                            |
| Narration refused: not an Indian-English voice      | Download the voices again (install step 5)                                                                                                                                                                                                                          |
| AI step fails with "unreachable" or "model missing" | Start Ollama; `ollama pull` the model named in `apps\api\.env`                                                                                                                                                                                                      |
| A job stays "running" after a worker was killed     | It is cleared when the same kind of job is queued again after one hour. For a job known to be dead: `docker compose exec -T postgres psql -U edutoon -d edutoon -c "update jobs set status='queued', started_at=null where id='<job id>'"`, then restart the worker |
| Port 3000 or 8000 already in use                    | Another program, or an earlier start, holds it: run the stop script, then the check script                                                                                                                                                                          |

## Known limitations

- **Grounding is not a guarantee of accuracy.** Local AI is a small model. The pipeline can reject
  or drop genuine source information, and can keep distorted or unsupported statements.
  De-duplication is one cause of loss: in a sample of 20 suspected drops, 5 lost distinct
  information, 8 were duplicates, 5 equivalent paraphrases and 2 uncertain. The sample is too small
  to give an error rate.
- **Topic extraction is not deterministic.** The same source can give different topics, wording and
  numbers of sections from one run to the next. Review each new run in full.
- **Length is approximate.** A video can be shorter or longer than its target (latest measured run:
  153 seconds against 120).
- The opening names the lesson's topics, but the sentence after it can start abruptly.
- A plain-text fallback slide, including a closing slide, shows at most three lines and cuts each at
  80 characters.
- One computer, one video at a time is the advised load.
- The final video is at most 1280 x 720 at 30 frames a second; it looks softer shown full screen on
  a 1080p projector.
- Narration quality and the drawn presenter (off by default; its mouth follows speech timing, not
  phonemes) are matters for a human reviewer.
- Real Clerk sign-in and the invitation email have not been verified with an authorised account.
- Latest verification state:
  [final-validation-2026-12-06.md](final-validation-2026-12-06.md).
