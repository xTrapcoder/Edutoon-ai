# Deployment readiness - final submission pass (6 December 2026)

Status labels, and only these: **PASS** (verified directly, evidence given), **FAIL** (executed and failed),
**NOT VERIFIED** (not tested or insufficient evidence), **BLOCKED** (needs external access or a human),
**IN PROGRESS** (a test is genuinely running). "Current build" means source identical to `196cdda`/`f5eeb0e`:
`git diff f5eeb0e HEAD -- apps packages scripts` is empty and `git status` shows no modified source file.
*Historical* evidence is older or from a different build and is never counted as current.
Last updated 6 December 19:30 (third pass of the day: post-generation verification of the user's own browser run; earlier
passes ran 16:44-17:30 and about 18:00-18:35).

## 1. Executive summary

- **Academic submission: ready.** The stack starts by itself after a Windows restart; the user generated a project in the
  browser with Claude Code closed (section 4) and it produced a valid 1280x720 MP4 whose database record, stored file
  and probe all agree (section 13A); the user watched and listened to it and approved its presentation (section 5); all
  four source modes have a successful end-to-end run on the current source; the targeted tests pass; every item that
  could not be proven is labelled below, not hidden.
- **Company deployment: not independently verified.** Four items need a person or the company and are BLOCKED:
  the company-laptop run, real Clerk sign-in (and invitation email), an independent backup destination, and the
  licensing/patent decisions. One further item is not done: nobody has approved the **accuracy** of any video's content
  (section 5). Nothing here claims company-wide production readiness.
- This pass changed only this document and the presentation-review record in it. No source code, database row, bucket
  object, backup or job was changed or created; the database was read, the MP4 was copied out of storage read-only to a
  scratch folder outside the repository. Nothing was committed or pushed.

## 2. Academic submission readiness

| Item | Status |
| --- | --- |
| Working demonstration from a clean browser session to a playable MP4 | PASS (sections 4, 13A) |
| Generation run by the user in the browser, Claude Code closed | PASS (sections 4, 13A) |
| Presentation (quality, audio, language, overall) approved by a person | PASS - the user's approval, 6 Dec (section 5) |
| All four modes demonstrable | PASS (section 3) |
| Runtime survives a Windows restart | PASS (section 11) |
| Automated tests | PASS (section 12) |
| Known defects disclosed | PASS (section 14) |
| Content accuracy approved by a person | NOT VERIFIED - the user's approval did not cover accuracy (sections 5, 6) |

Suggested demo: the review folder in section 5 (video, narration text, source text side by side), and the
renewable-energy limitation in section 6 stated openly as an example of why the script-approval step exists.

## 3. Four workflow verification

| Workflow | Input and path | Current-build end-to-end evidence | Status |
| --- | --- | --- | --- |
| PDF Only | PDF (OCR if scanned) -> evidence -> topics -> claims -> script -> narration -> storyboard -> render | `edutoon`, project `01a24a56-c275-7512-8619-57bed4082eb9`, 6 Dec 13:22-15:37 IST; render record: high 1280x720 30 fps, 300,396 ms, 10,377,558 B, `pillow-ffmpeg/8+zuari-ed47c275`; probed and decoded clean in the first pass | **PASS** |
| PDF + Keywords | PDF plus keywords of at most 6 words | `edutoon_handover`, `FINAL-RUN ... pdf+keywords bridges`, 6 Dec 11:48-12:13 IST; render record high 1280x720, 136,441 ms, 4,519,824 B; 7 jobs succeeded. Content PARTIAL (one unsupported causal claim, `final-validation-2026-12-06.md` 12A) | **PASS** (pipeline) |
| Keywords Only | Keywords -> labelled general-knowledge lesson (6 jobs, no evidence job) | `edutoon_handover`, `FINAL-RUN ... keywords only` (110,210 ms, 3,495,948 B) and `... water cycle` (112,286 ms, 3,557,885 B), 6 Dec 12:17-12:55 IST, current renderer. The `edutoon` project "ML" (16 Nov, Preview) is historical. Content is general knowledge, not source-checked | **PASS** (pipeline) |
| Pasted Text | Paste 300-200,000 characters (`source_type: text`) -> same chain as PDF | `edutoon`, project `01a24b12-e7a3-7a83-a65e-6d81e817635a`, 6 Dec 16:47-17:22 IST, through the web UI; 7 jobs, attempt 1 each (section 13) | **PASS** |

Regression: the targeted suites that cover each mode's wizard, API and scope rules pass (section 12). Mode runs 2 and 3 were
made by earlier sessions through a test driver, and every script `approved` status in non-independent runs was set by the
driver, not a reviewer. The UI path was clicked live today only for Pasted Text; for the other three modes it is
covered by tests, not by a fresh click-through (NOT VERIFIED in the browser today).

## 4. Claude-free browser test

**PASS (with the limits stated below).** The user ran the whole chain in the browser at `http://localhost:3000` with Claude Code
closed; this pass then verified the result from the database, process list and storage (details and ids: section 13A).

| Check | Result |
| --- | --- |
| Project | `01a24b78-e71d-7d4f-9657-77e102e2abdf`, "SVVT Lab File 3 6", PDF Only, English (India), horizontal, target 4:00; owner is the existing local-workspace administrator account. The user chose their own 4-page PDF (`SVVT_Lab_File-3-6.pdf`, 128,645 B), not the suggested `human_heart.pdf`; its SHA-256 equals the stored upload's `checksum_sha256` |
| Job chain | PASS: 8 jobs (build_evidence, extract_topics, extract_claims x2, generate_script, synthesise_voice, generate_storyboard, render_video), **all `succeeded`, attempt 1 of 3, no error text**; 0 failed, queued or running jobs for the project or in `edutoon` afterwards |
| Second `extract_claims` | a user click (own audit row and idempotency key) 17 s after the first finished; it found all 5 topics already done, made 0 provider calls and ended in 0.07 s. Harmless, recorded for completeness |
| Driven by the web UI | PASS: 13 audit-log rows for the run, all `actor_type = user`: topics extraction, 5 topic updates (acceptances), claims x2, script generation, **script approval**, narration, storyboard, render, spanning 13:09:09-13:38:28 UTC (18:39-19:08 IST) with the user's normal request path |
| No hand-started worker | PASS: `.run\pids.json` (api 15492, worker1 9088, worker2 5604, web 14892) is unchanged since 16:34 and its ids are the live `uv` -> `python` chains, all created 16:34:07-16:34:09, **before** the project existed (18:39); there is no other worker, API or `edutoon.worker` process; Windows booted 16:30:28; `/health` reports `worker: ok` |
| What this cannot prove | that Claude Code was closed during the run is the user's statement; the evidence above shows only that no worker was started by hand and that every step arrived as an authenticated-session web request |
| Script approval | clicked by the user in the web UI (`script.approved`, 13:28:27 UTC), not by a driver, so unlike the other runs in this document this one is independent |

## 5. Human video review

**Presentation: PASS - approved by the user (6 December 2026, after this run).** The user's statement, in their words: they
"personally watched and listened to the generated MP4" and approve its "video quality, audio, language and overall
presentation". The reviewer is the user, who watched the video themself; Claude Code did not watch or listen to it and
records this on the strength of that statement only.

Reviewed video: project `01a24b78-e71d-7d4f-9657-77e102e2abdf`, `horizontal-high.mp4`, 164.6 s, SHA-256
`16b39eea39f973fc8e78bccc4d44e2a4cfcb539a4d1effa6f5d28bc1fafee61f` (section 13A).

| # | Question | Answer (reviewer) |
| --- | --- | --- |
| 1 | Plays from beginning to end | PASS (covered by the user's approval of the video as a whole) |
| 2 | Visuals relevant to the narration | PASS (overall presentation) |
| 3 | Narration clear and understandable | PASS (audio) |
| 4 | Language fluent and appropriate (en-IN uses a labelled British-English substitute voice) | PASS (language) |
| 5 | Audio free from clipping, distortion, unexpected silence | PASS (audio; measured peak -1.4 dB, no silence over 1.2 s, section 13A) |
| 6 | Matches selected shape and quality (horizontal 16:9, Final 1280x720) | PASS (also measured, section 13A) |
| 7 | Explanation represents the source accurately | **NOT RECORDED** - the approval did not mention accuracy |
| 8 | Important facts omitted or wrong | **NOT RECORDED** - same |

The per-row answers are the user's single overall approval applied to the questions it names; the user did not fill the table
row by row. **Accuracy approval is still open** for this video and for every other video: a person who knows the subject
must compare the narration with the source. Machine evidence for this video, which is not that approval: all 21 claims
its script cites are `supported` (of the project's 37 claims, 28 are supported, 6 partially supported and 3 unsupported; the 9
that are not fully supported are not cited by the script); script 312 words in 19 segments over 5 topics. The earlier review folder
(`apps/api/var/review/final-pass-2026-12-06/`, the renewable-energy video, 112 s) was **not** reviewed by anyone and stays
NOT VERIFIED; the qualifier problem in section 6 concerns that project's claims and was not re-examined for this one.

## 6. Content accuracy findings

**Recurring "solar panels work on cloudy days" distortion - investigated, not fixed.**

| Layer | Text |
| --- | --- |
| Source | "Solar panels work best in bright sunshine, but they still produce some power on cloudy days." |
| Extracted claims (all marked `supported`, same project) | (a) "Solar panels produce electricity most efficiently in bright sunshine." (b) "Solar panels can still generate some power on cloudy days." (c) **"Solar panels produce electricity even on cloudy days."** |
| Script section 1 (cites claim c) | "Solar panels produce electricity even on cloudy days." - overstated |
| Script section 4 (cites a and b) | "Solar panels work best in bright sunshine but can still generate power on cloudy days." - faithful |

**Cause: claim extraction plus a lenient claim judge, not the script writer.** Claim (c) drops "some" and the "best in
bright sunshine" contrast; the 7B judge marked it supported, and its own rationale quotes the source's "still produce some
power", so the lost qualifier was visible and accepted. The script writer reproduced a claim it was given; the sentence check
also passes it because the claim is "verified". The earlier candidate's "work well even on cloudy days" is the same family.

**Why no code change was made.** The only fix is a rule that a claim must keep the qualifiers ("some", "best", "most", "can",
"usually") of its source. That is a new grounding rule over every claim in every project: it would also reject legitimate
paraphrases, cannot be validated against a real corpus before submission, and the 7,148-test baseline would need a full
rerun. That is not "smallest possible, low-risk". It stays a **KNOWN LIMITATION**, with a procedure instead:
before approving any script, read each section's cited claims; here, delete or reword section 1's second sentence's claim
(or write the script again and check that section). Related, same cause: "Most large turbines have three blades" became "Wind
turbines are ... with three blades".

Other findings from reading today's narration against the source (one reader, not approval): sections 2-17 are consistent with
the source; omitted: inverter and DC/AC, calm weather and storm switch-off, closing summary; "converting wind energy into
mechanical energy" is a paraphrase. Of 30 claims checked, 20 were supported; one sentence was removed by the judge; 17 sections,
228 words, 25 scenes.

## 7. Company laptop testing

**BLOCKED - COMPANY LAPTOP ACCESS REQUIRED.** No company laptop is reachable from this session and nothing was installed or
changed on any other machine. Acceptance checklist for the company (evidence to return in brackets):
1. `powershell -ExecutionPolicy Bypass -File scripts\check-laptop.ps1`, no FAIL [its output].
2. Install per `docs/handover/install.md`; company database, Redis and storage passwords set [screenshot of `/health`].
3. `AUTH_MODE=clerk`, `ENVIRONMENT=production`, real Clerk keys [sign-in screenshots].
4. Sign in as an invited employee and as an administrator; a signed-out visit is refused [results].
5. One full PDF generation to a Final MP4, played in the browser [project title, MP4 file].
6. Restart Windows once; stack returns by itself with `worker: ok` [`.run\start-edutoon.log`].
7. Backup to company storage off the laptop's disk [backup folder listing and verification output].

## 8. Authentication and Clerk status

| Item | Status | Evidence |
| --- | --- | --- |
| What exists | PASS (inspected) | Clerk integration in `apps/web` (`middleware.ts`, `/sign-in`, `/sign-up`, `lib/auth`); API routes `/v1/auth/me`, `/v1/auth/anonymous`, `/v1/admin/users`, `/v1/admin/invitations` (+ revoke); role policy on every route; invitation provider in `providers/clerk.py`. Logout is Clerk's; the API has no logout route (stateless tokens). |
| Missing credential -> 401 | PASS | live: `/v1/projects`, `/v1/admin/users`, `/v1/training/courses`, `/v1/limits` -> 401 "Missing Authorization header." |
| Invalid token -> 401 | PASS | live (18:3x): `/v1/auth/me` and `/v1/projects` with a bogus bearer token -> 401 "Invalid or expired authentication token." |
| Protected frontend routes | PASS in code and tests (`middleware.ts`, `lib/auth` tests, 138 web tests); **live behaviour is the anonymous-mode one**: `/projects` 200, `/sign-in` 307 to `/dashboard`, because the running instance uses `AUTH_MODE=anonymous` |
| Role, ownership and suspended-user rules | PASS | `test_route_policies`, `test_roles_domain`, `test_auth`, `test_anonymous_access`, `test_local_workspace` (in the 244 passed, section 12) |
| Invitation flow | PASS with the provider call replaced (`test_clerk_invitations_provider`); real email **BLOCKED**: the API has no `CLERK_SECRET_KEY` |
| Real company sign-in | **BLOCKED** | Missing company inputs: the company's Clerk instance (publishable and secret keys, allowed domains), one invited test employee account and one administrator account, and an owner to confirm the first-administrator address. |
| Licence-validation feature | **does not exist** | A search of `apps/` finds none; "licence" in the code concerns the TTS voice. Nothing was invented or modified. |

## 9. Licence inventory and company approval

Source: `docs/licensing-review-2026-10-31.md` (consolidated 2026-11-03), `docs/licensing-and-credentials.md`; re-read today from
the installed software where possible. **Evidence, not legal advice; no clearance is claimed.**

| Component | Declared licence | Re-checked today | Where the licence text/notice is |
| --- | --- | --- | --- |
| Piper engine `piper-tts` 1.8.0 | GPL-3.0-or-later | PASS: package metadata | upstream `OHF-Voice/piper1-gpl` `COPYING` |
| Voice `en_IN-navgurukul_spicor-medium` | AGPL-3.0 (model card); training-data licence unknown | not rechecked | Hugging Face card, `navgurukul-ai-labs/text-to-speech-en-IN-piper` |
| Voice `en_GB-cori-medium` (fallback) | repository tag MIT; recordings described as public domain | not rechecked | `rhasspy/piper-voices` model card |
| FFmpeg 9.0.2 (Gyan full build) | GPL-3.0 as built (`--enable-gpl --enable-version3`, libx264) | PASS: `ffmpeg -version` today | build page / `ffmpeg -L` |
| x264 | GPL-2.0-or-later (commercial licence available) | not rechecked upstream | x264 project |
| AAC (built-in encoder) and H.264 | codec patent pools are a separate question from code licences | not obtainable here | counsel |
| qwen2.5:7b-instruct, bge-m3 | Apache-2.0, MIT (per Ollama licence files) | not rechecked | Ollama model licence files |
| Pillow, ONNX Runtime, RapidOCR, pypdf, pypdfium2, Noto fonts | MIT-CMU, MIT, Apache-2.0, BSD, OFL-1.1 | not rechecked | package metadata; `OFL.txt` with fonts |

**Company approval: BLOCKED (company/legal decision).** Open questions: AGPL voice for internal use or replace it; whether
the product ever leaves the company's own server; H.264/AAC patent position; which FFmpeg build ships; the voice's training-data
rights. For internal one-company use the earlier review reads no distribution event occurring; that is its stated least-risk
reading, not a clearance.

## 10. Independent backup verification

| Check | Result |
| --- | --- |
| Locations | `C:\Users\durge\edutoon-backups\`: `edutoon-backup-20261206-031120` (3.02 GB), `edutoon-backup-20261205-231918`, `edutoon-backup-20261205-220931`, `git-bundle-20261206-113548`, plus older loose dumps (4 Nov) and unencrypted `api.env.*.bak` copies; one personal-OneDrive safety copy `C:\Users\durge\OneDrive\edutoon-safety-2026-12-05` |
| Git bundles | PASS: `git bundle verify` okay for `source.bundle` and `edutoon-all-branches-20261206-113548.bundle` |
| Manifest checksums | **PASS: all 11,781 entries of `SHA256SUMS-complete.txt` re-hashed with SHA-256 today: 11,781 matched, 0 missing, 0 mismatched** (25 s; earlier pass sampled 300) |
| Database dumps | PASS (catalogue read, read-only): `edutoon`, `edutoon_handover`, `edutoon_qa`, `edutoon_audit_render` each 229 TOC entries; one migration-test dump 229/227; the `postgres` dump and one migration-test dump list 0 entries (empty databases; not meaningful). The 03:11 session additionally restored the four application databases into a throwaway container (historical; not repeated; a restore was not performed today) |
| Timestamps | **stale**: newest full backup 03:11; it predates commit `f5eeb0e`, the three mode runs and both of today's generation runs. Project `01a24b12` and its video are in no backup |
| Independent destination available | **No.** One internal disk (`NVMe BC711 512 GB`, `C:` 54.7 GB free), no external or second disk, no network drive mapped. The OneDrive folder is a personal cloud account: not an authorised company destination, and the data is company data, so nothing was copied there |
| New backup created | none. A copy on `C:` would not be independent and was not made or labelled as one |

**Independent backup: BLOCKED - INDEPENDENT BACKUP DESTINATION REQUIRED.** Company requirement: an authorised destination on
different physical media (encrypted external drive or company file server/object storage), enough for about 3.5 GB plus
growth, with a passphrase held by the company; then `scripts\backup-edutoon.ps1` run with no job active, the manifest
re-hashed on the destination, and the secrets files copied only encrypted. Keep the existing backups until that exists.

## 11. Startup and runtime verification

| Check | Result (6 Dec, 16:44-18:35) |
| --- | --- |
| Restart | PASS: `LastBootUpTime` 16:30:28 (a real restart) |
| Scheduled task `EduToon AI - start stack at logon` | PASS: Ready, last run 16:32:23, result 0 |
| Startup log | PASS: `.run\start-edutoon.log` shows migrations, `started api / worker1 / worker2 / web`, "API OK / Web OK" |
| API, web, Postgres, Redis, MinIO | PASS: `/health` all ok incl. `worker: ok` (rechecked 18:31); web 200; three containers healthy |
| Workers and duplicate prevention | PASS: exactly worker1 and worker2 (each a `uv` -> `python` chain), one API, one web; `.run\pids.json` ids match the live processes; no handover worker or API running |
| Queue health | PASS: 0 queued/running in `edutoon`; 0 failed in the last day; the orphaned `generate_script` in `edutoon_handover` (since 5 Dec 22:00) and `extract_claims` in `edutoon_qa` (since 4 Nov) are pre-existing, unserved and untouched |
| Logs | PASS: worker error logs 0 error lines; `api.log.err` only a harmless Windows `ConnectionResetError` from clients closing sockets |
| Slow-Docker cold start | NOT VERIFIED (script waits up to 3 min; not provoked) |
| Script changes | preserved: `scripts/start-edutoon.ps1`, `scripts/stop-edutoon.ps1` remain uncommitted as found; no new startup mechanism |

## 12. Regression test results

| Suite | Result | Currency |
| --- | --- | --- |
| Backend targeted (auth, anonymous, Clerk, route policies, roles, local workspace, session, scope, pasted text, keyword modes, word limit) | **PASS: 244 passed, 0 failed**, 42.7 s, 16:45 | run today |
| Web targeted (`lib/auth`, wizard, workflow) | **PASS: 138 passed, 11 files**, 16:46 | run today |
| Full backend 7,148 passed / 26 skipped / 2 expected failures; web 526 passed; mypy 190 files clean; ruff clean; API contract | PASS | **historical** (6 Dec 02:36-02:58); not rerun because no code changed since (`git diff f5eeb0e HEAD -- apps packages scripts` empty). The commit itself was not retested from a clean checkout; 12 files changed line endings when committed |
| After this pass | no code changed, so no further regression run was needed | |

Logs: `apps/api/var/evidence-2026-12-06/final-pass-targeted-backend.log` and `...final-pass-targeted-web.log`. The tests use model
stand-ins; they say nothing about model quality.

## 13. Actual MP4 validation evidence (today's run)

Project `01a24b12-e7a3-7a83-a65e-6d81e817635a`, run through the normal web UI by Claude Code (**not independent**; script approval clicked by the driver).

| Job | Id | UTC | Run time |
| --- | --- | --- | --- |
| build_evidence | `01a24b12-e89b-7f53-a722-ee4473592e29` | 11:17:41-11:17:46 | 5 s |
| extract_topics | `01a24b13-7e51-7be7-8c5c-3c217829bb5e` | 11:18:19-11:19:15 | 56 s |
| extract_claims | `01a24b18-c349-7112-b4ee-4bea34a13818` | 11:24:04-11:27:50 | 3 min 46 s |
| generate_script | `01a24b1d-de67-7f37-8446-2b4fa0422201` | 11:29:38-11:36:34 | 6 min 56 s |
| synthesise_voice | `01a24b27-8a0a-720c-8d26-b6b320d6d745` | 11:40:13-11:40:36 | 23 s |
| generate_storyboard | `01a24b28-6cd9-7051-97c7-02536cbb7548` | 11:41:10-11:48:31 | 7 min 21 s |
| render_video | `01a24b32-3de9-7b12-b788-874771021afa` | 11:51:54-11:52:51 | 57 s |

All `succeeded`, attempt 1; about 20 min compute, 35 min wall. Output record `01a24b33-1fd3-7fba-a33a-36bdd8641e2e`, bucket
`edutoon-outputs`, key `projects/01a24b12-.../renders/01a24b1d-de60-73f7-95e9-108a4ed9e01a/horizontal-high.mp4`, renderer
`pillow-ffmpeg/8+zuari-ed47c275`.

| Check | Result |
| --- | --- |
| Download via `GET .../scripts/{id}/render/video?orientation=horizontal&quality=high` | PASS: HTTP 200 `video/mp4`, `Accept-Ranges: bytes`, 3,454,989 bytes = database `byte_size` |
| Container, codecs | PASS: MP4 `faststart`; H.264 High level 3.1 yuv420p; AAC-LC mono 22.05 kHz |
| Resolution, frame rate, frames | PASS: 1280x720, constant 30 fps, 3,372 frames = 112.40 s |
| Duration, sync | PASS: video 112.400 s, audio 112.394 s (6 ms apart); 6.3 % under the 120 s target |
| Full decode | PASS: `ffmpeg -v error -i file -f null -` printed nothing, exit 0 |
| Audio levels, gaps | PASS: mean -16.8 dB, peak -1.4 dB (0.1 dB above the -1.5 dBFS design target, within `volumedetect` resolution); no silence over 1.2 s, no black stretch over 0.8 s |
| Browser playback and seeking | PASS: loaded (112.4 s, 1280x720), seeked to 60 s, advanced to 62.46 s, no media error |
| Watching/listening | NOT VERIFIED (section 5) |

Evidence of how the pipeline ran: no worker was started by hand (`.run\pids.json` unchanged, started 16:34; workers
predate the run), no row edited, no retry.

## 13A. The user's own browser run: MP4 matched to its database record (verified 19:15-19:30)

Project `01a24b78-e71d-7d4f-9657-77e102e2abdf` (section 4). Times below are UTC on 6 Dec (IST = UTC + 5:30).

| Job | Id | Started - finished | Run time |
| --- | --- | --- | --- |
| build_evidence | `01a24b78-e8a6-770a-b060-bb94f6bc8e29` | 13:09:06 - 13:09:14 | 8 s |
| extract_topics | `01a24b78-fb0c-798d-ab74-60d4072dd659` | 13:09:10 - 13:10:28 | 1 min 18 s |
| extract_claims | `01a24b7b-1ab6-7231-8f0c-3a9daed0bc25` | 13:11:29 - 13:17:53 | 6 min 25 s (42 provider calls) |
| extract_claims (repeat click) | `01a24b81-3c1e-7662-b724-01531b5403d8` | 13:18:11 - 13:18:11 | 0.07 s, 0 calls |
| generate_script | `01a24b81-90c9-7483-8807-1959ea4f03ef` | 13:18:32 - 13:28:21 | 9 min 49 s |
| synthesise_voice | `01a24b8a-afed-785e-bc54-b6baef9bcd77` | 13:28:30 - 13:28:57 | 27 s |
| generate_storyboard | `01a24b8b-3143-7e62-84d8-f2ac437935a7` | 13:29:03 - 13:37:57 | 8 min 54 s |
| render_video | `01a24b93-d37b-7be3-a099-c5d7852d0fd1` | 13:38:29 - 13:38:58 | 29 s |

All `succeeded`, 1 attempt each; wall time 29 min 54 s (18:39:04 - 19:08:58 IST), about 27 min of compute. Script
`01a24b81-90c5-74b0-96ac-f61d85f05fb7`: `approved`, model `qwen2.5:7b-instruct`, estimated 138,668 ms, measured narration
164,636 ms, 19 segments, 312 words, 5 accepted topics.

| Check | Result |
| --- | --- |
| Database output record | `render_outputs` `01a24b94-4541-7093-8bf5-5c802ed6021f`: job `01a24b93-...` (the render job above), script as above, horizontal / high, renderer `pillow-ffmpeg/8+zuari-ed47c275`, encoder libx264, 30 fps, 1280x720, 164,636 ms, 5,345,804 B; created 13:38:57.98 |
| Stored object | bucket `edutoon-outputs`, key `projects/01a24b78-e71d-7d4f-9657-77e102e2abdf/renders/01a24b81-90c5-74b0-96ac-f61d85f05fb7/horizontal-high.mp4`; read from storage (read-only) |
| Match: record to file | PASS: stored file is **5,345,804 bytes = `byte_size`**; the file's measured duration, resolution, fps, codecs, level, frame count and faststart flag equal the stored `probe` object field for field |
| File SHA-256 | `16b39eea39f973fc8e78bccc4d44e2a4cfcb539a4d1effa6f5d28bc1fafee61f` (the record's `output_hash` `cd1410e0...459aa` is a fingerprint of the render's inputs, not of the file, and is not comparable) |
| Container, codecs | PASS: MP4, `moov` before `mdat` (faststart); H.264 High, level 3.1, yuv420p; AAC-LC mono 22.05 kHz; 260 kbit/s overall |
| Resolution, frames | PASS: 1280x720, constant 30 fps, 4,939 frames = 164.633 s; audio 164.636 s (3 ms apart) |
| Shape and quality | PASS: horizontal 16:9, Final (`high`) as selected |
| Full decode | PASS: `ffmpeg -v error -i file -f null -` printed nothing, exit 0 |
| Audio | PASS: mean -16.8 dB, peak -1.4 dB (the -1.5 dBFS design target within measurement resolution); no silence of 1.2 s or more below -50 dB |
| Black frames | PASS: none of 0.8 s or more |
| Source | PDF SHA-256 equals the stored upload `7c4bfa17...e4374`; `uploaded_sources.status = parsed`, 4 pages |
| Length against target | 164.6 s against a 240 s target: **31 % short**. Known behaviour (section 14); stated openly, not a failure of the pipeline |
| Presentation | PASS - the user's approval (section 5) |
| Accuracy | NOT VERIFIED (section 5) |
| Not re-done today | browser playback and seeking of this exact file (done for the earlier project in section 13); the MP4 was not copied into the review folder |

Environment at verification: `/health` all ok incl. `worker: ok`; git unchanged apart from the files listed as modified at
the start of the session (none under `apps/api/src`, `apps/web` source, `packages` or `scripts` was touched by this pass;
`apps/web/next-env.d.ts` was already modified by the running dev server).

## 14. Known limitations

- Claim-extraction/judge qualifier loss (section 6) - recurring, documented, not fixed. Every script needs human review before approval.
- The 7B local judges can miss errors and flag fair sentences; scripts can drop genuine facts and are sometimes shorter or longer
  than the target (112 s against 120 s, and 164.6 s against 240 s in the user's own run (section 13A); 153 s against 120 s in an earlier candidate).
- The en-IN voice is a labelled British-English substitute; pronunciation of terms has never been listened to.
- Generation is slow (local 7B model is ~98 % of compute); no speed change was made.
- Backups are on the same disk and unencrypted; older loose `.env` backup copies exist.
- The running configuration is development, anonymous mode, personal local-workspace owner: not a company configuration.
- `origin` is a public repository whose history holds a personal email address; nothing was pushed.
- Orphaned `running`/`queued` rows in `edutoon_handover` and `edutoon_qa` (old, unserved, left as found).
- Third-party licensing and patents are undecided (section 9).

## 15. Exact remaining external actions

| # | Action | Who | Effort |
| --- | --- | --- | --- |
| 1 | Accuracy approval: a person who knows the subject compares the narration of each video to be used with its source and records it (section 5, questions 7-8; the qualifier problem in section 6). The presentation approval is done | you / subject expert | 10-15 min per video |
| 2 | Provide an authorised independent backup destination (section 10); then run the backup. The newest backup (03:11) predates this run, so project `01a24b78` and its video are in no backup | you / company | company-dependent |
| 3 | Clerk instance, test accounts, invitation email test (section 8) | company | |
| 4 | Company-laptop acceptance (section 7) | company | |
| 5 | Licensing and patent decisions; decide the future of the public `origin` (sections 9, 14) | company / owner | |
| 6 | Optional: rerun the full backend and web suites before any release | engineering | about 25 min |

Closed in this pass: the Claude-free browser generation (section 4, PASS) and the human presentation review (section 5, PASS).

Evidence index: jobs/ids sections 13 and 13A; `.run\start-edutoon.log`, `.run\pids.json`; `apps/api/var/evidence-2026-12-06/final-pass-*.log`;
review folder `apps/api/var/review/final-pass-2026-12-06/`; backups `C:\Users\durge\edutoon-backups\`; earlier records
`docs/handover/final-validation-2026-12-06.md`, `readiness-report-2026-12-06.md`, `monday-takeover.md`, `docs/licensing-review-2026-10-31.md`.
