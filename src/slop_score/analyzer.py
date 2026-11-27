"""Run detectors over a document and combine their sub-scores.

Scoring
-------
Each detector produces a sub-score ``s`` in ``[0, 1]`` and has a weight ``w``
in ``[0, 1]``. The overall score is a "noisy OR" of the weighted signals::

    score = 100 * (1 - prod(1 - w_i * s_i))

Properties that matter in practice:

* One strong signal can raise the score on its own, and several weak signals
  add up, but the total never exceeds 100.
* A detector with weight 0.6 can contribute at most 60 points alone.
* Disabling a detector never raises the score.

Per-detector contributions are reported by splitting the total in proportion
to ``-log(1 - w_i * s_i)``, which is exact for this formula: contributions
always sum to the overall score.
"""

from __future__ import annotations

import bisect
import math
from collections.abc import Iterable, Sequence

from .config import Config
from .detectors import Detector
from .models import DetectorResult, Finding, Report
from .text import Document

_MAX_SIGNAL = 0.999


def combine(signals: Sequence[tuple[float, float]]) -> tuple[float, list[float]]:
    """Combine ``(weight, subscore)`` pairs into a 0-100 score and contributions."""
    logs: list[float] = []
    for weight, subscore in signals:
        p = min(_MAX_SIGNAL, max(0.0, weight) * min(1.0, max(0.0, subscore)))
        logs.append(-math.log1p(-p))
    total_log = sum(logs)
    score = 100.0 * (1.0 - math.exp(-total_log))
    if total_log == 0:
        return 0.0, [0.0] * len(logs)
    return score, [score * part / total_log for part in logs]


def _is_allowed(finding: Finding, text: str, allow: set[str]) -> bool:
    """True if the finding's matched text is on the user's allow list.

    Matching is case-insensitive, ignores surrounding punctuation and treats
    any run of whitespace as a single space.
    """
    if not allow:
        return False
    excerpt = " ".join(finding.span.slice(text).lower().split()).strip(".,;:!?'\"*_ ")
    return excerpt in allow


def _resolve_overlaps(found: list[tuple[Detector, list[Finding]]]) -> None:
    """Drop lexical findings that overlap a finding from an earlier lexical detector.

    Claimed spans are kept as sorted, disjoint intervals so each check is a
    binary search. A linear scan made long documents quadratic.
    """
    starts: list[int] = []
    ends: list[int] = []

    def overlaps(start: int, end: int) -> bool:
        i = bisect.bisect_right(starts, start) - 1
        return any(0 <= j < len(starts) and starts[j] < end and start < ends[j] for j in (i, i + 1))

    for detector, findings in found:
        if not detector.lexical:
            continue
        kept = [f for f in findings if not overlaps(f.span.start, f.span.end)]
        merged: list[list[int]] = []
        for start, end in sorted(
            [*zip(starts, ends, strict=True), *((f.span.start, f.span.end) for f in kept)]
        ):
            if merged and start < merged[-1][1]:
                merged[-1][1] = max(merged[-1][1], end)
            else:
                merged.append([start, end])
        starts = [s for s, _ in merged]
        ends = [e for _, e in merged]
        findings[:] = kept


class Analyzer:
    """Holds configured detectors so many documents can be analysed cheaply."""

    def __init__(
        self,
        config: Config | None = None,
        *,
        detectors: Iterable[Detector] | None = None,
    ) -> None:
        self.config = config or Config()
        self.detectors: list[Detector] = (
            list(detectors) if detectors is not None else self.config.build_detectors()
        )

    def analyze(self, text: str, *, source: str | None = None) -> Report:
        doc = Document(text)
        found: list[tuple[Detector, list[Finding]]] = []
        for detector in self.detectors:
            findings = [
                f for f in detector.find(doc) if not _is_allowed(f, doc.text, self.config.allow)
            ]
            findings.sort(key=lambda f: (f.span.start, f.span.end))
            found.append((detector, findings))
        _resolve_overlaps(found)

        results: list[DetectorResult] = []
        for detector, findings in found:
            evaluation = detector.evaluate(doc, findings)
            results.append(
                DetectorResult(
                    detector=detector.id,
                    name=detector.name,
                    weight=detector.weight,
                    subscore=evaluation.subscore,
                    findings=evaluation.findings,
                    summary=evaluation.summary,
                )
            )
        score, contributions = combine([(r.weight, r.subscore) for r in results])
        for result, contribution in zip(results, contributions, strict=True):
            result.contribution = contribution
        return Report(
            score=score,
            text=doc.text,
            word_count=doc.word_count,
            sentence_count=len(doc.sentences),
            results=results,
            source=source,
        )


def analyze(text: str, config: Config | None = None, *, source: str | None = None) -> Report:
    """Score *text* with the given (or default) configuration."""
    return Analyzer(config).analyze(text, source=source)
