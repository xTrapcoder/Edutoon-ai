"""Authentication-infrastructure routes only.

Deliberately not a resource router: no project/upload/job/pipeline data is
touched here. ``/me`` exercises ``get_current_user`` over a real HTTP request
(token verification, 401s, the 403s for an uninvited or suspended account) and
tells the front end who the signed-in person is and which role the database
gives them - the only place a client learns its role, and never a place it can
set one.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from edutoon.api.dependencies import IdempotencyKey, RedisDep
from edutoon.api.policies import public_route, require_authenticated
from edutoon.api.schemas.admin_users import MeResponse
from edutoon.api.schemas.auth import AnonymousSessionResponse
from edutoon.db.session import get_session
from edutoon.services import anonymous_sessions as anonymous_sessions_service
from edutoon.services.users import UserRecord

# Any active user, whatever the role: this is how a client finds out which one it is.
router = APIRouter(prefix="/auth", tags=["auth"], dependencies=[Depends(require_authenticated)])


@router.get("/me")
async def get_me(user: Annotated[UserRecord, Depends(require_authenticated)]) -> MeResponse:
    return MeResponse.from_record(user)


# The one door that needs no credential: it hands out a visitor's session. It exists only while
# ``AUTH_MODE=anonymous`` (404 otherwise) and is rate limited per address and per day
# in the service.
session_router = APIRouter(prefix="/auth", tags=["auth"], dependencies=[Depends(public_route)])


@session_router.post("/anonymous", status_code=status.HTTP_201_CREATED)
async def start_anonymous_session(
    request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
    redis: RedisDep,
    idempotency_key: IdempotencyKey,
) -> AnonymousSessionResponse:
    started = await anonymous_sessions_service.start_session(
        session, redis, client_ip=request.client.host if request.client else "unknown"
    )
    # Committed before the token is returned: the session dependency would otherwise commit only
    # after the response has been sent, and a visitor could hold a token that was never stored.
    await session.commit()
    return AnonymousSessionResponse(token=started.token, user=MeResponse.from_record(started.user))
