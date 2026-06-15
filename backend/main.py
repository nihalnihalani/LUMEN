"""
LUMEN Edge — FastAPI Backend
============================
Orchestration layer for the edge–cloud hybrid. Provides endpoints for:
  - Edge/cloud health + routing status
  - Neonatal assessments with SSE streaming (3 specialist passes)
  - Encounter persistence, longitudinal memory, supervisor triage
  - Clinical tool execution

Every reasoning call flows through the FailoverRouter, which prefers
**Qwen Cloud** (DashScope) and degrades gracefully to a **local Qwen3-VL-4B +
LUMEN-Q LoRA** when the network is weak/absent or the encounter is marked
privacy-sensitive.

Architecture:
  Frontend (:3000) → Backend (:8000) → FailoverRouter
                                          ├─ Qwen Cloud (DashScope)
                                          └─ local llama-server (:8080)
"""

import json
import asyncio
import base64
import mimetypes
import re
import tempfile
import uuid
from datetime import datetime, timezone
from typing import Optional
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, JSONResponse, Response

from config import (
    BACKEND_HOST, BACKEND_PORT,
    WHISPER_API_URL, PIPER_API_URL, PIPER_VOICES,
    TRAINING_CURRICULUM_DIR, TRAINING_PROGRESS_DIR,
)
from models import AssessmentRequest, EncounterRecord, TrainingAttempt, TrainingCoachRequest
from llama_client import check_server_health, stream_chat_completion
from providers import get_router
from providers.base import ROLE_COACH
from tools import TOOL_DEFINITIONS
from encounters import EncounterStore
from agents.orchestrator import assessment_stream  # multi-agent assessment pipeline
from agents.specialists import AGENTS
from memory import get_patient_memory
from triage import get_escalation_queue
from cloud import get_oss_client


# Input validation limits. Prevent runaway requests from filling memory or
# wedging the inference server.
MAX_IMAGE_B64_BYTES = 12 * 1024 * 1024        # ~9MB raw JPEG
MAX_AUDIO_B64_BYTES = 60 * 1024 * 1024        # ~45MB raw audio (60s of WAV)
MAX_VIDEO_FRAMES = 20                          # 10s @ 2fps
MAX_INTAKE_TEXT_LEN = 8000                     # ~1500 words

# Encounter IDs are generated server-side as VGL-YYYYMMDD-HHMMSS-<4hex>.
# Reject anything that doesn't match -- this is also our path-traversal guard.
_ENCOUNTER_ID_RE = re.compile(r"^VGL-\d{8}-\d{6}-[a-f0-9]{4}$")


def _validate_encounter_id(eid: str) -> None:
    if not _ENCOUNTER_ID_RE.match(eid):
        raise HTTPException(
            status_code=400,
            detail="Invalid encounter ID format.",
        )


def _check_b64_size(label: str, value: Optional[str], limit: int) -> None:
    if value and len(value) > limit:
        raise HTTPException(
            status_code=413,
            detail=f"{label} exceeds size limit ({limit} chars base64).",
        )


def _validate_assessment_request(req: AssessmentRequest) -> None:
    """Reject oversized or malformed assessment payloads before they hit the model."""
    if req.intake_text and len(req.intake_text) > MAX_INTAKE_TEXT_LEN:
        raise HTTPException(
            status_code=413,
            detail=f"intake_text exceeds {MAX_INTAKE_TEXT_LEN} chars.",
        )
    for name in (
        "image_face", "image_eyes", "image_chest", "image_umbilicus",
        "image_body", "image_foot", "image_placenta",
    ):
        _check_b64_size(name, getattr(req, name), MAX_IMAGE_B64_BYTES)
    _check_b64_size("audio_clip", req.audio_clip, MAX_AUDIO_B64_BYTES)
    if len(req.video_frames) > MAX_VIDEO_FRAMES:
        raise HTTPException(
            status_code=413,
            detail=f"video_frames exceeds {MAX_VIDEO_FRAMES} frames.",
        )
    for i, frame in enumerate(req.video_frames):
        _check_b64_size(f"video_frames[{i}]", frame, MAX_IMAGE_B64_BYTES)


# ── Initialize persistence ──
encounter_store = EncounterStore()

# Training mode file-backed curriculum/progress.
TRAINING_MODULES_FILE = TRAINING_CURRICULUM_DIR / "modules.json"
TRAINING_ASSETS_DIR = TRAINING_CURRICULUM_DIR / "assets"
TRAINING_PROGRESS_FILE = TRAINING_PROGRESS_DIR / "progress.json"


# ── App lifecycle ──
@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown events for the FastAPI app."""
    print("=" * 60)
    print("  LUMEN Backend Starting")
    print("  Lifesaving Universal Monitoring for Every Newborn")
    print("=" * 60)
    
    # Check if llama-server is available
    health = await check_server_health()
    if health["status"] == "ok":
        print(f"  [OK] llama-server is running at {health['url']}")
    else:
        print(f"  [WARN] llama-server not detected: {health['message']}")
        print(f"         Start it separately or use start_lumen.ps1")
    
    print(f"  Data directory: {len(encounter_store.list_encounters())} encounters")
    print("=" * 60)
    yield
    print("LUMEN Backend shutting down.")


# ── Create FastAPI app ──
app = FastAPI(
    title="LUMEN Edge API",
    description="Neonatal danger-sign assessment — Qwen Cloud with local Qwen3-VL-4B fallback",
    version="2.0.0",
    lifespan=lifespan,
)

# ── CORS middleware ──
# Allow the frontend dev server (port 3000) and any localhost origin
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Permissive for local dev — no auth needed
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ═══════════════════════════════════════════════════════════════
# Health & Status Endpoints
# ═══════════════════════════════════════════════════════════════

@app.get("/api/health")
async def health():
    """Backend health check. Always returns 200 if the backend is running."""
    return {"status": "ok", "service": "lumen-backend"}


@app.post("/api/runtime/check")
async def runtime_check():
    """
    Check edge/cloud reachability. The frontend calls this on startup to show
    the connection status (kept for backward compatibility).
    """
    result = await check_server_health()
    return result


@app.get("/api/edge/status")
async def edge_status():
    """
    Full edge–cloud routing snapshot for the connection/failover badge:
    which provider is active, per-provider health + latency, policy flags, and
    the OSS sync state (including how many encounters are queued offline).
    """
    status = await get_router().status()
    status["oss"] = get_oss_client().status()
    return status


@app.post("/api/edge/sync")
async def edge_sync():
    """Flush the offline encounter queue to Alibaba Cloud OSS (call on reconnect)."""
    return get_oss_client().flush()


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _load_training_curriculum() -> dict:
    """Load the public training curriculum from disk."""
    if not TRAINING_MODULES_FILE.exists():
        raise HTTPException(
            status_code=500,
            detail=f"Training curriculum missing: {TRAINING_MODULES_FILE}",
        )
    try:
        data = json.loads(TRAINING_MODULES_FILE.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=500, detail=f"Invalid training curriculum JSON: {exc}") from exc
    if not isinstance(data.get("modules"), list):
        raise HTTPException(status_code=500, detail="Training curriculum must contain a modules list.")
    return data


def _public_training_case(case: dict) -> dict:
    """Strip answer-only fields before sending a case to the browser."""
    return {k: v for k, v in case.items() if k != "answer_key"}


def _public_training_module(module: dict, include_cases: bool) -> dict:
    public = {k: v for k, v in module.items() if k != "cases"}
    cases = module.get("cases", [])
    public["case_count"] = len(cases)
    if include_cases:
        public["cases"] = [_public_training_case(case) for case in cases]
    return public


def _find_training_module(curriculum: dict, module_id: str) -> dict:
    for module in curriculum.get("modules", []):
        if module.get("id") == module_id:
            return module
    raise HTTPException(status_code=404, detail=f"Training module '{module_id}' not found.")


def _find_training_case(curriculum: dict, module_id: str, case_id: str) -> tuple[dict, dict]:
    module = _find_training_module(curriculum, module_id)
    for case in module.get("cases", []):
        if case.get("id") == case_id:
            return module, case
    raise HTTPException(status_code=404, detail=f"Training case '{case_id}' not found.")


def _load_training_progress() -> dict:
    if not TRAINING_PROGRESS_FILE.exists():
        return {"version": "1.0", "attempts": []}
    try:
        data = json.loads(TRAINING_PROGRESS_FILE.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {"version": "1.0", "attempts": []}
    if not isinstance(data.get("attempts"), list):
        data["attempts"] = []
    return data


def _save_training_progress(progress: dict) -> None:
    TRAINING_PROGRESS_DIR.mkdir(parents=True, exist_ok=True)
    progress["updated_at"] = _utc_now()
    progress["attempts"] = progress.get("attempts", [])[-500:]
    TRAINING_PROGRESS_FILE.write_text(
        json.dumps(progress, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )


def _option_labels(case: dict, option_ids: list[str]) -> list[dict]:
    option_by_id = {option.get("id"): option for option in case.get("options", [])}
    return [option_by_id[oid].get("label", {}) for oid in option_ids if oid in option_by_id]


def _selected_option_ids(attempt: TrainingAttempt) -> list[str]:
    selected = list(attempt.selected_option_ids)
    if attempt.selected_option_id:
        selected.append(attempt.selected_option_id)
    cleaned: list[str] = []
    for item in selected:
        item = (item or "").strip()
        if item and item not in cleaned:
            cleaned.append(item)
    return cleaned


def _grade_training_attempt(attempt: TrainingAttempt) -> dict:
    curriculum = _load_training_curriculum()
    _, case = _find_training_case(curriculum, attempt.module_id, attempt.case_id)
    option_ids = {option.get("id") for option in case.get("options", [])}
    selected_ids = _selected_option_ids(attempt)
    if not selected_ids:
        raise HTTPException(status_code=400, detail="No training option was selected.")
    invalid = [oid for oid in selected_ids if oid not in option_ids]
    if invalid:
        raise HTTPException(status_code=400, detail=f"Invalid option id(s): {invalid}")

    answer_key = case.get("answer_key", {})
    correct_ids = list(answer_key.get("correct_option_ids", []))
    if not correct_ids:
        raise HTTPException(status_code=500, detail=f"Training case '{case.get('id')}' has no answer key.")

    selected_set = set(selected_ids)
    correct_set = set(correct_ids)
    correct = selected_set == correct_set
    if correct:
        score = 100
    else:
        overlap = len(selected_set & correct_set)
        extra = len(selected_set - correct_set)
        score = max(0, round((overlap / len(correct_set)) * 100) - (extra * 25))

    return {
        "module_id": attempt.module_id,
        "case_id": attempt.case_id,
        "correct": correct,
        "score": score,
        "selected_option_ids": selected_ids,
        "correct_option_ids": correct_ids,
        "selected_labels": _option_labels(case, selected_ids),
        "correct_labels": _option_labels(case, correct_ids),
        "classification": answer_key.get("classification", ""),
        "rationale": answer_key.get("rationale", {}),
        "missed_signs": answer_key.get("missed_signs", []),
        "action": answer_key.get("action", {}),
        "memory_cue": answer_key.get("memory_cue", {}),
        "annotations": answer_key.get("annotations", []),
    }


def _record_training_attempt(attempt: TrainingAttempt, result: dict) -> None:
    progress = _load_training_progress()
    progress.setdefault("attempts", []).append(
        {
            "attempt_id": f"TRN-{uuid.uuid4().hex[:10]}",
            "timestamp": _utc_now(),
            "module_id": attempt.module_id,
            "case_id": attempt.case_id,
            "language": attempt.language,
            "selected_option_ids": result["selected_option_ids"],
            "correct": result["correct"],
            "score": result["score"],
            "classification": result.get("classification", ""),
        }
    )
    _save_training_progress(progress)


def _training_progress_summary(curriculum: dict) -> dict:
    progress = _load_training_progress()
    attempts = progress.get("attempts", [])
    best_by_case: dict[tuple[str, str], int] = {}
    for attempt in attempts:
        key = (attempt.get("module_id", ""), attempt.get("case_id", ""))
        best_by_case[key] = max(best_by_case.get(key, 0), int(attempt.get("score", 0)))

    total_cases = sum(len(module.get("cases", [])) for module in curriculum.get("modules", []))
    attempted_cases = len(best_by_case)
    correct_cases = sum(1 for score in best_by_case.values() if score >= 100)
    average_best_score = round(sum(best_by_case.values()) / total_cases, 1) if total_cases else 0.0

    module_stats = []
    recommended = None
    lowest_seen = 101
    for module in curriculum.get("modules", []):
        module_id = module.get("id", "")
        cases = module.get("cases", [])
        scores = [best_by_case.get((module_id, case.get("id", "")), 0) for case in cases]
        attempted = sum(1 for case in cases if (module_id, case.get("id", "")) in best_by_case)
        correct = sum(1 for score in scores if score >= 100)
        best_score = max(scores) if scores else 0
        module_stats.append(
            {
                "module_id": module_id,
                "case_count": len(cases),
                "attempted_cases": attempted,
                "correct_cases": correct,
                "best_score": best_score,
            }
        )
        for case, score in zip(cases, scores):
            case_id = case.get("id", "")
            if score == 0 and recommended is None:
                recommended = {
                    "module_id": module_id,
                    "case_id": case_id,
                    "module_title": module.get("title", {}),
                    "case_title": case.get("title", {}),
                    "reason": "new_case",
                }
            elif recommended is None and score < lowest_seen:
                lowest_seen = score
                recommended = {
                    "module_id": module_id,
                    "case_id": case_id,
                    "module_title": module.get("title", {}),
                    "case_title": case.get("title", {}),
                    "reason": "lowest_score",
                }

    return {
        "total_cases": total_cases,
        "attempted_cases": attempted_cases,
        "correct_cases": correct_cases,
        "average_best_score": average_best_score,
        "module_stats": module_stats,
        "recommended": recommended,
        "recent_attempts": list(reversed(attempts[-5:])),
    }


def _training_asset_whitelist(curriculum: dict) -> set[str]:
    asset_ids: set[str] = set()
    for module in curriculum.get("modules", []):
        for case in module.get("cases", []):
            asset_id = case.get("asset_id")
            if asset_id:
                asset_ids.add(asset_id)
    return asset_ids


@app.get("/api/training/modules")
async def list_training_modules():
    """List training modules without exposing answer keys."""
    curriculum = _load_training_curriculum()
    progress = _training_progress_summary(curriculum)
    stats = {item["module_id"]: item for item in progress["module_stats"]}
    modules = []
    for module in curriculum.get("modules", []):
        public = _public_training_module(module, include_cases=False)
        public["progress"] = stats.get(module.get("id", ""), {})
        modules.append(public)
    return {"modules": modules, "progress": progress}


@app.get("/api/training/modules/{module_id}")
async def get_training_module(module_id: str):
    """Return one training module with public cases only."""
    curriculum = _load_training_curriculum()
    module = _find_training_module(curriculum, module_id)
    progress = _training_progress_summary(curriculum)
    return {"module": _public_training_module(module, include_cases=True), "progress": progress}


@app.get("/api/training/progress")
async def get_training_progress():
    """Return aggregated training progress."""
    curriculum = _load_training_curriculum()
    return _training_progress_summary(curriculum)


@app.get("/api/training/assets/{asset_id}")
async def get_training_asset(asset_id: str):
    """Serve a whitelisted training asset without allowing path traversal."""
    if not re.match(r"^[A-Za-z0-9_.-]{1,80}$", asset_id):
        raise HTTPException(status_code=400, detail="Invalid training asset id.")
    curriculum = _load_training_curriculum()
    if asset_id not in _training_asset_whitelist(curriculum):
        raise HTTPException(status_code=404, detail="Training asset not found.")
    asset_path = (TRAINING_ASSETS_DIR / asset_id).resolve()
    asset_root = TRAINING_ASSETS_DIR.resolve()
    if asset_root not in asset_path.parents or not asset_path.exists():
        raise HTTPException(status_code=404, detail="Training asset not found.")
    media_type = mimetypes.guess_type(asset_path.name)[0] or "application/octet-stream"
    return Response(asset_path.read_bytes(), media_type=media_type)


@app.post("/api/training/attempts")
async def submit_training_attempt(attempt: TrainingAttempt):
    """Grade and persist a training attempt using server-side answer keys."""
    result = _grade_training_attempt(attempt)
    _record_training_attempt(attempt, result)
    return result


@app.post("/api/training/coach")
async def training_coach(request: TrainingCoachRequest):
    """Stream optional Gemma coaching after deterministic grading."""
    curriculum = _load_training_curriculum()
    module, case = _find_training_case(curriculum, request.module_id, request.case_id)
    result = _grade_training_attempt(request)

    prompt = {
        "module_title": module.get("title", {}),
        "case_title": case.get("title", {}),
        "case_prompt": case.get("prompt", {}),
        "selected_labels": result["selected_labels"],
        "correct_labels": result["correct_labels"],
        "classification": result.get("classification", ""),
        "rationale": result.get("rationale", {}),
        "missed_signs": result.get("missed_signs", []),
        "action": result.get("action", {}),
        "memory_cue": result.get("memory_cue", {}),
        "language": request.language,
    }

    messages = [
        {
            "role": "system",
            "content": (
                "You are LUMEN Training Coach, a CHW educator. This is a simulated "
                "training case, not a real patient. Compare the learner answer with "
                "the answer key. Give concise coaching only: what they got right or "
                "missed, the safest classification/action, and one memory cue. "
                "Use simple language for a community health worker. Do not add new "
                "medical facts beyond the provided answer key. Respond in the requested language."
            ),
        },
        {"role": "user", "content": json.dumps(prompt, ensure_ascii=False)},
    ]

    async def event_generator():
        async for event in stream_chat_completion(messages=messages, max_tokens=600, role=ROLE_COACH):
            yield f"data: {json.dumps(event)}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


# ═══════════════════════════════════════════════════════════════
# Assessment Endpoint — Multi-Agent Pipeline
# ═══════════════════════════════════════════════════════════════
# Delegates to agents/orchestrator.py, which runs the assessment as a society of
# specialist agents (Visual / Audio / Classifier / Triage) + a MemoryAgent, each
# routed through the edge–cloud FailoverRouter, then arbitrates with the ML
# ensemble and escalates RED/YELLOW to the supervisor triage queue.


@app.post("/api/assessments")
async def create_assessment(request: AssessmentRequest):
    """
    Multi-pass neonatal assessment pipeline.

    Streams SSE events including pass progress markers:
      pass_start, content, tool_call, tool_result, pass_complete, done, error
    """
    _validate_assessment_request(request)

    async def event_generator():
        # Delegate to the multi-agent orchestrator (Visual/Audio/Classifier/
        # Triage specialists + MemoryAgent + escalation). Every reasoning call
        # is routed through the edge-cloud FailoverRouter.
        async for event in assessment_stream(request):
            yield f"data: {json.dumps(event)}\n\n"


    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        }
    )


# ═══════════════════════════════════════════════════════════════
# Agent Society / Triage / Memory Endpoints
# ═══════════════════════════════════════════════════════════════

@app.get("/api/agents")
async def list_agents():
    """Expose the specialist agent society (for the UI + documentation)."""
    return {"agents": AGENTS}


@app.get("/api/triage/queue")
async def triage_queue(status: Optional[str] = "open"):
    """List the supervisor escalation queue (RED/YELLOW encounters)."""
    queue = get_escalation_queue()
    return {"items": queue.list(status), "stats": queue.stats()}


@app.post("/api/triage/{item_id}/acknowledge")
async def triage_acknowledge(item_id: str, body: dict):
    """Supervisor acknowledges an escalated case (human-in-the-loop)."""
    supervisor = (body or {}).get("supervisor", "supervisor")
    note = (body or {}).get("note", "")
    try:
        return get_escalation_queue().acknowledge(item_id, supervisor, note)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Triage item {item_id} not found")


@app.post("/api/triage/{item_id}/resolve")
async def triage_resolve(item_id: str, body: dict):
    """Supervisor signs off / resolves an escalated case."""
    supervisor = (body or {}).get("supervisor", "supervisor")
    note = (body or {}).get("note", "")
    outcome = (body or {}).get("outcome", "")
    try:
        return get_escalation_queue().resolve(item_id, supervisor, note, outcome)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Triage item {item_id} not found")


@app.get("/api/patients/{patient_id}/memory")
async def patient_memory(patient_id: str):
    """Longitudinal memory for a patient (prior visits, jaundice/weight trends)."""
    if not re.match(r"^[A-Za-z0-9_-]{1,64}$", patient_id):
        raise HTTPException(status_code=400, detail="Invalid patient id.")
    return get_patient_memory().recall(patient_id)


# ═══════════════════════════════════════════════════════════════
# Encounter Persistence Endpoints
# ═══════════════════════════════════════════════════════════════

# Encounter ID format: VGL-YYYYMMDD-HHMMSS-xxxx
_ENCOUNTER_ID_RE = re.compile(r"^VGL-\d{8}-\d{6}-[a-z0-9]{4}$")

def _validate_encounter_id(encounter_id: str) -> None:
    """Validate encounter ID format to prevent path traversal."""
    if not _ENCOUNTER_ID_RE.match(encounter_id):
        raise HTTPException(
            status_code=400,
            detail=f"Invalid encounter ID format: '{encounter_id}'. Expected VGL-YYYYMMDD-HHMMSS-xxxx",
        )


@app.get("/api/encounters")
async def list_encounters():
    """
    List all saved encounters (lightweight summaries).
    Returns the index with id, timestamp, classification, severity.
    """
    return encounter_store.list_encounters()


@app.get("/api/encounters/{encounter_id}")
async def get_encounter(encounter_id: str):
    """Get a specific encounter by ID, including full record."""
    _validate_encounter_id(encounter_id)
    record = encounter_store.get_encounter(encounter_id)
    if not record:
        raise HTTPException(status_code=404, detail=f"Encounter {encounter_id} not found")
    return record


@app.post("/api/encounters")
async def save_encounter(record: EncounterRecord):
    """
    Save a completed encounter to disk.

    The frontend sends the full encounter record after the assessment
    is complete. Images are saved as JPEG files in the encounter folder.
    """
    _validate_encounter_id(record.encounter_id)
    encounter_id = encounter_store.save_encounter(record)
    # EdgeAgent: mirror to Alibaba Cloud OSS, or queue locally if offline.
    sync = get_oss_client().sync_encounter(record.model_dump())
    return {"status": "saved", "encounter_id": encounter_id, "sync": sync}


@app.post("/api/encounters/{encounter_id}/images")
async def save_encounter_images(encounter_id: str, images: dict[str, str]):
    """
    Save captured images for an encounter.

    Accepts a dict of {image_name: base64_data} and saves them as JPEG
    files in the encounter's captures/ directory.
    """
    _validate_encounter_id(encounter_id)
    # Each image name becomes a filename, so it must be safe.
    safe_name_re = re.compile(r"^[a-zA-Z0-9_\-]{1,32}$")
    for name, b64 in images.items():
        if not safe_name_re.match(name):
            raise HTTPException(
                status_code=400,
                detail=f"Invalid image name '{name}': use alphanumerics, _ or - only.",
            )
        if b64 and len(b64) > MAX_IMAGE_B64_BYTES:
            raise HTTPException(
                status_code=413,
                detail=f"Image '{name}' exceeds size limit.",
            )

    record = encounter_store.get_encounter(encounter_id)
    if not record:
        raise HTTPException(status_code=404, detail=f"Encounter {encounter_id} not found")

    encounter_store.save_encounter(record, images=images)
    return {"status": "images_saved", "encounter_id": encounter_id}


# ═══════════════════════════════════════════════════════════════
# Tool Testing Endpoint (for development/debugging)
# ═══════════════════════════════════════════════════════════════

@app.post("/api/tools/{tool_name}")
async def test_tool(tool_name: str, arguments: dict):
    """
    Execute a clinical tool directly (for testing/debugging).
    In production, tools are called by the model via function calling.
    """
    from tools import execute_tool
    allowed = {td.get("function", {}).get("name") for td in TOOL_DEFINITIONS}
    allowed.discard(None)
    if tool_name not in allowed:
        raise HTTPException(
            status_code=404,
            detail=f"Unknown tool '{tool_name}'. Available: {sorted(allowed)}",
        )
    result = execute_tool(tool_name, arguments)
    return result


# ═══════════════════════════════════════════════════════════════
# Speech-to-Text (STT) Proxy — Whisper.cpp
# ═══════════════════════════════════════════════════════════════

@app.get("/api/stt/health")
async def stt_health():
    """Check if the Whisper.cpp STT server is available."""
    try:
        async with httpx.AsyncClient() as client:
            # Whisper.cpp server responds to GET / with a simple page
            res = await client.get(f"{WHISPER_API_URL}/", timeout=3.0)
            if res.status_code == 200:
                return {"status": "ok", "service": "whisper-cpp", "url": WHISPER_API_URL}
    except Exception:
        pass
    return {"status": "unavailable", "service": "whisper-cpp", "url": WHISPER_API_URL}


@app.post("/api/stt/transcribe")
async def stt_transcribe(body: dict):
    """
    Transcribe audio via Whisper.cpp.

    Accepts base64-encoded audio in the request body, sends it to
    Whisper.cpp's /inference endpoint as a multipart file upload,
    and returns the transcribed text.

    Body: { "audio": "<base64-encoded audio>", "language": "en" }
    Returns: { "text": "transcribed text" }
    """
    audio_b64 = body.get("audio")
    if not audio_b64:
        raise HTTPException(status_code=400, detail="Missing 'audio' field (base64)")

    language = body.get("language", "en")

    try:
        audio_bytes = base64.b64decode(audio_b64)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid base64 audio data")

    try:
        # Whisper.cpp server expects multipart form with a 'file' field
        async with httpx.AsyncClient() as client:
            files = {"file": ("audio.wav", audio_bytes, "audio/wav")}
            data = {"language": language, "response_format": "json"}
            res = await client.post(
                f"{WHISPER_API_URL}/inference",
                files=files,
                data=data,
                timeout=30.0,
            )

        if res.status_code != 200:
            raise HTTPException(
                status_code=502,
                detail=f"Whisper.cpp returned HTTP {res.status_code}"
            )

        result = res.json()
        text = result.get("text", "").strip()
        return {"text": text, "language": language}

    except httpx.ConnectError:
        raise HTTPException(
            status_code=503,
            detail="Whisper.cpp server not available. Check that it's running on port 8178."
        )
    except httpx.TimeoutException:
        raise HTTPException(
            status_code=504,
            detail="Whisper.cpp transcription timed out (30s limit)."
        )


# ═══════════════════════════════════════════════════════════════
# Text-to-Speech (TTS) Proxy — Piper
# ═══════════════════════════════════════════════════════════════

@app.get("/api/tts/health")
async def tts_health():
    """Check if the Piper TTS server is available."""
    try:
        async with httpx.AsyncClient() as client:
            res = await client.get(f"{PIPER_API_URL}/", timeout=3.0)
            if res.status_code == 200:
                return {"status": "ok", "service": "piper-tts", "url": PIPER_API_URL}
    except Exception:
        pass
    return {"status": "unavailable", "service": "piper-tts", "url": PIPER_API_URL}


@app.post("/api/tts/speak")
async def tts_speak(body: dict):
    """
    Generate speech audio via Piper TTS.

    Sends text to Piper's HTTP API and returns WAV audio.

    Body: { "text": "text to speak", "voice": "en_US-lessac-medium" }
    Returns: WAV audio bytes (audio/wav content type)
    """
    text = body.get("text")
    if not text:
        raise HTTPException(status_code=400, detail="Missing 'text' field")

    voice = body.get("voice", "en_US-lessac-medium")

    try:
        # Piper HTTP server: POST with JSON body, returns WAV audio
        async with httpx.AsyncClient() as client:
            res = await client.post(
                f"{PIPER_API_URL}/",
                json={"text": text, "voice": voice},
                timeout=15.0,
            )

        if res.status_code != 200:
            # Try alternative Piper API format (query parameters)
            async with httpx.AsyncClient() as client:
                res = await client.get(
                    f"{PIPER_API_URL}/",
                    params={"text": text, "voice": voice},
                    timeout=15.0,
                )

        if res.status_code != 200:
            raise HTTPException(
                status_code=502,
                detail=f"Piper TTS returned HTTP {res.status_code}"
            )

        return Response(
            content=res.content,
            media_type="audio/wav",
            headers={"Content-Disposition": "inline; filename=speech.wav"},
        )

    except httpx.ConnectError:
        raise HTTPException(
            status_code=503,
            detail="Piper TTS server not available. Check that it's running on port 5000."
        )
    except httpx.TimeoutException:
        raise HTTPException(
            status_code=504,
            detail="Piper TTS generation timed out (15s limit)."
        )


@app.get("/api/tts/voices")
async def tts_voices():
    """Return the available Piper voice mapping."""
    return {
        "voices": {k: v for k, v in PIPER_VOICES.items() if v},
        "fallback_languages": [k for k, v in PIPER_VOICES.items() if not v],
    }


# ═══════════════════════════════════════════════════════════════
# Entry Point
# ═══════════════════════════════════════════════════════════════

if __name__ == "__main__":
    import uvicorn
    
    print(f"Starting LUMEN backend on http://{BACKEND_HOST}:{BACKEND_PORT}")
    uvicorn.run(
        "main:app",
        host=BACKEND_HOST,
        port=BACKEND_PORT,
        reload=True,     # Auto-reload during development
        log_level="info"
    )
