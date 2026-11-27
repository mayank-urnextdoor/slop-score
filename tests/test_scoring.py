from __future__ import annotations

import math

import pytest

from slop_score import Config, analyze, combine
from slop_score.config import DetectorConfig
from slop_score.models import score_label


def test_combine_empty_and_zero() -> None:
    assert combine([]) == (0.0, [])
    score, parts = combine([(0.5, 0.0), (0.7, 0.0)])
    assert score == 0.0
    assert parts == [0.0, 0.0]


def test_combine_single_signal_is_capped_by_weight() -> None:
    score, _ = combine([(0.6, 1.0)])
    assert score == pytest.approx(60.0)


def test_combine_is_noisy_or() -> None:
    score, _ = combine([(0.5, 1.0), (0.5, 1.0)])
    assert score == pytest.approx(75.0)


@pytest.mark.parametrize(
    "signals",
    [
        [(0.7, 0.9), (0.4, 0.2), (0.3, 0.0)],
        [(1.0, 1.0), (0.5, 0.5)],
        [(0.35, 0.1)] * 9,
    ],
)
def test_contributions_sum_to_score(signals: list[tuple[float, float]]) -> None:
    score, parts = combine(signals)
    assert 0 <= score <= 100
    assert math.isclose(sum(parts), score, rel_tol=1e-9, abs_tol=1e-9)


def test_adding_a_signal_never_lowers_the_score() -> None:
    base, _ = combine([(0.6, 0.5)])
    more, _ = combine([(0.6, 0.5), (0.3, 0.4)])
    assert more >= base


def test_sloppy_scores_far_above_clean(sloppy_text: str, clean_text: str) -> None:
    sloppy = analyze(sloppy_text)
    clean = analyze(clean_text)
    assert sloppy.score > 70
    assert clean.score < 15
    assert sloppy.label == "heavy"
    assert clean.label == "clean"


def test_report_contributions_match_score(sloppy_text: str) -> None:
    report = analyze(sloppy_text)
    assert sum(r.contribution for r in report.results) == pytest.approx(report.score)


def test_disabling_detectors_never_raises_score(sloppy_text: str) -> None:
    full = analyze(sloppy_text).score
    fewer = analyze(sloppy_text, Config(disable={"framing", "stock-phrases"})).score
    assert fewer < full


def test_weight_zero_removes_influence(sloppy_text: str) -> None:
    config = Config(detectors={"framing": DetectorConfig(weight=0.0)})
    report = analyze(sloppy_text, config)
    framing = report.result_for("framing")
    assert framing is not None
    assert framing.findings  # still reported ...
    assert framing.contribution == 0  # ... but does not count


def test_overlapping_lexical_findings_count_once() -> None:
    report = analyze("Let's delve into the details of caching.")
    spans = [(f.span.start, f.span.end) for f in report.findings]
    for i, (a_start, a_end) in enumerate(spans):
        for b_start, b_end in spans[i + 1 :]:
            assert not (a_start < b_end and b_start < a_end), report.findings


def test_allow_list_suppresses_matches() -> None:
    text = "We built a robust parser with robust error handling."
    assert analyze(text).result_for("llm-vocabulary").findings  # type: ignore[union-attr]
    report = analyze(text, Config(allow={"robust"}))
    assert report.result_for("llm-vocabulary").findings == []  # type: ignore[union-attr]


def test_empty_text() -> None:
    report = analyze("")
    assert report.score == 0
    assert report.word_count == 0
    assert report.findings == []


def test_findings_are_sorted_and_serialisable(sloppy_text: str) -> None:
    report = analyze(sloppy_text, source="x.md")
    starts = [f.span.start for f in report.findings]
    assert starts == sorted(starts)
    data = report.to_dict()
    assert data["source"] == "x.md"
    first = data["detectors"][0]["findings"][0]
    assert {"line", "column", "excerpt", "message", "suggestion"} <= set(first)


@pytest.mark.parametrize(
    ("score", "label"),
    [(0, "clean"), (14.9, "clean"), (20, "mild"), (40, "noticeable"), (80, "heavy")],
)
def test_score_labels(score: float, label: str) -> None:
    assert score_label(score) == label
