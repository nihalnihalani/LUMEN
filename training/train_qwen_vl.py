"""
LUMEN-Q — Qwen3-VL-4B QLoRA Training (Unsloth)
==============================================
Fine-tunes **Qwen3-VL-4B-Instruct** on the neonatal-screening task so the
on-device edge fallback can keep up with the Qwen Cloud flagship. Reuses the
exact corpus built for the original LUMEN project (no datasets are copied):

  TEXT   : imnci_training_data.jsonl    (~2k WHO IMNCI instruction/response pairs)
  VISION : vision_training_data.jsonl   (~21k jaundice / skin-tone examples)

Two-stage recipe (the narrative behind "the 4B base isn't good enough"):
  Stage 1 (text)   — language layers only, harden IMNCI classification adherence.
  Stage 2 (vision) — resume from the stage-1 merge, unfreeze vision at a lower LR
                     to push jaundice grading + omphalitis across skin tones.

Tuned for a single RTX 4070 (8-12 GB) via 4-bit QLoRA, gradient checkpointing,
small image size, batch=1 + grad-accum. All knobs are env vars.

Usage (from training/):
  python train_qwen_vl.py --stage all        # text -> vision (default)
  python train_qwen_vl.py --stage text
  python train_qwen_vl.py --stage vision      # needs the stage-1 merge present
  python train_qwen_vl.py --stage combined    # single mixed run (fast path)
  python train_qwen_vl.py --stage text --smoke 5   # 5 steps, no save (sanity)

Env knobs:
  QWEN_VL_MODEL=unsloth/Qwen3-VL-4B-Instruct
  LUMEN_Q_DATA_DIR   dir holding the *.jsonl (default: ../../Program/training)
  LUMEN_Q_IMAGE_DIR  dir holding processed images (default: <DATA_DIR>/processed_vision_data)
  LUMEN_Q_IMAGE_SIZE=384   drop to 256 if you OOM during a vision step
  LUMEN_Q_MAX_LEN=1024
  LUMEN_Q_LORA_R=16
  LUMEN_Q_EPOCHS=1
  LUMEN_Q_VISION_FRAC=0.5  per-source fraction of vision rows to keep
  LUMEN_Q_GRAD_ACCUM=4
"""

import argparse
import gc
import json
import os
from pathlib import Path

# Windows + local Triton builds can fail Inductor during VL vision training.
os.environ.setdefault("UNSLOTH_COMPILE_DISABLE", "1")
os.environ.setdefault("TORCHDYNAMO_DISABLE", "1")

# Import unsloth before torch/transformers so its patches apply.
import unsloth  # noqa: F401
from unsloth import FastVisionModel
from unsloth.trainer import UnslothVisionDataCollator

import torch
from datasets import Dataset
from trl import SFTTrainer, SFTConfig
from PIL import Image

# ── Paths / config ──
HERE = Path(__file__).resolve().parent
DATA_DIR = Path(os.environ.get("LUMEN_Q_DATA_DIR", HERE.parent.parent / "Program" / "training"))
IMAGE_DIR = Path(os.environ.get("LUMEN_Q_IMAGE_DIR", DATA_DIR / "processed_vision_data"))
MODEL_NAME = os.environ.get("QWEN_VL_MODEL", "unsloth/Qwen3-VL-4B-Instruct")

TEXT_DATASET = DATA_DIR / "imnci_training_data.jsonl"
VISION_DATASET = DATA_DIR / "vision_training_data.jsonl"

IMAGE_SIZE = int(os.environ.get("LUMEN_Q_IMAGE_SIZE", "384"))
MAX_LEN = int(os.environ.get("LUMEN_Q_MAX_LEN", "1024"))
LORA_R = int(os.environ.get("LUMEN_Q_LORA_R", "16"))
LORA_ALPHA = int(os.environ.get("LUMEN_Q_LORA_ALPHA", str(LORA_R)))
EPOCHS = float(os.environ.get("LUMEN_Q_EPOCHS", "1"))
VISION_FRAC = float(os.environ.get("LUMEN_Q_VISION_FRAC", "0.5"))
GRAD_ACCUM = int(os.environ.get("LUMEN_Q_GRAD_ACCUM", "4"))
SEED = 3407

OUT_DIR = HERE
STAGE1_MERGED = OUT_DIR / "qwen-vl-4b-lumen-q-stage1-merged"
FINAL_ADAPTER = OUT_DIR / "qwen-vl-4b-lumen-q-final"
FINAL_MERGED = OUT_DIR / "qwen-vl-4b-lumen-q-merged"

# A compact, Qwen-appropriate system prompt (strips the Gemma `<|think|>` token).
COMPACT_SYSTEM = (
    "You are LUMEN, a WHO IMNCI neonatal clinical decision-support assistant operated by a "
    "trained community health worker. Always give a complete, concise clinical assessment; "
    "if evidence is missing, mark it NOT_TESTED. Do not invent findings."
)


# ── Data loading ─────────────────────────────────────────────────────────────
def _remap_image(path_val: str) -> str | None:
    """Stored absolute paths are stale; remap by basename into IMAGE_DIR."""
    if not path_val:
        return None
    candidate = IMAGE_DIR / Path(str(path_val)).name
    return str(candidate) if candidate.exists() else None


def _normalize_record(record: dict) -> dict | None:
    """Convert a stored record into Unsloth's vision conversation format.

    Returns None if a referenced image is missing (so vision rows stay valid).
    """
    messages = []
    for msg in record.get("messages", []):
        role = msg.get("role", "user")
        content = msg.get("content", "")
        parts = []
        if isinstance(content, str):
            text = COMPACT_SYSTEM if role == "system" else content
            parts.append({"type": "text", "text": text})
        elif isinstance(content, list):
            for p in content:
                if not isinstance(p, dict):
                    parts.append({"type": "text", "text": str(p)})
                    continue
                if p.get("type") == "image":
                    img_path = _remap_image(p.get("image") or p.get("path") or p.get("url"))
                    if img_path is None:
                        return None
                    parts.append({"type": "image", "image": img_path})
                else:
                    txt = p.get("text", "")
                    parts.append({"type": "text", "text": COMPACT_SYSTEM if role == "system" else txt})
        messages.append({"role": role, "content": parts})
    return {"messages": messages}


def _load_jsonl(path: Path) -> list[dict]:
    rows = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return rows


def _has_image(rec: dict) -> bool:
    for m in rec.get("messages", []):
        for p in m.get("content", []):
            if isinstance(p, dict) and p.get("type") == "image":
                return True
    return False


def build_dataset(stage: str) -> Dataset:
    """stage: text | vision | combined."""
    records: list[dict] = []
    if stage in ("text", "combined") and TEXT_DATASET.exists():
        records += _load_jsonl(TEXT_DATASET)
    vision_rows = []
    if stage in ("vision", "combined") and VISION_DATASET.exists():
        vision_rows = _load_jsonl(VISION_DATASET)
        if 0 < VISION_FRAC < 1:
            import random
            random.Random(SEED).shuffle(vision_rows)
            vision_rows = vision_rows[: int(len(vision_rows) * VISION_FRAC)]
        records += vision_rows

    normalized = []
    dropped = 0
    for rec in records:
        norm = _normalize_record(rec)
        if norm is None:
            dropped += 1
            continue
        normalized.append(norm)

    print(f"  [data] stage={stage} records={len(normalized)} (dropped {dropped} for missing images)")
    if not normalized:
        raise SystemExit(
            f"No usable training rows for stage '{stage}'.\n"
            f"  TEXT={TEXT_DATASET} exists={TEXT_DATASET.exists()}\n"
            f"  VISION={VISION_DATASET} exists={VISION_DATASET.exists()}\n"
            f"  IMAGE_DIR={IMAGE_DIR} exists={IMAGE_DIR.exists()}\n"
            "Set LUMEN_Q_DATA_DIR / LUMEN_Q_IMAGE_DIR to point at the datasets."
        )
    return Dataset.from_list(normalized)


# ── Image materialization (paths -> PIL) for the collator ──
# Applied lazily via Dataset.with_transform: opening the image inside a .map()
# would make datasets try to re-encode the PIL object (struct<path,bytes>) back
# into the column's inferred `string` schema and raise a cast TypeError. A
# transform runs at access time and never re-encodes to Arrow, so it is the
# robust way to hand PIL images to the vision collator.
def _materialize_images(batch: dict) -> dict:
    for messages in batch["messages"]:
        for msg in messages:
            for part in msg["content"]:
                if isinstance(part, dict) and part.get("type") == "image" \
                        and isinstance(part.get("image"), str):
                    part["image"] = Image.open(part["image"]).convert("RGB")
    return batch


# ── Training ─────────────────────────────────────────────────────────────────
def run_stage(stage: str, base_model: str, finetune_vision: bool, lr: float,
              out_adapter: Path, out_merged: Path | None, smoke: int) -> None:
    print(f"\n=== Stage '{stage}'  base={base_model}  vision_layers={finetune_vision} ===")
    model, processor = FastVisionModel.from_pretrained(
        base_model,
        load_in_4bit=True,
        use_gradient_checkpointing="unsloth",
        max_seq_length=MAX_LEN,
    )
    model = FastVisionModel.get_peft_model(
        model,
        finetune_vision_layers=finetune_vision,
        finetune_language_layers=True,
        finetune_attention_modules=True,
        finetune_mlp_modules=True,
        r=LORA_R,
        lora_alpha=LORA_ALPHA,
        lora_dropout=0.0,
        bias="none",
        random_state=SEED,
    )

    dataset = build_dataset(stage)
    dataset = dataset.with_transform(_materialize_images)

    FastVisionModel.for_training(model)
    sft_args = SFTConfig(
        per_device_train_batch_size=1,
        gradient_accumulation_steps=GRAD_ACCUM,
        warmup_ratio=0.03,
        num_train_epochs=(0 if smoke else EPOCHS),
        max_steps=(smoke if smoke else -1),
        learning_rate=lr,
        logging_steps=10,
        save_steps=200,
        optim="adamw_8bit",
        weight_decay=0.01,
        lr_scheduler_type="linear",
        seed=SEED,
        output_dir=str(out_adapter) + "-checkpoints",
        report_to="none",
        remove_unused_columns=False,
        dataset_kwargs={"skip_prepare_dataset": True},
        dataset_num_proc=1,
        max_seq_length=MAX_LEN,
    )
    trainer = SFTTrainer(
        model=model,
        processing_class=processor.tokenizer,
        data_collator=UnslothVisionDataCollator(model, processor, resize=IMAGE_SIZE),
        train_dataset=dataset,
        args=sft_args,
    )
    trainer.train()

    if smoke:
        print("  [smoke] done — not saving.")
        return

    out_adapter.parent.mkdir(parents=True, exist_ok=True)
    model.save_pretrained(str(out_adapter))
    processor.save_pretrained(str(out_adapter))
    print(f"  [save] adapter -> {out_adapter}")

    if out_merged is not None:
        model.save_pretrained_merged(str(out_merged), processor, save_method="merged_16bit")
        print(f"  [save] merged 16-bit -> {out_merged}")

    # Free VRAM between stages.
    del model, trainer
    gc.collect()
    torch.cuda.empty_cache()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", choices=["text", "vision", "combined", "all"], default="all")
    ap.add_argument("--smoke", type=int, default=0, help=">0: run only N steps, no save")
    args = ap.parse_args()

    print(f"LUMEN-Q training | model={MODEL_NAME} | image={IMAGE_SIZE} | max_len={MAX_LEN} | r={LORA_R}")
    print(f"  DATA_DIR={DATA_DIR}\n  IMAGE_DIR={IMAGE_DIR}")

    if args.stage == "combined":
        run_stage("combined", MODEL_NAME, finetune_vision=True, lr=1e-4,
                  out_adapter=FINAL_ADAPTER, out_merged=FINAL_MERGED, smoke=args.smoke)
        return
    if args.stage == "text":
        run_stage("text", MODEL_NAME, finetune_vision=False, lr=2e-4,
                  out_adapter=OUT_DIR / "qwen-vl-4b-lumen-q-stage1", out_merged=STAGE1_MERGED, smoke=args.smoke)
        return
    if args.stage == "vision":
        base = str(STAGE1_MERGED) if STAGE1_MERGED.exists() else MODEL_NAME
        run_stage("vision", base, finetune_vision=True, lr=5e-5,
                  out_adapter=FINAL_ADAPTER, out_merged=FINAL_MERGED, smoke=args.smoke)
        return

    # --stage all : text -> vision
    run_stage("text", MODEL_NAME, finetune_vision=False, lr=2e-4,
              out_adapter=OUT_DIR / "qwen-vl-4b-lumen-q-stage1", out_merged=STAGE1_MERGED, smoke=args.smoke)
    if args.smoke:
        return
    run_stage("vision", str(STAGE1_MERGED), finetune_vision=True, lr=5e-5,
              out_adapter=FINAL_ADAPTER, out_merged=FINAL_MERGED, smoke=args.smoke)
    print(f"\nDone. Final merged model: {FINAL_MERGED}")
    print("Next: training/convert_to_gguf.ps1 to produce the llama.cpp GGUF for the edge.")


if __name__ == "__main__":
    main()
