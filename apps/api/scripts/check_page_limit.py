"""Check the 50-page and 50 MB upload limits against the running QA API. DEVELOPMENT ONLY.

    uv run python scripts/check_page_limit.py [--base http://127.0.0.1:8001]

Uploads real PDFs of 1, 10, 20, 49, 50 and 51 pages, a 51-page PDF far under 50 MB, a 2-page PDF
just over 50 MB, the 46-page "law buddy" report when it is present, and a corrupted and an
encrypted PDF, each into its own new QA project, and prints one line per case: the status code,
the source's state and page count, or the API's refusal. Exits non-zero when any case is not
what the owner's rules require (2026-10-30: 1-50 pages accepted, 51+ refused before storing, size
limit independent).
"""

from __future__ import annotations

import argparse
import io
import json
import sys
import uuid
from pathlib import Path

import httpx
from pypdf import PdfReader, PdfWriter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tests.pdf_helpers import make_pdf  # noqa: E402

LIMIT_BYTES = 52_428_800


def pages(n: int) -> bytes:
    return make_pdf(
        [f"Page {i + 1}: water evaporates, condenses and falls as rain." for i in range(n)]
    )


def padded(n_pages: int, size: int) -> bytes:
    """A real PDF of ``n_pages`` pages grown to ``size`` bytes by a trailing comment block."""
    body = pages(n_pages)
    return body + b"\n%" + b"x" * (size - len(body) - 2)


def encrypted() -> bytes:
    writer = PdfWriter()
    for page in PdfReader(io.BytesIO(pages(2))).pages:
        writer.add_page(page)
    writer.encrypt(user_password="secret", owner_password="owner")
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="http://127.0.0.1:8001")
    args = parser.parse_args()
    http = httpx.Client(
        base_url=args.base, headers={"Authorization": "Bearer ui-qa-token"}, timeout=300
    )
    law = Path("var/fresh_inputs/law_buddy_report.pdf")
    cases: list[tuple[str, bytes, str]] = [
        (f"{n} pages", pages(n), "accepted") for n in (1, 10, 20, 49, 50)
    ]
    cases += [
        ("51 pages", pages(51), "refused_pages"),
        ("51 pages, under 1 MB", pages(51), "refused_pages"),
        ("2 pages, 50 MB - 1 MB", padded(2, LIMIT_BYTES - 1_048_576), "accepted"),
        ("2 pages, 50 MB - 1 byte", padded(2, LIMIT_BYTES - 1), "accepted"),
        ("2 pages, exactly 50 MB", padded(2, LIMIT_BYTES), "accepted"),
        ("50 pages, exactly 50 MB", padded(50, LIMIT_BYTES), "accepted"),
        ("2 pages, 50 MB + 1 byte", padded(2, LIMIT_BYTES + 1), "refused_size"),
        ("2 pages, 60 MB", padded(2, 60 * 1_048_576), "refused_size"),
        ("plain text file", b"hello world", "refused_type"),
        ("not a PDF with a .pdf name", b"hello, not a pdf", "refused_type"),
        ("corrupted", b"%PDF-1.4\n\x00garbage", "failed"),
        ("encrypted", encrypted(), "failed"),
    ]
    if law.exists():
        cases.append(("law buddy report (46 pages)", law.read_bytes(), "accepted"))
    wrong = 0
    for label, content, expected in cases:
        name, mime = (
            ("check.txt", "text/plain")
            if label == "plain text file"
            else ("check.pdf", "application/pdf")
        )
        project = http.post(
            "/v1/projects",
            json={"title": f"QA-PAGES {label}", "source_type": "pdf", "target_duration_ms": 60_000},
            headers={"Idempotency-Key": str(uuid.uuid4())},
        )
        project.raise_for_status()
        project_id = project.json()["id"]
        try:
            response = http.post(
                f"/v1/projects/{project_id}/sources",
                files={"file": (name, content, mime)},
                headers={"Idempotency-Key": str(uuid.uuid4())},
            )
        except (httpx.ReadError, httpx.WriteError) as error:
            # The API refuses a body that is far over the limit as soon as it sees the declared
            # length and closes the connection; on Windows the client can see that as a reset
            # before it has read the 413. What matters is that nothing was stored.
            listed = http.get(f"/v1/projects/{project_id}/sources").json()["items"]
            ok = expected == "refused_size" and not listed
            wrong += not ok
            print(json.dumps({"case": label, "bytes": len(content), "status": None,
                              "result": "refused_size" if ok else "connection_error",
                              "expected": expected, "sources_stored": len(listed), "ok": ok,
                              "error": f"connection closed by the server: {type(error).__name__}"}
            ))  # fmt: skip
            continue
        listed = http.get(f"/v1/projects/{project_id}/sources").json()["items"]
        body = response.json()
        if response.status_code == 201:
            got = "accepted" if body["status"] == "parsed" else body["status"]
            detail = {"pages": body["page_count"], "reason": body.get("failure_reason")}
        elif response.status_code == 422 and body["error"]["code"] == "VALIDATION_ERROR":
            got = "refused_type"
            detail = {"error": body["error"]["details"]["field_errors"][0]["message"]}
        elif response.status_code == 422:
            got = "refused_pages"
            detail = {"error": body["error"]["message"], "details": body["error"].get("details")}
        elif response.status_code == 413:
            got = "refused_size"
            detail = {"error": body["error"]["message"]}
        else:
            got = f"http_{response.status_code}"
            detail = body
        stored = len(listed)
        ok = got == expected and (stored == 0) == got.startswith("refused")
        wrong += not ok
        print(
            json.dumps(
                {"case": label, "bytes": len(content), "status": response.status_code,
                 "result": got, "expected": expected, "sources_stored": stored, "ok": ok,
                 **detail},
            )
        )  # fmt: skip
    return 1 if wrong else 0


if __name__ == "__main__":
    raise SystemExit(main())
