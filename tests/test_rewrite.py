"""Tests for the LLM rewrite path. No network: the Anthropic client is faked."""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from typing import Any

import pytest

from slop_score import analyze
from slop_score.rewrite import (
    RewriteError,
    Rewriter,
    RewriteUnavailable,
    build_user_prompt,
    extract_rewritten,
    get_rewriter,
)
from slop_score.rewrite.claude import DEFAULT_MODEL, ClaudeRewriter


@dataclass
class Block:
    type: str
    text: str = ""


@dataclass
class Response:
    content: list[Block]
    stop_reason: str = "end_turn"


@dataclass
class FakeMessages:
    response: Response
    calls: list[dict[str, Any]] = field(default_factory=list)

    def create(self, **kwargs: Any) -> Response:
        self.calls.append(kwargs)
        return self.response


class FakeClient:
    def __init__(self, response: Response) -> None:
        self.messages = FakeMessages(response)
        self.beta = type("Beta", (), {"messages": FakeMessages(response)})()


def make_client(text: str, stop_reason: str = "end_turn") -> FakeClient:
    return FakeClient(Response([Block("thinking"), Block("text", text)], stop_reason))


def test_default_model_and_request_shape(sloppy_text: str) -> None:
    client = make_client("<rewritten>Plain text.</rewritten>")
    rewriter = ClaudeRewriter(client=client)
    assert isinstance(rewriter, Rewriter)
    result = rewriter.rewrite(sloppy_text, analyze(sloppy_text))
    assert result == "Plain text."
    (call,) = client.beta.messages.calls
    assert call["model"] == DEFAULT_MODEL == "claude-sonnet-5-5"
    assert call["fallbacks"] == "default"
    assert call["betas"] == ["server-side-fallback-2026-07-01"]
    assert "copy editor" in call["system"]
    prompt = call["messages"][0]["content"]
    assert "<document>" in prompt
    assert "Stock phrase" in prompt


def test_without_fallbacks_uses_plain_messages(sloppy_text: str) -> None:
    client = make_client("<rewritten>ok</rewritten>")
    ClaudeRewriter("claude-opus-5-5", client=client, use_fallbacks=False).rewrite(
        sloppy_text, analyze(sloppy_text)
    )
    (call,) = client.messages.calls
    assert call["model"] == "claude-opus-5-5"
    assert "fallbacks" not in call


@pytest.mark.parametrize(
    ("stop_reason", "message"), [("refusal", "declined"), ("max_tokens", "output limit")]
)
def test_bad_stop_reasons(stop_reason: str, message: str) -> None:
    rewriter = ClaudeRewriter(client=make_client("partial", stop_reason))
    with pytest.raises(RewriteError, match=message):
        rewriter.rewrite("Some text.", analyze("Some text."))


def test_empty_rewrite_is_an_error() -> None:
    rewriter = ClaudeRewriter(client=make_client("<rewritten>  </rewritten>"))
    with pytest.raises(RewriteError, match="empty"):
        rewriter.rewrite("Some text.", analyze("Some text."))


def test_api_errors_are_wrapped() -> None:
    anthropic = pytest.importorskip("anthropic")

    class Exploding(FakeMessages):
        def create(self, **kwargs: Any) -> Response:
            raise anthropic.APIConnectionError(request=None)  # type: ignore[arg-type]

    client = make_client("unused")
    client.beta.messages = Exploding(client.beta.messages.response)
    with pytest.raises(RewriteError, match="request failed"):
        ClaudeRewriter(client=client).rewrite("Text.", analyze("Text."))


def test_unavailable_without_key() -> None:
    pytest.importorskip("anthropic")
    with pytest.raises(RewriteUnavailable, match="ANTHROPIC_API_KEY"):
        get_rewriter()


def test_missing_key_is_reported_before_importing_sdk(monkeypatch: pytest.MonkeyPatch) -> None:
    # Regression: importing the SDK can take seconds, so a missing key must be
    # caught first. Pretend the SDK is installed but make importing it fail.
    monkeypatch.setattr("importlib.util.find_spec", lambda name: object())
    monkeypatch.setitem(sys.modules, "anthropic", None)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN", raising=False)
    with pytest.raises(RewriteUnavailable, match="ANTHROPIC_API_KEY is not set"):
        get_rewriter()


def test_unavailable_without_sdk(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "anthropic", None)  # makes `import anthropic` fail
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    with pytest.raises(RewriteUnavailable, match=r"slop-score\[llm\]"):
        get_rewriter()


def test_with_key_builds_real_client(monkeypatch: pytest.MonkeyPatch) -> None:
    pytest.importorskip("anthropic")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-not-used")
    rewriter = get_rewriter(model="claude-haiku-5-5")
    assert isinstance(rewriter, ClaudeRewriter)
    assert rewriter.model == "claude-haiku-5-5"


def test_unknown_provider() -> None:
    with pytest.raises(RewriteUnavailable, match="unknown rewrite provider"):
        get_rewriter("nope")


def test_extract_rewritten_variants() -> None:
    assert extract_rewritten("noise <rewritten>\nBody\n</rewritten> tail") == "Body"
    assert extract_rewritten("<rewritten>\nUnclosed") == "Unclosed"
    assert extract_rewritten("  No tags  ") == "No tags"


def test_prompt_lists_findings_with_lines(sloppy_text: str) -> None:
    prompt = build_user_prompt(sloppy_text, analyze(sloppy_text))
    assert "- line 3 [framing]" in prompt
    assert prompt.rstrip().endswith("</document>")
