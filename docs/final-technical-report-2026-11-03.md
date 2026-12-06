# Final technical closure report (2026-11-03)

Scope: verification and closure of the existing project, from the repository as found. **Nothing was committed, pushed, deployed, deleted or reset by this session. No voice, licence-related component, video or database row was changed.**
Every statement is tagged: **[today]** verified on 2026-11-03 by this session; **[earlier]** verified on a previous date and not repeated; **[owner]** needs the owner; **[not verified]**.

## 0. Read this first: the working tree changed under this session

At 21:13-21:14 on 2026-11-03, files this session did not touch began to change: `.env.example`, `apps/api/src/edutoon/api/schemas/topics.py`, `apps/api/src/edutoon/core/config.py`, `apps/api/tests/test_topics_api.py`,
`apps/web/components/wizard/wizard-model.ts` (keyword limit 200 to 500, request ceiling 500 to 2,000) and `apps/web/components/app-shell/app-shell.tsx` (the administrator's "Training" navigation entry removed). They were left exactly as found.
Consequences, measured after the edits: **`export_openapi.py --check` now reports the contract out of date**; **`components/app-shell/app-shell.test.tsx` has one failure** ("gives an administrator the projects and the training screens" times out waiting for the removed link); `tsc --noEmit` is clean; ESLint on `components/app-shell` is clean;
the 152 API tests selected by `-k "keyword or max_user"` and the 39 wizard tests pass. **All suite totals below were recorded before these edits (20:14-21:11)** and describe the tree at HEAD `4ab1d5c` plus this session's documentation edits. They do not describe the tree as it is now.
By the end of this session the same edits had also reached `apps/web/components/app-shell/app-shell.test.tsx`, `apps/web/components/wizard/wizard-model.test.ts` and `packages/contracts/openapi.json` (regenerated); **none of that later state was re-tested by this session**, so the failure and the stale contract above may already be resolved. Whoever is making those edits needs to finish them (regenerate the contract with `make contracts`; reconcile the app-shell test) and the suites need one more run before any commit.

## 1. Project overview

EduToon AI turns a PDF, or keywords, or both, into a narrated explainer video whose script is built from verified source statements. It is a private company application (employees by invitation only), not a public service.
Three selectable modes: **A** PDF, **B** keywords (an openly labelled general-knowledge lesson, no source), **C** PDF + keywords. Limits: 50 pages and 50 MB per PDF, one video of at most 10:00, 1280x720 at 30 fps.

## 2. Architecture and implemented features (unchanged; see `CLAUDE.md`)

Next.js 15 web, FastAPI API, PostgreSQL 16 + pgvector, Redis, MinIO, a polling worker, Clerk sign-in with a database-held role and an invitation rule, local models through Ollama (`qwen2.5:7b-instruct`, `bge-m3`), Piper narration, Pillow compositor + FFmpeg. Migration head 0024 **[today]**.

## 3. Environment and startup

`docker compose up -d --wait` (Docker Desktop lives at `%LOCALAPPDATA%\Programs\DockerDesktop\Docker Desktop.exe`; it was started from there today). Then `make dev` (API :8000, web :3000, worker). Without the worker `/health` says `"worker":"offline"` and no job runs.
`make` is not on this machine's PATH; the equivalent commands are in the Makefile. Real sign-in needs the owner's Clerk account.

## 4. Test results (exact)

| Check | Command | Result | When |
| --- | --- | --- | --- |
| API suite | `uv run pytest -q -p no:cacheprovider` (`apps/api`) | **6,221 passed, 25 skipped, 0 failed, 0 errors, exit 0**, 28 min 59 s, no warnings line (`var/pytest-2026-11-03-final.log`) | today 20:14-20:43, before section 0 |
| Web suite | `pnpm test` (`apps/web`) | **37 files, 358 passed, 0 failed** (42 s, idle machine; the earlier 14 timeouts were machine contention and the same suite passed unchanged) | today 20:14, before section 0 |
| Ruff / format | `uv run ruff check .`; `ruff format --check .` | all checks passed; 429 files already formatted | today, before section 0 |
| Mypy | `uv run mypy src` | no issues in 176 source files | today, before section 0 |
| API contract | `uv run python scripts/export_openapi.py --check` | up to date before section 0; **out of date after it** | today |
| TypeScript / ESLint | `pnpm exec tsc --noEmit`; `pnpm exec eslint .` | clean; clean (re-run after section 0: `tsc` clean, `eslint components/app-shell` clean) | today |
| Production build | `pnpm build` | succeeded (`var/web-build-2026-11-03.log`) | today, before section 0 |
| Prettier | `prettier --check app lib components` | 8 files warn and were deliberately left alone: 6 are CRLF-only in the working tree (index is LF); 2 (`components/workspace/target-over-limit.tsx`, `components/wizard/create-project-wizard.test.tsx`) are older style differences | today |
| Re-run after section 0 | `vitest run components/app-shell` | 4 passed, **1 failed** (timeout; consequence of the removed nav entry, not a regression in this session's work) | today 21:2x |

## 5. Blocker A: topic coverage attribution **[today]**

`tests/test_topic_coverage_attribution.py`: 7 of 7 passed: `test_credit_score_is_not_covered_by_statements_about_loan_applications_and_loan_types`, `test_a_definition_narrated_under_another_heading_covers_the_topic_it_defines`,
`test_hybrid_funds_narrated_under_three_other_headings_is_not_reported_omitted`, `test_a_statement_about_a_sub_topic_under_its_parents_heading_is_not_off_topic`,
`test_a_topic_whose_title_is_only_the_lessons_subject_does_not_absorb_other_topics_claims`, `test_a_claim_about_no_topic_still_counts_for_the_topic_it_was_extracted_for`, and
`test_one_shared_word_does_not_move_a_statement_away_from_the_topic_it_was_extracted_for` (the "invest" false positive: a Diversification statement is not moved to "Costs of investing" on one shared stem).
The first three still prove genuine omissions and genuine off-topic passages are reported, so the logic was narrowed, not disabled. The 586 alignment/coverage/dedupe tests passed on 2026-11-01 **[earlier]** and the full suite above includes them.

## 6. Blocker B: neighbouring-sentence splice **[today]**

`tests/test_domain_claim_attribution.py` (22 collected cases) and `tests/test_claim_backing.py` (4): **26 of 26 passed** (33 with Blocker A, `var/blocker-regression-2026-11-03.txt`). They cover the two Mode C exit-load splices, the percentage claim not rescued by words every sentence shares,
a property of one planet given to another, pronoun-opening and sequence-continuing sentences belonging to the sentence before them, a summary naming its topic not being a splice, heading lines not read as sentences, possessive/plural normalisation,
and a stored spliced claim being left out of a script while an unsourced claim is never filtered. **Limitation stands: narration embellishment** (writer-added explanatory words) cannot be separated from fair paraphrase by lexical rules (1,042 sentences, 453 flagged, genuine and fair overlap, `docs/blocker-b-investigation-2026-10-31.md` section 7). No rule and no second judge was added. Grounding is **not** claimed to be fully reliable.

## 7. Video technical verification **[today]** (technical only; nobody has listened or watched)

| Video | SHA-256 (matches record) | Probe | Decode / black / silence >= 3 s | Branding (5 frames) |
| --- | --- | --- | --- | --- |
| `modeA-enIN-final.mp4` | `a40ea2e0c0ac...` | H.264 High 3.1, 1280x720, 30 fps; AAC-LC 22,050 Hz mono; 149.533 / 149.542 s | none / 0 / none; mean -17.0 dB, peak -0.1 dB | logo diff 2.39-2.43, footer 2.31-2.38: pass |
| `modeB-keywords-v2.mp4` | `6a9c895e481f...` | same; 130.800 / 130.800 s | none / 0 / none; -17.5 / -0.0 dB | 2.34-2.37 / 2.34-2.39: pass |
| `modeC-both-v2.mp4` | `2233446a4bf3...` | same; 184.267 / 184.283 s | none / 0 / none; -16.8 / 0.0 dB | 2.04-2.46 / 2.21-2.36: pass |

Files were only read. The Mode A diagram frame (`modeA-enIN-frames/A2_hierarchy_in_final_script.png`) was looked at today but was **saved earlier**, so it is supporting evidence, not a new capture. Frames `A_36.png` and `C_100.png` (title-style slides with topic badge, logo and footer) were extracted today to the session scratchpad.
Peaks at 0 dB mean loud syllables reach full scale. **[owner]** Listening and watching approval is **pending**: pronunciation, clarity, accuracy, sync, repeated or missing sentences, visual relevance, pauses (`docs/owner-review-checklist-2026-10-31.md`).

## 8. Authentication and security

**Code-level [today]:** `/sign-up` shows "Access is by invitation" and no form without a `__clerk_ticket` (curl on the normal web build; with a ticket the notice is absent); the landing page offers "Sign in", not "Get started"; protected pages (`/dashboard`, `/projects/new`, `/admin/training`, `/learn`) answer a browser-style request with 307 to
`/sign-in?redirect_url=...` (a bare non-browser request gets Clerk's 404, by design); the API returns **401** without a token and with an invalid token on `/v1/projects`, `/v1/admin/invitations` and a POST; on the QA stack: missing `Idempotency-Key` 422, unknown body field 422, unowned project 404, employee on an administrator route 403 (documented rule: administrator routes are 403, project routes 404), video route 401 without a token, 206 for a range, 416 past the end.
`scripts/check_clerk.py` passes: the API and web use the same Clerk instance, JWKS reachable, **both keys are test-mode keys on a development instance** (so nothing here describes production security).
**Weakness worth knowing:** the page lets any non-empty `__clerk_ticket` through to Clerk's form; the web app cannot validate the ticket, Clerk does. It is a convenience gate, not the control.
**The controls that matter are not all verified.** The API's `not_invited` rule is tested (suite) **[today via suite]**. **[owner]** Clerk dashboard: set sign-up to **Restricted**, attempt a direct registration without an invitation and confirm it is rejected, confirm an invited registration still works, and run the real-browser steps 1-10 in `docs/clerk-verification-guide-2026-10-31.md`.
**Employee-only security is not established** until that is done. This session did not sign in, mint a token or change any Clerk setting (the repository's `dev_clerk_token.py` would create a real session on the external Clerk instance and was deliberately not run).

## 9. End-to-end workflow

| Item | Result |
| --- | --- |
| Postgres, Redis, MinIO | healthy after Docker Desktop was started **[today]** |
| Normal API :8000 | `/health` ok for database, redis and storage; no errors in `var/normal_api_2026-11-03.log` |
| Normal web :3000 | production build served (`next start`); public routes 200; logs clean |
| Normal worker | started with `python -m edutoon.worker`; `/health` changed from `"worker":"offline"` to `"ok"`; log clean; **the normal worker has not processed a job today** |
| Authenticated use of the **normal** app | **not done**: needs the owner's real Clerk sign-in **[owner]** |
| Generation, playback, download | done on the **QA stack** (stand-in sign-in, QA database `edutoon_qa`, QA API on :8011 because :8001 was already held by a `uvicorn --reload --port 8001` process this session did not start). Mode: keywords "Emergency fund; Inflation", target 60 s, `--out var/review/closure-2026-11-03` |

QA-stack run **[today]** (project `01a1a1fc-83f9-757c-82a2-1a37fd825376`): topics 45 s; claims 16 (all `general_knowledge`) 30 s; script 13 min 48 s; narration 27 s; storyboard 7 min 42 s; render 42 s; about 24 min in total on the 4 GB local GPU. Coverage complete (2 of 2 topics full).
Output `closure-keywords.mp4`: 2,021,017 bytes, SHA-256 `062a5568bcbf...`, H.264 High 3.1 1280x720 30 fps + AAC-LC 22,050 Hz mono, 62.667 / 62.680 s, clean decode, 0 black spans, no silence of 3 s or more, logo and footer pass at 5 frames (2.07-2.41).
A fresh authenticated download of the stream is byte-identical to the stored file; Range returns 206, past-the-end 416, no token 401. In the browser pane (QA web :3001) the video page loaded the player (62.68 s, 1280x720, readyState 4, no media error), played, seeked to 41.4 s and paused, and offers "Download MP4".
The "UI QA mode" banner is shown in that environment, which is why it is not the demonstration environment. Wizard validation messages ("Give your project a name.", "Choose a PDF to upload.") were last exercised on 2026-11-01 **[earlier]**; input limits are covered by the suite.

## 10. Known limitations and unresolved risks

- Narration embellishment (section 6); grounding is not fully reliable; the judges are free local 7B models.
- Nobody has listened to the narration or watched the videos; the Indian-English voice was approved on a sample only.
- Real Clerk sign-in, Restricted sign-up and invitation email are unverified.
- The normal app has not been used authenticated today; the worker has not run a normal-environment job.
- Voice licensing and training-data provenance unresolved (section 11); H.264/AAC patents not assessed.
- Scripts take 14-30+ minutes locally; the machine must stay awake. No lip-synced presenter (not implemented). Diagrams are few.
- 22 of 40 topics of a 46-page PDF cannot fit one 10-minute video (omissions are disclosed in the coverage report).
- The working tree is being edited by someone else (section 0); contract and one web test are currently out of step.
- **`apps/web/public/qa-voice-samples/` is under Next's `public/` folder, which is served statically: if it were ever committed and built, the two voice WAVs would be downloadable from the site.** Keep it out of Git.
- Background processes left running by this session (the permission classifier refused to let it stop them): QA API :8011, QA web :3001, QA worker, and the normal API :8000, web :3000 and worker. A `uvicorn --reload --port 8001` process (not started by this session) also runs.

## 11. Licensing and provenance (no legal clearance; full text in `docs/licensing-review-2026-10-31.md`, "Consolidated assessment, 2026-11-03")

Artefact licences **[today]**: Piper GPL-3.0-or-later; voice model file `en_IN-navgurukul_spicor-medium` AGPL-3.0 (model-card field); `en_GB-cori-medium` repository tag MIT with LibriVox public-domain data per its card; FFmpeg 9.0.2 GPL-3.0 build with libx264/libx265, no non-free parts.
**Training-data rights of the Indian-English voice are unknown.** The AGPL-3.0 licence of the file does not establish the rights in the speech data used to train or fine-tune it; the card names no dataset or data licence; the file name and the `ljspeech` tag are labels, not licences.
H.264/AAC patent terms were not obtained. Owner decision record (three outcomes) is in the licensing document and is **blank**. Voice WAV samples are not in Git. A statement in `apps/api/README.md` and in the approval pack was corrected today.

## 12. Git repository state **[today, read-only]**

Branch `feat/pasted-text-source`, HEAD `4ab1d5c`. Against local `origin/master`: **9 ahead, 1 behind** (the merge commit `d35f65e`, "Merge pull request #2"); against `origin/feat/pasted-text-source`: 0 behind, 9 ahead. Remote refs are as of the last fetch (no fetch was run). Nothing pushed.
Tracked, modified: this session's `apps/api/README.md` (one sentence), `docs/indian-voice-approval-pack-2026-10-31.md`, `docs/licensing-review-2026-10-31.md`, `docs/final-technical-report-2026-11-03.md` (new, untracked until added) and `docs/master-checklist.md`; **not this session's**: the files named in section 0 (plus, later, two test files and `packages/contracts/openapi.json`).
Untracked: `Claude outputs/` (6 WAV voice samples, 8.0 MB), `apps/web/public/` (2 WAV + `index.html`, 1.7 MB). `apps/web/next-env.d.ts` is currently unmodified (running the QA dev server restored its committed path; a build flips it to `.next`).
Ignored and sensitive (never to be committed): `apps/api/.env`, `apps/web/.env.local`, `.claude/scheduled_tasks.lock`; ignored artefacts: `apps/api/var/` (804 MB: logs, videos, voice models), `.next*`, caches, `*.tsbuildinfo`. The tracked `.env.example` files contain placeholders only.

## 13. Proposed commit plan (not executed; needs explicit approval)

1. **Candidates, this session's documentation:** `docs/licensing-review-2026-10-31.md`, `docs/indian-voice-approval-pack-2026-10-31.md`, `apps/api/README.md` (one sentence; Git will warn about CRLF), `docs/final-technical-report-2026-11-03.md`, `docs/master-checklist.md`. These touch licensing *text* only; the owner should read the licensing wording before it is committed.
2. **Hold until their author confirms and the suites are re-run:** `.env.example`, `apps/api/src/edutoon/api/schemas/topics.py`, `apps/api/src/edutoon/core/config.py`, `apps/api/tests/test_topics_api.py`, `apps/web/components/wizard/wizard-model.ts`, `apps/web/components/app-shell/app-shell.tsx`; these also need `make contracts` (`packages/contracts`) and a fix or update of the failing app-shell test.
3. **Generated, do not commit:** `apps/web/next-env.d.ts` flips, `*.tsbuildinfo`, `.next*`, everything under `apps/api/var/`.
4. **Voice samples, do not commit** (licensing decision pending; the `public/` one would also be served): `Claude outputs/*.wav`, `apps/web/public/qa-voice-samples/*`.
5. **Sensitive, never commit:** `apps/api/.env`, `apps/web/.env.local`.
Suggested split once approved: one commit for group 1 (documentation), a separate one for group 2 after verification. No push without a separate instruction.

## 14. HR demonstration

**Part 1, the three finished videos** (play them from the files, not from a database): `apps/api/var/review/acceptance/modeA-enIN-final.mp4`, `modeB-keywords-v2.mp4`, `modeC-both-v2.mp4` (hashes above). A = PDF with Indian-English narration, B = keywords (labelled general-knowledge lesson), C = PDF + keywords.
Say plainly: sources are checked sentence by sentence by a free local model, which is not perfect; no presenter character; diagrams are occasional; the Indian-English voice is for internal use pending a licensing decision.
**Part 2, optional live run** in the **normal** app: start Docker, then `make dev` (API, web, worker); sign in with the owner's Clerk account; create a project in "keywords" mode with two keywords and a 1-minute target; expect about 25 minutes on this machine, so start it well before the meeting and show the finished result.
Conditions: owner has done Clerk steps 1-10 and Restricted sign-up; owner has listened to the videos; the machine stays awake; no developer-only steps in front of the audience. Do not copy QA projects into the normal database and do not present the QA environment (it shows a "UI QA mode" banner).
**Technically ready, with conditions:** yes for showing the three videos; the live path is verified on the QA stack but not signed in on the normal app. Not a legal or deployment approval.

## 15. Owner-pending actions

1. Clerk dashboard: Restricted sign-up; direct-registration test; invited registration test; real-browser steps 1-10.
2. Listen to and watch the three videos; record the verdict (`docs/owner-review-checklist-2026-10-31.md`, section 4).
3. Licensing decision (record in the licensing document): internal-use-only, hold for legal review, or replacement; training-data rights; H.264/AAC counsel.
4. Decide about the unreviewed working-tree edits (section 0) and approve any commit.
5. Stop the leftover background processes if not wanted.

## 16. Deployment restrictions

No AWS resource was created or planned in this session and AWS deployment remains **unauthorised and out of scope** until HR/company feedback and the owner's explicit approval. No paid service was used; no secret was printed.
