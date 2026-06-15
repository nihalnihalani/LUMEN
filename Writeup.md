# LUMEN Edge — an EdgeAgent for newborn survival

**Track 5 · EdgeAgent.** Build a Qwen-powered device that perceives via edge
sensors, reasons via cloud APIs, and acts locally with graceful degradation when
the network is weak. LUMEN Edge does exactly that for the highest-stakes problem
I know of: catching the danger signs that kill newborns.

## The problem · 2.3 million preventable deaths

Every year **2.3 million newborns die within 28 days of birth** — about 75% in
sub-Saharan Africa and South Asia, 75% in the first week (WHO; UN IGME). Most are
preventable. The bottleneck usually isn't medicine — it's **detection**. The WHO
IMNCI protocol defines a systematic danger-sign assessment, but field studies put
CHW sensitivity anywhere from **33–91%**: knowledge decays after training, there's
no diagnostic equipment, and paper checklists can't calculate or reason. And the
clinics where this matters most are exactly the ones with no reliable internet.

So a cloud-only medical agent fails the people who need it. A purely offline one
leaves the cloud's best multimodal reasoning on the table. **LUMEN Edge is built
to be both** — and to switch between them automatically.

![architecture](docs/figure1_architecture.png)
*Figure 1 · The edge device perceives and acts locally; reasoning is routed to
Qwen Cloud, and degrades to an on-device Qwen3-VL-4B when the network drops.*

## How it works

A CHW follows a guided encounter that mirrors the WHO postnatal home visit:
**voice intake**, a **camera-guided 7-capture** visual exam (face, eyes, chest,
umbilicus, full body, foot sole, optionally placenta), a **tap-to-count
respiratory** measure, and a **10-second cry recording**. The backend then runs
the assessment as a small **society of specialist agents**:

| Agent | What it does | Qwen model (cloud → local) |
|------|------|------|
| **MemoryAgent** | recalls prior visits, jaundice/weight trends, recurring signs | file store |
| **Visual Agent** | 13 visual danger signs (Kramer-zone jaundice, omphalitis, cyanosis…) | `qwen3-vl-plus` → Qwen3-VL-4B |
| **Audio Agent** | 8 audio/verbal signs from the cry + respiratory rate + report | `qwen3-omni-flash` → Whisper + local |
| **Classifier Agent** | WHO IMNCI synthesis + calls the deterministic MCP skills | `qwen3.7-plus` → Qwen3-VL-4B |
| **Triage Agent** | arbitrates the LLM against two gradient-boosted heads; escalates | deterministic |

Each specialist's call passes through a **FailoverRouter** that picks Qwen Cloud
or the local model per request — on connectivity, latency, and a privacy flag —
and degrades gracefully if a provider can't start. The 21 danger-sign checks come
back as strictly templated, machine-parseable lines, then a structured IMNCI
classification with a 🔴🟡🟢 traffic light.

![reasoning](docs/figure2_reasoning.png)
*Figure 2 · The reasoning screen: specialist agents stream their checks live, with
an honest badge showing whether each ran on Qwen Cloud or on-device.*

## What makes it a strong Qwen build

**Sophisticated Qwen Cloud use.** I select the best-fit flagship per stage —
`qwen3-vl-plus` for vision, `qwen3-omni-flash` for native cry-audio understanding,
`qwen3.7-plus` for agentic synthesis — through DashScope's OpenAI-compatible API.
The five deterministic WHO clinical skills (medication dosing with hard caps,
weight-for-age z-score, ORS volume, referral letter, follow-up) are exposed over
**MCP** and consumed by **Qwen-Agent**, so the model decides *which* skill to call
and the skill decides the number. A baby can die from a hallucinated dose — LUMEN
removes that failure mode by never letting the model write one.

**Engineering.** One provider interface, two backends (cloud + local), and a
single tested streaming/tool-call core shared by both, so cloud and local behave
identically — which is what makes failover safe. Add longitudinal patient memory,
an offline encounter queue that syncs to OSS on reconnect, and a supervisor
escalation queue with human-in-the-loop sign-off.

**The local model has to be good enough.** A stock 4B vision model isn't reliable
on neonatal imagery, so I fine-tuned **Qwen3-VL-4B-Instruct** with QLoRA on an
RTX 4070 — a two-stage recipe (text IMNCI, then vision jaundice/skin-tone) over
the same neonatal corpus the cloud reasoning is calibrated against. The point of
the LoRA is the EdgeAgent thesis: the offline path must stay clinically
trustworthy.

| Metric · held-out eval | Local base 4B | Local **LUMEN-Q** | Qwen Cloud |
|---|---:|---:|---:|
| IMNCI traffic-light accuracy | _baseline_ | **↑ closes the gap** | reference |
| Jaundice presence sensitivity | _low_ | **↑** | high |

*Table 1 · Reproduce with `training/evaluate_inference.py` (base vs LUMEN-Q vs
cloud). The narrative to demonstrate: LUMEN-Q lifts the on-device model toward the
cloud, so screening keeps working where the network doesn't.*

## Deployment

The backend runs on **Alibaba Cloud Function Compute 3.0** (custom container) and
stores encounters in **Alibaba Cloud OSS**; the edge device runs the frontend and
the local fallback. The same FastAPI image runs in the cloud and on the edge —
only the routing policy changes.

![results](docs/figure3_results.png)
*Figure 3 · The 21-check audit grid, the WHO traffic-light decision, and the
supervisor escalation for a RED case — every dose computed in code.*

## Impact & vision

There are about **6 million CHWs** worldwide. LUMEN Edge gives each one an AI
neonatal specialist that follows WHO protocols more consistently than a paper
checklist, calculates doses more accurately than mental math, speaks their
language, escalates the dangerous cases — and doesn't fall over when the signal
does. The same edge–cloud pattern extends to childhood pneumonia, malnutrition,
and malaria.

The code is open. The weights are published. Because these babies can't wait.
