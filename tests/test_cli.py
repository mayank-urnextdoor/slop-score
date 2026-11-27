from __future__ import annotations

import io
import json
from pathlib import Path
from typing import Any

import pytest

from slop_score import cli
from slop_score.models import Report

from .conftest import FIXTURES

SLOPPY = str(FIXTURES / "sloppy.md")
CLEAN = str(FIXTURES / "clean.md")


def run(capsys: pytest.CaptureFixture[str], *args: str, stdin: str = "") -> tuple[int, str, str]:
    code = cli.main(["--no-color", *args], stdin=io.StringIO(stdin))
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def test_terminal_report(capsys: pytest.CaptureFixture[str]) -> None:
    code, out, _ = run(capsys, SLOPPY)
    assert code == 0
    assert "heavy" in out
    assert "stock-phrases" in out
    assert "Generic opener" in out
    assert "->" in out  # suggestions are shown


def test_fail_above_exit_codes(capsys: pytest.CaptureFixture[str]) -> None:
    assert run(capsys, SLOPPY, "--fail-above", "50")[0] == 1
    assert run(capsys, CLEAN, "--fail-above", "50")[0] == 0
    assert run(capsys, CLEAN, SLOPPY, "--fail-above", "50", "-q")[0] == 1


def test_fail_above_from_config(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (tmp_path / ".slop-score.toml").write_text("fail_above = 10\n", encoding="utf-8")
    assert run(capsys, SLOPPY, "-q")[0] == 1
    assert run(capsys, SLOPPY, "-q", "--no-config")[0] == 0
    assert run(capsys, SLOPPY, "-q", "--fail-above", "99")[0] == 0


def test_json_output_shape(capsys: pytest.CaptureFixture[str]) -> None:
    code, out, _ = run(capsys, SLOPPY, CLEAN, "--json", "--fail-above", "50")
    assert code == 1
    data = json.loads(out)
    assert data["tool"] == "slop-score"
    assert data["fail_above"] == 50
    assert [r["failed"] for r in data["reports"]] == [True, False]
    sloppy = data["reports"][0]
    assert sloppy["source"] == SLOPPY
    assert sloppy["score"] > 50
    finding = next(d for d in sloppy["detectors"] if d["findings"])["findings"][0]
    assert finding["line"] >= 1
    assert finding["excerpt"]


def test_stdin(capsys: pytest.CaptureFixture[str]) -> None:
    code, out, _ = run(capsys, "--json", stdin="Let's delve into the rich tapestry of logs.")
    assert code == 0
    report = json.loads(out)["reports"][0]
    assert report["source"] == "<stdin>"
    assert report["score"] > 0


def test_quiet(capsys: pytest.CaptureFixture[str]) -> None:
    _, out, _ = run(capsys, "-q", CLEAN, SLOPPY)
    lines = out.strip().splitlines()
    assert len(lines) == 2
    assert lines[0].startswith(CLEAN)
    assert "clean" in lines[0]


def test_disable_and_only(capsys: pytest.CaptureFixture[str]) -> None:
    _, out, _ = run(capsys, SLOPPY, "--json", "--only", "hedging")
    detectors = [d["detector"] for d in json.loads(out)["reports"][0]["detectors"]]
    assert detectors == ["hedging"]
    _, out, _ = run(capsys, SLOPPY, "--json", "--disable", "framing")
    detectors = [d["detector"] for d in json.loads(out)["reports"][0]["detectors"]]
    assert "framing" not in detectors


def test_errors_exit_2(capsys: pytest.CaptureFixture[str]) -> None:
    code, _, err = run(capsys, "missing.md")
    assert code == 2
    assert "no such file" in err
    code, _, err = run(capsys, SLOPPY, "--disable", "nope")
    assert code == 2
    assert "unknown detector" in err


def test_list_detectors(capsys: pytest.CaptureFixture[str]) -> None:
    code, out, _ = run(capsys, "--list-detectors")
    assert code == 0
    for det_id in ("stock-phrases", "burstiness", "markdown"):
        assert det_id in out


def test_max_findings(capsys: pytest.CaptureFixture[str]) -> None:
    _, out, _ = run(capsys, SLOPPY, "--max-findings", "2")
    assert "more finding(s)" in out


def test_rewrite_without_key_degrades(capsys: pytest.CaptureFixture[str]) -> None:
    code, out, err = run(capsys, SLOPPY, "--rewrite", "-q")
    assert code == 0
    assert "rewrite skipped" in err
    assert "heavy" in out


def test_rewrite_needs_single_input(capsys: pytest.CaptureFixture[str]) -> None:
    code, _, err = run(capsys, SLOPPY, CLEAN, "--rewrite")
    assert code == 2
    assert "exactly one input" in err


class FakeRewriter:
    name = "fake"

    def __init__(self) -> None:
        self.calls: list[str] = []

    def rewrite(self, text: str, report: Report) -> str:
        self.calls.append(text)
        return "Remote work saves commuting time. Teams still need a shared schedule."


@pytest.fixture
def fake_rewriter(monkeypatch: pytest.MonkeyPatch) -> FakeRewriter:
    fake = FakeRewriter()

    def factory(provider: str = "anthropic", model: str | None = None, **_: Any) -> FakeRewriter:
        return fake

    monkeypatch.setattr("slop_score.rewrite.get_rewriter", factory)
    return fake


def test_rewrite_panel_and_rescore(
    capsys: pytest.CaptureFixture[str], fake_rewriter: FakeRewriter
) -> None:
    code, out, _ = run(capsys, SLOPPY, "--rewrite", "-q")
    assert code == 0
    assert fake_rewriter.calls
    assert "Remote work saves commuting time." in out
    assert "->" in out


def test_rewrite_to_file_and_json(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], fake_rewriter: FakeRewriter
) -> None:
    target = tmp_path / "out.md"
    _, out, err = run(capsys, SLOPPY, "--rewrite", "--json", "-o", str(target))
    assert target.read_text(encoding="utf-8").startswith("Remote work")
    assert "rewrite written" in err
    rewrite = json.loads(out)["reports"][0]["rewrite"]
    assert rewrite["score"] < 15
