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
| Workflow 2, PDF + Keywords (`bridges.pdf`), end to end | NOT VERIFIED | **no record that it ever started**; no project, job, log line or video |
| Workflow 3, Keywords Only, end to end | NOT VERIFIED | **no record that it ever started** |
| Human approval of any content from these three runs | NOT VERIFIED | nothing reached a script that could be reviewed |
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
20. PDF Only, PDF + Keywords and Keywords Only have **not** been completed end to end on this laptop in
    this handover; the only completed video is the pasted-text candidate (section 12).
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
the worker log. `bridges.pdf` (3,987 bytes) is present in `apps/api/var/final_inputs/` and unused. The
runner evidently stopped, or was stopped, during Workflow 1; the order and plan of the later two are
not recorded. **They were not restarted** (instruction).

Do not mistake older records for these runs: `edutoon` holds October 2026 projects called "Final M1 -
How vaccines work", "Bridges ..." and several keyword projects, and `edutoon_qa` holds keyword checks.
They belong to earlier sessions, are not part of this handover run and are not verified by it (database
details in section 15).

### What is verified about video output

The only video made and decoded during this handover is the pasted-text candidate (section 2), which
is **none** of the three workflows above. PDF Only, PDF + Keywords and Keywords Only therefore remain
**NOT VERIFIED end to end**; for the PDF mode the stages up to claim verification **PASS** as
pipeline steps with the local model, and the script stage is unverified.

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
