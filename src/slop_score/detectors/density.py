"""Rate-based detectors: hedging, dash overuse, and rule-of-three lists.

A single hedge or em dash is ordinary writing. These detectors only report
findings once the rate across the document passes a threshold, and the
sub-score grows with the excess over that threshold.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Any, ClassVar

from .. import lexicon
from ..models import Finding
from ..text import Document
from .base import Detector, Evaluation, PatternSet, compile_patterns, saturate


class _ThresholdDetector(Detector):
    """Reports findings only when weighted hits per 100 words exceed a threshold."""

    default_options: ClassVar[dict[str, Any]] = {"max_per_100_words": 1.0}
    unit: ClassVar[str] = "hits"

    def evaluate(self, doc: Document, findings: list[Finding]) -> Evaluation:
        threshold = float(self.options["max_per_100_words"])
        rate = doc.per_100_words(sum(f.weight for f in findings))
        summary = f"{rate:.1f} {self.unit} per 100 words (threshold {threshold:g})"
        if rate <= threshold:
            return Evaluation(0.0, summary)
        return Evaluation(saturate(rate - threshold, self.rate_scale), summary, findings)


class HedgingDetector(_ThresholdDetector):
    id = "hedging"
    name = "Hedging density"
    description = "Too many qualifiers ('might', 'arguably', 'to some extent') per 100 words."
    default_weight = 0.35
    rate_scale = 2.0
    unit = "hedges"
    lexical = True
    default_options: ClassVar[dict[str, Any]] = {"max_per_100_words": 2.0, "extra": []}

    def __init__(self, *, weight: float | None = None, **options: Any) -> None:
        super().__init__(weight=weight, **options)
        # Multi-word hedges ("could potentially") come first in the lexicon, so
        # they claim their span before the single words inside them.
        self.patterns = PatternSet(
            compile_patterns(self.options["extra"]) + compile_patterns(lexicon.HEDGES)
        )

    def find(self, doc: Document) -> Iterable[Finding]:
        for pattern, start, end in self.patterns.finditer(doc.masked):
            word = " ".join(doc.text[start:end].split())
            stacked = pattern.weight >= 2.0
            yield self.finding(
                start,
                end,
                f"Stacked hedge: '{word}'" if stacked else f"Hedge: '{word}'",
                "Pick one qualifier, or commit to the claim."
                if stacked
                else "Commit to the claim, or say what the uncertainty depends on.",
                pattern.weight,
            )


class EmDashDetector(_ThresholdDetector):
    id = "em-dash"
    name = "Dash overuse"
    description = "Em dashes (and '--' or spaced en dashes) used as all-purpose punctuation."
    default_weight = 0.35
    rate_scale = 1.0
    unit = "dashes"
    default_options: ClassVar[dict[str, Any]] = {"max_per_100_words": 0.8}

    # A dash only counts as a connector when there is text on both sides. A
    # lone dash, such as an empty-cell placeholder in a table ("| — |"), is
    # not one, and neither is a command-line flag in prose ("the --json
    # flag"), so "--" needs the same spacing on both sides. Optional single
    # spaces only: masked code blocks become long runs of spaces, and a
    # leading \s* would make the scan quadratic on them.
    _DASH_RE = re.compile(r"(?<=[^\s|]) ?— ?(?=[^\s|])|(?<=\w) – (?=\w)|(?<=\w)(?: -- |--)(?=\w)")

    def find(self, doc: Document) -> Iterable[Finding]:
        for m in self._DASH_RE.finditer(doc.masked):
            yield self.finding(
                m.start(),
                m.end(),
                "Dash used as a connector",
                "Use a comma, a colon, parentheses, or split the sentence.",
            )


class RuleOfThreeDetector(_ThresholdDetector):
    """Flags three-item lists once they become a habit.

    Triplets are normal in prose; we only report them when there are at least
    ``min_count`` and they exceed ``max_per_100_words``.
    """

    id = "rule-of-three"
    name = "Rule-of-three lists"
    description = "Reflexive triplets like 'fast, reliable, and scalable'."
    default_weight = 0.3
    rate_scale = 1.0
    unit = "triplets"
    default_options: ClassVar[dict[str, Any]] = {"max_per_100_words": 1.0, "min_count": 2}

    _ITEM = r"[A-Za-z][\w'’-]*(?: [A-Za-z][\w'’-]*){0,2}"
    _TRIPLET_RE = re.compile(rf"({_ITEM}), ({_ITEM}),? (?:and|or) ({_ITEM})(?=[\s.,;:!?)]|$)")

    def find(self, doc: Document) -> Iterable[Finding]:
        for sentence in doc.sentences:
            if sentence.kind in ("heading", "table"):
                continue
            segment = doc.masked[sentence.span.start : sentence.span.end]
            for m in self._TRIPLET_RE.finditer(segment):
                before = segment[: m.start()].rstrip()
                if before.endswith(","):
                    continue  # part of a longer list; four items are not a triplet
                # Items in a real triplet are parallel, so trim the first item to
                # the length of the second ("It is fast, reliable, and scalable"
                # starts at "fast", not at "It").
                first_words = m.group(1).split()
                keep = len(m.group(2).split())
                skipped = " ".join(first_words[:-keep]) if len(first_words) > keep else ""
                offset = len(skipped) + 1 if skipped else 0
                start = sentence.span.start + m.start() + offset
                end = sentence.span.start + m.end()
                yield self.finding(
                    start,
                    end,
                    "Three-item list",
                    "Check that all three items earn their place; two or four is fine too.",
                )

    def evaluate(self, doc: Document, findings: list[Finding]) -> Evaluation:
        if len(findings) < int(self.options["min_count"]):
            rate = doc.per_100_words(len(findings))
            return Evaluation(0.0, f"{len(findings)} triplet(s), {rate:.1f} per 100 words")
        return super().evaluate(doc, findings)
