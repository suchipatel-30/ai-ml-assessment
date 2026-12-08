"""Token estimation and context-window checks.

A *token* is the unit a model reads/writes (roughly 3-4 English characters).
Providers report exact usage after a call; this module gives a pre-call
estimate so we can (a) guard the context window and (b) fall back when a
provider does not report usage.
"""
from __future__ import annotations

import math
from typing import Iterable, Optional

from .errors import ContextLengthExceeded
from .types import Message

try:  # optional dependency
    import tiktoken

    _ENC = tiktoken.get_encoding("cl100k_base")
except Exception:  # pragma: no cover
    _ENC = None

PER_MESSAGE_OVERHEAD = 4  # role/formatting tokens per message (approximation)


def estimate_tokens(text: str) -> int:
    if not text:
        return 0
    if _ENC is not None:
        return len(_ENC.encode(text))
    return math.ceil(len(text) / 4)


def estimate_prompt_tokens(messages: Iterable[Message], system: Optional[str] = None) -> int:
    total = estimate_tokens(system or "")
    for m in messages:
        total += estimate_tokens(m.content) + PER_MESSAGE_OVERHEAD
    return total


def check_context(prompt_tokens: int, max_output_tokens: int, context_window: int) -> None:
    """Raise if prompt + requested output cannot fit in the model's window."""
    needed = prompt_tokens + max_output_tokens
    if needed > context_window:
        raise ContextLengthExceeded(
            f"Need ~{needed} tokens (prompt {prompt_tokens} + max_output {max_output_tokens}) "
            f"but context window is {context_window}."
        )
