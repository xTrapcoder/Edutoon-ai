# EduToon AI — project context

## Product

EduToon AI turns source material into a verified, animated, narrated explainer video.

A user uploads a PDF or enters a topic. The system extracts the topics worth
covering, verifies every factual claim against the source material, generates a
cited script that the user reviews and approves, and then produces an animated
narrated video from that approved script.

**Core promise:** every video is traceable to verified source material. No
unsupported claims ever reach the script or the screen.

## Stack

| Area           | Choice                                               |
| -------------- | ---------------------------------------------------- |
| Web            | Next.js 15 (App Router) + TypeScript + Tailwind CSS  |
| API            | FastAPI + Python 3.12 + SQLAlchemy (async) + Alembic |
| Database       | PostgreSQL 16 + pgvector                             |
| Cache / queue  | Redis                                                |
| Object storage | S3-compatible (MinIO locally)                        |
| Auth           | Clerk                                                |
| Animation      | Pillow scene compositor + FFmpeg (Remotion not used) |

## Architecture rules — do not break these

1. **Layer order is routers → services → domain.** Domain modules are pure: no
   I/O, and they must not import repositories, providers or services.
2. **Routers never import repositories or providers directly.** They go through
   services.
3. **No external provider SDK is imported outside the `providers` package.**
4. **The credit ledger is append-only.** Never `UPDATE` or `DELETE` a ledger row.
5. **All money is stored as integer micro-USD. All durations as integer
   milliseconds.**
6. **Frame positions are absolute:** `frame = round(t_ms * fps / 1000)`. Never
   accumulate durations to derive a frame.
7. **Enumerations are text columns with `CHECK` constraints**, never Postgres
   enum types.
8. **Every mutating endpoint requires an `Idempotency-Key` header.**
9. **A resource the caller does not own returns 404**, never 403.
10. **Unknown request body fields are rejected with 422**, never silently
    ignored.

## Conventions

- `snake_case` in the database and across the API surface.
- UUIDv7 primary keys.
- All timestamps are `timestamptz`, stored in UTC.
- 24-hour time everywhere.
- British English in all user-facing copy and in code comments.

## Database

- Async SQLAlchemy throughout (`asyncpg`). The engine lives in
  `edutoon.db.database`; sessions come from `edutoon.db.session.get_session`.
- Schema is defined **only** by hand-written Alembic migrations in
  `apps/api/alembic/versions` (raw SQL via `op.execute`). No ORM models exist —
  `Base` in `edutoon.db.base` is an empty declarative base kept for the
  naming convention and Alembic's `target_metadata`; repositories use the Core
  `Table` mirrors in `edutoon.db.tables`.
- Migrations connect via `DATABASE_DIRECT_URL` (never the pooled URL).
- Helper functions (migration 0001, 0008): `uuid_generate_v7()` for
  time-ordered, monotonic UUID PKs, `set_updated_at()` BEFORE-UPDATE trigger,
  `reject_mutation()` append-only guard.
- Tables: `users`, `projects`, `jobs`, `uploaded_sources`, `source_chunks`
  (pgvector `vector(1536)` + HNSW cosine + trigram GIN), `audit_logs`
  (append-only, no FKs — loose UUID references), `claim_verifications` +
  `claim_citations`, `scripts` + `script_segments` + `script_segment_claims`,
  and — Phase 5 — `project_topics` (a tree; `origin` is `source` / `user` /
  `suggested`, plus `keywords`) and `topic_citations` (topic → source chunk,
  cascading, regenerable). `projects` also carries the generation settings later
  phases read - `language` (`en-IN` by default, `en-GB` also supported; it selects
  the writing style of the script and topic prompts), `orientation` and
  `target_duration_ms` (integer milliseconds, 1 to 60 minutes) - with their
  vocabulary and limits in `edutoon.domain.generation_settings` (migrations
  0010, 0011). Migration 0012 (Phase 6) adds `claim_verifications.topic_id`
  (nullable, `ON DELETE SET NULL` — which topic a claim was extracted for; `NULL`
  for one typed in by hand) and widens `ck_jobs_kind` to add `extract_claims`.
  Migration 0013 (Phase 7) narrows `uq_scripts_project_id_active` to `draft` /
  `approved` only — a `pending` generation no longer supersedes the previous
  `approved` script until it is itself proven ready to replace it (see
  `apps/api/README.md`, "Script generation", "Atomicity"). Migration 0014
  (Phase 8) adds `script_segment_audio` (one current row per segment,
  `ON DELETE CASCADE` from `script_segments`, `content_hash` fingerprints
  what produced it) and `scripts.measured_duration_ms` (the sum of real
  synthesised-audio durations, kept separate from the pre-audio,
  words-per-minute `estimated_duration_ms` — neither is derived from the
  other; see `apps/api/README.md`, "Text-to-speech"). Migration 0015
  (Phase 9) adds `script_segment_scenes` — not append-only: a retry
  replaces one segment's whole scene set via DELETE + INSERT in a single
  SAVEPOINT, never a per-row `UPDATE` — and widens `ck_jobs_kind` to add
  `generate_storyboard` (see `apps/api/README.md`, "Scene / Storyboard
  layer"). Migration 0016 (Phase 10) adds `render_chunks` (a content-addressed
  cache of rendered scene videos, one row per `(project_id, chunk_hash)`, inserted
  only once the object is uploaded), `render_outputs` (the finished MP4 for one
  `(script, orientation, quality)`) and `render_output_scenes` (which chunk each
  scene used in that output) - no video bytes in the database (`apps/api/README.md`,
  "Video rendering"). Migration 0018 (2026-10-07) makes `claim_citations.source_chunk_id` and
  `script_segment_claims.claim_verification_id` `ON DELETE CASCADE` (they were `RESTRICT`, which made
  deleting any project with claims fail); nothing else about deletion changed.
- `projects.status` is derived, never set by a client: `edutoon.domain.project_status` is the
  rule and `projects.refresh_status` applies it whenever a job is queued or ends or a PDF fails
  to parse (`apps/api/README.md`, "Project status"). Deleting a project removes its uploaded PDFs
  from object storage after the deletion commits (`services.projects.remove_stored_files`;
  "Deleting a project").

## Current phase

**Phase 9 — the Scene / Storyboard layer: code-complete for everything that can be
verified without provider credentials.** Delivered on top of Phase 8: an approved
script whose narration is _fully measured_
(`scripts.measured_duration_ms IS NOT NULL` - the sole narration-completeness
gate) can now be turned into a deterministic, timed, templated scene timeline,
ready for a future rendering phase. One LLM call per script segment (never one
per scene - `LLM.compose_storyboard_scenes`, on the same Anthropic client
Phases 5/6 already use, no new provider); scene timing itself is never decided
by the model - `domain.storyboard_timing.effective_scene_count` bounds how many
scenes a segment may have from its own measured duration, and
`allocate_scene_durations`/`scene_timings`/`segment_absolute_starts` derive
every scene's exact millisecond position by integer `divmod` and prefix sums,
never rounding or accumulation. Six fixed templates
(`domain.storyboard_template`) with their own slot contracts and
orientation-aware layout (content is orientation-independent; layout is a
deterministic, never-persisted `(template, orientation)` lookup). A hard
provenance rule (`domain.storyboard_provenance`) rejects a whole scene set if
any number, date, percentage, unit or proper noun in its text is not also in
the segment's own narration; a separate soft lexical-overlap signal flags a
scene for reviewer attention without failing the job. Full detail in
`apps/api/README.md`, "Scene / Storyboard layer".

**Resumable and partial-failure-tolerant, like Phase 8's synthesis.** Each
segment's scene set is persisted the moment it finishes, in its own
transaction (whole-set DELETE + INSERT, never a per-row `UPDATE`); one
segment's failure never discards another's success. A `generate_storyboard`
job ends `succeeded` unless every segment failed, and records
`ready_segment_count` / `failed_segment_ids` / `outcome`
(`"complete"` or `"succeeded_with_failures"`) - but _completeness_ is a
separate, always-freshly-computed read-model verdict
(`services.storyboard.get_storyboard_status`), never copied from a job's own
historical result, so the UI can never show a finished-looking timeline that
is actually missing sections. A segment too short for even one scene at the
configured floor (`MIN_SCENE_DURATION_MS`) gets none, deterministically, with
no provider call - never a scene squeezed under the minimum.

**Pending real-provider verification when company API keys become available**
(nothing below is verified; see `apps/api/README.md`, "Testing, and what is not yet
verified against a real provider"): the keys and model availability
(`LLM_MODEL`, `EMBEDDING_MODEL`, `SCRIPT_LLM_MODEL`), long-PDF extraction, the quality of
candidate claim extraction, the teacher-style tone and quality of `compose_script_outline` / `compose_script_section`, the
real quality of `compose_storyboard_scenes`' template choices and provenance
compliance, `apps/api/scripts/smoke_test_phase4.py` run unmodified, and the
real quality, latency and token behaviour of every prompt. No test calls an
LLM/embeddings provider; those that involve one carry
`pytest.mark.provider_mocked` - Piper is the one provider in this project
that is never mocked (see "Text-to-speech"). `en-IN` still narrates with a
labelled `en-GB` substitute voice, not a genuine Indian-English one, and
`piper-tts`'s GPL-3.0-or-later licence is still unreviewed for
production/customer-facing distribution - both still pending real decisions,
not engineering work.

**The web front end is built** (`apps/web`, see its README): landing, Clerk sign-in,
dashboard, project list, create-project wizard, project workspace, topic review with
evidence, script review and approval, Script Studio's narration panel, and now
its storyboard panel alongside it - the worst-case AI-call estimate before
generating, live progress, a fresh complete/incomplete verdict with a retry
action, and the per-segment scene timeline (template, exact time range,
content preview, illustration slots always shown as "Illustration pending",
the provenance reviewer flag as a warning). Real Clerk sign-in is
**unverified** - the Clerk keys are placeholders - as are the real
LLM/embeddings providers.

**PowerPoint decks (2026-10-07) - a deterministic deck-to-video path, no model and no key.** A project
can be built from a `.pptx` (`source_type: pptx`, migration **0017**: `source_chunks.structure` and the `pptx`
kind). The deck is parsed into slide _structure_ (title, bullets and their level, numbered steps, tables, speaker
notes; `providers/pptx.py`, `domain/deck.py`) beside each chunk's flat text, and the worker routes a deck
project's existing job kinds to `services/deck_lesson.py` instead of the model-backed services: topics from the
deck's sections, every slide statement a claim _quoted_ from its slide (`llm_model = deck-engine/1`, no
embeddings), a script fitted to the target length by leaving out the lowest-ranked statements - never padded -
and written as one continuous lesson (`domain/deck_plan.py`: welcome, linked topic introductions, fragments
spoken as sentences, steps in order, closing summary), and a storyboard composed from what the narration says
(`domain/deck_scenes.py`). It passes the same provenance rules as a model-written script. Narration, rendering
and every review page are the existing ones. **PDF projects never reach this code and are unchanged.** Full
detail, limits and what is not done: `apps/api/README.md`, "PowerPoint decks".

**Dynamic topic count (owner, 2026-10-27; extended by the consolidated pass below).** No accepted-topic count is refused any more: one section per topic while each can have `ABSOLUTE_MIN_SECTION_DURATION_MS` (10 s) within `MAX_SCRIPT_SECTIONS` (60) sections (standard 30 s floor, else **concise coverage**), and beyond that consecutive topics **share sections** (`domain.section_plan`; `grouped_sections`, `section_count`, `coverage_repairs` on the job result). The only count limit is `MAX_TOPICS_PER_PROJECT` (400). See `apps/api/README.md`, "Dynamic topic count".

**Output specification (updated 2026-11-14, owner: 1080p is not required): at most 720p at 30 fps, 1 to 10 minutes.** `high` (Final) is 1280x720 / 720x1280,
`low` (Preview) 640x360 / 360x640, constant 30 fps, H.264 High level 3.1 / 3.0 (derived), the narration peak-limited to -1.5 dBFS
before the AAC encode, `RENDERER_VERSION` `pillow-ffmpeg/8+zuari-ed47c275` (1080p / 540p, `pillow-ffmpeg/7`, from 2026-11-12 to 2026-11-14; 720p / 360p, `pillow-ffmpeg/5`-`/6`, before that). Chosen on a measured comparison
(`docs/master-checklist.md`, "Final profile evaluation"): 720p renders 1.9 times faster, a quarter smaller and in a third less memory, with the
same narration and no visible compression loss; its one cost is softness when a file is shown full screen on a 1080p display. 1080p and projector-specific output was considered and intentionally excluded: the Final profile is not specified or verified for projectors or other large displays. Videos already made at 1080p are kept, not regenerated;
`MAX_RENDER_DURATION_MS` is **10 minutes** (lowered from 30 min on 2026-10-27 per owner's "hard 10-minute cap" rule; the web app reads it from `GET /v1/limits` - never copy a server limit into web code) and `MAX_SCENES_PER_SCRIPT` 1200. The DB CHECK and the model still accept 1-60 min; the ceiling is enqueue-side, so an existing project with a target > 10 min is refused with a clear message until the owner lowers the target in the project's settings. Verified on this machine through the real
stack at 720p (before 2026-11-12; the 1080p and the 2026-11-14 comparison measurements are in `docs/master-checklist.md`): a 2-minute deck (browser, end to end), a 25.2-minute and a 28.8-minute deck (render 99 s and 105 s). A deck
planned for the ceiling is planned 5% under it (`CEILING_HEADROOM_PERCENT`), because a plan sized from an
estimated pace came out 1% over once narrated. **Not verified:** how any narration sounds (nobody has
listened), a real customer deck, a render at exactly 30:00.

**Dev QA without Clerk** (development only; since 2026-10-18 on its own ports and database - API :8001, web :3001,
database `edutoon_qa`, worker `scripts/dev_qa_worker.py`; the normal app keeps :8000/:3000 and the normal database):
`uv run python scripts/dev_qa_api.py` starts the real API accepting
only the web UI-QA stand-in token as one local user; `pnpm --filter @edutoon/web dev:qa:real` runs the web app
against it (`.claude/launch.json`: `api-qa`, `web-qa-real`). A worker started before a code change keeps the old
code - **restart `make worker`/`make dev` after pulling** or a deck job can be picked up by a stale worker.

**Phase 10 - professional video rendering: built, and verified end to end on this
machine (see `apps/api/README.md`, "Video rendering").** An approved script with fully
measured narration and a complete storyboard renders to a real MP4: H.264 High +
AAC-LC mono 22.05 kHz, **30 fps** (H.264 level 3.1 for `high`, 3.0 for `low` - the lowest
valid levels at that rate, derived not trusted; it was 1080p at 60 fps until 2026-10-07, 720p at 30 fps until 2026-11-12 and 1080p at 30 fps until 2026-11-14), 1280x720 or
720x1280 (`high`, Final) or half-size 640x360 / 360x640 (`low`, Preview, a review render), with `+faststart`. The engine is a
**Pillow scene compositor feeding FFmpeg** behind a `Renderer` interface (`providers/renderer`); Remotion was rejected on
licensing (a paid company licence above three people) and is not used. All six
storyboard templates render from text alone; since Phase 11 an illustrated scene's diagram
is drawn procedurally from a structured `visual` (below), and a scene without one is drawn
as deliberate text - never a placeholder panel (no image generation exists).

The design rests on one idea: **one scene is one render chunk, stored under a
fingerprint of exactly the inputs that decide its bytes** (`domain.render`: template,
content, duration, orientation, quality, encoder, fps, renderer version, encoding
profile; since Phase 11 also the scene's fade edges and, for illustrated templates, a visual
drawing version). Nothing else - not its position, its absolute start or the narration - so
editing one scene, re-narrating one segment, or changing one topic re-renders only the
scenes it touches, and everything else is found already rendered. Timing is
absolute: `frame = round(t_ms * fps / 1000)` (`domain.render.frame_at`, integer
half-up), frame counts telescope to exactly `frame_at(total_ms)`, and a chunk is always
rendered with `ceil` frames and trimmed by at most one at assembly without re-encoding
(no B-frames). Narration is assembled sample-exactly at each segment's absolute start.
The finished video is verified with `ffprobe` before it is published.

`render_video` jobs (`services.render`) follow the storyboard job's conventions:
enqueue behind a prerequisite gate (approved script, ready and current narration, complete
storyboard, valid timings, `MAX_RENDER_DURATION_MS` = 10 minutes, free disk space), one
active render per project (409), an `Idempotency-Key`, independent progress commits, stale
recovery, sanitised errors. Each chunk is uploaded and recorded in its own transaction the
moment it finishes, so a crash or a failed chunk loses nothing already made and a retry
renders only what is left. `GET .../render/video` streams with HTTP `Range` support.

The front end adds a Video card to Script Studio (shape and quality, estimate, real
progress, failure and retry, a player and download) and a per-scene render-state badge
(ready / needs render / stale / failed) on the storyboard's scene cards. The current
maximum is 10 minutes; nothing in the chunked design depends on that number.

**Not decided / not verified (Phase 10):** H.264 and AAC patent licensing, and shipping an
FFmpeg build with libx264 (GPL), are business/legal decisions that choosing an encoder does
not settle; the front end plays the video from a `blob:` URL (the whole file is fetched before
it plays - fine at 30 minutes (a 71 MB file), worth a proxy route for much longer videos); real Clerk
sign-in is still unverified.

**Phase 11 - educational visuals (Phase 11B): built and verified locally; not pushed (see
`apps/api/README.md`, "Educational visuals", "Transitions and pacing", "Timings on read",
"Glyph safety").** A scene's diagram is drawn by the compositor from a closed `visual` spec in
its `illustration` - five kinds only (`process_flow`, `cycle`, `hierarchy`, `comparison`,
`labelled_components`), validated by `domain/visual.py`, described to the LLM by a JSON schema
generated from the same constants (`domain/visual_schema.py`), laid out purely with integer
geometry and an injected text measurer (`domain/visual_layout.py` - a genuinely different design
per orientation) and painted by `providers/renderer/visual_*.py`. No image generation, no
chart / map / photo kinds, no new table, bucket, dependency or migration (head was still 0016; it is 0018 now).
A structurally invalid visual is **dropped, not fatal**: the scene stays, is drawn by its
template's deterministic fallback, and is counted in `dropped_visual_count` (shown in the
workspace); a provenance violation - including nested text and numeric leaves - is still a hard
failure. The fingerprint gains a visual drawing version and the fade lengths;
`RENDERER_VERSION` is `pillow-ffmpeg/3` (a glyph-safety fix for `→ ≤ ✓` and friends - a one-time,
intentional invalidation of cached chunks). Scenes of one topic are joined by a straight cut and
fade only at topic boundaries and the video's ends (`RENDER_FADE_IN_MS` / `RENDER_FADE_OUT_MS`,
240 / 200 by default). `GET .../storyboard` now computes `start_ms` on read from the current
narration and reports `timings_authoritative`, so a re-narration can no longer leave later
scenes showing stale times.

**Not verified (Phase 11):** real LLM visual generation (the tool schema and prompts are tested
against a stand-in only); the procedural vocabulary is deliberately small (a concept outside the
five shapes is drawn as text); the Pillow / FreeType library versions are deliberately **not** in
the fingerprint (a documented gap - bump `RENDERER_VERSION` when upgrading them).

**Pre-API reliability pass (after Phase 11, before any real key is used).** Migration head is
still **0016**; no phase was started; nothing was run against a real provider (see
`apps/api/README.md`, "Reliability and safety before the first real-provider run", which
separates implemented / verified locally / unverified / future work). In short: production video
was **60 fps** with a valid H.264 level and `RENDERER_VERSION` `pillow-ffmpeg/4` (720p/30 from 2026-10-27, 1080p/30 from 2026-11-12, 720p/30 again from 2026-11-14,
`pillow-ffmpeg/8+zuari-ed47c275`, above); embeddings are
batched to the provider's limits (never truncating) and transient provider failures are retried by
one policy; every language-model response is checked for refusal, truncation and malformed tool
calls before it is read, thinking is explicitly disabled, and the model is unchanged
(`claude-sonnet-5`); token usage is recorded by kind of call on every job's `result["usage"]`
(`GET /v1/projects/{id}/jobs/usage`); a per-job provider-call tripwire and a per-project hourly limit
guard spend (the provider consoles' spend limits must still be set); a target the verified claims
cannot honestly fill is refused before any paid call (`domain/evidence_sufficiency.py`), a script's
figures and names must come from its claims, and a storyboard illustration that fails provenance falls
back instead of failing the segment; oversized uploads are refused before parsing, pages are counted
before extraction and a PDF with no text is a clear failure; **keyword-only projects were switched off**
(`KEYWORD_ONLY_PROJECTS_ENABLED`; reinstated 2026-10-17 as the labelled "topic only" mode, on by default); the UI offers any length to the second from 1:00 to **10:00** (`MAX_RENDER_DURATION_MS`; was 10:00 until 2026-10-07, 30:00 until 2026-10-27, now 10:00 again at owner's request) while the model keeps 1-60 minutes; a live
job is never reclaimed as stale and a reclaimed worker stops. Not settled: H.264/AAC/x264/Piper licensing,
long-video (over thirty minutes) work, cleanup of superseded scripts' audio and videos.

**Training platform, Step 1 - roles and sign-in (2026-10-12; design in `docs/training-platform-design.md`).**
Migration **0019**: `users.role` (`admin` | `employee`, NOT NULL, no default - the database is the only
authority, never a token claim) and `invitations`. Nobody becomes a user by signing in: a new identity
needs a verified email plus a pending invitation (or to be the first administrator named in
`ADMIN_BOOTSTRAP_EMAILS` while none exists), otherwise 403 `not_invited` and no row is written; a
suspended user is 403 `account_inactive` on every request. Every route declares exactly one role policy
(`api/policies.py`; all existing project routes are administrator-only: an employee gets 404 on any route
naming a project, identical whether or not it exists, and 403 on `GET`/`POST /v1/projects` and `/v1/admin`)
and `tests/test_route_policies.py` fails for any route that does not. The backfill made existing users employees except explicitly named
addresses (`scripts/grant_admin.py` promotes later). Tests written before roles use a conftest shim
(`real_auth` marker opts out). **Unverified:** real Clerk sign-in, real Clerk invitation emails and the
`email_verified` claim (placeholder keys). Steps 2+ (courses, modules, assessments) have not started.

**Training platform, Step 2 - courses, modules and enrolments (in progress, 2026-10-13).** Piece 1 (migration
**0020**, local only until applied): `training_courses`, `training_modules`, `course_enrolments`; the domain
(`domain/training.py`, `training_access.py`, `training_storage.py`) and the fail-closed seam
`services/training_access.passed_module_ids`. A module belongs to exactly one course (NOT NULL, cascade), owns
its video under `training/modules/{module_id}/...` (a CHECK ties the key to the module id, so it is never in a
project's prefix) and snapshots its size, duration and resolution; `source_render_output_id` is provenance only
(`ON DELETE SET NULL`). One access rule decides everything: "not found", "not enrolled", "withdrawn", "course or
module not published" are a **single** outcome (so one identical 404); an enrolled employee is "locked" until every
earlier published module is passed, and until Step 3 nobody has passed anything, so only module 1 opens. **Step 3
must make a course with learner history undeletable** (its assessment tables reference modules with RESTRICT) -
**archive it instead**. Clerk `email_verified` and invitation-email delivery are still **unverified**.

**Step 2, Piece 2 (2026-10-14) - administrator course and module routes, publish by snapshot.** `/v1/admin/training`
(`api/routers/admin_training.py`, `services/training.py`, `repositories/training.py`): courses (create, list, read,
edit, publish, archive, delete) and modules (publish a render, republish, unpublish, delete, reorder, list, read, and
an admin-only `Range` preview of the module's **own** copy). Publishing copies the MP4 with the new
`Storage.copy_object` to `training/modules/{module_id}/{fresh uuid}.mp4` and records the snapshot; nothing serves
the render row or the render's key. Files are removed only **after** the commit that stops needing them
(`storage_effects`); a removal failure is logged, never fatal. Reorder is one `UPDATE` on the deferrable unique
constraint. New 404 policies `require_admin_for_course` / `_module` (fixed messages, byte-identical to the admin's
own 404). `passed_module_ids` is still the empty fail-closed seam. Migration head 0020 (applied to the dev DB
2026-10-14). **Not built:** employee routes, enrolment endpoints (Piece 3), assessments. **Not enforced:** that a
published render is current. **Still pending a human:** watching the sample MP4 and listening to the four voice
samples before any employee rollout.

**Step 2, Piece 3 (2026-10-14) - enrolments and employee access (no migration; head stays 0020).** Four
administrator routes (`POST`/`GET /v1/admin/training/courses/{course_id}/enrolments`, `POST
.../enrolments/{user_id}/withdraw`, `GET /v1/admin/training/enrolments?user_id=`; re-enrolling a withdrawn
user is the same enrol `POST` and reactivates the **same row**, 200 not 201, never a second row) and two
employee routes (`GET /v1/training/courses` with per-module `locked` + `lock`, `GET
/v1/training/modules/{module_id}/video`). Only role `employee` can be enrolled (service check, 422);
enrolment is `INSERT ... ON CONFLICT DO NOTHING` so the database decides races. **Five causes give one
byte-identical 404** (no module / not enrolled / withdrawn / course not published / module not published)
while an enrolled employee's later module is **403 `module_locked`** (blocking module named) - because
`services.training_access.passed_module_ids` still returns the empty set; do not change it before Step 3.
Preview and employee stream both end in `api/video_response.serve_module_video`. Review fixes: nested
`.../modules` listing is a course-404 route (policy test looks for `{course_id}` anywhere in the path),
the course-delete 409 says to archive, `close_position_gap` checks its precondition, and **tests that
really commit now run on a scratch database** (`conftest.committed_database_url`) - the append-only
`audit_logs` had grown 301 -> 1,336 on the dev database. **Step 3, Piece 0 (2026-10-14): every test
session also uses scratch MinIO buckets** (`tests/storage_isolation.py`; the four dev buckets are
never addressed - a guard on every `Storage` refuses any other bucket), the uploads bucket holds ~724
unreferenced objects of unproven (test-like) origin pending a reviewed one-time cleanup, and the
upload order (object first, then row) is a deliberate decision - see the design doc's "Storage
decisions". **Step 3's tables that reference
`training_modules` must use `ON DELETE RESTRICT`** (precedent: migration 0018). Mutation runner:
`scripts/mutation_check_training.py`. Not built: assessments, progress, the pass gate; render-currency
check on publish (deferred); the human review of the sample MP4 and the four voice samples is still
pending and blocks any employee rollout.

**Training platform, Step 3 (2026-10-15) - assessments, the pass gate and progression (migration 0021;
local, verified on scratch databases; design in `docs/training-platform-design.md` "Step 3", behaviour in
`apps/api/README.md` "Training assessments").** One optional single-correct assessment per module; the
threshold is stored on the assessment and every attempt records the exact question set, key and
threshold it was graded with (no FK into the authoring tables). An attempt is inserted already graded
and never changed (`reject_mutation` triggers, `passed` CHECKed against the integers, no UPDATE/DELETE
in `src` - an architecture test); grading is integer-only (`correct * 100 >= threshold * total`);
employee types structurally carry no answer. `passed_module_ids` now reads real attempts (sticky pass);
a module with no assessment blocks nothing. Module delete and reorder are 409 once attempts exist; the
history foreign keys are `ON DELETE RESTRICT`. Assessment routes share one 404 (seven causes,
byte-identical); submission uses `Idempotency-Key` plus a unique `(user_id, idempotency_key)`. **The
development database is still at 0020 until the owner runs `make migrate`.** The flaky
`test_recovery_with_nothing_to_recover` was a module-level `NOW` read at import, not a global assertion;
`tests/test_isolation_of_test_assertions.py` guards that class. The mutation runner's scratch-bucket
sweeper must not run alongside any other test session (see the design doc). Not built: a front end for
assessments, reporting, certificates, multi-select, a watched-video gate.

**Local AI backend (2026-10-15) - the free path for PDF projects.** `AI_BACKEND=local` sends every
language-model and embedding call to an Ollama server instead of Anthropic/OpenAI (`providers/ollama.py`
behind the two existing factories; schema-constrained `format` instead of a forced tool call; embeddings
zero-padded to `vector(1536)`, no migration; `LocalModelError` with fixed messages). `cloud` stays the
default and is unchanged. Detail: `apps/api/README.md`, "Local AI backend". **Built and unit-tested with
the HTTP call stubbed; no Ollama model has been run through it yet** - `scripts/check_local_ai.py` is the
proof still to be run (judge reliability, schema acceptance, speed). The two API keys remain required
settings; a local backend never uses them.

**MVP completion pass (2026-10-17, migration 0024; details in `apps/api/README.md`, "Input modes, OCR,
instructions and the sentence-level check", and the root `README.md`).** Added on top of everything above:
scanned/image-only PDFs are read by local OCR (`providers/ocr.py`, RapidOCR + pypdfium2, offline;
`uploaded_sources.extraction_method` / `ocr_page_count` / `failure_code`); `projects.instructions` (free text,
2,000 chars) understood by `domain/instructions.py` and applied by `services/instructions.py` to topic
selection, script audience/tone and scene style, with `instructions_notes` saying what was applied, guidance
only, or impossible; `GET .../topics/coverage` (`domain/keyword_coverage.py`) reports which typed keywords the
document does and does not back; a sentence-level support check (`domain/narration_support.py`,
`services/narration_support.py`, `LLM.judge_sentence_support`) judges every script sentence against the
section's claims - an unsupported one is rewritten once, then removed, and a section nothing can be supported
for reads its own verified claims out (`SCRIPT_FALLBACK_TO_CLAIMS`); topic-only lessons (`general_knowledge`
claims, a fixed spoken notice, `services/general_knowledge.py`); `Earth`/`Sun`/`Moon` are not invented names;
an invented claim citation is dropped, not fatal. Web: Topic-only mode, instructions, coverage and notices,
and the training UI - `/learn` (employee: locked/open modules, video, single-answer assessment, 70% default
pass mark, answers lock on submit) and `/admin/training` (courses, modules from a rendered video, assessments,
enrolments). Migration head is **0024**. **Still true:** the claim judge and the sentence judge are a 7B local
model - not proof; no human has listened to the narration; real Clerk sign-in is unverified.

**Why videos came out short, and what changed (2026-10-18; investigation in
`docs/script-length-investigation.md`, summary in `apps/api/README.md`, "Why a video can be shorter than its
target").** The sentence judge was mostly right; the causes were upstream: `MAX_CLAIMS_PER_TOPIC=4` in the
development `.env` and the README capped the evidence (default now 10; the owner's `.env` was **not** edited -
the worker is started with the override), the length-correction pass asked for *more* words after the checks
trimmed unsupported text (`domain.script_duration.decide_length_correction`), the writer prompt invited the
flourish the judge removes, closings were removed (a fixed closing is now added, `domain.script_closing`,
`SCRIPT_FIXED_CLOSING`), neighbouring topics repeated the same claims (`domain.claim_dedupe`), more than 12
passages in a section failed the job (`domain.script.merge_to_limit`), and removing a sentence could leave a
"For example:" hanging. A claim that names something no retrieved passage contains is only partly supported
(`domain.claim_grounding`). The job result gains `shortfall_reason` (`evidence_limited` / `writer_short`),
`claims_deduplicated` and `closing_added`; the script page says in words why a script is short, and refusals
to write a script carry `details.reason` / `details.topics` (the client discards a sentence over 280
characters, so never rely on message text). **Operational rule:** stale-job recovery runs only on the API's
enqueue path (one hour by default), so killing the worker mid-job leaves a `running` row - set it back to
`queued` by hand and restart the worker, and restart at the start of a job, never in the middle of one.
**Still unverified:** that anyone has listened to the narration or judged a lesson's teaching quality
(`docs/human-review-checklist.md`), real Clerk sign-in, invitation email delivery (the API has no
`CLERK_SECRET_KEY`; `docs/licensing-and-credentials.md`), and the licensing of Piper, FFmpeg's GPL build and
H.264/AAC for distribution.

**Offered scope: exactly five modes (owner's decision, 2026-10-18, supersedes the earlier three).** PDF,
pasted text, PDF + keywords, PDF + instructions (`INSTRUCTIONS_ENABLED`, default `true`) and scanned PDF (local
OCR). **Topic-only was removed outright** - no setting; `source_type: topic` and keyword-only topic extraction are
refused (`domain/topic.KEYWORD_ONLY_UNSUPPORTED`), and `services/general_knowledge` plus its branches in claims,
scripts and the LLM brief were deleted (existing `general_knowledge` rows stay readable; the web still renders
them for old projects). *PowerPoint decks* stay dormant (`PPTX_PROJECTS_ENABLED=false`, not offered). The wizard
(`apps/web/lib/scope.ts`, `components/wizard`) has five cards: `pdf`, `text`, `both`, `instructions` (instructions
box required) and `scan`; the last three are PDF projects (`source_type: pdf`). `tests/test_offered_scope.py`,
`tests/test_topic_only_removed.py` and `components/wizard/scope.test.tsx` hold the defaults. Fresh-input
verification: `docs/final-verification-2026-10-18.md`.

**2026-10-18 verification pass (full record: `docs/verification-report-2026-10-18.md`).** Found by reading real
runs against their sources, each fixed with a regression test from that run's own data: facts placed under the
wrong topic (`domain/claim_dedupe`: IDF-weighted fit to title, keywords and summary); a keyword the document never
mentions reported "covered" (`domain/keyword_coverage.missing_terms`); claims "supported" on a citation that does
not hold them (`domain/claim_grounding.claim_coverage`, `services/claim_backing`); a rejected sentence that was a
wording of one claim now reads out that claim (`restating_claim_index`); signpost-only sections fall back to
claims; repeated "Today, we will learn" removed (`domain/script_openers`); invented ", like tigers," examples
trimmed; slide text the narration never says removed (`without_unnamed_scene_text`) with a better narration-only
fallback slide; a duplicate citation no longer fails a topic; the Clerk invitation request now sends a
`User-Agent` (Clerk answered Python's default with 403 even for a valid key). `MAX_CLAIMS_PER_TOPIC` is **8**
(owner's `.env`, backed up outside the repository; measured in the report). Scenes are cleared and rebuilt only
by the product's own whole-set replace. **Still true:** nobody has listened to or watched these videos as a person;
real Clerk sign-in and an invitation email have not been done; the 7B claim and sentence judges still let some
embellishment through (examples in the report).

**Consolidated master pass (2026-10-27/28; checklist and evidence: `docs/requirements-checklist-2026-10-27.md`).**
Supersedes the five-mode scope above: **exactly three modes** - PDF -> video, keywords -> video (reinstated as an
openly labelled *general-knowledge* lesson, `KEYWORD_ONLY_PROJECTS_ENABLED` on; `domain/services general_knowledge`
restored from `e010703^`), PDF + keywords -> video. OCR and optional instructions live inside the PDF modes; pasted
text was not offered by the wizard from then until 2026-11-16 (see the pasted-text note below); `source_type: text` always worked. No migration
(head stays **0024**). Added: whole-document **windowed topic extraction** with merge, front-matter disclosure and
per-window checkpoints (`domain/topic_batches.py`; passages cited by short `p1` handles); the **section planner**
(`domain/section_plan.py`); the **topic-coverage report** (`domain/topic_coverage.py`, `GET .../scripts/{id}/coverage`,
Script Studio card); the 600 s ceiling re-checked on the **probed output file** (`domain.render.check_output`); a
one-click "set the target to 10:00" notice for older over-limit projects (stored targets never changed silently);
removed-sentence reporting split into *lost* (by `cause`: `judge` | `rule`) and *restated*, an uncited passage that
paraphrases a claim read out as that claim, an **omission-only** judge rejection re-checked with the explicit
second opinion (labelled eval 33/37 -> 35/37, unsupported passed unchanged at 1), shorter judge reasoning (-20%
output tokens), `SUPPORT_CHECK_LLM_MODEL` (default empty: the 3B model flagged 10/37 fair sentences); narration
**pace** `PIPER_LENGTH_SCALE` 1.15 + 400 ms sentence / 600 ms passage pauses (160 -> 138 wpm measured),
`SCRIPT_WORDS_PER_MINUTE` 135; web token handling never sends a protected request without a token
(`lib/auth/token.ts requireApiToken`) and `127.0.0.1` -> `localhost` in development (`middleware.ts`); **branding**
baked into every frame (`providers/renderer/branding.py`: the supplied ZUARI FINSERV logo top right, curved
blue/red/lime footer, content box, topic badge), `RENDERER_VERSION` `pillow-ffmpeg/6+zuari-ed47c275`. **Still not
done / not verified:** a genuine Indian-English voice (none adopted), a teacher/presenter character (not built),
real Clerk sign-in, anyone listening to the new pace.

**Follow-up round (2026-10-28/29; checklist `docs/requirements-checklist-2026-10-29.md`, uncommitted).** A heading
is not proof of content: `domain/topic_alignment.py` decides whether a claim belongs to a topic; the coverage report
flags off-topic passages and named-concept mismatches; claim placement (`domain/claim_dedupe.py`) no longer moves
facts through generic keywords (root cause of "Taxation in PMS" teaching investors' goals); a named concept cited
with another concept's claim is rejected while writing. `SCRIPT_FIT_TO_TARGET` trims a script well over its target
by whole passages (never a topic's last explanation or definition). Presenter pilot behind
`RENDER_PRESENTER_ENABLED` (off; since 2026-11-16 its mouth follows the narration - speech-timed, not phoneme lip-sync, `domain/mouth_track.py`). Fix A (duration heuristic) and Fix C (judge concept alignment) remain designed,
not applied. Still blocked/unverified: Indian-English voice (gated model, 17 GB disk free), real Clerk browser
checks, human listening/watching.

**Final execution session (2026-10-29 evening; versioned checklist `docs/master-checklist.md`, uncommitted).**
An accepted topic with no verified evidence no longer refuses the whole script: with
`TOPIC_SELECTION_ENABLED` it is left out at enqueue (`payload.no_evidence_topic_ids`), named in the
job's `topic_selection.no_evidence` and reported with the new coverage class `no_evidence`; the script
is refused only when no topic has evidence. A project target over `MAX_RENDER_DURATION_MS` (10:00) is
now refused on create and update (400, `details.reason = target_too_long`); older longer projects stay
readable and editable. Local-model speed: claim verification swapped bge-m3 and the 7B on the 4 GB GPU
every claim (≈ 13 of ≈ 34 s per claim); `OLLAMA_EMBED_ON_CPU` (default true) sends `num_gpu: 0` for
embeddings. Claim extraction now commits each finished topic in the worker (`checkpoint`), so a
stopped worker keeps them and a rerun skips them. After-fix timing still to be measured.

**Owner's final decisions (2026-10-30; evidence in `docs/master-checklist.md`, uncommitted).** Exactly three
selectable modes (PDF, keywords, PDF + keywords; OCR automatic, instructions optional in the PDF modes; pasted
text and PowerPoint are not selectable). **One video per PDF, at most 600 s, never split.** A PDF is limited to
**50 pages** (`MAX_PDF_PAGES`, capped at 50 in `core.config`; counted from the page tree *before storing* -
422 `details.reason = too_many_pages`, never truncated) and **50 MB**, independently; the web app reads the page
count as an early warning. The 23 s minimum per topic is now kept after the sentence check: a topic left short
gets its own unnarrated verified claims read out as they stand, a defining claim first, never another topic's
(`domain.topic_floor`, `SCRIPT_TOP_UP_TO_FLOOR`; job result `floor_top_ups`); one with nothing left stays short
and the coverage report marks it `below_minimum` with the reason (never `full`). Topic selection charges a topic
`min(23 s, evidence_ms)` so thinly evidenced topics are taught, not omitted while time is unused
(`domain.topic_selection`). A genuine Indian-English voice is still **blocked** (no local en-IN voice installed;
the only free local candidate found, AI4Bharat Indic-TTS `en`, needs ~3-4 GB with PyTorch and the disk has
3.2 GB free); British English is never labelled Indian.

**Authentication mode (owner, 2026-11-04): sign-in is switched off for the current release.** `AUTH_MODE=anonymous` (API default;
web `NEXT_PUBLIC_AUTH_MODE`, build time) gives every browser a private visitor session (`POST /v1/auth/anonymous`, migration
**0025**: role `anonymous`, `users.anonymous_token_hash` + `last_seen_at`). Visitors own projects like administrators (policies
`require_member*`) but only their own (404 otherwise rule 9), never `/v1/admin` or training. Limits `ANON_*`, clean-up
`scripts/purge_anonymous_users.py`. `AUTH_MODE=clerk` + `NEXT_PUBLIC_AUTH_MODE=clerk` restores sign-in unchanged (README, "Sign-in is
switched off"). The Training item is out of the sidebar (pages and API remain). Head is now **0025**.

**One application (owner, 2026-11-04; `docs/one-application-2026-11-04.md`).** The only normal address is **http://localhost:3000**
(API :8000, database `edutoon`, two workers), started by `scripts/start-edutoon.ps1` and stopped by `scripts/stop-edutoon.ps1`; the QA
launchers are test tools only. `LOCAL_WORKSPACE_OWNER_EMAIL` (`apps/api/.env`, default empty = off; no migration) lets a guest session on
this machine work as one *existing* account's projects - only when `ENVIRONMENT=development`, the caller is loopback and no proxy header
is present - with the `anonymous` role (no administration, no training) and without the guest project cap
(`domain.anonymous_session.local_workspace_applies`, `services.anonymous_sessions.adopt_local_workspace_owner`, `tests/test_local_workspace.py`).
`AUTH_MODE=clerk` still restores sign-in. The render panel keeps showing a stored video when a new render is blocked
(`render-panel.tsx`, labelled "Previous version"); a keywords-only project opens the script once claims succeed (`lib/workflow.ts`).

**Keyword shape and the script word limit (owner, 2026-11-06; `docs/keyword-shape-and-word-limit-2026-11-06.md`).** A keyword is
a word or a short phrase of **at most 6 words**, per entry, refused whole (never truncated) by both the web form and the API
(`domain.topic_tree.MAX_KEYWORD_WORDS`, `details.reason = keyword_too_many_words`) - the fix for a pasted article becoming 200
"keywords" in a keywords-only lesson (an expected consequence of malformed input, not a grounding defect). Separately,
`MAX_SCRIPT_WORDS` (default **500**, `domain.script_words`; **Keywords Only mode alone - see "The word limit is Keywords Mode only" below**) is a resource guard enforced by **keeping a script's first 500 words,
in order, and nothing after them** (`truncate_to_word_limit`; no topic or passage is chosen, rewritten or added, and the limit does
not change planning). A script *already stored* over the limit is historical data, never edited or deleted, and is refused approval,
narration, storyboard and render (409 `details.reason = script_over_word_limit`, `services/script_word_limit.py`); the web app shows
"Over the 500-word limit — regeneration required" for it (`over_word_limit` on the script views). Pasted text as its own mode again was the
owner's decision and was implemented on 2026-11-16: the wizard offers it as a fourth card (`lib/scope.ts`), nothing
in the API changed (`source_type: text`, `domain.pasted_text`, 300 to 200,000 characters, no word limit), and the two stale hints
that said the topics are found from "about 40,000 characters, sampled" were corrected (extraction has read the whole text since 2026-10-27).

**The word budget (owner's audit, 2026-11-07; `apps/api/README.md`, "The word budget").** The first-500-words cut stays
the last-resort guarantee, but a lesson is now *planned inside* the budget: when the limit is shorter than the
target, selection, the section plan and the fit trim use the length 500 words allow (`domain/script_budget.py`,
no tolerance), the opening and the real closing are reserved first, still-too-long text loses whole passages
(never a topic's last explanation, definition or the closing) before the cut runs, and topics that do not fit are
**omitted, named and reported** (`topic_selection.word_limited`, coverage class `omitted` "Left out to fit the
500-word limit") - never deleted. Coverage is judged on the stored script (`concise_coverage` is no longer the plan's
flag); `GET .../scripts/{id}/coverage` also returns `word_count`, `word_limit`, `conclusion_present`,
`topics_covered`, `topics_omitted`, `topics_omitted_for_word_limit`. No migration. Not verified with a real
provider; the Data Science project's 937-word legacy script is untouched.

**The word limit is Keywords Mode only (owner, 2026-11-12).** `MAX_SCRIPT_WORDS` (500) binds a project only when
`projects.source_type == "topic"` (Keywords Only). PDF Only and PDF + Keywords (`source_type: pdf`) have **no fixed
word limit**: PDF-based lessons have no fixed 500-word script limit; they remain bounded by the configured duration
and rendering ceiling (`MAX_RENDER_DURATION_MS`, 600 s, plus the cautious duration estimator) and by the claim checks.
The 50 MB / 50-page limits are upload limits and are unchanged. The rule is
`domain.script_words.word_limit_for(source_type, limit)` (`None` = no limit); `services.script_word_limit.limit_for_project`
applies it everywhere the limit was read - generation planning, budget trim, the first-500-words cut, the final gate,
approval, narration, storyboard, render, the script and coverage reads (`word_limit` is `null`, `over_word_limit` false for
a PDF project; the coverage read ignores a PDF script's old word-limit job metadata). The web app applies the same rule
from the project's mode (`lib/script-limit.ts: forProject / wordLimitApplies`). No migration, no data rewritten.
Tests: `tests/test_word_limit_keywords_only.py` and the web `*.test.*` files that name "PDF".

**Company handover pass (2026-12-05/06; documents in `docs/handover/`).** **Employees create videos**:
`domain.roles.PROJECT_OWNER_ROLES` is administrator, employee and anonymous visitor; ownership alone decides
which projects a caller sees (nobody, administrators included, opens another person's - 404). `/v1/admin` stays
administrator-only; the web app has a `/admin/users` page (invite, role, suspend) and shows employees the
project screens plus "My learning". This supersedes the older "project routes are administrator-only" text
above. No migration (head stays **0025**). `AUTH_MODE=anonymous` is refused unless `ENVIRONMENT` is
development or test (`ANON_ALLOW_OUTSIDE_DEVELOPMENT` overrides); the local-workspace shortcut also needs a
loopback `Host` header; `docker-compose.yml` publishes Postgres, Redis and MinIO on loopback only.
`scripts/backup-edutoon.ps1` backs up database, referenced files (verified, `apps/api/scripts/backup_files.py`),
voices, a Git bundle and uncommitted work, secrets only encrypted; `scripts/check-laptop.ps1` checks a machine.
**Disk space is the owner's to manage**: a 7B model run grows the Windows pagefile; unloading the model
(`ollama stop`) releases it. Never push to the public repository.

**Phase 12 has not started and needs the owner's explicit approval.**

## Commands

```bash
make up              # start Postgres, Redis, MinIO (waits for healthchecks)
make dev             # run the API (:8000) and web app (:3000) together
make migrate         # alembic upgrade head
make migrate-create name="..."   # new migration
make migrate-down    # alembic downgrade -1
make history         # migration history + current revision
make test            # run the test suites (API and web)
make lint            # lint TypeScript and Python
make contracts       # regenerate packages/contracts (openapi.json + TypeScript types) after an API change
make contracts-check # fail if the committed contract is stale
```

### Running tests - rules (owner, 2026-11-12)

- **Never run two resource-heavy pytest sessions at the same time**, and do not run the backend and web
  suites together when they compete for CPU or memory: run them one after the other. Do not run several
  browser QA sessions at once.
- If a test times out under contention, **rerun it on its own once the machine is idle**.
- **Never report a timeout, an interrupted run or a skipped test as passed.** Say what ran, what was
  stopped or deselected, and record any separately executed result with its own count.
- The web suite is capped at 6 Vitest workers (`apps/web/vitest.config.mts`; the default of one per core
  made passing tests time out on a busy machine). Run it as `pnpm exec vitest run`, alone, and do not
  raise the global timeout to hide a slow test.
- **Never restart, shut down or sleep the machine - or let it be restarted - while a long test run, render or
  database operation is in progress.** Check for a pending Windows restart first; finish or stop the work
  cleanly, then restart. (The full backend run of 2026-11-12 was ended at about 90 % by a Windows restart
  and could not be counted; see `docs/master-checklist.md`, "The interrupted backend run".) Do not change
  Windows Update policies or system settings to prevent it without the owner's decision.

### Editing files - line endings (owner, 2026-11-12)

- **Find out a file's line-ending convention before editing it, and keep it**: a CRLF file stays CRLF, an LF
  file stays LF. Never normalise a whole file for a small change; check `git diff --stat` for an edit that
  touches every line.
- **Do not rely on Git Bash `grep` alone to check line endings.** It once reported zero CRLF lines in a file
  that a byte-level count showed was entirely CRLF. Count CRLF, bare LF and bare CR with a byte-level
  inspection or a small script (read the file in binary, or with `newline=''`).
- **Never run `prettier --write` over a directory** (`components`, `lib`, ...): this repository's working
  copies are partly CRLF and it rewrites them to LF. Format only the files you changed, and recheck their
  line endings.
- After editing, check again for **mixed line endings**: in a CRLF file the bare-LF and bare-CR counts must be
  zero (and the reverse for an LF file).

The web app needs **Node >= 22** (`.nvmrc`, `engines`) and pnpm through Corepack. API shapes
in TypeScript are generated from the API's OpenAPI document (`@edutoon/contracts`); never
hand-write one. `apps/web/README.md` has the rules the front end holds to, and how to run
its dev-only UI QA mode (mock API and Clerk stub, never enabled in a build).

## Layout

```
apps/
  web/        Next.js 15 front end (README.md explains it)
  api/        FastAPI service (uv, src/edutoon)
    src/edutoon/          api/ (routers, schemas) · services/ · domain/ (pure; deck*.py = the deck engine) ·
                          repositories/ · providers/ · worker/ · db/ · core/
    alembic/              migration environment + versions/0001..0024
  parser/     PDF/topic parser — not yet initialised
  render/     placeholder - the renderer lives in apps/api/src/edutoon/providers/renderer
packages/
  config/     shared TS config (@edutoon/config)
  contracts/  API contract: openapi.json + generated TS types (@edutoon/contracts)
infra/
  docker/     container bootstrap (Postgres init SQL, etc.)
```
