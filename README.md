# LUMEN Edge — Lifesaving Universal Monitoring for Every Newborn

> **AI neonatal danger-sign screening for community health workers — Qwen Cloud
> first, with on-device Qwen3-VL-4B fallback when the network isn't there.**
> Global AI Hackathon with Qwen Cloud · **Track 5: EdgeAgent** · Apache-2.0.

Every year **2.3 million newborns die within 28 days of birth**, ~75% in places
where the only health contact is a community health worker (CHW) with no doctor,
no lab — and often no reliable internet. LUMEN Edge turns the phone or laptop in
a CHW's pocket into an AI neonatal specialist that follows the WHO IMNCI protocol,
reasons with **Qwen Cloud's flagship multimodal models** when online, and **keeps
working on a fine-tuned local model when the connection drops**.

## Why EdgeAgent
The edge device **perceives** (camera + microphone sensors), **reasons via cloud
APIs** (DashScope), and **acts locally** (deterministic WHO clinical skills, TTS).
A connectivity/latency/privacy-aware **FailoverRouter** degrades gracefully to a
local **Qwen3-VL-4B + LUMEN-Q LoRA** — privacy-sensitive encounters never leave
the device, and offline encounters sync to Alibaba Cloud OSS on reconnect.

## What's in the box
- **Edge–cloud failover router** — Qwen Cloud ↔ local Qwen3-VL-4B, graceful
  degradation, offline encounter queue + OSS sync.
- **Multi-agent society** — Visual / Audio / Classifier / Triage specialists +
  a MemoryAgent, orchestrated per assessment.
- **MCP clinical skills** — the 5 deterministic WHO tools (dosing with hard caps,
  z-score, ORS, referral, follow-up) exposed over **MCP** and consumed by
  **Qwen-Agent**.
- **Longitudinal memory** — recall prior visits, jaundice/weight trends, recurring
  danger signs; injected into the assessment.
- **Alert-triage** — RED/YELLOW encounters escalate to a supervisor queue with
  human-in-the-loop sign-off.
- **LUMEN-Q LoRA** — Qwen3-VL-4B fine-tuned (QLoRA, RTX 4070) so the offline path
  matches the cloud on neonatal imagery.
- **Mobile** — the same edge↔cloud app on a phone (the canonical EdgeAgent
  device): a Capacitor shell over the web UI + on-device Qwen3-VL-4B via
  llama.cpp `mtmd` / Alibaba MNN. See [`mobile/README.md`](mobile/README.md).

## Quick start
```powershell
# 1) configure Qwen Cloud
copy .env.example .env       # set DASHSCOPE_API_KEY (and OSS keys for cloud sync)

# 2) backend deps (core). Optional: the Qwen-Agent + MCP extras
pip install -r backend\requirements.txt
#   pip install -r backend\requirements-agents.txt   # qwen-agent + MCP server

# 3) run (cloud-first; local fallback auto-starts if the GGUF is present)
.\start_edge.ps1
#   .\start_edge.ps1 -NoLocal     # cloud only
#   .\start_edge.ps1 -LocalOnly   # force on-device (privacy / offline demo)
```
Open http://localhost:3000 . Check routing at http://127.0.0.1:8000/api/edge/status .

Verify the cloud key + router without the UI:
```powershell
cd backend ; python selftest_router.py --chat
```

## Repository layout
```
backend/
  providers/   base · cloud_qwen (DashScope) · local_qwen (llama.cpp) · router (failover)
  agents/      orchestrator · specialists · qwen_agent_runtime (Qwen-Agent + MCP)
  mcp_skills/  clinical_skills_server.py   (MCP wrapper over tools.py)
  memory/      patient_memory.py           (longitudinal recall + trends)
  triage/      escalation.py               (supervisor queue, human-in-the-loop)
  cloud/       oss_client.py               (Alibaba Cloud OSS — proof of deployment)
  tools.py · ml/ · encounters.py · config.py · main.py
frontend/      Vite + TypeScript UI (camera, cry, resp counter, 12 languages)
training/      train_qwen_vl.py · convert_to_gguf.ps1 · evaluate_inference.py
deploy/        Dockerfile · s.yaml (Function Compute 3.0)
docs/          ARCHITECTURE.md · ALIBABA_DEPLOYMENT.md
```

## Models (Qwen Cloud / DashScope, env-overridable)
| Role | Model | Why |
|------|-------|-----|
| Visual | `qwen3-vl-plus` | vision-language reasoning over the 7 captures |
| Audio | `qwen3-omni-flash` | native audio understanding of the cry recording |
| Classify | `qwen3.7-plus` | multimodal agent model: IMNCI + tool calling |
| Local fallback | `Qwen3-VL-4B-Instruct` + LUMEN-Q LoRA | on-device when offline |

## Deployment & proof
The reasoning path runs on **Qwen Cloud (Alibaba Cloud Model Studio / DashScope)** and is
**verified live** against the flagship models (`qwen3-vl-plus`, `qwen3-omni-flash`,
`qwen3.7-plus`). The backend is **deployable on Alibaba Cloud Function Compute 3.0** with
**OSS** storage: the container image and Serverless Devs spec are provided and verified to
build and run — see [`docs/ALIBABA_DEPLOYMENT.md`](docs/ALIBABA_DEPLOYMENT.md). Proof code
files: [`backend/providers/cloud_qwen.py`](backend/providers/cloud_qwen.py) (Qwen Cloud /
DashScope — exercised live) and [`backend/cloud/oss_client.py`](backend/cloud/oss_client.py)
(OSS via the `oss2` SDK).

## Safety & ethics
Decision-support only; every output is reviewed by the CHW and, for RED/YELLOW,
a supervisor. **All medication doses, z-scores, and ORS volumes are computed in
code with hard WHO safety caps** — the model never writes a dose. Patient data
stays local unless the user opts into cloud sync; privacy-sensitive encounters
are pinned on-device.

*Author: Marc Donovici · Apache-2.0*
