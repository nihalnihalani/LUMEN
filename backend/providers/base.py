"""
Model Provider Interface
========================
A `ModelProvider` is anything that can stream an OpenAI-style chat completion
for a given assessment *role* (visual / audio / classify / coach). LUMEN Edge
has two: `CloudQwenProvider` (DashScope) and `LocalQwenProvider` (llama.cpp).
The `FailoverRouter` chooses between them per call.
"""

from abc import ABC, abstractmethod
from typing import AsyncGenerator, Optional


# Assessment roles → used to pick the best-fit model per stage.
ROLE_VISUAL = "visual"
ROLE_AUDIO = "audio"
ROLE_CLASSIFY = "classify"
ROLE_COACH = "coach"
ALL_ROLES = (ROLE_VISUAL, ROLE_AUDIO, ROLE_CLASSIFY, ROLE_COACH)


class ProviderUnavailable(Exception):
    """Raised when a provider cannot serve a request (offline, no key, etc.)."""


class ModelProvider(ABC):
    """Abstract streaming chat provider."""

    #: short id used in events / logs ("cloud" | "local")
    name: str = "provider"
    #: human label for the UI ("Qwen Cloud" | "Local Qwen3-VL-4B")
    label: str = "provider"

    @abstractmethod
    def is_configured(self) -> bool:
        """Cheap, synchronous check that the provider *could* be used at all."""

    @abstractmethod
    async def health(self, timeout: float = 2.5) -> dict:
        """Probe reachability. Returns {status: ok|error, latency_ms, ...}."""

    @abstractmethod
    def stream_chat(
        self,
        *,
        messages: list[dict],
        role: str,
        tools: Optional[list[dict]] = None,
        max_tokens: int = 4096,
    ) -> AsyncGenerator[dict, None]:
        """Yield normalized streaming events (see openai_compat.stream_openai_compatible)."""
