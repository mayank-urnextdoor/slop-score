from __future__ import annotations

from pathlib import Path

import pytest

from slop_score import Config, ConfigError, analyze, find_config, load_config

EXAMPLE = """
fail_above = 40
disable = ["em-dash"]
allow = ["Robust"]

[detectors.hedging]
weight = 0.2
max_per_100_words = 3.0

[detectors.burstiness]
enabled = false

[detectors.stock-phrases]
extra = [{ pattern = "move the needle", suggestion = "Say what improves.", weight = 2.0 }]
"""


def write(path: Path, text: str) -> Path:
    path.write_text(text, encoding="utf-8")
    return path


def test_load_dedicated_file(tmp_path: Path) -> None:
    config = load_config(write(tmp_path / ".slop-score.toml", EXAMPLE))
    assert config.fail_above == 40
    assert config.disable == {"em-dash"}
    assert config.allow == {"robust"}
    ids = [d.id for d in config.build_detectors()]
    assert "em-dash" not in ids
    assert "burstiness" not in ids
    hedging = next(d for d in config.build_detectors() if d.id == "hedging")
    assert hedging.weight == 0.2
    assert hedging.options["max_per_100_words"] == 3.0


def test_extra_phrase_is_used(tmp_path: Path) -> None:
    config = load_config(write(tmp_path / ".slop-score.toml", EXAMPLE))
    report = analyze("This release will move the needle.", config)
    phrases = report.result_for("stock-phrases")
    assert phrases is not None
    assert [f.suggestion for f in phrases.findings] == ["Say what improves."]


def test_load_pyproject_table(tmp_path: Path) -> None:
    write(
        tmp_path / "pyproject.toml", '[project]\nname = "x"\n\n[tool.slop-score]\nfail_above = 25\n'
    )
    config = load_config(tmp_path / "pyproject.toml")
    assert config.fail_above == 25


def test_find_config_walks_up_and_prefers_dedicated_file(tmp_path: Path) -> None:
    nested = tmp_path / "a" / "b"
    nested.mkdir(parents=True)
    assert find_config(nested) is None

    write(tmp_path / "pyproject.toml", "[tool.slop-score]\nfail_above = 1\n")
    assert find_config(nested) == (tmp_path / "pyproject.toml").resolve()

    write(tmp_path / ".slop-score.toml", "fail_above = 2\n")
    assert find_config(nested) == (tmp_path / ".slop-score.toml").resolve()


def test_pyproject_without_table_is_skipped(tmp_path: Path) -> None:
    write(tmp_path / "pyproject.toml", '[project]\nname = "x"\n')
    assert find_config(tmp_path) is None


@pytest.mark.parametrize(
    ("toml", "message"),
    [
        ("fail_abuve = 3", "unknown config key"),
        ("fail_above = 'high'", "must be a number"),
        ("disable = 'em-dash'", "list of strings"),
        ("disable = ['nope']", "unknown detector"),
        ("[detectors.nope]\nweight = 1", "unknown detector"),
        ("[detectors.hedging]\nthreshold = 1", "unknown option"),
        ("[detectors.hedging]\nenabled = 'no'", "true or false"),
        ("[detectors.hedging]\nweight = 5", "between 0 and 1"),
        ("[detectors.stock-phrases]\nextra = [{ suggestion = 'x' }]", "missing 'pattern'"),
        ("[detectors.stock-phrases]\nextra = [{ pattern = '(', regex = true }]", "invalid pattern"),
        ("this is not toml", "invalid TOML"),
        # Regressions: these used to crash with a traceback instead of a ConfigError.
        ("[detectors.hedging]\nmax_per_100_words = 'lots'", "must be a number"),
        ("[detectors.hedging]\nmax_per_100_words = -1", "at least 0"),
        ("[detectors.burstiness]\nwindow = 0", "at least 1"),
        ("[detectors.burstiness]\nwindow = 1", "at least 2"),
        ("[detectors.burstiness]\nwindow = 2.5", "whole number"),
        ("[detectors.framing]\nclosing_blocks = 0", "at least 1"),
        ("[detectors.stock-phrases]\nextra = 'move the needle'", "must be a list"),
        ("[detectors.stock-phrases]\nextra = [1]", "strings or tables"),
        ("[detectors.stock-phrases]\nextra = [['a', 'b']]", "strings or tables"),
        ("[detectors.stock-phrases]\nextra = [{ pattern = 'x', weight = 'big' }]", "'weight'"),
        ("[detectors.stock-phrases]\nextra = [{ pattern = 'x', sugestion = 'y' }]", "unknown key"),
    ],
)
def test_invalid_config(tmp_path: Path, toml: str, message: str) -> None:
    path = write(tmp_path / ".slop-score.toml", toml)
    with pytest.raises(ConfigError, match=message):
        load_config(path).build_detectors()


def test_extra_accepts_bare_strings(tmp_path: Path) -> None:
    path = write(
        tmp_path / ".slop-score.toml", '[detectors.stock-phrases]\nextra = ["move the needle"]'
    )
    report = analyze("This will move  the needle for us.", load_config(path))
    assert any(f.message == "Stock phrase: 'move the needle'" for f in report.findings)


def test_missing_file() -> None:
    with pytest.raises(ConfigError, match="not found"):
        load_config("does-not-exist.toml")


def test_only_filter() -> None:
    detectors = Config().build_detectors(only={"hedging", "em-dash"})
    assert [d.id for d in detectors] == ["hedging", "em-dash"]


def test_shipped_example_config_is_valid() -> None:
    example = Path(__file__).parents[1] / "examples" / "slop-score.toml"
    config = load_config(example)
    ids = [d.id for d in config.build_detectors()]
    assert "em-dash" not in ids
    assert config.fail_above == 40
