"""
LUMEN ML ensemble — the hybrid LLM + gradient-boosted decision layer.

This is the exact decision logic used in the evaluation harness, packaged for the
live backend:

  * lumen_clinical_gbm.txt  — LightGBM that distils the WHO IMNCI young-infant
    danger-sign algorithm; consumes the structured danger-sign profile and emits a
    calibrated traffic-light classification.
  * lumen_jaundice_gbm.txt  — LightGBM that grades neonatal jaundice
    colorimetrically from a calibration-card photo (white-balance against the card's
    reference patches -> central skin window -> CIE-Lab / yellowness features), the
    same principle as smartphone transcutaneous bilirubinometry. Best-effort: if no
    usable reference is present it gray-world-falls-back and the LLM grade wins.

Arbitration: the calibrated GBM produces the final classification; Qwen3-VL produces
the clinical reasoning and the localised action plan; any disagreement is reported
so the encounter can be routed to supervisor review.

If `lightgbm` / `numpy` are not installed the module degrades gracefully: `available`
is False and the backend falls back to the LLM-only path with the WHO-IMNCI rule as a
deterministic cross-check.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

_HERE = Path(__file__).resolve().parent
TRAFFIC = ["GREEN", "YELLOW", "RED"]
_JAUNDICE_SEV = ["normal", "mild", "moderate", "high", "severe"]
_SEV_TO_TRAFFIC = {"normal": "GREEN", "mild": "GREEN", "moderate": "YELLOW", "high": "RED", "severe": "RED"}
_CLS_FOR_TL = {"GREEN": "HOME_CARE", "YELLOW": "TREATMENT_NEEDED", "RED": "URGENT_REFERRAL"}

# --- optional heavy deps -------------------------------------------------------------
try:
    import numpy as _np
    import lightgbm as _lgb
    from . import clinical_features as _cf
    from . import jaundice_features as _jf
    _CLINICAL = _lgb.Booster(model_file=str(_HERE / "lumen_clinical_gbm.txt"))
    _JAUNDICE = _lgb.Booster(model_file=str(_HERE / "lumen_jaundice_gbm.txt"))
    available = True
except Exception as _exc:  # pragma: no cover - environment without lightgbm/numpy
    _np = None
    _CLINICAL = _JAUNDICE = _cf = _jf = None
    available = False
    _IMPORT_ERROR = _exc


# --- public API ----------------------------------------------------------------------
def clinical_traffic(request: dict[str, Any]) -> dict[str, Any]:
    """Run the IMNCI gradient-boosted classifier on an assessment request.

    `request` carries the fields the clinical pipeline already has:
      intake_text, respiratory_rate, patient_weight_kg, patient_age_days, patient_sex.
    Returns {traffic, probs:{GREEN,YELLOW,RED}, rule_traffic}.
    """
    vec, fd = _cf.features_for_request(request)
    probs = _CLINICAL.predict(vec.reshape(1, -1))[0]
    idx = int(_np.argmax(probs))
    return {
        "traffic": TRAFFIC[idx],
        "probs": {TRAFFIC[i]: float(probs[i]) for i in range(3)},
        "rule_traffic": _cf.imnci_label(fd),  # deterministic WHO-IMNCI cross-check
    }


def jaundice_grade(image) -> dict[str, Any]:
    """Run the colorimetric jaundice grader on a captured image (path / bytes / PIL).

    Returns {severity, traffic, probs:{...}} or {available: False, error: ...} on failure.
    """
    try:
        feats = _jf.extract_features(image).reshape(1, -1)
        sev_probs = _JAUNDICE.predict(feats)[0]
        sev = _JAUNDICE_SEV[int(_np.argmax(sev_probs))]
        tl = _np.array([sev_probs[0] + sev_probs[1], sev_probs[2], sev_probs[3] + sev_probs[4]])
        return {
            "severity": sev,
            "traffic": TRAFFIC[int(_np.argmax(tl))],
            "severity_probs": {_JAUNDICE_SEV[i]: float(sev_probs[i]) for i in range(5)},
        }
    except Exception as exc:
        return {"available": False, "error": f"{type(exc).__name__}: {exc}"}


_SUMMARY_RE = re.compile(r"STRUCTURED_SUMMARY_JSON\s*:?\s*(?:\r?\n)?\s*(\{[^\r\n]+\})", re.I)


def parse_llm_traffic(text: str) -> str:
    """Best-effort extraction of the traffic-light from the LLM's Pass-3 output."""
    t = text or ""
    m = _SUMMARY_RE.search(t)
    if m:
        v = m.group(1).upper()
        if "URGENT_REFERRAL" in v or re.search(r"\bRED\b", v):
            return "RED"
        if "TREATMENT_NEEDED" in v or re.search(r"\bYELLOW\b", v):
            return "YELLOW"
        if "HOME_CARE" in v or re.search(r"\bGREEN\b", v):
            return "GREEN"
    up = t.upper()
    if re.search(r"\bURGENT REFERRAL\b|\bRED\b", up):
        return "RED"
    if re.search(r"\bTREATMENT NEEDED\b|\bYELLOW\b", up):
        return "YELLOW"
    if re.search(r"\bHOME CARE\b|\bGREEN\b", up):
        return "GREEN"
    return "UNCLEAR"


def arbitrate(llm_traffic: str, gbm_traffic: str) -> dict[str, Any]:
    """Reconcile the LLM and the calibrated GBM.

    The GBM is the authority for the safety-critical traffic-light; the LLM keeps the
    reasoning/action plan. A disagreement is surfaced for supervisor review.
    """
    agreed = (llm_traffic == gbm_traffic) and (llm_traffic in TRAFFIC)
    final = gbm_traffic if gbm_traffic in TRAFFIC else (llm_traffic if llm_traffic in TRAFFIC else "RED")
    return {
        "final_traffic": final,
        "final_classification": _CLS_FOR_TL.get(final, "URGENT_REFERRAL"),
        "llm_traffic": llm_traffic,
        "gbm_traffic": gbm_traffic,
        "agreement": agreed,
        "needs_supervisor_review": not agreed,
    }


def run(request: dict[str, Any], llm_pass3_text: str, jaundice_image=None) -> dict[str, Any]:
    """One-shot ensemble for an encounter. Returns a JSON-serialisable summary dict.

    Always safe to call; if the ML stack is unavailable it returns {available: False}.
    """
    if not available:
        return {"available": False, "reason": f"ml stack unavailable: {_IMPORT_ERROR}"}
    out: dict[str, Any] = {"available": True}
    cl = clinical_traffic(request)
    out["clinical_gbm"] = cl
    if jaundice_image is not None:
        out["jaundice_gbm"] = jaundice_grade(jaundice_image)
    llm_tl = parse_llm_traffic(llm_pass3_text)
    out.update(arbitrate(llm_tl, cl["traffic"]))
    return out


def classification_calibration() -> str:
    """The danger-sign calibration block prepended to the Pass-3 system prompt."""
    f = _HERE / "classification_guidance.txt"
    return f.read_text(encoding="utf-8") if f.exists() else ""
