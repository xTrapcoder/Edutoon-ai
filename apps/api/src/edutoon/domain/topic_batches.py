"""Reading a whole document for topics, part by part - pure domain logic (rule 1).

One model call cannot read a long document: its input is bounded by ``TOPIC_INPUT_BUDGET_CHARS``
and its answer by ``MAX_TOPICS_PER_EXTRACTION``. Until 2026-10-27 the extraction coped by *sampling*
an even spread of the document into that one call (``topic_tree.select_passages``), so a long PDF's
topics between the samples were never seen, and a document with more topics than one answer holds
lost the rest. That single call defined the largest input the product could honestly serve.

This module replaces the sample with a plan that reads everything:

- :func:`plan_windows` cuts the material into contiguous *windows*, in reading order, each within
  the budget. Every character of every chunk is in exactly one window (a chunk longer than a whole
  window is split across consecutive ones, each piece flagged ``excerpt``). Keywords are handed to
  the windows in batches the model can answer for.
- :func:`merge_window_drafts` joins the per-window answers into one draft: refs are namespaced per
  window, the same topic found in several windows (or a model topic that is one of the user's
  keywords) becomes one topic with the union of its evidence and keywords, front matter that teaches
  nothing (acknowledgements, a table of contents ...) is set aside *and reported*, a parent the
  model named but did not return is repaired to a root, and any cycle the merge could create is
  broken. The result still goes through ``topic_tree.validate_and_build``, which owns every rule
  about what may be persisted.

Each window has a ``fingerprint`` of exactly what the model is shown, so a retried extraction can
reuse a window it already read (the checkpoint lives on the job; see
``services.topic_extraction``). Nothing here reads configuration or performs I/O.
"""

from __future__ import annotations

import hashlib
import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from typing import Literal

from edutoon.domain.topic import SourcePassage, TopicDraft, TopicNodeDraft, TopicSeed

SeedPlacement = Literal["none", "every_window", "batched", "matched_after_merge"]
"""How the user's keywords reach the model:

- ``none``: there are no keywords;
- ``every_window``: few enough that every passage window is shown all of them, so each window can
  cite its own passages for any keyword;
- ``batched``: keywords only (no document) - the keywords are split into batches, one call each;
- ``matched_after_merge``: too many keywords to show each window all of them alongside a document.
  The windows read the document on its own, and each keyword is then given the evidence of the
  topics whose titles name it (:func:`merge_window_drafts`). A keyword nothing names keeps no
  evidence - and is still kept, as the user's own topic.
"""


@dataclass(frozen=True, slots=True)
class ExtractionWindow:
    """One model call's worth of input: some passages in reading order, some keywords, or both."""

    index: int
    passages: tuple[SourcePassage, ...]
    seeds: tuple[TopicSeed, ...]

    @property
    def chars(self) -> int:
        return sum(len(passage.text) for passage in self.passages)

    @property
    def page_from(self) -> int | None:
        pages = [p.page_from for p in self.passages if p.page_from is not None]
        return min(pages) if pages else None

    @property
    def page_to(self) -> int | None:
        pages = [p.page_to or p.page_from for p in self.passages if p.page_from is not None]
        return max((page for page in pages if page is not None), default=None)

    @property
    def fingerprint(self) -> str:
        """A digest of exactly what the window shows the model - which chunks, which part of each,
        their text, and which keywords - so a cached answer is reused only for identical input."""
        digest = hashlib.sha256()
        for passage in self.passages:
            digest.update(f"p|{passage.chunk_id}|{int(passage.excerpt)}|".encode())
            digest.update(passage.text.encode())
            digest.update(b"\x00")
        for seed in self.seeds:
            digest.update(f"s|{seed.ref}|{seed.title}\x00".encode())
        return digest.hexdigest()


@dataclass(frozen=True, slots=True)
class WindowPlan:
    """The whole plan, with the counts a job result reports.

    ``chars_used == chars_total`` always: nothing is sampled out. ``chunks_split`` counts chunks
    longer than one window, read across several."""

    windows: tuple[ExtractionWindow, ...]
    chunks_total: int
    chars_total: int
    chunks_split: int
    seed_placement: SeedPlacement

    @property
    def chars_used(self) -> int:
        return sum(window.chars for window in self.windows)

    @property
    def chunks_used(self) -> int:
        return len({p.chunk_id for window in self.windows for p in window.passages})


def _pieces(passage: SourcePassage, budget: int) -> list[SourcePassage]:
    """``passage`` cut into consecutive pieces of at most ``budget`` characters, at a word boundary
    where one is close; a passage that fits is returned as it is."""
    if len(passage.text) <= budget:
        return [passage]
    pieces: list[SourcePassage] = []
    text = passage.text
    while text:
        if len(text) <= budget:
            cut = len(text)
        else:
            cut = text.rfind(" ", budget // 2, budget)
            cut = budget if cut <= 0 else cut
        # Exact slices: the pieces put back together are the passage, character for character.
        piece, text = text[:cut], text[cut:]
        if piece:
            pieces.append(replace(passage, text=piece, excerpt=True))
    return pieces


def plan_windows(
    chunks: Sequence[SourcePassage],
    seeds: Sequence[TopicSeed],
    *,
    budget_chars: int,
    max_seeds_per_window: int,
) -> WindowPlan:
    """Plan an extraction that reads every chunk.

    Passages are packed into windows in reading order, each window holding as many whole chunks as
    fit in ``budget_chars``; a chunk longer than the budget is split across consecutive windows of
    its own. Deterministic: the same chunks, keywords and bounds always give the same plan.

    Keywords (``seeds``): with no material they are batched, ``max_seeds_per_window`` a call; with
    material, every window is shown all of them when there are at most ``max_seeds_per_window``,
    otherwise none (they are matched to the merged topics afterwards - see :data:`SeedPlacement`).
    """
    if budget_chars < 1:
        raise ValueError("budget_chars must be at least 1.")
    if max_seeds_per_window < 1:
        raise ValueError("max_seeds_per_window must be at least 1.")

    with_text = [chunk for chunk in chunks if chunk.text]
    chars_total = sum(len(chunk.text) for chunk in chunks)

    groups: list[list[SourcePassage]] = []
    current: list[SourcePassage] = []
    current_chars = 0
    split = 0
    for chunk in with_text:
        pieces = _pieces(chunk, budget_chars)
        if len(pieces) > 1:
            split += 1
        for piece in pieces:
            # A window shows each chunk at most once (the model cites it by id), so the next piece
            # of a split chunk always starts a new window.
            same_chunk = any(p.chunk_id == piece.chunk_id for p in current)
            if current and (same_chunk or current_chars + len(piece.text) > budget_chars):
                groups.append(current)
                current, current_chars = [], 0
            current.append(piece)
            current_chars += len(piece.text)
    if current:
        groups.append(current)

    seed_list = tuple(seeds)
    placement: SeedPlacement
    windows: list[ExtractionWindow] = []
    if not groups:
        placement = "batched" if seed_list else "none"
        for start in range(0, len(seed_list), max_seeds_per_window):
            windows.append(
                ExtractionWindow(
                    index=len(windows),
                    passages=(),
                    seeds=seed_list[start : start + max_seeds_per_window],
                )
            )
    else:
        if not seed_list:
            placement = "none"
        elif len(seed_list) <= max_seeds_per_window:
            placement = "every_window"
        else:
            placement = "matched_after_merge"
        shown = seed_list if placement == "every_window" else ()
        for group in groups:
            windows.append(ExtractionWindow(index=len(windows), passages=tuple(group), seeds=shown))

    return WindowPlan(
        windows=tuple(windows),
        chunks_total=len(chunks),
        chars_total=chars_total,
        chunks_split=split,
        seed_placement=placement,
    )


# --- titles ----------------------------------------------------------------------------------

_STOPWORDS = frozenset({"the", "a", "an", "of", "and", "in", "to", "for", "on", "with", "its"})
_LEADING_NUMBERING = re.compile(
    r"^(?:(?:chapter|unit|section|part|module|lesson|topic)\s+[\divxlc]+[a-z]?\b|[\d.]+)[\s:.)\-]*",
    re.IGNORECASE,
)


_BRACKETED = re.compile(r"\s*\(([^()]*)\)")


def _without_own_acronyms(text: str) -> str:
    """``text`` without a bracketed acronym that is just the initials of the words before it:
    "systematic investment plan (sip)" is "systematic investment plan" (regression, 2026-10-29: the
    user's keyword and the document's own heading became two topics). Other bracketed text stays."""

    def replace(match: re.Match[str]) -> str:
        acronym = re.sub(r"[^\w]", "", match.group(1))
        before = re.findall(r"[^\W_]+", text[: match.start()])
        if 2 <= len(acronym) <= len(before) and acronym.isalpha():
            initials = "".join(word[0] for word in before[-len(acronym) :])
            if initials == acronym:
                return ""
        return match.group(0)

    return _BRACKETED.sub(replace, text)


def title_key(title: str) -> str:
    """The key two titles for the same topic share: case, punctuation, leading numbering
    ("Chapter 3:", "2.1"), a few function words and a plural ``s`` do not count.
    ``"Chapter 2: The Risks of Investing"`` and ``"risk of investing"`` collide; titles that differ
    in a content word never do. Conservative on purpose: two genuinely different topics merged is
    worse than one topic listed twice."""
    text = unicodedata.normalize("NFKC", title).casefold().strip()
    text = _LEADING_NUMBERING.sub("", text)
    text = _without_own_acronyms(text)
    words = re.findall(r"[^\W_]+", text)
    kept = []
    for word in words:
        if word in _STOPWORDS:
            continue
        if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
            word = word[:-1]
        kept.append(word)
    return " ".join(kept)


# Pages that come with a document but teach nothing of its subject. Matched on the whole title key,
# never a word inside a longer title ("Index funds" and "Contents of a prospectus" are subjects).
_FRONT_MATTER_TITLES = (
    "Acknowledgements",
    "Acknowledgments",
    "Preface",
    "Foreword",
    "Table of Contents",
    "Contents",
    "Copyright",
    "Copyright Notice",
    "Disclaimer",
    "About the Author",
    "About the Authors",
    "About the Book",
    "About this Book",
    "About the Workbook",
    "About this Workbook",
    "Index",
    "Bibliography",
    "References",
    "List of Figures",
    "List of Tables",
    "List of Abbreviations",
    "Dedication",
)
_FRONT_MATTER_KEYS = frozenset(title_key(title) for title in _FRONT_MATTER_TITLES)


def is_front_matter(title: str) -> bool:
    """Whether a proposed topic is front or back matter that teaches nothing (acknowledgements,
    preface, table of contents, copyright, index, bibliography ...). A user's own keyword is never
    asked: what the user typed is always a topic."""
    key = title_key(title)
    return key in _FRONT_MATTER_KEYS or key.startswith("acknowledg")


# --- merging -------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class MergedDraft:
    """The windows' answers as one draft, and what the merge did to get there."""

    draft: TopicDraft
    duplicates_merged: int = 0
    front_matter: tuple[str, ...] = ()
    parents_repaired: int = 0
    seeds_matched: int = 0


@dataclass(slots=True)
class _Node:
    ref: str
    title: str
    parent: str | None
    summary: str | None
    keywords: list[str]
    evidence: list[str]
    seed_ref: str | None
    children_of_merged: list[str] = field(default_factory=list)


def _union(into: list[str], extra: Sequence[str]) -> None:
    seen = {item.casefold() for item in into}
    for item in extra:
        if item.casefold() not in seen:
            seen.add(item.casefold())
            into.append(item)


def merge_window_drafts(
    results: Sequence[tuple[int, TopicDraft]],
    *,
    seeds: Sequence[TopicSeed] = (),
    match_seeds: bool = False,
) -> MergedDraft:
    """Join per-window drafts (``(window index, draft)``, in window order) into one.

    - Refs become ``w<index>:<ref>`` so two windows' ``t1`` never collide; a ``parent_ref`` the
      window's own answer does not contain makes the topic a root (counted in
      ``parents_repaired``) rather than failing the whole extraction.
    - A topic whose ``seed_ref`` names a keyword, or whose title is the keyword's (by
      :func:`title_key`), *is* that keyword; every later copy of a topic with the same title key is
      merged into its first: evidence and keywords are unioned, a missing summary is filled, and
      the copy's own subtopics move under the survivor.
    - Front matter (:func:`is_front_matter`) proposed by the model is set aside and listed in
      ``front_matter``; its subtopics move up to its parent. A keyword is never set aside.
    - With ``match_seeds`` (keywords too many to show every window), a keyword no window returned
      takes the evidence of the merged topics whose title key contains the keyword's key.

    Deterministic; any parent cycle the merge creates is broken by making the later topic a root.
    """
    seed_by_ref = {seed.ref: seed for seed in seeds}
    seed_key_to_ref = {title_key(seed.title): seed.ref for seed in seeds}

    nodes: dict[str, _Node] = {}
    order: list[str] = []
    canonical: dict[str, str] = {}  # every namespaced ref -> the ref it ended up as
    by_key: dict[str, str] = {}  # title key -> surviving ref
    seed_holder: dict[str, str] = {}  # seed ref -> surviving ref
    front_matter: list[str] = []
    set_aside: dict[str, str | None] = {}  # namespaced ref of a front-matter topic -> its parent
    duplicates = 0
    repaired = 0

    for window_index, draft in results:
        local = {node.ref.strip() for node in draft.nodes}
        for node in draft.nodes:
            ref = f"w{window_index}:{node.ref.strip()}"
            parent_raw = (node.parent_ref or "").strip()
            parent: str | None = None
            if parent_raw:
                if parent_raw in local:
                    parent = f"w{window_index}:{parent_raw}"
                else:
                    repaired += 1
            seed_ref = (node.seed_ref or "").strip() or None
            if seed_ref is not None and seed_ref not in seed_by_ref:
                seed_ref = None
            key = title_key(node.title)
            if seed_ref is None and key in seed_key_to_ref:
                seed_ref = seed_key_to_ref[key]

            if seed_ref is None and is_front_matter(node.title):
                front_matter.append(node.title.strip())
                set_aside[ref] = parent
                continue

            survivor = seed_holder.get(seed_ref) if seed_ref is not None else by_key.get(key)
            if survivor is None and seed_ref is None and key:
                survivor = by_key.get(key)
            if survivor is not None:
                kept = nodes[survivor]
                _union(kept.evidence, node.evidence_chunk_ids)
                _union(kept.keywords, node.keywords)
                if not kept.summary and node.summary:
                    kept.summary = node.summary
                canonical[ref] = survivor
                duplicates += 1
                continue

            nodes[ref] = _Node(
                ref=ref,
                title=node.title,
                parent=None if seed_ref is not None else parent,
                summary=node.summary,
                keywords=list(node.keywords),
                evidence=list(node.evidence_chunk_ids),
                seed_ref=seed_ref,
            )
            order.append(ref)
            canonical[ref] = ref
            if key:
                by_key.setdefault(key, ref)
            if seed_ref is not None:
                seed_holder[seed_ref] = ref

    def resolve(ref: str | None) -> str | None:
        # A parent that was set aside as front matter hands its children to its own parent.
        seen: set[str] = set()
        while ref is not None and ref in set_aside and ref not in seen:
            seen.add(ref)
            ref = set_aside[ref]
        if ref is None:
            return None
        return canonical.get(ref)

    for ref in order:
        kept_node = nodes[ref]
        parent = resolve(kept_node.parent)
        kept_node.parent = None if parent == ref else parent

    # Break any cycle the merge made: walking up from a topic must never return to it.
    for ref in order:
        walk: list[str] = []
        current: str | None = ref
        while current is not None and current not in walk:
            walk.append(current)
            current = nodes[current].parent
        if current is not None:
            nodes[current].parent = None

    matched = 0
    if match_seeds:
        for seed in seeds:
            holder = seed_holder.get(seed.ref)
            key = title_key(seed.title)
            if not key:
                continue
            donors = [
                ref
                for ref in order
                if ref != holder
                and nodes[ref].seed_ref is None
                and key in title_key(nodes[ref].title)
            ]
            if not donors:
                continue
            if holder is None:
                holder = f"seed:{seed.ref}"
                nodes[holder] = _Node(
                    ref=holder,
                    title=seed.title,
                    parent=None,
                    summary=None,
                    keywords=[],
                    evidence=[],
                    seed_ref=seed.ref,
                )
                order.append(holder)
                seed_holder[seed.ref] = holder
            for donor in donors:
                _union(nodes[holder].evidence, nodes[donor].evidence)
            matched += 1

    merged = TopicDraft(
        nodes=tuple(
            TopicNodeDraft(
                ref=nodes[ref].ref,
                title=nodes[ref].title,
                parent_ref=nodes[ref].parent,
                summary=nodes[ref].summary,
                keywords=tuple(nodes[ref].keywords),
                evidence_chunk_ids=tuple(nodes[ref].evidence),
                seed_ref=nodes[ref].seed_ref,
            )
            for ref in order
        )
    )
    return MergedDraft(
        draft=merged,
        duplicates_merged=duplicates,
        front_matter=tuple(front_matter),
        parents_repaired=repaired,
        seeds_matched=matched,
    )


# --- checkpoints -------------------------------------------------------------------------------


def draft_to_json(draft: TopicDraft) -> list[dict[str, object]]:
    """A window's answer as plain JSON, for the job's checkpoint."""
    return [
        {
            "ref": node.ref,
            "title": node.title,
            "parent_ref": node.parent_ref,
            "summary": node.summary,
            "keywords": list(node.keywords),
            "evidence_chunk_ids": list(node.evidence_chunk_ids),
            "seed_ref": node.seed_ref,
        }
        for node in draft.nodes
    ]


def draft_from_json(raw: object) -> TopicDraft | None:
    """A checkpointed answer back as a draft, or ``None`` if it is not one (a checkpoint is a cache:
    anything unreadable is simply read again)."""
    if not isinstance(raw, list):
        return None
    nodes: list[TopicNodeDraft] = []
    for item in raw:
        if not isinstance(item, dict):
            return None
        ref, title = item.get("ref"), item.get("title")
        if not isinstance(ref, str) or not isinstance(title, str):
            return None
        parent = item.get("parent_ref")
        summary = item.get("summary")
        seed_ref = item.get("seed_ref")
        keywords = item.get("keywords") or []
        evidence = item.get("evidence_chunk_ids") or []
        if not isinstance(keywords, list) or not isinstance(evidence, list):
            return None
        nodes.append(
            TopicNodeDraft(
                ref=ref,
                title=title,
                parent_ref=parent if isinstance(parent, str) else None,
                summary=summary if isinstance(summary, str) else None,
                keywords=tuple(str(k) for k in keywords),
                evidence_chunk_ids=tuple(str(e) for e in evidence),
                seed_ref=seed_ref if isinstance(seed_ref, str) else None,
            )
        )
    return TopicDraft(nodes=tuple(nodes))
