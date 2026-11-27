"""Terminal and JSON output."""

from __future__ import annotations

import json
from collections.abc import Sequence
from typing import Any

from rich.console import Console, Group
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from . import __version__
from .models import Finding, Report, line_col

_EXCERPT_WIDTH = 96


def score_style(score: float) -> str:
    if score < 15:
        return "bold green"
    if score < 35:
        return "bold yellow"
    if score < 60:
        return "bold dark_orange"
    return "bold red"


def excerpt(text: str, finding: Finding, width: int = _EXCERPT_WIDTH) -> Text:
    """One line of context around a finding, with the span highlighted."""
    start, end = finding.span.start, finding.span.end
    line_start = text.rfind("\n", 0, start) + 1
    line_end = text.find("\n", start)
    if line_end == -1:
        line_end = len(text)
    hl_end = min(end, line_end)
    extra_lines = text.count("\n", start, end)

    # Trim long lines to a window around the highlighted part.
    left, right = line_start, line_end
    if right - left > width:
        left = max(line_start, start - width // 3)
        right = min(line_end, left + width)
        hl_end = min(hl_end, right)
    out = Text()
    if left > line_start:
        out.append("…", style="dim")
    out.append(text[left:start].replace("\t", " "))
    out.append(text[start:hl_end].replace("\t", " "), style="black on yellow")
    out.append(text[hl_end:right].replace("\t", " "))
    if right < line_end:
        out.append("…", style="dim")
    if extra_lines:
        out.append(f"  (+{extra_lines} more line{'s' if extra_lines > 1 else ''})", style="dim")
    return out


def render_report(
    report: Report,
    console: Console,
    *,
    max_findings: int | None = 50,
    show_breakdown: bool = True,
) -> None:
    title = Text()
    title.append(f"{report.score:5.1f}", style=score_style(report.score))
    title.append(" / 100  ")
    title.append(report.label, style=score_style(report.score))
    title.append(f"   {report.word_count} words, {report.sentence_count} sentences", style="dim")
    header = Text(report.source or "<text>", style="bold")

    parts: list[Any] = [title]
    if show_breakdown:
        table = Table(box=None, pad_edge=False, show_edge=False, header_style="bold dim")
        table.add_column("detector")
        table.add_column("weight", justify="right")
        table.add_column("signal", justify="right")
        table.add_column("points", justify="right")
        table.add_column("why")
        for r in sorted(report.results, key=lambda r: -r.contribution):
            dim = "" if r.contribution >= 0.05 else "dim"
            table.add_row(
                Text(r.detector, style=dim or "cyan"),
                Text(f"{r.weight:.2f}", style="dim"),
                Text(f"{r.subscore:.2f}", style=dim),
                Text(f"{r.contribution:.1f}", style=dim or "bold"),
                Text(r.summary, style="dim"),
            )
        parts.extend([Text(), table])
    console.print(Panel(Group(*parts), title=header, title_align="left", expand=True))

    findings = report.findings
    if not findings:
        console.print(Text("  No findings.", style="green"))
        return
    shown = findings if max_findings is None else findings[:max_findings]
    width = max(40, min(_EXCERPT_WIDTH, console.width - 12))
    for f in shown:
        line, col = line_col(report.text, f.span.start)
        head = Text()
        head.append(f"{line}:{col}".rjust(7), style="dim")
        head.append(f"  {f.detector}  ", style="cyan")
        head.append(f.message)
        console.print(head)
        console.print(Text("         ") + excerpt(report.text, f, width))
        if f.suggestion:
            console.print(Text(f"         -> {f.suggestion}", style="green"))
    hidden = len(findings) - len(shown)
    if hidden > 0:
        console.print(
            Text(f"  … {hidden} more finding(s); use --max-findings 0 for all", style="dim")
        )


def to_json(
    reports: Sequence[Report],
    *,
    fail_above: float | None = None,
    extra: dict[str, dict[str, Any]] | None = None,
) -> str:
    """Serialise reports as one JSON document.

    The top level is always an object, whatever the number of inputs, so CI
    scripts can rely on a single shape.
    """
    items = []
    for report in reports:
        data = report.to_dict()
        if fail_above is not None:
            data["failed"] = report.score > fail_above
        if extra and report.source in extra:
            data.update(extra[report.source])
        items.append(data)
    payload = {
        "tool": "slop-score",
        "version": __version__,
        "fail_above": fail_above,
        "reports": items,
    }
    return json.dumps(payload, indent=2, ensure_ascii=False)
