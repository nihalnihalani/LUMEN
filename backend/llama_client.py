"""
Compatibility shim — routes legacy `stream_chat_completion` calls through the
edge–cloud FailoverRouter.

The original LUMEN backend imported these three names from `llama_client`. We
keep the surface identical so the orchestration code stays readable, but every
call now flows through the router (Qwen Cloud with local Qwen3-VL-4B fallback)
and carries an assessment `role` so the right model is selected per stage.
"""

from typing import AsyncGenerator, Optional

from providers import get_router
from providers.base import ROLE_CLASSIFY
from providers.openai_compat import build_multimodal_content  # re-export

__all__ = ["build_multimodal_content", "check_server_health", "stream_chat_completion"]


async def check_server_health() -> dict:
    """Return an aggregate edge/cloud health snapshot (used at startup & /runtime/check)."""
    status = await get_router().status()
    cloud_ok = status["cloud"].get("status") == "ok"
    local_ok = status["local"].get("status") == "ok"
    if cloud_ok or local_ok:
        return {
            "status": "ok",
            "active": status["active"],
            "url": "qwen-cloud" if status["active"] == "cloud" else "local-llama",
            "cloud": status["cloud"],
            "local": status["local"],
        }
    return {
        "status": "error",
        "message": "Neither Qwen Cloud nor the local model is reachable.",
        "cloud": status["cloud"],
        "local": status["local"],
    }


async def stream_chat_completion(
    messages: list[dict],
    tools: Optional[list[dict]] = None,
    max_tokens: int = 4096,
    role: str = ROLE_CLASSIFY,
    privacy_sensitive: bool = False,
) -> AsyncGenerator[dict, None]:
    """Drop-in replacement for the original client, now with edge↔cloud routing."""
    async for event in get_router().stream_chat(
        messages=messages,
        role=role,
        tools=tools,
        max_tokens=max_tokens,
        privacy_sensitive=privacy_sensitive,
    ):
        yield event
