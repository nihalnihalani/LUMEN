"""
Alert-Triage & Supervisor Escalation Queue
==========================================
RED (urgent) and YELLOW (treatment) assessments are pushed to a file-backed
escalation queue so a supervising clinician can review and sign off
(human-in-the-loop). GREEN (home-care) encounters are not escalated.

The queue is intentionally simple and offline-first (a single JSON file under
``data/triage_queue/``); when OSS is configured the orchestrator also mirrors
new items to the cloud so a remote supervisor can act on them. Sign-off closes
the loop and is recorded with the supervisor id, note, and timestamp.
"""

import json
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from config import TRIAGE_QUEUE_DIR

_QUEUE_FILE = TRIAGE_QUEUE_DIR / "queue.json"

# traffic light -> escalation priority
_PRIORITY = {"RED": "high", "YELLOW": "medium"}
_OPEN_STATES = {"open", "acknowledged"}


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


class EscalationQueue:
    def __init__(self) -> None:
        TRIAGE_QUEUE_DIR.mkdir(parents=True, exist_ok=True)
        if not _QUEUE_FILE.exists():
            _QUEUE_FILE.write_text("[]", encoding="utf-8")
        self._lock = threading.Lock()

    def _load(self) -> list[dict]:
        try:
            return json.loads(_QUEUE_FILE.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return []

    def _save(self, items: list[dict]) -> None:
        _QUEUE_FILE.write_text(json.dumps(items, indent=2, ensure_ascii=False), encoding="utf-8")

    # ── enqueue ──────────────────────────────────────────────────────────────
    def should_escalate(self, traffic_light: Optional[str]) -> bool:
        return (traffic_light or "").upper() in _PRIORITY

    def enqueue(self, *, traffic_light: str, classification: str,
                danger_signs: list[str] | None = None, encounter_id: str | None = None,
                patient_id: str | None = None, age_days: int | None = None,
                served_by: str | None = None, language: str = "en",
                summary: str = "") -> Optional[dict]:
        """Add a RED/YELLOW assessment to the queue. Returns the item or None."""
        tl = (traffic_light or "").upper()
        if tl not in _PRIORITY:
            return None
        item = {
            "id": f"TRG-{uuid.uuid4().hex[:10]}",
            "created_at": _utc_now(),
            "updated_at": _utc_now(),
            "status": "open",
            "priority": _PRIORITY[tl],
            "traffic_light": tl,
            "classification": classification,
            "danger_signs": danger_signs or [],
            "encounter_id": encounter_id,
            "patient_id": patient_id,
            "age_days": age_days,
            "served_by": served_by,
            "language": language,
            "summary": summary,
            "supervisor": None,
            "note": None,
            "history": [{"at": _utc_now(), "event": "created", "status": "open"}],
        }
        with self._lock:
            items = self._load()
            items.insert(0, item)
            self._save(items)
        return item

    # ── read ─────────────────────────────────────────────────────────────────
    def list(self, status: Optional[str] = None) -> list[dict]:
        items = self._load()
        if status == "open":
            return [i for i in items if i.get("status") in _OPEN_STATES]
        if status:
            return [i for i in items if i.get("status") == status]
        return items

    def stats(self) -> dict:
        items = self._load()
        return {
            "open": sum(1 for i in items if i.get("status") in _OPEN_STATES),
            "high": sum(1 for i in items if i.get("priority") == "high" and i.get("status") in _OPEN_STATES),
            "resolved": sum(1 for i in items if i.get("status") == "resolved"),
            "total": len(items),
        }

    # ── human-in-the-loop transitions ───────────────────────────────────────
    def _transition(self, item_id: str, *, status: str, supervisor: str, note: str,
                    event: str, extra: dict | None = None) -> dict:
        with self._lock:
            items = self._load()
            for item in items:
                if item["id"] == item_id:
                    item["status"] = status
                    item["supervisor"] = supervisor or item.get("supervisor")
                    item["note"] = note or item.get("note")
                    item["updated_at"] = _utc_now()
                    if extra:
                        item.update(extra)
                    item.setdefault("history", []).append(
                        {"at": _utc_now(), "event": event, "status": status,
                         "supervisor": supervisor, "note": note}
                    )
                    self._save(items)
                    return item
            raise KeyError(item_id)

    def acknowledge(self, item_id: str, supervisor: str, note: str = "") -> dict:
        return self._transition(item_id, status="acknowledged", supervisor=supervisor,
                                 note=note, event="acknowledged")

    def resolve(self, item_id: str, supervisor: str, note: str = "", outcome: str = "") -> dict:
        return self._transition(item_id, status="resolved", supervisor=supervisor,
                                 note=note, event="resolved", extra={"outcome": outcome})


_queue: EscalationQueue | None = None


def get_escalation_queue() -> EscalationQueue:
    global _queue
    if _queue is None:
        _queue = EscalationQueue()
    return _queue
