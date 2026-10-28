"""Keeping a script inside the longest video that can be made - pure domain logic (rule 1).

The writer is asked for a length, but a language model does not count words: measured on
2026-10-28, scripts came out 27-44% over a 2-minute target even after the correction pass. At a
short target that is a longer video; at a 10-minute target it is a script the renderer must refuse
(``MAX_RENDER_DURATION_MS``) - after its narration and storyboard were already made. So a script
whose estimate is over the ceiling (less a headroom for the narration's pauses and rounding) is
shortened here, deterministically, before anything is spent on it:

- only whole passages are removed - a sentence is never cut in half and nothing is rewritten;
- the passage removed is always the latest removable one of the section that is longest at that
  moment, so the cut is shared out and every section keeps its beginning (its introduction and first
  explanation);
- a passage is never removed if it is the last one in the script that explains (cites a claim of)
  its topic, or the last passage of the script (the closing) - every topic keeps at least one
  explanation, so no topic disappears to make room;
- if nothing more can be removed under those rules, the script is returned as it is and the caller
  says so (the renderer's own ceiling still refuses a video that would be too long).

Every removal is returned, so the job's result can say exactly what was left out and why.
"""

from __future__ import annotations

from collections.abc import Hashable, Mapping, Sequence
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class PassageCost:
    """One passage as the trimming sees it: its section, its estimated time, the topics it
    explains (topics owning a claim it cites) and whether it may ever be removed."""

    section: Hashable
    duration_ms: int
    explains: frozenset[Hashable]
    removable: bool = True


@dataclass(frozen=True, slots=True)
class CeilingTrim:
    kept: tuple[int, ...]  # indexes into the input, in order
    removed: tuple[int, ...]
    total_ms: int
    within_ceiling: bool


def trim_to_ceiling(passages: Sequence[PassageCost], ceiling_ms: int) -> CeilingTrim:
    """The passages to keep so that their total is at most ``ceiling_ms`` (see the module
    docstring for which passages may go). Deterministic."""
    alive = [True] * len(passages)
    total = sum(p.duration_ms for p in passages)
    removed: list[int] = []
    explained_by: dict[Hashable, int] = {}
    for p in passages:
        for topic in p.explains:
            explained_by[topic] = explained_by.get(topic, 0) + 1
    last = len(passages) - 1

    def section_time() -> Mapping[Hashable, int]:
        times: dict[Hashable, int] = {}
        for i, p in enumerate(passages):
            if alive[i]:
                times[p.section] = times.get(p.section, 0) + p.duration_ms
        return times

    while total > ceiling_ms:
        candidates: list[tuple[int, int, int]] = []  # (-section time, -position, index)
        times = section_time()
        for i, p in enumerate(passages):
            if not alive[i] or not p.removable or i == last:
                continue
            if any(explained_by.get(topic, 0) <= 1 for topic in p.explains):
                continue
            # The longest section first, and within it the latest passage that may go.
            candidates.append((-times[p.section], -i, i))
        if not candidates:
            break
        _, _, victim = min(candidates)
        alive[victim] = False
        removed.append(victim)
        total -= passages[victim].duration_ms
        for topic in passages[victim].explains:
            explained_by[topic] -= 1
    return CeilingTrim(
        kept=tuple(i for i in range(len(passages)) if alive[i]),
        removed=tuple(removed),
        total_ms=total,
        within_ceiling=total <= ceiling_ms,
    )
