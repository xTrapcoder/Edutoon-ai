# Handover readiness report

**Later results from 6 December are in [final-validation-2026-12-06.md](final-validation-2026-12-06.md);
where the two differ, that file is the current one.**

Written on the night of 5 December 2026, before the company takeover on 7 December. All evidence was
produced on one laptop. Nothing was committed, pushed or deployed.

Statuses: **PASS** verified with the evidence given; **PARTIAL** only part of it verified, or it works
with a stated defect; **FAIL** tried and did not meet the requirement; **NOT VERIFIED** not tried, or
tried only against a stand-in; **BLOCKED** needs something only the company or the owner can supply.

**Two work sessions share this project folder.** The first (this report) did backup, permissions,
network security, the pasted-text run, tests and handover documents. The second is fixing the content
defects of that video, testing the other three source modes and checking real sign-in. Its changes
are uncommitted in the same folder and **are not covered by the test results below** unless it says so
under [Video-quality session](#video-quality-session).

## Summary

**The project is not ready to be declared complete.** It can be handed over for continued internal
work on the tested laptop. Company use by several people waits on real sign-in, a company repository,
an independent backup, licence decisions and a person watching and listening to the videos.

| Requirement                                      | Status       | In short                                                                        |
| ------------------------------------------------ | ------------ | ------------------------------------------------------------------------------- |
| Local backup, checked by restoring               | PARTIAL      | restored and compared; same disk, taken before the day's later changes          |
| Independent backup on company storage            | BLOCKED      | no external drive or company storage; passphrase for settings not chosen        |
| Employees create videos, without admin powers    | PASS         | on the real API and database, with a test sign-in key                           |
| Real Clerk sign-in, invitation email             | NOT VERIFIED | only test keys have been used                                                   |
| Pasted text to video                             | PARTIAL      | the whole pipeline ran; the first video had three content defects               |
| PDF, keywords, PDF + keywords end to end         | NOT VERIFIED | assigned to the second session                                                  |
| A person watching and listening                  | NOT VERIFIED | nobody has listened to the narration                                            |
| Indian-English voice                             | PARTIAL      | renders and decodes; sound not judged; licence open                             |
| British-English voice                            | NOT VERIFIED | installed; not rendered in this pass                                            |
| Security fixes (sign-in mode, host check, ports) | PASS         | tested; ports checked on the running services                                   |
| Backend and web tests                            | PARTIAL      | see [G](#g-testing): production build and a rerun after the latest edits remain |
| Readiness of this laptop                         | PASS         | readiness script: 0 to fix, 2 warnings                                          |
| Other office laptops                             | NOT VERIFIED | none available                                                                  |
| Release to a company private repository          | BLOCKED      | no company repository or approval yet                                           |
| Deployment                                       | not done     | plan only, as instructed                                                        |

## A. Project completion

- **Source modes.** Keywords, PDF, PDF + keywords and pasted text are offered. Only pasted text was
  run end to end by this session. Automated tests cover all of them, with language models replaced
  by stand-ins, so they are not end-to-end evidence.
- **Employees create videos.** Employees can now create and generate their own projects. Projects are
  private to their owner; nobody else, administrators included, can open one. A new **Users** page
  lets administrators invite people, change roles, and suspend or reactivate accounts. No database
  migration; existing accounts and projects are unchanged.
- **Presenter** stays optional and off by default.

### Pasted-text run (isolated database `edutoon_handover`)

Project `01a24701-102d-748f-9d45-1bcef19d84c1`, script `01a2470d-cbd9-7db2-aba4-2ac68d285a03`,
language `en-IN`, target 2:00. Input: about 2,100 characters on solar, wind and water power.

| Stage                   | Time  | Result                                          |
| ----------------------- | ----- | ----------------------------------------------- |
| Read and index the text | 6 s   | done                                            |
| Topics                  | 198 s | 10 accepted                                     |
| Claim checking          | 616 s | 87 model calls; 57 supported, 18 partial, 2 not |
| Script                  | 548 s | 74 calls; coverage 3 full, 3 concise, 4 omitted |
| Narration               | 10 s  | Indian-English voice, no substitute             |
| Storyboard              | 278 s | final attempt; 15 calls                         |
| Render                  | 20 s  | 123.6 s of video, 4.1 MB                        |

About 36 minutes of elapsed time in all, which includes an interrupted storyboard attempt and a
pause of about 4 minutes when the disk filled. The video:
`apps/api/var/review/handover-2026-12-05/pasted-text-enIN.mp4` (kept).

Reading the text and looking at still frames (not watching or listening) showed: facts matching the
input, but an abrupt opening ("Solar power does not generate electricity at night."), a repeated
solar explanation, a diagram that explains nothing, and a closing that names the lesson title as a
topic. The first three are with the second session.

## B. Performance

Measured, on the table above. Language-model stages are almost all of the time; rendering is not the
bottleneck. The 4 GB graphics card cannot hold the whole 7B model. **No optimisation was applied and
no before/after benchmark was run.** No quality setting was changed to gain speed. The credible route
to faster lessons is a computer with a larger graphics card; that has not been measured.

## C. Voice quality

| Voice                                           | Technical check                                                             | Listening    |
| ----------------------------------------------- | --------------------------------------------------------------------------- | ------------ |
| Indian English `en_IN-navgurukul_spicor-medium` | used in the pasted-text video; mean -16.7 dB, peak -1.4 dB, no long silence | NOT VERIFIED |
| British English `en_GB-cori-medium`             | model present                                                               | NOT VERIFIED |

Neither voice was changed. Licences (details in `docs/licensing-review-2026-10-31.md`): the Piper
engine is GPL-3.0-or-later; the Indian voice model is declared AGPL-3.0 and **the rights in its
training speech are unknown**; the British voice's repository is tagged MIT and its card describes
the recordings as public domain. Using either in company material is a company decision: **BLOCKED**.

## D. Video quality

Output profiles are unchanged: Final 1280x720 / 720x1280, Preview 640x360 / 360x640, 30 fps. The
pasted-text video checked out as H.264 High level 3.1, 1280x720, 30 fps, AAC-LC mono 22.05 kHz,
123.57 s, 0 decode errors, no long black stretch, and partial (`Range`) requests answered. Vertical
shape, Preview quality and a video near the 10-minute limit were **not run** in this pass. Human
review: **NOT VERIFIED**; use `docs/human-review-checklist.md`.

## E. Office laptop

`scripts/check-laptop.ps1` on the development laptop (i7-12700H, 16 GB, RTX 3050 Ti 4 GB, Windows 11):
0 to fix, 2 warnings (1.6 GB memory free at that moment; sign-in switched off). Minimum and advised
specifications are in [install.md](install.md); anything below the tested machine is unverified, as is
any other computer. Installation from scratch on a clean computer has not been rehearsed.

Disk space is the main hazard: during a model run free space fell to 245 MB once, largely Windows
swap, while a backup and checks were also running. Unloading the model released space and no data was
lost. 65 GB was free at the end of 5 December. Keep at least 25 GB free before generating.

## F. Security

Done and tested:

- Sign-in cannot be switched off (`AUTH_MODE=anonymous`) outside development or test unless
  explicitly overridden.
- The single-computer workspace shortcut also requires a loopback `Host` header.
- Postgres, Redis and MinIO now accept connections from this computer only. Checked on the running
  services: record and object counts unchanged, connections from the network address refused.
- Role and ownership rules are enforced by the API on every route.

The ten required authorisation cases (tests against the real API and database; Clerk replaced by a
test signing key):

| Case                                              | Status                                                       |
| ------------------------------------------------- | ------------------------------------------------------------ |
| 1. Administrator can invite and manage users      | PASS                                                         |
| 2. Employee can create a project                  | PASS                                                         |
| 3. Employee can generate a video                  | PARTIAL: permitted and queued; no full render as an employee |
| 4. Employee cannot invite or delete users         | PASS                                                         |
| 5. Employee cannot make themselves administrator  | PASS                                                         |
| 6. Employee cannot use administrator addresses    | PASS                                                         |
| 7. Employee cannot open another person's project  | PASS ("not found")                                           |
| 8. Requests without sign-in are refused           | PASS                                                         |
| 9. Expired or invalid sessions are refused        | PASS                                                         |
| 10. Direct API requests cannot bypass the web app | PASS                                                         |

Open:

- Real Clerk accounts: NOT VERIFIED.
- The web development server listens on all network interfaces by the Next.js default (not changed,
  not tested). The API and data services do not. Use the Windows firewall, or the deployment in
  [deployment.md](deployment.md), on shared networks.
- Database and storage passwords still default to development values; set company ones
  ([admin-and-security.md](admin-and-security.md)).
- A scan of the working tree found only placeholder secrets; `.env` files and voice models are ignored
  by Git. Three documents had personal email addresses, now replaced in the working tree; **local and
  published history still contain them**.

### The existing GitHub repository

`xTrapcoder/Edutoon-ai` is **public**. Nothing from this handover pass was sent to it. Earlier on
5 December, each step with the owner's approval: a one-commit branch `fix/remove-personal-email`
(`e00a212`) was pushed, `master` was fast-forwarded to it, and the public branches
`feat/pasted-text-source` and `backup/step2-piece3`, both already contained in `master`, were deleted.
On the evening of 5 December the remote listed `master` and `fix/remove-personal-email` (`e00a212`),
`deck-engine` (`9ec7319`) and two pull-request references. The published history still holds a
personal email address, and earlier commit metadata holds others. These changes were not reversed.

## G. Testing

| Command                                         | When (5 December)         | Result                                                 |
| ----------------------------------------------- | ------------------------- | ------------------------------------------------------ |
| `uv run pytest` (whole backend, `apps/api`)     | 22:33-23:08               | 7078 passed, 26 skipped, **1 failed**, exit 1 (35 min) |
| the failed test, corrected, run alone           | after                     | 2 passed (its file)                                    |
| focused permission and security tests           | earlier                   | 296 passed                                             |
| `pnpm exec vitest run` (`apps/web`)             | 23:09-23:11               | 48 files, 526 passed                                   |
| ESLint, `tsc` (web)                             | evening                   | exit 0                                                 |
| `ruff check`, `ruff format --check`, `mypy src` | before the second session | passed (mypy: 187 files)                               |
| `scripts/export_openapi.py --check`             | about 23:20               | contract up to date, exit 0                            |
| `scripts/check-laptop.ps1`                      | about 23:14               | 0 to fix, 2 warnings, exit 0                           |

The failure was an old test expecting employees to be refused project routes; it now checks that they
are refused administration. The whole suite was not rerun after that one-file correction.

Skipped (26, the same number as the earlier full run that listed reasons): 24 scene-layout cases
"too large for a half region by design", 1 idempotency case that does not apply to the session-token
route, 1 needing symbolic links, which this system does not allow.

**Not run:** web production build; generated TypeScript types comparison; a separate migration
up/down rehearsal (no migration changed; head is 0025); a clean-machine installation. All gates must
be rerun after the second session's edits and before any release.

Logs: `apps/api/var/evidence-2026-12-05/` (not in Git).

## Backup

`C:\Users\durge\edutoon-backups\edutoon-backup-20261205-220931` (753 MB). **Status: PARTIAL.**

Verified:

- Git bundle: all 11 references match; a clone reached `6ba58de` (212 commits); `git fsck` clean.
- Database dump restored into a throwaway database: counts equal (22 users, 50 projects, 69 scripts,
  37 videos, 2063 claims, 2151 audit rows, 44 uploads, 889 narration rows; migration 0025) and
  content hashes equal. The throwaway database was then removed.
- 2554 stored files (652 MB) present with matching sizes and checksums where recorded; a sample
  video, training video, 184-page PDF and narration file restored through a throwaway bucket,
  identical and decodable.
- `SHA256SUMS.txt`: 2572 of 2572 match.

Limits:

- **Same disk as the application. It is not an independent backup.**
- Taken at 22:09, before most of the day's later changes (see the snapshot under
  [Later code snapshot](#later-code-snapshot)).
- The QA database was dumped, but QA-only stored files (about 1.2 GB) were not copied.
- Settings files (`.env`) are **not** included: encrypting them needs a passphrase only the owner
  should choose.
- AI models and container images are recorded by name only.
- An older safety copy exists in a personal OneDrive folder
  (`C:\Users\durge\OneDrive\edutoon-safety-2026-12-05`). It was not deleted. The owner and company
  should decide what happens to it.

To make the independent backup, with the company's external drive (here `E:`), with no video being
generated:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\backup-edutoon.ps1 -Destination E:\EduToonBackups -IncludeSecrets
```

Checking and restoring: [operations.md](operations.md).

### Later code snapshot

`C:\Users\durge\edutoon-backups\edutoon-backup-20261205-231918` (130 MB): development database
dump, voices, Git bundle and the uncommitted work as it stood at 23:19. No stored files and no
settings. Checked: 30 of 30 checksums match; the dump's table of contents reads (not restored); the
bundle with the patch and new files rebuilds the uncommitted tree, matching the working folder apart
from line endings in some files and four files the second session edited after the snapshot began.
Same disk. **Take a new backup after both sessions have finished.**

## H. Git and release

- Branch `feat/pasted-text-source`, head `6ba58de`, 12 commits ahead of the public `master`, all kept.
  It does not yet contain `e00a212` (a trial merge earlier in the day was clean).
- All of this pass's work, and the second session's, is **uncommitted**.
- Release steps, once the company supplies a private repository and approves: let both sessions
  finish; rerun every gate; review `git status`; commit; add the company remote under a new name;
  push there only. Never push to the public repository.
- History contains personal email addresses and the company logo is in the local commits. Whether to
  publish full history to the company repository, or a fresh history, is the company's choice;
  nothing was rewritten.

## I. Deployment

Not deployed. [deployment.md](deployment.md) sets out the options; the recommendation is one
company-owned server in the office with Clerk sign-in. No free cloud tier examined can run the local
AI model. Prices and free-tier terms there come from web searches on 5 December and need confirming.
Linux, server operation and the suggested server specification are untested.

## J. Monday handover

Checklist: [monday-takeover.md](monday-takeover.md). Decisions and items only the company or owner can
supply:

1. A company private Git repository, and permission to push.
2. A company Clerk application; one real administrator and one real employee to verify sign-in,
   invitation email and the employee restrictions.
3. An external drive or company storage, and a backup passphrase kept in the company password store.
4. Written decisions on the voice licences, Piper, FFmpeg/x264 (GPL) and H.264/AAC patents, and
   whether Docker Desktop needs paid seats.
5. A person to watch and listen to a video in each mode and each voice.
6. Whether the personal OneDrive copy and the public repository are to be dealt with.

## Video-quality session

Written by the second session. Changes are uncommitted.

### Defects, causes and fixes

| Defect                  | Cause                                                                                                                                                                                     | Fix                                                                                                                                                                              |
| ----------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Abrupt opening          | The writer's introduction was rejected by the sentence check; the rule that reads a claim out instead chose a **negated** claim sharing most of its words. Nothing guaranteed an opening. | A fixed opening made only of the accepted main topic titles, when a script does not name its subject itself. A claim that denies a rejected sentence is never read in its place. |
| Solar explanation twice | Two overlapping topics held the same facts in other words, below the word-overlap threshold of the claim de-duplication; the writer told both.                                            | A claim or sentence is now dropped when another tells everything it does. **A paraphrase with words of its own is kept**, so some repetition can remain (see the corpus check).  |
| Meaningless diagram     | A diagram whose picture had been rejected was still drawn, as its loose words in numbered boxes.                                                                                          | Such a scene is left out, or replaced by the narration as text; label pills with no picture are removed. Older storyboards are rebuilt on their next run (rules version 4).      |

Files (all under `apps/api`): `domain/repetition.py`, `domain/script_opening.py`,
`services/text_similarity.py` (new); `domain/claim_dedupe.py`, `domain/narration_support.py`,
`domain/script_openers.py`, `domain/storyboard_provenance.py`, `services/scripts.py`,
`services/storyboard.py`, `worker/dispatch.py`, `core/config.py` (`SCRIPT_FIXED_OPENING`, on by
default); `README.md`, `.env.example`, `tests/conftest.py`. No migration. No renderer or quality
setting changed.

### Corpus check of the repetition rule

Read-only, over all 1,999 supported or partly supported claims of 39 stored lessons (86,156 claim
pairs inside lessons). "Lost" means: removed by the rule, beyond what the committed word-overlap rule
already removes, and no kept claim holds all its words. The hand column is one reading by the second
session of whether information really disappeared; it is not an independent review.

| Rule                                                   | Pairs merged | Extra claims removed | Lost (by words) | Lost (read by hand) |
| ------------------------------------------------------ | -----------: | -------------------: | --------------: | ------------------: |
| First version (shared words and close embeddings)      |          136 |                  110 |              98 |                  35 |
| With a guard for sibling subjects (used by the re-run) |          126 |                  103 |              91 |                  29 |
| **Final: only what another claim tells in full**       |        **5** |                **6** |           **0** |               **0** |

Wrong merges of the earlier versions, all kept apart by the final rule: "cable-stayed bridges use
straight cables" removed for a suspension-bridge claim; "omnivores eat both plants and animals" for a
herbivore claim; "canals and railways" for a claim about railways only; "the Factory Act ... mandated
some schooling" for one without schooling; "Finance processes after HR verifies" for the reverse order.
In the first version also living and non-living (biotic and abiotic) factors, and unit testing for
security testing.

| Check                                 | Candidate pairs | Merged: committed word rule | First | Guarded | Final |
| ------------------------------------- | --------------: | --------------------------: | ----: | ------: | ----: |
| Negation differs                      |              65 |           17 (now 0, fixed) |     2 |       0 |     0 |
| Convergent against transform boundary |               1 |                           0 |     1 |       0 |     0 |
| Living against non-living factors     |               3 |                           0 |     2 |       0 |     0 |

- **Duplicates found.** The final rule removes 6 claims the word rule did not (bubble sort, canals,
  Python's 1991 release twice, Python lists, photovoltaic silicon). All their words are in a kept
  claim; "created in 1991" survives only as "created ... and first released in 1991". The earlier
  versions also caught about 60 true paraphrases that the final rule now leaves: **fewer repetitions
  were traded for losing nothing**.
- **A fault in the committed word rule, found and fixed:** it merged claims that differ in negation,
  for example "prior approval is mandatory" with "sales employees do not need prior approval", and
  supervised with unsupervised learning. It now also keeps claims with different figures apart.
  Claims dropped by de-duplication: 460 before, 455 with the final rules.
- **Not fixed:** that older rule still treats claims sharing half their words as one, and 264 of the
  claims it removed (before this fix) hold words that no kept claim has. This predates this work and
  needs its own decision.

Evidence: `apps/api/var/evidence-2026-12-05/corpus-eval/` (not in Git).

### Re-render of the same input

Made with the guarded version of the repetition rule, **not the final one**:
`apps/api/var/review/handover-2026-12-05/after/text.mp4` (4,535,066 bytes; the old video is kept).
23:28:52 to 00:13:25, about 44.5 minutes (old run about 36): evidence 2 s, topics 186 s, claims
674 s, script 1,206 s (with a length correction pass), narration 15 s, storyboard 544 s, render 19 s.

| Measure             | Old            | New            |
| ------------------- | -------------- | -------------- |
| Duration / frames   | 123.6 s / 3707 | 140.1 s / 4203 |
| Format              | 720p, 30 fps   | 720p, 30 fps   |
| Decode errors       | 0              | 0              |
| Mean / peak volume  | -16.7 / -1.4   | -16.8 / -1.4   |
| Silences over 1.2 s | none           | none           |

Findings from reading the new narration, stored scenes and sampled frames. **Nobody has watched or
listened to it: human video and audio review is NOT VERIFIED.**

- **Opening:** no longer abrupt ("Today, we will learn about solar power."), but it names only solar
  although the lesson also covers wind and water.
- **Repetition: not fixed.** "No electricity at night" is said three times and "converts sunlight
  into electricity" twice. The final rule would not remove these either (different words).
- **Diagrams:** the three loose-word diagrams are gone; no meaningful diagram replaced them.
- **Closing slide:** lists three of the six topics the narration names.
- **Coverage:** full 3, concise 4, insufficient 3, omitted 2. Four solar and wind topics stayed
  under the minimum length.
- **Source facts missing from the narration:** the generator making the electricity, why turbines
  stand on towers, storm switch-off (also missing before), water released through the turbine (the
  old video had it) and returning to the river, quick start and grid balance, drawbacks of dams, and
  the closing summary on renewables.

### Tests

New test files cover repetition, opening, opening and repetition in script generation, and diagrams.
The repetition tests were rewritten when the rule was narrowed, and the contradiction cases added.
Three existing tests were updated: two for the new diagram behaviour, and one whose example sentence
was itself a repeat. On the final tree: 48 tests in five focused files, `ruff check`, `mypy src`
(190 files), web type check and lint passed. The storyboard and support-check files (75 tests) passed
before the final rule change and were not rerun by this session. **This session did not run the full
backend suite, the web tests or the web production build** (another session reported taking these
over; see its results). **PDF Only, Keywords Only and PDF + Keywords: NOT VERIFIED here.**

### Real sign-in (Clerk)

**NOT VERIFIED** for sign-in, roles, invitations and employee restrictions with real accounts: no
authorised test account was provided, no sign-in was attempted and the secret key was not used.

Checked without signing in (isolated database): both `.env` files hold test-mode Clerk settings; the
configured key address answers with one signing key; the web key and the API issuer name the same
instance; with `AUTH_MODE=clerk` the API answered 401 on `/v1/projects` and `/v1/admin/users` to no
token, a malformed token and two forged tokens, and 404 to a visitor-session request.

To verify, with two real test accounts: set `AUTH_MODE=clerk` and build the web app with
`NEXT_PUBLIC_AUTH_MODE=clerk`; put the administrator's address in `ADMIN_BOOTSTRAP_EMAILS`; sign in
as the administrator; invite the employee from **Users**; sign in as the employee. Check that the
employee can create a video and has no **Users** page, that each cannot open the other's project
address, and that a suspended employee is refused.

### Independent encrypted backup

**BLOCKED**: no approved external drive. The backup script encrypts only the settings files; the
database, documents and videos are copied as they are, so the **drive itself must be encrypted**.
This laptop runs Windows 11 Home, which can open a BitLocker drive but not set one up.

1. The company supplies an approved drive, already encrypted: hardware-encrypted, or BitLocker
   switched on from a company Windows Pro or Enterprise computer.
2. Unlock it and confirm that it is not the laptop's own disk (`E:` here; expect `USB`):

   ```powershell
   Get-Partition -DriveLetter E | Get-Disk | Select-Object FriendlyName, BusType
   ```

3. With Docker running and no video being generated, run the backup and choose a passphrase that is
   kept in the company password store, not on the drive:

   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts\backup-edutoon.ps1 -Destination E:\EduToonBackups -IncludeSecrets
   ```

4. Check every copied file against its checksum (no output means all match):

   ```powershell
   $B = "E:\EduToonBackups\<folder>"; Get-Content "$B\SHA256SUMS.txt" | ForEach-Object { $h, $p = $_ -split '  ', 2; if ((Get-FileHash -LiteralPath (Join-Path $B $p)).Hash -ne $h) { "BAD $p" } }
   ```

5. Rehearse the restore into a throwaway database ([operations.md](operations.md)), eject the drive
   and store it away from the laptop.

Nothing was uploaded to any cloud storage, and nothing was deleted.
