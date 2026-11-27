"""Lexical detectors: stock phrases, telltale vocabulary, filler transitions, framing."""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from typing import Any, ClassVar

from .. import lexicon
from ..models import Finding
from ..text import Document, Sentence
from .base import Detector, Evaluation, PatternSet, compile_patterns, saturate


def _with_extra(builtin: list[lexicon.Entry], extra: list[Any]) -> PatternSet:
    # User patterns go first so they win when they overlap a built-in one.
    return PatternSet(compile_patterns(extra) + compile_patterns(builtin))


def _quote(text: str) -> str:
    return " ".join(text.split())


class _LexiconDetector(Detector):
    """Shared logic for detectors driven by a list of patterns."""

    lexical = True
    builtin: ClassVar[list[lexicon.Entry]] = []
    message_template: ClassVar[str] = "'{match}'"
    default_options: ClassVar[dict[str, Any]] = {"extra": []}

    def __init__(self, *, weight: float | None = None, **options: Any) -> None:
        super().__init__(weight=weight, **options)
        self.patterns = _with_extra(self.builtin, self.options["extra"])

    def find(self, doc: Document) -> Iterable[Finding]:
        for pattern, start, end in self.patterns.finditer(doc.masked):
            matched = _quote(doc.text[start:end])
            yield self.finding(
                start,
                end,
                self.message_template.format(match=matched),
                pattern.suggestion,
                pattern.weight,
            )


class StockPhraseDetector(_LexiconDetector):
    id = "stock-phrases"
    name = "Stock phrases"
    description = "Set phrases that carry no information, such as 'it's important to note'."
    default_weight = 0.7
    rate_scale = 2.0
    builtin = lexicon.STOCK_PHRASES
    message_template = "Stock phrase: '{match}'"


class VocabularyDetector(_LexiconDetector):
    id = "llm-vocabulary"
    name = "LLM vocabulary"
    description = "Words that generated text overuses, such as 'delve', 'tapestry', 'leverage'."
    default_weight = 0.6
    rate_scale = 2.5
    builtin = lexicon.LLM_VOCABULARY
    message_template = "Overused word: '{match}'"


class TransitionDetector(Detector):
    id = "transitions"
    name = "Filler transitions"
    description = "Sentence-initial connectives like 'Moreover,' and 'Additionally,'."
    default_weight = 0.4
    lexical = True
    rate_scale = 1.5
    default_options: ClassVar[dict[str, Any]] = {"extra": []}

    def __init__(self, *, weight: float | None = None, **options: Any) -> None:
        super().__init__(weight=weight, **options)
        self.patterns = _with_extra(lexicon.FILLER_TRANSITIONS, self.options["extra"])

    def find(self, doc: Document) -> Iterable[Finding]:
        for sentence in doc.sentences:
            hit = self.patterns.match(doc.masked, _leading(doc, sentence), sentence.span.end)
            if hit is None:
                continue
            pattern, start, end = hit
            after = doc.masked[end : end + 1]
            if after not in (",", ""):
                continue  # "Thus far" or "Overall performance" is not a transition
            yield self.finding(
                start,
                end + (1 if after == "," else 0),
                f"Filler transition: '{doc.text[start:end]},'",
                pattern.suggestion,
                pattern.weight,
            )


def _leading(doc: Document, sentence: Sentence) -> int:
    """Offset of the first word in *sentence*, skipping markup like '**' or quotes."""
    pos = sentence.span.start
    while pos < sentence.span.end and doc.masked[pos] in "*_\"'“‘([ ":
        pos += 1
    return pos


class FramingDetector(Detector):
    id = "framing"
    name = "Generic openers and closers"
    description = (
        "Formulaic openings ('In today's fast-paced world'), recap closers ('In conclusion') "
        "and chat sign-offs ('I hope this helps')."
    )
    default_weight = 0.6
    lexical = True
    default_options: ClassVar[dict[str, Any]] = {"closing_blocks": 2}

    def __init__(self, *, weight: float | None = None, **options: Any) -> None:
        super().__init__(weight=weight, **options)
        self.openers = PatternSet(compile_patterns(lexicon.OPENERS))
        self.closers = PatternSet(compile_patterns(lexicon.CLOSERS))
        self.sign_offs = PatternSet(compile_patterns(lexicon.SIGN_OFFS))

    def find(self, doc: Document) -> Iterable[Finding]:
        prose_blocks = sorted(
            {s.block_index for s in doc.sentences if s.kind in ("prose", "list_item", "quote")}
        )
        closing = (
            set(prose_blocks[-int(self.options["closing_blocks"]) :]) if prose_blocks else set()
        )
        for sentence in doc.sentences:
            if sentence.kind == "heading":
                continue
            head = _leading(doc, sentence)
            if sentence.first_in_block:
                yield from self._match_at(doc, head, sentence, self.openers, "Generic opener")
            if sentence.block_index in closing:
                yield from self._match_at(doc, head, sentence, self.closers, "Recap closer")
        for pattern, start, end in self.sign_offs.finditer(doc.masked):
            yield self.finding(
                start,
                end,
                f"Chat sign-off: '{_quote(doc.text[start:end])}'",
                pattern.suggestion,
                pattern.weight,
            )

    def _match_at(
        self,
        doc: Document,
        head: int,
        sentence: Sentence,
        patterns: PatternSet,
        label: str,
    ) -> Iterator[Finding]:
        hit = patterns.match(doc.masked, head, sentence.span.end)
        if hit is not None:
            pattern, start, end = hit
            yield self.finding(
                start,
                end,
                f"{label}: '{_quote(doc.text[start:end])}'",
                pattern.suggestion,
                pattern.weight,
            )

    def evaluate(self, doc: Document, findings: list[Finding]) -> Evaluation:
        # Framing is a property of the document's shape, not its length, so
        # this score is not normalised by word count.
        if not findings:
            return Evaluation(0.0, "no formulaic openers or closers")
        total = sum(f.weight for f in findings)
        return Evaluation(saturate(total, 1.5), f"{len(findings)} formulaic frame(s)", findings)
