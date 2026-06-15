"""
Alibaba Cloud OSS — encounter storage + offline failover sync
=============================================================
This file is the **proof of Alibaba Cloud deployment** required by the rules:
it uses Alibaba Cloud's Object Storage Service (OSS) via the official ``oss2``
SDK to store encounter records and captured images in the cloud.

EdgeAgent behaviour: when the device is online, completed encounters mirror to
OSS immediately; when it is offline, they are written to a local **offline
queue** and flushed automatically the next time connectivity returns. So a CHW
in a weak-network clinic never loses data, and a remote supervisor can review
encounters as soon as the link comes back.

Safe to import without ``oss2`` installed or without credentials — it simply
reports ``enabled: false`` and the app keeps working with local persistence.
"""

import json
import threading
from datetime import datetime, timezone
from pathlib import Path

import config

try:
    import oss2  # Alibaba Cloud OSS SDK
except Exception:  # pragma: no cover - optional dependency
    oss2 = None


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


class OSSClient:
    def __init__(self) -> None:
        self.enabled = bool(config.OSS_ENABLED and oss2 is not None)
        self.endpoint = config.OSS_ENDPOINT
        self.bucket_name = config.OSS_BUCKET
        self._bucket = None
        self._lock = threading.Lock()
        config.OFFLINE_QUEUE_DIR.mkdir(parents=True, exist_ok=True)
        if self.enabled:
            try:
                auth = oss2.Auth(config.OSS_ACCESS_KEY_ID, config.OSS_ACCESS_KEY_SECRET)
                self._bucket = oss2.Bucket(auth, self.endpoint, self.bucket_name)
            except Exception:
                self.enabled = False

    # ── status ───────────────────────────────────────────────────────────────
    def status(self) -> dict:
        if oss2 is None:
            return {"enabled": False, "reason": "oss2 SDK not installed"}
        if not config.OSS_ENABLED:
            return {"enabled": False, "reason": "OSS credentials not configured"}
        reachable = None
        if self._bucket is not None:
            try:
                self._bucket.get_bucket_info()
                reachable = True
            except Exception:
                reachable = False
        return {
            "enabled": self.enabled,
            "bucket": self.bucket_name,
            "endpoint": self.endpoint,
            "reachable": reachable,
            "pending_offline": self.pending_count(),
        }

    # ── direct uploads ───────────────────────────────────────────────────────
    def put_json(self, key: str, obj: dict) -> bool:
        if not self.enabled or self._bucket is None:
            return False
        try:
            self._bucket.put_object(key, json.dumps(obj, ensure_ascii=False, indent=2))
            return True
        except Exception:
            return False

    def put_bytes(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> bool:
        if not self.enabled or self._bucket is None:
            return False
        try:
            self._bucket.put_object(key, data, headers={"Content-Type": content_type})
            return True
        except Exception:
            return False

    # ── encounter sync (with offline fallback) ───────────────────────────────
    def sync_encounter(self, record: dict) -> dict:
        """Mirror an encounter record to OSS, or queue it locally if offline."""
        encounter_id = record.get("encounter_id", "unknown")
        key = f"encounters/{encounter_id}/record.json"
        if self.enabled and self.put_json(key, record):
            return {"synced": True, "target": "oss", "key": key}
        # Offline (or OSS disabled): persist to the local queue for later flush.
        self._enqueue(encounter_id, {"key": key, "record": record})
        return {"synced": False, "queued": True, "encounter_id": encounter_id}

    # ── offline queue ────────────────────────────────────────────────────────
    def _queue_path(self, encounter_id: str) -> Path:
        safe = "".join(c for c in encounter_id if c.isalnum() or c in "-_") or "unknown"
        return config.OFFLINE_QUEUE_DIR / f"{safe}.json"

    def _enqueue(self, encounter_id: str, payload: dict) -> None:
        with self._lock:
            payload = {"queued_at": _utc_now(), **payload}
            self._queue_path(encounter_id).write_text(
                json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
            )

    def pending_count(self) -> int:
        return len(list(config.OFFLINE_QUEUE_DIR.glob("*.json")))

    def flush(self) -> dict:
        """Try to upload every queued encounter. Returns {synced, failed, remaining}."""
        if not self.enabled or self._bucket is None:
            return {"synced": 0, "failed": 0, "remaining": self.pending_count(),
                    "reason": "OSS not enabled"}
        synced = failed = 0
        for path in list(config.OFFLINE_QUEUE_DIR.glob("*.json")):
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                path.unlink(missing_ok=True)
                continue
            if self.put_json(payload["key"], payload["record"]):
                path.unlink(missing_ok=True)
                synced += 1
            else:
                failed += 1
        return {"synced": synced, "failed": failed, "remaining": self.pending_count()}


_oss: OSSClient | None = None


def get_oss_client() -> OSSClient:
    global _oss
    if _oss is None:
        _oss = OSSClient()
    return _oss
