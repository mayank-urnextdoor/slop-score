from __future__ import annotations

import pytest

from slop_score.analyzer import Analyzer
from slop_score.detectors import (
    BurstinessDetector,
    ConfigError,
    Detector,
    EmDashDetector,
    FramingDetector,
    HedgingDetector,
    MarkdownDecorationDetector,
    PatternSet,
    RuleOfThreeDetector,
    StockPhraseDetector,
    TransitionDetector,
    VocabularyDetector,
    available_detectors,
    compile_patterns,
)
from slop_score.text import Document


def run(detector: Detector, text: str):
    """Run one detector through the analyzer and return its result."""
    report = Analyzer(detectors=[detector]).analyze(text)
    (result,) = report.results
    return report, result


def excerpts(report, result) -> list[str]:
    return [f.span.slice(report.text) for f in result.findings]


class TestStockPhrases:
    def test_finds_phrases_with_spans(self) -> None:
        text = "It's important to note that caching plays a crucial role here."
        report, result = run(StockPhraseDetector(), text)
        assert excerpts(report, result) == ["It's important to note that", "plays a crucial role"]
        assert result.subscore > 0
        assert all(f.suggestion for f in result.findings)

    def test_curly_apostrophe(self) -> None:
        report, result = run(StockPhraseDetector(), "It’s worth noting that the API is slow.")
        assert excerpts(report, result) == ["It’s worth noting that"]

    def test_not_x_its_y_reversal(self) -> None:
        _report, result = run(StockPhraseDetector(), "This is not just a tool, it's a platform.")
        assert len(result.findings) == 1

    def test_extra_phrases_from_config(self) -> None:
        det = StockPhraseDetector(
            extra=[{"pattern": "move the needle", "suggestion": "Say what improves."}]
        )
        report, result = run(det, "This will move   the needle.")
        assert excerpts(report, result) == ["move   the needle"]
        assert result.findings[0].suggestion == "Say what improves."

    def test_extra_regex_phrase(self) -> None:
        det = StockPhraseDetector(extra=[{"pattern": r"circle back(?: on)?", "regex": True}])
        _, result = run(det, "Let me circle back on this.")
        assert len(result.findings) == 1

    def test_ignores_code(self) -> None:
        _, result = run(StockPhraseDetector(), "Run `it's important to note` in a shell.")
        assert result.findings == []


class TestVocabulary:
    def test_inflections_and_word_boundaries(self) -> None:
        text = "We delved into it. Delving is fun. The delver left. A rich tapestry."
        report, result = run(VocabularyDetector(), text)
        assert excerpts(report, result) == ["delved", "Delving", "tapestry"]

    def test_weights_differ_by_specificity(self) -> None:
        _, delve = run(VocabularyDetector(), "We delve into it.")
        _, robust = run(VocabularyDetector(), "We built a robust parser.")
        assert delve.subscore > robust.subscore

    def test_clean_text_has_no_hits(self, clean_text: str) -> None:
        _, result = run(VocabularyDetector(), clean_text)
        assert result.findings == []
        assert result.subscore == 0


class TestTransitions:
    def test_sentence_initial_only(self) -> None:
        text = "Moreover, it works. It is moreover fast. Additionally, it is cheap."
        report, result = run(TransitionDetector(), text)
        assert excerpts(report, result) == ["Moreover,", "Additionally,"]

    def test_requires_comma(self) -> None:
        _, result = run(TransitionDetector(), "Overall performance improved. Thus far, fine.")
        assert result.findings == []

    def test_after_bold_markup(self) -> None:
        report, result = run(TransitionDetector(), "**Furthermore,** the cache is warm.")
        assert excerpts(report, result) == ["Furthermore,"]


class TestFraming:
    def test_opener_only_at_block_start(self) -> None:
        text = (
            "In today's fast-paced world, teams ship daily.\n\nWe talk about today's world later."
        )
        report, result = run(FramingDetector(), text)
        assert excerpts(report, result) == ["In today's fast-paced world"]

    def test_closer_only_near_end(self) -> None:
        early = "In conclusion, this is the start.\n\nBody one.\n\nBody two.\n\nBody three."
        _, result = run(FramingDetector(), early)
        assert result.findings == []
        late = "Body one.\n\nBody two.\n\nIn conclusion, it works."
        report, result = run(FramingDetector(), late)
        assert excerpts(report, result) == ["In conclusion"]

    def test_sign_off_anywhere(self) -> None:
        report, result = run(FramingDetector(), "Here is the fix. I hope this helps!\n\nMore text.")
        assert excerpts(report, result) == ["I hope this helps"]

    def test_score_is_not_length_normalised(self) -> None:
        short = "Certainly! Here it is."
        long = short + " " + " ".join(["Plain sentence here."] * 200)
        _, a = run(FramingDetector(), short)
        _, b = run(FramingDetector(), long)
        assert a.subscore == pytest.approx(b.subscore)


class TestHedging:
    def test_under_threshold_reports_nothing(self, clean_text: str) -> None:
        _, result = run(HedgingDetector(), clean_text + " It might rain.")
        assert result.findings == []
        assert result.subscore == 0
        assert "threshold" in result.summary

    def test_dense_hedging_is_flagged(self) -> None:
        text = (
            "This could potentially help. It might perhaps work, arguably. "
            "To some extent it seems to scale, possibly."
        )
        report, result = run(HedgingDetector(), text)
        found = excerpts(report, result)
        assert "could potentially" in found
        assert "potentially" not in found  # claimed by the stacked hedge
        assert result.subscore > 0.5

    def test_month_may_is_not_a_hedge(self) -> None:
        _, result = run(HedgingDetector(max_per_100_words=0), "We released it in May.")
        assert result.findings == []


class TestEmDash:
    def test_threshold(self) -> None:
        sparse = "One dash — fine. " + "Plain words here. " * 60
        _, result = run(EmDashDetector(), sparse)
        assert result.findings == []
        dense = "Fast — cheap — simple. It works -- mostly. Ship it – now."
        _report, result = run(EmDashDetector(), dense)
        assert len(result.findings) == 4
        assert result.subscore > 0

    def test_ignores_horizontal_rules_and_ranges(self) -> None:
        _, result = run(EmDashDetector(max_per_100_words=0), "Pages 3-5.\n\n---\n\nwell-known")
        assert result.findings == []

    def test_ignores_lone_dashes_and_cli_flags(self) -> None:
        # Regression: table placeholders and flags in prose are not connectors.
        text = (
            "| Version | Fixes |\n| --- | --- |\n| 3.2 | — |\n| 3.1 | — |\n\n"
            "Pass the --json flag or -- if you must -- nothing at all.\n\n"
            "Wait—\n"
        )
        _, result = run(EmDashDetector(max_per_100_words=0), text)
        assert [text[f.span.start : f.span.end].strip() for f in result.findings] == ["--", "--"]

    def test_unspaced_em_dash_counts(self) -> None:
        _, result = run(EmDashDetector(max_per_100_words=0), "Fast—cheap. Done **today** — ok.")
        assert len(result.findings) == 2


class TestRuleOfThree:
    def test_triplets(self) -> None:
        text = (
            "It is fast, reliable, and scalable. "
            "We value trust, growth and innovation. "
            "Bring apples, pears, plums, and figs."
        )
        report, result = run(RuleOfThreeDetector(), text)
        assert excerpts(report, result) == [
            "fast, reliable, and scalable",
            "trust, growth and innovation",
        ]

    def test_single_triplet_in_long_text_is_fine(self, clean_text: str) -> None:
        _, result = run(RuleOfThreeDetector(), clean_text + " We use red, green, and blue.")
        assert result.findings == []


class TestBurstiness:
    def test_uniform_sentences_flagged(self, uniform_text: str) -> None:
        _report, result = run(BurstinessDetector(), uniform_text)
        assert len(result.findings) == 1
        assert result.subscore == pytest.approx(1.0)
        assert "similar length" in result.findings[0].message

    def test_varied_sentences_pass(self, clean_text: str) -> None:
        _, result = run(BurstinessDetector(), clean_text)
        assert result.findings == []

    def test_too_short_to_judge(self) -> None:
        _, result = run(BurstinessDetector(), "One two three four. Five six seven eight.")
        assert result.subscore == 0
        assert "too few" in result.summary

    def test_lists_break_runs(self, uniform_text: str) -> None:
        sentences = uniform_text.split(". ")
        text = ". ".join(sentences[:3]) + ".\n\n- a list item\n\n" + ". ".join(sentences[3:])
        _, result = run(BurstinessDetector(), text)
        assert result.findings == []


class TestMarkdown:
    def test_emoji_and_bold_label_bullets(self, sloppy_text: str) -> None:
        _report, result = run(MarkdownDecorationDetector(), sloppy_text)
        messages = {f.message.split(" (")[0] for f in result.findings}
        assert "Emoji used as a bullet marker" in messages
        assert result.subscore > 0

    def test_a_single_emoji_bullet_is_fine(self) -> None:
        _, result = run(MarkdownDecorationDetector(), "- ✅ done\n- pending\n")
        assert result.findings == []

    def test_bold_density(self) -> None:
        text = "**One** and **two** and **three** words."
        _, result = run(MarkdownDecorationDetector(), text)
        assert len(result.findings) == 3


def test_unknown_option_raises() -> None:
    with pytest.raises(ConfigError, match="unknown option"):
        HedgingDetector(max_per_100_word=3)


def test_weight_out_of_range_raises() -> None:
    with pytest.raises(ConfigError, match="between 0 and 1"):
        VocabularyDetector(weight=2)


def test_registry_has_unique_ids_and_metadata() -> None:
    registry = available_detectors(include_plugins=False)
    assert len(registry) == 9
    for det_id, cls in registry.items():
        assert cls.id == det_id
        assert cls.name
        assert cls.description
        assert 0 <= cls.default_weight <= 1


def test_custom_detector_plugs_in() -> None:
    class ExclamationDetector(Detector):
        id = "exclamations"
        name = "Exclamation marks"
        description = "Counts '!'"
        default_weight = 1.0

        def find(self, doc: Document):
            for i, ch in enumerate(doc.masked):
                if ch == "!":
                    yield self.finding(i, i + 1, "Exclamation mark")

    report = Analyzer(detectors=[ExclamationDetector()]).analyze("Wow! Amazing! Great!")
    assert report.score > 50
    assert len(report.findings) == 3


def test_pattern_set_first_listed_wins_and_respects_hyphens() -> None:
    patterns = PatternSet(
        compile_patterns([("could potentially", "a", 2.0), ("potentially", "b", 1.0)])
    )
    hits = [(p.suggestion, s, e) for p, s, e in patterns.finditer("It could potentially work.")]
    assert hits == [("a", 3, 20)]
    assert list(patterns.finditer("a non-potentially odd case")) == []
    assert patterns.match("x potentially", 2, 13) is not None
    assert patterns.match("x potentially", 1, 13) is None
