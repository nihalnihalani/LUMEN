# Alibaba Cloud deployment & proof

LUMEN Edge's "online brain" calls **Qwen Cloud (Alibaba Cloud Model Studio /
DashScope)** for reasoning — this path is **verified live**. The backend is **built to
run on Alibaba Cloud Function Compute 3.0** and to store encounters in **Alibaba Cloud
OSS**; that deployment is **deployment-ready** (the container image and Serverless Devs
spec below build and run). This doc covers how to deploy it and the proof artifacts.

> **Credentials note.** The hackathon **Qwen Cloud** account provides a DashScope **API
> key** (`sk-...`) for *model inference only*. **Function Compute and OSS live on a
> separate Alibaba Cloud International account** and need an **AccessKey pair** (`LTAI...`),
> not the `sk-...` key. So the Qwen Cloud reasoning path works with the hackathon key alone;
> deploying the backend to FC + OSS additionally requires that AccessKey.

## What runs where
- **Function Compute (FC 3.0, custom container)** — the FastAPI orchestrator +
  FailoverRouter + agents. Calls **Qwen Cloud (DashScope)** for reasoning.
- **OSS** — encounter records (and the offline-queue sync target).
- **Edge device** (CHW laptop/phone) — frontend + the local Qwen3-VL-4B fallback.
  The cloud instance never runs a local model (`DISABLE_CLOUD=0`, no GGUF).

```
Edge device ──HTTPS──> FC 3.0 (lumen-edge-backend) ──> DashScope (Qwen Cloud)
                                  │
                                  └──> OSS (encounters/<id>/record.json)
```

## Prerequisites
- Alibaba Cloud account + a **RAM user** AccessKey with FC + OSS + ACR access.
- A **DashScope API key** (Model Studio → API-KEY).
- An **OSS bucket** (e.g. `lumen-edge-encounters`) in `ap-southeast-1`.
- Docker, and `npm i -g @serverless-devs/s`.

## 1. Build & push the image
```bash
docker build -f deploy/Dockerfile -t lumen-edge .
# tag + push to Alibaba Container Registry (ACR)
docker tag lumen-edge registry.ap-southeast-1.aliyuncs.com/<ns>/lumen-edge:latest
docker push registry.ap-southeast-1.aliyuncs.com/<ns>/lumen-edge:latest
```

## 2. Deploy with Serverless Devs
Set the image in `deploy/s.yaml`, then:
```bash
export DASHSCOPE_API_KEY=sk-...
export OSS_ACCESS_KEY_ID=...
export OSS_ACCESS_KEY_SECRET=...
s deploy
```
This creates the `lumen-edge-backend` function + an HTTP trigger and prints a
public URL. Point the frontend's `API_BASE` at that URL.

> SSE note: FC 3.0 custom-container web functions support response streaming.
> If your account/region restricts streaming, deploy the same container to a
> small **ECS** instance instead (`docker run -p 80:9000 lumen-edge`) — the code
> is identical; only the host changes. OSS + DashScope usage (the proof) is the
> same either way.

## 3. Smoke test the deployed backend
```bash
curl https://<fc-url>/api/health
curl https://<fc-url>/api/edge/status      # shows cloud=ok and oss.enabled=true
```

## Proof-of-deployment artifacts (for submission)
The rules ask for **a link to a repo code file that uses Alibaba Cloud services
and APIs**, plus a short recording. Use:

1. **`backend/providers/cloud_qwen.py`** — calls **Alibaba Cloud Model Studio
   (DashScope / Qwen Cloud)**; exercised live against `qwen3-vl-plus`,
   `qwen3-omni-flash`, and `qwen3.7-plus`. *(primary proof)*
2. **`backend/cloud/oss_client.py`** — uses the Alibaba Cloud **OSS `oss2` SDK**
   to store/sync encounters. *(secondary; needs an Alibaba Cloud International
   AccessKey to run against a live bucket)*
3. **`deploy/s.yaml` + `deploy/Dockerfile`** — the Function Compute deployment
   (image verified to build + run).

**Recording checklist:**
- *(achievable with the Qwen Cloud key — primary proof)* Show the app served by Qwen
  Cloud: `cd backend && python selftest_router.py --chat` printing
  `serving via: cloud / qwen3.7-plus`, and/or the live cloud badge during an assessment.
- *(optional — only with an Alibaba Cloud International account)* FC console showing the
  `lumen-edge-backend` function + the HTTP trigger URL; `curl https://<fc-url>/api/edge/status`
  returning `cloud: ok`; one assessment through the deployed URL, then the new
  `encounters/<id>/record.json` object in the **OSS console**.
