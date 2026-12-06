"""Response of ``POST /v1/auth/anonymous``."""

from __future__ import annotations

from pydantic import BaseModel

from edutoon.api.schemas.admin_users import MeResponse


class AnonymousSessionResponse(BaseModel):
    """The visitor and their session token. The token is shown **once**: only its hash is stored, so
    a lost token cannot be recovered - the visitor simply starts a new session."""

    token: str
    user: MeResponse
