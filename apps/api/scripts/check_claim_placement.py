"""Check claim placement for a script's lesson - read only, development use.

Rebuilds the input ``services.scripts`` gives ``domain.claim_dedupe.dedupe_claims_across_topics``
for the script's own generation job (its topics in order, each with its supported claims) and
counts, per topic, the claims it would now be given that do not belong to it
(``domain.topic_alignment.claim_belongs_to``) - the placements that once put investor-goal facts
under "Taxation in PMS". With ``--recorded`` it also counts the same for what the job actually gave
each topic, when the job recorded it (``topic_claims``, since 2026-10-27).

    uv run python scripts/check_claim_placement.py --script <uuid> [--database edutoon_qa]
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker

from edutoon.core.config import get_settings
from edutoon.db.database import new_engine
from edutoon.domain.claim_dedupe import ClaimRef, TopicClaims, dedupe_claims_across_topics
from edutoon.domain.topic_alignment import claim_belongs_to, topic_names


def _database_url(name: str | None) -> str:
    url = get_settings().DATABASE_URL
    if name is None:
        return url
    head, _, _ = url.rpartition("/")
    return f"{head}/{name}"


async def _check(database: str | None, script_id: UUID) -> int:
    engine = new_engine(_database_url(database))
    maker = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with maker() as session:
            job = (
                await session.execute(
                    text(
                        "select j.payload, j.result, p.title from jobs j "
                        "join projects p on p.id = j.project_id where j.kind = 'generate_script' "
                        "and j.payload->>'script_id' = :sid order by j.created_at desc limit 1"
                    ),
                    {"sid": str(script_id)},
                )
            ).first()
            if job is None:
                print("No generation job found for that script.")
                return 1
            payload, result, project_title = job
            topic_ids = [UUID(t) for t in payload["topic_ids"]]
            topics = {
                row.id: row
                for row in (
                    await session.execute(
                        text(
                            "select id, title, keywords, summary from project_topics "
                            "where id = any(:ids)"
                        ),
                        {"ids": topic_ids},
                    )
                ).all()
            }
            claims = (
                await session.execute(
                    text(
                        "select id, topic_id, claim_text from claim_verifications "
                        "where topic_id = any(:ids) and status in ('supported', "
                        "'general_knowledge') order by created_at, id"
                    ),
                    {"ids": topic_ids},
                )
            ).all()
            await session.rollback()
    finally:
        await engine.dispose()

    extracted_for = {row.id: row.topic_id for row in claims}
    texts = {row.id: row.claim_text for row in claims}
    lesson = [
        TopicClaims(
            topic_id,
            topics[topic_id].title,
            [ClaimRef(row.id, row.claim_text) for row in claims if row.topic_id == topic_id],
            keywords=tuple(topics[topic_id].keywords or ()),
            summary=topics[topic_id].summary or "",
        )
        for topic_id in topic_ids
        if topic_id in topics
    ]
    names = topic_names(
        {t.topic_id: t.title for t in lesson},
        list(texts.values()),
        summaries={t.topic_id: t.summary for t in lesson},
        lesson_title=project_title,
    )
    placed = dedupe_claims_across_topics(lesson, lesson_title=project_title)
    recorded = result.get("topic_claims") if isinstance(result, dict) else None

    def foreign(topic_id: UUID, ids: list[UUID]) -> list[str]:
        return [
            texts.get(claim_id, "?")
            for claim_id in ids
            if claim_id in texts
            and not claim_belongs_to(
                topic_id,
                claim_text=texts[claim_id],
                extracted_for=extracted_for.get(claim_id),
                names=names,
            )
        ]

    total_now = 0
    total_then = 0
    for topic in lesson:
        now_ids = [UUID(str(c.id)) for c in placed[topic.topic_id]]
        now = foreign(topic.topic_id, now_ids)
        total_now += len(now)
        line = f"{topic.title[:48]:48} now {len(now_ids):2} given, {len(now)} foreign"
        if isinstance(recorded, dict) and str(topic.topic_id) in recorded:
            then_ids = [UUID(c) for c in recorded[str(topic.topic_id)]]
            then = foreign(topic.topic_id, then_ids)
            total_then += len(then)
            line += f" | recorded {len(then_ids):2} given, {len(then)} foreign"
        print(line)
        for claim in now:
            print(f"    now foreign: {claim[:100]}")
    print(json.dumps({"foreign_now": total_now, "foreign_recorded": total_then}))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--script", required=True)
    parser.add_argument("--database")
    args = parser.parse_args()
    return asyncio.run(_check(args.database, UUID(args.script)))


if __name__ == "__main__":
    sys.exit(main())
