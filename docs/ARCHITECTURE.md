# LUMEN Edge — Architecture

**Track 5 · EdgeAgent.** A CHW's phone/laptop is an edge device that *perceives*
via camera + microphone sensors, *reasons* primarily via **Qwen Cloud**, and
*acts locally* with deterministic WHO clinical skills — degrading gracefully to
an on-device **Qwen3-VL-4B + LUMEN-Q LoRA** when the network is weak or absent.

## System diagram

```mermaid
flowchart LR
  subgraph EDGE["Edge device (CHW laptop / phone)"]
    FE["Frontend (Vite/TS, MD3)\ncamera · cry rec · resp count\nconnection/failover badge\nsupervisor triage view"]
    BE["FastAPI orchestrator\n(can also run in cloud)"]
    RT["FailoverRouter\n(connectivity / latency / privacy)"]
    LOCAL["llama.cpp\nQwen3-VL-4B + LUMEN-Q LoRA"]
    STT["Whisper.cpp STT"]
    TTS["Piper TTS"]
    OQ[("offline queue")]
  end

  subgraph CLOUD["Alibaba Cloud"]
    FC["Function Compute 3.0\n(same FastAPI image)"]
    DS["Model Studio / DashScope\nqwen3-vl-plus · qwen3-omni-flash · qwen3.7-plus"]
    OSS[("OSS\nencounters/<id>/record.json")]
  end

  FE -->|SSE| BE --> RT
  RT -->|online| DS
  RT -->|offline / privacy| LOCAL
  BE --> STT & TTS
  BE -->|sync on reconnect| OSS
  RT -. queue when offline .-> OQ -. flush .-> OSS
  FE -. or talks to .-> FC --> DS
  FC --> OSS
```

## The agent society (per assessment)

| Agent | Role | Model (cloud → local) |
|------|------|------|
| **MemoryAgent** | recall prior visits; inject jaundice/weight trends + recurring signs | — (file store) |
| **Visual Agent** | 13 visual danger signs from the 7 captures | `qwen3-vl-plus` → Qwen3-VL-4B |
| **Audio & Verbal Agent** | 8 audio/verbal signs (cry, resp rate, report) | `qwen3-omni-flash` → Whisper+local |
| **Classifier Agent** | WHO IMNCI synthesis + **MCP clinical skills** (tool calls) | `qwen3.7-plus` → Qwen3-VL-4B |
| **Triage Agent** | arbitrate LLM vs 2 LightGBM heads (safety authority); escalate RED/YELLOW | deterministic |

Every Visual/Audio/Classifier call is dispatched by the **FailoverRouter**, which
emits `routing` / `provider` / `failover` events so the UI shows an honest
cloud/local badge.

## Edge–cloud failover policy
1. `FORCE_LOCAL` / `privacy_sensitive` / `DISABLE_CLOUD` ⇒ **local only** (data never leaves the device).
2. Else a cached cloud health probe (reachability + latency) decides the order.
3. If the chosen provider can't *start* a stream (connect/timeout), the router
   transparently degrades to the other one — no lost assessment.
4. Completed encounters mirror to **OSS**; if offline they enter the local queue
   and flush on reconnect (`POST /api/edge/sync`).

## Why this is more than a model swap
- **Sophisticated Qwen Cloud use** — per-role flagship selection + the **MCP
  clinical-skills server** (`backend/mcp_skills/`) consumed by **Qwen-Agent**.
- **Engineering** — one provider interface, two backends, a tested streaming
  core shared by both, graceful degradation, offline queue, human-in-the-loop
  triage.
- **Impact** — the LoRA makes the offline path clinically trustworthy, so the
  system works where the network doesn't — exactly where these babies are.

## Mobile — the same EdgeAgent on a phone
A phone is the canonical EdgeAgent device. `mobile/` wraps the web UI as a
Capacitor Android app pointing at the Alibaba Cloud backend (cloud path), with an
on-device **Qwen3-VL-4B + LUMEN-Q LoRA** fallback via llama.cpp `mtmd` (the same
bridge approach as the original LUMEN Mobile, since llama.cpp supports Qwen3-VL)
or **Alibaba MNN**. Same failover, same offline queue, on the device a CHW
already carries. See `mobile/README.md`.

## Key code
- Providers & router: `backend/providers/{base,cloud_qwen,local_qwen,router,openai_compat}.py`
- Orchestrator & agents: `backend/agents/{orchestrator,specialists,qwen_agent_runtime}.py`
- MCP skills: `backend/mcp_skills/clinical_skills_server.py` (wraps `backend/tools.py`)
- Memory / triage: `backend/memory/patient_memory.py`, `backend/triage/escalation.py`
- Alibaba Cloud: `backend/cloud/oss_client.py`, `deploy/`
- LoRA: `training/train_qwen_vl.py`, `training/convert_to_gguf.ps1`, `training/evaluate_inference.py`
