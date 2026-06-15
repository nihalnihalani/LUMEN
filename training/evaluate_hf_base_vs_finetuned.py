"""
LUMEN-Q — direct base-vs-fine-tuned evaluation (no backend / no GGUF needed)
============================================================================
Loads the STOCK Qwen3-VL-4B and the FINE-TUNED LUMEN-Q model with the *same*
loader and prompts them on a held-out jaundice split, then scores severity
accuracy + WHO IMNCI traffic-light accuracy for each. This directly answers
"is the base model good enough, and did fine-tuning help?" without standing up
llama.cpp + the backend.

Leakage control: training (train_qwen_vl.py) shuffles vision rows with
random.Random(3407) and keeps the FIRST LUMEN_Q_VISION_FRAC (0.5) for training.
We rebuild that exact partition and evaluate ONLY on rows in the held-out half,
so no evaluated image was seen during training.

Usage (from training/, inside the .venv):
  python evaluate_hf_base_vs_finetuned.py                 # base + fine-tuned, 30/class
  python evaluate_hf_base_vs_finetuned.py --per-class 20
  python evaluate_hf_base_vs_finetuned.py --which base    # only base
  python evaluate_hf_base_vs_finetuned.py --which finetuned
Reports land in eval_reports/ (JSON + Markdown).
"""

import argparse
import gc
import json
import os
import random
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

os.environ.setdefault("UNSLOTH_COMPILE_DISABLE", "1")
os.environ.setdefault("TORCHDYNAMO_DISABLE", "1")

import unsloth  # noqa: F401  (import before torch/transformers)
from unsloth import FastVisionModel
import torch
from PIL import Image

HERE = Path(__file__).resolve().parent
DATA_DIR = Path(os.environ.get("LUMEN_Q_DATA_DIR", HERE.parent.parent / "Program" / "training"))
IMAGE_DIR = Path(os.environ.get("LUMEN_Q_IMAGE_DIR", DATA_DIR / "processed_vision_data"))
VISION_DATASET = DATA_DIR / "vision_training_data.jsonl"
REPORT_DIR = HERE / "eval_reports"

BASE_MODEL = os.environ.get("QWEN_VL_MODEL", "unsloth/Qwen3-VL-4B-Instruct")
FINETUNED_DIR = HERE / "qwen-vl-4b-lumen-q-merged"

SEED = 3407
VISION_FRAC = float(os.environ.get("LUMEN_Q_VISION_FRAC", "0.5"))
IMAGE_SIZE = int(os.environ.get("LUMEN_Q_IMAGE_SIZE", "384"))
MAX_NEW_TOKENS = int(os.environ.get("LUMEN_Q_EVAL_MAX_NEW", "200"))

JAUNDICE_LABELS = ["normal", "mild", "moderate", "high", "severe"]
SEV_RANK = {l: i for i, l in enumerate(JAUNDICE_LABELS)}

COMPACT_SYSTEM = (
    "You are LUMEN, a WHO IMNCI neonatal clinical decision-support assistant operated by a "
    "trained community health worker. Always give a complete, concise clinical assessment; "
    "if evidence is missing, mark it NOT_TESTED. Do not invent findings."
)

QUESTION = (
    "Assess this newborn's skin for neonatal jaundice. Grade the jaundice severity as exactly one "
    "of: normal, mild, moderate, high, severe. Then give the WHO IMNCI triage as RED, YELLOW, or "
    "GREEN. End with a line formatted exactly: 'SEVERITY: <grade> | TRIAGE: <color>'."
)

SEV_RE = re.compile(
    r"Visual assessment consistent with (normal|mild|moderate|high|severe) jaundice", re.I
)
FINAL_RE = re.compile(r"SEVERITY:\s*(normal|mild|moderate|high|severe)", re.I)


def expected_traffic(severity: str) -> str:
    # Matches the corpus convention exactly (verified across all 15976 graded
    # rows) and the original evaluate_inference.py mapping.
    if severity in {"high", "severe"}:
        return "RED"
    if severity == "moderate":
        return "YELLOW"
    return "GREEN"  # normal, mild


def predicted_traffic(text: str) -> str | None:
    # The corpus answer marks triage with an emoji + the colour word under a
    # "## CLASSIFICATION" heading. Emoji is the least ambiguous signal.
    if "\U0001f534" in text:  # 🔴
        return "RED"
    if "\U0001f7e1" in text:  # 🟡
        return "YELLOW"
    if "\U0001f7e2" in text:  # 🟢
        return "GREEN"
    t = text.upper()
    # Explicit "TRIAGE: X" or a colour word right after CLASSIFICATION/TRIAGE.
    m = re.search(r"(?:TRIAGE|CLASSIFICATION)\b[^\n]*?\b(RED|YELLOW|GREEN)\b", t)
    if m:
        return m.group(1)
    # Whole-word fallback (avoids matching RED inside "REQUIRED").
    for color in ("RED", "YELLOW", "GREEN"):
        if re.search(rf"\b{color}\b", t):
            return color
    return None


def extract_severity(text: str) -> str | None:
    """Best-effort severity from free text. Prefer the corpus phrasing, then a
    grade adjacent to the word 'jaundice', then explicit no-jaundice, then the
    first severity keyword by appearance (not most-severe, to avoid latching on
    to 'watch for severe danger signs' style boilerplate)."""
    m = FINAL_RE.search(text)
    if m:
        return m.group(1).lower()
    m = SEV_RE.search(text)
    if m:
        return m.group(1).lower()
    low = text.lower()
    m = re.search(r"\b(normal|mild|moderate|high|severe)\b[^.\n]{0,40}jaundice", low)
    if m:
        return m.group(1)
    m = re.search(r"jaundice[^.\n]{0,40}\b(normal|mild|moderate|high|severe)\b", low)
    if m:
        return m.group(1)
    if any(p in low for p in ("no jaundice", "no visible jaundice", "not jaundiced",
                              "without jaundice", "normal skin color", "normal colour")):
        return "normal"
    found = [(m.start(), m.group(1)) for m in re.finditer(r"\b(normal|mild|moderate|high|severe)\b", low)]
    if found:
        return min(found, key=lambda x: x[0])[1]
    return None


def _resolve_image(path_val):
    if not path_val:
        return None
    candidate = IMAGE_DIR / Path(str(path_val)).name
    return str(candidate) if candidate.exists() else None


def build_holdout(per_class: int) -> list[dict]:
    rows = []
    with open(VISION_DATASET, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    # Reproduce training's partition: shuffle the list, first VISION_FRAC -> train.
    order = list(range(len(rows)))
    random.Random(SEED).shuffle(order)
    cut = int(len(order) * VISION_FRAC)
    held = set(order[cut:])

    by_sev: dict[str, list[dict]] = defaultdict(list)
    for i in held:
        rec = rows[i]
        try:
            msgs = rec["messages"]
            assistant = msgs[2].get("content", "")
            user_content = msgs[1]["content"]
        except (KeyError, IndexError, TypeError):
            continue
        if not isinstance(assistant, str):
            continue
        m = SEV_RE.search(assistant)
        if not m:
            continue
        severity = m.group(1).lower()
        img = None
        prompt = ""
        for part in user_content:
            if isinstance(part, dict):
                if part.get("type") == "image":
                    img = _resolve_image(part.get("image") or part.get("path") or part.get("url"))
                elif part.get("type") == "text":
                    prompt = part.get("text", "")
        if img is None:
            continue
        by_sev[severity].append({"severity": severity, "image": img, "prompt": prompt})

    rng = random.Random(SEED + 1)
    cases = []
    for sev in JAUNDICE_LABELS:
        pool = by_sev[sev]
        rng.shuffle(pool)
        cases.extend(pool[:per_class])
    rng.shuffle(cases)
    return cases


def load_model(model_path: str):
    model, processor = FastVisionModel.from_pretrained(
        model_path, load_in_4bit=True, max_seq_length=1024,
    )
    FastVisionModel.for_inference(model)
    return model, processor


def run_model(label: str, model_path: str, cases: list[dict]) -> dict:
    print(f"\n=== Evaluating '{label}'  model={model_path} ===")
    model, processor = load_model(model_path)
    results = []
    correct = traffic_correct = parsed = severe_tp = severe_fn = 0
    severe_total = 0
    for n, case in enumerate(cases, 1):
        image = Image.open(case["image"]).convert("RGB")
        if max(image.size) > IMAGE_SIZE:
            image.thumbnail((IMAGE_SIZE, IMAGE_SIZE))
        # Proven Unsloth FastVisionModel inference pattern: image placeholder in
        # the chat template, then pass the PIL image + templated text to the
        # processor separately (robust across transformers versions).
        # Use each case's real training-style prompt (same format both models saw
        # in the corpus) so the fine-tuned model is judged in-distribution; the
        # identical prompt is given to the base model, so the comparison is fair.
        user_prompt = case.get("prompt") or QUESTION
        messages = [
            {"role": "system", "content": [{"type": "text", "text": COMPACT_SYSTEM}]},
            {"role": "user", "content": [{"type": "image"},
                                          {"type": "text", "text": user_prompt}]},
        ]
        input_text = processor.apply_chat_template(messages, add_generation_prompt=True)
        inputs = processor(image, input_text, add_special_tokens=False,
                           return_tensors="pt").to(model.device)
        prompt_len = inputs["input_ids"].shape[1]
        with torch.inference_mode():
            out = model.generate(**inputs, max_new_tokens=MAX_NEW_TOKENS,
                                 do_sample=False, use_cache=True)
        text = processor.batch_decode(
            out[:, prompt_len:], skip_special_tokens=True
        )[0].strip()

        gt = case["severity"]
        pred = extract_severity(text)
        pred_tl = predicted_traffic(text)
        gt_tl = expected_traffic(gt)
        ok = pred == gt
        tl_ok = pred_tl == gt_tl
        if pred is not None:
            parsed += 1
        correct += int(ok)
        traffic_correct += int(tl_ok)
        if gt in {"high", "severe"}:
            severe_total += 1
            if pred in {"high", "severe"}:
                severe_tp += 1
            else:
                severe_fn += 1
        results.append({
            "image": Path(case["image"]).name, "gt": gt, "pred": pred,
            "gt_traffic": gt_tl, "pred_traffic": pred_tl, "correct": ok,
            "output": text[:600],
        })
        print(f"  [{n}/{len(cases)}] gt={gt:8s} pred={str(pred):8s} tl={pred_tl} {'OK' if ok else 'X'}")

    total = len(cases)
    summary = {
        "label": label, "model": str(model_path), "n": total,
        "severity_accuracy": round(correct / total, 4) if total else 0.0,
        "traffic_accuracy": round(traffic_correct / total, 4) if total else 0.0,
        "parse_rate": round(parsed / total, 4) if total else 0.0,
        "severe_recall": round(severe_tp / severe_total, 4) if severe_total else None,
        "severe_total": severe_total, "severe_missed": severe_fn,
    }
    print(f"  -> severity_acc={summary['severity_accuracy']} "
          f"traffic_acc={summary['traffic_accuracy']} parse={summary['parse_rate']} "
          f"severe_recall={summary['severe_recall']}")
    del model
    gc.collect()
    torch.cuda.empty_cache()
    return {"summary": summary, "results": results}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--per-class", type=int, default=30)
    ap.add_argument("--which", choices=["both", "base", "finetuned"], default="both")
    ap.add_argument("--finetuned-dir", default=str(FINETUNED_DIR))
    args = ap.parse_args()

    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    cases = build_holdout(args.per_class)
    print(f"Held-out eval cases: {len(cases)}  by severity={dict(Counter(c['severity'] for c in cases))}")
    if not cases:
        raise SystemExit("No held-out jaundice cases found — check LUMEN_Q_DATA_DIR / images.")

    runs = {}
    if args.which in ("both", "base"):
        runs["base"] = run_model("base", BASE_MODEL, cases)
    if args.which in ("both", "finetuned"):
        ft = Path(args.finetuned_dir)
        if not ft.exists():
            raise SystemExit(f"Fine-tuned model not found: {ft} (run train_qwen_vl.py --stage all first)")
        runs["finetuned"] = run_model("finetuned", str(ft), cases)

    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    payload = {"created": stamp, "n_cases": len(cases),
               "by_severity": dict(Counter(c["severity"] for c in cases)),
               "runs": {k: v for k, v in runs.items()}}
    out_json = REPORT_DIR / f"base_vs_finetuned-{stamp}.json"
    out_json.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    lines = [f"# LUMEN-Q base vs fine-tuned — {stamp}", "",
             f"Held-out cases: **{len(cases)}** (per-class {args.per_class}); "
             f"by severity: {dict(Counter(c['severity'] for c in cases))}", "",
             "| Model | Severity acc | Traffic-light acc | Parse rate | Severe recall | Severe missed |",
             "|---|---|---|---|---|---|"]
    for k in ("base", "finetuned"):
        if k in runs:
            s = runs[k]["summary"]
            lines.append(f"| {k} | {s['severity_accuracy']:.3f} | {s['traffic_accuracy']:.3f} | "
                         f"{s['parse_rate']:.3f} | {s['severe_recall']} | {s['severe_missed']}/{s['severe_total']} |")
    out_md = REPORT_DIR / f"base_vs_finetuned-{stamp}.md"
    out_md.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\nSaved:\n  {out_json}\n  {out_md}")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
