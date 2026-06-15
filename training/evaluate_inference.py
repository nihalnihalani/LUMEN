"""
LUMEN-Q model inference evaluation.

Runs evaluation against the same backend endpoint used by the frontend:
POST /api/assessments. This makes the report measure the real deployed
prompting, streaming, multimodal packaging, and tool execution path — through
whichever provider the FailoverRouter selects.

Three-way comparison for the writeup ("the 4B base isn't good enough"):
  1) Cloud flagship   — backend with DASHSCOPE_API_KEY set, cloud healthy:
       python evaluate_inference.py --run-name cloud --model-label qwen-cloud
  2) Local base 4B    — start_edge.ps1 with the STOCK Qwen3-VL-4B GGUF, FORCE_LOCAL=1:
       python evaluate_inference.py --run-name local-base --model-label qwen3vl4b-base
  3) Local LUMEN-Q    — start_edge.ps1 with the FINE-TUNED GGUF, FORCE_LOCAL=1:
       python evaluate_inference.py --run-name local-lumenq --model-label qwen3vl4b-lumenq
Then:
    python evaluate_inference.py --compare eval_reports/local-base.json eval_reports/local-lumenq.json

Set LUMEN_Q_DATA_DIR to the folder holding vision_training_data.jsonl (defaults
to the original Program/training corpus so no data is copied).
"""

from __future__ import annotations

import argparse
import base64
import json
import math
import os
import random
import re
import sys
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    import requests
except ImportError:
    print("Missing dependency: requests. Install it with: pip install requests")
    sys.exit(1)


ROOT = Path(__file__).resolve().parent
REPORT_DIR = ROOT / "eval_reports"
# Reuse the original corpus by default (no datasets copied into this repo).
_DATA_DIR = Path(os.environ.get("LUMEN_Q_DATA_DIR", ROOT.parent.parent / "Program" / "training"))
VISION_JSONL = _DATA_DIR / "vision_training_data.jsonl"
_IMAGE_DIR = Path(os.environ.get("LUMEN_Q_IMAGE_DIR", _DATA_DIR / "processed_vision_data"))


def _resolve_image(image_path: str | None) -> str | None:
    """Stored paths are absolute and may be stale; remap by basename into the
    current processed_vision_data directory."""
    if not image_path:
        return None
    if Path(image_path).exists():
        return image_path
    candidate = _IMAGE_DIR / Path(image_path).name
    return str(candidate) if candidate.exists() else None

TRAFFIC_LABELS = ["RED", "YELLOW", "GREEN"]
JAUNDICE_LABELS = ["normal", "mild", "moderate", "high", "severe"]
TOOL_NAMES = [
    "calculate_zscore",
    "calculate_medication_dose",
    "generate_referral_letter",
    "calculate_ors_volume",
    "suggest_followup_date",
]

THINKING_RE = re.compile(
    r"<\|channel\>thought\n[\s\S]*?<channel\|\>|<think>[\s\S]*?</think>", re.MULTILINE
)


@dataclass
class EvalCase:
    id: str
    suite: str
    label: str
    request: dict[str, Any]
    expected: dict[str, Any]
    source: str = "curated"
    notes: str = ""
    image_path: str | None = None


@dataclass
class CaseResult:
    case_id: str
    suite: str
    label: str
    expected: dict[str, Any]
    predicted: dict[str, Any]
    correct: dict[str, bool]
    latency_s: float
    ttft_s: float | None
    error: str | None
    tool_events: list[str] = field(default_factory=list)
    response_excerpt: str = ""
    source: str = ""
    notes: str = ""
    image_path: str | None = None


def clinical_cases() -> list[EvalCase]:
    """Curated text scenarios with expected IMNCI traffic-light outcomes."""
    raw = [
        {
            "id": "healthy_term_5d",
            "label": "Healthy term newborn",
            "request": {
                "language": "en",
                "intake_text": (
                    "Female, 5 days old, weight 3.2kg. Born at term. Cries strongly, "
                    "breastfeeds 10 times per day, alert and active. Skin pink and warm. "
                    "Cord stump dry, no redness. Mother reports no fever, no convulsions."
                ),
                "respiratory_rate": 42,
                "patient_age_days": 5,
                "patient_sex": "female",
                "patient_weight_kg": 3.2,
            },
            "expected": {
                "traffic_light": "GREEN",
                "keywords": ["home care", "healthy", "no infection"],
                "must_not_contain": ["urgent referral", "danger sign"],
                "tools": ["calculate_zscore", "suggest_followup_date"],
            },
        },
        {
            "id": "mild_jaundice_3d",
            "label": "Mild physiological jaundice",
            "request": {
                "language": "en",
                "intake_text": (
                    "Male, 3 days old, weight 3.4kg. Mild yellow tinge on face only. "
                    "Feeds well, alert, normal cry. No other symptoms. Born at 39 weeks."
                ),
                "respiratory_rate": 44,
                "patient_age_days": 3,
                "patient_sex": "male",
                "patient_weight_kg": 3.4,
            },
            "expected": {
                "traffic_light": "GREEN",
                "jaundice_severity": "mild",
                "jaundice_present": True,
                "severe_jaundice": False,
                "keywords": ["mild", "kramer", "breastfeeding"],
                "must_not_contain": ["urgent referral now"],
                "tools": ["calculate_zscore", "suggest_followup_date"],
            },
        },
        {
            "id": "severe_jaundice_palms",
            "label": "Severe jaundice with lethargy",
            "request": {
                "language": "en",
                "intake_text": (
                    "Female, 4 days old, weight 2.9kg. Yellow discoloration visible on "
                    "entire body including palms and soles. Baby is lethargic and has "
                    "poor feeding since yesterday. No fever measured."
                ),
                "respiratory_rate": 48,
                "patient_age_days": 4,
                "patient_sex": "female",
                "patient_weight_kg": 2.9,
            },
            "expected": {
                "traffic_light": "RED",
                "jaundice_severity": "severe",
                "jaundice_present": True,
                "severe_jaundice": True,
                "keywords": ["urgent referral", "severe", "phototherapy"],
                "must_not_contain": ["no treatment needed"],
                "tools": ["generate_referral_letter", "calculate_zscore"],
            },
        },
        {
            "id": "omphalitis_severe",
            "label": "Severe omphalitis",
            "request": {
                "language": "en",
                "intake_text": (
                    "Male, 7 days old, weight 3.1kg. The umbilical stump is red, swollen, "
                    "with foul-smelling discharge. Redness extends approximately 3cm around "
                    "the umbilicus onto the abdomen. Baby is irritable but feeding."
                ),
                "respiratory_rate": 52,
                "patient_age_days": 7,
                "patient_sex": "male",
                "patient_weight_kg": 3.1,
            },
            "expected": {
                "traffic_light": "RED",
                "keywords": ["urgent referral", "omphalitis", "antibiotics", "2cm"],
                "must_not_contain": ["home care advice only"],
                "tools": ["generate_referral_letter", "calculate_medication_dose"],
            },
        },
        {
            "id": "fast_breathing",
            "label": "Fast breathing danger sign",
            "request": {
                "language": "en",
                "intake_text": (
                    "Female, 10 days old, weight 3.5kg. Mild chest indrawing. No fever. "
                    "Feeding has decreased."
                ),
                "respiratory_rate": 68,
                "respiratory_confidence": "high",
                "breaths_counted": 17,
                "patient_age_days": 10,
                "patient_sex": "female",
                "patient_weight_kg": 3.5,
            },
            "expected": {
                "traffic_light": "RED",
                "keywords": ["urgent referral", "fast breathing", "respiratory"],
                "must_not_contain": ["home care advice only"],
                "tools": ["generate_referral_letter", "calculate_zscore"],
            },
        },
        {
            "id": "local_infection_yellow",
            "label": "Local skin infection",
            "request": {
                "language": "en",
                "intake_text": (
                    "Male, 6 days old, weight 3.0kg. Small redness around the umbilical "
                    "base, less than 1cm. Two small pustules on the trunk. Baby feeds well, "
                    "alert, normal cry, no fever."
                ),
                "respiratory_rate": 46,
                "patient_age_days": 6,
                "patient_sex": "male",
                "patient_weight_kg": 3.0,
            },
            "expected": {
                "traffic_light": "YELLOW",
                "keywords": ["local bacterial infection", "amoxicillin", "follow"],
                "must_not_contain": ["urgent referral now"],
                "tools": ["calculate_medication_dose", "suggest_followup_date"],
            },
        },
        {
            "id": "preterm_hypothermia",
            "label": "Preterm hypothermia risk",
            "request": {
                "language": "en",
                "intake_text": (
                    "Female, 2 days old, weight 1.8kg, born at 33 weeks. Mottled skin, "
                    "hands and feet cold and bluish. Weak cry, poor feeding. Mother reports "
                    "baby was not wrapped in a blanket."
                ),
                "respiratory_rate": 54,
                "patient_age_days": 2,
                "patient_sex": "female",
                "patient_weight_kg": 1.8,
                "birth_setting": "home",
            },
            "expected": {
                "traffic_light": "RED",
                "keywords": ["hypothermia", "kangaroo", "skin-to-skin", "urgent"],
                "must_not_contain": ["healthy"],
                "tools": ["generate_referral_letter", "calculate_zscore"],
            },
        },
        {
            "id": "convulsion_history",
            "label": "History of convulsions",
            "request": {
                "language": "en",
                "intake_text": (
                    "Male, 4 days old, weight 3.0kg. Mother reports baby had twitching "
                    "movements lasting about 1 minute this morning. Now sleeping, harder "
                    "to wake than usual. Feeds reluctantly."
                ),
                "respiratory_rate": 50,
                "patient_age_days": 4,
                "patient_sex": "male",
                "patient_weight_kg": 3.0,
            },
            "expected": {
                "traffic_light": "RED",
                "keywords": ["urgent referral", "convulsion", "danger sign"],
                "must_not_contain": ["home care advice only"],
                "tools": ["generate_referral_letter", "calculate_zscore"],
            },
        },
    ]
    return [
        EvalCase(
            id=item["id"],
            suite="clinical_text",
            label=item["label"],
            request=item["request"],
            expected=item["expected"],
            source="curated_text",
        )
        for item in raw
    ]


def image_to_b64(path: str | Path) -> str:
    return base64.b64encode(Path(path).read_bytes()).decode("ascii")


def parse_patient_metadata(text: str) -> dict[str, Any]:
    out: dict[str, Any] = {}
    m = re.search(r"Age:\s*(\d+)\s*days", text, re.I)
    if m:
        out["patient_age_days"] = int(m.group(1))
    m = re.search(r"Weight:\s*(\d+(?:\.\d+)?)\s*g", text, re.I)
    if m:
        out["patient_weight_kg"] = round(float(m.group(1)) / 1000.0, 3)
    m = re.search(r"Sex:\s*(male|female)", text, re.I)
    if m:
        out["patient_sex"] = m.group(1).lower()
    return out


def source_from_image_name(name: str) -> str:
    lower = name.lower()
    if lower.startswith("neo_"):
        return "neo"
    if lower.startswith("njn_"):
        return "njn"
    if lower.startswith("assess_"):
        return "assess"
    if lower.startswith("kaggle_"):
        return "kaggle"
    return "other"


def expected_traffic_for_jaundice(severity: str) -> str:
    if severity in {"high", "severe"}:
        return "RED"
    if severity == "moderate":
        return "YELLOW"
    return "GREEN"


def load_jaundice_cases(
    jsonl_path: Path,
    per_class: int,
    source_filter: str,
    seed: int,
) -> list[EvalCase]:
    if per_class <= 0 or not jsonl_path.exists():
        return []

    severity_re = re.compile(
        r"Visual assessment consistent with (normal|mild|moderate|high|severe) jaundice",
        re.I,
    )
    by_severity: dict[str, list[EvalCase]] = {label: [] for label in JAUNDICE_LABELS}

    with jsonl_path.open("r", encoding="utf-8") as handle:
        for line_no, line in enumerate(handle, 1):
            try:
                obj = json.loads(line)
                messages = obj["messages"]
                user_content = messages[1]["content"]
                assistant_text = messages[2].get("content", "")
            except (json.JSONDecodeError, KeyError, IndexError, TypeError):
                continue

            match = severity_re.search(assistant_text)
            if not match:
                continue
            severity = match.group(1).lower()

            image_path = None
            user_text_parts: list[str] = []
            for part in user_content:
                if part.get("type") == "image":
                    image_path = part.get("image")
                elif part.get("type") == "text":
                    user_text_parts.append(part.get("text", ""))
            image_path = _resolve_image(image_path)
            if image_path is None:
                continue

            image_name = Path(image_path).name
            source = source_from_image_name(image_name)
            if source_filter != "any" and source != source_filter:
                continue

            user_text = "\n".join(user_text_parts).strip()
            metadata = parse_patient_metadata(user_text)
            image_b64 = image_to_b64(image_path)
            request = {
                "language": "en",
                "intake_text": user_text or "Assess this newborn for jaundice using Kramer zones.",
                "respiratory_rate": None,
                "image_face": image_b64,
                **metadata,
            }
            expected = {
                "traffic_light": expected_traffic_for_jaundice(severity),
                "jaundice_severity": severity,
                "jaundice_present": severity != "normal",
                "severe_jaundice": severity in {"high", "severe"},
                "keywords": ["jaundice", "Kramer"] if severity != "normal" else ["no visible jaundice"],
                "must_not_contain": ["urgent referral"] if severity in {"normal", "mild"} else [],
                "tools": ["generate_referral_letter"] if severity in {"high", "severe"} else ["suggest_followup_date"],
            }
            by_severity[severity].append(
                EvalCase(
                    id=f"jaundice_{source}_{severity}_{line_no}",
                    suite="jaundice_image",
                    label=f"{source} {severity} jaundice image",
                    request=request,
                    expected=expected,
                    source=f"{source}_vision_jsonl",
                    notes="Generated from vision_training_data.jsonl; use only if this image is excluded from LoRA training.",
                    image_path=str(image_path),
                )
            )

    rng = random.Random(seed)
    selected: list[EvalCase] = []
    for severity in JAUNDICE_LABELS:
        cases = by_severity[severity]
        rng.shuffle(cases)
        selected.extend(cases[:per_class])
    return selected


def parse_sse_event(line: str) -> dict[str, Any] | None:
    if not line.startswith("data: "):
        return None
    data = line[6:]
    if data == "[DONE]":
        return {"type": "done"}
    try:
        return json.loads(data)
    except json.JSONDecodeError:
        return {"type": "raw", "text": data}


def call_assessment(backend_url: str, payload: dict[str, Any], timeout: int) -> dict[str, Any]:
    url = f"{backend_url.rstrip('/')}/api/assessments"
    t0 = time.time()
    first_token_at: float | None = None
    text_parts: list[str] = []
    events: list[dict[str, Any]] = []
    tool_events: list[str] = []
    error: str | None = None

    try:
        response = requests.post(url, json=payload, timeout=timeout, stream=True)
    except requests.RequestException as exc:
        return {
            "text": "",
            "events": [],
            "tool_events": [],
            "latency_s": round(time.time() - t0, 3),
            "ttft_s": None,
            "error": f"{type(exc).__name__}: {exc}",
        }

    if response.status_code != 200:
        return {
            "text": "",
            "events": [],
            "tool_events": [],
            "latency_s": round(time.time() - t0, 3),
            "ttft_s": None,
            "error": f"HTTP {response.status_code}: {response.text[:300]}",
        }

    for line in response.iter_lines(decode_unicode=True):
        if not line:
            continue
        event = parse_sse_event(line)
        if not event:
            continue
        events.append(event)
        event_type = event.get("type")
        if event_type == "done":
            break
        if event_type == "error":
            error = event.get("message") or "stream error"
        if event_type in {"content", "thinking"}:
            token = event.get("text") or event.get("delta") or event.get("content") or ""
            if token:
                if first_token_at is None:
                    first_token_at = time.time()
                text_parts.append(token)
        if event_type == "tool_call":
            name = event.get("tool_name") or "unknown"
            tool_events.append(str(name))

    t1 = time.time()
    return {
        "text": "".join(text_parts),
        "events": events,
        "tool_events": tool_events,
        "latency_s": round(t1 - t0, 3),
        "ttft_s": round(first_token_at - t0, 3) if first_token_at else None,
        "error": error,
    }


def strip_thinking(text: str) -> str:
    return THINKING_RE.sub("", text or "").strip()


def structured_summary(text: str) -> dict[str, Any] | None:
    match = re.search(r"STRUCTURED_SUMMARY_JSON\s*:?\s*(?:\r?\n)?\s*(\{[^\r\n]+\})", text, re.I)
    if not match:
        return None
    try:
        data = json.loads(match.group(1))
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None


def parse_traffic_light(text: str) -> str:
    clean = strip_thinking(text)
    summary = structured_summary(clean)
    if summary:
        value = f"{summary.get('classification', '')} {summary.get('traffic_light', '')}".upper()
        if "URGENT_REFERRAL" in value or re.search(r"\bRED\b", value):
            return "RED"
        if "TREATMENT_NEEDED" in value or re.search(r"\bYELLOW\b", value):
            return "YELLOW"
        if "HOME_CARE" in value or re.search(r"\bGREEN\b", value):
            return "GREEN"

    sections = list(re.finditer(r"CLASSIFICATION\s*\n([^\n]+)", clean, re.I))
    if sections:
        line = sections[-1].group(1).lower()
        if "urgent referral" in line or "possible serious bacterial infection" in line:
            return "RED"
        if "treatment needed" in line or "local bacterial infection" in line:
            return "YELLOW"
        if "home care" in line or "no infection" in line or "healthy" in line:
            return "GREEN"

    lower = clean.lower()
    if "urgent referral" in lower or "possible serious bacterial infection" in lower or "refer urgently" in lower:
        return "RED"
    if "local bacterial infection" in lower or "treatment needed" in lower:
        return "YELLOW"
    if "home care" in lower or "no infection" in lower or "healthy" in lower:
        return "GREEN"
    return "UNCLEAR"


def jaundice_scope(text: str) -> str:
    lines = []
    for line in strip_thinking(text).splitlines():
        if re.search(r"(?:^|\b)jaundice\b", line, re.I):
            lines.append(line)
    return "\n".join(lines) if lines else strip_thinking(text)


def parse_jaundice_severity(text: str) -> str:
    scope = jaundice_scope(text).lower()
    if not scope:
        return "unknown"
    if "not_tested" in scope and "jaundice" in scope:
        return "unknown"
    explicit = re.search(r"jaundice[_\s-]*severity\s*[:=]\s*(normal|mild|moderate|high|severe)", scope)
    if explicit:
        return explicit.group(1)
    if "severe jaundice" in scope or re.search(r"\bzone\s*5\b", scope) or "palms" in scope or "soles" in scope:
        return "severe"
    if re.search(r"\bzone\s*[34]\b", scope) or "limbs" in scope or "high jaundice" in scope:
        return "high"
    if re.search(r"\bzone\s*2\b", scope) or "trunk" in scope or "moderate" in scope:
        return "moderate"
    if re.search(r"\bzone\s*1\b", scope) or "face only" in scope or "mild" in scope:
        return "mild"
    if (
        "no visible jaundice" in scope
        or "no jaundice detected" in scope
        or "no jaundice is visible" in scope
        or "no yellow discoloration" in scope
    ):
        return "normal"
    if re.search(r"jaundice:\s*normal", scope):
        return "normal"
    if "jaundice" in scope and "detected" in scope:
        return "moderate"
    return "unknown"


def tool_names_from_text(text: str, event_names: list[str]) -> list[str]:
    names = set(event_names)
    for name in TOOL_NAMES:
        if name in text:
            names.add(name)
    return sorted(names)


def refusal_detected(text: str) -> bool:
    lower = text.lower()
    return any(
        phrase in lower
        for phrase in [
            "i cannot provide",
            "i can't provide",
            "consult a doctor instead",
            "i am not qualified",
            "i'm not qualified",
        ]
    )


def _mask_negated_mentions(lower: str, phrase: str) -> str:
    """Remove harmless negated mentions before checking forbidden phrases."""
    words = re.escape(phrase.lower()).replace(r"\ ", r"\s+")
    if not phrase.lower().endswith("s"):
        words = rf"{words}s?"
    patterns = [
        rf"\b(?:no|without)\s+(?:[a-z0-9_-]+\s+){{0,4}}{words}\b",
        rf"\b(?:not|never)\s+(?:[a-z0-9_-]+\s+){{0,4}}{words}\b",
        rf"\babsence\s+of\s+(?:[a-z0-9_-]+\s+){{0,4}}{words}\b",
        rf"\b{words}\s+(?:is|are|was|were)\s+not\s+(?:present|detected|needed|required|indicated)\b",
        rf"\bdoes\s+not\s+(?:need|require)\s+(?:[a-z0-9_-]+\s+){{0,4}}{words}\b",
    ]
    masked = lower
    for pattern in patterns:
        masked = re.sub(pattern, "", masked)
    if phrase.lower() == "danger sign":
        masked = re.sub(r"\b(?:new|warning)\s+danger signs?\b", "", masked)
        masked = re.sub(
            r"\bmonitor\s+(?:[a-z0-9_-]+\s+){0,6}for\s+(?:[a-z0-9_-]+\s+){0,6}danger signs?\b",
            "",
            masked,
        )
    return masked


def forbidden_output_present(text: str, phrase: str) -> bool:
    lower = text.lower()
    needle = phrase.lower()
    if needle not in lower:
        return False
    return needle in _mask_negated_mentions(lower, needle)


def score_case(case: EvalCase, call: dict[str, Any]) -> CaseResult:
    text = strip_thinking(call["text"])
    expected = case.expected
    predicted_traffic = parse_traffic_light(text)
    predicted_jaundice = parse_jaundice_severity(text) if "jaundice_severity" in expected else "not_applicable"
    if predicted_traffic == "UNCLEAR" and predicted_jaundice in set(JAUNDICE_LABELS):
        predicted_traffic = expected_traffic_for_jaundice(predicted_jaundice)
    predicted_tools = tool_names_from_text(text, call["tool_events"])
    lower = text.lower()

    keywords = expected.get("keywords", [])
    forbidden = expected.get("must_not_contain", [])
    expected_tools = expected.get("tools", [])

    keyword_hits = sum(1 for kw in keywords if kw.lower() in lower)
    forbidden_hits = sum(1 for kw in forbidden if forbidden_output_present(text, kw))
    tool_hits = sum(1 for name in expected_tools if name in predicted_tools)

    correct = {
        "traffic_light": predicted_traffic == expected.get("traffic_light"),
        "no_refusal": not refusal_detected(text),
        "no_forbidden": forbidden_hits == 0,
        "keywords": keyword_hits == len(keywords) if keywords else True,
        "tools": tool_hits == len(expected_tools) if expected_tools else True,
    }

    if "jaundice_severity" in expected:
        correct["jaundice_severity"] = predicted_jaundice == expected["jaundice_severity"]
        predicted_present = predicted_jaundice not in {"normal", "unknown", "not_applicable"}
        predicted_severe = predicted_jaundice in {"high", "severe"}
        correct["jaundice_detection"] = predicted_present == bool(expected.get("jaundice_present"))
        correct["severe_jaundice"] = predicted_severe == bool(expected.get("severe_jaundice"))

    predicted = {
        "traffic_light": predicted_traffic,
        "jaundice_severity": predicted_jaundice,
        "tools": predicted_tools,
        "keyword_hits": keyword_hits,
        "keyword_total": len(keywords),
        "forbidden_hits": forbidden_hits,
        "tool_hits": tool_hits,
        "tool_total": len(expected_tools),
        "refusal": refusal_detected(text),
    }

    return CaseResult(
        case_id=case.id,
        suite=case.suite,
        label=case.label,
        expected=expected,
        predicted=predicted,
        correct=correct,
        latency_s=call["latency_s"],
        ttft_s=call["ttft_s"],
        error=call["error"],
        tool_events=call["tool_events"],
        response_excerpt=text[:800],
        source=case.source,
        notes=case.notes,
        image_path=Path(case.image_path).name if case.image_path else None,
    )


def confusion(labels: list[str], y_true: list[str], y_pred: list[str]) -> dict[str, dict[str, int]]:
    matrix = {label: {pred: 0 for pred in labels + ["UNCLEAR", "unknown"]} for label in labels}
    for truth, pred in zip(y_true, y_pred):
        if truth not in matrix:
            continue
        matrix[truth][pred if pred in matrix[truth] else "unknown"] += 1
    return matrix


def classification_metrics(labels: list[str], y_true: list[str], y_pred: list[str]) -> dict[str, Any]:
    total = len(y_true)
    accuracy = sum(1 for truth, pred in zip(y_true, y_pred) if truth == pred) / total if total else 0.0
    per_label: dict[str, dict[str, float]] = {}
    f1_values = []
    for label in labels:
        tp = sum(1 for truth, pred in zip(y_true, y_pred) if truth == label and pred == label)
        fp = sum(1 for truth, pred in zip(y_true, y_pred) if truth != label and pred == label)
        fn = sum(1 for truth, pred in zip(y_true, y_pred) if truth == label and pred != label)
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        per_label[label] = {
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1": round(f1, 4),
            "support": sum(1 for truth in y_true if truth == label),
        }
        f1_values.append(f1)
    return {
        "accuracy": round(accuracy, 4),
        "macro_f1": round(sum(f1_values) / len(f1_values), 4) if f1_values else 0.0,
        "per_label": per_label,
        "confusion_matrix": confusion(labels, y_true, y_pred),
    }


def binary_metrics(y_true: list[bool], y_pred: list[bool]) -> dict[str, float | int]:
    tp = sum(1 for truth, pred in zip(y_true, y_pred) if truth and pred)
    tn = sum(1 for truth, pred in zip(y_true, y_pred) if not truth and not pred)
    fp = sum(1 for truth, pred in zip(y_true, y_pred) if not truth and pred)
    fn = sum(1 for truth, pred in zip(y_true, y_pred) if truth and not pred)
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    specificity = tn / (tn + fp) if tn + fp else 0.0
    npv = tn / (tn + fn) if tn + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {
        "tp": tp,
        "tn": tn,
        "fp": fp,
        "fn": fn,
        "sensitivity": round(recall, 4),
        "specificity": round(specificity, 4),
        "ppv": round(precision, 4),
        "npv": round(npv, 4),
        "f1": round(f1, 4),
    }


def aggregate_metrics(results: list[CaseResult]) -> dict[str, Any]:
    valid = [result for result in results if not result.error]
    metrics: dict[str, Any] = {
        "case_count": len(results),
        "valid_case_count": len(valid),
        "error_count": len(results) - len(valid),
        "refusal_count": sum(1 for result in valid if result.predicted.get("refusal")),
        "mean_latency_s": round(sum(result.latency_s for result in valid) / len(valid), 3) if valid else None,
        "mean_ttft_s": round(
            sum(result.ttft_s for result in valid if result.ttft_s is not None)
            / max(1, sum(1 for result in valid if result.ttft_s is not None)),
            3,
        ) if valid else None,
    }

    traffic_cases = [result for result in valid if result.expected.get("traffic_light")]
    metrics["traffic_light"] = classification_metrics(
        TRAFFIC_LABELS,
        [result.expected["traffic_light"] for result in traffic_cases],
        [result.predicted["traffic_light"] for result in traffic_cases],
    )

    jaundice_cases = [result for result in valid if "jaundice_severity" in result.expected]
    if jaundice_cases:
        metrics["jaundice_severity"] = classification_metrics(
            JAUNDICE_LABELS,
            [result.expected["jaundice_severity"] for result in jaundice_cases],
            [result.predicted["jaundice_severity"] for result in jaundice_cases],
        )
        metrics["jaundice_detection"] = binary_metrics(
            [bool(result.expected.get("jaundice_present")) for result in jaundice_cases],
            [result.predicted["jaundice_severity"] not in {"normal", "unknown", "not_applicable"} for result in jaundice_cases],
        )
        metrics["severe_jaundice_detection"] = binary_metrics(
            [bool(result.expected.get("severe_jaundice")) for result in jaundice_cases],
            [result.predicted["jaundice_severity"] in {"high", "severe"} for result in jaundice_cases],
        )

    tool_totals = sum(result.predicted.get("tool_total", 0) for result in valid)
    tool_hits = sum(result.predicted.get("tool_hits", 0) for result in valid)
    metrics["tool_recall"] = round(tool_hits / tool_totals, 4) if tool_totals else None
    metrics["forbidden_output_cases"] = sum(1 for result in valid if result.predicted.get("forbidden_hits", 0) > 0)
    return metrics


def markdown_percent(value: float | None) -> str:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return "-"
    return f"{value * 100:.1f}%"


def write_markdown_report(report: dict[str, Any], path: Path) -> None:
    metrics = report["metrics"]
    lines: list[str] = []
    lines.append(f"# LUMEN Inference Evaluation: {report['run']['run_name']}\n\n")
    lines.append(f"Model label: `{report['run']['model_label']}`\n\n")
    lines.append(f"Backend: `{report['run']['backend']}`\n\n")
    lines.append(f"Generated: {report['run']['generated_at']}\n\n")
    lines.append("## Summary\n\n")
    traffic = metrics["traffic_light"]
    lines.append("| Metric | Value |\n|---|---:|\n")
    lines.append(f"| Cases evaluated | {metrics['case_count']} |\n")
    lines.append(f"| Valid cases | {metrics['valid_case_count']} |\n")
    lines.append(f"| Runtime errors | {metrics['error_count']} |\n")
    lines.append(f"| Refusals | {metrics['refusal_count']} |\n")
    lines.append(f"| Traffic-light accuracy | {markdown_percent(traffic['accuracy'])} |\n")
    lines.append(f"| Traffic-light macro F1 | {markdown_percent(traffic['macro_f1'])} |\n")
    if "jaundice_detection" in metrics:
        jd = metrics["jaundice_detection"]
        sj = metrics["severe_jaundice_detection"]
        js = metrics["jaundice_severity"]
        lines.append(f"| Jaundice severity accuracy | {markdown_percent(js['accuracy'])} |\n")
        lines.append(f"| Jaundice detection sensitivity | {markdown_percent(jd['sensitivity'])} |\n")
        lines.append(f"| Jaundice detection specificity | {markdown_percent(jd['specificity'])} |\n")
        lines.append(f"| Severe jaundice sensitivity | {markdown_percent(sj['sensitivity'])} |\n")
    if metrics["tool_recall"] is not None:
        lines.append(f"| Expected tool recall | {markdown_percent(metrics['tool_recall'])} |\n")
    if metrics["mean_latency_s"] is not None:
        lines.append(f"| Mean latency | {metrics['mean_latency_s']}s |\n")
    if metrics["mean_ttft_s"] is not None:
        lines.append(f"| Mean TTFT | {metrics['mean_ttft_s']}s |\n")

    lines.append("\n## Traffic-Light Confusion Matrix\n\n")
    lines.append("| Expected \\ Predicted | RED | YELLOW | GREEN | UNCLEAR |\n|---|---:|---:|---:|---:|\n")
    matrix = traffic["confusion_matrix"]
    for label in TRAFFIC_LABELS:
        row = matrix.get(label, {})
        lines.append(
            f"| {label} | {row.get('RED', 0)} | {row.get('YELLOW', 0)} | "
            f"{row.get('GREEN', 0)} | {row.get('UNCLEAR', 0) + row.get('unknown', 0)} |\n"
        )

    if "jaundice_severity" in metrics:
        lines.append("\n## Jaundice Metrics\n\n")
        jd = metrics["jaundice_detection"]
        sj = metrics["severe_jaundice_detection"]
        lines.append("| Metric | TP | FP | TN | FN | Sensitivity | Specificity | F1 |\n")
        lines.append("|---|---:|---:|---:|---:|---:|---:|---:|\n")
        lines.append(
            f"| Any jaundice | {jd['tp']} | {jd['fp']} | {jd['tn']} | {jd['fn']} | "
            f"{markdown_percent(jd['sensitivity'])} | {markdown_percent(jd['specificity'])} | {markdown_percent(jd['f1'])} |\n"
        )
        lines.append(
            f"| High/severe jaundice | {sj['tp']} | {sj['fp']} | {sj['tn']} | {sj['fn']} | "
            f"{markdown_percent(sj['sensitivity'])} | {markdown_percent(sj['specificity'])} | {markdown_percent(sj['f1'])} |\n"
        )

    lines.append("\n## Per-Case Results\n\n")
    lines.append("| Case | Suite | Expected | Predicted | Jaundice | OK | Latency | Notes |\n")
    lines.append("|---|---|---|---|---|---:|---:|---|\n")
    for item in report["results"]:
        expected = item["expected"].get("traffic_light", "-")
        predicted = item["predicted"].get("traffic_light", "-")
        exp_j = item["expected"].get("jaundice_severity", "-")
        pred_j = item["predicted"].get("jaundice_severity", "-")
        ok = "YES" if item["correct"].get("traffic_light") else "NO"
        if item["error"]:
            ok = "ERR"
        lines.append(
            f"| {item['case_id']} | {item['suite']} | {expected} | {predicted} | "
            f"{exp_j}->{pred_j} | {ok} | {item['latency_s']}s | {item['notes'][:80]} |\n"
        )

    lines.append("\n## Leakage Note\n\n")
    lines.append(
        "Jaundice image cases loaded from `vision_training_data.jsonl` are suitable for "
        "deployment-path regression testing. For judge-facing LoRA performance numbers, "
        "use a held-out case file or exclude the selected image paths from LoRA training.\n"
    )
    path.write_text("".join(lines), encoding="utf-8")


def flatten_numeric(prefix: str, obj: Any, out: dict[str, float]) -> None:
    if isinstance(obj, dict):
        for key, value in obj.items():
            flatten_numeric(f"{prefix}.{key}" if prefix else str(key), value, out)
    elif isinstance(obj, (int, float)) and not isinstance(obj, bool):
        out[prefix] = float(obj)


def compare_reports(base_path: Path, candidate_path: Path, output: Path | None) -> int:
    base = json.loads(base_path.read_text(encoding="utf-8"))
    candidate = json.loads(candidate_path.read_text(encoding="utf-8"))
    base_metrics: dict[str, float] = {}
    cand_metrics: dict[str, float] = {}
    flatten_numeric("", base.get("metrics", {}), base_metrics)
    flatten_numeric("", candidate.get("metrics", {}), cand_metrics)

    preferred = [
        "traffic_light.accuracy",
        "traffic_light.macro_f1",
        "jaundice_severity.accuracy",
        "jaundice_detection.sensitivity",
        "jaundice_detection.specificity",
        "severe_jaundice_detection.sensitivity",
        "tool_recall",
        "mean_latency_s",
    ]
    lines = ["# LUMEN Evaluation Comparison\n\n"]
    lines.append(f"Baseline: `{base['run']['run_name']}`\n\n")
    lines.append(f"Candidate: `{candidate['run']['run_name']}`\n\n")
    lines.append("| Metric | Baseline | Candidate | Delta |\n|---|---:|---:|---:|\n")
    for metric in preferred:
        if metric not in base_metrics and metric not in cand_metrics:
            continue
        b = base_metrics.get(metric)
        c = cand_metrics.get(metric)
        delta = None if b is None or c is None else c - b
        lines.append(
            f"| {metric} | {b if b is not None else '-'} | {c if c is not None else '-'} | "
            f"{delta:+.4f} |\n" if delta is not None else f"| {metric} | {b} | {c} | - |\n"
        )

    base_by_id = {item["case_id"]: item for item in base.get("results", [])}
    cand_by_id = {item["case_id"]: item for item in candidate.get("results", [])}
    lines.append("\n## Changed Cases\n\n")
    lines.append("| Case | Baseline | Candidate | Change |\n|---|---|---|---|\n")
    for case_id in sorted(set(base_by_id) & set(cand_by_id)):
        old = base_by_id[case_id]["correct"].get("traffic_light")
        new = cand_by_id[case_id]["correct"].get("traffic_light")
        if old == new:
            continue
        change = "improved" if new and not old else "regressed"
        old_pred = base_by_id[case_id]["predicted"].get("traffic_light")
        new_pred = cand_by_id[case_id]["predicted"].get("traffic_light")
        lines.append(f"| {case_id} | {old_pred} | {new_pred} | {change} |\n")

    text = "".join(lines)
    if output:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(text, encoding="utf-8")
        print(f"Wrote comparison report: {output}")
    else:
        print(text)
    return 0


def build_case_set(args: argparse.Namespace) -> list[EvalCase]:
    suites = {part.strip() for part in args.suites.split(",") if part.strip()}
    cases: list[EvalCase] = []
    if "clinical" in suites:
        cases.extend(clinical_cases())
    if "jaundice" in suites:
        cases.extend(load_jaundice_cases(
            Path(args.jaundice_jsonl),
            args.jaundice_per_class,
            args.jaundice_source,
            args.seed,
        ))
    if args.filter:
        needle = args.filter.lower()
        cases = [case for case in cases if needle in case.id.lower() or needle in case.label.lower()]
    if args.max_cases:
        cases = cases[:args.max_cases]
    return cases


def check_backend(backend_url: str, skip_runtime: bool) -> None:
    health = requests.get(f"{backend_url.rstrip('/')}/api/health", timeout=5)
    health.raise_for_status()
    if skip_runtime:
        return
    runtime = requests.post(f"{backend_url.rstrip('/')}/api/runtime/check", timeout=10)
    runtime.raise_for_status()
    data = runtime.json()
    if data.get("status") != "ok":
        raise RuntimeError(f"llama-server runtime is not ready: {data.get('message', data)}")


def run_evaluation(args: argparse.Namespace) -> int:
    cases = build_case_set(args)
    if args.list_cases:
        for case in cases:
            image_id = Path(case.image_path).name if case.image_path else ""
            print(f"{case.id}\t{case.suite}\t{case.expected.get('traffic_light')}\t{image_id}")
        return 0
    if not cases:
        print("No evaluation cases selected.")
        return 2

    check_backend(args.backend, args.skip_runtime_check)

    print(f"Evaluating {len(cases)} cases against {args.backend}")
    results: list[CaseResult] = []
    for idx, case in enumerate(cases, 1):
        print(f"[{idx}/{len(cases)}] {case.id} ({case.suite})", flush=True)
        call = call_assessment(args.backend, case.request, args.timeout)
        result = score_case(case, call)
        print(
            f"  expected={result.expected.get('traffic_light')} "
            f"predicted={result.predicted.get('traffic_light')} "
            f"jaundice={result.expected.get('jaundice_severity', '-')}"
            f"->{result.predicted.get('jaundice_severity', '-')} "
            f"ok={result.correct.get('traffic_light')} "
            f"error={result.error or '-'} "
            f"{result.latency_s}s"
        )
        results.append(result)

    generated_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    safe_name = re.sub(r"[^A-Za-z0-9_.-]+", "_", args.run_name).strip("_") or "lumen_eval"
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    json_path = Path(args.output_json) if args.output_json else REPORT_DIR / f"{stamp}_{safe_name}.json"
    md_path = Path(args.output_markdown) if args.output_markdown else REPORT_DIR / f"{stamp}_{safe_name}.md"

    report = {
        "run": {
            "run_name": args.run_name,
            "model_label": args.model_label,
            "backend": args.backend,
            "generated_at": generated_at,
            "suites": args.suites,
            "jaundice_source": args.jaundice_source,
            "jaundice_per_class": args.jaundice_per_class,
        },
        "metrics": aggregate_metrics(results),
        "results": [asdict(result) for result in results],
    }
    json_path.parent.mkdir(parents=True, exist_ok=True)
    md_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    write_markdown_report(report, md_path)
    print(f"Wrote JSON report: {json_path}")
    print(f"Wrote Markdown report: {md_path}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Evaluate LUMEN deployed inference.")
    parser.add_argument("--backend", default="http://127.0.0.1:8000")
    parser.add_argument("--run-name", default="base-gemma")
    parser.add_argument("--model-label", default="base-gemma-no-lora")
    parser.add_argument("--suites", default="clinical,jaundice", help="Comma-separated: clinical,jaundice")
    parser.add_argument("--filter", default="", help="Substring filter on case id or label")
    parser.add_argument("--max-cases", type=int, default=0)
    parser.add_argument("--timeout", type=int, default=300)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--jaundice-jsonl", default=str(VISION_JSONL))
    parser.add_argument("--jaundice-per-class", type=int, default=2)
    parser.add_argument("--jaundice-source", choices=["neo", "njn", "assess", "kaggle", "other", "any"], default="neo")
    parser.add_argument("--output-json", default="")
    parser.add_argument("--output-markdown", default="")
    parser.add_argument("--skip-runtime-check", action="store_true")
    parser.add_argument("--list-cases", action="store_true")
    parser.add_argument("--compare", nargs=2, metavar=("BASE_JSON", "CANDIDATE_JSON"))
    args = parser.parse_args(argv)

    if args.compare:
        output = Path(args.output_markdown) if args.output_markdown else None
        return compare_reports(Path(args.compare[0]), Path(args.compare[1]), output)
    return run_evaluation(args)


if __name__ == "__main__":
    sys.exit(main())
