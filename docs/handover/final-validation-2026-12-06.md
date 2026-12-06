# Final validation and handover, Sunday 6 December 2026

| Status | Meaning |
| --- | --- |
| **PASS** | verified, with the evidence given |
| **PARTIAL** | only part verified, or it works with a stated defect |
| **NOT VERIFIED** | not tried, or tried only against a stand-in |
| **BLOCKED** | needs something only the company or the owner can supply |
| **KNOWN LIMITATION** | a defect or restriction that is understood and not fixed |

**This is not a production-ready system and it does not guarantee factual accuracy.** Every generated
script and video is a draft that needs human approval. Nobody has watched or listened to a video from
end to end. Nothing was committed, pushed or deployed. All of the work is uncommitted on
`feat/pasted-text-source` (HEAD `6ba58de`).

Updated in the final stabilisation session, 6 December from 03:07: fresh backup, file re-checks, the
three remaining source modes, and consistency of the handover documents. No application source or
test file was changed in that session; only documents in `docs/handover/` were edited.

## 0. Project state at the start of the final session (03:07)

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
| Fresh local backup | PARTIAL | taken 03:11, verified and databases restored; **same disk** (section 8) |
| Independent backup | BLOCKED | no approved external drive |
| Real Clerk sign-in | NOT VERIFIED | no authorised test account |
| Real invitation flow | NOT VERIFIED | no authorised test account |
| PDF only, PDF + keywords, keywords only, end to end | NOT VERIFIED | automated tests only, with stand-ins for the models |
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
| `mypy src` | @@MYPY@@ |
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
| Public repository `xTrapcoder/Edutoon-ai` | KNOWN LIMITATION | its history holds a personal email address; the local, unpushed history holds others |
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
15. The project has not been transferred to an approved company-private repository; all work is
    uncommitted on one laptop.
16. There is no independent backup until one is made and verified on an approved external drive.
17. Voice, encoder and codec licensing must be reviewed before commercial company use.
18. The sentence after the opening can be abrupt.
19. Test gap: the word-limit tests switch repeated-sentence removal off, so the two features are not
    exercised together in that path.

