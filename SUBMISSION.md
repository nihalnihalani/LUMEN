# Submission checklist — Global AI Hackathon with Qwen Cloud

**Project:** LUMEN Edge · **Track 5: EdgeAgent** · License: Apache-2.0

## Required deliverables
- [x] **Public code repo + OSS license** — `LICENSE` (Apache-2.0) at repo root.
- [x] **Uses Qwen models on Qwen Cloud** — `backend/providers/cloud_qwen.py`
      (DashScope: `qwen3-vl-plus`, `qwen3-omni-flash`, `qwen3.7-plus`).
- [x] **Backend on Alibaba Cloud + proof code file** — `deploy/` (Function
      Compute 3.0) and **`backend/cloud/oss_client.py`** (OSS `oss2` SDK).
      See `docs/ALIBABA_DEPLOYMENT.md`.
- [x] **Architecture diagram** — `docs/ARCHITECTURE.md` (mermaid + tables).
- [x] **Text description** — `Writeup.md` + `README.md`.
- [x] **Track identified** — EdgeAgent (Track 5).
- [ ] **≤3-min demo video** — record per `docs/DEMO_SCRIPT.md`, upload public (YouTube).
- [ ] **Proof-of-deployment recording** — FC console + `curl /api/edge/status` +
      OSS object appearing (separate short clip; see ALIBABA_DEPLOYMENT.md).
- [ ] *(optional)* **Blog post** — Qwen Cloud journey (eligible for $500 prize).

## Before recording
- [ ] `copy .env.example .env`; set `DASHSCOPE_API_KEY` (+ OSS keys for sync).
- [ ] `pip install -r backend/requirements.txt`; `cd backend && python selftest_router.py --chat` (expect a cloud answer).
- [x] On-device base model downloaded — `models/qwen3-vl-4b-base-IQ4_XS.gguf`
      + `models/qwen3-vl-4b-mmproj.gguf` (Unsloth). The offline path works now with
      the stock base; you still need a Qwen3-VL-capable `runtime/bin/llama-server.exe`.
- [ ] *(better offline accuracy)* train + export the LUMEN-Q LoRA
      (`training/TRAINING_GUIDE.md`) → `models/qwen3-vl-4b-lumen-q-IQ4_XS.gguf` (auto-preferred).
- [ ] *(optional)* build the deploy image — `docker build -f deploy/Dockerfile -t lumen-edge .`
- [ ] Capture real screenshots for `docs/figure1_architecture.png`,
      `figure2_reasoning.png`, `figure3_results.png` (referenced by the writeup).

## How the build maps to the judging rubric
| Criterion (weight) | Where it shows up |
|---|---|
| **Technical depth & Qwen Cloud API use (30%)** | Per-role flagship model selection via DashScope; **MCP clinical-skills server** (`backend/mcp_skills/`) consumed by **Qwen-Agent** (`backend/agents/qwen_agent_runtime.py`); fine-tuned Qwen3-VL-4B. |
| **Innovation & architecture (30%)** | One provider interface, two backends, shared tested streaming core; connectivity/latency/privacy **failover router** with graceful degradation; offline queue + OSS sync; multi-agent orchestration. |
| **Problem value & impact (25%)** | 2.3M preventable neonatal deaths; works where the network doesn't; productizable across all IMNCI flows. |
| **Presentation & docs (15%)** | `README.md`, `Writeup.md`, `docs/ARCHITECTURE.md`, `docs/ALIBABA_DEPLOYMENT.md`, the live edge badge + supervisor view. |

## "Significantly updated" statement (rules requirement)
LUMEN Edge is a substantial rework of a prior offline-only project (Google Gemma
hackathon). New for this hackathon: the entire model layer (Qwen Cloud +
Qwen3-VL-4B), the edge↔cloud failover router, the multi-agent + MCP/Qwen-Agent
layer, longitudinal patient memory, supervisor triage, Alibaba Cloud deployment
(Function Compute + OSS), and the Qwen3-VL-4B LUMEN-Q LoRA. The frozen original
is never modified; reusable clinical logic was copied in.
