from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.engine import RowMapping
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from edutoon.core.errors import raise_conflict_from_integrity_error
from edutoon.core.pagination import Page, paginate_rows
from edutoon.db.tables import users
from edutoon.domain.anonymous_session import email_for


@dataclass(frozen=True, slots=True)
class UserRecord:
    id: UUID
    clerk_user_id: str | None
    email: str
    display_name: str | None
    status: str
    role: str
    created_at: datetime
    updated_at: datetime
    last_seen_at: datetime | None = None


def _from_row(row: RowMapping) -> UserRecord:
    return UserRecord(
        id=row["id"],
        clerk_user_id=row["clerk_user_id"],
        email=row["email"],
        display_name=row["display_name"],
        status=row["status"],
        role=row["role"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
        last_seen_at=row["last_seen_at"],
    )


async def create(
    session: AsyncSession,
    *,
    email: str,
    role: str,
    clerk_user_id: str | None = None,
    display_name: str | None = None,
) -> UserRecord:
    """Insert a user. ``role`` is required on purpose: there is no default role, so nothing
    can create an account without choosing one (and the column has no default either)."""
    stmt = (
        users.insert()
        .values(email=email, role=role, clerk_user_id=clerk_user_id, display_name=display_name)
        .returning(*users.c)
    )
    try:
        result = await session.execute(stmt)
    except IntegrityError as exc:
        raise_conflict_from_integrity_error(exc)
    return _from_row(result.mappings().one())


# An anonymous visitor (``domain.anonymous_session``) is not a person the organisation manages: the
# functions the administrator's screens use never return one, so a visitor cannot be listed, edited,
# promoted or enrolled through them. Visitors are reached only by the functions at the end of
# this file.
_NOT_ANONYMOUS = users.c.role != "anonymous"


async def get_by_id(session: AsyncSession, user_id: UUID) -> UserRecord | None:
    stmt = select(users).where(users.c.id == user_id, _NOT_ANONYMOUS)
    row = (await session.execute(stmt)).mappings().one_or_none()
    return _from_row(row) if row is not None else None


async def get_by_email(session: AsyncSession, email: str) -> UserRecord | None:
    stmt = select(users).where(users.c.email == email)
    row = (await session.execute(stmt)).mappings().one_or_none()
    return _from_row(row) if row is not None else None


async def get_by_clerk_user_id(session: AsyncSession, clerk_user_id: str) -> UserRecord | None:
    stmt = select(users).where(users.c.clerk_user_id == clerk_user_id)
    row = (await session.execute(stmt)).mappings().one_or_none()
    return _from_row(row) if row is not None else None


async def active_admin_exists(session: AsyncSession) -> bool:
    stmt = select(users.c.id).where(users.c.role == "admin", users.c.status == "active").limit(1)
    return (await session.execute(stmt)).first() is not None


async def lock_and_count_active_admins(session: AsyncSession) -> int:
    """Lock every active administrator's row and return how many there are, so two concurrent
    demotions cannot each see "there is another administrator" and leave none."""
    stmt = (
        select(users.c.id)
        .where(users.c.role == "admin", users.c.status == "active")
        .order_by(users.c.id)
        .with_for_update()
    )
    return len((await session.execute(stmt)).all())


async def get_by_id_for_update(session: AsyncSession, user_id: UUID) -> UserRecord | None:
    stmt = select(users).where(users.c.id == user_id, _NOT_ANONYMOUS).with_for_update()
    row = (await session.execute(stmt)).mappings().one_or_none()
    return _from_row(row) if row is not None else None


async def update_role_and_status(
    session: AsyncSession, user_id: UUID, *, role: str, status: str
) -> UserRecord:
    stmt = (
        users.update()
        .where(users.c.id == user_id)
        .values(role=role, status=status)
        .returning(*users.c)
    )
    return _from_row((await session.execute(stmt)).mappings().one())


async def count(session: AsyncSession) -> int:
    stmt = select(func.count()).select_from(users).where(_NOT_ANONYMOUS)
    return int((await session.execute(stmt)).scalar_one())


async def list_page(
    session: AsyncSession, *, limit: int = 50, cursor: str | None = None
) -> Page[UserRecord]:
    stmt = select(users).where(_NOT_ANONYMOUS)
    rows, next_cursor = await paginate_rows(session, stmt, table=users, limit=limit, cursor=cursor)
    return Page(items=[_from_row(row) for row in rows], next_cursor=next_cursor)


# --- anonymous visitors ------------------------------------------------------------------------


async def create_anonymous(session: AsyncSession, *, token_hash: str) -> UserRecord:
    """Insert a visitor. The id is the database's own UUIDv7, like every other row."""
    stmt = (
        users.insert()
        .values(
            email=email_for(token_hash),
            role="anonymous",
            anonymous_token_hash=token_hash,
            last_seen_at=func.now(),
        )
        .returning(*users.c)
    )
    return _from_row((await session.execute(stmt)).mappings().one())


async def get_by_anonymous_token_hash(session: AsyncSession, token_hash: str) -> UserRecord | None:
    stmt = select(users).where(users.c.anonymous_token_hash == token_hash)
    row = (await session.execute(stmt)).mappings().one_or_none()
    return _from_row(row) if row is not None else None


async def touch_last_seen(session: AsyncSession, user_id: UUID) -> None:
    await session.execute(
        users.update().where(users.c.id == user_id).values(last_seen_at=func.now())
    )


async def list_idle_anonymous_ids(
    session: AsyncSession, *, idle_before: datetime, limit: int
) -> list[UUID]:
    """Visitors not seen since ``idle_before`` (never-seen ones count from their creation)."""
    seen = func.coalesce(users.c.last_seen_at, users.c.created_at)
    stmt = (
        select(users.c.id)
        .where(users.c.role == "anonymous", seen < idle_before)
        .order_by(seen)
        .limit(limit)
    )
    return [row[0] for row in (await session.execute(stmt)).all()]


async def delete_anonymous(session: AsyncSession, user_id: UUID) -> bool:
    """Remove one visitor. Guarded in SQL: it can never delete a Clerk user."""
    result = await session.execute(
        users.delete().where(users.c.id == user_id, users.c.role == "anonymous")
    )
    return bool(result.rowcount)  # type: ignore[attr-defined]


async def count_anonymous(session: AsyncSession) -> int:
    stmt = select(func.count()).select_from(users).where(users.c.role == "anonymous")
    return int((await session.execute(stmt)).scalar_one())
