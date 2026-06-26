"""
OpenAI-Compatible Streaming Core
================================
Shared low-level client used by BOTH providers, because both Qwen Cloud
(DashScope `compatible-mode`) and the local llama.cpp `llama-server` speak the
OpenAI `/chat/completions` protocol. The only differences are the base URL, the
auth header, the model id, and (for Omni audio models) a small `extra_body`.

This module is a generalized port of the original LUMEN `llama_client.py`:
  - multimodal content construction (images + audio + text)
  - SSE streaming of deltas
  - reasoning/thinking-block stripping (Gemma `<|channel>` and Qwen `<think>`)
  - tool-call detection (native deltas + text-embedded STRUCTURED_SUMMARY_JSON)
  - the execute-and-resume tool loop

Keeping one battle-tested streaming core means cloud and local paths behave
identically, which is what makes graceful edge↔cloud failover safe.
"""

import json
import re
import httpx
from typing import AsyncGenerator, Optional

from tools import TOOL_DEFINITIONS, execute_tool

# ── Reasoning/thinking-block stripping ──
# Different model families wrap chain-of-thought differently. We strip them from
# conversation history (best practice) while still streaming them to the UI.
_THINKING_PATTERNS = [
    re.compile(r"<\|channel\>thought\n[\s\S]*?<channel\|\>", re.MULTILINE),  # Gemma 4
    re.compile(r"<think>[\s\S]*?</think>", re.MULTILINE),                    # Qwen3
]


def strip_thinking(content: str) -> str:
    """Remove reasoning blocks from model output before re-use in history."""
    if not content:
        return content
    out = content
    for pat in _THINKING_PATTERNS:
        out = pat.sub("", out)
    return out.strip()


def _allowed_tool_names(tools: list[dict] | None) -> set[str]:
    source = tools or TOOL_DEFINITIONS
    names: set[str] = set()
    for tool in source:
        name = tool.get("function", {}).get("name")
        if name:
            names.add(name)
    return names


def _json_candidates_after_marker(content: str, marker: str) -> list[str]:
    """Collect one-line JSON candidates after a marker (e.g. STRUCTURED_SUMMARY_JSON)."""
    lines = content.splitlines()
    candidates: list[str] = []
    marker_lower = marker.lower()
    for i, line in enumerate(lines):
        if marker_lower not in line.lower():
            continue
        after = line.lower().split(marker_lower, 1)
        original_after = line[len(line) - len(after[-1]):].strip(" :")
        if original_after:
            candidates.append(original_after)
        for follow in lines[i + 1:i + 5]:
            follow = follow.strip()
            if follow.startswith("{") or follow.startswith("["):
                candidates.append(follow)
    return candidates


def extract_text_tool_calls(content: str, tools: list[dict] | None = None) -> list[dict]:
    """Parse text-embedded tool requests (STRUCTURED_SUMMARY_JSON / TOOL_REQUESTS)."""
    allowed = _allowed_tool_names(tools)
    if not content or not allowed:
        return []

    parsed_blocks: list[object] = []
    for marker in ("STRUCTURED_SUMMARY_JSON", "TOOL_REQUESTS"):
        for candidate in _json_candidates_after_marker(content, marker):
            try:
                parsed_blocks.append(json.loads(candidate))
            except json.JSONDecodeError:
                continue

    calls: list[dict] = []
    seen: set[tuple[str, str]] = set()
    for block in parsed_blocks:
        items = block
        if isinstance(block, dict):
            items = block.get("tool_requests", [])
        if not isinstance(items, list):
            continue
        for item in items:
            if not isinstance(item, dict):
                continue
            name = item.get("name") or item.get("tool_name") or item.get("function")
            args = item.get("arguments") or item.get("parameters") or {}
            if name not in allowed or not isinstance(args, dict):
                continue
            key = (name, json.dumps(args, sort_keys=True))
            if key in seen:
                continue
            seen.add(key)
            calls.append({
                "id": f"text_call_{len(calls)}",
                "type": "function",
                "function": {"name": name, "arguments": json.dumps(args, ensure_ascii=False)},
            })
            if len(calls) >= 5:
                return calls
    return calls


def build_multimodal_content(
    text: str,
    images: dict[str, str] | None = None,
    audio_b64: str | None = None,
) -> list[dict]:
    """
    Build the OpenAI multimodal content array for a user message.
    Order: images first, then audio, then text (best practice for VL/Omni models).
    """
    content: list[dict] = []
    if images:
        for _name, b64_data in images.items():
            if not b64_data:
                continue
            if not b64_data.startswith("data:"):
                b64_data = f"data:image/jpeg;base64,{b64_data}"
            content.append({"type": "image_url", "image_url": {"url": b64_data}})
    if audio_b64:
        content.append({
            "type": "input_audio",
            "input_audio": {"data": audio_b64, "format": "wav"},
        })
    content.append({"type": "text", "text": text})
    return content


async def stream_openai_compatible(
    *,
    base_url: str,
    api_key: Optional[str],
    model: str,
    messages: list[dict],
    tools: list[dict] | None = None,
    max_tokens: int = 4096,
    sampling: dict | None = None,
    extra_body: dict | None = None,
    read_timeout: float = 300.0,
) -> AsyncGenerator[dict, None]:
    """
    Stream a chat completion from any OpenAI-compatible endpoint and yield
    normalized events: {type: thinking|content|tool_call|tool_result|done|error}.

    Handles the tool-call loop: native tool-call deltas are executed locally and
    fed back for a final answer; text-embedded tool requests are executed once
    (deterministic tool cards) after the answer is already complete.
    """
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    payload: dict = {
        "model": model,
        "messages": messages,
        "max_tokens": max_tokens,
        "stream": True,
    }
    if sampling:
        payload.update(sampling)
    if tools:
        payload["tools"] = tools
    if extra_body:
        payload.update(extra_body)

    timeout = httpx.Timeout(connect=10.0, read=read_timeout, write=10.0, pool=10.0)

    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            accumulated_content = ""
            tool_calls_by_index: dict[int, dict] = {}

            async with client.stream(
                "POST", f"{base_url}/chat/completions", json=payload, headers=headers
            ) as response:
                if response.status_code != 200:
                    error_body = await response.aread()
                    yield {
                        "type": "error",
                        "message": f"{base_url} returned HTTP {response.status_code}: {error_body.decode(errors='replace')[:500]}",
                    }
                    return

                async for line in response.aiter_lines():
                    if not line.startswith("data: "):
                        continue
                    data = line[6:]
                    if data == "[DONE]":
                        break
                    try:
                        parsed = json.loads(data)
                    except json.JSONDecodeError:
                        continue

                    # DashScope (and other OpenAI-compatible servers) emit chunks
                    # with an empty `choices` array — keep-alive frames and the
                    # final usage-only frame. `.get("choices", [{}])` does NOT cover
                    # that (the key is present but empty), so guard explicitly.
                    choices = parsed.get("choices") or []
                    if not choices:
                        continue
                    choice = choices[0]
                    delta = choice.get("delta", {})

                    # Some Qwen models surface reasoning in a separate field.
                    if delta.get("reasoning_content"):
                        yield {"type": "thinking", "text": delta["reasoning_content"]}
                    if delta.get("content"):
                        chunk = delta["content"]
                        accumulated_content += chunk
                        yield {"type": "content", "text": chunk}

                    if delta.get("tool_calls"):
                        for tc_delta in delta["tool_calls"]:
                            idx = tc_delta.get("index", 0)
                            if idx not in tool_calls_by_index:
                                tool_calls_by_index[idx] = {
                                    "id": tc_delta.get("id", f"call_{idx}"),
                                    "type": "function",
                                    "function": {"name": "", "arguments": ""},
                                }
                            entry = tool_calls_by_index[idx]
                            if tc_delta.get("id"):
                                entry["id"] = tc_delta["id"]
                            fn = tc_delta.get("function", {})
                            if fn.get("name"):
                                entry["function"]["name"] += fn["name"]
                            if fn.get("arguments"):
                                entry["function"]["arguments"] += fn["arguments"]

            # ── Resolve tool calls ──
            final_tool_calls = list(tool_calls_by_index.values())
            text_tool_mode = False
            if not final_tool_calls and tools:
                final_tool_calls = extract_text_tool_calls(accumulated_content, tools)
                text_tool_mode = bool(final_tool_calls)

            if final_tool_calls:
                if not text_tool_mode:
                    messages.append({
                        "role": "assistant",
                        "content": strip_thinking(accumulated_content) if accumulated_content else None,
                        "tool_calls": final_tool_calls,
                    })

                for tc in final_tool_calls:
                    tool_name = tc["function"]["name"]
                    tool_args_str = tc["function"]["arguments"]
                    tool_id = tc["id"]
                    try:
                        tool_args = json.loads(tool_args_str) if isinstance(tool_args_str, str) else tool_args_str
                    except json.JSONDecodeError:
                        tool_args = {}

                    yield {"type": "tool_call", "tool_name": tool_name, "arguments": tool_args, "tool_call_id": tool_id}
                    result = execute_tool(tool_name, tool_args)
                    yield {"type": "tool_result", "tool_name": tool_name, "result": result, "tool_call_id": tool_id}

                    if not text_tool_mode:
                        messages.append({
                            "role": "tool",
                            "tool_call_id": tool_id,
                            "content": json.dumps(result),
                        })

                if text_tool_mode:
                    yield {"type": "done"}
                    return

                # ── Resume so the model can incorporate tool results ──
                followup_payload = dict(payload)
                followup_payload["messages"] = messages
                followup_payload["max_tokens"] = 2048
                followup_payload.pop("tools", None)
                async with httpx.AsyncClient(timeout=timeout) as followup_client:
                    async with followup_client.stream(
                        "POST", f"{base_url}/chat/completions", json=followup_payload, headers=headers
                    ) as response:
                        async for line in response.aiter_lines():
                            if not line.startswith("data: "):
                                continue
                            data = line[6:]
                            if data == "[DONE]":
                                break
                            try:
                                parsed = json.loads(data)
                            except json.JSONDecodeError:
                                continue
                            choices = parsed.get("choices") or []
                            if not choices:
                                continue
                            delta = choices[0].get("delta", {})
                            if delta.get("content"):
                                yield {"type": "content", "text": delta["content"]}

            yield {"type": "done"}

    except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
        yield {"type": "error", "category": "connect", "message": f"Cannot connect to {base_url}: {exc}"}
    except httpx.ReadTimeout:
        yield {"type": "error", "category": "timeout", "message": f"Inference timed out ({read_timeout}s) at {base_url}."}
    except Exception as exc:  # pragma: no cover - defensive
        yield {"type": "error", "category": "unknown", "message": f"Streaming error: {type(exc).__name__}: {exc}"}
