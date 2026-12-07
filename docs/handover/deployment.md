# Deployment plan (not deployed)

Prepared December 2026. Nothing was deployed, and no account, domain or server was created. Prices
and free-tier terms were read from web search results on 5 December 2026; confirm each on the
provider's own page before relying on it.

## What has to run

| Part                                                         | Needs                                                        |
| ------------------------------------------------------------ | ------------------------------------------------------------ |
| Web app (Next.js) and API (FastAPI)                          | small: under 2 GB of memory together                         |
| Postgres with pgvector, Redis, S3-compatible storage (MinIO) | small now; storage grows with every video                    |
| Job worker                                                   | FFmpeg and the Piper voices; rendering uses the processor    |
| AI model (Ollama, 7B + embeddings)                           | about 7 GB of memory; without a suitable GPU it is very slow |

The last line decides everything: **no free cloud tier can run this application well.**

## Free tiers examined

| Provider                 | What is free                                                                                                                                                                                                                                                       | Why it does not fit                                                                                                |
| ------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------ |
| Render                   | web services that sleep after 15 minutes idle; 1 GB Postgres that expires after 30 days, without backups ([docs](https://render.com/docs/free))                                                                                                                    | no free background workers; the database expires                                                                   |
| Vercel Hobby             | front-end hosting                                                                                                                                                                                                                                                  | limited to personal, non-commercial use ([docs](https://vercel.com/docs/plans/hobby)); a company needs a paid plan |
| Oracle Cloud Always Free | Arm virtual machine; reports say it was cut in 2026 to 2 cores and 12 GB ([InfoQ](https://www.infoq.com/news/2026/07/oracle-cloud-free-tier-limits/); Oracle's [own page](https://docs.oracle.com/en-us/iaas/Content/FreeTier/resourceref.htm) did not confirm it) | no GPU, too little room for the model plus the rest, Arm untested, capacity not guaranteed                         |

## Options

### A. Each employee's own computer (works today)

Install per [install.md](install.md). No hosting cost, no data leaves the computer, no company
sign-in needed. Each computer needs 16 GB of memory or more; projects are not shared; each needs its
own backup.

### B. One company server in the office (recommended for a team)

One company-owned machine runs everything; employees use a browser; Clerk provides invitation-only
sign-in.

- Suggested machine (**not tested**): 12+ core processor, 32-64 GB memory, NVIDIA GPU with 12 GB or
  more, 1 TB SSD, wired network, battery backup.
- Data stays on company hardware.
- Jobs queue: workers take them in turn. Start with one worker for AI jobs on a modest GPU; add a
  second only after measuring.
- Software subscriptions: Clerk's free plan currently covers 50,000 monthly retained users
  ([pricing](https://clerk.com/pricing)). A domain name costs roughly US $10-20 a year. Electricity
  and the machine are the real costs. Docker Desktop may need paid seats (see
  [admin-and-security.md](admin-and-security.md)); Docker Engine on a Linux server does not, but
  **Linux has not been tested** with this project.

### C. Hybrid: cloud front end and API, office worker and storage

The worker needs direct access to the database, queue and storage, so those would have to be
reachable across the internet or moved to paid cloud services, with company material on a third
party. More cost and more risk than B for no gain at this size. **Not recommended.**

### D. Cloud virtual machine with a GPU

Everything of B on rented hardware. Technically straightforward, billed by the hour, typically
hundreds of US dollars a month if left running. Not priced here.

## Reaching an office server from outside

Keep every service on the server's loopback address and publish **one** company hostname:

- `https://<app.company-domain>/v1/*` and `/health` to the API on port 8000;
- everything else to the web app on port 3000.

Two ways to do that:

1. **Office network or VPN only:** a reverse proxy (for example Caddy) with a certificate the
   company's computers trust. No public exposure.
2. **Cloudflare Tunnel:** no inbound ports opened. A permanent hostname needs the company's domain
   on Cloudflare. Cloudflare Access can add a second company-only gate; its free plan is listed for
   up to 50 users ([plans](https://www.cloudflare.com/plans/sase-zero-trust/)). Traffic, including
   company lessons, passes through Cloudflare: that is a company decision.

Neither has been tried with this application.

## Server steps (company account owner)

1. Prepare the machine and install as in [install.md](install.md).
2. Set company sign-in as in [admin-and-security.md](admin-and-security.md).
3. `apps\api\.env`: `ENVIRONMENT=production`, `AUTH_MODE=clerk`,
   `APP_BASE_URL=https://<app.company-domain>`, `API_BASE_URL` the same address.
4. `apps\web\.env.local`: `NEXT_PUBLIC_API_BASE_URL=https://<app.company-domain>`, then
   `pnpm --filter @edutoon/web build`.
5. Run as services that restart with the machine:
   - `uv run uvicorn edutoon.main:app --host 127.0.0.1 --port 8000 --proxy-headers --forwarded-allow-ips=127.0.0.1` (in `apps\api`)
   - `uv run python -m edutoon.worker` (in `apps\api`)
   - `pnpm --filter @edutoon/web start`
     (`scripts\start-edutoon.ps1` is for desktop use: it runs the web app in development mode.)
6. Publish the hostname (above), then run the acceptance checks in
   [admin-and-security.md](admin-and-security.md).
7. Schedule backups ([operations.md](operations.md)) and try one restore.

## What must exist before a company deployment

Company Git repository, company Clerk application, company domain, the server, written licence
decisions, a named person responsible for updates and backups.
