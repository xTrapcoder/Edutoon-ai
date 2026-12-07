# EduToon AI: company handover documents

EduToon AI turns a PDF, keywords or pasted text into a verified, narrated explainer video, with a
person approving the topics and the script along the way. It can also publish finished videos as
training modules with assessments.

| Document                                                         | For                                            |
| ---------------------------------------------------------------- | ---------------------------------------------- |
| [monday-takeover.md](monday-takeover.md)                         | the takeover checklist                         |
| [install.md](install.md)                                         | setting up a computer                          |
| [user-guide.md](user-guide.md)                                   | employees making videos                        |
| [operations.md](operations.md)                                   | start, stop, backup, restore, update, problems |
| [admin-and-security.md](admin-and-security.md)                   | sign-in, users, privacy, secrets, licences     |
| [deployment.md](deployment.md)                                   | how and where to run it for a team             |
| [readiness-report-2026-12-06.md](readiness-report-2026-12-06.md) | state on the night of 5 December               |
| [final-validation-2026-12-06.md](final-validation-2026-12-06.md) | latest results and open risks, 6 December      |

## Architecture

```text
Browser ──> Web app (Next.js, :3000)
        └─> API (FastAPI, :8000) ──> Postgres + pgvector (:5433)
                                 ──> Redis (:6379)
                                 ──> MinIO file storage (:9000)
Job worker(s) ──> same database and storage
              ──> Ollama (:11434)  local language and embedding models
              ──> Piper            narration voices
              ──> FFmpeg + Pillow  scenes and MP4
```

API code is layered routers → services → domain; external providers are used only inside the
`providers` package. Developer documentation: [../../README.md](../../README.md),
[../../apps/api/README.md](../../apps/api/README.md),
[../../apps/web/README.md](../../apps/web/README.md), [../../CLAUDE.md](../../CLAUDE.md).
