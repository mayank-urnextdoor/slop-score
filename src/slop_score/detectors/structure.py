"""Structural detectors: sentence rhythm and markdown decoration."""

from __future__ import annotations

import re
import statistics
from collections.abc import Iterable
from typing import Any, ClassVar

from ..models import Finding
from ..text import Document, Sentence
from .base import ConfigError, Detector, Evaluation, saturate


def _cv(values: list[int]) -> float:
    """Coefficient of variation (stdev / mean)."""
    mean = statistics.fmean(values)
    return statistics.pstdev(values) / mean if mean else 0.0


class BurstinessDetector(Detector):
    """Flags runs of sentences whose lengths barely vary.

    People mix short and long sentences. Generated prose often settles into a
    steady 15 to 25 words per sentence. We slide a window over consecutive
    prose sentences and flag windows whose coefficient of variation (stdev of
    sentence length divided by mean) is below ``min_variation``.
    """

    id = "burstiness"
    name = "Uniform sentence length"
    description = "Runs of sentences with nearly identical length (low burstiness)."
    default_weight = 0.35
    default_options: ClassVar[dict[str, Any]] = {
        "window": 5,
        "min_variation": 0.18,
        "min_sentence_words": 4,
        "min_sentences": 6,
    }

    def __init__(self, *, weight: float | None = None, **options: Any) -> None:
        super().__init__(weight=weight, **options)
        if self.options["window"] < 2:
            raise ConfigError("option 'window' for detector 'burstiness' must be at least 2")

    def _runs(self, doc: Document) -> list[list[Sentence]]:
        """Group prose sentences into runs, split by headings, lists and tables.

        Paragraph breaks between prose paragraphs do not split a run. Very
        short sentences ("It didn't.") are left out of the length statistics.
        """
        min_words = int(self.options["min_sentence_words"])
        runs: list[list[Sentence]] = [[]]
        for s in doc.sentences:
            if s.kind not in ("prose", "quote"):
                if runs[-1]:
                    runs.append([])
                continue
            if s.word_count >= min_words:
                runs[-1].append(s)
        return [r for r in runs if r]

    def _eligible(self, doc: Document) -> list[Sentence]:
        return [s for run in self._runs(doc) for s in run]

    def find(self, doc: Document) -> Iterable[Finding]:
        if len(self._eligible(doc)) < int(self.options["min_sentences"]):
            return
        for run in self._runs(doc):
            yield from self._find_in_run(run)

    def _find_in_run(self, sentences: list[Sentence]) -> Iterable[Finding]:
        window = int(self.options["window"])
        threshold = float(self.options["min_variation"])
        if len(sentences) < window:
            return
        flagged = [False] * len(sentences)
        for i in range(len(sentences) - window + 1):
            lengths = [s.word_count for s in sentences[i : i + window]]
            if _cv(lengths) < threshold:
                for j in range(i, i + window):
                    flagged[j] = True
        # Merge flagged sentences into runs and emit one finding per run.
        i = 0
        while i < len(sentences):
            if not flagged[i]:
                i += 1
                continue
            j = i
            while j + 1 < len(sentences) and flagged[j + 1]:
                j += 1
            run = sentences[i : j + 1]
            lengths = [s.word_count for s in run]
            yield self.finding(
                run[0].span.start,
                run[-1].span.end,
                f"{len(run)} sentences in a row with similar length "
                f"({min(lengths)}-{max(lengths)} words, variation {_cv(lengths):.2f})",
                "Vary the rhythm: merge two sentences, or cut one down to a few words.",
                float(len(run)),
            )
            i = j + 1

    def evaluate(self, doc: Document, findings: list[Finding]) -> Evaluation:
        sentences = self._eligible(doc)
        if len(sentences) < int(self.options["min_sentences"]):
            return Evaluation(0.0, f"too few sentences to judge ({len(sentences)})")
        overall = _cv([s.word_count for s in sentences])
        covered = sum(f.weight for f in findings) / len(sentences)
        summary = f"{covered:.0%} of sentences in uniform runs, overall variation {overall:.2f}"
        return Evaluation(min(1.0, covered), summary, findings)


_EMOJI_RE = re.compile("[\U0001f300-\U0001faff\U00002600-\U000027bf\U0001f000-\U0001f2ff⭐✅❌✨]")
_BOLD_RE = re.compile(r"(\*\*|__)(?=\S)(.+?)(?<=\S)\1")
_LIST_MARKER_RE = re.compile(r"[ \t]*(?:[-*+]|\d{1,3}[.)])[ \t]+")
_HEADING_MARKER_RE = re.compile(r"[ \t]{0,3}#{1,6}[ \t]+")
_BOLD_LEAD_RE = re.compile(r"(\*\*|__)[^*_\n]{1,60}?:?\1:?")


class MarkdownDecorationDetector(Detector):
    id = "markdown"
    name = "Markdown decoration"
    description = "Heavy bolding, emoji-led bullets and headings, and '**Label:**' bullet lists."
    default_weight = 0.4
    default_options: ClassVar[dict[str, Any]] = {
        "max_bold_per_100_words": 2.0,
        "min_bold_lead_items": 3,
        "min_emoji_markers": 2,
    }

    def find(self, doc: Document) -> Iterable[Finding]:
        masked = doc.masked
        bolds = list(_BOLD_RE.finditer(masked))
        bold_rate = doc.per_100_words(len(bolds))
        if bold_rate > float(self.options["max_bold_per_100_words"]):
            for m in bolds:
                yield self.finding(
                    m.start(),
                    m.end(),
                    f"Bold text ({bold_rate:.1f} bold spans per 100 words)",
                    "Bold only the one thing a skimming reader must not miss.",
                    0.5,
                )

        emoji_hits: list[Finding] = []
        bold_leads: list[Finding] = []
        list_items = 0
        for block in doc.blocks:
            line = masked[block.span.start : block.span.end]
            if block.kind == "list_item":
                list_items += 1
                marker = _LIST_MARKER_RE.match(line)
            elif block.kind == "heading":
                marker = _HEADING_MARKER_RE.match(line)
            else:
                continue
            content_start = marker.end() if marker else 0
            rest = line[content_start:]
            em = _EMOJI_RE.match(rest)
            if em:
                pos = block.span.start + content_start
                emoji_hits.append(
                    self.finding(
                        pos,
                        pos + em.end(),
                        f"Emoji used as a {'bullet' if block.kind == 'list_item' else 'heading'}"
                        " marker",
                        "Drop decorative emoji; let the words carry the structure.",
                    )
                )
            if block.kind == "list_item":
                bl = _BOLD_LEAD_RE.match(rest)
                if bl:
                    pos = block.span.start + content_start
                    bold_leads.append(
                        self.finding(
                            pos,
                            pos + bl.end(),
                            "Bullet starts with a bold label",
                            "If every bullet has a bold label, try a short paragraph or a table.",
                            0.5,
                        )
                    )
        if len(emoji_hits) >= int(self.options["min_emoji_markers"]):
            yield from emoji_hits
        min_leads = int(self.options["min_bold_lead_items"])
        if len(bold_leads) >= min_leads and len(bold_leads) >= 0.5 * list_items:
            yield from bold_leads

    def evaluate(self, doc: Document, findings: list[Finding]) -> Evaluation:
        if not findings:
            return Evaluation(0.0, "no heavy decoration")
        total = sum(f.weight for f in findings)
        return Evaluation(saturate(total, 4.0), f"{len(findings)} decorated element(s)", findings)
