"""Audit rendered videos for heading-vs-content problems - read only, development use.

For every script that has a rendered video (or the scripts named with ``--script``), computes the
topic-coverage report exactly as ``GET /v1/projects/{id}/scripts/{script_id}/coverage`` does
(``services.topic_coverage``) and prints, per video: each topic's class, the passages filed under
one heading that explain another topic, and the passages naming a concept their cited claims do not
state. Nothing is written to the database; the session is rolled back.

    uv run python scripts/audit_coverage.py                      # every rendered video
    uv run python scripts/audit_coverage.py --database edutoon_qa
    uv run python scripts/audit_coverage.py --script <uuid> --json out.json
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker

from edutoon.core.config import get_settings
from edutoon.db.database import new_engine
from edutoon.services.topic_coverage import get_script_coverage


def _database_url(name: str | None) -> str:
    url = get_settings().DATABASE_URL
    if name is None:
        return url
    head, _, _ = url.rpartition("/")
    return f"{head}/{name}"


async def _audit(database: str | None, scripts: list[UUID]) -> list[dict[str, Any]]:
    engine = new_engine(_database_url(database))
    maker = async_sessionmaker(engine, expire_on_commit=False)
    found: list[dict[str, Any]] = []
    try:
        async with maker() as session:
            if scripts:
                rows = (
                    await session.execute(
                        text(
                            "select s.id, s.project_id, p.owner_id, p.title, p.source_type, "
                            "p.target_duration_ms, null::bigint as duration_ms "
                            "from scripts s join projects p on p.id = s.project_id "
                            "where s.id = any(:ids)"
                        ),
                        {"ids": scripts},
                    )
                ).all()
            else:
                rows = (
                    await session.execute(
                        text(
                            "select distinct on (ro.script_id) ro.script_id, ro.project_id, "
                            "p.owner_id, p.title, p.source_type, p.target_duration_ms, "
                            "ro.duration_ms from render_outputs ro "
                            "join projects p on p.id = ro.project_id "
                            "order by ro.script_id, ro.updated_at desc"
                        )
                    )
                ).all()
            for script_id, project_id, owner_id, title, source_type, target, duration in rows:
                coverage = await get_script_coverage(
                    session, project_id=project_id, owner_id=owner_id, script_id=script_id
                )
                report = coverage.report
                found.append(
                    {
                        "project_title": title,
                        "project_id": str(project_id),
                        "script_id": str(script_id),
                        "source_type": source_type,
                        "target_s": round(target / 1000) if target else None,
                        "video_s": round(duration / 1000, 1) if duration else None,
                        "complete": report.complete,
                        "counts": dict(report.counts),
                        "lesson_topics": report.lesson_topic_count,
                        "topics": [
                            {
                                "title": t.title,
                                "coverage": t.coverage,
                                "claims": f"{t.claims_narrated}/{t.claims_given}",
                                "narration_s": round(t.narration_ms / 1000, 1),
                                "reasons": list(t.reasons),
                            }
                            for t in report.topics
                            if t.coverage != "excluded"
                        ],
                        "off_topic": [
                            {
                                "segment": o.segment_index + 1,
                                "heading": o.topic_title,
                                "explains": list(o.explains_titles),
                                "narration": o.narration_text,
                            }
                            for o in report.off_topic
                        ],
                        "concept_mismatches": [
                            {
                                "segment": c.segment_index + 1,
                                "heading": c.topic_title,
                                "concepts": list(c.concepts),
                                "narration": c.narration_text,
                            }
                            for c in report.concept_mismatches
                        ],
                    }
                )
            await session.rollback()
    finally:
        await engine.dispose()
    return found


def _print(found: list[dict[str, Any]]) -> None:
    for video in found:
        counts = video["counts"]
        print(
            f"\n== {video['project_title']} ({video['source_type']}, target {video['target_s']} s,"
            f" video {video['video_s']} s) script {video['script_id']}"
        )
        print(
            f"   complete={video['complete']}  full={counts['full']} concise={counts['concise']}"
            f" insufficient={counts['insufficient']} missing={counts['missing']}"
            f" excluded={counts['excluded']}  off-topic={len(video['off_topic'])}"
            f" concept={len(video['concept_mismatches'])}"
        )
        for topic in video["topics"]:
            if topic["coverage"] in ("insufficient", "missing"):
                print(
                    f"   - {topic['coverage']:12} {topic['title'][:60]} ({topic['claims']} claims,"
                    f" {topic['narration_s']} s): {' '.join(topic['reasons'])}"
                )
        for off in video["off_topic"]:
            print(
                f"   ! off-topic passage {off['segment']} under '{off['heading'][:50]}' explains"
                f" {off['explains'] or ['(no lesson topic)']}: {off['narration'][:110]}"
            )
        for mismatch in video["concept_mismatches"]:
            print(
                f"   ! concept passage {mismatch['segment']} under '{mismatch['heading'][:40]}'"
                f" names {mismatch['concepts']}: {mismatch['narration'][:110]}"
            )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", help="database name (default: the configured one)")
    parser.add_argument("--script", action="append", default=[], help="a script id to audit")
    parser.add_argument("--json", type=Path, help="also write the findings to this file")
    args = parser.parse_args()
    found = asyncio.run(_audit(args.database, [UUID(s) for s in args.script]))
    _print(found)
    if args.json:
        args.json.write_text(json.dumps(found, indent=2, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
