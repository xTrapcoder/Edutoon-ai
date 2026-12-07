# Administration and security

## Two ways of running, and which is allowed where

|                                   | `AUTH_MODE=anonymous`                                           | `AUTH_MODE=clerk`                                           |
| --------------------------------- | --------------------------------------------------------------- | ----------------------------------------------------------- |
| Sign-in                           | none                                                            | company accounts, by invitation                             |
| Intended for                      | one person on their own computer                                | anything shared: a server, several people                   |
| Who can reach it                  | only that computer (everything listens on the loopback address) | whoever the network allows, but only invited users get data |
| Outside `ENVIRONMENT=development` | **refused at start-up**                                         | required                                                    |

A computer without sign-in is only as private as the computer itself: anyone using that Windows
account can open the application.

## What protects company data

- A project belongs to one account. Anyone else, administrators included, gets "not found" for it
  and for its PDFs, script, narration and video.
- Every route declares which role may call it; a test fails if one does not.
- Files are stored privately and are served only through the API after the ownership check.
- The database, queue and file storage listen on this computer only (`docker-compose.yml`).
- The API accepts browser calls only from the configured web address.
- Secrets live in `.env` files that Git ignores.
- Without sign-in, the "local workspace" convenience (`LOCAL_WORKSPACE_OWNER_EMAIL`) additionally
  requires a loopback host name, so a web page elsewhere cannot reach it by pointing its own domain
  at your computer. Leave the setting empty on company installations.

## Roles (with company sign-in)

| Role          | Can                                                                                                                                           |
| ------------- | --------------------------------------------------------------------------------------------------------------------------------------------- |
| Employee      | create their own videos (upload or paste material, approve, generate, play, download, delete); take the training courses they are enrolled in |
| Administrator | the same for their own videos, and: invite people, change roles, suspend accounts, manage training courses                                    |

Projects are private to the person who made them: **nobody else can open one, administrators
included**. There is no sharing between employees. Give the administrator role to as few people as
possible. The API enforces all of this on every route; the web pages only follow it.

## Setting up company sign-in (Clerk)

Not yet verified with real company accounts. The company account owner must do these steps; use a
company email address, never a personal one.

1. At <https://dashboard.clerk.com> create the company's application. For real use create a
   **production** instance; it needs a domain the company controls.
2. Set sign-up access to **Invite-only** (the API setting is called `restricted`).
3. Sessions > Customize session token, add:

   ```json
   { "email": "{{user.primary_email_address}}", "email_verified": "{{user.email_verified}}" }
   ```

4. In `apps\api\.env`: `AUTH_MODE=clerk`, `CLERK_ISSUER`, `CLERK_JWKS_URL` (issuer address +
   `/.well-known/jwks.json`), `CLERK_SECRET_KEY` (to email invitations),
   `ADMIN_BOOTSTRAP_EMAILS=<first administrator's company address>`, `APP_BASE_URL=<web address>`.
5. In `apps\web\.env.local`: `NEXT_PUBLIC_AUTH_MODE=clerk`,
   `NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY`, `CLERK_SECRET_KEY`. Rebuild the web app after changing these.
6. In `apps\api`: `uv run python scripts/check_clerk.py` (never prints a secret).
7. The first administrator needs a sign-up form once: set `NEXT_PUBLIC_ALLOW_OPEN_SIGN_UP=true`
   only while creating that account (allow them in Clerk first), then remove it.
8. Once an administrator exists, empty `ADMIN_BOOTSTRAP_EMAILS`.

Invite people, change roles, suspend and reactivate on the **Users** page (administrators only).
Whether an invitation email is sent depends on `CLERK_SECRET_KEY`; the page says which happened. If
no administrator can sign in, promote one from the server:
`uv run python scripts/grant_admin.py --email person@company.example`. A role change or suspension
applies from the person's next request. The last active administrator cannot be removed.

### Acceptance checks the company must run (with two real accounts)

**Status: NOT VERIFIED.** Only test signing keys have been used. Use real accounts that the company
has approved; two employee accounts are needed for the cross-employee check. Record tester, date and
the result of every line.

Administrator:

- [ ] Signs in and reaches the dashboard and the **Users** page.
- [ ] Invites an employee; the invitation email arrives and the invitation can be accepted.
- [ ] Changes a role, suspends and reactivates an account; each applies from the next request.
- [ ] Creates, opens and downloads their own projects.
- [ ] Cannot open a project of another administrator or of an employee (copy the address):
      "not found".

Employee:

- [ ] Signs in, creates a project, generates a video, plays and downloads it.
- [ ] Sees no **Users** page and is refused on `/admin` addresses.
- [ ] Cannot change their own role.
- [ ] Employee B cannot open employee A's project, script or video: "not found".
- [ ] A suspended employee is refused at once.

The API itself, not only the pages (browser developer tools > Network: copy a request made by one
account and repeat it signed in as the other, or without sign-in):

- [ ] An employee's request to any `/v1/admin/...` address is refused (403).
- [ ] A request for another person's project, file or video answers 404.
- [ ] A request without a session, or with an expired one, is refused (401).
- [ ] An uninvited person cannot sign up; if they obtain a token anyway the API answers "not invited".
- [ ] After sign-out, a copied video address no longer plays.
- [ ] After an hour idle, the session still works or asks to sign in again, without errors.

Do not paste tokens into documents, chat or tickets.

## Before any shared or server installation

- [ ] `AUTH_MODE=clerk` and `ENVIRONMENT=production`.
- [ ] Own database and storage passwords (install guide, 4.1).
- [ ] Only the web address and the API reachable from outside, over HTTPS, behind a reverse proxy
      or tunnel; ports 5433, 6379, 9000, 9001 and 11434 never exposed.
- [ ] Backups scheduled to company storage and one restore tried.
- [ ] Windows accounts and disk encryption (BitLocker) on the machine, per company policy.

## Secrets

Never commit, email or paste: `.env` files, Clerk secret keys, provider API keys, database dumps,
backups made with `-IncludeSecrets`. If a key is exposed, revoke it at the provider first.

## Licences the company must decide (engineering cannot)

| Item                                                  | Licence                                                         | Question                                                                                       |
| ----------------------------------------------------- | --------------------------------------------------------------- | ---------------------------------------------------------------------------------------------- |
| Indian-English voice `en_IN-navgurukul_spicor-medium` | **AGPL-3.0** (declared by its source)                           | Voice quality was approved; written acceptance of this licence for company use is still needed |
| Piper speech engine                                   | GPL-3.0-or-later                                                | Fine to run internally is the usual reading; distributing it to others brings obligations      |
| FFmpeg build with libx264                             | GPL                                                             | Same                                                                                           |
| H.264 and AAC                                         | patent pools                                                    | Ask counsel for the intended audience                                                          |
| Docker Desktop                                        | paid for companies of 250+ employees or US $10 million+ revenue | Buy seats or run on a Linux server without Docker Desktop                                      |
| ZUARI FINSERV logo and lesson content                 | company property                                                | Confirm the company repository is the right home                                               |

Details and evidence: [../licensing-review-2026-10-31.md](../licensing-review-2026-10-31.md). Nothing
here is legal advice.
