"""
Multi-Agent Assessment Orchestrator
===================================
Runs the neonatal assessment as a society of specialist agents:

  MemoryAgent  → recall prior visits and inject a history block
  VisualAgent  → 13 visual danger signs        (Qwen role: visual)
  AudioAgent   → 8 audio / verbal danger signs (Qwen role: audio)
  Classifier   → WHO IMNCI synthesis + tools   (Qwen role: classify)
  TriageAgent  → arbitrate with the LightGBM ensemble + escalate

Every reasoning call goes through the FailoverRouter (Qwen Cloud ↔ local
Qwen3-VL-4B). The orchestrator yields a single SSE event stream that the
frontend already understands, plus agent/memory/triage framing events.
"""

import base64
from typing import AsyncGenerator

from config import PROMPT_PASS1_VISUAL, PROMPT_PASS2_VERBAL, PROMPT_PASS3_CLASSIFY
from llama_client import stream_chat_completion, build_multimodal_content
from tools import TOOL_DEFINITIONS
from providers.base import ROLE_VISUAL, ROLE_AUDIO, ROLE_CLASSIFY
from ml import ensemble
from memory import get_patient_memory
from triage import get_escalation_queue
from .specialists import AGENTS, parse_structured_summary, parse_jaundice_severity


def _collect_images(request) -> dict:
    images = {}
    for field, key in [
        ("image_face", "face"), ("image_eyes", "eyes"), ("image_chest", "chest"),
        ("image_umbilicus", "umbilicus"), ("image_body", "body"),
        ("image_foot", "foot"), ("image_placenta", "placenta"),
    ]:
        val = getattr(request, field, None)
        if val:
            images[key] = val
    return images


def _patient_context(request) -> str:
    parts = []
    if request.patient_age_days is not None:
        parts.append(f"Patient age: {request.patient_age_days} days")
    if request.patient_sex:
        parts.append(f"Patient sex: {request.patient_sex}")
    if request.patient_weight_kg is not None:
        parts.append(f"Patient weight: {request.patient_weight_kg} kg")
    if request.birth_setting:
        parts.append(f"Birth setting: {request.birth_setting}")
    return "\n".join(parts) if parts else "No patient metadata provided."


def _skipped_note(images: dict) -> str:
    steps = ["face", "eyes", "chest", "umbilicus", "body", "foot"]
    skipped = [s for s in steps if s not in images]
    return ("All standard image steps were captured." if not skipped
            else f"SKIPPED image steps (mark as NOT_TESTED): {', '.join(skipped)}")


async def assessment_stream(request) -> AsyncGenerator[dict, None]:
    """Yield orchestrated assessment events (dicts). main.py wraps them as SSE."""
    images = _collect_images(request)
    patient_ctx = _patient_context(request)
    skipped = _skipped_note(images)
    privacy = bool(getattr(request, "privacy_sensitive", False))
    patient_id = getattr(request, "patient_id", None)

    video_images = {}
    if getattr(request, "video_frames", None):
        for i, frame in enumerate(request.video_frames[:6]):
            video_images[f"respiratory_frame_{i+1}"] = frame

    # ── MemoryAgent: recall prior visits ──
    memory = get_patient_memory()
    memory_block = memory.build_context_block(patient_id)
    if memory_block:
        recall = memory.recall(patient_id)
        yield {"type": "memory_recall", **recall}

    served_by = {"provider": None}

    async def _run_agent(agent_id, label, system_prompt, user_content, role,
                         tools=None, max_tokens=1500, pass_no=None):
        """Stream one specialist; forward events, return accumulated text."""
        yield {"type": "agent_start", "agent": agent_id, "label": label}
        if pass_no is not None:  # backward-compat for the existing reasoning UI
            yield {"type": "pass_start", "pass": pass_no, "total": 3, "label": label}
        text = ""
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_content},
        ]
        async for event in stream_chat_completion(
            messages=messages, tools=tools, max_tokens=max_tokens,
            role=role, privacy_sensitive=privacy,
        ):
            etype = event.get("type")
            if etype == "provider":
                served_by["provider"] = event.get("provider")
            if etype == "done":
                continue
            if etype == "content":
                text += event.get("text", "")
            yield event
        if pass_no is not None:
            yield {"type": "pass_complete", "pass": pass_no}
        yield {"type": "agent_complete", "agent": agent_id, "text_len": len(text)}
        yield {"type": "_acc", "agent": agent_id, "text": text}  # internal carrier

    all_checks_text = ""

    # ── VisualAgent (Pass 1) ──
    p1 = memory_block + f"PATIENT DATA:\n{patient_ctx}\n\n{skipped}\n\n"
    p1 += ("Images provided: " + ", ".join(images.keys()) + "\nAnalyze each image for the 13 visual checks.\n"
           if images else "NO IMAGES PROVIDED. Mark ALL 13 visual checks as NOT_TESTED.\n")
    p1_content = build_multimodal_content(p1, {**images, **video_images} or None)
    pass1_text = ""
    async for ev in _run_agent("visual", "Visual Agent", PROMPT_PASS1_VISUAL, p1_content, ROLE_VISUAL, pass_no=1):
        if ev.get("type") == "_acc":
            pass1_text = ev["text"]; continue
        yield ev
    all_checks_text += pass1_text + "\n"

    # ── AudioAgent (Pass 2) ──
    p2 = memory_block + f"PATIENT DATA:\n{patient_ctx}\n\n"
    p2 += (f'CHW/Mother verbal report: "{request.intake_text}"\n\n' if request.intake_text
           else "No verbal report provided.\n\n")
    p2 += (f"Respiratory rate (tap-to-count): {request.respiratory_rate}/min "
           f"({request.respiratory_confidence} confidence, {request.breaths_counted} breaths)\n\n"
           if request.respiratory_rate is not None
           else "Respiratory rate: NOT MEASURED (mark fast breathing as NOT_TESTED)\n\n")
    p2 += ("Audio clip is attached. Analyze cry quality, grunting, stridor.\n" if request.audio_clip
           else "No audio clip provided. Mark cry quality/grunting as NOT_TESTED unless reported verbally.\n")
    p2_content = build_multimodal_content(p2, audio_b64=request.audio_clip)
    pass2_text = ""
    async for ev in _run_agent("audio", "Audio & Verbal Agent", PROMPT_PASS2_VERBAL, p2_content, ROLE_AUDIO, pass_no=2):
        if ev.get("type") == "_acc":
            pass2_text = ev["text"]; continue
        yield ev
    all_checks_text += pass2_text + "\n"

    # ── ClassifierAgent (Pass 3 + tools) ──
    p3 = (memory_block + f"PATIENT DATA:\n{patient_ctx}\n\n"
          f"COMPLETE DANGER SIGN CHECKLIST RESULTS:\n{all_checks_text}\n\n"
          "Based on the above 21 checks, provide the final IMNCI classification and action plan.\n")
    if request.intake_text:
        p3 += f'\nOriginal CHW report (for language detection): "{request.intake_text}"\n'
    pass3_text = ""
    async for ev in _run_agent("classify", "Classifier Agent", PROMPT_PASS3_CLASSIFY, p3,
                               ROLE_CLASSIFY, tools=TOOL_DEFINITIONS, max_tokens=2048, pass_no=3):
        if ev.get("type") == "_acc":
            pass3_text = ev["text"]; continue
        yield ev

    # ── TriageAgent: ensemble arbitration + escalation ──
    yield {"type": "agent_start", "agent": "triage", "label": "Triage Agent"}
    try:
        face_bytes = None
        if images.get("face"):
            face_bytes = base64.b64decode(images["face"].split(",", 1)[-1])
        ml_summary = ensemble.run(
            {
                "intake_text": request.intake_text,
                "respiratory_rate": request.respiratory_rate,
                "patient_weight_kg": request.patient_weight_kg,
                "patient_age_days": request.patient_age_days,
                "patient_sex": request.patient_sex,
            },
            pass3_text,
            jaundice_image=face_bytes,
        )
    except Exception as exc:
        ml_summary = {"available": False, "error": f"{type(exc).__name__}: {exc}"}
    yield {"type": "ml_ensemble", **ml_summary}

    summary = parse_structured_summary(pass3_text)
    final_tl = (ml_summary.get("final_traffic")
                if ml_summary.get("available") else summary.get("traffic_light")) or "UNCLEAR"
    jaundice_sev = None
    if isinstance(ml_summary.get("jaundice_gbm"), dict):
        jaundice_sev = ml_summary["jaundice_gbm"].get("severity")
    jaundice_sev = jaundice_sev or parse_jaundice_severity(pass1_text)

    yield {
        "type": "triage_decision",
        "traffic_light": final_tl,
        "classification": summary.get("classification") or ml_summary.get("final_classification"),
        "needs_supervisor_review": bool(ml_summary.get("needs_supervisor_review")),
        "served_by": served_by["provider"],
    }
    yield {"type": "agent_complete", "agent": "triage"}

    # ── MemoryAgent: persist this visit ──
    memory.append_event(patient_id, {
        "encounter_id": getattr(request, "encounter_id", None),
        "age_days": request.patient_age_days,
        "weight_kg": request.patient_weight_kg,
        "classification": summary.get("classification") or ml_summary.get("final_classification"),
        "traffic_light": final_tl,
        "danger_signs": summary.get("danger_signs", []),
        "jaundice_severity": jaundice_sev,
        "served_by": served_by["provider"],
    })

    # ── TriageAgent: escalate RED/YELLOW to the supervisor queue ──
    queue = get_escalation_queue()
    if queue.should_escalate(final_tl):
        item = queue.enqueue(
            traffic_light=final_tl,
            classification=summary.get("classification") or ml_summary.get("final_classification") or "",
            danger_signs=summary.get("danger_signs", []),
            encounter_id=getattr(request, "encounter_id", None),
            patient_id=patient_id,
            age_days=request.patient_age_days,
            served_by=served_by["provider"],
            language=request.language,
            summary=(pass3_text or "")[:600],
        )
        if item:
            yield {"type": "triage_enqueued", "item_id": item["id"], "priority": item["priority"]}

    yield {"type": "done"}
