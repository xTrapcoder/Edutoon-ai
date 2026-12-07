"""Per-video audit of rendered lessons for wrong content under a heading - read only, development.

For each script (default: the seven 2026-10-18 acceptance videos), from the database as it is:

- **cross-topic citations**: passages citing a claim that was extracted for a different topic than
  the one the passage is filed under; each is *justified* when that topic's title names the claim or
  its title and summary describe it (``domain.topic_alignment.claim_belongs_to``), otherwise it is a
  **heading/narration mismatch** (the passage teaches another topic's fact under this heading);
- **topic substitutions**: per heading, which other topics' facts it narrates instead of its own;
- **missing definitions**: lesson topics whose definition claim exists but is not narrated, and
  insufficient / missing topics (``services.topic_coverage``);
- **concept mismatches**: a passage naming a concept its cited claims do not state.

A video is marked **UNSAFE** when it has a heading/narration mismatch or a concept mismatch (it
presents content under the wrong name), **INCOMPLETE** when a lesson topic is insufficient or
missing, otherwise **OK**. Nothing is written; the session is rolled back.

    PYTHONPATH=. uv run python scripts/audit_demo_videos.py [--script UUID ...] [--json out.json]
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
from edutoon.domain.topic_alignment import claim_belongs_to, topic_names, unnamed_concepts
from edutoon.services.topic_coverage import get_script_coverage

SEVEN = {
    "01a14b86-9e44-7600-80c1-7125b966dc6c": "accept_pdf_human_heart.mp4 (A: PDF)",
    "01a14c66-34bb-7010-b5a9-ac893751773b": "accept_text_python_basics.mp4 (B: pasted text)",
    "01a14be8-3dfc-711e-98a3-7b2903040c8a": "accept_keywords_human_heart.mp4 (C: PDF + keywords)",
    "01a14c0d-e2f3-721c-bc2e-cfeb7f29a5ca": "accept_instructions_D1_beginner.mp4 (D1)",
    "01a14bc0-d300-705a-a149-6ae6dde6b395": "accept_instructions_D2_advanced.mp4 (D2)",
    "01a14bcb-856b-721c-8431-7c1b6e9a4fc5": "accept_scanned_solar_system.mp4 (E: scanned PDF)",
    "01a14bcd-4d74-7687-b5bf-a57cb9a944dd": "accept_topic_machine_learning.mp4 (F: topic only)",
}


async def _audit_one(session: Any, script_id: UUID, label: str) -> dict[str, Any]:
    row = (
        await session.execute(
            text(
                "select s.project_id, p.owner_id, p.title, j.payload from scripts s "
                "join projects p on p.id = s.project_id left join jobs j on "
                "j.kind = 'generate_script' and j.payload->>'script_id' = s.id::text "
                "where s.id = :sid order by j.created_at desc limit 1"
            ),
            {"sid": script_id},
        )
    ).one()
    project_id, owner_id, project_title, payload = row
    segments = (
        await session.execute(
            text(
                "select ss.segment_index, ss.topic_id, ss.narration_text, "
                "coalesce(array_agg(sc.claim_verification_id) filter "
                "(where sc.claim_verification_id is not null), '{}') "
                "from script_segments ss left join script_segment_claims sc "
                "on sc.script_segment_id = ss.id where ss.script_id = :sid "
                "group by ss.id order by ss.segment_index"
            ),
            {"sid": script_id},
        )
    ).all()
    topics = {
        r.id: r
        for r in (
            await session.execute(
                text("select id, title, summary from project_topics where project_id = :pid"),
                {"pid": project_id},
            )
        ).all()
    }
    claims = {
        r.id: r
        for r in (
            await session.execute(
                text(
                    "select id, topic_id, claim_text from claim_verifications "
                    "where project_id = :pid"
                ),
                {"pid": project_id},
            )
        ).all()
    }
    lesson = [UUID(t) for t in (payload or {}).get("topic_ids", [])] or list(
        dict.fromkeys(s.topic_id for s in segments if s.topic_id)
    )
    names = topic_names(
        {t: topics[t].title for t in lesson if t in topics},
        [c.claim_text for c in claims.values()],
        summaries={t: topics[t].summary or "" for t in lesson if t in topics},
        lesson_title=project_title,
    )
    title_text = " ".join([project_title, *(topics[t].title for t in lesson if t in topics)])

    def title(topic_id: Any) -> str:
        return topics[topic_id].title if topic_id in topics else "(no topic)"

    cross_justified = 0
    mismatches: list[dict[str, Any]] = []
    substitutions: dict[str, set[str]] = {}
    concept: list[dict[str, Any]] = []
    for index, topic_id, narration, cited in segments:
        known = [claims[c] for c in cited if c in claims]
        foreign = [c for c in known if c.topic_id != topic_id]
        if foreign:
            belongs = [
                c
                for c in known
                if claim_belongs_to(
                    topic_id, claim_text=c.claim_text, extracted_for=c.topic_id, names=names
                )
            ]
            if belongs:
                cross_justified += 1
            else:
                sources = sorted({title(c.topic_id) for c in foreign})
                mismatches.append(
                    {
                        "passage": index + 1,
                        "heading": title(topic_id),
                        "explains": sources,
                        "narration": narration,
                    }
                )
                substitutions.setdefault(title(topic_id), set()).update(sources)
        found = unnamed_concepts(narration, [c.claim_text for c in known], title_text=title_text)
        if found:
            concept.append(
                {
                    "passage": index + 1,
                    "heading": title(topic_id),
                    "concepts": list(found),
                    "narration": narration,
                }
            )

    coverage = (
        await get_script_coverage(
            session, project_id=project_id, owner_id=owner_id, script_id=script_id
        )
    ).report
    lesson_topics = [t for t in coverage.topics if t.coverage != "excluded"]
    missing_definitions = [
        t.title for t in lesson_topics if t.definition_available and not t.definition_narrated
    ]
    weak = [
        {"topic": t.title, "class": t.coverage, "seconds": round(t.narration_ms / 1000, 1)}
        for t in lesson_topics
        if t.coverage in ("insufficient", "missing")
    ]
    verdict = "UNSAFE" if (mismatches or concept) else ("INCOMPLETE" if weak else "OK")
    return {
        "video": label,
        "script_id": str(script_id),
        "project": project_title,
        "verdict": verdict,
        "lesson_topics": len(lesson_topics),
        "counts": dict(coverage.counts),
        "passages": len(segments),
        "cross_topic_citations": cross_justified + len(mismatches),
        "cross_topic_justified": cross_justified,
        "heading_narration_mismatches": mismatches,
        "topic_substitutions": {k: sorted(v) for k, v in substitutions.items()},
        "concept_mismatches": concept,
        "missing_definitions": missing_definitions,
        "insufficient_or_missing": weak,
    }


async def _main(database: str | None, scripts: dict[str, str]) -> list[dict[str, Any]]:
    url = get_settings().DATABASE_URL
    if database:
        url = f"{url.rpartition('/')[0]}/{database}"
    engine = new_engine(url)
    try:
        async with async_sessionmaker(engine, expire_on_commit=False)() as session:
            found = [await _audit_one(session, UUID(s), label) for s, label in scripts.items()]
            await session.rollback()
    finally:
        await engine.dispose()
    return found


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--script", action="append", default=[])
    parser.add_argument("--database")
    parser.add_argument("--json", type=Path)
    args = parser.parse_args()
    scripts = {s: s for s in args.script} or SEVEN
    found = asyncio.run(_main(args.database, scripts))
    for v in found:
        print(f"\n== {v['video']} [{v['verdict']}] - {v['project']}")
        print(
            f"   topics {v['lesson_topics']}, passages {v['passages']}, coverage {v['counts']}, "
            f"cross-topic citations {v['cross_topic_citations']} "
            f"({v['cross_topic_justified']} justified)"
        )
        for m in v["heading_narration_mismatches"]:
            print(
                f"   ! mismatch p{m['passage']} under '{m['heading']}' explains {m['explains']}: "
                f"{m['narration'][:100]}"
            )
        for c in v["concept_mismatches"]:
            print(f"   ! concept p{c['passage']} names {c['concepts']}: {c['narration'][:100]}")
        if v["missing_definitions"]:
            print(f"   - definition not narrated: {v['missing_definitions']}")
        for w in v["insufficient_or_missing"]:
            print(f"   - {w['class']}: {w['topic']} ({w['seconds']} s)")
    if args.json:
        args.json.write_text(json.dumps(found, indent=2, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
