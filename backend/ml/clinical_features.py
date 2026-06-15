"""
LUMEN clinical danger-sign feature extraction + the WHO IMNCI young-infant rule.

Shared by the backend ensemble (ml/ensemble.py) and the training/eval harness.
The LightGBM model that consumes these features distils the WHO IMNCI
young-infant danger-sign decision logic into a fast (sub-millisecond, on-device)
gradient-boosted classifier. It is ensembled with the Qwen3-VL-4B + LUMEN-Q "Pass 3"
classification as a deterministic safety check.

Feature space (per encounter): the structured danger-sign profile that the LLM also
sees, parsed from the CHW intake + measured vitals (jaundice presence/extent, age,
chest indrawing, grunting, RR, weak cry, cyanosis, fever, hypothermia, cord state,
pustule count, fontanelle, dehydration, feeding, lethargy, convulsion, pallor,
preterm, weight, sex).

Training data: a large synthetic corpus of danger-sign profiles, each labelled by
the IMNCI rule (`imnci_label`). Reported here on a held-out synthetic split AND on
the 37 curated clinical eval cases.

Importable API:
  features_for_request(request)  -> (np.float32 vector, feature_dict)
  imnci_label(feature_dict)      -> "RED" | "YELLOW" | "GREEN"
  FEATURE_NAMES_FULL, TRAFFIC
"""

from __future__ import annotations

import json
import random
import re
import sys
from pathlib import Path

import numpy as np


TRAFFIC = ["GREEN", "YELLOW", "RED"]

FEATURE_NAMES = [
    "age_days", "weight_kg", "sex_female", "resp_rate",
    "jaundice_present", "jaundice_extent",          # extent: 0 none,1 face,2 trunk,3 limbs,4 palms/soles/whole
    "chest_indrawing", "grunting_stridor", "nasal_flaring", "rr_ge_60",
    "weak_absent_cry", "central_cyanosis", "pallor",
    "fever", "measured_cold",
    "omphalitis", "omphalitis_severe", "umbilical_bleeding",
    "pustules", "pustules_many",
    "bulging_fontanelle",
    "diarrhea", "dehydration_signs", "dehydration_severe",
    "feeding_unable", "feeding_poor", "feeding_ok",
    "lethargy", "convulsion",
    "preterm", "low_weight",
]
N_FEATURES = len(FEATURE_NAMES)


# --------------------------------------------------------------------------------------
# parsing helpers
# --------------------------------------------------------------------------------------
_NEG_BEFORE = re.compile(r"\b(no|not|without|denies?|negative for|absent|never|none)\b[\w\s'\-,]{0,30}$")
_NEG_AFTER = re.compile(r"^[\w\s'\-,]{0,30}\b(normal|absent|not (present|yellow|red|swollen|affected)|"
                        r"are not|is not|are normal|is normal|unaffected|clear|fine|negative|denied)\b")


def _has(t: str, *subs: str) -> bool:
    return any(s in t for s in subs)


def _occurs_unnegated(t: str, term: str) -> bool:
    """True if `term` appears at least once NOT inside an obvious negation context."""
    found = False
    for m in re.finditer(re.escape(term), t):
        found = True
        before = t[max(0, m.start() - 32): m.start()]
        after = t[m.end(): m.end() + 32]
        if _NEG_BEFORE.search(before) or _NEG_AFTER.search(after):
            continue
        return True
    return False if found else False


def _pos(t: str, *terms: str) -> bool:
    """Any of `terms` present and not negated."""
    return any(_occurs_unnegated(t, term) for term in terms)


def _present(t: str, term: str) -> bool:
    return _occurs_unnegated(t, term)


def extract_clinical_features(request: dict) -> tuple[np.ndarray, dict]:
    t = (str(request.get("intake_text") or "")).lower()
    rr = request.get("respiratory_rate")
    weight = request.get("patient_weight_kg")
    age = request.get("patient_age_days")
    sex = (str(request.get("patient_sex") or "")).lower()

    if age is None:
        m = re.search(r"(\d+)\s*[- ]?day", t)
        age = int(m.group(1)) if m else None
    if weight is None:
        m = re.search(r"(\d+(?:\.\d+)?)\s*kg", t)
        weight = float(m.group(1)) if m else None
    if rr is None:
        m = re.search(r"(\d{2,3})\s*(?:breaths?\s*per\s*minute|/\s*min|per\s*minute|bpm)", t)
        if not m:
            m = re.search(r"respiratory rate[^\d]{0,12}(\d{2,3})", t)
        rr = int(m.group(1)) if m else None

    # jaundice + extent.  "yellow pus / discharge" is NOT jaundice.
    yellow_skin = bool(re.search(r"yellow(?:ish)?(?!\s+(?:pus|discharge|mucus|fluid|crust|stool|secretion))", t))
    jaundice = (_pos(t, "jaundice", "icteric", "scleral icterus", "icterus") or
                (yellow_skin and _has(t, "skin", "face", "eye", "body", "trunk", "chest", "sclera",
                                      "palm", "sole", "limb", "arm", "leg", "head", "discolor",
                                      "tinge", "tint", "hue"))) and not _has(t, "no jaundice")
    extent = 0
    if jaundice:
        # "limited to face only" / "face only" / "only on the face" -> mild, overrides
        if re.search(r"(face|head|eyes?)[\w\s/]{0,12}only|only[\w\s]{0,12}(face|head|eyes?)|"
                     r"limited to (the )?(face|head|eyes?)|confined to (the )?(face|head|eyes?)", t):
            extent = 1
        elif _pos(t, "palm", "sole", "entire body", "whole body", "all over", "generaliz", "zone 5"):
            extent = 4
        elif _pos(t, "leg", "arm", "limb", "thigh", "zone 3", "zone 4"):
            extent = 3
        elif _pos(t, "trunk", "chest", "abdomen", "belly", "torso", "zone 2"):
            extent = 2
        else:
            extent = 1  # face / eyes / head only (or unspecified -> treat as face/mild-ish)

    chest_indrawing = _pos(t, "indrawing", "retraction", "subcostal", "intercostal recess")
    grunting = _pos(t, "grunting", "stridor")
    nasal_flaring = _pos(t, "nasal flaring", "flaring")
    rr_ge_60 = rr is not None and int(rr) >= 60

    weak_cry = _pos(t, "weak cry", "absent cry", "no cry", "high-pitched cry", "high pitched cry",
                    "very weak cry", "feeble cry", "barely crie", "not crying")
    central_cyanosis = (_pos(t, "blue", "bluish", "cyanos") and
                        _has(t, "lip", "tongue", "mouth", "central", "around the mouth")) or \
                       _has(t, "central cyanosis")
    pallor = _pos(t, "pale", "pallor")

    # fever / hypothermia (measured)
    fever = False
    for m in re.finditer(r"(\d{2}(?:\.\d)?)\s*(?:c|°c|degrees|celsius)", t):
        try:
            if float(m.group(1)) >= 38.0:
                fever = True
        except ValueError:
            pass
    fever = fever or _has(t, "fever", "febrile", "feels hot", "hot to touch")
    fever = fever and not _has(t, "no fever")
    measured_cold = _has(t, "cold to the touch", "cold to touch", "feels cold", "hypotherm",
                         "low temperature", "temperature is low") or \
                    (_has(t, "cold") and _has(t, "hand", "feet", "skin", "mottled")) or \
                    (_has(t, "mottled") and _has(t, "cold"))
    for m in re.finditer(r"(\d{2}(?:\.\d)?)\s*(?:c|°c|degrees|celsius)", t):
        try:
            if float(m.group(1)) < 35.5:
                measured_cold = True
        except ValueError:
            pass

    cord = _has(t, "umbilic", "cord stump", "cord is", "umbilicus", "stump")
    cord_red = (_occurs_unnegated(t, "redness") or _occurs_unnegated(t, "red,") or
                _occurs_unnegated(t, "red ") or _occurs_unnegated(t, "is red") or
                _occurs_unnegated(t, "reddened") or _occurs_unnegated(t, "reddish"))
    omph = cord and (cord_red or _pos(t, "discharge", "pus", "swollen", "swelling", "foul-smelling",
                                      "foul smelling", "purulent"))
    omph_severe = omph and (_has(t, "foul") or _has(t, "onto the abdomen", "onto abdomen",
                                                    "spreading onto", "periumbilical") or
                            bool(re.search(r"\b([2-9]|[1-9]\d)\s*cm\b", t)))
    if omph and re.search(r"(less than|under|about|around)\s*1\s*cm|0\.\d+\s*cm|1\s*cm wide", t):
        omph_severe = False  # explicitly small (<2 cm) local redness
    umb_bleed = (cord and _pos(t, "bleeding", "bleed")) or \
                _has(t, "cord is bleeding", "umbilical bleeding", "bleeding from the cord",
                     "bleeding from cord", "umbilical cord is bleeding")

    pustules = _has(t, "pustule", "boils")
    pustules_many = pustules and (bool(re.search(r"(\d+)\s*(?:small\s*)?pustule", t)) and
                                  any(int(x) >= 10 for x in re.findall(r"(\d+)\s*(?:small\s*)?pustule", t))) or \
                    (pustules and _has(t, "many", "multiple", "more than 1", "numerous", "over 1",
                                       "covering", "widespread"))
    # "more than 12 pustules" -> the regex above catches '12'; "more than 1" guard is loose, refine:
    if pustules and re.search(r"more than\s*(\d+)\s*pustule", t):
        n = int(re.search(r"more than\s*(\d+)\s*pustule", t).group(1))
        pustules_many = n >= 10

    bulging_font = _has(t, "bulging fontanelle", "fontanelle appears tense", "tense and bulging",
                        "fontanelle is bulging", "fontanelle ... bulging") or \
                   (_has(t, "fontanelle") and _has(t, "bulg", "tense") and not _has(t, "sunken fontanelle"))

    diarrhea = _has(t, "diarrh", "loose stool", "watery stool")
    dehy_signs = diarrhea and _has(t, "sunken", "dry mouth", "fewer wet", "less urine", "no urine",
                                   "reduced urine", "no wet diaper", "fewer diapers", "dehydrat",
                                   "drinks eagerly", "thirsty")
    dehy_severe = dehy_signs and (_has(t, "sunken eye") and _has(t, "very sleepy", "lethargic", "unconscious",
                                                                 "no urine", "almost no urine", "unable to drink"))

    feeding_unable = _has(t, "cannot suck", "cannot breastfeed", "unable to feed", "not able to feed",
                          "stopped feeding", "not feeding", "cannot feed", "refuses to feed",
                          "not interested in feeding", "will not feed")
    feeding_poor = (not feeding_unable) and _has(t, "poor feeding", "feeds poorly", "feeding poorly",
                                                 "feeding less", "feeding has decreased", "feeding is reduced",
                                                 "feeds reluctantly", "feeding is weaker", "weaker than yesterday",
                                                 "feeding difficulty", "breastfeeding difficulty",
                                                 "less than usual", "slightly reduced", "feeding poorly",
                                                 "feeds less")
    feeding_ok = (not feeding_unable and not feeding_poor) and _has(t, "feeds well", "feeding well",
                                                                    "breastfeeds well", "breastfeeds often",
                                                                    "breastfeeds 10", "feeds often", "feeding well")

    lethargy = _pos(t, "lethargic", "lethargy", "no spontaneous movement", "almost no movement",
                    "no movement", "floppy", "very sleepy", "difficult to wake", "harder to wake",
                    "hard to wake", "only wakes briefly", "wakes briefly", "barely responsive",
                    "unconscious", "comatose", "drowsy", "unresponsive", "poor tone", "hypotonia",
                    "decreased activity", "less active than")
    convulsion = _pos(t, "convuls", "seizure", "twitching", "trembling", "went stiff", "stiffen",
                      "jerking", "spasm", "fits ", "fitting", "rolling eyes")

    preterm = _has(t, "preterm", "premature") or bool(re.search(r"born at\s*3[0-6]\s*week", t)) or \
              bool(re.search(r"\b3[0-6]\s*weeks?\b", t))
    low_weight = (weight is not None and float(weight) < 2.5)

    fd = {
        "age_days": float(age) if age is not None else -1.0,
        "weight_kg": float(weight) if weight is not None else -1.0,
        "sex_female": 1.0 if sex.startswith("f") else 0.0,
        "resp_rate": float(rr) if rr is not None else -1.0,
        "jaundice_present": float(jaundice), "jaundice_extent": float(extent),
        "chest_indrawing": float(chest_indrawing), "grunting_stridor": float(grunting),
        "nasal_flaring": float(nasal_flaring), "rr_ge_60": float(rr_ge_60),
        "weak_absent_cry": float(weak_cry), "central_cyanosis": float(central_cyanosis),
        "pallor": float(pallor),
        "fever": float(fever), "measured_cold": float(measured_cold),
        "omphalitis": float(omph), "omphalitis_severe": float(omph_severe),
        "umbilical_bleeding": float(umb_bleed),
        "pustules": float(pustules), "pustules_many": float(pustules_many),
        "bulging_fontanelle": float(bulging_font),
        "diarrhea": float(diarrhea), "dehydration_signs": float(dehy_signs),
        "dehydration_severe": float(dehy_severe),
        "feeding_unable": float(feeding_unable), "feeding_poor": float(feeding_poor),
        "feeding_ok": float(feeding_ok),
        "lethargy": float(lethargy), "convulsion": float(convulsion),
        "preterm": float(preterm), "low_weight": float(low_weight),
    }
    vec = np.array([fd[n] for n in FEATURE_NAMES], dtype=np.float32)
    return vec, fd


# --------------------------------------------------------------------------------------
# the WHO IMNCI young-infant rule (the label the GBM distils)
# --------------------------------------------------------------------------------------
def imnci_label(f: dict) -> str:
    age = f["age_days"] if f["age_days"] >= 0 else 7
    j, ext = f["jaundice_present"] >= 0.5, int(round(f["jaundice_extent"]))
    poor_feed = f["feeding_poor"] >= 0.5 or f["feeding_unable"] >= 0.5 or f["lethargy"] >= 0.5

    red = (
        f["convulsion"] >= 0.5 or f["feeding_unable"] >= 0.5 or f["lethargy"] >= 0.5 or
        f["chest_indrawing"] >= 0.5 or f["grunting_stridor"] >= 0.5 or f["rr_ge_60"] >= 0.5 or
        f["weak_absent_cry"] >= 0.5 or f["central_cyanosis"] >= 0.5 or f["pallor"] >= 0.5 or
        f["fever"] >= 0.5 or f["measured_cold"] >= 0.5 or
        f["omphalitis_severe"] >= 0.5 or f["umbilical_bleeding"] >= 0.5 or
        f["pustules_many"] >= 0.5 or f["bulging_fontanelle"] >= 0.5 or
        f["dehydration_severe"] >= 0.5 or
        (j and ext == 4) or (j and ext == 3) or
        (j and age <= 1) or (j and poor_feed)
    )
    if red:
        return "RED"
    yellow = (
        (f["omphalitis"] >= 0.5) or (f["pustules"] >= 0.5) or
        (f.get("purulent_eye", 0) >= 0.5) or
        (j and ext == 2) or
        (f["diarrhea"] >= 0.5 and f["dehydration_signs"] >= 0.5)
    )
    if yellow:
        return "YELLOW"
    return "GREEN"


# --------------------------------------------------------------------------------------
# purulent-eye is parsed separately (not in the 21-item checklist text); add a column
# --------------------------------------------------------------------------------------
def _augment_purulent_eye(t: str, fd: dict, vec: np.ndarray) -> tuple[np.ndarray, dict]:
    pe = (_has(t, "pus") and _has(t, "eye")) or _has(t, "purulent eye", "eye discharge",
                                                     "ophthalmia", "conjunctivitis", "pus from both eyes",
                                                     "yellow pus")
    fd = dict(fd); fd["purulent_eye"] = float(pe)
    return np.append(vec, np.float32(pe)), fd


FEATURE_NAMES_FULL = FEATURE_NAMES + ["purulent_eye"]


def features_for_request(request: dict) -> tuple[np.ndarray, dict]:
    vec, fd = extract_clinical_features(request)
    return _augment_purulent_eye((str(request.get("intake_text") or "")).lower(), fd, vec)
