"""Educational diagrams derived from a segment's own narration - pure domain logic (rule 1).

The storyboard model rarely proposes a diagram (measured 2026-10-31: 6 of 793 scenes of a real
48-page lesson carried one), so most scenes were plain bullets. This module finds the structure the
narration itself spells out and states it as a :mod:`edutoon.domain.visual` specification:

- **a sequence** - consecutive sentences that open with "first", "then", "next", "finally", "step 2"
  and the like -> ``process_flow``, or ``cycle`` when the narration speaks of a cycle or a loop;
- **an enumeration** - "X includes A, B and C", "X consists of ...", "types of X: A and B" ->
  ``labelled_components`` (a hub or, for layers and tiers, a stack), or ``hierarchy`` for "types",
  "kinds" and "categories". Also the division form: "X is divided into three parts: A, B and C",
  "X divides Y into two types: A and B" and "two main actors are identified: A and B".

Nothing is invented. Every word of a derived visual is cut from a sentence of the narration, so it
passes the same provenance check as any scene (:func:`edutoon.domain.storyboard_provenance.
check_provenance`), and no number is created - only words and digits the narration already says.
When the narration has no such structure the result is ``None`` and the scene stays as it was;
nothing is forced into a diagram. Deterministic: the same narration gives the same visual.
"""

from __future__ import annotations

import json
import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

from edutoon.domain import visual as vis
from edutoon.domain.text_glyphs import is_drawable

_SENTENCE_RE: Final = re.compile(r"(?<=[.!?])\s+")
_WORD_RE: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9'\-./+#]*")

_TRAILING_FILLER: Final = frozenset(
    {
        *("a", "an", "the", "of", "to", "in", "on", "at", "for", "from", "by", "with"),
        *("and", "or", "but", "as", "is", "are", "was", "were", "that", "which", "who"),
        *("into", "onto", "over", "under", "than", "then", "also"),
    }
)
_LEADING_FILLER: Final = frozenset(
    ("a", "an", "the", "this", "that", "these", "those", "it", "they", "there")
)

# A sentence that opens with one of these is a step of a sequence.
_SEQUENCE_OPENER: Final = re.compile(
    r"^(?:first(?:ly)?|second(?:ly)?|third(?:ly)?|next|then|after that|afterwards|"
    r"subsequently|finally|lastly|last|step\s+\d+|to begin with|to start)\b[,:]?\s*",
    re.IGNORECASE,
)
_FIRST_OPENER: Final = re.compile(
    r"^(?:first(?:ly)?|to begin with|to start|step\s+1)\b", re.IGNORECASE
)
_CYCLE_WORD: Final = re.compile(
    r"\b(?:cycle|cycles|cyclic|loop|loops|repeats?|repeated)\b", re.IGNORECASE
)

# "<subject> includes / consists of / comprises / such as / :  A, B and C"
_ENUMERATION: Final = re.compile(
    r"^(?P<lead>[^:;]{3,90}?)\s*(?:\b(?P<verb>includes?|including|involves?|covers?|"
    r"consists? of|comprises?|"
    r"is made up of|are made up of|contains?|has|have|such as|are|:)\b|(?P<colon>:))\s*"
    r"(?P<rest>.+)$",
    re.IGNORECASE,
)
# A sentence that opens like this contrasts or qualifies; it is not a list of parts.
_SUBORDINATE_LEAD: Final = re.compile(
    r"^(?:unlike|while|whereas|although|though|if|when|because|since|however|but|so|"
    r"based on|according to|in contrast)\b",
    re.IGNORECASE,
)
# An item that is a clause (it has a finite verb) is not the name of a part.
_FINITE_VERB: Final = re.compile(
    r"\b(?:is|are|was|were|be|been|can|could|will|would|shall|should|must|may|might|does|do|did|"
    r"has|have|had)\b",
    re.IGNORECASE,
)
# An item that holds one of these is a clause ("gather what the customer needs"), not a name.
_CLAUSE_WORD: Final = re.compile(
    r"\b(?:what|which|who|whom|whose|how|when|where|why|whether)\b", re.IGNORECASE
)
_TREE_LEAD: Final = re.compile(r"\b(?:types?|kinds?|categories|category|classes|forms)\b", re.I)
_LAYER_LEAD: Final = re.compile(r"\b(?:layers?|tiers?|levels?)\b", re.IGNORECASE)

MIN_SEQUENCE_STEPS: Final = 3
MIN_ENUMERATION_ITEMS: Final = 2
MAX_ITEM_WORDS: Final = 6


@dataclass(frozen=True, slots=True)
class DerivedVisual:
    """A visual specification (a plain mapping, as stored) and a one-line description of it."""

    spec: dict[str, object]
    description: str


def _words(text: str) -> list[str]:
    return _WORD_RE.findall(text)


def _label(text: str, *, max_chars: int) -> str | None:
    """A short label cut from ``text``: leading filler and trailing connectives dropped, cut at a
    word boundary within ``max_chars``. ``None`` when nothing meaningful is left."""
    words = text.strip(" \t\n.,;:!?\"'()").split()
    while words and words[0].lower() in _LEADING_FILLER:
        words.pop(0)
    chosen: list[str] = []
    for word in words:
        if len(" ".join([*chosen, word])) > max_chars:
            break
        chosen.append(word)
    while chosen and chosen[-1].lower().strip(",;") in _TRAILING_FILLER:
        chosen.pop()
    label = " ".join(chosen).strip(" ,;:")
    if not label or not any(ch.isalpha() for ch in label) or not is_drawable(label):
        return None
    return label[:1].upper() + label[1:]


def _detail(text: str) -> str | None:
    cleaned = " ".join(text.split()).strip(" ,;:")
    if not cleaned or len(cleaned) > vis.DETAIL_MAX_CHARS or not is_drawable(cleaned):
        return None
    return cleaned


def _sentences(narration: str) -> list[str]:
    return [s.strip() for s in _SENTENCE_RE.split(narration.strip()) if s.strip()]


_PREPOSITION: Final = re.compile(r"\s+(?:for|of|in|on|to|from|with)\s+", re.IGNORECASE)


def _extra_words(detail: str, label: str) -> list[str]:
    shown = {w.lower() for w in _words(label)}
    return [
        w for w in _words(detail) if w.lower() not in shown and w.lower() not in _TRAILING_FILLER
    ]


def _node(text: str) -> dict[str, object] | None:
    label = _label(text, max_chars=vis.LABEL_MAX_CHARS)
    if len(" ".join(text.split()).strip(" ,;:.")) > vis.LABEL_MAX_CHARS:
        # Too long to be a label: the object after the first preposition names the thing better
        # than the head cut short ("Modules for case law analysis" -> "Case law analysis"), and
        # the whole phrase is kept as the detail line.
        parts = _PREPOSITION.split(text.strip(), maxsplit=1)
        if len(parts) == 2:
            tail = _label(parts[1], max_chars=vis.LABEL_MAX_CHARS)
            if tail is not None and len(tail.split()) >= 2:
                label = tail
    if label is None:
        return None
    node: dict[str, object] = {"label": label}
    detail = _detail(text.rstrip(".!? "))
    # A detail line only when it says more than the label (two or more further words).
    if detail is not None and len(_extra_words(detail, label)) >= 2:
        node["detail"] = detail
    return node


def _distinct(nodes: Sequence[dict[str, object]]) -> bool:
    labels = [str(n["label"]).lower() for n in nodes]
    return len(set(labels)) == len(labels)


# --- sequences ---------------------------------------------------------------------------------


def _sequence_steps(sentences: Sequence[str]) -> list[str]:
    """The sentences of the first run of sequence sentences, led by the sentence before the run when
    the run does not open with "first" (the step that came before "then")."""
    marked = [i for i, s in enumerate(sentences) if _SEQUENCE_OPENER.match(s)]
    if not marked:
        return []
    start = marked[0]
    run = [start]
    for i in marked[1:]:
        if i == run[-1] + 1:
            run.append(i)
        else:
            break
    indices = list(run)
    if not _FIRST_OPENER.match(sentences[start]) and start > 0:
        indices.insert(0, start - 1)
    steps: list[str] = []
    for i in indices:
        text = _SEQUENCE_OPENER.sub("", sentences[i], count=1).strip()
        steps.append(text)
    return steps


def _derive_sequence(sentences: Sequence[str], narration: str) -> DerivedVisual | None:
    steps = _sequence_steps(sentences)[: vis.PROCESS_FLOW_MAX_NODES]
    nodes = [n for n in (_node(s) for s in steps) if n is not None]
    if len(nodes) < MIN_SEQUENCE_STEPS or len(nodes) != len(steps) or not _distinct(nodes):
        return None
    kind = (
        "cycle"
        if _CYCLE_WORD.search(narration) and len(nodes) >= vis.CYCLE_MIN_NODES
        else ("process_flow")
    )
    return DerivedVisual({"type": kind, "nodes": nodes}, "The steps, in order")


# --- enumerations ------------------------------------------------------------------------------


def _split_items(rest: str) -> list[str]:
    rest = rest.strip().rstrip(".!? ")
    parts = [p.strip() for p in re.split(r",\s*(?:and\s+|or\s+)?|\s+and\s+|\s+or\s+|;\s*", rest)]
    return _without_acronym_aliases([p for p in parts if p])


def _without_acronym_aliases(items: list[str]) -> list[str]:
    """``items`` without an acronym that only restates the item before it: "lump sum and
    systematic investment plans, or SIPs" lists two things, not three."""
    kept: list[str] = []
    for item in items:
        bare = item.strip()
        letters = bare[:-1] if bare.endswith("s") and bare[:-1].isupper() else bare
        initials = "".join(word[0] for word in _words(kept[-1])).upper() if kept else ""
        if len(letters) >= 2 and letters.isalpha() and letters.isupper() and letters == initials:
            continue
        kept.append(item)
    return kept


def _subject_label(lead: str) -> str | None:
    """The name a list is about, taken from the lead of its sentence: the whole lead when it fits
    a subject; else what comes before its first "in" / "for" / "on" ("main ways to invest in
    mutual funds" -> "Main ways to invest"); else the thing after its last "of" ("different types
    of securities" -> "Securities"). ``None`` when none is a clean name - a lead is never cut off
    mid-phrase."""
    before = re.split(r"\s+(?:in|for|on)\s+", lead, maxsplit=1)[0]
    after = lead.rsplit(" of ", 1)[-1] if " of " in lead else ""
    # "different types of securities": what the kinds are *of* names the list, not what precedes.
    order = (lead, after, before) if _TREE_LEAD.search(lead) else (lead, before, after)
    for candidate in order:
        label = _label(candidate, max_chars=10_000) if candidate else None
        if label is not None and len(label) <= vis.SUBJECT_MAX_CHARS:
            return label
    return None


_THERE_IS: Final = re.compile(
    r"^there\s+(?:is|are)\s+(?:(?:a|an|one|two|three|four|five|six|several|many|some|\d+)\s+)?",
    re.IGNORECASE,
)
_HAS: Final = re.compile(
    r"^(?P<subject>.+?)\s+(?:has|have|includes?|consists? of|comprises?|contains?|uses?|"
    r"offers?|provides?)\s+.+$",
    re.IGNORECASE,
)


_RECAP_LEAD: Final = re.compile(
    r"^(?:so,?\s+)?(?:we|i)\s+(?:covered|discussed|learned about|looked at|learned|explored)\s+",
    re.IGNORECASE,
)


_COUNT: Final = (
    r"(?:\d+|two|three|four|five|six|seven|eight|nine|ten|several|a few|a couple of|the following)"
)
_DIVISION_VERB: Final = (
    r"(?:divided|split|grouped|classified|categori[sz]ed|organi[sz]ed|sorted|separated|"
    r"broken down|broken up)"
)
_KIND_NOUN: Final = (
    r"(?:types?|kinds?|categories|category|classes|forms|parts|components|elements|stages|"
    r"phases|levels|layers|tiers|groups|sections|steps|ways|areas|branches|principles)"
)
# "<subject> is / can be (broadly) divided into three main parts"
_DIVIDED_INTO: Final = re.compile(
    r"^(?P<subject>.+?)\s+(?:(?:is|are|can be|may be|could be|be|gets?)\s+(?:\w+ly\s+)?)?"
    rf"{_DIVISION_VERB}\s+into\s+(?:{_COUNT}\s+)?(?:[\w-]+\s+){{0,2}}?{_KIND_NOUN}$",
    re.IGNORECASE,
)
# "<who> divides <subject> into three main parts"
_DIVIDES: Final = re.compile(
    r"^(?:.+?\s+)?(?:divides|splits|groups|separates|classifies|categori[sz]es|organi[sz]es)\s+"
    rf"(?P<subject>.+?)\s+into\s+(?:{_COUNT}\s+)?(?:[\w-]+\s+){{0,2}}?{_KIND_NOUN}$",
    re.IGNORECASE,
)
# "(In the X,) two main actors are identified" - the noun after the count names the list
_N_ARE_NAMED: Final = re.compile(
    rf"^(?:[^,]{{0,60}},\s*)?{_COUNT}\s+(?P<subject>(?:[\w-]+\s+){{0,2}}[\w-]+)\s+"
    r"(?:are|is)\s+(?:identified|listed|named|involved|included|defined|described|needed|"
    r"required|available|used)$",
    re.IGNORECASE,
)


def _colon_lead(lead: str) -> tuple[str, str]:
    """``(subject, kind)`` of a sentence that lists after a colon: what is listed about, and the
    words that say what kind of list it is ("types", "layers")."""
    kind = lead
    for division in (_DIVIDED_INTO, _DIVIDES, _N_ARE_NAMED):
        matched = division.match(lead.strip())
        if matched is not None:
            return matched.group("subject"), kind
    recap = _RECAP_LEAD.sub("", lead.strip())
    if recap != lead.strip():
        return recap, kind
    stripped = _THERE_IS.sub("", lead.strip())
    if stripped != lead.strip():
        return stripped, kind
    has = _HAS.match(lead.strip())
    if has is not None:
        return has.group("subject"), kind
    return lead, kind


def _derive_enumeration(sentences: Sequence[str]) -> DerivedVisual | None:
    for sentence in sentences:
        if ":" in sentence:
            before, _, after = sentence.partition(":")
            lead, kind = _colon_lead(before)
            match = None
            verb = ":"
            rest = after
        else:
            match = _ENUMERATION.match(sentence)
            if match is None:
                continue
            verb = (match.group("verb") or ":").lower()
            lead = kind = match.group("lead")
            rest = match.group("rest")
        # A bare "are" / "has" is a list only when the lead names a kind of thing or the rest has
        # commas; "are" alone would otherwise turn every "X and Y are important" into a diagram.
        items = _split_items(rest)
        if _SUBORDINATE_LEAD.match(lead.strip()) or _SUBORDINATE_LEAD.match(sentence.strip()):
            continue
        # A bare "are" / "has" lists parts only when the lead names a kind of thing; otherwise
        # every "X are Y, which ..." sentence would become a diagram.
        if verb in {"are", "has", "have"} and not (
            _TREE_LEAD.search(kind) or _LAYER_LEAD.search(kind)
        ):
            continue
        if any(_FINITE_VERB.search(item) or _CLAUSE_WORD.search(item) for item in items):
            continue
        if not MIN_ENUMERATION_ITEMS <= len(items) <= vis.COMPONENTS_MAX_PARTS:
            continue
        if any(not 1 <= len(_words(item)) <= MAX_ITEM_WORDS for item in items):
            continue
        nodes = [n for n in (_node(item) for item in items) if n is not None]
        if len(nodes) != len(items) or not _distinct(nodes):
            continue
        # The subject names a thing; a clause ("Interest is compounded") is not a name.
        subject = None if _FINITE_VERB.search(lead) else _subject_label(lead)
        if subject is None:
            continue
        if _TREE_LEAD.search(kind) and len(nodes) + 1 <= vis.HIERARCHY_MAX_NODES:
            tree = [{"label": subject}, *({**n, "parent": 0} for n in nodes)]
            return DerivedVisual({"type": "hierarchy", "nodes": tree}, f"{subject}, by type")
        form = "layers" if _LAYER_LEAD.search(kind) else "hub"
        return DerivedVisual(
            {"type": "labelled_components", "subject": subject, "parts": nodes, "form": form},
            f"The parts of {subject}",
        )
    return None


# --- entry point -------------------------------------------------------------------------------


def derive_visual(narration_text: str) -> DerivedVisual | None:
    """The diagram the narration's own structure supports, or ``None``. The result has been parsed
    by :func:`edutoon.domain.visual.parse_visual`, so it is valid by construction."""
    sentences = _sentences(narration_text)
    if not sentences:
        return None
    for derived in (_derive_sequence(sentences, narration_text), _derive_enumeration(sentences)):
        if derived is None:
            continue
        try:
            vis.parse_visual(derived.spec)
        except vis.VisualSpecError:
            continue
        return derived
    return None


def visual_key(visual: object) -> str:
    """A stable identity for a visual, to tell that two scenes would draw the same diagram."""
    return json.dumps(visual, sort_keys=True, default=str)


def with_derived_visual(
    scenes: Sequence[tuple[str, dict[str, object]]],
    narration_text: str,
    *,
    already_used: set[str] | None = None,
) -> tuple[list[tuple[str, dict[str, object]]], str | None]:
    """``scenes`` with one plain bullet scene replaced by a ``labelled_diagram`` of the narration's
    own structure, and the kind of visual added (``None`` when nothing was).

    Only when no scene of the segment already has a visual (the model's own is preferred), and only
    the first bullet scene is replaced, so one segment never repeats one diagram. The replacement
    must pass the slot contract and the provenance check; otherwise the scenes come back unchanged.
    """
    from edutoon.domain.storyboard_provenance import check_provenance
    from edutoon.domain.storyboard_template import StoryboardContentError, validate_scene_content

    result = list(scenes)
    for _, existing in result:
        illustration = existing.get("illustration")
        if isinstance(illustration, dict) and "visual" in illustration:
            return result, None
    target = next(
        (i for i, (template, _) in enumerate(result) if template == "bullet_points"), None
    )
    if target is None:
        return result, None
    derived = derive_visual(narration_text)
    if derived is None:
        return result, None
    key = visual_key(derived.spec)
    if already_used is not None and key in already_used:
        return result, None  # the lesson already shows this diagram; never twice
    content: dict[str, object] = {
        "illustration": {"description": derived.description, "visual": derived.spec}
    }
    try:
        validate_scene_content("labelled_diagram", content)
    except StoryboardContentError:
        return result, None
    if check_provenance(content, narration_text):
        return result, None
    result[target] = ("labelled_diagram", content)
    if already_used is not None:
        already_used.add(key)
    return result, str(derived.spec["type"])
