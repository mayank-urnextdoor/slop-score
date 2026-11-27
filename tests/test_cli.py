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


# Regressions found while using the CLI as a new user on Windows.


def test_unexpanded_glob_is_expanded(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    # PowerShell and cmd.exe pass "docs/*.md" through literally.
    docs = tmp_path / "docs" / "sub"
    docs.mkdir(parents=True)
    (tmp_path / "docs" / "a.md").write_text("Plain text.", encoding="utf-8")
    (docs / "b.md").write_text("Let's delve in.", encoding="utf-8")
    code, out, _ = run(capsys, "docs/*.md", "-q")
    assert code == 0
    assert out.count("\n") == 1
    assert "a.md" in out
    _, out, _ = run(capsys, "docs/**/*.md", "-q")
    assert "a.md" in out
    assert "b.md" in out
    code, _, err = run(capsys, "nothing/*.md")
    assert code == 2
    assert "no files match" in err


def test_directory_gives_a_clear_error(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (tmp_path / "docs").mkdir()
    code, _, err = run(capsys, "docs")
    assert code == 2
    assert "is a directory" in err


@pytest.mark.parametrize(
    "data",
    [
        b"\xef\xbb\xbfIn today's fast-paced world, it works.",
        "In today's fast-paced world, it works.".encode("utf-16"),
        b"In today's fast-paced world,\r\nit works.\r\n",
    ],
    ids=["utf-8-bom", "utf-16", "crlf"],
)
def test_file_encodings(tmp_path: Path, capsys: pytest.CaptureFixture[str], data: bytes) -> None:
    (tmp_path / "draft.md").write_bytes(data)
    code, out, _ = run(capsys, "draft.md", "--json")
    assert code == 0
    report = json.loads(out)["reports"][0]
    framing = next(d for d in report["detectors"] if d["detector"] == "framing")
    assert framing["findings"], "the opener must be found after a BOM too"
    assert "\r" not in framing["findings"][0]["excerpt"]


@pytest.mark.parametrize(
    ("data", "message"),
    [(b"\x89PNG\r\n\x1a\n\x00\x00", "binary"), (b"Caf\xe9 au lait.", "not valid UTF-8")],
)
def test_unreadable_files(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], data: bytes, message: str
) -> None:
    (tmp_path / "bad.md").write_bytes(data)
    code, _, err = run(capsys, "bad.md")
    assert code == 2
    assert message in err


def test_stdin_bytes_are_decoded_as_utf8(capsys: pytest.CaptureFixture[str]) -> None:
    # On Windows, text-mode stdin uses the legacy code page and garbles UTF-8.
    text = "यह एक परीक्षण है। Fast — cheap — simple — done."
    stdin = io.TextIOWrapper(io.BytesIO(text.encode()), encoding="cp1252")
    code = cli.main(["--json", "--only", "em-dash"], stdin=stdin)
    report = json.loads(capsys.readouterr().out)["reports"][0]
    assert code == 0
    assert len(report["detectors"][0]["findings"]) == 3


def test_no_input_on_a_terminal_does_not_hang(capsys: pytest.CaptureFixture[str]) -> None:
    class Tty(io.StringIO):
        def isatty(self) -> bool:
            return True

    code = cli.main([], stdin=Tty())
    assert code == 2
    assert "no input" in capsys.readouterr().err


def test_negative_max_findings_is_rejected(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        run(capsys, SLOPPY, "--max-findings", "-1")
    assert exc.value.code == 2


def test_closed_stdout_exits_quietly(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def broken(*args: Any, **kwargs: Any) -> int:
        raise BrokenPipeError(32, "Broken pipe")

    monkeypatch.setattr(cli, "_main", broken)
    assert cli.main([SLOPPY]) == 2


def test_rewrite_output_write_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], fake_rewriter: FakeRewriter
) -> None:
    target = tmp_path / "missing-dir" / "out.md"
    code, _, err = run(capsys, SLOPPY, "--rewrite", "-q", "-o", str(target))
    assert code == 2
    assert "cannot write" in err
