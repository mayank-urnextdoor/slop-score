"""Text preparation: masking non-prose regions and splitting into units.

Every detector works on a :class:`Document`. The document keeps the original
text untouched and builds a *masked* copy of identical length in which code,
URLs, front matter, HTML comments and explicitly suppressed regions are
replaced by spaces (newlines are kept). Because offsets line up exactly,
detectors can run regexes over the masked text and report spans that point
straight into the original.
"""

from __future__ import annotations

import itertools
import re
from dataclasses import dataclass
from functools import cached_property
from typing import Literal

from .models import Span

BlockKind = Literal["prose", "heading", "list_item", "quote", "table"]

_FENCE_RE = re.compile(r"^[ \t]{0,3}(`{3,}|~{3,})")
_FRONT_MATTER_RE = re.compile(r"\A---[ \t]*\n.*?\n(?:---|\.\.\.)[ \t]*(?:\n|\Z)", re.DOTALL)
_INLINE_CODE_RE = re.compile(r"(`+)(?!`).+?(?<!`)\1(?!`)", re.DOTALL)
_URL_RE = re.compile(r"\b(?:https?://|www\.)[^\s<>()\]]+")
_LINK_TARGET_RE = re.compile(r"\]\(([^)\s]*)(?:\s+\"[^\"]*\")?\)")
_AUTOLINK_RE = re.compile(r"<(?:https?://|mailto:)[^>\s]+>")
_HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
_SUPPRESS_RE = re.compile(
    r"<!--\s*slop-score:\s*off\s*-->.*?(?:<!--\s*slop-score:\s*on\s*-->|\Z)",
    re.DOTALL | re.IGNORECASE,
)

_HEADING_RE = re.compile(r"^[ \t]{0,3}#{1,6}[ \t]+")
_SETEXT_RE = re.compile(r"^[ \t]{0,3}(=+|-+)[ \t]*$")
_LIST_RE = re.compile(r"^[ \t]*(?:[-*+]|\d{1,3}[.)])[ \t]+")
_QUOTE_RE = re.compile(r"^[ \t]{0,3}>[ \t]?")
_TABLE_RE = re.compile(r"^[ \t]*\|")
_HR_RE = re.compile(r"^[ \t]{0,3}(?:[-*_][ \t]*){3,}$")

WORD_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9'’]*(?:-[A-Za-z0-9'’]+)*")

# Sentence boundary candidates: terminal punctuation, optional closing quotes or
# brackets, whitespace, then something that can start a sentence.
_BOUNDARY_RE = re.compile(r"[.!?]+[\"'”’)\]*_]*\s+(?=[\"'“‘(\[*_]*[A-Z0-9])")
_ABBREVIATIONS = frozenset(
    {
        "e.g", "i.e", "etc", "vs", "mr", "mrs", "ms", "dr", "prof", "sr", "jr",
        "st", "no", "fig", "approx", "cf", "al", "inc", "ltd", "co", "u.s",
    }
)  # fmt: skip


@dataclass(frozen=True, slots=True)
class Block:
    """A paragraph-level unit: a prose paragraph, a heading, a list item, etc."""

    span: Span
    kind: BlockKind


@dataclass(frozen=True, slots=True)
class Sentence:
    span: Span
    text: str
    word_count: int
    kind: BlockKind
    block_index: int
    first_in_block: bool


def mask_text(text: str) -> str:
    """Return a same-length copy of *text* with non-prose regions blanked out."""
    chars = list(text)

    def blank(start: int, end: int) -> None:
        for i in range(start, end):
            if chars[i] != "\n":
                chars[i] = " "

    # Suppressed regions first, then any remaining comments.
    for m in _SUPPRESS_RE.finditer(text):
        blank(m.start(), m.end())
    for m in _HTML_COMMENT_RE.finditer(text):
        blank(m.start(), m.end())

    m = _FRONT_MATTER_RE.match(text)
    if m:
        blank(m.start(), m.end())

    # Fenced code blocks (line based so that offsets stay exact).
    offset = 0
    fence: str | None = None
    fence_start = 0
    for line in text.splitlines(keepends=True):
        fm = _FENCE_RE.match(line)
        if fence is None and fm:
            fence = fm.group(1)
            fence_start = offset
        elif (
            fence is not None
            and fm
            and fm.group(1)[0] == fence[0]
            and len(fm.group(1)) >= len(fence)
        ):
            blank(fence_start, offset + len(line))
            fence = None
        offset += len(line)
    if fence is not None:  # unterminated fence runs to the end of the document
        blank(fence_start, len(text))

    current = "".join(chars)
    for pattern in (_INLINE_CODE_RE, _AUTOLINK_RE, _URL_RE):
        for m in pattern.finditer(current):
            blank(m.start(), m.end())
        current = "".join(chars)
    for m in _LINK_TARGET_RE.finditer(current):
        blank(m.start(1), m.end(1))
    return "".join(chars)


def _classify(line: str) -> BlockKind:
    if _HEADING_RE.match(line):
        return "heading"
    if _TABLE_RE.match(line):
        return "table"
    if _LIST_RE.match(line):
        return "list_item"
    if _QUOTE_RE.match(line):
        return "quote"
    return "prose"


def split_blocks(masked: str) -> list[Block]:
    """Split masked text into paragraph-level blocks.

    Headings, list items and table rows each become their own block, because
    they are not part of a flowing paragraph. Consecutive prose lines are
    joined into one block.
    """
    blocks: list[Block] = []
    offset = 0
    cur_start: int | None = None
    cur_end = 0
    cur_kind: BlockKind = "prose"

    def flush() -> None:
        nonlocal cur_start
        if cur_start is not None:
            blocks.append(Block(Span(cur_start, cur_end), cur_kind))
        cur_start = None

    for raw in masked.splitlines(keepends=True):
        line = raw.rstrip("\r\n")
        start, end = offset, offset + len(line)
        offset += len(raw)
        if not line.strip() or _HR_RE.match(line):
            flush()
            continue
        if _SETEXT_RE.match(line) and cur_start is not None and cur_kind == "prose":
            cur_kind = "heading"
            flush()
            continue
        kind = _classify(line)
        if kind in ("heading", "list_item", "table"):
            flush()
            if kind == "heading":
                blocks.append(Block(Span(start, end), "heading"))
            else:
                cur_start, cur_end, cur_kind = start, end, kind
                if kind == "table":
                    flush()
            continue
        if cur_start is not None and (cur_kind == kind or cur_kind == "list_item"):
            # Continuation line of the current paragraph or list item.
            cur_end = end
            continue
        flush()
        cur_start, cur_end, cur_kind = start, end, kind
    flush()
    return blocks


def _content_start(masked: str, block: Block) -> int:
    """Offset where the block's actual words begin (after markers like '- ' or '#')."""
    line = masked[block.span.start : block.span.end]
    for pattern in (_HEADING_RE, _LIST_RE, _QUOTE_RE):
        m = pattern.match(line)
        if m:
            return block.span.start + m.end()
    return block.span.start + (len(line) - len(line.lstrip()))


def split_sentences(masked: str, blocks: list[Block]) -> list[Sentence]:
    sentences: list[Sentence] = []
    for index, block in enumerate(blocks):
        if block.kind == "table":
            continue
        start = _content_start(masked, block)
        end = block.span.end
        cut_points: list[int] = []
        segment = masked[start:end]
        for m in _BOUNDARY_RE.finditer(segment):
            before = segment[: m.start() + 1]
            token = re.search(r"([A-Za-z.]+)\.$", before)
            if token and token.group(1).lower().rstrip(".") in _ABBREVIATIONS:
                continue
            cut_points.append(start + m.end())
        bounds = [start, *cut_points, end]
        first = True
        for a, b in itertools.pairwise(bounds):
            raw = masked[a:b]
            stripped = raw.strip()
            if not stripped:
                continue
            lead = len(raw) - len(raw.lstrip())
            s_start = a + lead
            s_end = s_start + len(stripped)
            words = len(WORD_RE.findall(stripped))
            if words == 0:
                continue
            sentences.append(
                Sentence(
                    span=Span(s_start, s_end),
                    text=stripped,
                    word_count=words,
                    kind=block.kind,
                    block_index=index,
                    first_in_block=first,
                )
            )
            first = False
    return sentences


class Document:
    """A piece of text prepared for analysis."""

    def __init__(self, text: str) -> None:
        self.text = text.replace("\r\n", "\n") if "\r\n" in text else text

    @cached_property
    def masked(self) -> str:
        return mask_text(self.text)

    @cached_property
    def blocks(self) -> list[Block]:
        return split_blocks(self.masked)

    @cached_property
    def sentences(self) -> list[Sentence]:
        return split_sentences(self.masked, self.blocks)

    @cached_property
    def words(self) -> list[re.Match[str]]:
        return list(WORD_RE.finditer(self.masked))

    @property
    def word_count(self) -> int:
        return len(self.words)

    def per_100_words(self, amount: float, *, floor: int = 50) -> float:
        """Normalise *amount* to a rate per 100 words.

        Very short texts use *floor* as the denominator so that a single hit in
        a ten-word snippet does not explode into an absurd rate.
        """
        return 100.0 * amount / max(self.word_count, floor)
