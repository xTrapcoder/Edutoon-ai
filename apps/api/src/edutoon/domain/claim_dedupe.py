"""Say each fact once across a lesson - pure domain logic (rule 1: no I/O, no imports of
repositories / providers / services).

Claims are extracted per topic, but each topic's claims are drawn from the passages it cites, and
neighbouring topics often cite the same ones - and, in a short pasted text, the very same two
chunks. The result is the same fact verified once for several topics: "the Stockton and Darlington
Railway opened in 1825" as a claim of three topics, "the Industrial Revolution began in Britain in
the late eighteenth century" of four. Written out section by section, that is a lesson that says the
same thing again and again, which is padding by another route even though every sentence is
supported.

Placement matters as much as repetition. In a short source every topic is extracted from the same
one or two passages, so a topic's own claim list holds facts about the whole document (in one
pasted-notes run "Errors" held the facts about variables, lists and Python's release year). Written
section by section, that puts a fact in the wrong part of the lesson. So
:func:`dedupe_claims_across_topics` keeps each distinct fact once and gives it to the topic - *among
all topics, not only those that happen to hold it* - whose title and keywords it fits best: a fact
about steam engines belongs under "Steam power", not under whichever topic happens to come first.
Words that almost every fact contains (the lesson's own subject, "Python") and filler title words
("Introduction to ...") are not evidence of fit, or the topic named after the subject would win
everything. A fact that fits no topic stays with the earliest topic that holds it, and a topic is
never left with fewer than :data:`MIN_CLAIMS_PER_TOPIC` claims: the user accepted it, and a hollow
section is worse than a repeated fact. Two claims are the same fact when their content words overlap
by at least :data:`SAME_FACT_OVERLAP` (a Jaccard ratio), a deliberately simple and explainable rule
rather than a model's judgement.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable, Hashable, Sequence
from dataclasses import dataclass
from typing import Final

SAME_FACT_OVERLAP: Final = 0.5
"""The share of two claims' combined content words that both must contain for them to count as one
fact. Reworded claims ("allowed" for "enabled") are well above it; claims that merely share a
subject word are far below."""

MIN_CLAIMS_PER_TOPIC: Final = 2
"""A topic keeps at least this many claims even when all of them repeat another topic's."""

SUBJECT_WORD_SHARE: Final = 0.5
"""A word contained in at least this share of a lesson's distinct facts is the lesson's own subject
("Python" in a Python lesson), not evidence that a fact belongs to one topic. Applied only once a
lesson has :data:`MIN_FACTS_FOR_SUBJECT_WORDS` distinct facts, so a tiny lesson is not stripped of
every word."""

MIN_FACTS_FOR_SUBJECT_WORDS: Final = 4

TITLE_WEIGHT: Final = 2.0
"""A word of a topic's title or keywords counts this many times a word of its summary when a fact is
matched to a topic."""

MIN_PLACEMENT_SCORE: Final = 2.0
"""A fact moves to a topic that does not hold it, or leaves the topic that does, only when the best
topic's match is at least this strong: one reasonably rare title word, or two summary words."""

MIN_SHARED_MOVE_TERMS: Final = 2
"""A fact moves to a topic whose title does not name it only when that topic's title and summary
share at least this many words with it ("break down dead" with a summary about decomposers): one
shared word ("investors") is a coincidence, not a subject."""

_FILLER_TITLE_WORDS: Final = frozenset(
    [
        "introduction",
        "intro",
        "overview",
        "basic",
        "basics",
        "summary",
        "conclusion",
        "understanding",
    ]
)
"""Title words that name a kind of section, not its subject."""

_SUMMARY_FILLER: Final = (
    "include including includes covering covers cover key concept concepts important different "
    "various aspect aspects rule rules method methods role importance detail details example "
    "examples type types use used using provide provides based related general main category "
    "categories explain explains explanation describe describes description discuss discusses "
    "need needs way ways"
)
"""Words a topic summary uses to describe itself ("Rules for X, including ...") rather than its
subject; they never move a fact to a topic."""

_WORD = re.compile(r"[A-Za-z0-9][A-Za-z0-9'-]*")
_STOPWORDS: Final = frozenset(
    [
        "a",
        "an",
        "the",
        "and",
        "or",
        "but",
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
    ]
)


@dataclass(frozen=True, slots=True)
class ClaimRef:
    """A claim as the de-duplication sees it: an id of any hashable kind and its text."""

    id: Hashable
    text: str


@dataclass(frozen=True, slots=True)
class TopicClaims:
    """One topic, in lesson order, with its title and its claims in the order to keep them."""

    topic_id: Hashable
    title: str
    claims: Sequence[ClaimRef]
    keywords: Sequence[str] = ()
    summary: str = ""


def content_words(text: str) -> frozenset[str]:
    """The words that carry a claim's meaning: lower-case, without stopwords or one-letter words;
    plural ``-s`` is folded so "factories" and "factory" differ but "rivers" and "river" do not."""
    words: set[str] = set()
    for match in _WORD.finditer(text.lower()):
        word = match.group().strip("'-")
        if len(word) < 2 or word in _STOPWORDS:
            continue
        if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
            word = word[:-1]
        words.add(word)
    return frozenset(words)


_NEGATION: Final = re.compile(
    r"\b(?:not|no|never|none|nor|neither|cannot|without)\b|n['’]t\b|\bnon-", re.IGNORECASE
)
_FIGURE: Final = re.compile(
    r"\d+(?:[.,]\d+)*|\b(?:one|two|three|four|five|six|seven|eight|nine|ten)\b", re.IGNORECASE
)


def is_negated(text: str) -> bool:
    return _NEGATION.search(text) is not None


def figures(text: str) -> frozenset[str]:
    """The numbers a text states, as digits or as small number words."""
    return frozenset(match.lower() for match in _FIGURE.findall(text))


# Words that say the opposite of each other. The list is not complete and cannot be; a pair it
# holds only ever keeps two claims apart, so the cost of a wrong entry is a repeat, never a loss.
_OPPOSITES: Final = tuple(
    (re.compile(rf"\b(?:{one})\b", re.IGNORECASE), re.compile(rf"\b(?:{other})\b", re.IGNORECASE))
    for one, other in (
        (r"increas(?:e|es|ed|ing)", r"decreas(?:e|es|ed|ing)"),
        (r"rais(?:e|es|ed|ing)", r"lower(?:s|ed|ing)?"),
        (r"rises?|rose|risen|rising", r"falls?|fell|fallen|falling"),
        (r"more", r"less|fewer"),
        (r"high(?:er|est)?", r"low(?:er|est)?"),
        (r"above", r"below"),
        (r"before", r"after"),
        (r"gains?|gained|gaining", r"loses?|lost|losing|loss(?:es)?"),
        (r"maximum", r"minimum"),
        (r"heats?|heated|heating", r"cools?|cooled|cooling"),
        (r"opens?|opened|opening", r"closes?|closed|closing"),
        (r"positive(?:ly)?", r"negative(?:ly)?"),
        (r"absorbs?|absorbed|absorbing", r"releases?|released|releasing"),
        (r"expands?|expanded|expanding", r"contracts?|contracted|contracting"),
        (r"starts?|started|starting", r"stops?|stopped|stopping"),
    )
)
_OPPOSING_PREFIXES: Final = ("un", "in", "dis")


def opposite(a: str, b: str) -> bool:
    """Whether one statement uses a word and the other its opposite: "raises" against "lowers",
    "supervised" against "unsupervised"."""
    for one, other in _OPPOSITES:
        sides = {(bool(one.search(t)), bool(other.search(t))) for t in (a, b)}
        if sides == {(True, False), (False, True)}:
            return True
    first, second = content_words(a), content_words(b)
    only_first, only_second = first - second, second - first
    return any(
        prefix + word in theirs
        for mine, theirs in ((only_first, only_second), (only_second, only_first))
        for word in mine
        for prefix in _OPPOSING_PREFIXES
    )


def contradictory(a: str, b: str) -> bool:
    """Whether two statements say different things whatever words they share: one negates and the
    other does not, they use opposite words (:func:`opposite`), or each names a figure the other
    lacks. Word overlap cannot see any of these: it once made one fact of "prior approval is
    mandatory" and "sales employees do not need prior approval"."""
    if is_negated(a) != is_negated(b) or opposite(a, b):
        return True
    first, second = figures(a), figures(b)
    return bool(first - second) and bool(second - first)


def same_fact(a: frozenset[str], b: frozenset[str]) -> bool:
    """Whether two claims' content-word sets overlap enough to be one fact."""
    if not a or not b:
        return False
    return len(a & b) / len(a | b) >= SAME_FACT_OVERLAP


_DERIVED_SUFFIXES: Final = (
    "atory",
    "ations",
    "ation",
    "itions",
    "ition",
    "ments",
    "ment",
    "ings",
    "ing",
    "able",
    "ible",
    "ions",
    "ion",
    "ed",
)
"""Endings that turn one subject into its derived forms ("taxation", "taxed", "taxable"; "testing";
"investment"), tried longest first and only one of them per word."""

_AGENT_SUFFIXES: Final = ("ers", "ors", "er", "or")
"""Agent endings ("tester", "investor"), stripped only from words of at least
:data:`_MIN_AGENT_WORD` letters so that "water", "order" and "error" are left alone."""

_MIN_AGENT_WORD: Final = 6
_MIN_STEM: Final = 3


def fit_stem(word: str) -> str:
    """A stronger fold than :func:`content_words`, used only to match a title or summary to a claim
    (never to decide that two claims are the same fact): "dictionaries" and "dictionary", "boxes"
    and "box", and "taxation", "taxed", "taxes" and "taxable" are the same subject. Deliberately
    light - one derived ending, then a final "e" or "at" - so that unrelated words stay apart."""
    if len(word) > 4 and word.endswith("ie"):  # content_words has already dropped the plural s
        return word[:-2] + "y"
    if len(word) > 4 and word.endswith(("sse", "xe", "ze", "che", "she")):
        word = word[:-1]
        if word.endswith("x"):
            return word
    for suffix in _DERIVED_SUFFIXES:
        if word.endswith(suffix) and len(word) - len(suffix) >= _MIN_STEM:
            word = word[: -len(suffix)]
            break
    else:
        if len(word) >= _MIN_AGENT_WORD:
            for suffix in _AGENT_SUFFIXES:
                if word.endswith(suffix) and len(word) - len(suffix) >= _MIN_STEM:
                    word = word[: -len(suffix)]
                    break
    if len(word) > _MIN_STEM and word.endswith("e"):
        word = word[:-1]
    if len(word) > _MIN_STEM + 2 and word.endswith("at"):
        word = word[:-2]
    return word


def fit_stems(text: str) -> frozenset[str]:
    """:func:`fit_stem` of every content word of ``text``."""
    return frozenset(fit_stem(word) for word in content_words(text))


SUMMARY_FILLER_STEMS: Final = fit_stems(_SUMMARY_FILLER)
_SUMMARY_FILLER_STEMS = SUMMARY_FILLER_STEMS

SHARED_TITLE_SHARE: Final = 0.25
"""A word named by the titles or keywords of at least this share of a lesson's topics (and of at
least :data:`MIN_TOPICS_SHARING_TITLE_WORD` of them) is the lesson's subject ("PMS" in a portfolio
management workbook), however few facts contain it."""

MIN_TOPICS_SHARING_TITLE_WORD: Final = 3


def shared_title_words(named_by_topic: Sequence[set[str] | frozenset[str]]) -> set[str]:
    """The stems named by enough of the topics (each topic's title and keyword stems in
    ``named_by_topic``) to be the lesson's own subject rather than any one topic's."""
    if len(named_by_topic) < MIN_FACTS_FOR_SUBJECT_WORDS:
        return set()
    needed = max(MIN_TOPICS_SHARING_TITLE_WORD, math.ceil(SHARED_TITLE_SHARE * len(named_by_topic)))
    counts: dict[str, int] = {}
    for named in named_by_topic:
        for stem in named:
            counts[stem] = counts.get(stem, 0) + 1
    return {stem for stem, count in counts.items() if count >= needed}


_fit_stem = fit_stem


def _telling_all(
    claims: Sequence[ClaimRef], restated: Callable[[ClaimRef, ClaimRef], bool] | None
) -> ClaimRef | None:
    """The claim of ``claims`` that tells everything each of the others does, if there is one."""
    if restated is None:
        return None
    newest = claims[-1]
    # Cheap refusal first: the new claim must be tied to something already in the fact.
    if not any(restated(other, newest) or restated(newest, other) for other in claims[:-1]):
        return None
    return next(
        (a for a in claims if all(restated(a, b) for b in claims if b is not a)),
        None,
    )


def dedupe_claims_across_topics(
    topics: Sequence[TopicClaims],
    *,
    lesson_title: str = "",
    restated: Callable[[ClaimRef, ClaimRef], bool] | None = None,
) -> dict[Hashable, list[ClaimRef]]:
    """Each topic's claims with repeated facts removed and each fact placed under the topic it fits
    best, as ``{topic_id: claims}`` (every topic is present). A claim may be placed under a topic
    that did not list it when that topic fits it strictly better than any topic that did. Claims
    come out in the order they went in. Deterministic: the same input gives the same answer.

    ``lesson_title`` (the project's title) names the lesson's own subject: its words are never
    evidence that a fact belongs to one topic ("PMS" in "Series XXI A PMS Distributors").

    ``restated(a, b)`` (``domain.repetition.tells``) says claim ``a`` tells everything claim ``b``
    does, which word overlap alone may miss. A claim joins a fact this way only while one wording of
    that fact tells all the others; that wording is the one kept, so nothing is lost. A topic that
    still has a claim of its own is not given one of the others back to make up the minimum."""
    claim_order: dict[Hashable, int] = {}
    words_of: dict[Hashable, frozenset[str]] = {}
    for topic in topics:
        for claim in topic.claims:
            claim_order.setdefault(claim.id, len(claim_order))
            words_of.setdefault(claim.id, content_words(claim.text))
    topic_order = {topic.topic_id: index for index, topic in enumerate(topics)}

    # Group the claims into facts, in lesson order: a claim joins the first fact it repeats.
    facts: list[list[tuple[Hashable, ClaimRef]]] = []
    # facts joined by ``restated`` rather than by their words: the wording that tells all of them
    reworded: dict[int, ClaimRef] = {}
    for topic in topics:
        for claim in topic.claims:
            for fact in facts:
                if same_fact(words_of[claim.id], words_of[fact[0][1].id]) and not any(
                    contradictory(claim.text, other.text) for _, other in fact
                ):
                    fact.append((topic.topic_id, claim))
                    break
            else:
                for index, fact in enumerate(facts):
                    fullest = _telling_all([*(c for _, c in fact), claim], restated)
                    if fullest is not None:
                        fact.append((topic.topic_id, claim))
                        reworded[index] = fullest
                        break
                else:
                    facts.append([(topic.topic_id, claim)])
    fact_of = {claim.id: index for index, fact in enumerate(facts) for _, claim in fact}

    fact_stems = [
        frozenset(
            _fit_stem(word)
            for claim_words in (words_of[c.id] for _, c in fact)
            for word in claim_words
        )
        for fact in facts
    ]

    # How common a word is among the lesson's facts: a word in nearly every fact is the lesson's own
    # subject ("Python") and says nothing about which topic a fact belongs to, and a word in few
    # facts is strong evidence.
    document_frequency: dict[str, int] = {}
    for stems in fact_stems:
        for stem in stems:
            document_frequency[stem] = document_frequency.get(stem, 0) + 1
    subject_words: set[str] = set()
    if len(facts) >= MIN_FACTS_FOR_SUBJECT_WORDS:
        subject_words = {
            word
            for word, count in document_frequency.items()
            if count / len(facts) >= SUBJECT_WORD_SHARE
        }

    def stems_of(text: str) -> set[str]:
        return {_fit_stem(word) for word in content_words(text)} - _FILLER_TITLE_WORDS

    subject_words |= shared_title_words(
        [stems_of(" ".join([topic.title, *topic.keywords])) for topic in topics]
    )
    subject_words |= stems_of(lesson_title)

    def term_weights(topic: TopicClaims) -> dict[str, float]:
        """The words that say what a topic is about, each with how much it counts: the title's and
        keywords' twice the summary's. A topic named only by a frequent word ("Resistance", in a
        lesson about circuits) keeps it: it is about exactly that word."""
        named = stems_of(" ".join([topic.title, *topic.keywords]))
        named_specific = named - subject_words or named
        weights = {stem: TITLE_WEIGHT for stem in named_specific}
        for stem in stems_of(topic.summary) - subject_words:
            weights.setdefault(stem, 1.0)
        return weights

    weights_of = {topic.topic_id: term_weights(topic) for topic in topics}
    # The words a topic is *named* by: its title's, without the lesson's subject words. Keywords are
    # not names - they are written by the model, and generic ("investors", "capital", "reporting").
    title_terms_of = {
        topic.topic_id: frozenset(stems_of(topic.title) - subject_words) for topic in topics
    }
    # The words that may move a fact to a topic that did not extract it: its title and summary,
    # without the summary's own meta-words ("including", "aspects", "rules").
    move_terms_of = {
        topic.topic_id: title_terms_of[topic.topic_id]
        | (stems_of(topic.summary) - subject_words - _SUMMARY_FILLER_STEMS)
        for topic in topics
    }

    def score(
        topic_id: Hashable, stems: frozenset[str], without: frozenset[str] = frozenset()
    ) -> float:
        """How well a fact fits a topic: the words they share, each worth its weight times how rare
        it is among the lesson's facts. Words in ``without`` do not count."""
        return sum(
            weight * math.log(1 + len(facts) / document_frequency[stem])
            for stem, weight in weights_of[topic_id].items()
            if stem in stems and stem not in without
        )

    def names(
        topic_id: Hashable, stems: frozenset[str], without: frozenset[str] = frozenset()
    ) -> bool:
        return bool((title_terms_of[topic_id] - without) & stems)

    def may_receive(
        topic_id: Hashable, stems: frozenset[str], holder_terms: frozenset[str]
    ) -> bool:
        """Whether a topic that did not extract a fact may still take it, on words the extracting
        topics do not also have (a document-title topic naming "portfolio managers" is no better a
        home than a holder whose summary says "portfolio managers"): its title names the fact, or
        its title and summary share at least :data:`MIN_SHARED_MOVE_TERMS` words with it."""
        if names(topic_id, stems, holder_terms):
            return True
        return len((move_terms_of[topic_id] - holder_terms) & stems) >= MIN_SHARED_MOVE_TERMS

    def rank(
        topic: TopicClaims, stems: frozenset[str], holders: set[Hashable]
    ) -> tuple[float, bool, int]:
        return (
            round(score(topic.topic_id, stems), 6),
            topic.topic_id in holders,
            -topic_order[topic.topic_id],
        )

    # Each fact goes to the topic it fits best, under three rules that keep a heading's facts about
    # that heading (regression: "Taxation in PMS" once took five investor-goal and KYC facts through
    # its generic keywords, and its own tax fact went to "Performance Measurement"):
    # 1. a fact stays with a topic that extracted it and whose title names it;
    # 2. otherwise it may move only to a topic that may receive it (:func:`may_receive`) and fits
    #    it strictly better than every topic that extracted it - one whose title names it first;
    # 3. otherwise it stays with the extracting topic that fits it best, or the earliest of them
    #    when none fits at all (:data:`MIN_PLACEMENT_SCORE`).
    placed: dict[Hashable, list[ClaimRef]] = {topic.topic_id: [] for topic in topics}
    for index, (fact, stems) in enumerate(zip(facts, fact_stems, strict=True)):
        holders = {topic_id for topic_id, _ in fact}
        holder_topics = [topic for topic in topics if topic.topic_id in holders]
        named_holders = [topic for topic in holder_topics if names(topic.topic_id, stems)]
        owner_id: Hashable
        if named_holders:
            owner_id = max(named_holders, key=lambda t: rank(t, stems, holders)).topic_id
        else:
            best_holder = max(holder_topics, key=lambda t: rank(t, stems, holders))
            holder_score = score(best_holder.topic_id, stems)
            holder_terms = frozenset(
                stem for topic in holder_topics for stem in weights_of[topic.topic_id]
            )
            receivers = [
                topic
                for topic in topics
                if topic.topic_id not in holders
                and may_receive(topic.topic_id, stems, holder_terms)
                and score(topic.topic_id, stems, holder_terms) >= MIN_PLACEMENT_SCORE
                and score(topic.topic_id, stems) > holder_score
            ]
            named_receivers = [
                topic for topic in receivers if names(topic.topic_id, stems, holder_terms)
            ]
            if named_receivers or receivers:
                pool = named_receivers or receivers
                owner_id = max(pool, key=lambda t: rank(t, stems, holders)).topic_id
            elif holder_score >= MIN_PLACEMENT_SCORE:
                owner_id = best_holder.topic_id
            else:
                owner_id = min(fact, key=lambda member: topic_order[member[0]])[0]
        # the owner's own wording when it has one, else the first wording anywhere
        owner = next((c for t, c in fact if t == owner_id), fact[0][1])
        if index in reworded:
            owner = reworded[index]  # the wording that holds everything the others say
        placed[owner_id].append(owner)

    kept: dict[Hashable, list[ClaimRef]] = {}
    for topic in topics:
        chosen = {claim.id: claim for claim in placed[topic.topic_id]}
        if len(chosen) < MIN_CLAIMS_PER_TOPIC:
            # Never leave an accepted topic hollow: restore its own claims, the ones that fit it
            # best first.
            own = sorted(
                topic.claims,
                key=lambda claim: (
                    -score(topic.topic_id, frozenset(_fit_stem(w) for w in words_of[claim.id])),
                    claim_order[claim.id],
                ),
            )
            for claim in own:
                if len(chosen) >= MIN_CLAIMS_PER_TOPIC:
                    break
                if chosen and fact_of[claim.id] in reworded:
                    continue  # another topic tells this one: say it once
                chosen.setdefault(claim.id, claim)
        kept[topic.topic_id] = sorted(chosen.values(), key=lambda claim: claim_order[claim.id])
    return kept
