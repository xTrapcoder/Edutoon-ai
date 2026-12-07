"""Drive one project through the whole pipeline over HTTP, as the web app does. DEVELOPMENT ONLY.

The three offered modes (2026-10-27):

    uv run python scripts/e2e_acceptance.py --mode pdf --file F.pdf --title "QA-ACC pdf"
    uv run python scripts/e2e_acceptance.py --mode keywords --keywords "a;b;c"
    uv run python scripts/e2e_acceptance.py --mode both --file F.pdf --keywords "a;b"

and the earlier ones, kept for projects made before then:

    uv run python scripts/e2e_acceptance.py --mode text --file F.txt
    uv run python scripts/e2e_acceptance.py --mode instructions --file F.pdf --instructions "..."
    uv run python scripts/e2e_acceptance.py --mode scan --file F.pdf

Every accepted topic is kept unless ``--accept-first N`` says otherwise: the section plan handles
any number (``domain.section_plan``). A refusal the product explains is answered with its own
remedy (reject the topics it names as having no verified evidence; choose the length the evidence
can carry), never by padding. After the render the coverage report is fetched and printed.

It talks to the QA API (``dev_qa_api.py`` on :8001, QA database) with the QA stand-in token, needs
``dev_qa_worker.py`` running. With ``--anonymous`` it instead asks the API under test for a visitor
session, as the web app does while ``AUTH_MODE=anonymous`` (point ``--base`` at an isolated stack,
never at the application holding real projects). It stops at the first failed or stuck step with
the job's own message. Every step waits for the job it started - a successful create or upload is
never counted as a finished video. Prints one JSON summary line at the end.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import uuid
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any

import httpx

TERMINAL = {"succeeded", "failed", "cancelled"}


class StopRun(Exception):  # noqa: N818 - a stop signal, not an error type
    """A step failed or stalled; the message says which."""


class Driver:
    def __init__(self, base: str, token: str) -> None:
        self.http = httpx.Client(
            base_url=base, headers={"Authorization": f"Bearer {token}"}, timeout=120
        )

    def say(self, step: str, **info: Any) -> None:
        stamp = time.strftime("%H:%M:%S")
        print(f"[{stamp}] {step} {json.dumps(info, default=str)[:400]}", flush=True)

    def call(self, method: str, path: str, ok: tuple[int, ...] = (200, 201, 202), **kw: Any) -> Any:
        headers = kw.pop("headers", {})
        if method != "GET":
            headers["Idempotency-Key"] = str(uuid.uuid4())
        # uvicorn closes an idle keep-alive connection after 5 s, which a 5 s poll can race with:
        # a dropped connection is retried, never mistaken for a failed step. Repeating a mutation
        # is safe because the same Idempotency-Key is sent again.
        for attempt in range(4):
            try:
                r = self.http.request(method, path, headers=headers, **kw)
                break
            except (httpx.RemoteProtocolError, httpx.ConnectError, httpx.ReadError):
                if attempt == 3:
                    raise
                time.sleep(1)
        if r.status_code not in ok:
            raise StopRun(f"{method} {path} -> {r.status_code}: {r.text[:500]}")
        return r.json() if r.content else None

    def jobs(self, pid: str) -> list[dict[str, Any]]:
        return self.call("GET", f"/v1/projects/{pid}/jobs?limit=100")["items"]  # type: ignore[no-any-return]

    def wait_job(self, pid: str, kind: str, since: str, minutes: int = 40) -> dict[str, Any]:
        """Wait for the newest job of ``kind`` created at/after ``since`` to end; return it."""
        deadline = time.time() + minutes * 60
        while time.time() < deadline:
            mine = [j for j in self.jobs(pid) if j["kind"] == kind and j["created_at"] >= since]
            if mine:
                job = max(mine, key=lambda j: j["created_at"])
                if job["status"] in TERMINAL:
                    self.say(f"job {kind}", status=job["status"], error=job["error"])
                    if job["status"] != "succeeded":
                        raise StopRun(f"{kind} {job['status']}: {job['error']}")
                    return job  # type: ignore[no-any-return]
            time.sleep(5)
        raise StopRun(f"{kind} did not finish within {minutes} minutes")

    def now(self) -> str:
        """The API's own clock (a health call's Date header), in the API's timestamp format."""
        date = parsedate_to_datetime(self.http.get("/health").headers["date"])
        return date.strftime("%Y-%m-%dT%H:%M:%S")


def anonymous_token(base: str) -> str:
    """A new visitor session from the API under test (``AUTH_MODE=anonymous`` only)."""
    r = httpx.post(
        f"{base}/v1/auth/anonymous", headers={"Idempotency-Key": str(uuid.uuid4())}, timeout=30
    )
    if r.status_code != 201:
        raise StopRun(f"POST /v1/auth/anonymous -> {r.status_code}: {r.text[:300]}")
    return str(r.json()["token"])


def run(args: argparse.Namespace) -> dict[str, Any]:
    d = Driver(args.base, anonymous_token(args.base) if args.anonymous else "ui-qa-token")
    health = d.http.get("/health").json()
    if health.get("worker") != "ok":
        raise StopRun(f"No worker is running for this API: {health}")
    keywords_only = args.mode == "keywords"
    if not keywords_only and not args.file:
        raise StopRun(f"--mode {args.mode} needs --file")
    path = Path(args.file) if args.file else Path("keywords")
    text_mode = args.mode == "text"
    body: dict[str, Any] = {
        "title": args.title or f"QA-ACC {args.mode} {path.stem}",
        "source_type": "text" if text_mode else ("topic" if keywords_only else "pdf"),
        "language": args.language,
        "target_duration_ms": args.target_seconds * 1000,
    }
    if args.mode == "instructions":
        body["instructions"] = args.instructions
    coverage = None
    by: dict[str, int] = {}
    if args.project:
        pid = args.project
        done = [
            j for j in d.jobs(pid) if j["kind"] == "extract_claims" and j["status"] == "succeeded"
        ]
        if not done:
            raise StopRun("--project needs a project whose claims were already extracted")
        d.say("resuming after claims", id=pid)
    else:
        project = d.call("POST", "/v1/projects", json=body)
        pid = project["id"]
        d.say("project created", id=pid, mode=args.mode)
        t0 = d.now()
        if keywords_only:
            src = None
        elif text_mode:
            src = d.call(
                "POST",
                f"/v1/projects/{pid}/sources/text",
                json={"title": path.name, "text": path.read_text(encoding="utf-8")},
            )
        else:
            src = d.call(
                "POST",
                f"/v1/projects/{pid}/sources",
                files={"file": (path.name, path.read_bytes(), "application/pdf")},
            )
        if src is not None:
            for _ in range(120):
                sources = d.call("GET", f"/v1/projects/{pid}/sources")["items"]
                src = next(s for s in sources if s["id"] == src["id"])
                if src["status"] in ("parsed", "failed"):
                    break
                time.sleep(5)
            d.say(
                "source settled",
                status=src["status"],
                method=src.get("extraction_method"),
                ocr_pages=src.get("ocr_page_count"),
                reason=src.get("failure_reason"),
            )
            if src["status"] != "parsed":
                return {
                    "project_id": pid,
                    "outcome": "source_failed",
                    "reason": src.get("failure_reason"),
                }
            d.wait_job(pid, "build_evidence", t0)

        if args.mode in ("keywords", "both"):
            kws = [k.strip() for k in args.keywords.split(";") if k.strip()]
            d.call("POST", f"/v1/projects/{pid}/topics", json={"keywords": kws})
        t = d.now()
        d.call("POST", f"/v1/projects/{pid}/topics/extraction", json={})
        extraction = d.wait_job(pid, "extract_topics", t)
        topics = d.call("GET", f"/v1/projects/{pid}/topics")["items"]
        d.say("topics", titles=[x["title"] for x in topics], origins=[x["origin"] for x in topics])
        d.say(
            "extraction",
            **{
                key: (extraction.get("result") or {}).get(key)
                for key in ("windows", "chars_read", "chars_total", "front_matter_set_aside")
            },
        )
        # The review step: a person accepts the topics they want covered - here every one, unless
        # --accept-first limits it (the section plan handles any number of topics).
        room = args.accept_first or len(topics)
        for index, topic in enumerate(topics):
            if topic["status"] == "proposed":
                status = "accepted" if index < room else "rejected"
                d.call("PATCH", f"/v1/projects/{pid}/topics/{topic['id']}", json={"status": status})
        coverage = None
        if args.mode == "both":
            coverage = d.call("GET", f"/v1/projects/{pid}/topics/coverage")
            d.say("keyword coverage", coverage=coverage)

        t = d.now()
        d.call("POST", f"/v1/projects/{pid}/claim-verifications/extraction", json={})
        d.wait_job(pid, "extract_claims", t)
        claims = d.call("GET", f"/v1/projects/{pid}/claim-verifications?limit=100")["items"]
        by = {}
        for c in claims:
            by[c["status"]] = by.get(c["status"], 0) + 1
        d.say("claims", total=len(claims), by_status=by)

    t = d.now()
    refusal: dict[str, Any] | None = None
    rejected_for_no_evidence: list[str] = []
    first = d.http.post(
        f"/v1/projects/{pid}/scripts", json={}, headers={"Idempotency-Key": str(uuid.uuid4())}
    )
    if first.status_code == 400 and (
        first.json()["error"].get("details", {}).get("reason") == "no_verified_evidence"
    ):
        # The product's remedy: a topic with no verified evidence is rejected (it is reported, and
        # the coverage report lists it as excluded), never taught from nothing.
        named = set(first.json()["error"]["details"].get("topics", []))
        for topic in d.call("GET", f"/v1/projects/{pid}/topics")["items"]:
            if topic["title"] in named and topic["status"] == "accepted":
                d.call(
                    "PATCH", f"/v1/projects/{pid}/topics/{topic['id']}", json={"status": "rejected"}
                )
                rejected_for_no_evidence.append(topic["title"])
        d.say("rejected topics with no verified evidence", topics=rejected_for_no_evidence)
        first = d.http.post(
            f"/v1/projects/{pid}/scripts", json={}, headers={"Idempotency-Key": str(uuid.uuid4())}
        )
    if first.status_code == 400 and (
        first.json()["error"].get("details", {}).get("reason") == "insufficient_evidence"
    ):
        # The product's own remedy: the evidence cannot honestly fill the target, so the person
        # chooses the length it can carry (or accepts more topics). Nothing is padded or invented.
        refusal = first.json()["error"]["details"]
        d.say("script refused: insufficient evidence", details=refusal)
        d.call(
            "PATCH",
            f"/v1/projects/{pid}",
            json={"target_duration_ms": max(60_000, refusal["defensible_duration_ms"])},
        )
        first = d.http.post(
            f"/v1/projects/{pid}/scripts", json={}, headers={"Idempotency-Key": str(uuid.uuid4())}
        )
    if first.status_code not in (200, 201, 202):
        raise StopRun(f"POST scripts -> {first.status_code}: {first.text[:500]}")
    job = d.wait_job(pid, "generate_script", t, minutes=90)
    scripts = d.call("GET", f"/v1/projects/{pid}/scripts")["items"]
    script = max(scripts, key=lambda s: s["created_at"])
    sid = script["id"]
    d.say(
        "script",
        id=sid,
        status=script["status"],
        shortfall=(job.get("result") or {}).get("shortfall_reason"),
    )
    d.call("POST", f"/v1/projects/{pid}/scripts/{sid}/approval")
    d.say("script approved")

    t = d.now()
    d.call("POST", f"/v1/projects/{pid}/scripts/{sid}/synthesis", json={})
    d.wait_job(pid, "synthesise_voice", t)
    t = d.now()
    d.call("POST", f"/v1/projects/{pid}/scripts/{sid}/storyboard", json={})
    d.wait_job(pid, "generate_storyboard", t, minutes=90)
    t = d.now()
    d.call(
        "POST",
        f"/v1/projects/{pid}/scripts/{sid}/render",
        json={"orientation": "horizontal", "quality": "high"},
    )
    d.wait_job(pid, "render_video", t, minutes=40)

    url = f"/v1/projects/{pid}/scripts/{sid}/render/video?orientation=horizontal&quality=high"
    rng = d.http.get(url, headers={"Range": "bytes=0-1023"})
    d.say(
        "stream",
        status=rng.status_code,
        length=len(rng.content),
        content_range=rng.headers.get("content-range"),
    )
    out = Path(args.out) / f"{args.label or args.mode}.mp4"
    out.parent.mkdir(parents=True, exist_ok=True)
    with d.http.stream("GET", url) as r, out.open("wb") as fh:
        for chunk in r.iter_bytes():
            fh.write(chunk)
    d.say("downloaded", path=str(out), bytes=out.stat().st_size)
    topic_coverage = d.call("GET", f"/v1/projects/{pid}/scripts/{sid}/coverage")
    d.say(
        "coverage",
        complete=topic_coverage["complete"],
        counts=topic_coverage["counts"],
        lesson_topics=topic_coverage["lesson_topic_count"],
        inventory=topic_coverage["inventory_count"],
    )
    (out.parent / f"{args.label or args.mode}-coverage.json").write_text(
        json.dumps(topic_coverage, indent=2), encoding="utf-8"
    )
    return {
        "project_id": pid,
        "script_id": sid,
        "video": str(out),
        "claims": by,
        "stream_status": rng.status_code,
        "outcome": "video_downloaded",
        "coverage": coverage,
        "topic_coverage": {
            "complete": topic_coverage["complete"],
            "counts": topic_coverage["counts"],
        },
        "rejected_for_no_evidence": rejected_for_no_evidence,
        "evidence_refusal": refusal,
        "script_result": {
            key: (job.get("result") or {}).get(key)
            for key in (
                "estimated_duration_ms",
                "target_duration_ms",
                "first_pass_estimated_ms",
                "shortfall_reason",
                "grouped_sections",
                "concise_coverage",
                "section_count",
                "general_knowledge",
            )
        },
    }


def main() -> None:
    p = argparse.ArgumentParser()
    modes = ["pdf", "keywords", "both", "text", "instructions", "scan"]
    p.add_argument("--mode", required=True, choices=modes)
    p.add_argument("--file")
    p.add_argument("--accept-first", type=int, default=0)
    p.add_argument("--title")
    p.add_argument("--label")
    p.add_argument(
        "--language",
        default="en-IN",
        choices=["en-IN", "en-GB"],
        help="the project language; en-IN (the default) is narrated by the Indian-English voice",
    )
    p.add_argument("--project", help="resume a project whose claims are already extracted")
    p.add_argument("--keywords", default="")
    p.add_argument("--instructions", default="")
    p.add_argument("--target-seconds", type=int, default=90)
    p.add_argument("--base", default="http://127.0.0.1:8001")
    p.add_argument("--anonymous", action="store_true", help="sign in as a new anonymous visitor")
    p.add_argument("--out", default="var/review/acceptance")
    args = p.parse_args()
    try:
        result = run(args)
    except StopRun as stop:
        print("STOPPED:", stop)
        print("RESULT", json.dumps({"outcome": "stopped", "reason": str(stop)}))
        sys.exit(1)
    print("RESULT", json.dumps(result, default=str))


if __name__ == "__main__":
    main()
