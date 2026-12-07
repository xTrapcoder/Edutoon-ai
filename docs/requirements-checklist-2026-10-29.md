# Requirements checklist — follow-up round (2026-10-28/29)

Carries forward every item of `docs/requirements-checklist-2026-10-27.md` (R1–R19) and the owner's
master prompt of 2026-10-28, adds what this round found and built (R20–R27), and keeps the earlier
session's two designed fixes (Fix A, Fix C) as **designed, not applied**.

Status vocabulary: **Implemented and Verified** (code + test + real output where one exists) ·
**Implemented, not verified end to end** · **Unverified** (no evidence yet) · **Blocked** (exact
blocker + next action) · **Not Implemented**.

**Git.** Branch `feat/pasted-text-source`; local commits `cf6c6b2`, `ff77402`, `d2c6868` present and
unpushed (`origin/feat/pasted-text-source..HEAD` lists exactly those three). This round's changes are
**uncommitted** in the working tree. Nothing was pushed or deployed.

**Old pipeline vs this round.** Every video audited below was rendered *before* this round's fixes
(the seven acceptance demos on 2026-10-18, the owner's projects on 2026-10-21/25/26, the QA videos on
2026-10-19/28). The fixes change how *future* scripts are written and how *every* script is reported;
they do not alter an existing video. A video fixed by this round exists only where a row says it was
regenerated.

## New-video correctness (owner's priority, 2026-10-29) — fresh inputs, current pipeline

The owner set aside the old demo videos: what matters is that every **new** video from an arbitrary
valid PDF is correct, complete for its declared scope, understandable and professionally rendered.
Owner's decision on scope: **keep the chosen target and select topics** — every topic in a lesson gets
a real explanation (≥ `MIN_TOPIC_EXPLANATION_MS`, 23 s planned); the rest are omitted and reported.

**Changes for this:** `domain/topic_selection.py` (selection: user keywords first, then topics with ≥ 2
claims, main sections before subtopics, then evidence, then reading order; `TOPIC_SELECTION_ENABLED`,
`MIN_TOPIC_EXPLANATION_MS`); the fit keeps every kept topic at that floor; coverage class `omitted` and a
headline that never calls a lesson with omissions fully covered; script-page notice listing omitted
topics and the target that would cover them all; `title_key` ignores a heading's own acronym so "SIP" and
"Systematic investment plan (SIP)" are one topic. Tests: `test_topic_selection.py` (8),
`test_topic_coverage.py` (omitted), `test_topic_batches.py` (acronym), web card/notice tests; three older
tests updated to the new rule (the grouping test now runs with `TOPIC_SELECTION_ENABLED=false`). A flaky
Piper duration test was given a relative tolerance (failed once at 546 ms vs 500 ms; 3/3 after).

**Fresh end-to-end runs** (real local stack: QA API + worker, Ollama `qwen2.5:7b-instruct`, Piper; inputs
from `scripts/make_fresh_inputs.py`, never used before; outputs in `apps/api/var/review/fresh-2026-10-29/`):

| Run | Mode | Input | Target | Topics: accepted → explained / omitted | Coverage (full / concise / insufficient) | MP4 | A/V gap | Logo, footer, black, decode | Stage seconds (topics / claims / script / voice / storyboard / render) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | PDF | `budgeting_basics.pdf` (2 pages, 4 headed sections) | 120 s | 6 → 4 / 2 (the two subtopics overlapping their parents) | 3 / 1 / 0 | **117.5 s** | 11 ms | pass | 71 / 972 / final: 364 (48 calls) / 7 / 259 / 11 |
| 2 | PDF + keywords | `mutual_funds_guide.pdf` (6 pages: numbered sections, bullets, table) + "Expense ratio; Systematic investment plan" | 180 s | 9 → 7 / 2 | 3 / **4** / 0 | **116.6 s** (`evidence_limited`) | 6 ms | pass | 102 / 1,047 / 390 / 9 / 316 / 12 |
| 3 | Keywords | "Inflation; Compound interest; Credit score" | 120 s | 3 → 3 / 0 | 2 / 1 / 0 (all ≥ 20.2 s) | **105.7 s** | 9 ms | pass | 51 / 34 / 351 / 6 / 229 / 9 |

All three: whole document read (`chars_read == chars_total`, one window), 0 off-topic passages, 0
concept mismatches, 0 sentences removed by the support check, 0 claims-fallback sections; run 3 opens with
the spoken general-knowledge notice. Run 1 was first generated before the ranking fix (it then omitted
the section "Types of Expenses" and kept two overlapping subtopics); its script was regenerated on the
final code (same claims) and re-rendered: now every one of the document's four sections is explained.

| # | Criterion | Status | Evidence | Gap / next action |
| --- | --- | --- | --- | --- |
| C1 | Topics extracted without silent truncation | Implemented and Verified (short and medium fresh PDFs); long fresh PDF **Unverified** this round | runs 1–2: 1,324/1,324 and 2,353/2,353 characters read; NISM 184 pages on 2026-10-28: 346,153/346,153 in 9 windows. A window over 40 topics drops its extras and records `dropped_over_limit` in the job result (not shown in the UI) | run a fresh 30–60 page PDF; show `dropped_over_limit` in the UI if ever non-zero |
| C2 | Claims and explanations aligned with headings and source | Implemented and Verified (automated) | 0 off-topic, 0 concept mismatches in all fresh runs; alignment tests; duplicate-topic (acronym) fix with test | a person reading the scripts: **Unverified** |
| C3 | Every selected topic gets a real explanation | **Partly met** | run 1: 4/4 kept topics 19–39 s; run 3: all ≥ 20.2 s; run 2: 3 full, **4 concise at 6.7–10.9 s** — a 400-word document whose topics have 1–3 verified claims each after de-duplication; the script was `evidence_limited` and correctly not padded | rerun run 2 to confirm the acronym fix gives "Systematic investment plan" its claims; consider omitting a topic whose evidence cannot carry the floor instead of keeping it thin (owner's call) |
| C4 | Transparent selection; never claim full coverage | Implemented and Verified (data + unit tests) | runs 1–2 omitted 2 topics each, recorded in `topic_selection`, coverage class `omitted`, card headline "…N accepted topics were left out to fit the length", script-page notice with the length for all (tests) | seeing the notice in the browser: **Unverified** |
| C5 | Source meaning preserved, no unsupported claims | Implemented and Verified (automated) | run 2: 12 unsupported + 3 partly supported claims excluded before writing; 0 sentences removed afterwards; provenance and concept rules | a person checking the facts: **Unverified** |
| C6 | MP4 ≤ 600 s, A/V sync, intelligibility, logo/footer, decoding, playback | Verified except intelligibility and in-browser playback | all three: ≤ 117.5 s, 6–11 ms A/V gap, logo and footer match at 5 times, 0 black spans, full decode clean, HTTP Range 206 (driver) | intelligibility: **Unverified** (no listening, no speech-recognition check); browser player: **Unverified** |
| C7 | Multiple fresh PDFs, different structures and lengths | Partly done | 2 fresh PDFs (2 and 6 pages) + keywords; results above | a fresh long PDF (30–60 pages) at 600 s: **Unverified** |
| C8 | Three modes working | Implemented and Verified | runs 1 (PDF), 2 (PDF + keywords), 3 (keywords) all produced valid MP4s through the real stack today | none |
| C9 | Checklist with evidence | This section | — | — |

## Designed fixes kept as designed-but-not-applied (earlier session, per the owner)

| Fix | What it is | Status | Evidence |
| --- | --- | --- | --- |
| Fix A | Duration-correction heuristic: `_evidence_limited` uses global citation breadth (≥ 70 %), so a 29 %-filled topic can be hidden by a fully filled one (`domain/script_duration.py`, `services/scripts.py::_evidence_limited`) | **Designed, not applied** | `git diff` of this round does not touch `domain/script_duration.py`; `_evidence_limited` is unchanged |
| Fix C | Sentence-judge concept alignment in `domain/narration_support.py` / `services/narration_support.py` | **Designed, not applied** | `git diff` does not touch either file. **Overlap to note:** R22 below adds a separate *deterministic* named-concept rule in `domain/script_provenance.py` that catches the same integration/system-testing case; the judge itself is unchanged. If the owner regards R22 as Fix C, it can be switched off by reverting `script_provenance.py`'s concept block (one `if` block). |

## Checklist

| ID | Requirement | Status | Evidence | Remaining / next action |
| --- | --- | --- | --- | --- |
| R1 | Exactly three modes (PDF, Keywords, PDF + Keywords) | Implemented and Verified (2026-10-28) | `lib/scope.ts`, `scope.test.tsx`; real MP4s `var/review/e2e-2026-10-28/{pdf,keywords,both}.mp4` | none |
| R1b | Keywords-only lesson labelled general knowledge in UI **and** in the video's opening narration | Implemented and Verified | Real video segment 0 (QA script `01a18263`): "This lesson is based on general knowledge, not on a particular document…" (fixed text `domain/general_knowledge.LESSON_NOTICE`); UI: `support-check-notice.tsx`, wizard (`create-project-wizard.test.tsx`); tests `test_general_knowledge.py`, `test_general_knowledge_script.py`; the notice is non-removable in both the ceiling and the new target-fit trim (`services/scripts.py`, `removable=not (general_knowledge and position == 0)`) | none |
| R2 | 50 MB upload limit, front and back end | Implemented and Verified (2026-10-28) | `scripts/check_upload_limit.py` against the real QA API: 52,428,800 B → 201, +1 B → 413 | not re-run this round |
| R3 | 600 s hard maximum on the real MP4 | Implemented and Verified (unit + real outputs) | `domain.render.check_output`; all real outputs ≤ 248.3 s; `scripts/verify_video_branding.py` checks the container against `MAX_RENDER_DURATION_MS` | a real 10-minute render: **Unverified** (hours on this hardware) |
| R20 | Accurate target duration (no 40 % overrun) | Implemented and Verified on one real lesson; **trade-off open** | Root cause: a written section (~14 s with its hand-off) is longer than the planned 10 s floor, plus a fixed closing and repairs (QA heart: 15 topics, 120 s target → 172.4 s estimate, 167.1 s MP4). New: `SCRIPT_FIT_TO_TARGET` (default on) removes whole passages until the script fits the target — never a topic's last explanation, its only definition, the closing or the general-knowledge notice (`domain/script_ceiling.py` `defines`, `services/scripts.py`); `target_fit` in the job result; script page notice. Tests: `test_script_ceiling.py` (definition kept; 3-topic 120 s target fitted from > 200 s to ≤ 120 s with every topic's definition kept; an unreachable target reported, no topic dropped). **Real rerun (heart PDF, 120 s target):** writer 172.4 s → correction pass 184.0 s → fitted 115.1 s (12 passages left out) → MP4 **106.8 s** (was 167.1 s) | **Floor added (owner's go-ahead, 2026-10-29):** fitting now keeps every topic at ≥ 5.75 s estimated (the 5 s "meaningful" minimum + 15 %, because real narration measured 7 % under its estimate) and goes below only if the script would otherwise stay over the tolerance (`floor_relaxed`); passage time is counted the coverage report's way. Tests: 3 new in `test_script_ceiling.py` (the old rule leaves a topic at 4 s, the new keeps both ≥ 5 s; the floor is given up only to reach the tolerance; shares by cited claims). **Script-only rerun:** 164.4 s → 122.2 s, 8 passages, floor not relaxed; measured with Piper 118.0 s; insufficient topics 5 → **2** ("The Human Heart" 3.2 s, "Heart Chambers" 4.5 s — not trimmed: the writer gave their shared first section 8.4 s). **Planning floor (owner's go-ahead, 2026-10-29):** a section shared by several topics is planned at ≥ 5.75 s per topic; the planner uses the largest number of sections for which every section's minimum (max(10 s, topics × 5.75 s)) fits the target and shares the rest by evidence; unchanged when even that cannot fit (`planned_topic_floor_met: false`). Tests: 4 in `test_section_plan.py`, 1 in `test_domain_script_duration.py`; `test_more_topics_than_the_absolute_floor_fits_share_sections_and_none_is_lost` now expects 29 sections, not 30 (intended). **Script-only rerun:** 11 sections (was 12), fitted 201.8 s → 125.8 s, measured with Piper 116.8 s; insufficient topics **1** ("The Human Heart" 3.5 s: the writer gave it one sentence inside its 11.5 s+ shared section) | the writer's split inside a shared section is not controlled by planning; a fix would be in writing/repair — owner's call |
| R4 | No arbitrary topic cap; batched whole-document extraction | Implemented and Verified (2026-10-28) | NISM 184 pages: 9 windows, 346,153/346,153 characters, 114 topics | none |
| R5 | Topic coverage report | Implemented and Verified, **extended** | Now also reports off-topic passages and concept mismatches, and counts a claim for a topic only if it belongs to it (`domain/topic_coverage.py`, `services/topic_coverage.py`, `GET …/coverage`, Script Studio card) | none |
| R21 | A heading never teaches another topic's facts ("Taxation in PMS") | Implemented and Verified (unit + real data); not yet seen in a regenerated video | **Root cause:** `domain/claim_dedupe.py` moved facts to a topic matched only through generic model-written keywords/summary words; on the real NISM data "Taxation in PMS" got 5 foreign facts (investor goals, KYC), lost its dividend-tax fact to "Performance Measurement", and "Investments…" and "Regulatory…" kept 0 of their own facts. **Fix:** a fact stays with an extracting topic whose title names it; it moves only on title naming or ≥ 2 title/summary words the holder lacks; keywords never move a fact; lesson-title and shared-title words are subject words; better stemming (`taxation/taxed/taxable`). On the same real data: Taxation keeps all 5 own facts + 1 genuine tax fact, nothing else (`scripts/check_claim_placement.py`: 0 foreign placements on NISM, V&V, Management, coffee, heart; the recorded 2026-10-28 placements had 3). Defence in depth: the generation job records `off_topic_passages`. Tests: `test_domain_topic_alignment.py` (20, real NISM claims; fails on the old code), `test_topic_coverage.py` (Taxation report case) | regenerate the owner's NISM, V&V and Management scripts (owner's decision; hours each locally) |
| R22 | A concept is never presented with another concept's claim (integration vs system testing) | Implemented and Verified (unit); overlaps Fix C's goal (see above) | `domain/topic_alignment.unnamed_concepts`, wired into `filter_and_validate` (rewrite → sentence removal, cause `rule`); real cases caught: "integration testing", "module testing", "credit risk"; fair paraphrases, verb-object pairs, subject words, comparatives pass (tests) | none |
| R6 | Source grounding and factual accuracy; no padding | Implemented and Verified (partly) | Provenance rules, evidence guard, sentence judge (unchanged), R21/R22 | teaching quality judged by a person: **Unverified** |
| R7 | Narration pace and pauses | Implemented and Verified (measured + tests) | 160 → 138 wpm (`pace-len1.15-pause400-end600.wav`, 67 words in 29.10 s); new `tests/test_narration_pacing.py` (6): exact pause arithmetic, pauses in real Piper output, pause settings in the engine version, estimate within 15 % of real Piper; the 2026-10-28 heart lesson's 31 audio segments all hash to today's settings | human listening: **Unverified** (R25) |
| R7b | Genuine Indian-English voice | **Blocked** | Piper has no `en_IN` voice; Kokoro has none (Hindi voices only, grade C); AI4Bharat FastPitch licence unconfirmed. Indic Parler-TTS: Apache-2.0, Indian-English speakers (Thoma, Mary recommended), **gated** on Hugging Face (log-in + accept conditions), 0.9B F32 (~3.6 GB), needs PyTorch + `parler-tts` from GitHub; this machine: no PyTorch, no HF token, 4 GB GPU shared with Ollama, **17 GB disk free (97 % used)** | owner: accept the model's conditions on Hugging Face and free ≥ 10 GB; then approve the download for a 10-passage pilot. The label still says "temporary British-English stand-in" |
| R8 | Sentence-removal warning | Implemented and Verified (2026-10-28) | lost vs restated, by cause; judge eval 35/37 | none |
| R9 | Processing performance | Partly measured | Like-for-like (same project, same claims, same machine): script 1,094 s / 151 calls → 1,128 s / 143 calls; narration 17 s → 11 s (31 → 21 passages); storyboard 894 s → 485 s (fewer passages); render 20 s → 12 s. No speed change was made this round; the differences follow the shorter script | full-pipeline benchmark on identical inputs: **Unverified** |
| R10 | Login and session | Code + automated tests Verified; real browser **Blocked** | `lib/auth/token.test.ts` (5), `canonical-host.test.ts` (2), new `lib/auth/session.test.ts` (6): 401 and 403 never retried, signed-out never retried, Clerk-slow retried exactly twice, timeout once, no redirect loop; retry policy now an exported, tested function (`app/providers.tsx`). A Clerk *development* instance is configured (test keys present) | owner: the manual steps in "Login — manual checks" |
| R13 | Exact ZUARI FINSERV logo, top right, every frame | Implemented and Verified | `scripts/verify_video_branding.py` on the three real 2026-10-28 MP4s: logo area vs the original plate, mean difference 2.0–2.5 (H.264 noise) at 5/25/50/75/95 % of each video | none |
| R14 | Curved blue/red/lime footer; player background | Implemented and Verified | same script: footer band difference 2.2–2.4 at all 15 frames; player cream background (`cf6c6b2`) | none |
| R11 | Educational visual quality (sparse scenes) | **Not Implemented** this round | Sparse scenes come from the storyboard model's choices (e.g. a single "right atrium" node, `e2e-2026-10-28/pdf-sheet.png`) | needs storyboard prompt work and a real-model run |
| R12 | Teacher / presenter | Implemented as an **opt-in pilot**; look not approved | `providers/renderer/presenter.py` (drawn by code, no third-party asset): stands in its own right-hand gutter with content laid out beside it, points at content as each scene's content enters (0.25–2.2 s) then rests, blinks; not lip-synced; landscape only; `RENDER_PRESENTER_ENABLED=False` by default; fingerprint input only when on. Real MP4 `apps/api/var/samples/presenter/presenter-sample.mp4` (1280×720, 30 fps, 18 s, six templates; frames `*-point.png`, `*-rest.png`); no content in the gutter for any template (`scripts/preview_presenter.py`); tests `test_renderer_presenter.py` (12) | owner approves the look, then set `RENDER_PRESENTER_ENABLED=True` |
| R15 | Audio/video integrity | Implemented and Verified | three real MP4s: H.264 + AAC, audio/video within 3–16 ms, 0 black spans, full decode clean | none |
| R16 | Config consistency | Implemented and Verified | `.env.example` gains `SCRIPT_FIT_TO_TARGET=True`, `RENDER_PRESENTER_ENABLED=False`; `test_env_example.py` 110 pass | none |
| R17 | Database and existing projects safe | Implemented and Verified | No migration (head 0024); existing render fingerprints unchanged with the presenter off (230 render/branding tests); audits are read-only and roll back | none |
| R18 | Progress, retries, errors, recovery | Implemented; one real recovery done | The heart job orphaned by the session ending was requeued by the documented procedure and claimed by a fresh worker (attempt 2 of 3) | none |
| R23 | End-to-end testing of the new code | Implemented and Verified (PDF mode, one lesson) | heart-PDF rerun on the new code, same project and verified claims as 2026-10-28 (QA project `01a18205`, script `01a183e5-3a11`): every stage succeeded; MP4 `apps/api/var/review/audit-2026-10-28/pdf-heart-rerun.mp4`; coverage `pdf-heart-rerun-coverage.json`. Keywords and PDF + keywords modes were **not** rerun on the new code | rerun the other two modes when the owner wants |
| R24 | Audit of the seven demo videos | Implemented and Verified (automated) | `scripts/audit_demo_videos.py`, `var/review/audit-2026-10-28/seven-demo-audit.json`; table below | a person watching them: **Unverified** |
| R25 | Human listening and playback review | **Unverified** | Nobody has listened to or watched these outputs as a person | owner: listen to the two samples below and watch the seven demos |
| R19 | Audit §4 decisions | Resolved (2026-10-28) | previous checklist | none |

## Seven demo videos (2026-10-18 acceptance set, old pipeline) — audit on 2026-10-29

Tool: `PYTHONPATH=. uv run python scripts/audit_demo_videos.py` (validated on lessons known to be
wrong — see the next table). "Cross-topic citations": passages citing a claim extracted for another
topic; "mismatch": such a passage whose heading neither names nor describes the fact.

| Video (`apps/api/var/review/`) | Verdict | Topics | Coverage (full / concise / insufficient / missing / excluded) | Cross-topic citations | Heading/narration mismatches | Topic substitutions | Concept mismatches | Definition not narrated |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `accept_pdf_human_heart.mp4` (A, PDF, 136.2 s) | **INCOMPLETE** | 6 | 4 / 1 / 1 / 0 / 0 — "Structure of the Heart" 3.3 s | 0 | 0 | none | 0 | Blood Pressure |
| `accept_text_python_basics.mp4` (B, pasted text, 104.0 s) | **INCOMPLETE** | 6 | 1 / 4 / 1 / 0 / 0 — "Lists and Dictionaries" 4.8 s | 0 | 0 | none | 0 | Variables and Types; Decisions and Loops; Errors and Exception Handling |
| `accept_keywords_human_heart.mp4` (C, PDF + keywords, 138.6 s) | OK | 8 | 1 / 7 / 0 / 0 / 4 | 0 | 0 | none | 0 | Blood pressure |
| `accept_instructions_D1_beginner.mp4` (D1, 176.8 s) | OK | 8 | 2 / 6 / 0 / 0 / 4 | 0 | 0 | none | 0 | Plate Boundaries; Volcanoes |
| `accept_instructions_D2_advanced.mp4` (D2, 111.4 s) | OK | 7 | 0 / 7 / 0 / 0 / 0 | 0 | 0 | none | 0 | Plate Boundaries |
| `accept_scanned_solar_system.mp4` (E, OCR, 94.3 s) | OK | 6 | 2 / 4 / 0 / 0 / 6 | 0 | 0 | none | 0 | Introduction to the Solar System |
| `accept_topic_machine_learning.mp4` (F, former topic-only, 248.3 s) | OK | 8 | 6 / 2 / 0 / 0 / 3 | 0 | 0 | none | 0 | — |

No demo is unsafe by these checks; two are incomplete. "OK" means only that the automated checks
found nothing — not that a person has reviewed the teaching. "Definition not narrated" uses the
pattern in `domain.topic_coverage.is_definition` (a claim of the form "X is a/an/the …", "refers to",
"means"), so it can miss or over-count.

## Unsafe videos found (owner's projects, old pipeline) — not part of the seven

| Video (script) | Verdict | Mismatches | Example |
| --- | --- | --- | --- |
| NISM-Series-XXI-A workbook (`01a176c7`, 343.3 s) | **UNSAFE** | 13 heading/narration mismatches; "Taxation in PMS" insufficient (0 of 5 tax facts) | p43 under "Taxation in PMS": "Different investors have varying goals, such as capital preservation…"; p21–p34 regulatory obligations under "Operational Aspects…" |
| Software V&V Testing (`01a1628f`, 321.4 s) | **UNSAFE** | 6 mismatches + 1 concept | p35 "In equivalence partitioning…" under "Exhaustive Testing…"; p40 "module testing" |
| Principles of Management (`01a1742c`, 311.3 s) | **UNSAFE** | 2 mismatches | p7 under "Management as a Science" explains "Management as Both Science and Art" |

Full per-video findings: `apps/api/var/review/audit-2026-10-28/owner-projects-audit.json`,
`coverage-edutoon.{json,txt}`, `coverage-edutoon_qa.{json,txt}`.

## Narration samples (none listened to by a person)

| File | Duration | Settings | Words per minute |
| --- | --- | --- | --- |
| `C:\Projects\Edutoon-ai-master\Edutoon-ai-master\apps\api\var\samples\pace-len1.15-pause400-end600.wav` | 29.10 s | **production** (1.15 / 400 / 600) | 138 |
| `…\var\samples\review-30s-heart-lesson-len1.15-pause400-end600.wav` | 30.00 s | production — excerpt (20–50 s) of the real 2026-10-28 heart lesson; all 31 of its segments hash to today's settings | — |
| `…\var\samples\pace-len1.1-pause350-end500.wav` | 28.17 s | 1.1 / 350 / 500 | 143 |
| `…\var\samples\pace-len1.1-pause0-end0.wav` | 26.52 s | 1.1 / 0 / 0 | 152 |
| `…\var\samples\pace-len1.0-pause0-end0.wav` | 25.15 s | before (1.0 / 0 / 0) | 160 |
| `…\var\samples\voice-sample-{1..4}-*.wav` | 44.1–49.2 s | 2026-10-07 style trials (not production) | — |
| `…\var\samples\en-GB_cori-medium_sample.wav`, `en-IN_temporary-substitute_sample.wav` | 9.75 s, 9.87 s | 2026-09-28, default pace | — |

**Listen first:** `pace-len1.15-pause400-end600.wav` (the measured production pace, on the owner's own
subject). Checklist: (1) is every word clear, including "Financial Intelligence Unit" and "hurdle
rate"? (2) is the pace comfortable for a learner, neither dragging nor rushed? (3) do the pauses
between sentences feel natural, not too long? (4) any mispronunciation, clipped word or robotic
stress? (5) is a British-English voice acceptable until an Indian-English one is approved? Then the
lesson excerpt, which is what a learner hears. Objective: peaks reach 0 dBFS with no flat-topped
clipping (flat factor 0, 2–5 samples at peak); a −1 dBTP limiter would leave headroom — not done.

## Login — manual checks for the owner (real Clerk development instance)

With `make dev` running, at `http://localhost:3000`: (1) sign in; (2) refresh a project page twice —
still signed in, no "session has ended"; (3) open `http://127.0.0.1:3000/dashboard` — lands on
`localhost` signed in; (4) open `/projects` directly in a new tab; (5) close the browser fully, reopen
`/dashboard`; (6) sign out, then press Back — the protected page must not show data; (7) sign in, then
in DevTools delete the `__session` cookie and refresh — sent to sign-in once, no loop; (8) DevTools →
Network "Offline", refresh a project page — "couldn't reach EduToon, try again", not "session ended";
(9) an account not invited — 403 message, no retry loop. Report any step that fails with the URL.

## Tests (actual runs)

| Suite | Command | Result |
| --- | --- | --- |
| API, after the alignment fix | `uv run pytest -q -p no:cacheprovider` | 5,929 passed, 25 skipped, 0 failed (15 min 04 s) |
| API, after target fit, presenter, pacing | same | 5,958 passed, 25 skipped, 0 failed (14 min 28 s) — before the last comparatives tweak, whose files were re-run: `test_domain_topic_alignment.py` 20 passed |
| API, final (whole current tree, 2026-10-29) | same | **5,959 passed, 25 skipped, 0 failed** (14 min 39 s); log `apps/api/var/pytest-2026-10-29-final.log` |
| API, after the topic floor (final tree) | `uv run pytest -q -p no:cacheprovider` | **5,962 passed, 25 skipped, 0 failed** (13 min 08 s); log `apps/api/var/pytest-2026-10-29-floor.log` |
| Web, after the topic floor (final tree) | `pnpm exec vitest run` | **342 passed, 0 failed** (35 files, 40.4 s); log `apps/api/var/web-vitest-2026-10-29-floor.log`; `tsc` and `eslint` exit 0 |
| API + web, after the planning floor (final tree) | `uv run pytest -q -p no:cacheprovider`; `pnpm exec vitest run` | **5,967 passed, 25 skipped, 0 failed** (13 min 19 s; `apps/api/var/pytest-2026-10-29-planfloor.log`); web **342 passed** (35 files); `mypy src` no issues |
| API + web, after topic selection (final tree) | `uv run pytest -q -p no:cacheprovider`; `pnpm exec vitest run` | **5,985 passed, 25 skipped, 0 failed** (14 min 07 s; `apps/api/var/pytest-2026-10-29-fresh.log`); web **344 passed**; `tsc`, `eslint`, `ruff`, `mypy` clean; contract up to date |
| Lint / types (API) | `uv run ruff check src tests scripts`; `ruff format --check`; `uv run mypy src` | clean; clean; no issues (172 files) |
| Web (idle machine) | `pnpm exec vitest run` (Node 22.23.2, pnpm 11.24.0) | **341 passed, 0 failed** (35 files, 42.4 s); log `apps/api/var/web-vitest-2026-10-29.log` |
| Web, earlier run while the local model was generating | same | 336 passed, 5 failed — all five "Test timed out in 5000ms"; the three files re-run with `--testTimeout=20000`: 24 passed |
| Web types / lint | `pnpm exec tsc --noEmit -p .`; `pnpm exec eslint .` | exit 0; exit 0 |

## Heart-PDF end-to-end rerun (2026-10-29, new code)

The job begun on 2026-10-28 19:03 UTC was orphaned when the session ended (worker stopped at its
second pass); it was requeued by hand (same job `01a183e5-3a1c…`, attempt 2 of 3) and finished.
Times are the second attempt's, from the `jobs` table.

| Stage | 2026-10-28 (old code) | 2026-10-29 (new code) |
| --- | --- | --- |
| generate_script | 1,094 s, 151 calls, 31 passages | 1,128 s, 143 calls, 21 passages (10:16:34–10:35:22 UTC) |
| synthesise_voice | 17 s | 11 s |
| generate_storyboard | 894 s | 485 s |
| render_video | 20 s | 12 s |
| Script estimate | first pass 152.9 s → 172.4 s | first pass 172.4 s → correction 184.0 s → target fit 115.1 s |
| MP4 (ffprobe) | 167.07 s | **106.78 s** (H.264 106.767 s, AAC 106.777 s) |
| Coverage | 1 full, 12 concise, 2 insufficient | 0 full, 10 concise, **5 insufficient**, 0 missing; 0 off-topic, 0 concept mismatches |
| Branding / A-V | pass | pass (logo 2.06–2.41, footer 2.21–2.35, 10 ms, 0 black spans) |

Insufficient after fitting: The Human Heart 3.1 s, Right and Left Sides 4.6 s, Valves and Heartbeat
4.4 s, Heartbeat Sequence 4.5 s, Circulation Paths 4.5 s. Target accuracy improved (−11 % instead of
+39 %), coverage depth fell; both are reported, neither is hidden.

## Heart-PDF script-only rerun with the topic floor (2026-10-29)

Same QA project and verified claims; only a new script was written (script `01a18756-d8f2…`, job
11:06:18–11:23:04 UTC). Not approved, narrated, storyboarded or rendered. Per-topic times below were
measured by synthesising each passage with the production Piper settings into a scratch folder
(nothing written to the database) and running the coverage rules on the measured durations; the same
method on the previous script gave 107.5 s against its real narration's 106.8 s.

| | Previous fit (no floor) | With the floor |
| --- | --- | --- |
| Script job | 1,128 s, 143 calls | 1,006 s, 134 calls |
| Estimate before → after fitting | 184.0 s → 115.1 s (12 passages) | 164.4 s → 122.2 s (8 passages), `floor_relaxed: false` |
| Narration | 106.8 s (real MP4) | 118.0 s (measured with Piper; not rendered) |
| Topics: concise / insufficient | 10 / 5 | **13 / 2** |
| Off-topic passages, concept mismatches | 0, 0 | 0, 0 |

Still insufficient: "The Human Heart" 3.2 s and "Heart Chambers" 4.5 s. No passage of theirs was
removed — the writer wrote 4.4 s + 4.0 s (estimated) for their shared section. Measurements:
`apps/api/var/review/audit-2026-10-28/heart-script-floor-measured.txt`.

## Heart-PDF script-only rerun with the planning floor (2026-10-29)

Script `01a1877a-09d1…`, job 11:44:44–12:04:11 UTC (1,166 s, 162 calls). Not approved, narrated,
storyboarded or rendered; per-topic times measured with Piper as above. The real coverage service
(`scripts/audit_coverage.py --database edutoon_qa --script 01a1877a-…`): 14 concise, 1 insufficient,
0 off-topic, 0 concept mismatches.

| | No floor (2026-10-28 code) | Fit floor only | Fit + planning floor |
| --- | --- | --- | --- |
| Sections | 12 | 12 | **11** (`planned_topic_floor_met: true`) |
| Estimate before → after fitting | 184.0 s → 115.1 s | 164.4 s → 122.2 s | 201.8 s → 125.8 s |
| Narration | 106.8 s (real) | 118.0 s (Piper) | **116.8 s** (Piper) |
| Topics concise / insufficient | 10 / 5 | 13 / 2 | **14 / 1** |

Remaining: "The Human Heart" 3.5 s. Measurements: `apps/api/var/review/audit-2026-10-28/heart-script-planfloor-measured.txt`.

## Commands

```
make up                                   # Postgres, Redis, MinIO
make dev                                  # API :8000 + web :3000
cd apps/api
uv run pytest -q                          # API tests
PYTHONPATH=. uv run python scripts/audit_demo_videos.py            # seven-demo audit
uv run python scripts/audit_coverage.py --database edutoon_qa      # coverage of every video
uv run python scripts/check_claim_placement.py --script <uuid>     # placement on a real lesson
uv run python scripts/verify_video_branding.py <video.mp4> ...     # logo, footer, A/V
PYTHONPATH=. uv run python scripts/preview_presenter.py            # presenter sample MP4
cd ../web && pnpm exec vitest run && pnpm exec tsc --noEmit -p . && pnpm exec eslint .
```
