# Takeover checklist, Monday 7 December 2026

"Owner" means whoever holds the company's accounts. Current statuses and evidence are in
[final-validation-2026-12-06.md](final-validation-2026-12-06.md).

## Status at 6 December 2026, 13:10 (rows 11:30 or earlier unless they name Workflow 2 or 3)

Evidence and wording for every row: [final-validation-2026-12-06.md](final-validation-2026-12-06.md).

| Item | Status | Detail |
| --- | --- | --- |
| Commit | PASS | `f5eeb0e` on `feat/pasted-text-source`, 60 files, tree clean; **local only, not pushed** |
| Backend tests | PASS | 7148 passed, 0 failed, 26 skipped, 2 expected failures (02:36-02:54) |
| Web tests, production build | PASS | 526 passed; build exit 0 (02:55-02:58) |
| `mypy src` | PASS | exit 0, no issues in 190 files (11:24) |
| Test provenance | PASS / NOT VERIFIED | no source or test file changed after the runs; **the commit itself was not retested**, and 12 files changed line endings when stored |
| Workflow 1, PDF Only (`vaccines.pdf`) | PARTIAL | interrupted at the script stage by a Windows shutdown at 03:31; **no video**; job `01a24838-ee7c-7041-b9d5-f00df9b9dea9` left `running` in `edutoon_handover` |
| Workflow 2, PDF + Keywords (`bridges.pdf`), pipeline and file | PASS (second attempt, 12:13) | all 7 jobs succeeded, no error; `apps/api/var/evidence-2026-12-06/final-run/both/both.mp4`, 1280x720, 30 fps, 136.4 s, 4.5 MB, decoded with no errors, audio present; job IDs in the validation report, section 12A; `edutoon_handover` |
| Workflow 2, content against the PDF | PARTIAL | 1 unsupported statement (compression makes the bridge stiffer, also on a slide), loose wording, missing facts, one repeated passage; 136.4 s against a 120 s target (13.7 % over) |
| Workflow 3, Keywords Only (Photosynthesis), pipeline and file | PASS (12:55) | all 6 jobs succeeded (Keywords Only has no evidence job), no error; ownership by the project's own render row, job and storage key; `apps/api/var/evidence-2026-12-06/final-run/keywords/photosynthesis-01a24a1b.mp4`, 1280x720, 30 fps, 110.2 s, 3.5 MB, decoded with no errors, audio present; about 23 min of worker time; project `01a24a1b-7deb-7f1a-aaa3-f482237ef023`, `edutoon_handover` (validation report, section 12B). A second Keywords Only run (water cycle) was made by another session and is not covered here |
| Workflow 3, second verification pass (13:10) | PASS (technical) / PARTIAL (content) | stored file re-fetched by the project's own storage key (same SHA-256); full decode exit 0; picture and narration start together at every segment; no clipping (peak -1.37 dBFS); 17 of 17 narration rows ready, voice `en_IN-navgurukul_spicor-medium`; **no diagram is drawn anywhere**; "ATP, NADPH" and "ribulose-1,5-bisphosphate" are probably mispronounced (phoneme check only; nobody has listened); script 592.8 s, storyboard 643.8 s, narration 10.8 s, render 12.8 s (validation report, 12B-2). Readiness assessment: 12B-3 |
| Workflow 3, content (general knowledge, no source) | PARTIAL | the spoken "not checked against a source" notice is not shown on screen; a slide adds a fact the narration does not say; simplified and imprecise statements; repetition; no subject expert has reviewed it |
| Human approval of any of the three | PENDING HUMAN REVIEW (Workflows 2 and 3) / NOT VERIFIED (Workflow 1) | the Workflow 2 and 3 scripts and videos await a reviewer (a subject expert for Workflow 3); each script's `approved` flag was set by the test driver, not a person. Automatic checks and a reading of a few frames are not approval |
| Turnkey office-laptop use | NOT VERIFIED | no shortcut or auto-start exists, the launcher is a PowerShell script, and nothing was tried on the office laptop; the ten criteria and the hardware observed are in the validation report, section 12C. No change was made for them |
| Candidate video (pasted text) | PASS (file) / PARTIAL (content) / NOT VERIFIED (human review) | `apps/api/var/review/handover-2026-12-06/candidate/text.mp4`; 153 s against a 120 s target; not approved; made by slightly older code than the commit |
| Backup | PARTIAL | 03:11, same disk, unencrypted, older than the commit and Workflow 1; independent backup BLOCKED |
| Starting database | PASS (default) / NOT VERIFIED (company decision) | empty `edutoon`; `edutoon_handover` is a test database |
| Real Clerk sign-in and invitations | NOT VERIFIED | no authorised test account |
| Git remote | BLOCKED | `origin` is the public repository; no company private repository; nothing pushed |
| Windows restart | BLOCKED | restarted once at 03:31 (during Workflow 1); a restart is pending again; do it only when nothing is running |

Known limitations: [final-validation-2026-12-06.md, section 11](final-validation-2026-12-06.md#11-known-limitations).

**Rule from day one:** every generated script and video is a review-required draft, not verified
educational content. Before a generated video is used for teaching or employee training, a human
reviewer must compare the generated script against the original source in Script Studio (facts,
dates and numbers, conditions, qualifications, negations, associations, omissions and unsupported
claims) and watch and listen to the video. The software does not enforce this:
[required human review](operations.md#human-review-is-required-before-any-teaching-or-training-use).

## A. Required before company use

- [ ] Get an approved encrypted external drive and take an **independent** backup (section E). Until
      then every copy is on the laptop's own disk.
- [ ] Restart Windows (a restart is pending again), only when no video, test run or backup is in
      progress. Then start the application and check <http://localhost:8000/health>.
- [ ] Decide about the interrupted script job of Workflow 1 (`generate_script`, still `running` in
      `edutoon_handover`; nothing touched). Then, **one at a time and with the machine otherwise idle**,
      complete the one workflow still open (PDF Only with `vaccines.pdf`) and record its job ID,
      database, output path and file check. PDF + Keywords (`bridges.pdf`) and Keywords Only
      (Photosynthesis) were completed on 6 December (validation report, sections 12A and 12B); only their
      human review is open.
- [ ] Review the local commit `f5eeb0e` (`git show --stat f5eeb0e`). It is **not pushed**; push only as
      in the [transfer checklist](#company-private-repository-transfer). Never push to `origin`.
- [ ] Name the reviewers for the mandatory source-to-script comparison.
- [ ] A named person watches and listens to the candidate video from start to end and records name,
      date, decision and faults (record sheet in the validation report, section 2).
- [ ] Review each video made in the other modes before any of them is shown to staff. Two exist: the
      PDF + Keywords video (`apps/api/var/evidence-2026-12-06/final-run/both/both.mp4`; read its script
      against `bridges.pdf` first, known faults in validation report, section 12A) and the Keywords Only
      video (`.../final-run/keywords/photosynthesis-01a24a1b.mp4`; a subject expert checks it against a
      trusted reference, known faults in section 12B). PDF Only has no video yet.
- [ ] On the **actual office laptop** (nothing below was tried there): installation from a clean copy,
      starting and stopping without terminal commands, a normal restart and restart of the services,
      memory and speed with a real PDF, and whether the laptop meets the hardware observed in the
      validation report, section 12C (16 GB memory, a graphics card with 4 GB; a smaller machine was
      not tried). Not done and not part of this finalization: a desktop shortcut or auto-start.
- [ ] Company confirms the **starting database**: empty `edutoon` (what a new installation creates;
      recommended) or any data from this laptop. Today **NOT VERIFIED as a company decision**; the
      technical facts are in [install.md, 4.4](install.md#44-which-database-a-new-installation-uses-checked-6-december-2026).
      `edutoon_handover`, `edutoon_qa` and `edutoon_audit_render` are test databases, and this
      laptop's `edutoon` holds test projects (vaccines, bridges, keywords); none is the company database.
- [ ] Written company decision on the licences: Indian-English voice (AGPL-3.0), Piper and FFmpeg
      (GPL), H.264/AAC patents, Docker Desktop seats, the company logo in lesson videos.

## B. Required before production deployment

- [ ] Choose the deployment model and prepare the machine ([deployment.md](deployment.md)). Nothing
      is deployed; the server steps are untested.
- [ ] Company Clerk application, invite-only; first administrator with a company email address
      ([admin-and-security.md](admin-and-security.md)).
- [ ] Run the sign-in acceptance checks with one real administrator and two real employees.
- [ ] `ENVIRONMENT=production`, `AUTH_MODE=clerk`, company database and storage passwords, HTTPS.
- [ ] Install on a clean company computer by [install.md](install.md); never rehearsed so far.
- [ ] Scheduled backups to company storage and one restore tried.
- [ ] A named person responsible for updates, backups, access and security review.

## C. Future improvements (none built, none required for the handover)

- Enforce the source-to-script review in Script Studio, with reviewer identity and time stamp.
- Let the reviewer edit the script wording in Script Studio.
- Reduce lost information and unsupported statements; replace the legacy de-duplication rule.
- Make topic extraction repeatable.
- Do not cut fallback slide lines at 80 characters; draw more meaningful diagrams.
- Test sentence removal together with the word limit.
- Faster generation (a larger graphics card is the likely route; not measured).

## D. Blocked until the company approves

| Task                                              | Approval needed                                   |
| ------------------------------------------------- | ------------------------------------------------- |
| Commit the release                                | done locally (`f5eeb0e`); tagging a release: owner |
| Push to a company private repository              | owner and company, with the repository's address  |
| Archive or keep the old public repository         | owner and company                                 |
| Remove or keep the personal OneDrive copy         | owner, under the company's data policy            |
| Hand over database, stored files and voices       | company: which storage, who may receive them      |
| Use of the voices, Piper, FFmpeg/x264, H.264/AAC  | company (legal)                                   |
| Create employee accounts and send invitations     | company                                           |
| Deployment                                        | company                                           |

## E. Needs an authorised account or an external drive

| Task                                       | Needs                                       | How                                                                                                       |
| ------------------------------------------ | ------------------------------------------- | --------------------------------------------------------------------------------------------------------- |
| Real sign-in, roles, invitation email      | company Clerk app and test accounts         | [admin-and-security.md](admin-and-security.md#acceptance-checks-the-company-must-run-with-two-real-accounts) |
| A video rendered by a signed-in employee   | one real employee account                   | the same checks                                                                                           |
| Independent encrypted backup               | approved drive, already encrypted; passphrase for the settings | [steps](readiness-report-2026-12-06.md#independent-encrypted-backup), then, to keep the handover test evidence, repeat with `-Database edutoon_handover` (test evidence only; never restore it as the company database) |
| Push of the source and history             | company private repository access           | below                                                                                                     |

## Company private repository transfer

Nothing has been pushed. **Never push to the public repository `xTrapcoder/Edutoon-ai`.**

- [ ] 1. The company creates a private repository under a company organisation.
- [ ] 2. Ownership confirmed: the repository belongs to the company, not a person.
- [ ] 3. Authorised administrators named, with two-factor sign-in.
- [ ] 4. Employee access decided: who may read, who may write; protect the main branch.
- [ ] 5. The work is committed locally as `f5eeb0e` (tree clean). Review it and decide whether to tag a
      release. The commit was not retested as a commit: rerun the backend and web suites on it first.
- [ ] 6. Review the history before sending it. A pattern search on 6 December found no live-looking
      Clerk, Anthropic or OpenAI key and no committed `.env` file in any commit; this is not a full
      audit. Commit details and older documents hold personal email addresses, and commits hold the
      company logo. Decide: full history, or a fresh single commit. Nothing has been rewritten.
- [ ] 7. Review what the public repository already exposes (its history holds a personal email
      address).
- [ ] 8. Decide whether to archive, make private or keep the public repository.
- [ ] 9. Decide, under the company's data policy, about the personal OneDrive copy
      (`C:\Users\durge\OneDrive\edutoon-safety-2026-12-05`) and the settings copies in
      `C:\Users\durge\edutoon-backups` (`api.env.*.bak`, not encrypted).
- [ ] 10. New company secrets and settings; hand them over through the company password store, never
      through the repository or chat. Replace the development Clerk keys.
- [ ] 11. Installation instructions for office laptops: [install.md](install.md).
- [ ] 12. Database: `uv run alembic upgrade head` (version 0025) on the new, empty `edutoon`; data
      moves by [restore](operations.md#restore-onto-a-new-computer), not by Git. **Restore nothing
      from this laptop unless the company has decided to** (item A, "starting database"): its
      `edutoon` and the three test databases hold test projects.
- [ ] 13. Storage: the four buckets are created by `docker compose up minio-init`; stored files move
      by restore.
- [ ] 14. Docker Desktop, Ollama, FFmpeg, Node and uv as in [install.md](install.md), 2.
- [ ] 15. Backup and restore procedure agreed and rehearsed ([operations.md](operations.md#backup)).
- [ ] 16. Licensing review completed ([admin-and-security.md](admin-and-security.md#licences-the-company-must-decide-engineering-cannot)).
- [ ] 17. Written deployment approval.

Only after approval, in the project folder, with the company's address:

```powershell
git remote add company <company-private-repository-address>
```

```powershell
git push company --all
```

```powershell
git push company --tags
```

`origin` still points at the public repository: never run a bare `git push`. A fresh clone from the
company repository has no link to it.

## Order of work on the first company computer

- [ ] 1. Access the private repository and clone it ([install.md](install.md), 3).
- [ ] 2. Set company passwords and settings (4).
- [ ] 3. Install programs, packages, voices and AI models (2, 5).
- [ ] 4. `scripts\check-laptop.ps1` shows no `FAIL` (6).
- [ ] 5. Start; <http://localhost:8000/health> all `ok`, `worker` included (7).
- [ ] 6. Make a short pasted-text video; play and download it.
- [ ] 7. Make one with language English (UK) and one with English (India); **listen to both**.
- [ ] 8. Make a vertical one; **watch it**.
- [ ] 9. Take a backup to company storage and try the restore steps on a spare computer.
- [ ] 10. Create the company Clerk application, invite staff on the **Users** page (employees; only
      account and training managers as administrators) and run the acceptance checks.

Also open: whether the drawn presenter (off by default) is acceptable, and whether administrators
should ever see employees' projects (today they cannot).

## Restart and update

Daily start and stop, updates and problems: [operations.md](operations.md).
