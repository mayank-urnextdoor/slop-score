"""Rewrite provider backed by Claude through the official Anthropic SDK.

This module imports ``anthropic`` lazily so the rest of slop-score works
without the optional ``llm`` extra installed.
"""

from __future__ import annotations

import importlib.util
import os
from typing import Any

from ..models import Report
from .base import (
    SYSTEM_PROMPT,
    RewriteError,
    RewriteUnavailable,
    build_user_prompt,
    extract_rewritten,
)

DEFAULT_MODEL = "claude-sonnet-5-5"
_FALLBACK_BETA = "server-side-fallback-2026-07-01"


def _credentials_present() -> bool:
    return bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"))


class ClaudeRewriter:
    """Rewrites a document with Claude.

    Pass ``client`` to inject a pre-configured (or fake) client; otherwise one
    is created from the environment. The request opts into server-side
    refusal fallbacks (``fallbacks="default"``), so a request that the primary
    model declines is retried on a fallback model inside the same call.
    """

    name = "anthropic"

    def __init__(
        self,
        model: str = DEFAULT_MODEL,
        *,
        client: Any | None = None,
        max_tokens: int = 16000,
        use_fallbacks: bool = True,
    ) -> None:
        self.model = model
        self.max_tokens = max_tokens
        self.use_fallbacks = use_fallbacks
        if client is None:
            # Check for the SDK and the key before importing the SDK: the import
            # is slow, and a missing key should be reported straight away.
            if importlib.util.find_spec("anthropic") is None:
                raise RewriteUnavailable(
                    "the Anthropic SDK is not installed; install the extra with "
                    "pip install 'slop-score[llm] @ git+https://github.com/mayank-urnextdoor/slop-score'"
                )
            if not _credentials_present():
                raise RewriteUnavailable("ANTHROPIC_API_KEY is not set")
            import anthropic

            client = anthropic.Anthropic()
        self._client = client

    def rewrite(self, text: str, report: Report) -> str:
        try:
            import anthropic

            api_errors: tuple[type[BaseException], ...] = (anthropic.APIError,)
        except ImportError:  # only reachable with an injected client
            api_errors = ()

        request: dict[str, Any] = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "system": SYSTEM_PROMPT,
            "messages": [{"role": "user", "content": build_user_prompt(text, report)}],
        }
        try:
            if self.use_fallbacks:
                response = self._client.beta.messages.create(
                    **request, betas=[_FALLBACK_BETA], fallbacks="default"
                )
            else:
                response = self._client.messages.create(**request)
        except api_errors as exc:
            raise RewriteError(f"Anthropic API request failed: {exc}") from exc

        stop_reason = getattr(response, "stop_reason", None)
        if stop_reason == "refusal":
            raise RewriteError("the model declined to rewrite this document")
        if stop_reason == "max_tokens":
            raise RewriteError(
                f"the rewrite hit the {self.max_tokens}-token output limit; "
                "split the document and rewrite it in parts"
            )
        raw = "".join(
            block.text for block in response.content if getattr(block, "type", None) == "text"
        )
        rewritten = extract_rewritten(raw)
        if not rewritten.strip():
            raise RewriteError("the model returned an empty rewrite")
        return rewritten
