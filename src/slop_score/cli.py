"""Command-line interface.

Exit codes: 0 when every input is at or under ``--fail-above`` (or no
threshold is set), 1 when at least one input is above it, 2 on usage,
configuration or I/O errors.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any, TextIO

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from . import __version__
from .analyzer import Analyzer
from .config import Config, find_config, load_config
from .detectors import ConfigError, available_detectors
from .models import Report
from .render import render_report, score_style, to_json

EXIT_OK, EXIT_FAIL, EXIT_ERROR = 0, 1, 2


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="slop-score",
        description=(
            "Score how formulaic and LLM-flavoured a piece of prose reads, and explain why. "
            "This is a style linter: it cannot tell who or what wrote a text."
        ),
    )
    parser.add_argument(
        "paths", nargs="*", metavar="PATH", help="files to check; '-' or nothing reads stdin"
    )
    parser.add_argument("--json", action="store_true", help="print a JSON report")
    parser.add_argument(
        "--fail-above",
        type=float,
        metavar="N",
        help="exit with status 1 if any score is above N (overrides config)",
    )
    parser.add_argument("--config", type=Path, metavar="FILE", help="config file to use")
    parser.add_argument(
        "--no-config", action="store_true", help="ignore config files and use built-in defaults"
    )
    parser.add_argument(
        "--disable", action="append", default=[], metavar="ID", help="disable a detector"
    )
    parser.add_argument(
        "--only", action="append", default=[], metavar="ID", help="run only these detectors"
    )
    parser.add_argument(
        "-q", "--quiet", action="store_true", help="print one summary line per input"
    )
    parser.add_argument(
        "--max-findings",
        type=int,
        default=50,
        metavar="N",
        help="findings to show per input in the terminal report (0 = all, default 50)",
    )
    parser.add_argument("--no-color", action="store_true", help="disable colored output")
    parser.add_argument(
        "--list-detectors", action="store_true", help="list available detectors and exit"
    )
    llm = parser.add_argument_group("LLM rewrite (needs the 'llm' extra and ANTHROPIC_API_KEY)")
    llm.add_argument(
        "--rewrite", action="store_true", help="ask an LLM for a cleaner version of the text"
    )
    llm.add_argument("--model", help="model to use for --rewrite (default: claude-sonnet-5-5)")
    llm.add_argument(
        "-o",
        "--rewrite-output",
        type=Path,
        metavar="FILE",
        help="write the rewritten text to FILE instead of printing it",
    )
    parser.add_argument("--version", action="version", version=f"slop-score {__version__}")
    return parser


def _resolve_config(args: argparse.Namespace) -> Config:
    if args.no_config:
        return Config()
    if args.config:
        return load_config(args.config)
    found = find_config()
    return load_config(found) if found else Config()


def _read_inputs(paths: Sequence[str], stdin: TextIO) -> list[tuple[str, str]]:
    if not paths:
        paths = ["-"]
    inputs: list[tuple[str, str]] = []
    for p in paths:
        if p == "-":
            inputs.append(("<stdin>", stdin.read()))
            continue
        try:
            inputs.append((p, Path(p).read_text(encoding="utf-8")))
        except FileNotFoundError as exc:
            raise ConfigError(f"no such file: {p}") from exc
        except (OSError, UnicodeDecodeError) as exc:
            raise ConfigError(f"cannot read {p}: {exc}") from exc
    return inputs


def _list_detectors(console: Console) -> None:
    table = Table(header_style="bold")
    table.add_column("id", style="cyan")
    table.add_column("weight", justify="right")
    table.add_column("what it looks for")
    for det_id, cls in available_detectors().items():
        table.add_row(det_id, f"{cls.default_weight:.2f}", cls.description)
    console.print(table)


def _run_rewrite(
    args: argparse.Namespace, analyzer: Analyzer, report: Report, err: Console
) -> dict[str, Any]:
    """Try the LLM rewrite. Never raises: failures become a note in the output."""
    from .rewrite import RewriteError, RewriteUnavailable, get_rewriter

    try:
        rewriter = get_rewriter("anthropic", args.model)
        text = rewriter.rewrite(report.text, report)
    except (RewriteUnavailable, RewriteError) as exc:
        err.print(Text(f"rewrite skipped: {exc}", style="yellow"))
        return {"rewrite": None, "rewrite_error": str(exc)}
    after = analyzer.analyze(text, source=report.source)
    return {"rewrite": {"text": text, "score": round(after.score, 1), "label": after.label}}


def main(argv: Sequence[str] | None = None, *, stdin: TextIO | None = None) -> int:
    args = build_parser().parse_args(argv)
    stdin = stdin if stdin is not None else sys.stdin
    for stream in (sys.stdout, sys.stderr):
        # Windows consoles may default to a legacy code page; findings can
        # contain emoji and curly quotes.
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None and (stream.encoding or "").lower() != "utf-8":
            reconfigure(encoding="utf-8", errors="replace")
    color = None if not args.no_color else False
    out = Console(no_color=args.no_color, highlight=False, force_terminal=color, soft_wrap=False)
    err = Console(stderr=True, no_color=args.no_color, highlight=False)

    if args.list_detectors:
        _list_detectors(out)
        return EXIT_OK

    try:
        config = _resolve_config(args)
        analyzer = Analyzer(
            config,
            detectors=config.build_detectors(
                only=set(args.only) or None, extra_disable=set(args.disable)
            ),
        )
        inputs = _read_inputs(args.paths, stdin)
    except ConfigError as exc:
        err.print(Text(f"error: {exc}", style="red"))
        return EXIT_ERROR

    if args.rewrite and len(inputs) != 1:
        err.print(Text("error: --rewrite works on exactly one input", style="red"))
        return EXIT_ERROR

    fail_above = args.fail_above if args.fail_above is not None else config.fail_above
    reports = [analyzer.analyze(text, source=name) for name, text in inputs]
    failed = fail_above is not None and any(r.score > fail_above for r in reports)

    extra: dict[str, dict[str, Any]] = {}
    if args.rewrite:
        extra[reports[0].source or ""] = _run_rewrite(args, analyzer, reports[0], err)

    if args.json:
        sys.stdout.write(to_json(reports, fail_above=fail_above, extra=extra) + "\n")
    elif args.quiet:
        for r in reports:
            line = Text(f"{r.source}: ")
            line.append(f"{r.score:.1f}", style=score_style(r.score))
            line.append(f" {r.label}")
            if fail_above is not None and r.score > fail_above:
                line.append(f" (above {fail_above:g})", style="red")
            out.print(line)
    else:
        for r in reports:
            render_report(r, out, max_findings=args.max_findings or None)
            out.print()
        if fail_above is not None:
            verdict = "FAIL" if failed else "ok"
            out.print(
                Text(f"{verdict}: threshold {fail_above:g}", style="red" if failed else "green")
            )

    rewrite = extra.get(reports[0].source or "", {}).get("rewrite") if args.rewrite else None
    if rewrite:
        if args.rewrite_output:
            args.rewrite_output.write_text(rewrite["text"], encoding="utf-8")
            err.print(
                Text(
                    f"rewrite written to {args.rewrite_output} "
                    f"(score {reports[0].score:.1f} -> {rewrite['score']:.1f})",
                    style="green",
                )
            )
        elif not args.json:
            out.print(
                Panel(
                    Text(rewrite["text"]),
                    title=f"rewrite (score {reports[0].score:.1f} -> {rewrite['score']:.1f})",
                    title_align="left",
                )
            )
    return EXIT_FAIL if failed else EXIT_OK


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
