"""slop-score: a heuristic style linter for formulaic, LLM-flavoured prose.

Quick start::

    from slop_score import analyze

    report = analyze("In today's fast-paced world, it's important to note ...")
    print(report.score, report.label)
    for finding in report.findings:
        print(finding.detector, finding.message, finding.suggestion)
"""

from __future__ import annotations

from .analyzer import Analyzer, analyze, combine
from .config import Config, find_config, load_config
from .detectors import ConfigError, Detector, Evaluation, available_detectors
from .models import DetectorResult, Finding, Report, Span

__version__ = "0.1.0"

__all__ = [
    "Analyzer",
    "Config",
    "ConfigError",
    "Detector",
    "DetectorResult",
    "Evaluation",
    "Finding",
    "Report",
    "Span",
    "__version__",
    "analyze",
    "available_detectors",
    "combine",
    "find_config",
    "load_config",
]
