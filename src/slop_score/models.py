"""Plain data types shared by detectors, scoring, and reporting."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True, slots=True)
class Span:
    """A half-open character range ``[start, end)`` into the analysed text."""

    start: int
    end: int

    def __post_init__(self) -> None:
        if self.start < 0 or self.end < self.start:
            raise ValueError(f"invalid span [{self.start}, {self.end})")

    def __len__(self) -> int:
        return self.end - self.start

    def slice(self, text: str) -> str:
        return text[self.start : self.end]


@dataclass(frozen=True, slots=True)
class Finding:
    """One thing a detector noticed, with an explanation and a way to fix it.

    ``weight`` expresses how strongly this single finding counts as evidence.
    Detectors use it when turning their findings into a sub-score, so a mild
    word like "robust" can count for less than "delve into the tapestry".
    """

    detector: str
    span: Span
    message: str
    suggestion: str = ""
    weight: float = 1.0

    def to_dict(self, text: str | None = None) -> dict[str, Any]:
        data: dict[str, Any] = {
            "detector": self.detector,
            "start": self.span.start,
            "end": self.span.end,
            "message": self.message,
            "suggestion": self.suggestion,
            "weight": self.weight,
        }
        if text is not None:
            line, col = line_col(text, self.span.start)
            data["line"] = line
            data["column"] = col
            data["excerpt"] = self.span.slice(text)
        return data


@dataclass(slots=True)
class DetectorResult:
    """Output of one detector run.

    ``subscore`` is in ``[0, 1]``: 0 means the detector saw nothing worth
    flagging, 1 means its signal is saturated. ``summary`` is a one-line
    explanation of the sub-score, such as a measured rate against a threshold.
    """

    detector: str
    name: str
    weight: float
    subscore: float
    findings: list[Finding] = field(default_factory=list)
    summary: str = ""
    contribution: float = 0.0

    def to_dict(self, text: str | None = None) -> dict[str, Any]:
        return {
            "detector": self.detector,
            "name": self.name,
            "weight": round(self.weight, 4),
            "subscore": round(self.subscore, 4),
            "contribution": round(self.contribution, 2),
            "summary": self.summary,
            "findings": [f.to_dict(text) for f in self.findings],
        }


@dataclass(slots=True)
class Report:
    """The full result of analysing a document."""

    score: float
    text: str
    word_count: int
    sentence_count: int
    results: list[DetectorResult]
    source: str | None = None

    @property
    def findings(self) -> list[Finding]:
        """All findings across detectors, in document order."""
        items = [f for r in self.results for f in r.findings]
        return sorted(items, key=lambda f: (f.span.start, f.span.end, f.detector))

    @property
    def label(self) -> str:
        return score_label(self.score)

    def result_for(self, detector_id: str) -> DetectorResult | None:
        return next((r for r in self.results if r.detector == detector_id), None)

    def to_dict(self) -> dict[str, Any]:
        return {
            "source": self.source,
            "score": round(self.score, 1),
            "label": self.label,
            "word_count": self.word_count,
            "sentence_count": self.sentence_count,
            "detectors": [r.to_dict(self.text) for r in self.results],
        }


def score_label(score: float) -> str:
    """Human-readable band for a 0-100 score."""
    if score < 15:
        return "clean"
    if score < 35:
        return "mild"
    if score < 60:
        return "noticeable"
    return "heavy"


def line_col(text: str, offset: int) -> tuple[int, int]:
    """Convert a character offset into 1-based ``(line, column)``."""
    offset = max(0, min(offset, len(text)))
    line = text.count("\n", 0, offset) + 1
    last_nl = text.rfind("\n", 0, offset)
    return line, offset - last_nl
