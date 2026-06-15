"""
Longitudinal Patient Memory
===========================
Cross-visit memory for the EdgeAgent: before each assessment the orchestrator
recalls the patient's history (prior classifications, jaundice & weight trends,
recurring danger signs) and injects a compact context block into the specialist
prompts; after each assessment it appends a new memory event.

This is a deliberately small, file-backed, append-only store (one JSON per
patient under ``data/patient_memory/``) so it works fully offline on the edge
and survives the cloud being unreachable. It is independent of the full
``EncounterRecord`` the frontend saves, so recall stays reliable even if a visit
was completed offline.
"""

import json
import re
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from config import DATA_DIR

_MEM_DIR = DATA_DIR / "patient_memory"
_SAFE_ID = re.compile(r"[^A-Za-z0-9_-]")
_JAUNDICE_ORDER = ["normal", "mild", "moderate", "high", "severe"]


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


class PatientMemory:
    def __init__(self) -> None:
        _MEM_DIR.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

    def _path(self, patient_id: str) -> Path:
        safe = _SAFE_ID.sub("_", patient_id.strip())[:64] or "unknown"
        return _MEM_DIR / f"{safe}.json"

    def _load(self, patient_id: str) -> list[dict]:
        path = self._path(patient_id)
        if not path.exists():
            return []
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            return data if isinstance(data, list) else []
        except json.JSONDecodeError:
            return []

    # ── write ────────────────────────────────────────────────────────────────
    def append_event(self, patient_id: Optional[str], event: dict) -> None:
        """Append one assessment outcome to the patient's memory log."""
        if not patient_id:
            return
        event = {"timestamp": _utc_now(), **event}
        with self._lock:
            events = self._load(patient_id)
            events.append(event)
            events = events[-100:]  # cap history
            self._path(patient_id).write_text(
                json.dumps(events, indent=2, ensure_ascii=False), encoding="utf-8"
            )

    # ── read ─────────────────────────────────────────────────────────────────
    def recall(self, patient_id: Optional[str]) -> dict:
        """Return a structured summary of the patient's history."""
        if not patient_id:
            return {"has_history": False, "visits": 0}
        events = self._load(patient_id)
        if not events:
            return {"has_history": False, "visits": 0}

        jaundice_trend = [
            {"timestamp": e["timestamp"], "severity": e.get("jaundice_severity")}
            for e in events if e.get("jaundice_severity")
        ]
        weight_trend = [
            {"timestamp": e["timestamp"], "age_days": e.get("age_days"), "weight_kg": e.get("weight_kg")}
            for e in events if e.get("weight_kg") is not None
        ]
        recurring: dict[str, int] = {}
        for e in events:
            for sign in e.get("danger_signs", []) or []:
                key = str(sign).lower().strip()
                if key:
                    recurring[key] = recurring.get(key, 0) + 1
        recurring_signs = sorted(recurring.items(), key=lambda kv: kv[1], reverse=True)

        last = events[-1]
        return {
            "has_history": True,
            "visits": len(events),
            "first_seen": events[0]["timestamp"],
            "last_seen": last["timestamp"],
            "last_classification": last.get("classification"),
            "last_traffic_light": last.get("traffic_light"),
            "jaundice_trend": jaundice_trend,
            "jaundice_direction": _trend_direction(jaundice_trend),
            "weight_trend": weight_trend,
            "recurring_danger_signs": [s for s, _ in recurring_signs[:6]],
        }

    def build_context_block(self, patient_id: Optional[str]) -> str:
        """A short plain-text history block to prepend to the specialist prompts."""
        mem = self.recall(patient_id)
        if not mem.get("has_history"):
            return ""
        lines = [
            "PATIENT HISTORY (from prior visits — for continuity, not a substitute for this exam):",
            f"- Prior visits: {mem['visits']} (last: {mem['last_seen']})",
        ]
        if mem.get("last_classification"):
            lines.append(f"- Last classification: {mem['last_classification']} ({mem.get('last_traffic_light')})")
        if mem.get("jaundice_trend"):
            seq = " -> ".join(j["severity"] for j in mem["jaundice_trend"] if j.get("severity"))
            if seq:
                lines.append(f"- Jaundice trend: {seq} ({mem.get('jaundice_direction')})")
        if mem.get("weight_trend"):
            wt = ", ".join(
                f"{w['weight_kg']}kg@{w['age_days']}d" for w in mem["weight_trend"][-4:]
                if w.get("weight_kg") is not None
            )
            if wt:
                lines.append(f"- Weight trend: {wt}")
        if mem.get("recurring_danger_signs"):
            lines.append(f"- Recurring danger signs: {', '.join(mem['recurring_danger_signs'])}")
        lines.append("Consider whether findings are worsening, improving, or persistent vs. these.")
        return "\n".join(lines) + "\n\n"


def _trend_direction(jaundice_trend: list[dict]) -> str:
    sevs = [j.get("severity") for j in jaundice_trend if j.get("severity") in _JAUNDICE_ORDER]
    if len(sevs) < 2:
        return "insufficient"
    first, last = _JAUNDICE_ORDER.index(sevs[0]), _JAUNDICE_ORDER.index(sevs[-1])
    if last > first:
        return "worsening"
    if last < first:
        return "improving"
    return "stable"


_memory: PatientMemory | None = None


def get_patient_memory() -> PatientMemory:
    global _memory
    if _memory is None:
        _memory = PatientMemory()
    return _memory
