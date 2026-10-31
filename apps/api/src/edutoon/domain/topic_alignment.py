"""Does a section teach the topic its heading names? - pure domain logic (rule 1: no I/O).

A heading is not proof of content. Two real failures this module exists to catch:

- **An off-topic section.** "Taxation in PMS" (a 184-page NISM workbook) was given, by an older
  claim placement, two facts about investors' goals; its only passage said "Different investors
  have varying goals, such as capital preservation or seeking current income", under the Taxation
  heading, while the topic's five verified tax facts went unsaid. :func:`off_topic_segments` finds
  a passage whose cited claims all belong to *other* topics.
- **A named concept its claim does not state.** "Next, we have integration testing. This checks
  how different modules work together." cited "System testing is a level of testing where the
  integrated system is tested as a whole." The words overlap ("testing", "integrated"), so a
  word-overlap check and a lenient judge both let it through. :func:`unnamed_concepts` finds a
  compound term ("integration testing") whose head the cited claims use only with a different
  modifier ("system testing") and whose modifier they never use at all.

A claim *belongs* to a topic (:func:`claim_belongs_to`) when it was extracted for that topic, when
the topic's title names it - a title word, not one of the lesson's subject words, folded with
``domain.claim_dedupe.fit_stem`` so "taxation" names "taxed" - or when the topic's title and summary
share at least two words with it. Both checks are deliberately simple and explainable, and both
only ever *flag*: what to do about a flag is the caller's decision.
"""

from __future__ import annotations

import re
from collections.abc import Hashable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Final

from edutoon.domain.claim_dedupe import (
    MIN_FACTS_FOR_SUBJECT_WORDS,
    MIN_SHARED_MOVE_TERMS,
    SUBJECT_WORD_SHARE,
    SUMMARY_FILLER_STEMS,
    fit_stem,
    fit_stems,
    shared_title_words,
)

_FILLER_TITLE_WORDS: Final = frozenset(
    fit_stem(word)
    for word in (
        "introduction",
        "intro",
        "overview",
        "basic",
        "basics",
        "summary",
        "conclusion",
        "understanding",
        "aspect",
        "part",
        "chapter",
        "unit",
        "section",
        "module",
        "topic",
    )
)
"""Title words that name a kind of section, not its subject."""


@dataclass(frozen=True, slots=True)
class TopicNames:
    """The words each topic of a lesson is named by: its title's stems, without filler words and
    without the lesson's own subject words (in at least half the lesson's claims, or in the titles
    and keywords of a quarter of its topics). A topic whose title is nothing but subject words is
    named by them (it is about exactly that)."""

    terms: Mapping[Hashable, frozenset[str]]
    summary_terms: Mapping[Hashable, frozenset[str]] = field(default_factory=dict)
    """Each topic's summary words, without subject and filler words - for :meth:`describes`."""
    generic: frozenset[Hashable] = frozenset()
    """Topics whose title is nothing but the lesson's subject words ("Introduction to mutual funds"
    in a lesson on mutual funds): their title is in every claim, so naming cannot tell what is
    about them."""

    def names(self, topic_id: Hashable, text: str) -> bool:
        """Whether ``text`` uses a word that names ``topic_id``."""
        terms = self.terms.get(topic_id, frozenset())
        return bool(terms & fit_stems(text))

    def names_all(self, topic_id: Hashable, text: str) -> bool:
        """Whether ``text`` uses *every* word that names ``topic_id`` ("credit" and "score", not
        just "credit"): a statement about loan applications that mentions a credit report does not
        name the topic "Credit Score"."""
        terms = self.terms.get(topic_id, frozenset())
        return bool(terms) and terms <= fit_stems(text)

    def names_distinctly(self, topic_id: Hashable, text: str, among: Sequence[Hashable]) -> bool:
        """Whether ``text`` uses a word that names ``topic_id`` and no other topic of ``among``: a
        word two titles share ("invest" in "Costs of investing" and "Investment methods") does not
        say which of them the text is about."""
        terms = self.terms.get(topic_id, frozenset())
        for stem in terms & fit_stems(text):
            if sum(1 for other in among if stem in self.terms.get(other, frozenset())) == 1:
                return True
        return False

    def describes(self, topic_id: Hashable, text: str) -> bool:
        """Whether ``topic_id``'s title and summary share at least
        ``domain.claim_dedupe.MIN_SHARED_MOVE_TERMS`` words with ``text`` - the same evidence that
        lets a fact be placed under a topic that did not extract it."""
        words = self.terms.get(topic_id, frozenset()) | self.summary_terms.get(
            topic_id, frozenset()
        )
        return len(words & fit_stems(text)) >= MIN_SHARED_MOVE_TERMS


def topic_names(
    titles: Mapping[Any, str],
    claim_texts: Sequence[str],
    keywords: Mapping[Any, Sequence[str]] | None = None,
    summaries: Mapping[Any, str] | None = None,
    lesson_title: str = "",
) -> TopicNames:
    """The :class:`TopicNames` of a lesson with these topic ``titles`` (and, when known, their
    ``keywords`` and ``summaries``) and these claims. The words of ``lesson_title`` (the project's
    title) are the lesson's subject, as in ``domain.claim_dedupe``."""
    claim_stems = [fit_stems(text) for text in claim_texts]
    subject: set[str] = set()
    if len(claim_stems) >= MIN_FACTS_FOR_SUBJECT_WORDS:
        frequency: dict[str, int] = {}
        for stems in claim_stems:
            for stem in stems:
                frequency[stem] = frequency.get(stem, 0) + 1
        subject = {
            stem
            for stem, count in frequency.items()
            if count / len(claim_stems) >= SUBJECT_WORD_SHARE
        }
    named = {
        topic_id: set(fit_stems(" ".join([title, *(keywords or {}).get(topic_id, ())])))
        - _FILLER_TITLE_WORDS
        for topic_id, title in titles.items()
    }
    subject |= shared_title_words(list(named.values()))
    subject |= set(fit_stems(lesson_title)) - _FILLER_TITLE_WORDS
    terms: dict[Hashable, frozenset[str]] = {}
    summary_terms: dict[Hashable, frozenset[str]] = {}
    generic: set[Hashable] = set()
    for topic_id, title in titles.items():
        own = set(fit_stems(title)) - _FILLER_TITLE_WORDS
        if own and not own - subject:
            generic.add(topic_id)
        terms[topic_id] = frozenset(own - subject or own)
        summary = (summaries or {}).get(topic_id, "")
        summary_terms[topic_id] = frozenset(
            set(fit_stems(summary)) - subject - _FILLER_TITLE_WORDS - SUMMARY_FILLER_STEMS
        )
    return TopicNames(terms=terms, summary_terms=summary_terms, generic=frozenset(generic))


def claim_belongs_to(
    topic_id: Hashable,
    *,
    claim_text: str,
    extracted_for: Hashable | None,
    names: TopicNames,
) -> bool:
    """Whether a claim is about ``topic_id``: it was extracted for that topic, its title names it,
    or its title and summary describe it (:meth:`TopicNames.describes`)."""
    return (
        extracted_for == topic_id
        or names.names(topic_id, claim_text)
        or names.describes(topic_id, claim_text)
    )


def topics_a_claim_teaches(
    *,
    claim_text: str,
    extracted_for: Hashable | None,
    candidates: Sequence[Hashable],
    names: TopicNames,
) -> tuple[Hashable, ...]:
    """The topics among ``candidates`` that narrating ``claim_text`` actually teaches: those whose
    whole title it uses, or that it names in part and whose title and summary describe it. Where
    the statement is about none of them, the topic it was extracted for (nothing contradicts
    that), and otherwise no topic.

    This is what *coverage* is measured by. It is stricter than :func:`claim_belongs_to`, which also
    trusts the extraction: a statement extracted for "Credit Score" that is about loan types is not
    coverage of "Credit Score" (Blocker A, instance 1), and a statement that defines NAV is coverage
    of "Net Asset Value" even when it was extracted for, and narrated under, "What is a Mutual Fund"
    (instance 2)."""
    aligned = tuple(
        topic_id
        for topic_id in candidates
        if topic_id not in names.generic
        and (
            names.names_all(topic_id, claim_text)
            # The summary only ever *adds* to a title word: "equity" and "invest" in the summary of
            # an ELSS topic do not make every statement about equity funds a statement about ELSS.
            or (names.names(topic_id, claim_text) and names.describes(topic_id, claim_text))
        )
    )
    if aligned:
        return aligned
    if extracted_for is not None and extracted_for in candidates:
        # Nothing ties the statement to the topic it was extracted for (none of that title's words
        # is in it), but a word of another topic's title is - one no other title shares, or one
        # that topic's summary backs up - it is that topic's. A word several titles share is not
        # enough ("invest" in a lesson on investing, 2026-11-01, Mode C).
        if not names.names(extracted_for, claim_text):
            partly = tuple(
                topic_id
                for topic_id in candidates
                if topic_id != extracted_for
                and topic_id not in names.generic
                and (
                    names.names_distinctly(topic_id, claim_text, candidates)
                    or (names.names(topic_id, claim_text) and names.describes(topic_id, claim_text))
                )
            )
            if partly:
                return partly
        return (extracted_for,)
    return ()


@dataclass(frozen=True, slots=True)
class AlignmentSegment:
    """A passage as the alignment check sees it: where it is filed, which topics its section covers
    (only the filed topic, unless the section is shared by several), and the claims it cites."""

    index: int
    topic_id: Hashable | None
    claim_ids: tuple[Hashable, ...]
    section_topic_ids: tuple[Hashable, ...] = ()


@dataclass(frozen=True, slots=True)
class OffTopicSegment:
    """A passage filed under ``topic_id`` whose cited claims all belong to ``cited_topic_ids``
    instead - none of them to any topic of its own section."""

    index: int
    topic_id: Hashable
    cited_topic_ids: tuple[Hashable, ...]


def off_topic_segments(
    segments: Sequence[AlignmentSegment],
    *,
    claim_texts: Mapping[Any, str],
    extracted_for: Mapping[Any, Hashable | None],
    names: TopicNames,
    lesson_topic_ids: Sequence[Hashable],
) -> tuple[OffTopicSegment, ...]:
    """Every passage that cites at least one known claim and none that belongs to a topic of its
    own section. A passage citing nothing (an introduction, a hand-off) is never off-topic here -
    that it says something is the citation rule's job. Each flagged passage says which lesson
    topics its claims belong to instead (empty when they belong to none of them)."""
    flagged: list[OffTopicSegment] = []
    for segment in segments:
        if segment.topic_id is None:
            continue
        own = segment.section_topic_ids or (segment.topic_id,)
        known = [claim_id for claim_id in segment.claim_ids if claim_id in claim_texts]
        if not known:
            continue
        if any(
            claim_belongs_to(
                topic_id,
                claim_text=claim_texts[claim_id],
                extracted_for=extracted_for.get(claim_id),
                names=names,
            )
            for claim_id in known
            for topic_id in own
        ):
            continue
        elsewhere: list[Hashable] = []
        for claim_id in known:
            for topic_id in lesson_topic_ids:
                if topic_id in own or topic_id in elsewhere:
                    continue
                if claim_belongs_to(
                    topic_id,
                    claim_text=claim_texts[claim_id],
                    extracted_for=extracted_for.get(claim_id),
                    names=names,
                ):
                    elsewhere.append(topic_id)
        flagged.append(
            OffTopicSegment(
                index=segment.index, topic_id=segment.topic_id, cited_topic_ids=tuple(elsewhere)
            )
        )
    return tuple(flagged)


# --- named concepts -------------------------------------------------------------------------------

_CLAUSE = re.compile(r"[.,;:!?()\[\]\"“”‘’—–]+|\s-\s")
_WORD = re.compile(r"[a-z0-9]+")

_STOP: Final = frozenset(
    [
        "a",
        "an",
        "the",
        "and",
        "or",
        "but",
        "nor",
        "of",
        "in",
        "on",
        "at",
        "to",
        "for",
        "from",
        "with",
        "by",
        "as",
        "is",
        "are",
        "was",
        "were",
        "be",
        "been",
        "being",
        "it",
        "its",
        "this",
        "that",
        "these",
        "those",
        "which",
        "who",
        "whom",
        "whose",
        "into",
        "onto",
        "over",
        "under",
        "than",
        "then",
        "there",
        "their",
        "they",
        "them",
        "he",
        "she",
        "his",
        "her",
        "we",
        "our",
        "you",
        "your",
        "not",
        "no",
        "can",
        "could",
        "may",
        "might",
        "will",
        "would",
        "should",
        "shall",
        "must",
        "also",
        "very",
        "more",
        "most",
        "some",
        "any",
        "each",
        "both",
        "one",
        "two",
        "such",
        "how",
        "what",
        "when",
        "where",
        "why",
        "if",
        "so",
        "do",
        "does",
        "did",
        "has",
        "have",
        "had",
        "just",
        "only",
        "even",
        "all",
        "about",
        "out",
        "up",
        "down",
        "off",
        "again",
        "further",
        "once",
        "here",
        "same",
        "own",
        "few",
        "let",
        "lets",
        "us",
        "me",
        "my",
        "mine",
        "i",
    ]
)

_GENERIC_MODIFIERS: Final = frozenset(
    [
        "first",
        "second",
        "third",
        "fourth",
        "fifth",
        "next",
        "last",
        "final",
        "other",
        "another",
        "different",
        "new",
        "main",
        "key",
        "important",
        "specific",
        "common",
        "general",
        "simple",
        "basic",
        "overall",
        "whole",
        "entire",
        "every",
        "many",
        "several",
        "various",
        "certain",
        "particular",
        "major",
        "minor",
        "good",
        "better",
        "best",
        "bad",
        "high",
        "higher",
        "low",
        "lower",
        "large",
        "small",
        "big",
        "great",
        "real",
        "true",
        "total",
        "full",
        "further",
        "typical",
        "usual",
        "standard",
        "normal",
        "special",
        "similar",
        "related",
        "given",
        "known",
        "called",
        "named",
        "above",
        "below",
        "following",
        "previous",
        "earlier",
        "later",
        "early",
        "late",
        "long",
        "short",
        "initial",
        "primary",
        "secondary",
        "complex",
        "clear",
        "easy",
        "hard",
        "possible",
        "available",
        "proper",
        "correct",
        "right",
        "wrong",
        "kind",
        "kinds",
        "type",
        "types",
        "form",
        "forms",
        "way",
        "ways",
        "part",
        "parts",
        "old",
        "young",
        "recent",
        "current",
        "existing",
        "modern",
        "ancient",
        "past",
        "future",
        "present",
        "extra",
        "additional",
        "single",
        "multiple",
        "individual",
        "actual",
        "potential",
        "likely",
        "necessary",
        "useful",
        "effective",
        "efficient",
        "quick",
        "fast",
        "slow",
        "regular",
        "frequent",
        "rare",
        "own",
    ]
)
_COMPARATIVES: Final = frozenset(
    [
        "smaller",
        "larger",
        "bigger",
        "greater",
        "lesser",
        "wider",
        "narrower",
        "deeper",
        "shallower",
        "longer",
        "shorter",
        "heavier",
        "lighter",
        "older",
        "younger",
        "newer",
        "warmer",
        "colder",
        "hotter",
        "cooler",
        "stronger",
        "weaker",
        "faster",
        "slower",
        "higher",
        "lower",
        "richer",
        "poorer",
        "thicker",
        "thinner",
        "denser",
    ]
)
"""Comparatives ("smaller tides", "denser plate") say how much, not which kind."""

"""Words that describe *which* or *how good* rather than naming a kind of thing: "the first step",
"an important test" name no concept."""

MIN_HEAD_LETTERS: Final = 4

_NAMING_CONTEXT: Final = frozenset(
    [
        "a",
        "an",
        "the",
        "this",
        "that",
        "these",
        "those",
        "each",
        "every",
        "some",
        "any",
        "no",
        "another",
        "its",
        "their",
        "our",
        "your",
        "his",
        "her",
        "of",
        "in",
        "on",
        "at",
        "for",
        "about",
        "with",
        "from",
        "by",
        "to",
        "into",
        "like",
        "as",
        "than",
        "between",
        "through",
        "during",
        "called",
        "named",
        "and",
        "or",
        "have",
        "has",
        "had",
        "is",
        "are",
        "was",
        "were",
        "be",
        "means",
        "use",
        "uses",
    ]
)
"""The words after which two content words *name* something ("we have integration testing", "the
system testing stage", "talk about module testing"). Not a pronoun or a noun: "it provides energy"
and "plants convert light" are a verb and its object."""

_DESCRIBING_ENDINGS: Final = ("ing", "ly", "ed", "est", "ful", "ous", "ive", "able", "ible")
"""Endings of words that describe or act rather than name a kind ("releasing oxygen",
"significantly fewer", "diverting current"): such a word is never a concept's modifier."""


def _fold(word: str) -> str:
    """Plural folding only - "modules" and "module" are one word, "integration" and "integrated" are
    not (that difference is exactly what a named concept turns on)."""
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 3 and word.endswith("s") and not word.endswith(("ss", "us", "is")):
        return word[:-1]
    return word


def _clauses(text: str) -> list[list[str]]:
    """``text`` as clauses of folded words; a hyphenated word is its parts ("black-box" is "black
    box"), so a hyphen never decides a match."""
    clauses: list[list[str]] = []
    for clause in _CLAUSE.split(text.lower().replace("-", " ")):
        words = [_fold(word) for word in _WORD.findall(clause)]
        if words:
            clauses.append(words)
    return clauses


def _is_content(word: str) -> bool:
    return len(word) >= 3 and word.isalpha() and word not in _STOP


def _pairs(clauses: Sequence[Sequence[str]], *, named_only: bool = False) -> set[tuple[str, str]]:
    """Adjacent content-word pairs. With ``named_only``, only those that *name* something: a pair
    that opens its clause or follows a function word ("we have integration testing", "System
    testing is ...") - not a verb after its subject ("Plants convert light")."""
    found: set[tuple[str, str]] = set()
    for words in clauses:
        for index in range(len(words) - 1):
            first, second = words[index], words[index + 1]
            if not (_is_content(first) and _is_content(second)):
                continue
            if named_only and index > 0 and words[index - 1] not in _NAMING_CONTEXT:
                continue
            found.add((first, second))
    return found


def unnamed_concepts(
    text: str, claim_texts: Sequence[str], *, title_text: str | None = None
) -> tuple[str, ...]:
    """The compound terms ``text`` names that its cited claims do not: a modifier and a head
    ("integration testing") where the claims use the same head only after a *different* modifier
    ("system testing") and never use the modifier at all. In reading order, without repeats; empty
    when there are no claims to compare with.

    Deliberately narrow, so that a fair paraphrase is never caught: a modifier the claims use
    anywhere ("unit testing" against "testing at the unit level") passes, a head the claims never
    qualify passes, and words that only say which or how good ("the first step") are not concepts.

    With ``title_text`` (the lesson's own titles), only a head the titles use is a kind of thing the
    lesson teaches ("testing" in "Software Testing Levels"), and a modifier the titles use is the
    lesson's subject, not a rival concept ("heart valves" in a lesson about the heart)."""
    if not claim_texts:
        return ()
    title_words: set[str] | None = None
    if title_text is not None:
        title_words = {word for clause in _clauses(title_text) for word in clause}
    claim_clauses = [clause for claim in claim_texts for clause in _clauses(claim)]
    claim_words = {word for clause in claim_clauses for word in clause}
    claim_pairs = _pairs(claim_clauses)
    modifiers_of: dict[str, set[str]] = {}
    for first, second in _pairs(claim_clauses, named_only=True):
        if first not in _GENERIC_MODIFIERS:
            modifiers_of.setdefault(second, set()).add(first)
    found: list[str] = []
    for first, second in sorted(
        _pairs(_clauses(text), named_only=True), key=lambda pair: text.lower().find(pair[0])
    ):
        if first in _GENERIC_MODIFIERS or first in _COMPARATIVES or len(second) < MIN_HEAD_LETTERS:
            continue
        if first.endswith(_DESCRIBING_ENDINGS):
            continue
        if title_words is not None and (second not in title_words or first in title_words):
            continue
        if (first, second) in claim_pairs or first in claim_words:
            continue
        if not modifiers_of.get(second, set()) - {first}:
            continue
        term = f"{first} {second}"
        if term not in found:
            found.append(term)
    return tuple(found)
