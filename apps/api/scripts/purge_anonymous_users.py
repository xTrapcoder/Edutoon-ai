"""Remove anonymous visitors idle for ANON_IDLE_RETENTION_DAYS, with their projects and files.

    uv run python scripts/purge_anonymous_users.py            # remove them
    uv run python scripts/purge_anonymous_users.py --dry-run  # only count them

Run it from a scheduler (daily is plenty). It is safe to repeat and to interrupt: each visitor is
removed in its own transaction, and only ``anonymous`` rows can ever be deleted (the delete is
guarded in SQL). Clerk users and their data are never touched.
"""

from __future__ import annotations

import argparse
import asyncio
from datetime import UTC, datetime, timedelta

from edutoon.core.config import get_settings
from edutoon.db.database import get_engine
from edutoon.db.session import get_sessionmaker
from edutoon.providers.storage import get_storage_client
from edutoon.repositories import users as users_repo
from edutoon.services import anonymous_sessions


async def main(dry_run: bool) -> None:
    settings = get_settings()
    async with get_sessionmaker()() as session:
        if dry_run:
            before = datetime.now(UTC) - timedelta(days=settings.ANON_IDLE_RETENTION_DAYS)
            ids = await users_repo.list_idle_anonymous_ids(
                session, idle_before=before, limit=100_000
            )
            print(
                f"{len(ids)} idle visitors (not seen for {settings.ANON_IDLE_RETENTION_DAYS} days)."
            )
        else:
            storage = get_storage_client(
                endpoint_url=settings.STORAGE_ENDPOINT_URL,
                access_key_id=settings.STORAGE_ACCESS_KEY_ID,
                secret_access_key=settings.STORAGE_SECRET_ACCESS_KEY,
            )
            report = await anonymous_sessions.purge_idle_visitors(session, storage, batch=1000)
            print(
                f"Removed {report.visitors_removed} visitors "
                f"and {report.projects_removed} projects."
            )
    await get_engine().dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dry-run", action="store_true")
    asyncio.run(main(parser.parse_args().dry_run))
