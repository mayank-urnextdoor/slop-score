"""The detector interface.

A detector has two jobs, split into two methods so the analyzer can sit in
between them:

1. :meth:`Detector.find` yields candidate :class:`Finding` objects.
2. :meth:`Detector.evaluate` turns the surviving findings into a sub-score in
   ``[0, 1]`` plus a one-line summary. It may also drop findings, for example
   when a rate-based detector stays under its threshold.

Between the two steps the analyzer removes findings that match the user's
allow list and resolves overlaps between lexical detectors, so a phrase is
never penalised twice.
"""

from __future__ import annotations

import math
import re
from abc import ABC, abstractmethod
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, field
from typing import Any, ClassVar

from ..models import Finding, Span
from ..text import Document


class ConfigError(ValueError):
    """Raised for invalid configuration (unknown options, bad types, ...)."""


@dataclass(slots=True)
class Evaluation:
    subscore: float
    summary: str
    findings: list[Finding] = field(default_factory=list)


def saturate(x: float, scale: float) -> float:
    """Map ``x >= 0`` smoothly onto ``[0, 1)``; ``x == scale`` gives about 0.63."""
    if x <= 0 or scale <= 0:
        return 0.0
    return 1.0 - math.exp(-x / scale)


@dataclass(frozen=True, slots=True)
class Pattern:
    """A lexicon entry: regex source plus the advice attached to it."""

    source: str
    suggestion: str
    weight: float = 1.0


# Matches must start and end on a word boundary, and hyphenated compounds
# ("non-robust") do not count as the bare word.
_BOUNDED = r"\b(?<!-)(?:{})(?![\w-])"


def compile_patterns(
    entries: Iterable[tuple[str, str, float] | Mapping[str, Any]],
) -> list[Pattern]:
    """Validate ``(regex, suggestion, weight)`` tuples or config mappings.

    Config mappings take ``pattern``, and optionally ``suggestion``,
    ``weight`` and ``regex``. Without ``regex = true`` the pattern is a plain
    phrase in which any whitespace matches any run of whitespace.
    """
    compiled: list[Pattern] = []
    for entry in entries:
        if isinstance(entry, Mapping):
            try:
                source = str(entry["pattern"])
            except KeyError as exc:
                raise ConfigError(f"phrase entry is missing 'pattern': {dict(entry)!r}") from exc
            suggestion = str(entry.get("suggestion", ""))
            weight = float(entry.get("weight", 1.0))
            if not entry.get("regex", False):
                source = r"\s+".join(re.escape(part) for part in source.split())
        else:
            source, suggestion, weight = entry
        try:
            re.compile(_BOUNDED.format(source), re.IGNORECASE)
        except re.error as exc:
            raise ConfigError(f"invalid pattern {source!r}: {exc}") from exc
        compiled.append(Pattern(source, suggestion, weight))
    return compiled


class PatternSet:
    """Many patterns compiled into one alternation, so a document is scanned once.

    Scanning with one combined regex is an order of magnitude faster than
    running each pattern separately. When several patterns could match at the
    same position, the one listed first wins, so put longer or more specific
    patterns ("could potentially") before the shorter ones they contain.
    Matches never overlap.
    """

    def __init__(self, patterns: Iterable[Pattern]) -> None:
        self.patterns = list(patterns)
        if self.patterns:
            alternation = "|".join(f"(?P<p{i}>{p.source})" for i, p in enumerate(self.patterns))
            self._regex: re.Pattern[str] | None = re.compile(
                _BOUNDED.format(alternation), re.IGNORECASE
            )
        else:
            self._regex = None

    def _pattern_for(self, m: re.Match[str]) -> Pattern:
        name = m.lastgroup
        if name is None or not name.startswith("p"):
            name = next(k for k, v in m.groupdict().items() if v is not None)
        return self.patterns[int(name[1:])]

    def finditer(self, text: str) -> Iterator[tuple[Pattern, int, int]]:
        if self._regex is None:
            return
        for m in self._regex.finditer(text):
            if m.end() > m.start():
                yield self._pattern_for(m), m.start(), m.end()

    def match(self, text: str, pos: int, endpos: int) -> tuple[Pattern, int, int] | None:
        """Match at exactly *pos*, or return ``None``."""
        if self._regex is None:
            return None
        m = self._regex.match(text, pos, endpos)
        if m is None or m.end() == m.start():
            return None
        return self._pattern_for(m), m.start(), m.end()


class Detector(ABC):
    """Base class for all detectors.

    Subclasses set the class attributes and implement :meth:`find`. Options
    declared in ``default_options`` can be overridden from configuration;
    unknown option names raise :class:`ConfigError` so typos do not pass
    silently.
    """

    id: ClassVar[str]
    name: ClassVar[str]
    description: ClassVar[str]
    default_weight: ClassVar[float] = 0.5
    default_options: ClassVar[dict[str, Any]] = {}
    #: Lexical detectors flag specific words or phrases. When two lexical
    #: findings overlap, only the one from the earlier detector is kept.
    lexical: ClassVar[bool] = False
    #: Default ``scale`` for the rate-based evaluation (weighted hits per
    #: 100 words that maps to a sub-score of about 0.63).
    rate_scale: ClassVar[float] = 2.0

    def __init__(self, *, weight: float | None = None, **options: Any) -> None:
        unknown = set(options) - set(self.default_options)
        if unknown:
            known = ", ".join(sorted(self.default_options)) or "none"
            raise ConfigError(
                f"unknown option(s) for detector '{self.id}': {', '.join(sorted(unknown))} "
                f"(known: {known})"
            )
        self.weight = self.default_weight if weight is None else float(weight)
        if not 0.0 <= self.weight <= 1.0:
            raise ConfigError(f"weight for '{self.id}' must be between 0 and 1, got {self.weight}")
        self.options: dict[str, Any] = {**self.default_options, **options}

    @abstractmethod
    def find(self, doc: Document) -> Iterable[Finding]:
        """Yield candidate findings for *doc*."""

    def evaluate(self, doc: Document, findings: list[Finding]) -> Evaluation:
        """Default evaluation: weighted hits per 100 words, saturated."""
        total = sum(f.weight for f in findings)
        rate = doc.per_100_words(total)
        if not findings:
            return Evaluation(0.0, "nothing found")
        noun = "hit" if len(findings) == 1 else "hits"
        return Evaluation(
            saturate(rate, self.rate_scale),
            f"{len(findings)} {noun}, {rate:.1f} weighted per 100 words",
            findings,
        )

    def finding(
        self, start: int, end: int, message: str, suggestion: str = "", weight: float = 1.0
    ) -> Finding:
        return Finding(self.id, Span(start, end), message, suggestion, weight)

    def __repr__(self) -> str:
        return f"{type(self).__name__}(weight={self.weight})"
