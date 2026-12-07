# Anonymous access - design for approval (2026-11-03)

**Status: approved by the owner on 2026-11-04 and implemented** (migration 0025, `AUTH_MODE`, `services/anonymous_sessions.py`,
`api/policies.py` member policies, web `lib/auth/*`). Choices made where the owner did not say: the token lives in browser local
storage; idle visitors are removed after 30 days; limits 30 sessions per address per hour, 5,000 per day, 10 projects per visitor.
What was verified is in `docs/four-requirements-report-2026-11-03.md`.

## What is wanted

No sign-in or sign-up anywhere in the normal workflow, in the deployed app as well as locally. `/dashboard`, `Create project` and
the project workflow open directly. Each visitor's projects stay private to them. No visitor gets administrator powers. Clerk
stays in the code and configuration so HR-required sign-in can be switched back on without rebuilding.

## Today (what has to be replaced, not deleted)

- The web middleware (`apps/web/middleware.ts`) calls `auth.protect()` on `/dashboard`, `/projects`, `/learn`, `/admin`.
- Every API route depends on `get_current_user` (`api/dependencies.py`): a verified Clerk token, then a `users` row that
  someone invited, with a database-held role (`admin` | `employee`, migration 0019). Every project route is administrator-only
  (`api/policies.py`, `tests/test_route_policies.py` fails for any route without a policy).
- Isolation is `projects.owner_id`: a project the caller does not own is a 404 (architecture rule 9). That rule is the protection
  to keep; it must not be removed.

## Proposed design

**One switch, two modes:** `AUTH_MODE=clerk | anonymous` on the API and `NEXT_PUBLIC_AUTH_MODE` on the web. `clerk` is exactly
today's behaviour. `anonymous` is what is wanted now. Re-enabling authentication later is changing that value (and the keys), not a rebuild.

**Identity of a visitor.** On first visit the web app calls a new `POST /v1/auth/anonymous`. The API creates a `users` row for that
visitor and returns an opaque session token: 32 random bytes, of which only a hash is stored. The browser keeps it and sends it as
`Authorization: Bearer ...` exactly where the Clerk token goes today (one place: `lib/auth/token.ts`). `verify_token` accepts it only
in `anonymous` mode. Nobody can see another visitor's projects without that token; the token is unguessable and the existing
owner-scoped queries and 404s do the rest.

**Role.** A new database role `anonymous`, not `admin`. Project routes (create, read, topics, script, narration, storyboard, video) allow
`admin` or `anonymous`, still owner-scoped. `/v1/admin/*` (invitations, training administration) stays `admin` only, so an
anonymous visitor can never invite people or edit courses. Employee/learner routes are unchanged. `test_route_policies.py` is
extended so any new route must still declare its policy.

**Database change (migration 0025, hand-written like the others):**
1. widen the role CHECK on `users` to `('admin','employee','anonymous')`;
2. `users`: nullable `anonymous_token_hash` (unique, indexed) and `last_seen_at`; a CHECK that a row is either a Clerk user or an
   anonymous one; `email` / `clerk_user_id` made nullable only for anonymous rows if they are NOT NULL today (to be confirmed against
   migration 0001/0019 before writing it);
3. no change to `projects`, `jobs` or the ledger; `ON DELETE CASCADE` from `users` already removes an anonymous visitor's data.
Downgrade removes the columns and the role value (anonymous rows are deleted first).

**Web.** `middleware.ts` skips `auth.protect()` in `anonymous` mode; `/sign-in` and `/sign-up` redirect to `/dashboard`; the root page's
buttons go to the dashboard; the sidebar account block shows "Guest" in place of the Clerk `UserButton`. Clerk components stay
imported behind the mode switch so nothing has to be rebuilt later. Training is already out of the sidebar (done).

## The risks you are accepting, and what I would add

1. **A public site with no sign-in can be used by anyone to spend compute.** Script writing, narration and rendering cost money and
   disk. I would add, before going live: per-visitor and global daily limits (projects, uploads, jobs), a rate limit on
   `POST /v1/auth/anonymous` per IP, and a global kill switch for new anonymous sessions. The existing per-project hourly AI call
   guard stays. Without these a single script can run up the provider bill.
2. **Losing the browser's storage loses the projects.** There is no account to recover them. I would show a plain notice, and keep an
   optional later step to attach anonymous projects to a real sign-in when HR enables it.
3. **Stale visitors accumulate.** A scheduled clean-up (for example anonymous users idle for 30 days, projects and stored files
   removed through the existing project-delete path) needs a retention period from you.
4. **Uploads from strangers.** Existing limits (50 pages, 50 MB, size checks before parsing) apply; I would not relax any of them.

## What I need from you before building

1. Approve the `anonymous` role and migration 0025 as described.
2. Where to keep the token: the browser's local storage (simple, survives restarts, readable by page scripts) or a cookie set by the
   web app (safer against script theft, needs the web and API on one site or cookie settings for two). I recommend local storage for
   the first release because web and API are different origins today.
3. The retention period and the daily limits in risk 1 and 3 (I can propose numbers).
4. The deployment target, so cookie, CORS and the `AUTH_MODE` setting are written for it.

## How it would be verified

Migration up and down on a scratch database; API tests that visitor A cannot read, list, patch or delete visitor B's project, topic,
script or video (all 404), that an anonymous token gets 404/403 on `/v1/admin/*`, that `AUTH_MODE=clerk` still rejects an unauthenticated request with 401 and still
rejects the anonymous token, the route-policy test, the web tests, and a real-browser run: open `/dashboard` with empty storage, create a project, reload,
open the same project, and fail to open it from a second browser profile.
