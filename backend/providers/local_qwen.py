"""
Local Qwen Provider — llama.cpp serving Qwen3-VL-4B + LUMEN-Q LoRA
=================================================================
Edge fallback path. When the network is weak/absent (or the user forces local
for privacy), reasoning runs entirely on-device against a llama.cpp
`llama-server` hosting the **fine-tuned** Qwen3-VL-4B-Instruct model.

The stock 4B model is not reliable enough on neonatal medical imagery; the
LUMEN-Q LoRA (see ``training/train_qwen_vl.py``) is what lets the offline path
stay clinically trustworthy. The audio role degrades to text-only here (the
local VL model has no audio encoder) — the orchestrator first transcribes the
cry/intake with offline Whisper.cpp and passes text instead.
"""

import time
from typing import AsyncGenerator, Optional

import httpx

import config
from .base import ModelProvider, ProviderUnavailable, ROLE_AUDIO
from .openai_compat import stream_openai_compatible


class LocalQwenProvider(ModelProvider):
    name = "local"
    label = "Local Qwen3-VL-4B + LUMEN-Q LoRA"

    def __init__(self) -> None:
        self.base_url = config.LOCAL_LLAMA_URL.rstrip("/") + "/v1"
        self.health_url = config.LOCAL_LLAMA_URL.rstrip("/") + "/health"
        self.model = config.LOCAL_MODEL_NAME

    def is_configured(self) -> bool:
        # The local server is optional; "configured" just means a URL exists.
        return bool(config.LOCAL_LLAMA_URL)

    async def health(self, timeout: float = 2.5) -> dict:
        started = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                resp = await client.get(self.health_url)
            latency_ms = round((time.perf_counter() - started) * 1000, 1)
            if resp.status_code == 200:
                return {"status": "ok", "provider": self.name, "label": self.label, "latency_ms": latency_ms}
            return {"status": "error", "provider": self.name, "latency_ms": latency_ms,
                    "message": f"HTTP {resp.status_code}"}
        except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout):
            return {"status": "error", "provider": self.name, "message": "llama-server not running"}
        except Exception as exc:  # pragma: no cover
            return {"status": "error", "provider": self.name, "message": str(exc)}

    async def stream_chat(
        self,
        *,
        messages: list[dict],
        role: str,
        tools: Optional[list[dict]] = None,
        max_tokens: int = 4096,
    ) -> AsyncGenerator[dict, None]:
        if role == ROLE_AUDIO:
            # The local VL model has no audio encoder. Strip any input_audio parts
            # so the call still works on the (Whisper-transcribed) text content.
            messages = _strip_audio_parts(messages)

        sampling = dict(config.SAMPLING)
        sampling["seed"] = config.SAMPLING_SEED

        yield {"type": "provider", "provider": self.name, "label": self.label, "model": self.model, "role": role}
        try:
            async for event in stream_openai_compatible(
                base_url=self.base_url,
                api_key=None,
                model=self.model,
                messages=messages,
                tools=tools,
                max_tokens=max_tokens,
                sampling=sampling,
            ):
                yield event
        except (httpx.ConnectError, httpx.ConnectTimeout):
            raise ProviderUnavailable("Local llama-server not reachable.")


def _strip_audio_parts(messages: list[dict]) -> list[dict]:
    """Return a copy of messages with any input_audio content parts removed."""
    cleaned: list[dict] = []
    for msg in messages:
        content = msg.get("content")
        if isinstance(content, list):
            parts = [p for p in content if not (isinstance(p, dict) and p.get("type") == "input_audio")]
            cleaned.append({**msg, "content": parts})
        else:
            cleaned.append(msg)
    return cleaned
