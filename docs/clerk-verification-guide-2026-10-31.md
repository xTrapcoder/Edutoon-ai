# Clerk authentication - what is verified, what only you can verify, and how (2026-10-31)

**Nothing in the "real browser" section below has been done by an automated session**: signing in needs a person's
password or social login, which an automated session must not enter. Until you have run it, the status is
**BLOCKED, not PASS**. The automated checks listed first prove the *server's* handling of tokens; they do not prove that
Clerk sign-in works in a browser.

## A. Already verified (automated; stand-in tokens or no token - NOT real sign-in)

| Check | Result | Where |
| --- | --- | --- |
| Same Clerk instance in the API and the web app; JWKS reachable | passes (`uv run python scripts/check_clerk.py`) | `apps/api/scripts/check_clerk.py` |
| No token, garbage token, forged `alg: none` token on a protected route | 401 each (real stack :8000/:3000, 2026-10-31) | `docs/master-checklist.md` row 8 |
| Unauthenticated `/dashboard` | redirects to `/sign-in?redirect_url=...`; the Clerk widget renders ("Development mode") | same |
| Route policies, roles, 404-not-403 for another user's resource, `not_invited` / `account_inactive` | 55 auth and route-policy tests pass | `apps/api/tests/test_route_policies.py` and the auth tests |
| Expired-shaped JWT and wrong scheme -> 401; stream route with `Range` -> 206, past-the-end -> 416 | verified on the QA stand-in API | row 8 |

## B. Needs you, in a real browser (steps)

Prerequisites: Docker stack up (`make up`), the normal app running with real Clerk keys (`make dev`: API :8000, web :3000).
Your email must be allowed in: either it is in `ADMIN_BOOTSTRAP_EMAILS` (apps/api/.env) with no administrator yet, or an
administrator has invited it. A person who is neither gets `403 not_invited` - that is the intended behaviour, not a bug.
Use a normal window for 1-6 and a second profile or a private window for 7-8. Do not paste tokens or passwords into chat.

| # | Check | How | What you should see | Record |
| --- | --- | --- | --- | --- |
| 1 | **Real sign-in** | Open http://localhost:3000, choose sign in, complete it with your real account | You land on the dashboard; your name or avatar shows | PASS / FAIL, date |
| 2 | **Session creation** | After signing in, open browser DevTools > Application > Cookies for localhost:3000 | A Clerk session cookie (`__session`, `__client_uat`) exists. Optional: in the console run `await window.Clerk.session.getToken()` and pipe it to `uv run python scripts/check_clerk.py --token-stdin` (never paste the token anywhere else) - it should say the API would accept it | PASS / FAIL |
| 3 | **Browser refresh** | Press F5 on a protected page (a project) | You stay signed in and the page loads; no redirect to sign-in | PASS / FAIL |
| 4 | **Close and reopen the browser** | Close the whole browser, reopen, go to http://localhost:3000/dashboard | Still signed in if the session is still valid under the session lifetime set in your Clerk dashboard; a sign-in screen is correct only if that lifetime has run out | PASS / FAIL |
| 5 | **Session refresh** | Stay on a protected page for more than a minute (Clerk's session tokens are short-lived and refreshed in the background), then start any action (open a project, play a video) | The action works without being asked to sign in again; in DevTools > Network the API calls keep returning 200 with no 401 | PASS / FAIL |
| 6 | **Logout** | Use the user menu > Sign out | You return to the landing or sign-in page; going back (browser Back) or opening `/dashboard` redirects to sign-in; the API call from a stale tab returns 401 | PASS / FAIL |
| 7 | **Expired session** | Easiest safe way: in the Clerk dashboard (your development instance) > Sessions, revoke your session; then, in the still-open tab, perform an action | The app sends you to sign in; the API returns 401 (never a stack trace or another user's data) | PASS / FAIL |
| 8 | **Unauthorized access** | (a) Signed out, open a deep link such as `/projects/<an id>`. (b) Sign in as a different, *employee* user and open an administrator page (`/admin/training`) or a project id you do not own | (a) redirect to sign-in with the page remembered; (b) a "not found" page, **not** "forbidden" (house rule: a resource you do not own is 404; administrator-only routes are 404 for an employee) | PASS / FAIL |

Also worth one look: invite a second address from `/admin/training` (this sends a real email from your Clerk instance, so it
needs your yes; the API needs `CLERK_SECRET_KEY` - see `docs/licensing-and-credentials.md`, "Invitation email").

## C. How the result is recorded

Tell me "Clerk 1-8 passed" or which step failed, with what you saw; I then update row 8 of `docs/master-checklist.md`.
**Row 8 stays BLOCKED until you have done B.** A passing section A is not a substitute.

## D. Employee-only access: how it is enforced, and what changed on 2026-11-01

EduToon is for one company's staff; nobody may register themselves. Enforcement is in three layers, and only the first two are in this repository:

1. **The API (authoritative, tested).** A valid Clerk token is not enough: a person becomes a user only with a verified email plus a pending invitation (or as the first administrator in
   `ADMIN_BOOTSTRAP_EMAILS` while none exists). Otherwise `403 not_invited` and no row is written; a suspended user gets `403 account_inactive`. Roles live only in our database. Administrators manage access
   (`/v1/admin/invitations`, users, enrolments). This is what keeps company data safe even if someone creates a Clerk identity.
2. **The web sign-up page (new, 2026-11-01).** `/sign-up` used to show Clerk's open registration form to anyone. It now shows "Access is by invitation" unless the URL carries Clerk's invitation ticket
   (`?__clerk_ticket=...`, which is how an invitation email arrives, since the API sets the invitation's redirect to `/sign-up`). The landing page's "Get started" button became "Sign in".
   `NEXT_PUBLIC_ALLOW_OPEN_SIGN_UP=true` re-opens the form, only for creating the first administrator's account on a fresh Clerk instance; leave it unset otherwise
   (`apps/web/lib/auth/sign-up-access.ts`, 4 tests; checked in the QA web: without a ticket the notice, with one the Clerk form).
3. **The Clerk dashboard (yours; not verifiable from here).** Set sign-up to **Restricted** (Configure > Restrictions > Sign-up mode) so Clerk itself refuses uninvited sign-ups. Until you do, layer 2 and layer 1 are the
   only guards, and a stranger could still create an (empty, powerless) Clerk identity by calling Clerk directly.

**Extra owner checks for this change** (add to the eight above; not done by anyone): (9) open `/sign-up` signed out: you see "Access is by invitation", no form; (10) send yourself an invitation from `/admin/training` with a
second address you control, open the emailed link and confirm the Clerk form appears and the new user lands in the dashboard as an employee. Step 10 sends a real email from your Clerk instance and needs
`CLERK_SECRET_KEY` in the API's `.env` (see `docs/licensing-and-credentials.md`).

**Company single sign-on** was not introduced (instruction: no change of provider now). If the company has an identity provider, Clerk can federate to it later; the invitation rule would stay.

