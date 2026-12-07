"""Anonymous visitors while sign-in is switched off (``AUTH_MODE=anonymous``).

* :func:`start_session` - creates a visitor and returns their session token, once. Rate limited per
  client address and for the whole site (the counters live in Redis and expire on their own).
* :func:`resolve_visitor` - the visitor a presented token belongs to, or a 401. Refuses every token
  when the API is in ``clerk`` mode, so switching back to sign-in ends all anonymous sessions at
  once without deleting anyone's data.
* :func:`ensure_visitor_may_create_project` - the per-visitor project cap.
* :func:`purge_idle_visitors` - removes visitors not seen for ``ANON_IDLE_RETENTION_DAYS``, with
  their projects and stored files, through the same deletion path as an owner deleting a project.

A visitor is isolated from every other by the same rule as everyone else: a project belongs to its
``owner_id`` and anyone else gets a 404 (architecture rule 9).
"""

from __future__ import annotations

import secrets
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from edutoon.core.config import get_settings
from edutoon.core.context import get_request_id
from edutoon.core.errors import NotFoundError, TooManyRequestsError, UnauthorizedError
from edutoon.domain import anonymous_session as anonymous_domain
from edutoon.domain.roles import ROLE_ANONYMOUS, normalise_email
from edutoon.providers.cache import Redis
from edutoon.providers.storage import Storage
from edutoon.repositories import projects as projects_repo
from edutoon.repositories import users as users_repo
from edutoon.repositories.users import UserRecord
from edutoon.services import projects as projects_service
from edutoon.services.audit_logs import record_audit_log

IP_WINDOW_SECONDS = 3600
DAY_SECONDS = 86400
_PER_VISITOR_PROJECTS_MESSAGE = (
    "You have reached the limit of {limit} projects. Delete one you no longer need to make another."
)


def new_token() -> str:
    """A fresh session token: 256 bits of randomness behind the ``anon.`` prefix."""
    return anonymous_domain.TOKEN_PREFIX + secrets.token_urlsafe(32)


def anonymous_mode() -> bool:
    return get_settings().AUTH_MODE == anonymous_domain.AUTH_MODE_ANONYMOUS


@dataclass(frozen=True, slots=True)
class StartedSession:
    user: UserRecord
    token: str


async def _count(redis: Redis, key: str, ttl_seconds: int) -> int:
    value = int(await redis.incr(key))
    if value == 1:
        await redis.expire(key, ttl_seconds)
    return value


async def start_session(
    session: AsyncSession, redis: Redis, *, client_ip: str, now: datetime | None = None
) -> StartedSession:
    """Create a visitor. Raises 404 when the API is not in anonymous mode, 429 over a limit."""
    if not anonymous_mode():
        raise NotFoundError("Not found.")
    settings = get_settings()
    when = now or datetime.now(UTC)

    if settings.ANON_SESSIONS_PER_DAY == 0:
        raise TooManyRequestsError("New sessions are switched off for now. Please try again later.")
    daily = await _count(redis, f"anon:day:{when:%Y%m%d}", DAY_SECONDS)
    if daily > settings.ANON_SESSIONS_PER_DAY:
        raise TooManyRequestsError("Too many new visitors today. Please try again tomorrow.")
    hourly = await _count(redis, f"anon:ip:{client_ip}:{when:%Y%m%d%H}", IP_WINDOW_SECONDS)
    if hourly > settings.ANON_SESSIONS_PER_IP_PER_HOUR:
        raise TooManyRequestsError("Too many new sessions from this address. Try again later.")

    token = new_token()
    user = await users_repo.create_anonymous(session, token_hash=anonymous_domain.hash_token(token))
    await record_audit_log(
        session,
        action="user.anonymous_started",
        entity_type="user",
        actor_id=user.id,
        entity_id=user.id,
        request_id=get_request_id(),
        context={"role": ROLE_ANONYMOUS},
    )
    return StartedSession(user=user, token=token)


async def resolve_visitor(
    session: AsyncSession, token: str, *, now: datetime | None = None
) -> UserRecord:
    """The visitor this token belongs to. Anything else is the same 401 a bad Clerk token gets."""
    invalid = UnauthorizedError("Invalid or expired authentication token.")
    if not anonymous_mode():
        raise invalid
    user = await users_repo.get_by_anonymous_token_hash(session, anonymous_domain.hash_token(token))
    if user is None:
        raise invalid
    when = now or datetime.now(UTC)
    since = None if user.last_seen_at is None else (when - user.last_seen_at).total_seconds()
    if anonymous_domain.needs_last_seen_refresh(since):
        await users_repo.touch_last_seen(session, user.id)
    return user


async def adopt_local_workspace_owner(session: AsyncSession, visitor: UserRecord) -> UserRecord:
    """The visitor, working as the local workspace owner (``LOCAL_WORKSPACE_OWNER_EMAIL``).

    The caller has already established that the workspace applies to this request. The result is
    the existing account - same id, so its projects, files and audit history are its own - but with
    the ``anonymous`` role, so nothing about it grants administration or the training screens. A
    missing, suspended, anonymous or never-signed-in account changes nothing: a wrong setting can
    only ever leave the visitor as they were.
    """
    email = normalise_email(get_settings().LOCAL_WORKSPACE_OWNER_EMAIL)
    owner = await users_repo.get_by_email(session, email)
    if (
        owner is None
        or owner.status != "active"
        or owner.role == ROLE_ANONYMOUS
        or owner.clerk_user_id is None
    ):
        return visitor
    return replace(owner, role=ROLE_ANONYMOUS)


async def ensure_visitor_may_create_project(session: AsyncSession, user: UserRecord) -> None:
    """Refuse (429) a visitor already holding ``ANON_MAX_PROJECTS``. Everyone else is unlimited.

    A throwaway visitor has no Clerk identity; a person working as their own existing account (the
    local workspace) is not throwaway and is not capped."""
    if user.role != ROLE_ANONYMOUS or user.clerk_user_id is not None:
        return
    limit = get_settings().ANON_MAX_PROJECTS
    if await projects_repo.count_by_owner(session, user.id) >= limit:
        raise TooManyRequestsError(_PER_VISITOR_PROJECTS_MESSAGE.format(limit=limit))


@dataclass(frozen=True, slots=True)
class PurgeReport:
    visitors_removed: int
    projects_removed: int


async def purge_idle_visitors(
    session: AsyncSession,
    storage: Storage,
    *,
    days: int | None = None,
    batch: int = 100,
    now: datetime | None = None,
) -> PurgeReport:
    """Remove visitors idle for ``days`` (default ``ANON_IDLE_RETENTION_DAYS``), at most ``batch``.

    Each visitor's projects go through :func:`edutoon.services.projects.delete_project` and their
    files are removed after that commit, exactly as when an owner deletes a project; then the
    visitor row is deleted (guarded in SQL to ``anonymous`` rows only). One commit per visitor, so
    an interruption loses nothing already done.
    """
    when = now or datetime.now(UTC)
    retention = days if days is not None else get_settings().ANON_IDLE_RETENTION_DAYS
    idle_before = when - timedelta(days=retention)
    removed_users = 0
    removed_projects = 0
    for user_id in await users_repo.list_idle_anonymous_ids(
        session, idle_before=idle_before, limit=batch
    ):
        locations = []
        while page := await projects_repo.list_by_owner(session, user_id, limit=100):
            if not page.items:
                break
            for project in page.items:
                files = await projects_service.delete_project(
                    session, project_id=project.id, owner_id=user_id
                )
                locations.append((project.id, files))
                removed_projects += 1
        if not await users_repo.delete_anonymous(session, user_id):
            continue
        await record_audit_log(
            session,
            action="user.anonymous_purged",
            entity_type="user",
            entity_id=user_id,
            request_id=get_request_id(),
            context={"projects": len(locations)},
        )
        await session.commit()
        for project_id, files in locations:
            await projects_service.remove_stored_files(storage, project_id=project_id, files=files)
        removed_users += 1
    return PurgeReport(visitors_removed=removed_users, projects_removed=removed_projects)
