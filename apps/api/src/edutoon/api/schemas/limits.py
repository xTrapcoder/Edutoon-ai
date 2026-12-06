"""Response of ``GET /v1/limits``: the limits the web app builds its forms from.

Only numbers a person is told anyway (how short and how long a video may be). No setting, key,
address or other part of the server's configuration is exposed here, and nothing is added without
a decision to show it.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class LimitsResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    min_target_duration_ms: int
    """The shortest target duration a project can have."""
    max_target_duration_ms: int
    """The longest target duration a project can have (the longest video that can be made)."""
