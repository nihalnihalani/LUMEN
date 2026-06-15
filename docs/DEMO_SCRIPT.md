# Demo video script (≤ 3:00)

Goal: show the EdgeAgent thesis — perceive on the edge, reason on Qwen Cloud,
act locally, and **degrade gracefully offline** — for neonatal screening.

## Setup
- `.\start_edge.ps1` (cloud + local fallback). Open http://localhost:3000 .
- Have the edge badge (bottom-right) visible the whole time.
- Open the supervisor view in a second tab: http://localhost:3000/supervisor.html .

## Beats

**0:00–0:20 — Problem.** One line: 2.3M newborns die within 28 days, mostly where
a CHW is the only health contact and the network is unreliable. "LUMEN Edge runs
on Qwen Cloud, and keeps working when the connection doesn't."

**0:20–1:10 — Cloud assessment.** Set a patient id in the badge. Run a guided
encounter (use saved sample images / `data/test_images`): capture, cry recording,
respiratory count. Show the reasoning screen: the **Visual / Audio / Classifier**
agents stream their checks; the badge shows **Qwen Cloud ✓** with latency. End on
the 🔴/🟡/🟢 classification + a tool-computed dose (note: "computed in code, hard
WHO caps").

**1:10–1:45 — Edge failover.** Turn off Wi-Fi (or toggle **Privacy: force
on-device**). Run another quick assessment. The badge flips to **Local fallback**;
narrate that reasoning now runs on the fine-tuned **Qwen3-VL-4B + LUMEN-Q LoRA**
on-device — the assessment still completes. Show the badge's "N queued".

**1:45–2:10 — Reconnect & sync.** Turn Wi-Fi back on; click **Sync now**. The
queued encounter uploads to **Alibaba Cloud OSS** (show the count drop; optionally
the OSS console object).

**2:10–2:40 — Triage / human-in-the-loop.** Switch to the supervisor tab: the RED
case is in the escalation queue. Acknowledge and **Resolve / sign off**.

**2:40–3:00 — Memory + close.** Re-open the same patient id; show the assessment
referencing prior visits (jaundice trend). One line on impact: 6M CHWs, works
offline, open source. Cut.

## B-roll / proof (separate clip)
FC console with the function + HTTP trigger, `curl /api/edge/status` returning
`cloud: ok`, and the new `encounters/<id>/record.json` object in OSS.
