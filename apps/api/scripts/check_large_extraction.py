"""Read a large PDF for topics through the QA stack and report the inventory. DEVELOPMENT ONLY.

    uv run python scripts/check_large_extraction.py --file path/to/large.pdf

Creates a QA project, uploads the PDF, waits for indexing, runs one topic extraction (the whole
document, part by part - ``domain.topic_batches``) and prints how it was read (parts, characters,
parts reused, duplicates merged, front matter set aside), how long it took, the model calls, and the
topic inventory. Stops there: no claims, script or video. Needs the QA API (:8001) and QA worker.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from e2e_acceptance import Driver, StopRun


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--file", required=True)
    parser.add_argument("--base", default="http://127.0.0.1:8001")
    parser.add_argument("--out", default="var/review/e2e-2026-10-28")
    args = parser.parse_args()
    path = Path(args.file)
    d = Driver(args.base, "ui-qa-token")
    try:
        project = d.call(
            "POST",
            "/v1/projects",
            json={
                "title": f"QA-LARGE {path.stem}",
                "source_type": "pdf",
                "target_duration_ms": 600_000,
            },
        )
        pid = project["id"]
        t0 = d.now()
        src = d.call(
            "POST",
            f"/v1/projects/{pid}/sources",
            files={"file": (path.name, path.read_bytes(), "application/pdf")},
        )
        d.say("uploaded", pages=src.get("page_count"), status=src["status"])
        d.wait_job(pid, "build_evidence", t0, minutes=120)
        t = d.now()
        started = time.time()
        d.call("POST", f"/v1/projects/{pid}/topics/extraction", json={})
        job = d.wait_job(pid, "extract_topics", t, minutes=600)
        seconds = round(time.time() - started)
        topics = d.call("GET", f"/v1/projects/{pid}/topics")["items"]
    except StopRun as stop:
        print("STOPPED:", stop)
        return 1
    result = job.get("result") or {}
    summary = {
        "project_id": pid,
        "seconds_waited": seconds,
        "topic_count": len(topics),
        "roots": sum(1 for t in topics if t["parent_id"] is None),
        **{
            key: result.get(key)
            for key in (
                "windows",
                "windows_reused",
                "chars_read",
                "chars_total",
                "chunks_total",
                "chunks_used",
                "chunks_split",
                "duplicates_merged",
                "front_matter_set_aside",
                "parents_repaired",
                "dropped_uncited",
                "dropped_over_limit",
            )
        },
        "usage": (result.get("usage") or {}).get("total"),
        "titles": [t["title"] for t in topics],
    }
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / f"large-{path.stem}.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print("RESULT", json.dumps(summary)[:4000])
    return 0


if __name__ == "__main__":
    sys.exit(main())
