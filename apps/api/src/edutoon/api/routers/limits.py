"""``GET /v1/limits`` - the limits the web app should offer, from the server that enforces them.

Read-only, so it needs no ``Idempotency-Key``; any active user (administrator, employee or
anonymous visitor) may read it, an unauthenticated caller may not. It carries no secret: the two
numbers are the ones the length control already shows.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends

from edutoon.api.policies import require_authenticated
from edutoon.api.schemas.limits import LimitsResponse
from edutoon.services import limits as limits_service

router = APIRouter(prefix="/limits", tags=["limits"], dependencies=[Depends(require_authenticated)])


@router.get("")
async def get_limits() -> LimitsResponse:
    return LimitsResponse(
        min_target_duration_ms=limits_service.min_target_duration_ms(),
        max_target_duration_ms=limits_service.max_target_duration_ms(),
    )
