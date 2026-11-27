"""Detector registry.

Built-in detectors are listed in :data:`BUILTIN_DETECTORS`. Third-party
packages can add detectors by exposing a :class:`Detector` subclass under the
``slop_score.detectors`` entry-point group::

    [project.entry-points."slop_score.detectors"]
    passive-voice = "my_package.detectors:PassiveVoiceDetector"

Order matters for lexical detectors: when two lexical findings overlap, the one
from the detector listed first wins.
"""

from __future__ import annotations

from importlib.metadata import entry_points

from .base import (
    ConfigError,
    Detector,
    Evaluation,
    Pattern,
    PatternSet,
    compile_patterns,
    saturate,
)
from .density import EmDashDetector, HedgingDetector, RuleOfThreeDetector
from .lexical import FramingDetector, StockPhraseDetector, TransitionDetector, VocabularyDetector
from .structure import BurstinessDetector, MarkdownDecorationDetector

BUILTIN_DETECTORS: tuple[type[Detector], ...] = (
    FramingDetector,
    StockPhraseDetector,
    VocabularyDetector,
    TransitionDetector,
    HedgingDetector,
    EmDashDetector,
    RuleOfThreeDetector,
    BurstinessDetector,
    MarkdownDecorationDetector,
)

ENTRY_POINT_GROUP = "slop_score.detectors"


def available_detectors(*, include_plugins: bool = True) -> dict[str, type[Detector]]:
    """Return all known detector classes keyed by id, built-ins first."""
    registry: dict[str, type[Detector]] = {cls.id: cls for cls in BUILTIN_DETECTORS}
    if include_plugins:
        for ep in entry_points(group=ENTRY_POINT_GROUP):
            cls = ep.load()
            if not (isinstance(cls, type) and issubclass(cls, Detector)):
                raise ConfigError(f"entry point {ep.name!r} is not a Detector subclass")
            if cls.id in registry:
                raise ConfigError(f"plugin detector id {cls.id!r} clashes with an existing one")
            registry[cls.id] = cls
    return registry


__all__ = [
    "BUILTIN_DETECTORS",
    "BurstinessDetector",
    "ConfigError",
    "Detector",
    "EmDashDetector",
    "Evaluation",
    "FramingDetector",
    "HedgingDetector",
    "MarkdownDecorationDetector",
    "Pattern",
    "PatternSet",
    "RuleOfThreeDetector",
    "StockPhraseDetector",
    "TransitionDetector",
    "VocabularyDetector",
    "available_detectors",
    "compile_patterns",
    "saturate",
]
