# Final technical report and HR-demonstration readiness (2026-11-01)

Scope: finish every technical task that can be done without the owner, before any AWS work. **Nothing was committed, pushed or deployed;
no database, Docker volume, video or voice file was deleted or changed.** Owner-only items (listening, the eight Clerk browser steps, licensing and approvals)
are listed separately and are **not** marked done.

## 1. Repository state

- Branch `feat/pasted-text-source`, HEAD `7018a13` ("fix: block spliced claims, correct coverage attribution, document blockers"), 8 commits ahead of `origin/master` (verified with `git rev-list`); nothing pushed.
- Intentionally excluded and still untracked/unstaged: `Claude outputs/` (voice WAV samples), `apps/web/public/qa-voice-samples/`, and `apps/web/next-env.d.ts` (a generated file whose only change is a QA path flip; `next build` rewrites it).
- Uncommitted work from this session (all inspected before keeping):
  `apps/api/src/edutoon/domain/topic_alignment.py`, `apps/api/tests/test_topic_coverage_attribution.py`, `apps/web/app/page.tsx`, `apps/web/app/sign-up/[[...sign-up]]/page.tsx`,
  `apps/web/lib/auth/sign-up-access.ts` (new), `apps/web/lib/auth/sign-up-access.test.ts` (new), `apps/web/.env.local.example`, and the documents
  `docs/final-technical-report-2026-11-01.md` (new), `docs/master-checklist.md`, `docs/owner-review-checklist-2026-10-31.md`, `docs/clerk-verification-guide-2026-10-31.md`,
  `docs/licensing-review-2026-10-31.md`, `docs/blocker-b-investigation-2026-10-31.md`.

## 2. Code changes made (two real defects found by looking at the running application)

1. **Coverage report false positive (a defect in the Blocker A fix itself).** The Mode C script page told the user "Passage 26 is under 'Diversification' but explains 'Costs of investing', 'Investment methods'" and advised
   rewriting the script. The statement ("A mutual fund holds many securities, allowing small investments to be spread ...") was extracted for, and narrated under, Diversification. It was moved away only because it shares
   the single stem "invest" with two other titles. Fix (`topics_a_claim_teaches`): a statement is moved to another topic only if it uses a title word **no other topic's title shares**, or the other topic's summary also describes it.
   Reproduced first (new test failed with `('costs', 'methods')`), then fixed; the three original Blocker A cases and all 586 alignment/coverage/dedupe tests pass. Recomputed read-only on the stored scripts:
   Mode C v2 went from 2 off-topic passages (one false, one half-right) to 1 accurate one ("Exit loads ..." narrated under "Costs of investing"), 4 full / 7 concise / 1 no_evidence / 1 omitted
   (`modeC-both-v2-coverage-corrected-2026-11-01.json`). Mode A (script `01a19153`) and Mode B were recomputed with the corrected code (A: 2 full, 11 concise, 3 insufficient, 1 off-topic passage; B: complete, 0 off-topic); I did not run a before-fix comparison for them.
2. **Public registration was open in the web app.** `/sign-up` rendered Clerk's registration form for anyone, and the landing page said "Get started". The API already refused uninvited users (`403 not_invited`), so no company data
   was exposed, but the business rule is that nobody registers themselves. `/sign-up` now shows "Access is by invitation" unless the URL carries Clerk's invitation ticket; the landing button is "Sign in";
   `NEXT_PUBLIC_ALLOW_OPEN_SIGN_UP=true` exists only for creating the first administrator on a fresh Clerk instance (4 tests; checked in the browser with and without a ticket).
   The Clerk dashboard's own "Restricted" sign-up mode still needs the owner (section 6).

## 3. Tests and gates (exact results)

| Check | Command (from `apps/api` or `apps/web`) | Result |
| --- | --- | --- |
| API suite, tree at HEAD (run before the coverage fix) | `uv run pytest -q -p no:cacheprovider` | **6,220 passed, 25 skipped, 0 failed** (21 min 30 s; same as the 2026-10-31 baseline) |
| API suite, final tree (this report) | same | **6,221 passed, 25 skipped, 0 failed** (15 min 14 s, `apps/api/var/pytest-2026-11-01-final-tree.log`; the 6,220 baseline plus the new regression test) |
| Alignment, coverage and dedupe tests after the fix | `uv run pytest tests -k "alignment or coverage or claim_dedupe or topic_"` | 586 passed, 0 failed (includes the new regression test) |
| Web suite | `pnpm test` | **37 files, 358 passed, 0 failed** (baseline 36 / 354; +1 file, +4 tests) |
| Ruff | `uv run ruff check .` | All checks passed |
| Ruff format | `uv run ruff format --check .` | 429 files already formatted |
| Mypy | `uv run mypy src` | no issues in 176 source files |
| API contract | `uv run python scripts/export_openapi.py --check` | up to date |
| TypeScript | `pnpm exec tsc --noEmit` | clean |
| ESLint | `pnpm exec eslint .` | clean |
| Production build | `pnpm build` | succeeded (`apps/api/var/web-build-2026-11-01.log`); `/sign-up` is now server-rendered on demand |
| Prettier | `pnpm exec prettier --check app lib components` | 8 files report style differences that existed before (CRLF/Markdown); not rewritten, per the earlier instruction. The four files written this session pass |

**One honest flake:** a first web run, started while the 21-minute API suite was using the machine, failed 14 tests in 6 files (three of them were 5,000 ms timeouts in the wizard and video-page tests; two runs failed different tests).
On an idle machine the same suite passed 358 of 358. Nothing was changed or weakened to obtain that; run the web suite when nothing else is heavy.

## 4. Source grounding and coverage

- **Blocker B (splice class): closed.** Reproduction on the stored Mode C claims (old guards keep the two exit-load claims, the production read-side guard leaves them out), 31 tests, calibration on 1,131 stored claims
  (two simpler rules rejected for flagging 42 % and 22 %; a local-LLM second stage rejected for no discrimination; adopted rule flags 8.7 % and, in Mode C, exactly the three bad claims). Mode A: the rule flags 1 of 69 claims and
  that claim was never narrated, which is why Mode A needed no re-render.
- **Narration embellishment: limitation, not fixed, re-measured.** On 1,042 real narrated sentences, 453 contain at least one word absent from the whole source and 151 at least three; the genuine embellishments sit in the
  same bands as fair paraphrase. A rule narrowed to enumerations still flags about half fair sentences from eleven. No rule was adopted, no second LLM judge was added. Exact affected examples with times are in
  `docs/blocker-b-investigation-2026-10-31.md` section 7 and the owner checklist (Mode C v2 0:06.6-0:14.3, 1:18.0-1:27.2, 1:27.2-1:33.7).
  **Grounding is not claimed to be fully reliable.**
- **Coverage reporting:** fixed for the three known instances, plus the false positive in section 2. Mode C v2 is still reported "incomplete" because one passage is flagged. Nobody has read a report against a video.

## 5. Video validation (technical only; see `final-validation-2026-11-01.txt` and the owner checklist)

| | Mode A `modeA-enIN-final.mp4` | Mode B `modeB-keywords-v2.mp4` | Mode C `modeC-both-v2.mp4` |
| --- | --- | --- | --- |
| SHA-256 (matches record) | `a40ea2e0c0ac...` | `6a9c895e481f...` | `2233446a4bf3...` |
| Video / audio | H.264 High 3.1, 1280x720, 30 fps / AAC-LC 22,050 Hz mono | same | same |
| Duration (video / audio) | 149.534 / 149.542 s | 130.800 / 130.800 s | 184.267 / 184.283 s |
| Decode errors, black spans, silences of 3 s or more | none, 0, none | none, 0, none | none, 0, none |
| Mean / peak level | -17.0 / -0.1 dB | -17.5 / -0.0 dB | -16.8 / 0.0 dB |
| Voice | not re-checked today (earlier run: `en-IN` voice) | general-knowledge lesson, labelled | one voice, `en_IN-navgurukul_spicor-medium`, 27 of 27 sections, not a substitute |
| Through the project page | plays (149.54 s), download byte-identical | plays (130.80 s), download byte-identical | plays (184.28 s, 1280x720, controls), download byte-identical |

The older MP4s (`modeA-enIN.mp4`, `modeB-keywords.mp4`, `modeC-both.mp4`) were also probed and are unchanged. **Not checked by anyone: how any of it sounds or looks to a person.** The peak at 0 dB means loud syllables
reach full scale; listen for harshness. Logo and footer pixel checks are the earlier `verify_video_branding.py` results (diff 2.0-2.5); they were not re-run today.

## 6. Authentication

- Automated and passing today: `scripts/check_clerk.py` (same Clerk instance in API and web, JWKS reachable, keys in matching test mode); the auth and route-policy tests in the API suite; the new sign-up tests.
- **Owner Clerk steps (1-8 unchanged, 9-10 added)** are in `docs/clerk-verification-guide-2026-10-31.md`. **Also yours:** set Clerk's sign-up mode to Restricted in the dashboard.
- Employee-only readiness for the future company deployment: the **invitation rule, roles, suspension and administrator management exist and are tested**; the web no longer offers registration; Clerk's dashboard restriction and a real invited-user
  sign-in are unverified. No company SSO was introduced.

## 7. Licensing

Re-verified today: Piper GPL-3.0-or-later (installed 1.8.0 and upstream); the voice is AGPL-3.0 per its Hugging Face model card (earlier notes cited a GitHub address that returns 404); FFmpeg is a GPL build with libx264, built-in AAC encoder, no non-free parts;
H.264/AAC patent pools exist and current terms were not obtained. Not verified: the voice's training-data licence, the fallback voice's model card, whether AGPL reaches weights or audio. **No clearance is claimed.** Details and the decision list:
`docs/licensing-review-2026-10-31.md`.

## 8. Application workflow (what was and was not exercised)

Exercised today in the browser against the QA stack (stand-in sign-in, real API, real stored projects): landing page, project page, video page (play and download), script page with coverage card, the create-project wizard's validation
("Give your project a name.", "Choose a PDF to upload."), and both sign-up states. **Not exercised today:** a new upload and generation from scratch (a local 7B-model run takes 15-30+ minutes; the three modes were run end to end on 2026-10-31 and
their results are the ones validated above), real Clerk sign-in, a real invitation email.
Input limits (50 pages, 50 MB, 10 minutes, unknown fields, idempotency, ownership 404) are covered by the passing API suite.

## 9. Visual and presenter status

Branding (logo, footer, badge) present in every inspected frame earlier; diagrams are few (Mode A one, B and C none); a lip-synced presenter is **not implemented** (investigation: not feasible on this machine); the drawn pilot is off by default.

## 10. The 16 acceptance rows (statuses in `docs/master-checklist.md`, v12)

| # | Status |
| --- | --- |
| 1 600 s cap | PASS |
| 2 Topics covered, omissions disclosed | PARTIAL |
| 3 Indian English | PASS for voice quality (owner-approved sample); OWNER ACTION REQUIRED: listen to the three videos; licence decision OPEN |
| 4 Speed and reliability | PASS (earlier measurement, not re-measured) |
| 5 Sentence-removal warning | PASS |
| 6 Exactly three modes | PARTIAL |
| 7 50 pages and 50 MB | PASS |
| 8 Authentication, session, player | BLOCKED / OWNER ACTION REQUIRED (real browser sign-in) |
| 9 Logo | PASS |
| 10 Footer | PASS |
| 11 Educational visuals | PARTIAL |
| 12 Teacher / presenter | FAIL (NOT IMPLEMENTED) |
| 13 Factual accuracy, grounding | PARTIAL |
| 14 Final MP4 quality | PASS technically; OWNER ACTION REQUIRED (listening, watching) |
| 15 Repository safety | PASS |
| 16 Final suites and report | PASS (see section 3) |

## 11. Owner actions

1. Listen to and watch A, B v2 and C v2 (`docs/owner-review-checklist-2026-10-31.md`); say whether the three embellishments are acceptable.
2. Do Clerk steps 1-10 and set Clerk sign-up to Restricted.
3. Decide the licensing questions (voice AGPL, Piper GPL, FFmpeg/x264 build, H.264/AAC counsel).
4. Decide how the demo shows the three videos (section 12).
5. Decide whether the voice WAV samples may ever be committed (only after the licence decision).

## 12. HR demonstration readiness (honest)

**Ready, with conditions.** What works and has evidence: a signed-in employee can open a project, see the evidence-backed workflow, play and download the finished MP4; the three videos are technically sound; the suites and gates are green.
What you must know before the room:
- **The three acceptance videos live in the QA database (`edutoon_qa`), not in the normal database your real Clerk account sees** (the normal database holds your older projects). Showing them through the real-login app means either
  using the QA stack (it shows a "UI QA mode: stand-in sign-in" banner, which looks like a test build to a viewer) or generating a lesson in the normal app (15-30+ minutes locally) or having me copy the three projects across (a database change I did not make without your approval).
- Real Clerk sign-in has not been done by anyone; do steps 1-8 before the demo.
- Nobody has listened to the narration; it may contain the three embellishments named above; the product does not claim perfect grounding and neither should the demo.
- There is no animated presenter; diagrams are rare.
- Everything runs on this machine with Docker; the company cannot use it yet (that is the deployment phase below).

## 13. Business requirement and future deployment sequence (recorded; nothing started)

EduToon AI is for the company's own authorised employees only, reached by a company-controlled URL, with public registration disabled, administrators managing access, and the company owning its AWS infrastructure, data, storage and credentials.
It is not a public SaaS product: no customer registration, subscriptions or payments. Sequence: **A** finish development and acceptance (this report) -> **B** stable HR demonstration -> **C** show HR, collect feedback ->
**D** implement requested changes with regression tests -> **E** only after company approval, prepare and execute AWS deployment. **No AWS resource has been created and no deployment plan has been executed.**
Prerequisites to resolve before Phase E (a written AWS plan was not produced in this phase): company approval; a company identity decision (Clerk with invitations as built, or the company's SSO); the licensing decisions above (a hosted service is "external use" for the AGPL/GPL analysis if anyone outside the
company can reach it); a replacement for local-model inference (the 7B models and Piper run on a 4 GB GPU here; production needs a GPU or a paid/hosted model, which needs approval); object storage migration from MinIO; secrets handling; backups; and a decision on the 600 s / 50-page limits at company scale.
Items needing company/HR approval: any paid service, the identity provider, the domain name, data retention for uploaded PDFs, and who administers invitations.
