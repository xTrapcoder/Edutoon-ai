# Requirements checklist — consolidated master pass (2026-10-27)

Sources: the owner's consolidated master prompt (2026-10-27), the earlier master audit prompt and its
follow-up on arbitrary topic counts, and `AUDIT_2026-10-27.md` (written in an earlier session's
scratchpad; its attachments — the ZUARI FINSERV logo, the brand-wave reference and the target-design
mock-up — were recovered from that session's transcript, see R13).

Branch `feat/pasted-text-source`, local only. `cf6c6b2` and `ff77402` are present and untouched.
Nothing is pushed or deployed.

Status vocabulary: **Implemented and Verified** · **Blocked** (exact blocker + next action) ·
**Not Implemented** (reason + remaining work). The final status of each item, with its evidence, is
in the "Results" section at the end; the table below is the plan the work was done against.

## Baseline measured before any change

| Measure | Value | Source |
| --- | --- | --- |
| Migration head | 0024 | `alembic_version` |
| Projects in the dev database | 51; 5 with a target above 10 min (12, 12, 15, 16, 30 min) | `projects` |
| `extract_topics` | avg 165 s, max 587 s; NISM PDF: 1 call, 15,342 input tokens, 587 s | `jobs` |
| `extract_claims` | avg 879 s, max 2,148 s; NISM: 83 calls (73 judge), 260,794 input tokens | `jobs.result.usage` |
| `generate_script` | avg 1,019 s, max 2,799 s; NISM: **317 calls, 264 of them sentence judgements**, 26 correction-pass calls | `jobs.result.usage` |
| `generate_storyboard` | avg 450 s; NISM: 72 calls, **395,290 input tokens** (≈5.5k per call) | `jobs.result.usage` |
| `synthesise_voice` / `render_video` | avg 19 s / 14 s | `jobs` |
| NISM video | target 30:00, actual 5:43 (343.33 s), 1280×720, 30 fps, H.264 + AAC 22.05 kHz mono | ffprobe (audit) |
| "19 sentences removed" (NISM) | 4 were *restated* as the verified claim (not lost), 3 were uncited passages removed by the rule check, ~12 were evaluative filler ("crucial", "comprehensive") no claim backs | `jobs.result.support_check` |
| Hardware | RTX 3050 Ti Laptop GPU 4 GB; Ollama `qwen2.5:7b-instruct` (Q4_K_M, 4.7 GB — does not fit in VRAM) and `bge-m3` | `nvidia-smi`, `/api/tags` |

## Checklist

| ID | Requirement | Current state / root cause (file:line) | Change | Acceptance | Verification |
| --- | --- | --- | --- | --- | --- |
| R1 | Exactly three modes: PDF, Keywords, PDF + Keywords | Wizard offers five (`apps/web/lib/scope.ts:10`); keyword-only refused in three places (`domain/topic.py:60`, `services/projects.py`, `services/topic_extraction.py:211,410`); the general-knowledge path was deleted in `e010703` | Restore the labelled general-knowledge path (claims `general_knowledge`, never `supported`; spoken notice; UI disclosure); wizard → three cards; OCR stays automatic inside PDF modes; instructions become an optional field of the PDF modes; pasted text is no longer offered in the wizard but existing `text` projects and the API keep working | Each mode creates, extracts, verifies (or labels), scripts, narrates, storyboards and renders; keyword-only is never called "verified" | API + web tests; E2E run per mode on the QA stack |
| R2 | 50 MB PDF limit, front and back end | `MAX_UPLOAD_BYTES=52428800` (config, `.env`, `.env.example`), `MAX_UPLOAD_MB=50` (web); body-size middleware adds multipart overhead | Byte-boundary tests (exactly 50 MiB accepted, +1 byte refused) at the router and the middleware; invalid / empty / non-PDF files | 52,428,800 B accepted, 52,428,801 B refused 413 with a clear message | API tests; web unit test |
| R3 | 600 s maximum, end to end | Enqueue refuses a target > 10 min; the final MP4 itself is never checked against the ceiling; existing projects with 12–30 min targets are refused with no in-app path to fix | Render refuses a timeline > 600 s at enqueue and a finished file whose probed duration > 600 s at publish; project page offers "Set target to 10:00" for an over-limit project (explicit, never silent); stored targets untouched | Over-limit timeline/output refused; 600,000 ms accepted | API tests; ffprobe of real outputs |
| R4 | No arbitrary topic cap; batched extraction | One `extract_topics` call over an evenly *sampled* budget (`domain/topic_tree.py:245`, `services/topic_extraction.py:414`), capped at `MAX_TOPICS_PER_EXTRACTION`; script enqueue refuses > 60 topics (`services/scripts.py:272`) and > target/10 s (`:282`); web caps keywords at 30 (`wizard-model.ts:13`) | Windowed extraction over the *whole* document (contiguous windows within the budget, one call each), deterministic merge + de-duplication, per-window checkpoint for resume, front matter disclosed not silently kept; section planner groups related topics into sections instead of refusing; keyword cap raised | 25 / 40 / 60 / 100+ topics flow through extraction, planning and script without refusal or silent loss | Domain + service tests with stand-in model; E2E |
| R5 | Topic inventory and meaningful-coverage report | `GET .../topics/coverage` covers typed keywords only; nothing traces a topic to script, scenes and render; "concise coverage" is a banner | `domain/topic_coverage.py` (pure) classifies every inventoried topic as full / concise / insufficient / missing / excluded from narrated claims, attributed time, definitions, scenes and rendered chunks; repair of an omitted topic in a grouped section with its own verified claim; endpoint + UI card | No topic is "covered" by name alone; report reconciles with the rendered scenes | Domain tests; E2E report |
| R6 | Script quality, no padding | Writer prompt; correction pass asks for more words even when the target is unreachable (26 wasted calls on NISM) | Beginner-friendly prompt guidance (define, explain, example — only from claims); correction pass skipped when evidence-limited; under-generation reported before render | No unsupported padding; shortfall explained | Tests; E2E scripts read |
| R7 | Narration pacing, pauses, Indian-English voice | Piper `en_GB-cori-medium` labelled substitute; default `length_scale`; no explicit inter-sentence / inter-topic pauses | Slower native pace (Piper `length_scale`, not time-stretching), measured sentence and section pauses inserted as silence, WPM estimate recalibrated from measured audio; Indian-English feasibility researched (licence, hardware) | Measured WPM in a comfortable range; label never claims a voice that is not there | Measured WAVs; tests |
| R8 | Sentence-removal warning | `support-check-notice.tsx:72` counts restated sentences as removed; uncited passages and judge removals are not distinguished | Separate "removed" from "read out as the verified statement"; wording names the verifier's strictness; `SUPPORT_CHECK_LLM_MODEL` setting evaluated on the labelled set before any default change | Count matches what was actually lost; no validation weakened | Tests; judge eval 7B vs 3B |
| R9 | Processing performance | 264 sentence-judge calls in one script; correction pass re-runs every section; storyboard prompts ≈5.5k tokens | Skip a correction pass that cannot help; trim repeated prompt context; checkpointed extraction windows; measured before/after | Fewer calls and less wall-clock on comparable inputs, verification unchanged | `jobs.result.usage` before/after |
| R10 | Login / session persistence | `lib/auth/token.ts` turns any Clerk failure (load timeout, offline) into `null`; `client.ts` then sends the request *without* credentials, and the 401 becomes "Your session has ended" | Never send a protected request without a token: retry the token once, surface a transient "still connecting" error instead of a false sign-out; development host canonicalised (`127.0.0.1` → `localhost`) so one cookie jar is used | No credential-less protected request; 401 only for a real expiry | Web unit tests; browser check of the redirect |
| R11 | Professional educational visuals | Mostly text cards; procedural visuals only when the model proposes a valid one | Branded chrome, topic badge, visual-first template guidance in the storyboard prompt | Visibly richer frames in the real MP4 | Frames extracted from MP4 |
| R12 | Teacher / presenter | None | Feasibility assessed; implemented only if it helps without covering content | See results | Frames |
| R13 | Exact ZUARI FINSERV logo, top-right, every frame | `compositor.py` has no overlay | Original 300×300 JPEG stored unchanged; only its uniform white margin is trimmed (verified), scaled proportionally on its own white plate, top-right safe margin, drawn on every frame at full opacity outside the scene fades; fingerprint + `RENDERER_VERSION` bump | Logo present and unaltered at several timestamps of a real MP4 in all modes | ffmpeg frame extraction |
| R14 | Blue / red / lime curved footer; player background | MP4 has no black bar (audit frame); player `bg-ink-950` already replaced with cream in `cf6c6b2` | Procedural curved three-colour footer baked into the shared background; content safe area moved above it | Footer in every frame; content never overlaps it | Frames; player check |
| R15 | A/V integrity | Final file probed before publish | Add duration-ceiling check; blackdetect / multi-timestamp frames in verification | Valid, synced, no unexpected black | ffprobe / ffmpeg |
| R16 | Config consistency | Several limits in code, `.env`, `.env.example`, README, CLAUDE.md | Reconcile | One value per setting everywhere | Grep + tests |
| R17 | DB / job compatibility | — | Additive only; no migration unless required | Existing projects open and run | Tests; dev DB read-only checks |
| R18 | Errors and observability | — | Clear messages for every new refusal; failed jobs stay failed | — | Tests |
| R19 | Audit §4 decisions | Nine open questions | Resolved per the consolidated prompt (three modes, 10-min coverage policy, local Git) and least-destructive defaults for the rest | — | This document |

---

# Results (2026-10-28)

Everything below was run on this machine (RTX 3050 Ti 4 GB, Ollama `qwen2.5:7b-instruct` + `bge-m3`,
Piper `en_GB-cori-medium`). End-to-end runs used the isolated QA stack (`dev_qa_api.py` :8001,
`dev_qa_worker.py`, database `edutoon_qa`); the normal database was only *read* (R5, R17).
Nothing was committed, pushed or deployed. Videos, frames and coverage reports:
`apps/api/var/review/e2e-2026-10-28/`.

## Status by requirement

| ID | Status | Evidence (short) |
| --- | --- | --- |
| R1 three modes | **Implemented and Verified** | Wizard offers exactly `pdf`, `keywords`, `both` (`lib/scope.ts`; `scope.test.tsx`). Keyword-only restored as a labelled general-knowledge lesson (`domain/` and `services/general_knowledge.py`, `KEYWORD_ONLY_PROJECTS_ENABLED`). E2E: keywords-only and PDF + keywords produced valid MP4s through the real stack; PDF mode ran topics, claims, script, narration, then storyboard and render (E2E table). Pasted text, instructions and OCR were kept, not deleted. |
| R2 50 MB | **Implemented and Verified** | Real HTTP upload to the QA API: 52,428,800 B gives 201; 52,428,801 B gives 413 "larger than the 50 MB upload limit" (`scripts/check_upload_limit.py`). Byte-exact router tests, web `fileProblem` boundary test, `.env.example` equals the code default. |
| R3 600 s | **Implemented and Verified** (unit tests + real outputs) | The finished file is re-checked against `MAX_RENDER_DURATION_MS` on the probed container and both streams (`check_output`: 600,000 ms accepted, 600,001 refused). A new script ceiling trims whole passages to 570 s (`domain/script_ceiling.py`; tested with a writer producing over 10 minutes). Render gate unchanged. Over-limit projects keep their stored target and get a one-click "Set the target to 10:00" (`TargetOverLimitNotice`). All real outputs are 151.3 s or less. *Not run:* a real 10-minute end-to-end render (hours on this hardware). |
| R4 no topic cap | **Implemented and Verified** | NISM workbook (184 pages): previously one call over a ~40k-character sample, 10 topics; now **9 windows, 346,153 of 346,153 characters read, 114 topics**, front matter set aside ("Disclaimer", "Acknowledgements"), 3 duplicates merged, 9 calls. Section plan: 10, 20, 25, 40, 60, 61, 150 and 400 topics planned with none dropped (`test_section_plan.py`); 31-topic grouped generation with repair (`test_services_scripts.py`); real PDF run: 15 topics in 12 grouped sections. Keyword cap 200 (web + API); keywords batched 25 per call (60-keyword test). Two "Sample Questions" headings were kept as topics: the front-matter list does not cover them. |
| R5 coverage report | **Implemented and Verified** | `GET .../scripts/{id}/coverage` + Script Studio card; E2E reports below. On the existing NISM script (read-only) it shows what the old pipeline hid: "Taxation in PMS" **missing** (0 of 5 claims narrated; its only passage taught another topic's claims) and "Acknowledgements" given 15 s. |
| R6 script quality | **Implemented and Verified (partly)** | No padding (evidence guard, ceiling trim); under-generation reported (`shortfall_reason`, `first_pass_estimated_ms`); estimated vs measured narration within 1-3% on all three real scripts. *Not verified:* teaching quality judged by a person. |
| R7 pace / voice | Pace **Implemented and Verified** (measured); Indian-English voice **Blocked** | 160 to 138 words per minute; gaps between sentences 240-460 ms to 570-680 ms (`scripts/measure_narration_pace.py`); WAVs in `apps/api/var/samples/`. Voice: Piper has no `en_IN`; Indic Parler-TTS (Apache-2.0, ~0.9B) is gated on Hugging Face and needs PyTorch (see "Blocked"). The label still says "temporary British-English stand-in". Nobody has listened. |
| R8 sentence removal | **Implemented and Verified** | The notice counts only what was lost, by cause (AI judge or script rule), and shows restated sentences as not lost. An uncited paraphrase is read out as its claim. Omission-only rejections are re-checked: labelled eval (7B) 33/37 to **35/37**, unsupported sentences passed unchanged at 1. The 3B judge scored 26/37 (10 fair sentences flagged), so it is not adopted (`SUPPORT_CHECK_LLM_MODEL` empty). |
| R9 performance | **Implemented and Verified (component level)** | See "Performance". There is no like-for-like whole-pipeline before/after on one input (inputs and topic counts differ). |
| R10 login | **Implemented and Verified (code + tests); real Clerk sign-in Blocked** | Root cause in code: any Clerk token failure became `null`, so the request went out without credentials, the API answered 401, and the page said "Your session has ended". Now a protected request is never sent without a token: a transient failure is retried once, then reported as retryable (`lib/auth/token.test.ts`, 5 cases); `127.0.0.1` redirects to `localhost` in development (`canonical-host.test.ts`). Real sign-in, sign-out, refresh and reopen need the owner's Clerk login. |
| R11 visuals | **Implemented and Verified (partly)** | Branded frame, topic badge and procedural diagrams in the real MP4 frames (hierarchy diagram in `both-sheet.png`). Limitation: some scenes are sparse (a single node or card), which are the storyboard model's choices; no illustration generation exists. |
| R12 presenter | **Not Implemented** | No licensed, consistent character asset is available locally, and a procedurally drawn figure would take content space in a 1280x720 frame without explaining anything. The topic badge and fixed brand chrome are the delivered alternative. Needs an owner-approved asset (for example a CC0 illustrated set) and a decision on screen space. |
| R13 logo | **Implemented and Verified** | Supplied file byte for byte (SHA-256 `ed47c275...`); only white is trimmed (tested); aspect ratio kept; top right; full opacity through fades; present in all 15 sampled frames of the three real MP4s; 58 branding tests. |
| R14 footer / player | **Implemented and Verified** | Curved blue/red/lime footer in the shared background; the content box keeps every template clear (tested in both orientations and both qualities); the player background was already cream (`cf6c6b2`). |
| R15 A/V integrity | **Implemented and Verified** | Real MP4s: H.264 High L3.1 1280x720 30 fps + AAC-LC 22.05 kHz mono; audio and video within 16 ms; `blackdetect` found no black spans; full decode clean; HTTP Range served (206). |
| R16 config | **Implemented and Verified** | `.env.example` updated (109 consistency tests pass); README, API README and CLAUDE.md updated. The owner's `apps/api/.env` was not edited (its values remain valid per-window settings). |
| R17 data / jobs | **Implemented and Verified** | No migration (head 0024); stored targets never rewritten; extraction checkpoints let a retried job resume (test); coverage computed for an existing script (read-only, NISM). |
| R18 errors | **Implemented and Verified** | Clear refusals for: too many windows or topics, an unreadable window (names the part, keeps checkpoints), files over 50 MB, keyword-only switched off. Failed jobs stay failed. |
| R19 audit section 4 | **Resolved** | 1: three modes, others hidden in the wizard with the backend kept. 2: refuse with an explicit one-click fix, never silent. 3: logo done. 4: both the player fix and the baked-in footer. 5: voice pilot blocked (gated model). 6: breadth vs depth decided by measurement (the coverage report) rather than a toggle. 7: login fixed at its code root cause; the real-browser check needs the owner. 8: new wording, restated sentences, recheck. 9: `SUPPORT_CHECK_LLM_MODEL` added and evaluated, default not switched. |

## End-to-end runs (QA stack, real local model)

| Mode | Input | Topics | Target | Script estimate / measured | MP4 | Coverage | Job seconds: topics / claims / script / voice / storyboard / render |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Keywords to video | "Human heart; Heart valves; Blood circulation" | 3 | 120 s | 69.8 / 70.3 s (`evidence_limited`, 18 general-knowledge claims) | 70.27 s | complete: 2 full, 1 concise | 44 / 29 / 285 / 4 / 445 / 8 |
| PDF + keywords | `coffee.pdf` + "Coffee roasting; Brewing methods" | 10 | 120 s | 152.9 / 151.3 s | 151.33 s | 2 full, 7 concise, **1 insufficient** ("Coffee roasting", 4.4 s; its facts sat under "Roasting process" and "Roast types") | 128 / 1379 / 2801 / 10 / 543 / 18 |
| PDF to video | `human_heart.pdf` | 15 (12 grouped sections) | 120 s | 172.4 / 167.1 s | 167.07 s | 1 full, 12 concise, **2 insufficient** ("The Human Heart" 3.3 s, "Heart Chambers" 4.4 s); every topic narrated, shown and rendered | 163 / 2081 / 1094 / 17 / 894 / 20 (resumed after the driver timed out waiting behind the 114-topic extraction) |

The over-target lengths of both PDF runs come from the writer producing more than asked, even after
the correction pass. The new script ceiling (added after these runs) applies only near 600 s, so a short
target can still run over. That is reported (`first_pass_estimated_ms`, `estimated_duration_ms`), not
hidden.

## Performance

| Measure | Before | After | Note |
| --- | --- | --- | --- |
| Topic extraction, NISM (same PDF) | 587 s, 1 call, ~40k of 346k characters sampled, 10 topics, 247 output tokens per topic | 2,664 s, 9 calls, **all** 346,153 characters, 114 topics, **119 output tokens per topic** | About 1.9x faster per character read (14.7 to 7.7 ms); total time grows because 8.6x more text is read. |
| Sentence judge, 37 labelled cases | 257 s, 52 output tokens per call | 202 s, 41 output tokens per call | Same accuracy (35/37), shorter reasoning. |
| Script model calls, 10-topic script | NISM: 317 calls (264 judge), 30-minute target | Coffee: 161 calls, 2-minute target | Different inputs; indicative only. |
| Ollama prefix cache | - | Prompt evaluation 6.7 s to 1.1-1.4 s on repeated prefixes | Measured: generation (~8 tokens/s) is the bottleneck, not prefill. |

## Blocked, with the next action

- **Indian-English voice:** Indic Parler-TTS is Apache-2.0 and has Indian-English speakers, but the
  model is gated (the owner must sign in to Hugging Face and accept its conditions) and needs PyTorch
  (~2-3 GB) alongside Ollama on a 4 GB GPU. Next: the owner accepts the model's terms; a pilot then
  synthesises ten passages for the owner to compare with the current voice.
- **Real Clerk sign-in, sign-out, refresh and browser reopen:** needs the owner's own sign-in. The code
  defect is fixed and unit-tested.
- **Listening and watching:** nobody has listened to the new pace or watched the new videos.
- **Real 10-minute and over-60-topic end-to-end videos:** hours on this hardware (claims take ~2 minutes
  per topic). Covered by domain and service tests with a stand-in writer, and by the real 114-topic
  extraction.

## Files changed (uncommitted, branch `feat/pasted-text-source`)

**New (API):** `domain/topic_batches.py` (whole-document windows, merge, front matter, checkpoints) ·
`domain/section_plan.py` (one section per topic, grouping beyond) · `domain/topic_coverage.py` (coverage
classes) · `domain/script_ceiling.py` (trim to the 600 s ceiling) · `domain/general_knowledge.py`,
`services/general_knowledge.py` (restored from `e010703^`) · `services/topic_coverage.py` ·
`providers/renderer/branding.py` + `assets/brand/zuari-finserv-logo.jpg` (the supplied file) ·
scripts `measure_narration_pace.py`, `preview_branding.py`, `check_upload_limit.py`,
`check_large_extraction.py`.

**Changed (API):** `core/config.py` (three-mode switch, topic/keyword ceilings, Piper pace and pauses,
`SCRIPT_WORDS_PER_MINUTE` 135, `SUPPORT_CHECK_LLM_MODEL`) · `services/topic_extraction.py` (window loop,
checkpoints, progress) · `providers/llm.py` (passage handles, part line, front-matter rule, shorter judge
reasoning) · `services/scripts.py` (section plan, grouped units and repair, keyword-only restore, ceiling
trim, removal causes, restated uncited passages, new result fields) · `services/narration_support.py` +
`domain/narration_support.py` (omission recheck, judge model) · `providers/tts.py` (pauses) ·
`providers/renderer/compositor.py`, `engine.py`, `base.py`, `domain/render.py`, `services/render.py`
(branding, content box, topic badge, output ceiling check, `RENDERER_VERSION`) ·
`api/routers/scripts.py`, `api/schemas/scripts.py` (coverage route) · `api/routers/uploaded_sources.py`
(50 MB message) · `api/schemas/topics.py` (request guard above the keyword setting) ·
`services/project_topics.py` (`MAX_USER_KEYWORDS`) · `repositories/jobs.py` (recent jobs) ·
`worker/dispatch.py` (sessionmaker for extraction) · `domain/topic.py`, `services/projects.py`,
`services/claim_extraction.py`, `repositories/claim_verifications.py` (keyword-only restore) ·
`scripts/check_support_judge.py` (NISM cases, `--model`), `scripts/e2e_acceptance.py` (three modes,
coverage).

**Web:** `lib/scope.ts`, `components/wizard/*` (three cards, keywords mode, optional instructions, OCR
text, 200 keywords) · `components/script/coverage-card.tsx` (new), `script-studio.tsx` ·
`components/script/support-check-notice.tsx`, `lib/jobs.ts` (lost vs restated, causes, grouped banner) ·
`components/workspace/target-over-limit.tsx` (new), `workspace-shell.tsx` · `lib/auth/token.ts`,
`lib/api/client.ts`, `endpoints.ts`, `training.ts` (never send without a token), `middleware.ts`
(development host) · `lib/api/queries.ts` (coverage query) · `components/projects/project-row.tsx`,
`lib/generation-settings.ts` · `test-support/mock-api/server.ts` (coverage route).

**Contract and docs:** `packages/contracts/*` (regenerated) · `.env.example`, `README.md`,
`apps/api/README.md`, `CLAUDE.md`, this file.

**Tests:** new `test_topic_batches.py`, `test_section_plan.py`, `test_topic_coverage.py`,
`test_script_ceiling.py`, `test_renderer_branding.py`, `test_keyword_only_mode.py`,
`test_general_knowledge*.py` (restored); `test_topic_only_removed.py` removed (replaced by
`test_keyword_only_mode.py`); updated pinned fingerprints and frame digests (deliberate renderer bump),
and the tests listed by `git status`. Web: new `coverage-card.test.tsx`, `target-over-limit.test.tsx`,
`lib/auth/token.test.ts`, `lib/auth/canonical-host.test.ts`; updated wizard, scope, notice and job tests.

## Tests (final runs, 2026-10-28)

| Suite | Before | After |
| --- | --- | --- |
| API (`uv run pytest`) | 5,699 passed, 25 skipped | **5,899 passed, 25 skipped, 0 failed** (20 min 29 s) |
| Web (`pnpm exec vitest run`) | 320 passed (per `ff77402`) | **333 passed, 0 failed** (34 files) |
| Lint / types | - | `ruff` clean, `mypy src` strict clean (170 files), ESLint clean, `export_openapi.py --check` up to date |
| Judge eval (`check_support_judge.py --eval`) | 33/37 (7B) | 35/37 (7B); 3B: 26/37 (not adopted) |

Two web tests timed out once (just over 5 s) while the local model was busy; they pass on every run without load.
