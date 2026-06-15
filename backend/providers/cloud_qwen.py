"""
Cloud Qwen Provider — Alibaba Cloud Model Studio (DashScope)
===========================================================
Primary reasoning path. Talks to the DashScope **OpenAI-compatible** endpoint
(`/compatible-mode/v1`) with a `DASHSCOPE_API_KEY`, selecting the best Qwen
model per assessment role:

    visual   → qwen3-vl-plus     (vision-language reasoning over the captures)
    audio    → qwen3-omni-flash  (native audio understanding of the cry)
    classify → qwen3.7-plus      (multimodal agent model: IMNCI + tool calling)

This file (together with ``cloud/oss_client.py``) is the **proof-of-Alibaba-Cloud
deployment** code: it issues real calls to Alibaba Cloud Model Studio.
"""

import time
from typing import AsyncGenerator, Optional

import httpx

import config
from .base import ModelProvider, ProviderUnavailable
from .openai_compat import stream_openai_compatible


class CloudQwenProvider(ModelProvider):
    name = "cloud"
    label = "Qwen Cloud (DashScope)"

    def __init__(self) -> None:
        self.base_url = config.QWEN_BASE_URL.rstrip("/")
        self.api_key = config.DASHSCOPE_API_KEY

    def is_configured(self) -> bool:
        return bool(self.api_key) and not config.DISABLE_CLOUD

    async def health(self, timeout: float = 2.5) -> dict:
        """Probe DashScope by listing models (cheap, authenticated)."""
        if not self.is_configured():
            return {"status": "error", "provider": self.name, "message": "DASHSCOPE_API_KEY not set or cloud disabled"}
        started = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                resp = await client.get(
                    f"{self.base_url}/models",
                    headers={"Authorization": f"Bearer {self.api_key}"},
                )
            latency_ms = round((time.perf_counter() - started) * 1000, 1)
            if resp.status_code == 200:
                return {"status": "ok", "provider": self.name, "label": self.label, "latency_ms": latency_ms}
            return {"status": "error", "provider": self.name, "latency_ms": latency_ms,
                    "message": f"HTTP {resp.status_code}"}
        except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout) as exc:
            return {"status": "error", "provider": self.name, "message": f"unreachable: {exc}"}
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
        if not self.is_configured():
            raise ProviderUnavailable("Qwen Cloud not configured (DASHSCOPE_API_KEY missing).")

        model = config.cloud_model_for_role(role)
        sampling = dict(config.SAMPLING)
        extra_body: dict = {"seed": config.SAMPLING_SEED}

        # Omni models stream audio + text by default through compatible-mode; we
        # only want text output for clinical parsing.
        if role in config.AUDIO_MODEL_ROLES:
            extra_body["modalities"] = ["text"]

        yield {"type": "provider", "provider": self.name, "label": self.label, "model": model, "role": role}
        async for event in stream_openai_compatible(
            base_url=self.base_url,
            api_key=self.api_key,
            model=model,
            messages=messages,
            tools=tools,
            max_tokens=max_tokens,
            sampling=sampling,
            extra_body=extra_body,
        ):
            yield event
