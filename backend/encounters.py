"""
LUMEN Encounter Persistence
=============================
File-based encounter storage. Each assessment creates a folder under
Program/data/encounters/<encounter_id>/ containing:
  - record.json   — full encounter data
  - captures/     — saved JPEG images from the assessment

No database required. A lightweight index.json at Program/data/ provides
fast encounter listing without scanning all folders.

Why file-based instead of SQLite?
  1. Simplest possible persistence for a single-user offline app.
  2. Each encounter is a self-contained folder — easy to inspect, debug, and demo.
  3. Images stored as files, not BLOBs — judges can browse the data directory.
  4. A thin EncounterStore interface means we can swap in SQLite later if needed.
"""

import json
import base64
import uuid
from pathlib import Path
from datetime import datetime
from typing import Optional

from config import ENCOUNTERS_DIR, INDEX_FILE
from models import EncounterRecord


class EncounterStore:
    """
    File-based encounter persistence.
    
    Storage layout:
        data/
        ├── index.json                          # [{id, timestamp, classification, severity}, ...]
        └── encounters/
            └── VGL-20260404-143200-abc1/
                ├── record.json                 # Full EncounterRecord
                └── captures/
                    ├── face.jpg
                    ├── eyes.jpg
                    ├── chest.jpg
                    ├── umbilicus.jpg
                    └── body.jpg
    """
    
    def __init__(self):
        """Initialize the store, creating directories and index if needed."""
        ENCOUNTERS_DIR.mkdir(parents=True, exist_ok=True)
        if not INDEX_FILE.exists():
            INDEX_FILE.write_text("[]", encoding="utf-8")
    
    def generate_id(self) -> str:
        """
        Generate a human-readable encounter ID.
        Format: VGL-YYYYMMDD-HHMMSS-<short_uuid>
        """
        now = datetime.utcnow()
        short_uuid = uuid.uuid4().hex[:4]
        return f"VGL-{now.strftime('%Y%m%d-%H%M%S')}-{short_uuid}"
    
    def save_encounter(
        self,
        record: EncounterRecord,
        images: dict[str, str] = None
    ) -> str:
        """
        Save a complete encounter to disk.
        
        Args:
            record: The encounter record to save.
            images: Dict of {image_name: base64_data} to save as JPEG files.
        
        Returns:
            The encounter ID.
        """
        # Create encounter directory
        encounter_dir = ENCOUNTERS_DIR / record.encounter_id
        encounter_dir.mkdir(parents=True, exist_ok=True)
        captures_dir = encounter_dir / "captures"
        captures_dir.mkdir(exist_ok=True)
        
        # Save images if provided
        saved_images = []
        if images:
            for name, b64_data in images.items():
                if b64_data:
                    # Strip data URL prefix if present
                    if "base64," in b64_data:
                        b64_data = b64_data.split("base64,")[1]
                    
                    img_path = captures_dir / f"{name}.jpg"
                    img_path.write_bytes(base64.b64decode(b64_data))
                    saved_images.append(f"{name}.jpg")
        
        # Update record with saved image filenames
        record.captured_images = saved_images
        
        # Write encounter record
        record_path = encounter_dir / "record.json"
        record_path.write_text(
            record.model_dump_json(indent=2),
            encoding="utf-8"
        )
        
        # Update the index
        self._update_index(record)
        
        return record.encounter_id
    
    def get_encounter(self, encounter_id: str) -> Optional[EncounterRecord]:
        """Load a single encounter by ID."""
        record_path = ENCOUNTERS_DIR / encounter_id / "record.json"
        if not record_path.exists():
            return None
        
        data = json.loads(record_path.read_text(encoding="utf-8"))
        return EncounterRecord(**data)
    
    def list_encounters(self) -> list[dict]:
        """
        List all encounters from the index.
        Returns lightweight summaries (id, timestamp, classification, severity).
        """
        if not INDEX_FILE.exists():
            return []
        
        return json.loads(INDEX_FILE.read_text(encoding="utf-8"))
    
    def _update_index(self, record: EncounterRecord):
        """Add or update an encounter in the index file."""
        index = self.list_encounters()
        
        # Remove existing entry if updating
        index = [e for e in index if e["encounter_id"] != record.encounter_id]
        
        # Add new entry (summary only — not the full record)
        index.append({
            "encounter_id": record.encounter_id,
            "timestamp": record.timestamp,
            "patient_id": record.patient_id,
            "classification": record.classification,
            "severity": record.severity,
            "patient_age_days": record.patient_age_days,
            "patient_sex": record.patient_sex,
            "patient_weight_kg": record.patient_weight_kg,
            "language": record.language,
            "served_by": record.served_by,
        })
        
        # Sort by timestamp descending (newest first)
        index.sort(key=lambda e: e["timestamp"], reverse=True)
        
        INDEX_FILE.write_text(
            json.dumps(index, indent=2),
            encoding="utf-8"
        )
