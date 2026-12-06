# Final validation and handover, Sunday 6 December 2026

| Status | Meaning |
| --- | --- |
| **PASS** | verified, with the evidence given |
| **PARTIAL** | only part verified, started but not finished, or it works with a stated defect |
| **FAIL** | tried and did not work: a defect found by the check (none is open in this report; the nine failures of the first backend run were fixed or explained, section 7) |
| **NOT VERIFIED** | not tried, or tried only against a stand-in |
| **BLOCKED** | needs something only the company or the owner can supply |
| **KNOWN LIMITATION** | a defect or restriction that is understood and not fixed |

**This is not a production-ready system and it does not guarantee factual accuracy.** Every generated
script and video is a draft that needs human approval. Nobody has watched or listened to a video from
end to end. Nothing was pushed or deployed. The work is **committed locally, once**, as `f5eeb0e` on
`feat/pasted-text-source` (6 December, 11:20); the working tree is clean (section 13). Sections 0 to
11 were written before that commit and say "uncommitted" in places; section 13 is the current state.

Updated in the final stabilisation session, 6 December from 03:07: fresh backup, file re-checks, the
three remaining source modes, and consistency of the handover documents. No application source or
test file was changed in that session; only documents in `docs/handover/` were edited.

Updated again in the reconciliation session, 6 December from 11:20, which changed **documents only**
(this file and `monday-takeover.md`) and ran one check, `mypy src`. It recovered what the three
source-mode runs actually did (section 12), fixed the record of commit and test provenance
(section 13) and recorded the Git remote (section 14). Nothing was regenerated, restarted, deleted or
pushed, and no database was changed.

## 0. Project state at the start of the final session (03:07; historical, see section 13 for now)

| Item | State |
| --- | --- |
| Project folder | `C:\Projects\Edutoon-ai-master\Edutoon-ai-master` |
| Branch and commit | `feat/pasted-text-source`, `6ba58de83604029bce7c39d81d1b020eba7be4f8` |
| Uncommitted | 51 `git status` entries: 37 changed tracked files and 14 untracked entries |
| `origin` | the public repository `xTrapcoder/Edutoon-ai`; not contacted, not changed |
| Processes | no API, worker, web, render or test process running; Ollama idle |
| Other work sessions | the two earlier 6 December sessions had finished and were idle |
| Services | Postgres, Redis, MinIO healthy, on loopback only |
| Disk | one internal NVMe disk, 63 GB free; no external drive connected |
| Windows | **restart pending** (component servicing, Windows Update, file rename); not restarted |

## 1. Summary

| Item | Status | In short |
| --- | --- | --- |
| Backend test suite, current source | PASS | second run: 7148 passed, 0 failed, 26 skipped, 2 expected failures; the first run had 9 failures |
| Web tests | PASS | 526 passed |
| Web production build | PASS | local settings; a build with company sign-in switched on was not run |
| Candidate video: pipeline and file checks | PASS | made by slightly older code than the current source (section 3) |
| Video made by the current source | NOT VERIFIED | not regenerated |
| Candidate video: content | PARTIAL | distorted statement, missing facts, repetition; not approved |
| Duration | PARTIAL | 153 s against a 120 s target, 27.5 % over |
| Opening | PARTIAL | names the lesson topics; the next sentence is abrupt |
| Closing slide | PARTIAL | the candidate's lists all five lesson topics, awkwardly |
| Fallback slide cuts lines at 80 characters | KNOWN LIMITATION | not fixed |
| Factual grounding | KNOWN LIMITATION | can drop genuine information and keep unsupported claims |
| Topic extraction repeatability | KNOWN LIMITATION | section count can differ between runs |
| Human review: watching and listening end to end | NOT VERIFIED | frames and narration text read only |
| Mandatory source-to-script review | KNOWN LIMITATION | a required procedure; the software does not enforce it |
| Topic coverage of the candidate | PARTIAL | 3 full, 4 concise, 3 omitted |
| Fresh local backup | PARTIAL | taken 03:11, verified and databases restored; **same disk**, and **older than** the commit, the mode runs and this session's documents (section 8) |
| Independent backup | BLOCKED | no approved external drive |
| Real Clerk sign-in | NOT VERIFIED | no authorised test account |
| Real invitation flow | NOT VERIFIED | no authorised test account |
| Workflow 1, PDF Only (`vaccines.pdf`), end to end | PARTIAL | **started, not completed:** evidence, topics (7) and claims (51) succeeded; the script job was left `running` when Windows shut down at 03:31; no narration, storyboard or video (section 12) |
| Workflow 2, PDF + Keywords (`bridges.pdf`), pipeline and video file | PASS (second attempt, 11:48 to 12:13) | all 7 jobs succeeded; a 136.4 s 1280x720 MP4 was rendered, downloaded and decoded without errors (section 12A). The 03:20 attempt left no record |
| Workflow 2, content against the source PDF | PARTIAL | 1 unsupported causal claim (also shown on a slide), 2 loosely worded statements, missing facts, one repeated passage; duration 13.7 % over target (section 12A) |
| Workflow 3, Keywords Only (Photosynthesis), pipeline and video file | PASS (12:17 to 12:55) | all 6 jobs succeeded (a Keywords Only project has no evidence-building job, so 6 rows exist, not 7); a 110.2 s 1280x720 MP4 was rendered and decoded without errors (section 12B). A second Keywords Only run (water cycle) was made by another session and is not covered here |
| Workflow 3, content (general knowledge only, no source) | PARTIAL | the spoken "not checked against a source" notice is not on screen; one slide adds a fact the narration does not say; simplified and imprecise Calvin cycle statements; repetition; no diagram drawn; "ATP, NADPH" probably mispronounced (sections 12B, 12B-2). Readiness: section 12B-3 |
| Human approval of any content from the three source-mode runs | NOT VERIFIED (PENDING HUMAN REVIEW for Workflow 2) | Workflow 2 now has a script and video to review; nobody has read, watched or listened to them. The script's `approved` status was set by the test driver, not a person |
| `mypy src` | PASS | exit 0, "no issues found in 190 source files", 6 December 11:24 on `f5eeb0e` (section 7) |
| Commit `f5eeb0e` | PASS (made) / NOT VERIFIED (retested) | one local commit of 60 files; the tests ran on the same code before it, not on the commit itself (section 13) |
| Git remote | KNOWN LIMITATION | `origin` is the public repository; nothing pushed, nothing changed (section 14) |
| Company starting database | PASS (software default) / NOT VERIFIED (company decision) | a new installation starts with an empty `edutoon`; `edutoon_handover` is a test database (section 15) |
| Company private repository | BLOCKED | none supplied |
| Voice, Piper, FFmpeg/x264 and H.264/AAC licences | BLOCKED | company decision |
| API contract and generated types | PASS | rechecked 6 December on the current tree |
| Installation on a clean computer or other laptops | NOT VERIFIED | none available; guide checked against the repository only |
| Company transfer checklist | PASS | prepared in [monday-takeover.md](monday-takeover.md); nothing transferred |
| Windows restart | BLOCKED | pending; needs the owner's approval |
| Deployment | NOT VERIFIED | not deployed; plan only |

## 2. Candidate video

Project `01a247d2-72b4-79fb-bb46-0b4660b3f18b`, script `01a247dc-ad8f-76f9-bc44-d6c36f9e1cf4`, database
`edutoon_handover`. File: `apps/api/var/review/handover-2026-12-06/candidate/text.mp4`, 4,844,015 bytes,
written 02:06:51, SHA-256 `a17bd8fb8c1ef0873686bf19ce56c7fedb62815ceff513f0ac62b97554702c29` (checked
again after the test runs: unchanged). It is **a candidate for human review, not an approved video**.

- **Input:** same file as the earlier runs (SHA-256 `6adf142c...d60e`), `en-IN`, target 2:00,
  horizontal, high.
- **File checks (PASS):** H.264 High 3.1, 1280x720, constant 30 fps, 4582 frames, AAC-LC mono
  22.05 kHz, 152.7 s, 0 decode errors, mean -16.7 dB, peak -1.3 dB, no silence over 1.2 s, no black
  stretch over 0.8 s, partial requests answered. Playback in a player: NOT VERIFIED.
- **Duration (PARTIAL):** about **153 seconds against a 120-second target, 27.5 % over** (the measured
  152.7 s is 27.25 % over). The pre-narration estimate was 136.9 s.
- **Generation time:** 28 min 29 s (01:38:22 to 02:06:51): evidence 5 s, topics 2 min 6 s, claims
  8 min 59 s, script 7 min 33 s, narration 15 s, storyboard 9 min 9 s, render 20 s. One run; not a
  benchmark.

### Compared with the earlier re-render

| | Earlier (old rule) | Candidate |
| --- | --- | --- |
| Generation time | 44.5 min | 28.5 min |
| Duration | 140.1 s | 152.7 s |
| Lesson sections | 6 | 5 |
| Opening | names only solar | names the whole lesson |
| "No electricity at night" | said three times | said once, and once more as the reason for batteries |
| Other repetition | sunlight to electricity | wind farm locations, sunlight to electricity, silicon cells, each twice |
| Closing slide | 3 of 6 topics | all 5, spread over four cards |

### Content findings

From the narration and one frame of each of the 40 scenes; one reading, not independent.

- **Distorted:** "Solar panels work well even on cloudy days, generating some power." The source says
  they work **best in bright sunshine** but still produce some power on cloudy days. The sentence
  check passed it.
- **Added:** "for better wind conditions" about wind farm sites; the source gives no reason there.
- **Missing from the narration:** panels work best in bright sunshine; the generator makes the
  electricity; why turbines stand on towers; calm weather and storm switch-off; hydroelectric power
  uses falling water; the turbine's generator; water returning to the river; people forced to move;
  the closing summary on renewable sources.
- **Order:** the first section mixes solar, wind and batteries before the solar section begins.
- **Opening (PARTIAL):** it now names the lesson topics, but the sentence that follows, about no
  electricity at night, remains abrupt.
- **Slides:** no explanatory diagram (five were dropped); one slide splits a sentence into four
  fragments; the closing cards are awkward.

### File re-check, 6 December about 03:15 (PASS)

`ffprobe` and `ffmpeg` on the file: 4,844,015 bytes; H.264 High level 3.1, 1280x720, constant
30 fps, 4582 frames (152.73 s, matching the container duration of 152.74 s, so no missing frames);
AAC-LC mono 22.05 kHz present; full decode with no error line; mean -16.7 dB, peak -1.3 dB; no
silence over 1.2 s; no black stretch over 0.8 s. These checks do not replace watching and listening.

### Human review record (HUMAN VIDEO REVIEW: NOT VERIFIED)

No reviewer was available. Source text: project `01a247d2-72b4-79fb-bb46-0b4660b3f18b` in database
`edutoon_handover` (Source and Claims pages).

| # | Check | Result and notes |
| --- | --- | --- |
| 1 | Opening and introduction | |
| 2 | All lesson topics introduced correctly | |
| 3 | Narration understandable | |
| 4 | Every factual statement matches the source | |
| 5 | Dates, conditions, qualifications and numbers preserved | |
| 6 | No unsupported claims | |
| 7 | No important source information missing | |
| 8 | Repetition acceptable | |
| 9 | Diagrams communicate something meaningful | |
| 10 | Slide text readable | |
| 11 | Transitions smooth | |
| 12 | Narration and visuals stay in step | |
| 13 | Conclusion complete | |
| 14 | Audio quality acceptable | |
| 15 | Whole video suitable for teaching | |

Reviewer: ______ Date: ______ Decision (approve / reject): ______

## 3. Code version of the candidate video

The candidate was generated **before the last source changes**. The three hashes below were recorded
by the run itself at 01:38:20 in
`apps/api/var/evidence-2026-12-05/corpus-eval/code-before-final-run.txt`; they are not in Git
history, because the work is uncommitted.

| File under `apps/api/src/edutoon` | SHA-256 with the candidate | SHA-256 now |
| --- | --- | --- |
| `services/scripts.py` | `fe1152d845ebeefb244c866a086773b742a2fad8182c0ccfdf21414aaba6f56b` | `bae460543747ddc5a353879814a0b8e48163048d7bf5aeffd76ddcd30b71651d` |
| `domain/repetition.py` | `3daf2f074d040704384f58fc78228529dbb3cb7c6b922a6803244138657ebfe8` | `421f5e38f71b2808bd94384782e0f081a58db66b08ea3caa03aa9c40558a7764` |
| `domain/claim_dedupe.py` (legacy rule) | `003f5753d015cd69ff77cb11549edb768a8c0b32e991f5a15a19ec9e66f25eab` | unchanged |

**The difference (verified):** removing the additions below from the current two files reproduces both
recorded hashes exactly. Full diff: `apps/api/var/evidence-2026-12-06/candidate-code-difference.diff`.

- `repetition.py`: `drop_repeated_explanations` gained a `stands` check. A repeated sentence is now
  kept if what would remain of its passage could no longer be carried by its citations.
- `scripts.py`: adds that check (`_still_stands`) and passes it in.

By file modification times, no other file under `apps/api/src` changed after 01:38:20. The new check
is aimed at a case that failed a whole script job. The candidate's script job succeeded, so it
probably would not have differed; that is **inference, not a test**. A video from the current source
is NOT VERIFIED.

**How the change came about.** The first full backend run found the fault. The earlier validation
session saved the change and test edits between about 02:30 and 02:32 and started the second run at
02:36. The first "no further code changes" instruction had by then been given to the session writing
this report; by the other session's account, it saved the changes before that instruction was relayed
to it. No further fix was made afterwards.

## 4. Factual grounding (KNOWN LIMITATION)

**The grounding pipeline does not guarantee complete factual accuracy.** It can drop genuine source
information and keep unsupported or distorted claims. The local 7B model judges both claims and
sentences.

- **Sample of 20 suspected drops** by the word-overlap rule (random seed 20261206; one reading, not
  independent): **5 genuine information losses, 8 duplicates, 5 equivalent paraphrases, 2 uncertain.**
  Lost: a condition "subject to company policy" (twice, the same pair), the year 1926, the example
  "insurance", and what the spinning jenny did. In one uncertain case the kept claim wrongly places
  Manchester's factory towns "in India". **This is a small sample, not a reliable estimate of the
  overall error rate.** File:
  `apps/api/var/evidence-2026-12-05/corpus-eval/dropped_sample20_labelled.json`.
- On 1,999 stored claims of 39 lessons (supported and general-knowledge claims):

  | Rule | Claims dropped | holding words no kept claim has |
  | --- | ---: | ---: |
  | Committed | 460 | 264 |
  | Old rule used by the earlier re-render | 541 | 336 |
  | Present tree, measured before the 02:32 change | 454 | 251 |

  The 251 are **possible** losses, not confirmed ones.
- **Fixed on 6 December:** claims with opposite words ("raises" and "lowers the pressure") were merged
  (`claim_dedupe.opposite`; a short word list, not complete); two topics could be topped up with one
  fact.
- **Not fixed, deliberately left:** the legacy word rule still merges "left" and "right ventricle",
  and "security" and "system testing" (the two expected failures in the test run).
- **Earlier lossy merges (29):** they map to claims in 17 projects of database `edutoon`. The earlier
  re-render lost one claim only under the old rule, `01a24761-beac-706a-b4bf-83ffb5789c59` ("Solar
  panels produce electricity more efficiently in bright sunshine"), and one near-duplicate sentence.
- In the candidate lesson, 5 claims were dropped; by one reading none lost information. Its missing
  facts come from topic selection, writing and the sentence check.

## 5. Mandatory human review

**Comparing the source with the script in Script Studio is a required approval step before any
generated video is used for teaching or employee training.** The reviewer checks facts, dates,
conditions, qualifications, unsupported claims and omissions, then watches and listens to the video.
The generated script is a draft requiring human approval, not verified educational content.
Procedure: [operations.md](operations.md#human-review-is-required-before-any-teaching-or-training-use).

The software does **not** enforce the comparison: approval is one confirmation click, and publishing
a training module only requires an approved script. Script Studio shows claims, not source passages
(those are on the Claims page), and the wording cannot be edited. From the code, an approved script
has no _Write a new version_ button.

Verified present in [operations.md](operations.md), [user-guide.md](user-guide.md) and
[monday-takeover.md](monday-takeover.md).

## 6. Topics, coverage and slides

- **Topic variability (KNOWN LIMITATION):** topic extraction is not deterministic. The same source can
  produce different topics, wording and numbers of sections. The two latest runs gave 6 and 5 lesson
  sections; code also changed between them, so that pair does not isolate the cause. Never promise
  the same result from a rerun.
- **Coverage (PARTIAL):** 10 accepted topics, 5 with their own section: 3 full, 4 concise (two
  narrated only inside other sections), 3 omitted to fit the length. "Renewable Energy" (21.2 s) and
  "Solar Power" (22.4 s) are under the 23 s minimum because all their verified statements are already
  narrated.
- **Closing slide, 80-character truncation (KNOWN LIMITATION):** when a scene fails its checks, the
  plain-text fallback shows at most three lines and cuts each at 80 characters
  (`domain.storyboard_provenance.safe_text_only_content`). That is why an earlier closing slide showed
  3 of 6 topics although all six were narrated. The candidate's closing lists all five of its topics,
  but the fallback is unchanged and the fault can recur. The storyboard was not rebuilt and the video
  was not regenerated to address it.

## 7. Tests

Logs are in `apps/api/var/evidence-2026-12-06/` (not in Git). Automated tests replace the language and
embedding models with stand-ins; they are not end-to-end evidence.

### Are these results still current? Yes

Checked 6 December about 03:20: no file under `apps/api/src`, `tests`, `alembic`, `scripts`,
`apps/web` or `packages` was modified after the second backend run started (02:36), except the
generated `next-env.d.ts`, which the web build rewrote and which was restored. The hashes of
`scripts.py`, `repetition.py` and `claim_dedupe.py` equal those recorded in that run's log. The full
suites and the build were therefore **not rerun**.

**After the commit (11:20), rechecked 11:2x:** the same holds for `f5eeb0e`, with one qualification.
The commit holds the source and test changes **together with** the documents; it is not a
documentation-only commit, because the code had never been committed before. Every non-document
file in it was last modified before the second backend run started, and the tree is clean, so the
committed code is the code that was tested. **The commit itself was not independently retested** (no
clean checkout, no rerun), and 12 files were stored with LF line endings where the tested working
copies had CRLF (section 13).

### Backend

Command, run in `apps/api`: `.venv/Scripts/python.exe -m pytest -rsxfE`

| Run | Time | Collected | Passed | Failed | Skipped | Expected failures | Exit code |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| First (`backend-full.log`) | 02:08:40-02:29:34 (1240.31 s) | 7174 | 7137 | **9** | 26 | 2 | 1 |
| Second, current source (`backend-full-2.log`) | 02:36:24-02:54:40 (1082.84 s) | 7176 | **7148** | **0** | 26 | 2 | **0** |

The two extra tests in the second run are new regression tests.

- **Skipped (26):** 24 scene-layout cases "too large for a half region by design"
  (`test_domain_visual_layout.py`); 1 idempotency case that does not apply to the session-token route;
  1 needing symbolic links, which this system does not allow.
- **Expected failures (2):** `test_similar_vocabulary_with_another_meaning_is_kept_apart[left-and-right]`
  and `[sibling-kinds]`, the legacy rule's known limit.

#### The nine first-run failures (none failed in the second run)

Causes are read from the log's errors; "test data" means the fixture builds long scripts from repeated
sentences, which the new sentence removal strips.

| Test | Error | Likely cause |
| --- | --- | --- |
| `test_script_budget_planning.py::test_a_topic_that_loses_all_its_narration_to_the_cut_is_omitted_not_missing` | `assert ([])` | test data (84 sentences removed) |
| `test_script_word_limit.py::test_a_script_of_exactly_500_words_is_accepted_unchanged` | job failed: `UnsourcedSegmentError`, "Script segment 2 has no supported citation and is not marked connective" | **product fault:** removal left a fragment its citation could not carry; led to the `stands` check |
| `...::test_a_writer_that_overshoots_is_brought_within_500_by_whole_passages[false]` | stored text did not match the expected passages | test data |
| `...::test_a_writer_that_overshoots_is_brought_within_500_by_whole_passages[true]` | same | test data |
| `...::test_937_words_from_the_writer_end_within_500_in_a_new_script` | same | test data |
| `...::test_an_overlong_single_passage_is_cut_after_its_500th_word` | expected text had 303 more words | test data |
| `...::test_the_final_gate_fails_a_job_whose_script_is_still_over_and_saves_nothing` | job failed with `KeyError: 'truncated'` | test data: the shortened script never reached the final gate, and the test's stand-in for the cut returns a report without that key |
| `...::test_a_failed_generation_never_touches_the_approved_script` | `'superseded' == 'approved'` | test data: the shortened script was no longer over the limit, so the job succeeded |
| `...::test_the_production_default_of_500_words_is_what_runs_when_nothing_overrides_it` | `assert 197 > 500` | test data |

**What the green result does not show:** the word-limit tests (and the budget-planning test above) now
switch repeated-sentence removal **off**. The diff of those two files changes no assertion, but those
tests no longer exercise sentence removal together with the word limit. Removal has its own tests,
including the two new regression tests.

### Web

| Check | Command (in `apps/web`) | Time | Result |
| --- | --- | --- | --- |
| Tests (PASS) | `pnpm exec vitest run` | 02:55:03-02:56:10 | 48 files, 526 passed, 0 failed, exit 0 (`web-vitest.log`) |
| Production build (PASS) | `pnpm run build` (Next.js 15.5.25) | 02:57:32-02:58:17 | compiled, types and lint step passed, 10/10 static pages, exit 0 (`web-build.log`) |

Run one at a time after the backend run, with Node 22.23.2 and pnpm 11.24.0, using the local
`.env.local`. The build rewrote the generated file `next-env.d.ts`; it was restored and its checksum
matches the one taken before the build.

### Other checks

| Check | Status | Note |
| --- | --- | --- |
| `ruff check`, `ruff format --check` (`apps/api`) | PASS | rerun 6 December about 03:25: clean, 465 files formatted |
| `mypy src` (strict, as in `[tool.mypy]` and `make lint`) | PASS | command `cd apps/api && uv run mypy src`; run 6 December 11:24:46-11:24:50 on `f5eeb0e` with a clean tree; **exit code 0**; output `Success: no issues found in 190 source files`. Nothing was suppressed or filtered. It finished in 3.6 s because mypy reuses its incremental cache and rechecks only files whose size, time or content changed; a full uncached run was not made. Log: `apps/api/var/evidence-2026-12-06/mypy.log` |
| API contract (`export_openapi.py --check`) and generated types | PASS | `openapi.json` up to date; types regenerated outside the tree match, ignoring line endings |
| Installation on a clean computer, other office laptops | NOT VERIFIED | |

## 8. Backup and data

### Fresh backup, 6 December 03:11 (PARTIAL: same disk)

Folder: `C:\Users\durge\edutoon-backups\edutoon-backup-20261206-031120`. 11,782 files,
3,043,426,377 bytes (about 3.0 GB). **It is on the same physical disk as the application, is not
encrypted, and is not an independent backup.**

| Part | Contents | Verification |
| --- | --- | --- |
| Databases | `edutoon`, `edutoon_handover`, `edutoon_qa`, `edutoon_audit_render`, three leftover migration-test databases, `postgres`; handover schema; migration history (all at 0025) | the four application databases restored into a throwaway in-memory container with no network or volume: all 29 tables identical in row count and content fingerprint (16,678 / 1,156 / 16,309 / 16,605 rows). The other dumps: listing read only |
| Stored files | every object of the four application and two audit-render buckets: 5,671 | each compared with live storage: size and MD5, and a SHA-256 re-read for the 15 multipart videos; 0 mismatched, 0 missing, 0 extra |
| Files the databases refer to | | `edutoon` 2554 of 2554, `edutoon_handover` 181 of 181; uploaded-file SHA-256 values all match |
| Working tree | 6,055 files, including `.git`, `apps/api/var` (voices, evidence, candidate video), documents | SHA-256 against the source at copy time: 0 missing, 0 differing |
| Git | `source.bundle`, uncommitted patch and new files | bundle verifies; clone passes `git fsck`, 212 commits, same refs; bundle plus uncommitted work rebuilds all 728 files (621 identical, 107 differing only in line endings) |
| Manifest | `SHA256SUMS-complete.txt` | 11,781 entries, all match |

**Found during verification:** four uploaded PDFs that `edutoon_qa` (and its copy
`edutoon_audit_render`) refer to under `edutoon-uploads/qa/` are **not in live storage**, so no
backup can hold them. These are QA test data; why they are missing is not known. The databases used by
the application and by the handover runs are complete.

**Excluded:** `apps/api/.env` and `apps/web/.env.local` (secrets; no passphrase was supplied, so no
encrypted copy was made; the one non-placeholder secret found in them, the Clerk secret key, appears
in no backup file); `node_modules`, `.venv`, `.next`, `.next-qa`, caches and
`tsconfig.tsbuildinfo` (rebuilt); Ollama models and container images (names recorded); leftover
`edutoon-test-*` buckets; database roles; the outer duplicate project folder.

The backup was taken **before** the documents of this session were finished and before the three
mode runs (section 12); see the addendum under that section.

### What the 03:11 backup does not contain (checked 6 December, 11:2x)

| Not in the backup | Why |
| --- | --- |
| Commit `f5eeb0e` and the two documents edited at 11:19 | made at 11:20 and later; the backup's Git bundle holds `6ba58de` plus the work as uncommitted files |
| Project `01a24830-4ef9-7585-8082-2b9b74b34046` (Workflow 1) and its four jobs in `edutoon_handover` | created at 03:20, nine minutes after the backup |
| The mode-run logs, `mypy.log` and anything else written after 03:11 under `apps/api/var` | written later |

The 03:11 backup is therefore **PARTIAL**: valid for what it holds, stale for the rest. Nothing was
backed up again in this session (not requested; the next backup should wait for an approved drive,
and for a pause in any run). The independent backup remains **BLOCKED**.

### Earlier backups (not overwritten)

| Backup (under `C:\Users\durge\edutoon-backups`) | Taken | Size | Checksums |
| --- | --- | ---: | --- |
| `edutoon-backup-20261205-231918` | 5 Dec, 23:19 | 130 MB | 30 listed, all matched |
| `edutoon-backup-20261205-220931` | 5 Dec, 22:09 | 760 MB | 2574 listed, all matched |

Both are on the same disk and older than the 6 December changes. The backups folder also holds older
unencrypted copies of the API settings file (`api.env.*.bak`). An older safety copy sits in a personal
OneDrive folder (`C:\Users\durge\OneDrive\edutoon-safety-2026-12-05`). All were left as they are;
the owner and company should decide what happens to them.

**Independent backup: BLOCKED** on an approved, encrypted external drive (steps in
[readiness-report-2026-12-06.md](readiness-report-2026-12-06.md#independent-encrypted-backup)).

No project data, database or Docker volume was deleted or reset, and nothing was uploaded to any
cloud storage. Tests use scratch databases and buckets.

## 9. Security and identity

| Item | Status | Note |
| --- | --- | --- |
| Real Clerk sign-in | NOT VERIFIED | only test signing keys and forged tokens used; no authorised test account |
| Real invitation email and acceptance | NOT VERIFIED | |
| Employee and administrator permissions at the API | PASS | against the real API and database with a test signing key; the tests are in the full suite |
| A full video rendered while signed in as an employee | NOT VERIFIED | creation was permitted and queued only |
| Public repository `xTrapcoder/Edutoon-ai` | KNOWN LIMITATION | its history holds a personal email address; the local, unpushed history holds others; `origin` still points at it (section 14) |
| Authentication mode of this laptop | KNOWN LIMITATION | `ENVIRONMENT=development`; the development settings use no sign-in (`AUTH_MODE=anonymous` default) and name a personal address as the local workspace owner. Not a company configuration; a company installation uses `AUTH_MODE=clerk` and `ENVIRONMENT=production`, which have **not** been run |
| Default database and storage passwords | KNOWN LIMITATION | set company values |
| Web development server listens on all interfaces | KNOWN LIMITATION | use the firewall or the planned deployment on shared networks |
| Search of all Git history for live-looking Clerk, Anthropic or OpenAI keys and committed `.env` files | PASS | none found; a pattern search, not a full audit; one commit address is not a no-reply or example address |
| Unencrypted settings copies outside the project | KNOWN LIMITATION | `api.env.*.bak` in the backups folder; owner to decide |

## 10. Monday handover checklist

The single checklist is [monday-takeover.md](monday-takeover.md): required before company use,
required before production deployment, future improvements, tasks blocked on approval, tasks needing
an authorised account or drive, and the private-repository transfer. The real-account test list is in
[admin-and-security.md](admin-and-security.md#acceptance-checks-the-company-must-run-with-two-real-accounts).

## 11. Known limitations

1. Grounding does not guarantee complete factual accuracy.
2. Genuine source information can be lost.
3. Unsupported or distorted statements can survive.
4. Topic extraction varies between runs on the same source, including the number of sections.
5. Video length is approximate; the candidate was 27.5 % over its target.
6. A fallback slide shows at most three lines, each cut at 80 characters.
7. Some repeated content remains; paraphrases with different words are not removed.
8. The legacy de-duplication rule can merge claims that mean different things.
9. Diagrams are often dropped and replaced by text.
10. The script cannot be edited in Script Studio.
11. Human review is required by procedure; the software does not enforce it.
12. A two-minute lesson takes about half an hour on this laptop (local 7B model, 4 GB graphics card).
13. Output is limited to the verified local configuration, at most 1280x720 at 30 fps.
14. Real Clerk sign-in and invitation are not verified.
15. The project has not been transferred to an approved company-private repository; the work is
    committed once (`f5eeb0e`), locally, on one laptop, and `origin` is the public repository.
16. There is no independent backup until one is made and verified on an approved external drive.
17. Voice, encoder and codec licensing must be reviewed before commercial company use.
18. The sentence after the opening can be abrupt.
19. Test gap: the word-limit tests switch repeated-sentence removal off, so the two features are not
    exercised together in that path.
20. Three videos exist from this handover: the pasted-text candidate (section 2), the PDF + Keywords
    video (section 12A) and the Keywords Only video (section 12B). PDF Only was interrupted. No video
    has had a human review.
21. A job interrupted by a shutdown stays `running` until stale-job recovery runs on the next enqueue
    (after one hour by default); Workflow 1's script job is in that state in `edutoon_handover`.
22. The committed tree was not retested as a commit (section 13), and a Windows restart is pending
    again.


## 12. The three source-mode runs (6 December, 03:20 to 03:31)

Recovered from the job records of the databases, the run's own logs and the files on disk (read-only;
nothing restarted, repaired or deleted). Clock times are local (UTC+5:30); the worker and API logs
write UTC, so `22:00:42Z` is 03:30:42. Logs: `apps/api/var/evidence-2026-12-06/modes/` (`run.log`,
`pdf.log`, `worker.log`, `api.log`, `code-sha256.json`; not in Git).

**Pipeline completion and human approval are separate. For all three workflows, human content
approval is NOT VERIFIED: nothing was reviewed, because no script was finished.**

| | 1. PDF Only: `vaccines.pdf` | 2. PDF + Keywords: `bridges.pdf` | 3. Keywords Only |
| --- | --- | --- | --- |
| Started | **Yes**, 03:20:53 (runner log), project created 03:20:55 | **No record** | **No record** |
| Completed | **No.** 3 of the 7 pipeline stages succeeded (evidence, topics, claims); the script stage did not finish | no | no |
| Pipeline status | **PARTIAL** (interrupted) | **NOT VERIFIED** | **NOT VERIFIED** |
| Database actually used | `edutoon_handover` (the only database holding the project; no project or job was created on or after 5 December in `edutoon`, `edutoon_qa` or `edutoon_audit_render`) | none | none |
| Video rendered | **No**: no render job, no `render_outputs` row, no render chunks, no `.mp4` written after 03:20 | no | no |
| Output path | none (logs only, above) | none | none |
| Can the output be opened and decoded | **Not applicable: there is no output** | not applicable | not applicable |

### Workflow 1 in detail

Project `01a24830-4ef9-7585-8082-2b9b74b34046`, title "QA-ACC 2026-12-06 pdf", status `processing`.
Source `vaccines.pdf` (3,823 bytes, 3 pages, read as text, no OCR; the copy in
`apps/api/var/final_inputs/`). One `POST /v1/projects` appears in the API log.

| Job | ID | Status | Started to finished |
| --- | --- | --- | --- |
| `build_evidence` | `01a24830-4fc5-7628-ad28-4f7a65f1743b` | succeeded | 03:20:55 to 03:21:01 |
| `extract_topics` | `01a24830-77d2-7a97-bd8f-9fd1654fd326` | succeeded | 03:21:05 to 03:23:03 |
| `extract_claims` | `01a24832-4fc5-714b-90a0-2df0960de934` | succeeded | 03:23:06 to 03:30:18 |
| `generate_script` | `01a24838-ee7c-7041-b9d5-f00df9b9dea9` | **`running`, never finished** (attempt 1) | started 03:30:20; last update 03:30:42 |

- **Results of the stages that finished:** 7 topics, all from the source (Introduction to Vaccines,
  Components of Vaccines, Types of Vaccines, How Vaccines Work, Memory Cells and Booster Doses, Herd
  Immunity, Historical Context of Vaccines); 51 claims: 40 supported, 8 partially supported, 3
  contradicted. These were read from the records and the run log; **nobody checked them against the
  PDF**, so they are not evidence that the lesson would be accurate.
- **The script:** a `scripts` row `01a24838-ee75-7dbe-97ce-bac6c4347945` exists with status `pending`
  and **0 segments**. The worker log's last meaningful line is the outline call at 03:30:42 (2 of 7
  topics selected, 5 omitted). No narration, storyboard or render job was ever queued.
- **Exit status and errors:** the runner wrote no end line and no exit status, and the job record has
  no error. The only error-like lines in the worker log are one transient local-model HTTP 500 during
  topic extraction (21:51:35Z = 03:21:35, attempt 1 of 3), retried automatically after 1.4 s; the
  job then succeeded. The API log has no error.
- **Why it stopped (probable, not proven):** Windows logged a clean shutdown (event 6006) at
  **03:31:14**, 32 seconds after the worker's last log line and 14 seconds after the API's last
  request, and the machine started again at **11:14:07**. No application process is running now.
  Who or what started the shutdown is not recorded here. This is the restart that the earlier
  documents listed as pending, and it happened during a run. Windows again
  reports a restart as pending. Whether the shutdown was chosen or automatic is not recorded.
- **State left behind:** the `generate_script` row still says `running`, about eight hours after its
  last update. Recovery runs only when the next job is queued (after one hour by default). It was
  **not** touched here; to continue, follow the operational rule in `CLAUDE.md` (set it back to
  `queued` by hand and restart the worker) **only after** the owner decides. These are test data in a
  test database.

### Workflows 2 and 3

No project, source, job or log line exists for `bridges.pdf` or for a Keywords Only project from
this run, in any of the four databases, in the API log (one project-creating request in all) or in
the worker log. `bridges.pdf` (3,987 bytes) is present in `apps/api/var/final_inputs/`. The
runner evidently stopped, or was stopped, during Workflow 1; the order and plan of the later two are
not recorded. **They were not restarted** (instruction). Workflow 2 was later run again from a clean
start (section 12A); Workflow 3 was run later (section 12B).

Do not mistake older records for these runs: `edutoon` holds October 2026 projects called "Final M1 -
How vaccines work", "Bridges ..." and several keyword projects, and `edutoon_qa` holds keyword checks.
They belong to earlier sessions, are not part of this handover run and are not verified by it (database
details in section 15).

## 12A. Workflow 2, PDF + Keywords, second attempt (6 December, 11:48 to 12:13)

Run after the restart at 11:14, from the committed tree (`196cdda`, clean before and after; the
start-of-run code hashes are in `code-sha256-at-start.txt`). Driver: `scripts/e2e_acceptance.py
--mode both`, exit code 0. **Pipeline completion, a decodable video, and human approval are separate
results; only the first two are established.**

| Item | Result |
| --- | --- |
| Database / project | `edutoon_handover`; project `01a24a00-fe69-7ee5-967c-5d36b8115024`, title "FINAL-RUN 2026-12-06 pdf+keywords bridges" |
| Input | `bridges.pdf` (4 pages, 2,504 characters, read as text, no OCR); keywords Suspension bridges, Arch bridges, Cable-stayed bridges; `en-IN`; target 120 s; horizontal; the local model (`qwen2.5:7b-instruct`) |
| Pipeline | **PASS**: every job `succeeded`, no error recorded |
| Video | **PASS (file)**: `apps/api/var/evidence-2026-12-06/final-run/both/both.mp4` |
| Human content approval | **PENDING HUMAN REVIEW**: nobody has read the script, watched the video or listened to the narration |

| Job | ID | Started to finished |
| --- | --- | --- |
| `build_evidence` | `01a24a00-ff19-7c51-b568-d69f29e9f6dd` | 11:48:29 to 11:48:35 |
| `extract_topics` | `01a24a01-272d-7b91-8d55-25ba03adb101` | 11:48:39 to 11:50:30 |
| `extract_claims` | `01a24a02-eb25-78b0-8a26-1509b4b9eda0` | 11:50:36 to 11:54:08 |
| `generate_script` | `01a24a06-380c-79a1-8ff4-5900dd84e53a` | 11:54:12 to 12:03:35 |
| `synthesise_voice` | `01a24a0e-d726-7558-94e6-7840fec86809` | 12:03:37 to 12:04:02 |
| `generate_storyboard` | `01a24a0f-5213-753b-894c-798110b15f62` | 12:04:08 to 12:12:51 |
| `render_video` | `01a24a17-6472-79ef-bf9f-006265ba99e3` | 12:12:57 to 12:13:13 |

**Technical check of `both.mp4`** (`ffprobe` and a full `ffmpeg` decode to a null sink with
`-xerror`, 6 December, 12:1x; exit code 0, no decode errors): 4,519,824 bytes; H.264 High level 3.1,
1280x720, yuv420p, 30 fps constant, 4,093 frames (matches 136.44 s x 30); AAC-LC mono 22.05 kHz;
duration 136.44 s (video 136.43 s, audio 136.44 s); audio present, mean -17.3 dB, peak -1.4 dB (the
render is limited to -1.5 dBFS before encoding; the measurement is rounded); SHA-256
`4aac336cdc0e8ef96f52f17074ccb2b962ea224fe0d8c5e63b5f3076847eb32d`. Range streaming returned 206.
Six frames were looked at (opening, a bullet slide, a quote slide, a cable-stayed slide, a beam slide,
the closing slide): text legible, logo, topic badge and footer present. **Not checked: playing the
video in a player, and how the narration sounds.**

**Topics.** Four, all four fully covered (coverage: 4 full, 0 concise, 0 omitted). The model added
"Beam Bridges" from the source (page 1); it is taught last, after the three keywords.

**Claims.** 27: 24 supported, 2 partially supported, 1 unsupported. The 1 unsupported claim was not
traced to a sentence; the checks that follow removed or rewrote unsupported narration (the worker log
records one rewrite for Cable-stayed bridges).

**Script against the PDF** (my reading, one reader; script text saved in `both-script-text.txt`, slide
text in `both-storyboard-scenes.txt`, beside the video):

| Finding | Detail |
| --- | --- |
| Duration | 127.6 s estimated, **136.4 s narrated, 13.7 % over the 120 s target** (an approximate target, not a guarantee) |
| Unsupported statement | Segment 9 and its slide: "Compression makes the bridge stiffer; stiffness helps the bridge resist wind better." The PDF gives stiffness as a separate reason (less cable, stiffer), not as a result of compression. The slide repeats it as two bullets |
| Loose wording | Segment 1 "a flexible deck under tension" (the PDF puts the tension in the main cables); segment 10 "more economical" without "than suspension bridges"; segment 4 "equal and opposite" where the PDF says "an equal force" |
| Missing facts | Suspension: spans over 1,000 m, the Akashi Kaikyo Bridge (1,991 m), wind-tunnel testing, what anchorages are. Beam: the 75 m limit, "economical only for short spans". Cable-stayed: tension adjusted during construction. Arch: the curve turns the downward load into an outward push |
| Repetition | Segments 5 and 6 both say Roman stone arch bridges and aqueducts; the opening sentence is shown twice on screen (scenes 0.0 and 0.1); most slides repeat the title card's wording in the bullets that follow |
| Invented figures or names | None found: the numbers (200 to 800 metres, two thousand years) are in the PDF. No solar or weather statement appears in this video |
| Slides | Three scenes had a diagram dropped and replaced by text (`visual_dropped`: hangers, load path, cable-stayed bridge) and three others used the provenance fallback; no scene shows a drawn diagram. The closing slide is titled "Final-Run": the closing title is the project's own title, shortened, so it reads as intended only when users give projects meaningful names |
| Order | Segments follow topic order, not the PDF's page order (Beam Bridges is last) |

**Limits of this review.** One reader, text and six frames only, a four-page test document. It does
not replace the mandatory review in section 5, and it is not approval. The script's `approved` status
was set automatically by the test driver at 12:03:36; no person approved it.

### What is verified about video output

Three videos have been made and decoded during this handover: the pasted-text candidate (section 2),
the PDF + Keywords video (section 12A) and the Keywords Only video (section 12B). **PDF Only** remains
**PARTIAL** (interrupted at the script stage by the 03:31 shutdown). For the PDF modes the stages up
to claim verification **PASS** as pipeline steps with the local model.

## 12B. Workflow 3, Keywords Only (Photosynthesis), 6 December 12:17 to 12:55

Run from the committed tree (`196cdda`; no source file changed). Driver: `scripts/e2e_acceptance.py
--mode keywords`. **Pipeline completion, a decodable video and human approval are separate results;
only the first two are established.**

**Shared-resource warning.** Another session ran a second Keywords Only project (water cycle, project
`01a24a18-d6c5-706e-a6f2-3a700ebabb91`) on the same API (:8002) and the same single worker, started
at 12:14, three minutes before this one. The two runs took turns on the worker, both runners wrote
the shared `final-run/keywords-run.log` (**interleaved; not evidence for either run**), and both
write `final-run/keywords/keywords.mp4` by default. **Everything below comes from this project's own
database records.** The file was attributed to this project only after its size (3,495,948 bytes)
and duration (110,210 ms) matched this project's `render_outputs` row; the other project's row is
3,557,885 bytes and 112,286 ms. The water-cycle run is not verified here (its own six job rows read
`succeeded` and it has a render row; nothing of it was opened, changed or retried).

**Ownership, established independently (6 December, 12:5x, read-only).** (1) The `render_outputs` row
`01a24a3e-4e90-7f6c-959d-21d43df30abf` names project `01a24a1b-7deb-7f1a-aaa3-f482237ef023`, script
`01a24a23-9310-79d2-b5c2-ff0731d39e4d` and job `01a24a3e-1955-72ac-a323-a716f48b9c5e` (this project's
`render_video` job), and its storage key is `projects/01a24a1b-.../renders/01a24a23-.../horizontal-high.mp4`
in the `edutoon-outputs` bucket. (2) That object was downloaded straight from storage by that key:
3,495,948 bytes, written 07:25:27 UTC, SHA-256 `3e667ba8401f36656dec421250923a77987ed9c27d86b0cda27260d89a1e35c3`.
(3) The copy `photosynthesis-01a24a1b.mp4` and the runner's `keywords.mp4` have the same SHA-256; the
water-cycle copy differs (`13154b03...54e7`). The row's `output_hash` is a fingerprint of the render
inputs, not a digest of the file. Ownership: **established** by database and storage records; the shared
log was not used.

| Item | Result |
| --- | --- |
| Database / project | `edutoon_handover`; project `01a24a1b-7deb-7f1a-aaa3-f482237ef023`, title "FINAL-RUN 2026-12-06 keywords only"; script `01a24a23-9310-79d2-b5c2-ff0731d39e4d`; render output `01a24a3e-4e90-7f6c-959d-21d43df30abf` |
| Input | keywords Photosynthesis, Chlorophyll, Calvin cycle; no document; `en-IN`; target 120 s; horizontal; the local model (`qwen2.5:7b-instruct`) |
| Pipeline | **PASS**: 6 of 6 jobs `succeeded` on attempt 1, no error recorded (there is no `build_evidence` job in this mode) |
| Voice | `en_IN-navgurukul_spicor-medium`, 17 segments, all `ready`, none marked as a temporary substitute (`script_segment_audio`); local Piper, no paid service |
| Video | **PASS (file)**: `apps/api/var/evidence-2026-12-06/final-run/keywords/photosynthesis-01a24a1b.mp4`, a byte-identical copy (same SHA-256) of the `keywords.mp4` the runner wrote |
| Human content approval | **PENDING HUMAN REVIEW**: nobody has read, watched or listened to it. The script's `approved` status was set by the test driver |

| Job | ID | Started to finished | Worker time |
| --- | --- | --- | --- |
| `extract_topics` | `01a24a1b-7e95-7404-bd9b-07b3a266a385` | 12:24:13 to 12:25:07 (queued 12:17:25) | 54 s |
| `extract_claims` | `01a24a22-922a-70c0-9424-6a97a0cef347` | 12:25:30 to 12:26:12 | 42 s |
| `generate_script` | `01a24a23-931c-7076-a505-34d3114abb39` | 12:33:58 to 12:43:51 | 9 min 53 s |
| `synthesise_voice` | `01a24a33-c5d9-70d9-ade2-67c5cc5e8e83` | 12:44:11 to 12:44:22 | 11 s |
| `generate_storyboard` | `01a24a34-3c8f-7553-806c-cef33308e309` | 12:44:28 to 12:55:12 | 10 min 44 s |
| `render_video` | `01a24a3e-1955-72ac-a323-a716f48b9c5e` | 12:55:14 to 12:55:27 | 13 s |

The first job waited 6 min 48 s in the queue (12:17:25 to 12:24:13) behind the other project's script
job. The script job made 52 local-model calls (28,580 input and 3,715 output tokens; 44 of them the
sentence-support check).

The worker took about **22 min 37 s** of job time. The wall-clock time (12:17:25 to 12:55:27, 38
minutes) includes the wait behind the other session's jobs, so it is not the time a single run
needs. Claims: 21, all `general_knowledge` (expected: there is no source).

**Technical check of the copy** (`ffprobe`, full `ffmpeg` decode with `-xerror`, 6 December, 12:5x;
decode exit 0, no errors): 3,495,948 bytes; H.264 High level 3.1, 1280x720, yuv420p, 30 fps constant,
3,306 frames (matches 110.21 s x 30); AAC-LC mono 22.05 kHz; duration 110.21 s; mean volume -16.9 dB,
peak -1.4 dB; no silence of 2 s or longer. Six frames and the last frame were looked at (opening,
title and bullet slides, a Calvin cycle slide, the closing slide): text legible, logo, topic badge
and footer present, the closing bullets appear one by one and all three show by the end. A second,
independent run of the checks at 12:5x agreed: the decode counted 3,306 frames with exit 0, the audio
stream alone decoded with exit 0, and `silencedetect` (-45 dB, 1.2 s) and `blackdetect` (0.8 s)
found nothing. Free memory read 1,098 MB of 16,069 MB after the run, with the local model still
loaded. **Not checked: playing it in a player, and how the narration sounds.**

**Duration.** 110.2 s narrated against the 120 s target: **8.2 % under**. The script's estimate was
91.1 s, so the estimate was 17 % below the real narration (the estimate is approximate).

**Content review: general knowledge only, no source document.** Nothing here was compared with a
source, because Keywords Only has none. This is one reader's reading of the script (saved as
`photosynthesis-01a24a1b-script-text.txt`) and slides (`photosynthesis-01a24a1b-storyboard-scenes.txt`,
both beside the video) against ordinary biology knowledge; it is not a check against a trusted
reference, which the company procedure requires (operations.md).

| Finding | Detail |
| --- | --- |
| Notice shown on screen | The script opens with a spoken notice that the lesson is general knowledge and unchecked. **The screen shows only "final-run" for those 10 seconds**, so a viewer without sound never sees it |
| On screen, not in the narration | Slide 13.1 says "Also known as the Calvin-Benson cycle". The narration says only that Melvin Calvin discovered it. The fact is real, but the check that is meant to keep slide text inside the narration did not stop it |
| Imprecise or simplified | "Carbon dioxide is converted into glucose" (the cycle makes a three-carbon sugar first); "produces glucose from carbon dioxide and ATP, NADPH" presents ATP and NADPH as raw materials, when they carry energy and reducing power from the light-dependent stage; "discovered it" omits Benson and Bassham. The light-dependent stage and water are never mentioned, although the lesson says oxygen is released |
| Repetition | "Essential for the growth ... of plants" three times (segments 6, 9, 12); chlorophyll's job (light energy) in segments 3, 7 and 8; three slides repeat a whole narration sentence as their title (scenes 6.0, 8.0, 10.0) |
| Audience | "RuBP", "NADPH" and "enzyme-catalyzed" are used with no explanation, in a lesson that starts with "Plants use sunlight to make food" |
| Wording | "color" (US spelling) in an `en-IN` lesson; the project convention for user-facing copy is British English |
| Title text | The opening title is "final-run" and the closing title is "Final-RUN": both come from the project's own title (here a test name), so real projects need meaningful titles |
| Diagrams | One scene (3.0) had its diagram dropped and two (1.1, 9.1) used the provenance fallback. The illustration scenes were then looked at (section 12B-2): none shows a drawn diagram |
| Order and coverage | Three topics, all taught; the closing lists them |

**What is not established.** That the statements are correct beyond the points above, that a subject
expert would approve them, and how the voice sounds. Automatic vocabulary and grounding checks
cannot establish that a sentence is true or that cause and effect are right; they passed this script.

## 12B-2. Workflow 3, second verification pass (6 December, 12:56 to 13:10)

A second reader repeated and extended the checks of section 12B against the same project, using only
read-only database queries, a read-only download from storage and local media tools. Nothing was
restarted, retried, queued, edited or deleted; no source file was changed; no other workflow was
touched. The four kinds of result are kept apart. **None of them is human acceptance.**

### Automated checks (made by the pipeline itself)

| Item | Result |
| --- | --- |
| Jobs | 6 of 6 `succeeded`, attempt 1, no error (`extract_topics`, `extract_claims`, `generate_script`, `synthesise_voice`, `generate_storyboard`, `render_video`). A Keywords Only project has no `build_evidence` job, so the "seven" of the PDF modes is six here |
| Script | 17 segments, 205 words (the 500-word limit applies to this mode and was met), `shortfall_reason: evidence_limited`; sentence check judged 36 sentences, 4 rewrites, 1 sentence removed (restated as the nearest verified claim) |
| Coverage report | `complete: false`: 2 topics full, 1 concise. Chlorophyll has 14.5 s against the 23 s minimum and the floor top-up added nothing (`met: false`): only five claims were selected for it |
| Storyboard | `outcome: complete`, 17 of 17 segments, 0 failed, 21 local-model calls (114,803 input and 2,498 output tokens). Counters: 3 dropped visuals, 4 empty diagrams, 5 trimmed scene texts, 2 text and 2 visual provenance fallbacks. The scene file carries only three of those flags (scenes 3.0, 1.1, 9.1); **the counters were not reconciled with the scene file** |
| Render | `outcome: complete`, 27 chunks rendered, 0 reused, assembly 1.5 s; the render's own probe (H.264 High 3.1, 1280x720, 30 fps, 3,306 frames, AAC mono 22.05 kHz, 110,210 ms) equals what was measured again below |

### Technical verification (made here, with tools)

| Check | Result |
| --- | --- |
| Ownership | `render_outputs` row `01a24a3e-4e90-7f6c-959d-21d43df30abf` holds this project's id, script and `render_video` job; the object `projects/01a24a1b-.../renders/01a24a23-.../horizontal-high.mp4` in `edutoon-outputs` was downloaded by that key again: 3,495,948 bytes, SHA-256 `3e667ba8401f36656dec421250923a77987ed9c27d86b0cda27260d89a1e35c3`, identical to `photosynthesis-01a24a1b.mp4` and to the runner's `keywords.mp4`. Nothing was attributed by name, date or appearance |
| Container and streams | `ffprobe`: H.264 High level 3.1, 1280x720, yuv420p, 30/30 fps, 3,306 frames, start 0.000 s, 110.200 s; AAC-LC mono 22,050 Hz, start 0.000 s, 110.210 s (10 ms longer than the video, within one frame); container 110.210 s, 253,766 bit/s, `faststart` set |
| Full decode | `ffmpeg -xerror` over the whole file: exit 0, no error output |
| Defects | no black frame of 0.3 s or more; no silence of 0.8 s or more at -45 dB. Four static stretches of 4 to 8 s (the opening title 2 to 10 s, 23.9 to 32.2 s, 32.2 to 36.7 s, 101.9 to 106.1 s) are still slides held while the narration plays, which is how this renderer draws text slides, not a freeze |
| Audio and picture in step | the 16 pauses between segments end at 10.19, 16.98, 23.86, 32.19, 36.67, 42.34, 47.10, 54.31, 58.23, 62.03, 64.91, 69.56, 79.20, 84.43, 92.77 and 101.95 s, which is where the storyboard starts scenes 1.0 to 16.0 (10.2, 17.0, 23.9, 32.2, 36.7, 42.3, 47.1, 54.3, 58.2, 62.0, 64.9, 69.6, 79.2, 84.4, 92.8, 101.9 s). Every segment begins on the picture it belongs to; a person has not confirmed it by watching |
| Frames | 17 frames, from the first second to the last, read as two contact sheets (`apps/api/var/evidence-2026-12-06/final-run/keywords/frames-photosynthesis/sheet_a.png` and `sheet_b.png`, not in Git). Text is legible at 1280x720, logo, topic badge and footer present on every frame, the closing frame is mid-fade. The `t*.png` files in that folder were not made here and were not looked at |
| Illustration scenes | scenes 3.0, 4.0 and 9.1 (the "illustrated" template) were looked at: **each is only a sentence in large type; no diagram is drawn anywhere in the video** (the leaf, the oxygen bubbles and the chlorophyll the storyboard describes do not appear). Nothing misleading is shown, but the visuals add nothing to the narration |
| Opening scene | during the 10.2 s spoken "general knowledge, not checked against a source" notice the screen shows only the title "final-run" (confirmed on the frame at 1 s) |
| Audio level | whole file: mean -16.9 dB, RMS -16.9 dB, peak -1.37 dBFS (2 samples at the peak), flat factor 0: no clipping, no sustained silence |
| Narration structure | 17 `script_segment_audio` rows, all `ready`, none a temporary substitute, summing to 110,210 ms, which is exactly the container duration. The pauses fit the script: 5 of about 0.4 s are the gaps inside the five two-sentence segments (0, 2, 3, 7, 16) and 17 of about 0.6 s are the 16 gaps between segments plus the end. No stretch is missing or doubled **in structure** |
| Voice | `en_IN-navgurukul_spicor-medium` (Piper, local; its `.onnx` and `.json` are in `apps/api/var/piper-voices/`; single speaker, 22,050 Hz; its phonemes come from the `en-us` espeak table). No speech recogniser was used, so the **words actually spoken were not transcribed** |
| Pronunciation (proxy only) | Piper's own phonemiser turns "Photosynthesis", "Chlorophyll" and "Calvin cycle" into ordinary English sounds. **"ATP, NADPH" becomes the non-words /ˈætp/ and /nˈædf/** and "ribulose-1,5-bisphosphate" is read "ribulose one five bisphosphate", all in segment 15 and on its slide. This is a **probable audible defect, not confirmed by listening** |

### Timing (database records)

| Job | Queued | Ran |
| --- | --- | --- |
| `extract_topics` | 6 min 48 s | 54.4 s |
| `extract_claims` | 20.8 s | 42.7 s |
| `generate_script` | 7 min 44 s | **592.8 s (9 min 53 s)** |
| `synthesise_voice` | 14.8 s (includes the driver's approval step) | **10.8 s** |
| `generate_storyboard` | 1.3 s | **643.8 s (10 min 44 s)** |
| `render_video` | 1.1 s | **12.8 s** |

Worker time **1,357 s (22 min 37 s)**; waiting 909 s (15 min 10 s); wall clock 12:17:25 to 12:55:27, **38 min 2 s**.
The long waits before the first and third job fit a single worker shared with another session's
project; the worker log was not used to prove it. A project alone on the worker would take about the
worker time. One run, not a benchmark.

### Content review (one reader; general knowledge only, no source document)

This is a reading of the script against ordinary biology knowledge. It is not source-document
verification (there is no source) and not a check against a trusted reference.

| Question | Finding |
| --- | --- |
| All three keywords covered | yes: Photosynthesis (segments 2 to 6), Chlorophyll (7 to 10), Calvin cycle (11 to 15), then the closing. The closing lists them |
| Scientifically wrong statements | none outright. Correct: light energy captured by chlorophyll, oxygen released, glucose produced, green pigment, Calvin cycle in the stroma, regenerates RuBP, enzyme-catalysed, named after Melvin Calvin |
| Misleading or loose relationships | (1) "produces glucose from carbon dioxide and ATP, NADPH" lists ATP and NADPH as inputs like carbon dioxide; they carry energy from the light-dependent stage, which the video never explains; (2) "carbon dioxide is converted into glucose" skips the three-carbon sugar; (3) "This energy is used for photosynthesis" (segment 8) is circular, because capturing the energy is part of photosynthesis; (4) "gives leaves their green colour" never says why (it reflects green light); (5) "oxygen is released" without water as its source |
| Missing | water and carbon dioxide as the inputs of photosynthesis, the light-dependent stage, the link between chlorophyll and the Calvin cycle's ATP and NADPH, a plain definition of "stroma" and "RuBP" |
| Unsupported or invented | no invented numbers or names. The slide fact "Calvin-Benson cycle" is not in the narration (section 12B). Spelling "color" is not Indian or British English |
| Repetition | "essential for growth/survival of plants" is said in segments 6, 9 and 12; chlorophyll's role in segments 3, 7 and 8; the Chlorophyll topic has three one-line segments (8 to 10, about 2.7 s estimated each) |
| Fit for a two-minute video | **length: yes** (110.2 s, 8.2 % under 120 s). **Depth: thin**: 205 words, the Chlorophyll part is below the minimum length, and the visuals are text only. Usable as a draft, not as teaching material before human review |
| Consistency of script, narration and video | script and narration match by construction (17 segments, sum 110,210 ms); the storyboard has a scene for every segment, in order (27 scenes, first at 0 ms, last ends at 110.2 s, none missing, none doubled); the video matches the storyboard timing. Content is consistent except the on-screen fact and the spoken notice noted above |

### Human acceptance

**PENDING HUMAN REVIEW.** Nobody has played the video, listened to the narration or confirmed the
science. The script was set to `approved` by the test driver at 12:43:56, not by a person (the
human-review step is documented in operations.md but the software does not enforce or test it).
This pass establishes that the file is valid, owned by this project and structurally consistent with
its script; it does not establish that the lesson is correct, well spoken or fit for teaching.

### Memory and hardware (read-only snapshot at 13:0x, after the run)

15.7 GB installed, **0.96 GB free**; Windows paging file 27.5 GB allocated, 7.3 GB in use, **8.9 GB
peak since the machine started** (section 12C records an earlier 6.4 GB); the 4 GB graphics card held
2.4 GB (local models still loaded); disk C: 80 GB free of 454 GB. The memory was not sampled during
the run, so no new minimum is claimed; the 370 MB low reported earlier is an observation of another
run. These are measurements on one machine, **not a minimum specification, and a smaller laptop was
not tried**.

## 12B-3. Readiness assessment (6 December, from the evidence above; no new run was made)

| # | Question | Status | Evidence |
| --- | --- | --- | --- |
| 1 | PDF Only | PARTIAL | `vaccines.pdf`: evidence, 7 topics and 51 claims succeeded; script interrupted by the 03:31 shutdown; no video. It was **not rerun today** |
| 2 | PDF + Keywords | PASS (pipeline, file) / PARTIAL (content) | `bridges.pdf`, 4 pages: 7 jobs, 136.4 s video, 24 min 51 s; findings in section 12A |
| 3 | Keywords Only | PASS (pipeline, file) / PARTIAL (content) | this section; 110.2 s, 22 min 37 s of worker time; general knowledge, no source |
| 4 | Pasted Text | PASS (file) / PARTIAL (content) | from the earlier evidence: 153 s candidate against 120 s (27.5 % over), 28 min 29 s, 40 scenes; the sentence-check passed a distorted claim (section 2); not rerun today |
| 5 | Tests | PASS (recorded 02:36 to 02:58, nothing rerun today) | backend 7148 passed, 26 skipped, 2 expected failures, 0 failed; web 526 passed; build exit 0; `mypy src` clean (190 files). Run on the code before commit `f5eeb0e`, not on the commit (section 13) |
| 6 | Local Ollama | USED | `qwen2.5:7b-instruct`; Keywords run: 52 script calls and 21 storyboard calls, all local |
| 7 | Piper | USED | all 17 segments, local, no paid service |
| 8 | Paid AI APIs | NOT REQUIRED in the verified local configuration | observed only local calls; the two API keys remain required settings (placeholders) that the local backend never uses |
| 9 | Rendering reliability | GOOD on a small sample | three videos from this handover that were decoded here or in the earlier sections (candidate, bridges, Photosynthesis) decode with exit 0 and probe-equal metadata; never a long or 10-minute video in this handover; the player was not tried |
| 10 | Database and file persistence | PASS (observed) | records survived the 03:31 shutdown and 11:14 restart; this run's output was retrieved from storage by key after the run; the earlier backup matched 181 of 181 referenced files (section 8) |
| 11 | Hardware limits | OBSERVED, not a minimum | row above; one Dell G15 (i7-12700H, 15.7 GB, RTX 3050 Ti 4 GB); memory nearly exhausted during generation; an 8 GB office laptop was **not** tested and is not claimed to work |
| 12 | Time for a two-minute video | MEASURED | 22 min 37 s (Keywords), 24 min 51 s (PDF + Keywords), 28 min 29 s (pasted text) of generation, one at a time; the script and storyboard take about nine of every ten minutes |
| 13 | Limitations for employee use | LISTED | section 11 and 12C; additionally: the notice on a general-knowledge lesson is spoken but not shown; a text fact can appear on a slide that the narration does not say; no diagram is drawn by the local model's storyboard; acronyms such as ATP and NADPH are probably mispronounced; the first and last slide show the project's title; every video needs human review that the software does not enforce |

**Company handover readiness: NOT READY for unsupervised employee use; READY as a supervised pilot** on
this laptop with the human review step, the open decisions in section 11 and the owner actions in
[monday-takeover.md](monday-takeover.md). No change was made to the application today.

## 12C. Turnkey office-laptop criteria (stated 6 December; evidence so far, nothing changed today)

The company expects a ready-to-use application on its office laptop, with no terminal, Git or Docker
work. These are the ten criteria, each answered only from what was actually observed. **No change
was made to satisfy them: no shortcut, no auto-start, no installation.**

| # | Criterion | Status | Evidence |
| --- | --- | --- | --- |
| 1 | Starts reliably on the office laptop | NOT VERIFIED / not turnkey | the launcher is `scripts\start-edutoon.ps1` (PowerShell); there is no desktop shortcut and no auto-start for the API, worker or web app on this laptop (Docker Desktop starts at sign-in); that script runs the web app in development mode; never tried on the office laptop |
| 2 | Recovers after a normal restart | PARTIAL | records survived a Windows shutdown (03:31) and restart (11:14); a job interrupted by it stayed `running` and was not resumed (section 12); services were started by hand afterwards; no planned restart-and-start test |
| 3 | Employee can use it without help | NOT VERIFIED | no non-technical person has used it; the user guide exists |
| 4 | PDF in, complete video out | PASS (one small case) | `bridges.pdf` (4 pages) became a 136.4 s video (section 12A). A 50-page PDF was not tried here |
| 5 | Output valid and content-accurate | PASS (valid) / ISSUES FOUND (content) | sections 12A and 12B |
| 6 | Files and records persist | PARTIAL | database records and projects from earlier sessions persisted across the restart; stored video files after a restart were not specifically checked |
| 7 | No paid API or infrastructure | PASS (observed) / BLOCKED (licences) | the worker's logs show only local Ollama calls; sign-in is off in this mode. Piper, FFmpeg/x264, H.264/AAC and the voice licences are still a company decision |
| 8 | Hardware | OBSERVED, not a minimum | this laptop: Dell G15, Core i7-12700H (14 cores, 20 threads), 15.7 GB memory, GeForce RTX 3050 Ti with 4 GB, 27 GB Windows paging file (peak use 6.4 GB). Free memory fell to about 370 MB to 1.3 GB during runs. Models: qwen2.5:7b (4.7 GB), qwen2.5:3b, bge-m3. A smaller machine was not tried |
| 9 | Time for a two-minute video | MEASURED | about 25 min (PDF + Keywords, 4-page PDF, 24 min 51 s) and about 23 min of worker time (Keywords Only). The script (about 9 to 10 min) and storyboard (about 9 to 11 min) take most of it; narration is under 30 s and the render is about 15 s |
| 10 | Remaining limitations that affect normal use | LISTED | section 11, plus: every video needs human review before use; script wording cannot be edited; diagrams are often drawn as text; one generation at a time is advised; two sessions or users share one worker and take turns |

## 13. Commit `f5eeb0e` and test provenance (checked 6 December, 11:2x)

| Item | Result |
| --- | --- |
| Branch | `feat/pasted-text-source` |
| HEAD | `f5eeb0ec328db4d10ed5b922a786f9abd6fe92cc`, parent `6ba58de` |
| Working tree | clean (`git status --short` prints nothing) |
| Author, time | the local Git user, 6 December 2026 11:20:39 +0530 |
| Contents | **60 files (23 new, 37 changed), 4,683 insertions, 144 deletions**: 15 API source files, 16 API test files (5 new), 7 web files (2 of them tests; the user-admin page and shell), 4 scripts (`backup-edutoon.ps1`, `check-laptop.ps1`, `backup_files.py`, `e2e_acceptance.py`), 9 documents under `docs/handover/`, 6 other documents (`CLAUDE.md`, `README.md`, `apps/api/README.md` and three under `docs/`), and `docker-compose.yml`, `.env.example` and `packages/contracts/index.ts` |
| Secrets and personal files | none found by a pattern search of the commit's changes and of the untracked files before the commit; no `.env`, backup, dump or video file in it |
| Pushed | **no** |

### Did any source or test file change after the last successful test runs?

**No file under the source or test trees changed after the second backend run started.**

| Evidence | Value |
| --- | --- |
| Backend, second run | started 02:36:24, ended 02:54:39: **7148 passed, 26 skipped, 2 expected failures, 0 failed**, exit 0 (`backend-full-2.log`) |
| Web tests | started 02:55:06: 48 files, **526 passed**, exit 0 (`web-vitest.log`) |
| Web production build | ended 02:58:17: exit 0 (`web-build.log`) |
| Newest non-document file in the commit | `services/scripts.py` and `tests/test_script_word_limit.py`, modified 02:32:30, **before** the backend run started |
| Files changed after 02:54:39 outside `var/` and caches | only `apps/web/next-env.d.ts`, rewritten by the web build and identical to the tracked file (the tree is clean) |
| Hashes | `scripts.py`, `repetition.py`, `claim_dedupe.py` and `storyboard.py` hashes recorded at 03:20 equal the working files; the first three also equal the committed blobs |

**Conclusion (confirmed, with two limits).** The last successful backend and web runs covered the
source and test state that was then committed as `f5eeb0e`. The commit is **not** a documentation-only
commit: it is the first commit of all of that code, together with the documents. Only the documents
(this file and `monday-takeover.md`, and `install.md` before the commit) were edited after the test
runs. Limits:

1. **The commit itself was not independently retested.** No clean checkout was made and no suite was
   rerun on `f5eeb0e`; the evidence is timestamps, hashes and a clean tree.
2. **Line endings.** Git converted 12 files from CRLF to LF as it stored them (its own warnings;
   confirmed for `storyboard.py`, whose committed hash differs from the tested file): `.env.example`,
   `CLAUDE.md`, `README.md`, `apps/api/README.md`, `apps/api/scripts/e2e_acceptance.py`,
   `domain/narration_support.py`, `domain/storyboard_provenance.py`, `services/storyboard.py`,
   `worker/dispatch.py`, `tests/test_script_support_check.py`, `apps/web/lib/api/training.ts` and
   `packages/contracts/index.ts`. `git diff --ignore-cr-at-eol HEAD` shows no difference, so the text
   is identical apart from line endings, which neither Python nor TypeScript reads as meaning; but
   those exact bytes were not what the tests ran.

Also, the candidate video was made by slightly older code than the committed source (section 3), and
no video has been made from `f5eeb0e`.

## 14. Git remote (checked 6 December, 11:2x)

| Remote | Address | Push | Fetch |
| --- | --- | --- | --- |
| `origin` | `https://github.com/xTrapcoder/Edutoon-ai.git` | the **public** repository | the same |

- **Nothing was pushed** and no remote was added, removed or changed, in this session or by the commit.
  `f5eeb0e` exists only in this laptop's repository (and not in the 03:11 backup).
- **Never run a bare `git push`, or push to `origin`:** the public repository's history already holds a
  personal email address, and this commit and its parents hold more (section 9).
- **Required before any push:** the company creates a **private** repository under a company
  organisation, confirms ownership and who may read and write, and the owner approves the transfer and
  gives the repository's address. **Status: BLOCKED** (no repository supplied, no approval). The steps
  are in [monday-takeover.md](monday-takeover.md#company-private-repository-transfer): add the address
  as a **new** remote named `company`, leaving `origin` as it is until the owner and company decide
  whether to archive it or make it private.

## 15. Database starting point (checked 6 December; detail in [install.md, 4.4](install.md#44-which-database-a-new-installation-uses-checked-6-december-2026))

| Database | What it is | In a new installation? |
| --- | --- | --- |
| `edutoon` | the one configured database (`docker-compose.yml`, `.env.example`, the backup script's default); a new installation creates it **empty** and migrates it to 0025; no migration inserts data | **yes, empty**: the company's starting database |
| `edutoon_handover` | **test database**: the pasted-text acceptance runs, the candidate video's project and Workflow 1; not named by any configuration or script | no |
| `edutoon_qa`, `edutoon_audit_render` | test databases (UI-QA launcher; an audit copy) | no |
| three `edutoon_migration_test_*` | empty migration-test leftovers | no |

- **PASS (software default):** a new installation starts empty, from the configuration, the migrations
  and the empty test databases. **NOT VERIFIED:** a clean-computer installation was never run.
- **NOT VERIFIED (company decision):** whether the company starts empty (recommended) or inherits
  anything from this laptop. This laptop's `edutoon` holds October to November test projects (vaccines,
  bridges, keywords), 18 anonymous sessions and four named accounts.
- **Authentication status:** real Clerk sign-in and invitation email are **NOT VERIFIED** (no
  authorised test account); the laptop runs without sign-in in development mode (section 9).
