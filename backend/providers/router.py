"""
Edge–Cloud Failover Router
==========================
The heart of the EdgeAgent design. For every reasoning call it decides whether
to use **Qwen Cloud** or the **local Qwen3-VL-4B** model, based on:

  * policy   — FORCE_LOCAL / privacy-sensitive / DISABLE_CLOUD ⇒ local only
  * health   — a cached cloud reachability + latency probe
  * fallback — if the chosen provider cannot *start* a stream, transparently
               degrade to the other one (graceful degradation under weak network)

It emits a ``routing`` event (decision + reason) and, when it degrades, a
``failover`` event, so the edge UI can show an honest cloud/local badge.
"""

import time
from typing import AsyncGenerator, Optional

import config
from .base import ModelProvider, ProviderUnavailable
from .cloud_qwen import CloudQwenProvider
from .local_qwen import LocalQwenProvider

# Event types that mean a provider has actually started producing output and a
# clean restart on the other provider is no longer possible.
_PRODUCED_TYPES = {"content", "thinking", "tool_call", "tool_result"}
# Error categories that mean "couldn't even start" → safe to fail over.
_STARTUP_ERROR_CATEGORIES = {"connect", "timeout"}


class FailoverRouter:
    def __init__(self) -> None:
        self.cloud = CloudQwenProvider()
        self.local = LocalQwenProvider()
        self._cloud_probe: dict | None = None
        self._cloud_probe_ts: float = 0.0

    # ── Health ──────────────────────────────────────────────────────────────
    async def _cloud_health(self) -> dict:
        now = time.monotonic()
        if self._cloud_probe is not None and (now - self._cloud_probe_ts) < config.CLOUD_PROBE_TTL:
            return self._cloud_probe
        probe = await self.cloud.health(timeout=config.CLOUD_PROBE_TIMEOUT)
        self._cloud_probe = probe
        self._cloud_probe_ts = now
        return probe

    def _invalidate_cloud_probe(self) -> None:
        self._cloud_probe = None
        self._cloud_probe_ts = 0.0

    async def status(self) -> dict:
        """Full connectivity snapshot for the edge UI / /api/edge/status."""
        cloud = await self.cloud.health(timeout=config.CLOUD_PROBE_TIMEOUT)
        local = await self.local.health(timeout=config.CLOUD_PROBE_TIMEOUT)
        active = "cloud" if (cloud.get("status") == "ok" and self._cloud_allowed(False)) else "local"
        return {
            "active": active,
            "policy": {
                "force_local": config.FORCE_LOCAL,
                "disable_cloud": config.DISABLE_CLOUD,
            },
            "cloud": cloud,
            "local": local,
        }

    # ── Routing policy ──────────────────────────────────────────────────────
    def _cloud_allowed(self, privacy_sensitive: bool) -> bool:
        if config.FORCE_LOCAL or config.DISABLE_CLOUD or privacy_sensitive:
            return False
        return self.cloud.is_configured()

    async def _provider_order(self, privacy_sensitive: bool) -> tuple[list[ModelProvider], str]:
        """Return (ordered providers to try, human-readable reason)."""
        if not self._cloud_allowed(privacy_sensitive):
            reason = (
                "privacy-sensitive encounter → local only" if privacy_sensitive
                else "forced local (FORCE_LOCAL/DISABLE_CLOUD)" if (config.FORCE_LOCAL or config.DISABLE_CLOUD)
                else "cloud not configured → local only"
            )
            return [self.local], reason

        probe = await self._cloud_health()
        if probe.get("status") == "ok":
            latency = probe.get("latency_ms", 0) / 1000.0
            if latency and latency > config.CLOUD_LATENCY_BUDGET:
                return [self.local, self.cloud], f"cloud slow ({latency:.1f}s > budget) → prefer local"
            return [self.cloud, self.local], f"cloud healthy ({probe.get('latency_ms')}ms)"
        return [self.local, self.cloud], f"cloud unreachable ({probe.get('message', 'probe failed')}) → local"

    # ── Streaming with failover ─────────────────────────────────────────────
    async def stream_chat(
        self,
        *,
        messages: list[dict],
        role: str,
        tools: Optional[list[dict]] = None,
        max_tokens: int = 4096,
        privacy_sensitive: bool = False,
    ) -> AsyncGenerator[dict, None]:
        order, reason = await self._provider_order(privacy_sensitive)
        yield {
            "type": "routing",
            "role": role,
            "candidates": [p.name for p in order],
            "reason": reason,
        }

        last_error: dict | None = None
        for idx, provider in enumerate(order):
            has_more = idx < len(order) - 1
            produced = False
            try:
                async for event in provider.stream_chat(
                    messages=list(messages), role=role, tools=tools, max_tokens=max_tokens
                ):
                    etype = event.get("type")
                    if etype in _PRODUCED_TYPES:
                        produced = True
                    if etype == "error":
                        last_error = event
                        startup_failure = event.get("category") in _STARTUP_ERROR_CATEGORIES
                        if provider.name == "cloud":
                            self._invalidate_cloud_probe()
                        # Fail over only if we can still cleanly restart elsewhere.
                        if has_more and not produced and startup_failure:
                            yield {
                                "type": "failover",
                                "from": provider.name,
                                "to": order[idx + 1].name,
                                "reason": event.get("message", "provider unavailable"),
                            }
                            break  # try next provider
                        yield event
                        return
                    yield event
                else:
                    # Generator finished without break → success.
                    return
            except ProviderUnavailable as exc:
                last_error = {"type": "error", "message": str(exc)}
                if provider.name == "cloud":
                    self._invalidate_cloud_probe()
                if has_more:
                    yield {
                        "type": "failover",
                        "from": provider.name,
                        "to": order[idx + 1].name,
                        "reason": str(exc),
                    }
                    continue
                break

        yield last_error or {"type": "error", "message": "No model provider could serve the request."}


# ── Singleton accessor ──
_router: FailoverRouter | None = None


def get_router() -> FailoverRouter:
    global _router
    if _router is None:
        _router = FailoverRouter()
    return _router
