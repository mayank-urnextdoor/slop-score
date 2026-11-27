"""Provider-neutral rewrite interface and prompt construction."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from ..models import Report, line_col

#: Cap on how many findings we list in the prompt; long lists add cost
#: without helping the model much.
MAX_PROMPT_FINDINGS = 60


class RewriteUnavailable(RuntimeError):
    """The rewrite feature cannot run here (missing extra, missing API key)."""


class RewriteError(RuntimeError):
    """The provider was reachable but the rewrite failed."""


@runtime_checkable
class Rewriter(Protocol):
    """Anything that can turn a document plus its report into a cleaner document."""

    name: str

    def rewrite(self, text: str, report: Report) -> str: ...


SYSTEM_PROMPT = """\
You are a careful copy editor. You revise documents so they read as plain, \
specific writing by a person who knows the subject.

Rules:
- Keep the meaning, facts, numbers, names and claims. Do not add new claims, \
examples or opinions.
- Keep the document's structure and format: headings, lists, tables, links, \
markdown, code blocks and inline code stay as they are, unless a listed issue \
is about that formatting.
- Fix the issues listed by the linter, using its suggestions as hints, not \
as templates. Also fix similar problems it missed.
- Prefer cutting to rewording. Shorter is fine.
- Vary sentence length naturally. Avoid em dashes; use commas, colons or \
separate sentences.
- Do not mention the linter, the edits, or yourself.

Return only the revised document inside <rewritten> and </rewritten> tags."""


def build_user_prompt(text: str, report: Report) -> str:
    lines = [
        f"The style linter scored this document {report.score:.0f}/100 "
        f"({report.label}). Its findings:",
        "",
    ]
    findings = report.findings[:MAX_PROMPT_FINDINGS]
    if not findings:
        lines.append("- (none; just tighten the prose)")
    for f in findings:
        line, _ = line_col(report.text, f.span.start)
        snippet = " ".join(f.span.slice(report.text).split())
        if len(snippet) > 80:
            snippet = snippet[:77] + "..."
        hint = f" Suggestion: {f.suggestion}" if f.suggestion else ""
        lines.append(f'- line {line} [{f.detector}] {f.message}. Text: "{snippet}".{hint}')
    if len(report.findings) > MAX_PROMPT_FINDINGS:
        lines.append(
            f"- ...and {len(report.findings) - MAX_PROMPT_FINDINGS} more of the same kinds."
        )
    lines += ["", "<document>", text, "</document>"]
    return "\n".join(lines)


def extract_rewritten(raw: str) -> str:
    """Pull the text out of ``<rewritten>`` tags, tolerating a missing closing tag."""
    start_tag, end_tag = "<rewritten>", "</rewritten>"
    start = raw.find(start_tag)
    if start == -1:
        return raw.strip()
    body = raw[start + len(start_tag) :]
    end = body.rfind(end_tag)
    if end != -1:
        body = body[:end]
    return body.strip("\n")
