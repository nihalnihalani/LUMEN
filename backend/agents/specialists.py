"""
Specialist agent registry + shared parsing.

LUMEN Edge frames the assessment as four collaborating specialists rather than
one monolithic call. Each visual/audio/classifier specialist is bound to the
best-fit Qwen model *role* (the FailoverRouter then picks cloud vs local); the
Triage specialist is deterministic — it arbitrates the language model against
the two calibrated gradient-boosted heads and owns the safety-critical decision.
"""

import json
import re

from providers.base import ROLE_VISUAL, ROLE_AUDIO, ROLE_CLASSIFY

# Registry — also exposed via GET /api/agents so the UI can show the society.
AGENTS = [
    {
        "id": "visual",
        "label": "Visual Agent",
        "role": ROLE_VISUAL,
        "checks": "13 visual danger signs",
        "describe": "Grades jaundice (Kramer zones), cyanosis, pallor, omphalitis, "
                    "chest indrawing, gestational age and more from the 7 captures.",
    },
    {
        "id": "audio",
        "label": "Audio & Verbal Agent",
        "role": ROLE_AUDIO,
        "checks": "8 audio / verbal danger signs",
        "describe": "Analyses the cry recording, respiratory rate, and the caregiver's "
                    "spoken report for fast breathing, weak cry, grunting and more.",
    },
    {
        "id": "classify",
        "label": "Classifier Agent",
        "role": ROLE_CLASSIFY,
        "checks": "WHO IMNCI synthesis + tool calls",
        "describe": "Synthesises the 21 checks into the WHO IMNCI classification and "
                    "invokes the deterministic MCP clinical skills (dosing, z-score, ORS…).",
    },
    {
        "id": "triage",
        "label": "Triage Agent",
        "role": "deterministic",
        "checks": "ensemble arbitration + escalation",
        "describe": "Arbitrates the language model against the two LightGBM heads "
                    "(safety-critical authority) and escalates RED/YELLOW to a supervisor.",
    },
]


_SUMMARY_RE = re.compile(r"STRUCTURED_SUMMARY_JSON\s*:?\s*(?:\r?\n)?\s*(\{[\s\S]*?\})", re.I)
_JAUNDICE_RE = re.compile(
    r"jaundice[^\n]*?(normal|mild|moderate|high|severe)", re.I
)


def parse_structured_summary(pass3_text: str) -> dict:
    """Extract {classification, traffic_light, danger_signs} from the Pass-3 JSON."""
    out = {"classification": None, "traffic_light": None, "danger_signs": []}
    if not pass3_text:
        return out
    m = _SUMMARY_RE.search(pass3_text)
    if not m:
        return out
    try:
        data = json.loads(m.group(1))
    except json.JSONDecodeError:
        return out
    out["classification"] = data.get("classification")
    out["traffic_light"] = (data.get("traffic_light") or "").upper() or None
    ds = data.get("danger_signs")
    if isinstance(ds, list):
        out["danger_signs"] = [str(s) for s in ds if str(s).strip()]
    return out


def parse_jaundice_severity(pass1_text: str) -> str | None:
    """Best-effort jaundice severity from the visual checklist line."""
    if not pass1_text:
        return None
    m = _JAUNDICE_RE.search(pass1_text)
    return m.group(1).lower() if m else None
