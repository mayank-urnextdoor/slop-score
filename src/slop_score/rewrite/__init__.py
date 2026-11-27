"""Optional LLM-assisted rewriting.

The core linter never needs a model. This package defines a tiny
:class:`Rewriter` protocol and ships one provider (Claude via the Anthropic
SDK). Adding another provider means writing a class with a ``name`` and a
``rewrite(text, report)`` method and registering it in :data:`PROVIDERS`.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from .base import RewriteError, Rewriter, RewriteUnavailable, build_user_prompt, extract_rewritten


def _make_claude(model: str | None, **kwargs: Any) -> Rewriter:
    from .claude import DEFAULT_MODEL, ClaudeRewriter

    return ClaudeRewriter(model or DEFAULT_MODEL, **kwargs)


PROVIDERS: dict[str, Callable[..., Rewriter]] = {"anthropic": _make_claude}


def get_rewriter(provider: str = "anthropic", model: str | None = None, **kwargs: Any) -> Rewriter:
    """Build a rewriter, raising :class:`RewriteUnavailable` if it cannot run."""
    try:
        factory = PROVIDERS[provider]
    except KeyError as exc:
        raise RewriteUnavailable(
            f"unknown rewrite provider {provider!r} (available: {', '.join(PROVIDERS)})"
        ) from exc
    return factory(model, **kwargs)


__all__ = [
    "PROVIDERS",
    "RewriteError",
    "RewriteUnavailable",
    "Rewriter",
    "build_user_prompt",
    "extract_rewritten",
    "get_rewriter",
]
