"""How alike two statements are, by their embeddings - the service side of ``domain.repetition``.

Only texts whose words already leave a repeat possible are embedded
(``domain.repetition.may_tell``), so most scripts need one or two small requests and a lesson
with nothing alike needs none. The check improves a script and is never a condition of writing
one: if the embeddings cannot be had, the failure is logged, the script is written with the
word-overlap rules alone, and the job's result says the check was not available.
"""

from __future__ import annotations

import math
from collections.abc import Iterable

import structlog

from edutoon.domain.repetition import may_tell
from edutoon.providers.embeddings import Embeddings

log = structlog.get_logger()


def _cosine(a: list[float], b: list[float]) -> float | None:
    norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return sum(x * y for x, y in zip(a, b, strict=True)) / norm if norm else None


class TextSimilarity:
    """The similarities a script generation asks for, with every embedding made once."""

    def __init__(self, embeddings: Embeddings | None) -> None:
        self._embeddings = embeddings
        self._vectors: dict[str, list[float]] = {}
        self.failed = False

    @property
    def available(self) -> bool:
        return self._embeddings is not None and not self.failed

    async def prime(self, pairs: Iterable[tuple[str, str]]) -> None:
        """Embed the texts of every pair of ``pairs`` that may be a repeat."""
        if not self.available:
            return
        wanted: dict[str, None] = {}
        for a, b in pairs:
            if may_tell(a, b) or may_tell(b, a):
                for text in (a, b):
                    if text not in self._vectors:
                        wanted.setdefault(text, None)
        if not wanted:
            return
        assert self._embeddings is not None
        texts = list(wanted)
        try:
            vectors = await self._embeddings.embed(texts)
        except Exception as exc:  # noqa: BLE001 - the check is optional, the script is not
            self.failed = True
            log.warning("scripts.similarity_unavailable", error_type=type(exc).__name__)
            return
        self._vectors.update(zip(texts, vectors, strict=True))

    def score(self, a: str, b: str) -> float | None:
        first, second = self._vectors.get(a), self._vectors.get(b)
        return None if first is None or second is None else _cosine(first, second)
