# The four requirements - status report (2026-11-03)

Nothing here is committed or pushed. Every claim names what was actually run.

## 0. Ports 8001 and 3001 (investigation only - nothing was stopped)

**Port 8001** is held by `python.exe` PID 40180 (parent 38432, started 20:38:05), command line
`uvicorn edutoon.main:app --reload --port 8001`. That is the **real** API (Clerk verification), not the QA launcher
`scripts/dev_qa_api.py`. Proof: `GET http://localhost:8001/v1/auth/me` with the QA stand-in token answers
**401 "Invalid or expired authentication token."**

**The 3001 incident.** The QA web app (`dev:qa:real`, port 3001) is hard-wired to call the API on :8001 and sends the
fixed stand-in token. With a real-auth API on :8001 every request is a 401 or, from the browser, a blocked CORS preflight,
so the pages show "We couldn't reach EduToon" / session-ended errors and no topic, Accept or save can work. A QA API
(`dev_qa_api.py`, PID 41556, started 20:46:50, origin `http://localhost:3001`) is in fact serving on **:8011**, and the
3001 web server answers 200 and calls :8011 (seen in the network log) - so the working pairing today is web :3001 -> API :8011.
Also observed: the 3001 dev server's PID changed during this session (41264 -> 36596). That was Next restarting itself
when `next.config.ts` was edited, not another actor.

## 1. Sign-in for the demo - **superseded: only the dev-only QA stack is documented; the real requirement is not built (see the end)**

- Not a code change to authentication. The dev-only QA stack already is the no-sign-in mode (stubbed Clerk, API accepting
  two fixed tokens, own `edutoon_qa` database). It is off by default, `next.config.ts` throws under `next build/start`,
  and `dev_qa_api.py` refuses to start unless `ENVIRONMENT=development`.
- Changed: `README.md` (new "Demo mode (no sign-in)" section), `apps/web/next.config.ts` (`EDUTOON_NEXT_DIST_DIR`, so a second
  dev server can run on another port without sharing a build folder), `eslint.config.mjs` and `.gitignore` (ignore
  `.next-qa-*`).
- Verified: opened `http://localhost:3001/.../topics` with no sign-in; the app loaded as the local administrator.
- **Not done:** no unauthenticated access to the production API (and none proposed - it would need ownership/data isolation
  changes first). Real Clerk sign-in remains unverified (placeholder keys).

## 2. Training removed from the left sidebar - **implemented and verified**

`apps/web/components/app-shell/app-shell.tsx`: the one `Training` item is removed from `NAV_ITEMS`. The mobile menu renders
the same list. Training pages and the API are untouched (`/admin/training` still opens by URL).
Verified: unit test (`['Dashboard','Projects','Create project']`) and the real browser sidebar.

## 3. Keyword limit 200 -> 500 - **implemented and verified**

The limit counts **keywords** (comma/semicolon/new-line separated items), not words.
- API: `MAX_USER_KEYWORDS` default 200 -> **500** (`core/config.py`, `.env.example`); the per-request body guard in
  `api/schemas/topics.py` raised 500 -> 2000 so the setting (not a 422) decides, and the message reads
  "N distinct keywords were given; the limit is 500."
- Web: `MAX_KEYWORDS` 200 -> **500** (`wizard-model.ts`); counter, helper text and the over-limit message read from it.
- Contract regenerated (`packages/contracts/openapi.json`, one line).
- Tests: API accepts 1/200/201/500, rejects 501 naming the limit, collapses duplicates before counting; web
  `mergeKeywords` tests for 0/1/200/201/500/501, spaces, newlines, special characters, duplicates.
- **Caveat:** script generation still refuses more than `MAX_TOPICS_PER_PROJECT` (400) eligible topics, with a clear message.
- **Not verified live:** the running QA API on :8011 predates the change and still reports 200; a restart is needed
  (see "How to run").

## 4. Topics selection and Accept / Needs review / Reject - **fixed UX; root cause of the reported "Accept does nothing" not proven**

Evidence collected (real API + database, real browser):
- Against the correct pairing (web :3001 -> QA API :8011): Reject then Accept through the UI sent `PATCH ... 200 OK` each time, the
  buttons' `aria-pressed` followed, and `GET` through the API showed the topic stored as `accepted`; after a full reload the
  stored status was still shown.
- Against a real-auth API (QA web :3012 -> real API :8001): the browser's CORS preflight is refused (HTTP 400, the API only
  allows origin :3000), the whole page shows "We couldn't reach EduToon", **no topic list and no Accept button render**. With an
  allowed origin the same API answers the stand-in token **401** (`curl` with `Origin: http://localhost:3000`). So that mismatch
  breaks the whole page; it does **not** produce "Accept appears to do nothing / rolls back". The earlier statement that it was
  the likely cause is withdrawn.
- Your real stack (read-only database query for project "Data Science", 200 keywords): authenticated writes do reach the API
  (`topics.keywords_added`, `claims.extraction_enqueued`), all **200 topics are already `accepted`** (keyword topics start
  accepted) and there is **no `topics.updated` audit entry at all**. Pressing Accept on an already-accepted topic did nothing, silently:
  the handler returned before sending a request. This is the only reproduced cause; it is a UX gap, not a backend defect.
- Fixed in `components/topics/topic-detail.tsx`: pressing the current decision now says so (`This topic is already accepted`);
  no loading state; buttons stayed clickable while saving (concurrent PATCHes could land out of order); no success message; toasts
  were attached to `mutate` callbacks, which are dropped when the panel is replaced mid-save. Now: buttons disabled and `aria-busy`
  while saving, spinner on the chosen button, success and failure messages, nothing claims success on failure.
- Tests: `components/topics/topic-decisions.test.tsx` (select, accept, reject, back to Needs review, change a decision, already-decided
  click, persistence after reload, loading/disabled and double click, API 500, 404).
- Still unknown: whether you saw something other than the above on your real stack. If Accept still fails on a **proposed** topic there,
  capture the browser's Network tab for the PATCH and send it.

## 5. QA launcher guard (2026-11-03, second pass)

- `apps/web/test-support/qa/check-api.mjs` (new), used by `dev.mjs --real-api`: before the dev server starts it asks the API for
  `/v1/auth/me` with the stand-in token and sends a CORS preflight for this web origin. It exits 1 with a plain message when the
  API is unreachable, rejects the token (HTTP 401, i.e. a normal Clerk API), or does not allow the origin. Verified: real API :8001
  -> exit 1 "rejected the UI QA stand-in token (HTTP 401)"; QA API :8011 from origin :3013 -> exit 1 (CORS 400); nothing on :8999 ->
  exit 1; :8011 from :3001 -> `ok`. `EDUTOON_SKIP_QA_API_CHECK=1` skips it.
- `apps/api/scripts/dev_qa_api.py`: refuses to start (exit 1, names the alternative `QA_API_PORT`) when its port is already in use,
  before any database work. Verified against :8001 and :8011.
- Defaults are unchanged (QA API :8001, web :3001) so existing scripts keep working; the real-auth workflow is untouched.

## 6. Live keyword limit (restarted QA API on :8011, new code)

1 -> 201, 200 -> 201, 201 -> 201, **500 -> 201 (500 stored)**, **501 -> 400 "501 distinct keywords were given; the limit is 500."
(0 stored)**, 500 distinct + 1 case-duplicate -> 201, empty -> 422, messy whitespace/special characters -> 201 (2 distinct stored).
Eight scratch projects titled "Live keyword limit check" were left in the QA database `edutoon_qa`.

## 7. Web suite, controlled concurrency

`pnpm exec vitest run --maxWorkers=2`: **38 files passed, 376 tests passed, 0 failed, 0 skipped** (96 s). `tsc --noEmit` and `eslint .` clean.

## Superseding clarification (later the same day): authentication

The owner wants sign-in **disabled across the application, including deployed**, until HR requires it, with per-visitor isolation.
That is not a QA-only bypass and is **not implemented yet** - see `docs/anonymous-access-plan-2026-11-03.md` (design awaiting approval).
Section 1 above (documentation of the dev-only QA stack) does **not** satisfy it.

## Other findings (not changed)

- `docs/master-checklist.md` and `docs/final-technical-report-2026-11-03.md` appeared in the working tree during this session;
  they are not from this work and were not touched. Pre-existing modified/untracked paths were left as they were.
- The full web suite times out under load (5 s default) when several dev servers run; the failing files pass at
  `--maxWorkers=2 --testTimeout=30000`.

## How to run

See `README.md`, "Set up and run" and "Demo mode (no sign-in)".
