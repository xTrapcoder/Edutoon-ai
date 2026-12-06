"""The limits a client may be told about - one place, so what is enforced and shown cannot drift.

``max_target_duration_ms`` is the longest *target* a project may ask for: the longest video one
render can make (``MAX_RENDER_DURATION_MS``, 10:00 today), and never more than the schema and the
database hold (``MAX_TARGET_DURATION_MS``, 60 minutes). ``services.projects`` refuses a longer
target with it, and ``GET /v1/limits`` reports the same number to the web app, which builds its
length control and its messages from the answer instead of keeping a copy of the number.
"""

from __future__ import annotations

from edutoon.core.config import get_settings
from edutoon.domain.generation_settings import MAX_TARGET_DURATION_MS, MIN_TARGET_DURATION_MS


def min_target_duration_ms() -> int:
    return MIN_TARGET_DURATION_MS


def max_target_duration_ms() -> int:
    """Read from the settings on every call, so a changed setting is a changed limit."""
    return min(get_settings().MAX_RENDER_DURATION_MS, MAX_TARGET_DURATION_MS)
