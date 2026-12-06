"""A statement that has already been made - pure domain logic (rule 1: no I/O, no imports of
repositories / providers / services).

Word overlap alone (``domain.claim_dedupe.same_fact``) catches a claim reworded by a synonym or
two. A real lesson (pasted notes on renewable energy, 2026-12-05) had two overlapping topics and
told one explanation twice. **Losing a distinct fact is worse than hearing one twice**, so a claim
or sentence is dropped here only when another **tells everything it does**: every one of its content
words and figures is in the other (hedges aside), neither negates what the other states, they share
at least :data:`MIN_SHARED_WORDS` words, and either their wording is nearly identical or their
embeddings are close (:data:`MIN_SIMILARITY`, set with the local model ``bge-m3``).

This is deliberately narrow. A first version also merged paraphrases that each had words of their
own, on shared words plus embeddings; read against about 2,000 stored claims of real lessons it
joined distinct facts ("convergent" and "transform boundary", two kinds of bridge, a general
statement and a detail the kept wording did not have). A paraphrase in different words is therefore
**not** caught, and may be narrated twice.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from typing import Final

from edutoon.domain.claim_dedupe import content_words, figures, fit_stem, is_negated
from edutoon.domain.script import ScriptSegmentDraft

Similarity = Callable[[str, str], float | None]
"""The cosine similarity of two texts' embeddings, or ``None`` when it is not known."""

MIN_SHARED_WORDS: Final = 4

MIN_SIMILARITY: Final = 0.84
"""The embedding similarity two statements need when their wording is not nearly identical: the
same words can be arranged to say something else."""

NEAR_VERBATIM_OVERLAP: Final = 0.85
"""Word overlap (Jaccard) at which no embedding is asked for."""

# Words that soften or time a statement without changing which statement it is.
_HEDGES: Final = frozenset(
    [
        "usually",
        "typically",
        "often",
        "generally",
        "commonly",
        "mostly",
        "normally",
        "still",
        "even",
        "also",
        "just",
        "then",
        "when",
        "while",
        "whereas",
        "during",
        "use",
        "used",
        "using",
    ]
)

# A sentence that says it is looking back: repetition on purpose.
_DELIBERATE: Final = re.compile(
    r"^(?:remember|recall|as we (?:saw|said|learned|learnt|discussed|covered|mentioned)|"
    r"as (?:mentioned|explained) (?:earlier|above|before)|to recap|to sum up|in summary|"
    r"in conclusion|in short)\b",
    re.IGNORECASE,
)


def comparable_words(text: str) -> frozenset[str]:
    """The words two statements are compared by: content words, hyphenated compounds split
    ("silicon-based" holds "silicon"), hedges dropped and derived forms folded."""
    return frozenset(
        fit_stem(word) for word in content_words(text.replace("-", " ")) if word not in _HEDGES
    )


def may_tell(earlier: str, new: str) -> bool:
    """Whether the words alone leave it possible that ``new`` says nothing ``earlier`` does not, so
    that their embeddings are worth asking for."""
    if is_negated(earlier) != is_negated(new) or not figures(new) <= figures(earlier):
        return False
    words = comparable_words(new)
    return len(words) >= MIN_SHARED_WORDS and words <= comparable_words(earlier)


def tells(earlier: str, new: str, similarity: float | None = None) -> bool:
    """Whether ``earlier`` tells everything ``new`` does, so that ``new`` can be left out without
    losing anything. Not symmetric."""
    if not may_tell(earlier, new):
        return False
    first, second = comparable_words(earlier), comparable_words(new)
    if len(second) / len(first) >= NEAR_VERBATIM_OVERLAP:
        return True
    return similarity is not None and similarity >= MIN_SIMILARITY


@dataclass(frozen=True, slots=True)
class RepeatedSentence:
    """A sentence that restates an earlier one: the passage it is in (by position), its text, the
    earlier text, and whether it was taken out."""

    position: int
    sentence: str
    earlier: str
    removed: bool


def drop_repeated_explanations(
    segments: Sequence[ScriptSegmentDraft],
    *,
    split: Callable[[str], list[str]],
    exempt: Callable[[str], bool],
    similarity: Similarity,
    words_per_minute: int,
    stands: Callable[[ScriptSegmentDraft], bool] = lambda _segment: True,
) -> tuple[list[ScriptSegmentDraft], list[RepeatedSentence]]:
    """``segments`` without the sentences that say nothing an earlier one has not (:func:`tells`).

    The first telling is kept. A sentence that only moves the lesson along (``exempt``) or says it
    is looking back is deliberate repetition and stays. A topic's last passage is never emptied:
    the repeat is then kept and reported (``removed=False``), because losing the topic would be a
    worse lesson than hearing one fact again. The same is done when ``stands`` refuses what would be
    left of a passage - a remainder its citations can no longer carry would fail the whole script.
    Only text is ever removed; a passage keeps its citations."""
    passages_of: dict[object, int] = {}
    for segment in segments:
        passages_of[segment.topic_id] = passages_of.get(segment.topic_id, 0) + 1

    told: list[str] = []
    kept: list[ScriptSegmentDraft] = []
    found: list[RepeatedSentence] = []
    for position, segment in enumerate(segments):
        sentences = split(segment.narration_text)
        remaining: list[str] = []
        repeats: list[tuple[str, str]] = []
        for sentence in sentences:
            earlier = None
            if not exempt(sentence) and _DELIBERATE.match(sentence.strip()) is None:
                earlier = next(
                    (
                        other
                        for other in [*told, *remaining]
                        if tells(other, sentence, similarity(other, sentence))
                    ),
                    None,
                )
            if earlier is None:
                remaining.append(sentence)
            else:
                repeats.append((sentence, earlier))
        if not repeats:
            told.extend(remaining)
            kept.append(segment)
            continue
        text = " ".join(remaining)
        shortened = replace(
            segment,
            narration_text=text,
            estimated_duration_ms=round(len(text.split()) / words_per_minute * 60_000),
        )
        if (not remaining and passages_of[segment.topic_id] <= 1) or (
            remaining and not stands(shortened)
        ):
            found.extend(RepeatedSentence(position, s, e, removed=False) for s, e in repeats)
            told.extend(sentences)
            kept.append(segment)
            continue
        found.extend(RepeatedSentence(position, s, e, removed=True) for s, e in repeats)
        if not remaining:
            passages_of[segment.topic_id] -= 1
            continue
        told.extend(remaining)
        kept.append(shortened)
    return kept, found
