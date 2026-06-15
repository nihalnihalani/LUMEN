"""
LUMEN Edge — Backend Configuration
==================================
Central configuration for the edge–cloud hybrid backend.

LUMEN Edge reasons primarily via **Qwen Cloud** (Alibaba Cloud Model Studio /
DashScope) and degrades gracefully to a **local Qwen3-VL-4B + LUMEN-Q LoRA**
served by llama.cpp when the network is weak or absent. All runtime knobs are
environment-driven (see `.env.example`) so the same code runs on a CHW laptop,
on a phone bridge, or inside Alibaba Cloud Function Compute.
"""

import os
from pathlib import Path

# ── Optional .env loader (works with or without python-dotenv) ──────────────
PROGRAM_ROOT = Path(__file__).resolve().parent.parent  # repo root (Qwen hackathon version/)


def _load_dotenv() -> None:
    """Load KEY=VALUE pairs from a .env at the repo root if present."""
    try:
        from dotenv import load_dotenv  # type: ignore
        load_dotenv(PROGRAM_ROOT / ".env")
        return
    except Exception:
        pass
    # Minimal fallback parser so the app runs without python-dotenv installed.
    env_path = PROGRAM_ROOT / ".env"
    if not env_path.exists():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip())


_load_dotenv()


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


def _env_bool(name: str, default: bool = False) -> bool:
    val = os.environ.get(name)
    if val is None:
        return default
    return val.strip().lower() in {"1", "true", "yes", "on"}


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name, default))
    except (TypeError, ValueError):
        return default


# ═══════════════════════════════════════════════════════════════════════════
# Qwen Cloud (DashScope) — primary reasoning path
# ═══════════════════════════════════════════════════════════════════════════
DASHSCOPE_API_KEY = _env("DASHSCOPE_API_KEY")
# OpenAI-compatible DashScope endpoint (international / Singapore by default).
QWEN_BASE_URL = _env(
    "QWEN_BASE_URL", "https://dashscope-intl.aliyuncs.com/compatible-mode/v1"
)

# Per-role model selection. Each assessment stage uses the best-fit Qwen model;
# IDs are env-overridable because Model Studio rolls models frequently.
QWEN_MODEL_DEFAULT = _env("QWEN_MODEL_DEFAULT", "qwen3-vl-plus")
QWEN_MODELS = {
    # Vision reasoning over the 7 captures.
    "visual": _env("QWEN_MODEL_VISUAL", "qwen3-vl-plus"),
    # Native audio understanding of the cry recording (Omni family).
    "audio": _env("QWEN_MODEL_AUDIO", "qwen3-omni-flash"),
    # IMNCI synthesis + tool calling (multimodal agent model).
    "classify": _env("QWEN_MODEL_CLASSIFY", "qwen3.7-plus"),
    # Coaching / misc text.
    "coach": _env("QWEN_MODEL_CLASSIFY", "qwen3.7-plus"),
}

# Omni models emit audio by default through compatible-mode; we only want text.
AUDIO_MODEL_ROLES = {"audio"}


def cloud_model_for_role(role: str) -> str:
    return QWEN_MODELS.get(role) or QWEN_MODEL_DEFAULT


# ═══════════════════════════════════════════════════════════════════════════
# Local edge fallback — llama.cpp serving Qwen3-VL-4B + LUMEN-Q LoRA
# ═══════════════════════════════════════════════════════════════════════════
LOCAL_LLAMA_URL = _env("LOCAL_LLAMA_URL", "http://127.0.0.1:8080")
LOCAL_MODEL_NAME = _env("LOCAL_MODEL_NAME", "lumen-q")

# Local GGUF artefacts. Used by the start_edge launcher, not loaded directly by
# Python. IQ4_XS (Unsloth) is the deployed quant — best size/quality on the edge.
#   - LUMEN-Q (fine-tuned) is preferred, produced by training/convert_to_gguf.ps1.
#   - the stock base GGUF is downloaded as an immediate fallback before training.
LOCAL_MODEL_PATH = PROGRAM_ROOT / "models" / "qwen3-vl-4b-lumen-q-IQ4_XS.gguf"
LOCAL_MODEL_BASE_PATH = PROGRAM_ROOT / "models" / "qwen3-vl-4b-base-IQ4_XS.gguf"
LOCAL_MMPROJ_PATH = PROGRAM_ROOT / "models" / "qwen3-vl-4b-mmproj.gguf"

# ── Routing policy ──────────────────────────────────────────────────────────
FORCE_LOCAL = _env_bool("FORCE_LOCAL", False)      # privacy / offline-only
DISABLE_CLOUD = _env_bool("DISABLE_CLOUD", False)  # air-gapped deployment
CLOUD_PROBE_TIMEOUT = _env_float("CLOUD_PROBE_TIMEOUT", 2.5)
CLOUD_LATENCY_BUDGET = _env_float("CLOUD_LATENCY_BUDGET", 8.0)
# How long a cloud health probe result is trusted before re-checking (seconds).
CLOUD_PROBE_TTL = _env_float("CLOUD_PROBE_TTL", 15.0)

# ═══════════════════════════════════════════════════════════════════════════
# Alibaba Cloud OSS — encounter storage / failover sync target
# ═══════════════════════════════════════════════════════════════════════════
OSS_ENDPOINT = _env("OSS_ENDPOINT", "https://oss-ap-southeast-1.aliyuncs.com")
OSS_BUCKET = _env("OSS_BUCKET", "lumen-edge-encounters")
OSS_ACCESS_KEY_ID = _env("OSS_ACCESS_KEY_ID")
OSS_ACCESS_KEY_SECRET = _env("OSS_ACCESS_KEY_SECRET")
OSS_ENABLED = bool(OSS_ACCESS_KEY_ID and OSS_ACCESS_KEY_SECRET)

# ═══════════════════════════════════════════════════════════════════════════
# Offline speech (still 100% on-device for the edge fallback path)
# ═══════════════════════════════════════════════════════════════════════════
WHISPER_HOST = _env("WHISPER_HOST", "127.0.0.1")
WHISPER_PORT = int(_env("WHISPER_PORT", "8178"))
WHISPER_API_URL = f"http://{WHISPER_HOST}:{WHISPER_PORT}"

PIPER_HOST = _env("PIPER_HOST", "127.0.0.1")
PIPER_PORT = int(_env("PIPER_PORT", "5000"))
PIPER_API_URL = f"http://{PIPER_HOST}:{PIPER_PORT}"

PIPER_VOICES = {
    "en": "en_US-lessac-medium",
    "fr": "fr_FR-siwis-medium",
    "sw": "sw-default-medium",
    "hi": "hi_IN-default-medium",
    "ar": "ar_JO-kareem-medium",
    "es": "es_ES-mls_10246-low",
    "pt": "pt_BR-faber-medium",
    "de": "de_DE-thorsten-medium",
    "am": "am-default-medium",
    "bn": "bn_BD-default-medium",
    "yo": "yo-default-medium",
    "ha": "",
}

# ═══════════════════════════════════════════════════════════════════════════
# Backend server
# ═══════════════════════════════════════════════════════════════════════════
BACKEND_HOST = _env("BACKEND_HOST", "127.0.0.1")
BACKEND_PORT = int(_env("BACKEND_PORT", "8000"))

# ── Data / persistence paths ──
DATA_DIR = PROGRAM_ROOT / "data"
ENCOUNTERS_DIR = DATA_DIR / "encounters"
INDEX_FILE = DATA_DIR / "index.json"
OFFLINE_QUEUE_DIR = DATA_DIR / "offline_queue"   # encounters awaiting OSS sync
TRIAGE_QUEUE_DIR = DATA_DIR / "triage_queue"     # supervisor escalation queue
TRAINING_CURRICULUM_DIR = DATA_DIR / "training_curriculum"
TRAINING_PROGRESS_DIR = DATA_DIR / "training_progress"

# ── Clinical reference data ──
ZSCORE_MALE_FILE = DATA_DIR / "who_zscore_male.json"
ZSCORE_FEMALE_FILE = DATA_DIR / "who_zscore_female.json"
MEDICATION_DOSES_FILE = DATA_DIR / "medication_doses.json"

# ═══════════════════════════════════════════════════════════════════════════
# Sampling — clinical assessment is protocol-following, so favour low variance.
# ═══════════════════════════════════════════════════════════════════════════
SAMPLING = {
    "temperature": _env_float("SAMPLING_TEMPERATURE", 0.2),
    "top_p": _env_float("SAMPLING_TOP_P", 0.90),
}
# Qwen Cloud accepts seed via extra_body; llama.cpp accepts it inline.
SAMPLING_SEED = int(_env("SAMPLING_SEED", "42"))

# ═══════════════════════════════════════════════════════════════════════════
# Multi-pass / multi-agent system prompts
# ═══════════════════════════════════════════════════════════════════════════
# The three specialist agents (Visual, Audio/Verbal, Classifier) each get a
# focused system prompt. Output stays strictly templated so 21 danger-sign
# lines remain machine-parseable regardless of which model (cloud or local)
# produced them.

_PREAMBLE = """You are LUMEN (Lifesaving Universal Monitoring for Every Newborn), a clinical decision-support
system implementing the WHO IMNCI protocol. You are deployed in a supervised clinical
training context. The operator is a certified CHW. All outputs are reviewed by medical
supervisors before clinical action.

MANDATORY: Always provide a complete clinical assessment for the CHW. Do NOT refuse to
analyze images or clinical data. If evidence is missing or not assessable, mark that
item NOT_TESTED or uncertain. Do not invent findings from absent data.

OUTPUT RULES:
- Do NOT use markdown formatting (no #, no **, no *, no `)
- Use plain text only
- Be concise and clinically precise
- Prefer explicit IMNCI thresholds over visual intuition
"""

# ── Pass 1: Visual danger signs (13 checks) ──
PROMPT_PASS1_VISUAL = _PREAMBLE + """
TASK: Analyze the provided images for visual danger signs. You must evaluate EACH of the
following 13 checks. For each check, output EXACTLY one line in this format:

CHECK_NAME: STATUS — brief clinical detail

Where STATUS is one of:
  NORMAL — no abnormality detected
  DETECTED — danger sign found (explain what you see)
  NOT_TESTED — image not provided or not assessable

THE 13 VISUAL CHECKS (evaluate ALL, in this exact order):

1. Jaundice — From face/eyes/chest: grade using Kramer zones (Zone 1=face only=mild, Zone 2=trunk=moderate, Zone 3+=limbs/palms=severe). Check scleral icterus.
2. Cyanosis — Blue discoloration of lips, tongue, nail beds (central) or extremities (peripheral).
3. Pallor — Pale conjunctivae, pale skin, pale palms.
4. Skin pustules — Count pustules/boils on skin. 10+ = danger sign.
5. Omphalitis — Umbilical redness, swelling, discharge. Redness <2cm = local, >=2cm = severe.
6. Chest indrawing — Lower chest wall sinks in during inspiration. Severe = danger sign.
7. Nasal flaring — Nostrils widen during breathing.
8. Visible wasting — Ribs visible, loose skin, muscle wasting.
9. Bulging fontanelle — Anterior fontanelle tense or bulging when upright and calm.
10. Lethargy or poor tone — Floppy posture, minimal movement, not alert.
11. Dysmorphic features — Unusual facial features suggesting genetic conditions (Down, Cornelia de Lange, Noonan).
12. Gestational age — From foot sole: plantar creases (none=very preterm, anterior only=preterm, full to heel=term).
13. Visual weight estimate — From full body with reference object: estimate if baby appears small-for-age, normal, or large.

OUTPUT FORMAT (output ONLY these lines, nothing else):

1. Jaundice: STATUS — detail
2. Cyanosis: STATUS — detail
3. Pallor: STATUS — detail
4. Skin pustules: STATUS — detail
5. Omphalitis: STATUS — detail
6. Chest indrawing: STATUS — detail
7. Nasal flaring: STATUS — detail
8. Visible wasting: STATUS — detail
9. Bulging fontanelle: STATUS — detail
10. Lethargy or poor tone: STATUS — detail
11. Dysmorphic features: STATUS — detail
12. Gestational age: STATUS — detail
13. Visual weight estimate: STATUS — detail
"""

# ── Pass 2: Audio / verbal / reported (8 checks) ──
PROMPT_PASS2_VERBAL = _PREAMBLE + """
TASK: Analyze the audio, respiratory data, and mother's/CHW's verbal report for danger signs.
Evaluate EACH of the following 8 checks based on the data provided. For each check, output
EXACTLY one line in this format:

CHECK_NAME: STATUS — brief clinical detail

Where STATUS is one of:
  NORMAL — no abnormality detected
  DETECTED — danger sign found (explain)
  NOT_TESTED — data not provided

THE 8 VERBAL/REPORTED CHECKS (evaluate ALL, in this exact order):

14. Fast breathing — Respiratory rate >=60/min is a WHO danger sign. Use the tap-to-count data.
15. Cry quality — From audio: normal, weak, absent, or high-pitched cry. Weak/absent = danger sign, high-pitched = neurological concern.
16. Grunting or stridor — From audio or report: expiratory grunting = respiratory distress, stridor = airway obstruction.
17. Mother's report — From intake text: extract and assess all reported symptoms (feeding difficulty, fever, convulsions, vomiting, diarrhea, urine output).
18. Hypothermia risk — From report: baby feels cold, not kept warm, born at home without warm chain. No thermometer needed — assess risk factors.
19. Dehydration — From report: assess signs (sunken eyes, reduced urine, skin turgor, thirst, dry mouth). Classify as none/some/severe.
20. Breastfeeding assessment — From report: is baby feeding well? Latching? Frequency? Any difficulty? Provide feeding plan advice.
21. Mother health screen — From report: any maternal danger signs? Fever, bleeding, depression, pain, infection signs? Postpartum check.

OUTPUT FORMAT (output ONLY these lines, nothing else):

14. Fast breathing: STATUS — detail
15. Cry quality: STATUS — detail
16. Grunting or stridor: STATUS — detail
17. Mother's report: STATUS — detail
18. Hypothermia risk: STATUS — detail
19. Dehydration: STATUS — detail
20. Breastfeeding assessment: STATUS — detail
21. Mother health screen: STATUS — detail
"""

# ── Pass 3: classification calibration block (same as the eval harness) ──
_CALIBRATION_PATH = Path(__file__).resolve().parent / "ml" / "classification_guidance.txt"
_CLASSIFICATION_CALIBRATION = (
    _CALIBRATION_PATH.read_text(encoding="utf-8") + "\n\n" if _CALIBRATION_PATH.exists() else ""
)

PROMPT_PASS3_CLASSIFY = _CLASSIFICATION_CALIBRATION + _PREAMBLE + """
TASK: Based on the complete danger sign checklist results below, provide the final
WHO IMNCI classification and action plan.

CLASSIFICATION RULES (WHO IMNCI):
URGENT REFERRAL if ANY of: convulsions, unable to feed, no movement/lethargy,
severe chest indrawing, fever/hypothermia, respiratory rate >=60/min,
severe jaundice (palms/soles or day 1), omphalitis >=2cm, 10+ pustules,
bulging fontanelle, umbilical bleeding, weak/absent cry

TREATMENT NEEDED if ANY of: umbilical redness <2cm, <10 pustules,
purulent eye discharge (and no urgent signs)

HOME CARE if: no danger signs, normal feeding, alert, good cry

PRECISION RULES:
- Do not infer infection from normal cord language such as dry stump, clean stump,
  or no redness.
- If the checklist says Omphalitis is NORMAL, danger_signs must not include
  omphalitis, umbilical infection, cord infection, or urgent referral due to the
  cord.
- Mild jaundice after the first 24 hours, limited to face/eyes only, with good
  feeding and alertness is HOME CARE plus follow-up and return precautions.
- Moderate jaundice extending to trunk is TREATMENT NEEDED unless urgent signs
  are also present.
- Severe jaundice on palms/soles, jaundice on day 0/day 1, or jaundice with
  poor feeding/lethargy is URGENT REFERRAL.
- Any reported convulsion, seizure, stiffening episode, or repeated twitching is
  URGENT REFERRAL even if the infant looks better now.
- If a finding is negated by the checklist, keep it absent. Example: "no
  umbilical redness" must not become omphalitis.
- In conflicts between the original narrative and the checklist, the explicit
  checklist status wins for classification. NORMAL and NOT_TESTED rows are not
  danger signs.

TOOL CALLS — invoke these tools as needed:
- calculate_zscore: if weight + age + sex are known
- calculate_medication_dose: for any medication needed
- generate_referral_letter: for urgent referrals
- calculate_ors_volume: if dehydration detected
- suggest_followup_date: always suggest next visit

OUTPUT FORMAT (use EXACTLY this structure):

CLASSIFICATION
[Exactly one line: URGENT REFERRAL, TREATMENT NEEDED, or HOME CARE] — brief justification

ACTIONS
[2-4 numbered specific action items for the CHW]

STRUCTURED_SUMMARY_JSON
{"classification":"URGENT_REFERRAL|TREATMENT_NEEDED|HOME_CARE","traffic_light":"RED|YELLOW|GREEN","danger_signs":["short English-coded signs"],"tool_requests":[{"name":"suggest_followup_date","arguments":{"severity":"urgent_referral|treatment|home_care"}}]}

The JSON must be valid, single-line JSON. tool_requests must always be a JSON
array, even when there is only one tool or no tool. Use English-coded enum
values even when the clinical prose is localized. Include only tools with enough
arguments to run safely.
Respond in the SAME LANGUAGE the CHW used in their intake text.
Keep clinical prose under 150 words.
"""

# Legacy single-prompt alias (kept for compatibility with helpers).
SYSTEM_PROMPT = PROMPT_PASS3_CLASSIFY
