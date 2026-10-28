"""Upload a real PDF of exactly the upload limit, and one byte over, to the QA API (development).

    uv run python scripts/check_upload_limit.py            # QA API on :8001, QA database

Builds two valid one-page PDFs padded with an unreferenced stream object to exactly
``MAX_UPLOAD_BYTES`` (52,428,800 bytes by default) and one byte more, uploads each to a fresh QA
project through the real HTTP stack (body-size middleware, router, parser), and prints the status
codes and messages. Expected: 201 for the first, 413 for the second.
"""

from __future__ import annotations

import json
import sys
import uuid

import httpx

from edutoon.core.config import get_settings

BASE = "http://127.0.0.1:8001"


def padded_pdf(size: int) -> bytes:
    """A valid one-page PDF of exactly ``size`` bytes (text 'Upload limit check.')."""
    head = b"%PDF-1.4\n"
    content = b"BT /F1 24 Tf 72 720 Td (Upload limit check.) Tj ET"
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R"
        b" >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length %d >>\nstream\n" % len(content) + content + b"\nendstream",
    ]

    def build(padding: int) -> bytes:
        parts = [head]
        offsets = []
        all_objects = [
            *objects,
            b"<< /Length %d >>\nstream\n" % padding + b"0" * padding + b"\nendstream",
        ]
        for number, body in enumerate(all_objects, start=1):
            offsets.append(sum(len(p) for p in parts))
            parts.append(b"%d 0 obj\n" % number + body + b"\nendobj\n")
        xref_at = sum(len(p) for p in parts)
        xref = [b"xref\n0 %d\n" % (len(all_objects) + 1), b"0000000000 65535 f \n"]
        xref += [b"%010d 00000 n \n" % offset for offset in offsets]
        trailer = b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (
            len(all_objects) + 1,
            xref_at,
        )
        return b"".join(parts) + b"".join(xref) + trailer

    # The padding's own length digits change the size, so settle it in two passes.
    data = build(0)
    padding = size - len(data)
    data = build(padding)
    data = build(padding - (len(data) - size))
    assert len(data) == size, (len(data), size)
    return data


def main() -> int:
    limit = get_settings().MAX_UPLOAD_BYTES
    http = httpx.Client(base_url=BASE, headers={"Authorization": "Bearer ui-qa-token"}, timeout=600)
    results = []
    for size in (limit, limit + 1):
        project = http.post(
            "/v1/projects",
            json={"title": f"QA-LIMIT {size}", "source_type": "pdf", "target_duration_ms": 60_000},
            headers={"Idempotency-Key": str(uuid.uuid4())},
        ).json()
        pdf = padded_pdf(size)
        response = http.post(
            f"/v1/projects/{project['id']}/sources",
            files={"file": ("limit.pdf", pdf, "application/pdf")},
            headers={"Idempotency-Key": str(uuid.uuid4())},
        )
        message = (
            response.json().get("error", {}).get("message") if response.status_code >= 400 else None
        )
        results.append({"bytes": size, "status": response.status_code, "message": message})
        print(json.dumps(results[-1]))
    ok = results[0]["status"] == 201 and results[1]["status"] == 413
    print("RESULT", "ok" if ok else "UNEXPECTED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
