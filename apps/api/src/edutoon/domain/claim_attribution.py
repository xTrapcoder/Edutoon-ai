"""Does a claim take its predicate from a sentence about something else?

Pure domain logic (rule 1: no I/O, no imports of repositories / providers / services).

:mod:`edutoon.domain.claim_grounding` asks whether a claim's *words* are in the passages it cites.
That is a passage-level question, and a passage is often a whole page: a claim can have every one of
its words on the page and still say something the page does not say. The real case that prompted
this module (Mode C, a six-page mutual-funds guide), page 4:

    "The expense ratio is the annual fee a fund charges to cover its running costs, shown as a
    percentage of the fund's assets. A higher expense ratio reduces the return an investor
    receives. Some funds charge an exit load, a fee taken when units are sold within a set period
    after they were bought."

The extractor wrote, and the local judge approved, "The exit load is a percentage of the fund's
assets ..." and "Exit loads reduce the return an investor receives ...". Both were assembled from
the sentences about the **expense ratio** with the exit load swapped in as the subject. Every word
is on the page, so a word-coverage rule cannot see it.

What is checked here is the **subject-predicate binding**. The claim's subject (its leading noun
phrase) is located in the source; the sentence about it should hold what the claim says of it. When
it does not, and the missing words are found in a *different* sentence whose own subject the claim
never mentions, the claim has borrowed a predicate from something else: a **splice**.

This is deliberately a narrow test, because the plainer ones were measured and rejected on the
stored claims of real runs: "every claim word must be in the subject's sentence" flags a quarter of
all supported claims, most of them correct summaries of two or three consecutive sentences ("Blood
makes two circuits: pulmonary and systemic."), and asking the local 7B model to say whether the
neighbouring sentence is about the same subject answered "no" for nearly every claim, right or wrong
(see ``docs/blocker-b-investigation-2026-10-31.md``). What separates a splice from a summary is that
a summary names what its other sentences are about ("pulmonary") and a splice does not ("expense
ratio" is nowhere in "Exit loads reduce the return").

Like the other grounding rules it is a safety guard, not a judge of truth, and not a complete
defence: a splice that happens to use the donor sentence's subject word, or a claim that is wrong in
a way that borrows nothing, is not caught here.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

from edutoon.domain.claim_dedupe import content_words
from edutoon.domain.narration_support import split_sentences

BORROWED_WORDS_LIMIT: Final = 2
"""A claim is a splice candidate when its subject's own sentence lacks this many or more of its
predicate words while another sentence of the same passages has them."""

SPLICE_COVERAGE_FLOOR: Final = 0.75
"""... and the subject's sentence holds less than this share of the predicate. (The Mode C claim
"The exit load is a percentage of the fund's assets and is deducted when units are sold" scores
0.57: half its words - ``fund``, ``unit``, ``sold`` - are common to every sentence of that page.)"""

MAX_SUBJECT_WORDS: Final = 3
"""A subject is at most this many leading content words (``exit load``, ``expense ratio``)."""

MAX_HEADING_WORDS: Final = 8

_WORD_RE: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9'’-]*")
_BACK_REFERENCE_RE: Final = re.compile(
    r"^(?:it|they|this|these|those|such|each|its|their|both|he|she|them)\b", re.IGNORECASE
)
_SENTENCE_END_RE: Final = re.compile(r"[.!?:;]\s*$")
_PREFIX: Final = 5


@dataclass(frozen=True, slots=True)
class Attribution:
    """What the check found for one claim.

    ``subject`` is the claim's subject as the source has it; ``coverage`` the best share of the
    claim's remaining words that one sentence about that subject holds (``sentence``);
    ``missing`` the words it lacks and ``borrowed`` those of them that another sentence has.
    ``donor`` is that other sentence and ``donor_subject`` what it is about; ``spliced`` is the
    verdict: the predicate was taken from a sentence about something the claim does not name.
    """

    subject: tuple[str, ...]
    coverage: float
    sentence: str
    missing: tuple[str, ...]
    borrowed: tuple[str, ...]
    donor: str
    donor_subject: tuple[str, ...]
    spliced: bool


def _stem(word: str) -> str:
    word = word.lower().strip("'’-")
    for possessive in ("'s", "’s"):
        if word.endswith(possessive):
            word = word[: -len(possessive)]
    word = word.rstrip("'’")
    if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
        word = word[:-1]
    return word


def _same(a: str, b: str) -> bool:
    """The same word, or the same stem (``invest`` / ``investing``): five shared leading letters, as
    the citation-coverage rule uses."""
    return a == b or (len(a) >= _PREFIX and len(b) >= _PREFIX and a[:_PREFIX] == b[:_PREFIX])


def _stems(text: str) -> list[str]:
    return [_stem(match.group()) for match in _WORD_RE.finditer(text)]


def _is_content(raw: str) -> bool:
    return bool(content_words(raw))


def _contains_run(stems: Sequence[str], run: Sequence[str]) -> bool:
    size = len(run)
    return any(
        all(_same(stems[start + offset], run[offset]) for offset in range(size))
        for start in range(len(stems) - size + 1)
    )


def _without_heading(text: str) -> str:
    """``text`` without a leading heading line: a first line of a few words with no sentence
    punctuation, followed by more text ("3 Costs of investing" above a paragraph)."""
    first, _, rest = text.strip().partition("\n")
    if (
        rest.strip()
        and len(first.split()) <= MAX_HEADING_WORDS
        and not _SENTENCE_END_RE.search(first)
    ):
        return rest
    return text


def source_units(passage_texts: Sequence[str]) -> list[str]:
    """The passages cut into sentences, each sentence that opens with a back-reference joined to the
    one before it (within its own passage): "It is calculated by ..." belongs to the sentence that
    says what "it" is, and "Next, the lender reviews ..." to the step before it."""
    units: list[str] = []
    for text in passage_texts:
        passage_units: list[str] = []
        for sentence in split_sentences(_without_heading(text)):
            if passage_units and _BACK_REFERENCE_RE.match(sentence):
                passage_units[-1] = f"{passage_units[-1]} {sentence}"
            else:
                passage_units.append(sentence)
        units.extend(passage_units)
    return units


def _leading_content(text: str) -> list[str]:
    """The stems of the first content words of ``text`` up to the first small word."""
    leading: list[str] = []
    for match in _WORD_RE.finditer(text):
        raw = match.group()
        if not _is_content(raw):
            if leading:
                break
            continue
        leading.append(_stem(raw))
        if len(leading) == MAX_SUBJECT_WORDS:
            break
    return leading


def claim_subject(claim_text: str, units: Sequence[str]) -> tuple[str, ...]:
    """The claim's subject as the source has it: its leading content words, shortened until that
    run appears in a source unit. Empty when the claim does not open with words the source has."""
    leading = _leading_content(claim_text)
    unit_stems = [_stems(unit) for unit in units]
    for length in range(len(leading), 0, -1):
        run = leading[:length]
        if any(_contains_run(stems, run) for stems in unit_stems):
            return tuple(run)
    return ()


def attribute(claim_text: str, passage_texts: Sequence[str]) -> Attribution | None:
    """How the source holds ``claim_text`` against its own subject, or ``None`` when that cannot be
    judged: no passages, or a claim whose opening words the passages do not contain (the word-level
    rules in :mod:`edutoon.domain.claim_grounding` handle that case)."""
    units = source_units(passage_texts)
    subject = claim_subject(claim_text, units)
    if not subject:
        return None
    claim_stems = [_stem(raw) for raw in _WORD_RE.findall(claim_text) if _is_content(raw)]
    predicate = list(
        dict.fromkeys(
            stem for stem in claim_stems if not any(_same(stem, word) for word in subject)
        )
    )
    unit_stems = [_stems(unit) for unit in units]
    best_index: int | None = None
    best_coverage = -1.0
    best_missing: tuple[str, ...] = ()
    for index, stems in enumerate(unit_stems):
        if not _contains_run(stems, subject):
            continue
        missing = tuple(word for word in predicate if not any(_same(word, s) for s in stems))
        coverage = 1.0 if not predicate else 1 - len(missing) / len(predicate)
        if coverage > best_coverage:
            best_index, best_coverage, best_missing = index, coverage, missing
    if best_index is None:
        return None

    donor_index: int | None = None
    donor_found: tuple[str, ...] = ()
    for index, stems in enumerate(unit_stems):
        if index == best_index:
            continue
        found = tuple(word for word in best_missing if any(_same(word, s) for s in stems))
        if len(found) > len(donor_found):
            donor_index, donor_found = index, found
    donor_subject: tuple[str, ...] = ()
    donor = ""
    if donor_index is not None:
        donor = units[donor_index]
        donor_subject = tuple(_leading_content(donor))
    # What the donor is about, apart from the words it shares with the subject's own sentence
    # (a verb like "invest" is in both). A claim that names any of it is a summary of both
    # sentences; one that names none has taken the predicate without saying whose it was.
    own_stems = unit_stems[best_index]
    distinctive = [
        word for word in donor_subject if not any(_same(word, stem) for stem in own_stems)
    ]
    names_the_donor = any(_same(word, stem) for word in distinctive for stem in claim_stems)
    spliced = (
        len(donor_found) >= BORROWED_WORDS_LIMIT
        and best_coverage < SPLICE_COVERAGE_FLOOR
        and bool(distinctive)
        and not names_the_donor
    )
    return Attribution(
        subject=subject,
        coverage=best_coverage,
        sentence=units[best_index],
        missing=best_missing,
        borrowed=donor_found,
        donor=donor,
        donor_subject=donor_subject,
        spliced=spliced,
    )


def spliced_claim(claim_text: str, passage_texts: Sequence[str]) -> Attribution | None:
    """The :class:`Attribution` when ``claim_text`` takes its predicate from a sentence about
    something it does not name, else ``None``."""
    found = attribute(claim_text, passage_texts)
    return found if found is not None and found.spliced else None


def splice_rationale(original: str | None, found: Attribution) -> str:
    """The stored rationale for a verdict lowered because the claim joins its subject to a predicate
    the source says about something else."""
    subject = " ".join(found.subject)
    donor = " ".join(found.donor_subject)
    words = ", ".join(f"'{word}'" for word in found.borrowed[:6])
    note = (
        f"The source does not say this about '{subject}': {words} come from a sentence about "
        f"'{donor}', which the claim does not mention, so it is only partly supported."
    )
    return f"{original.strip()} {note}" if original and original.strip() else note
