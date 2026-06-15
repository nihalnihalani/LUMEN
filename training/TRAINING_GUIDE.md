# LUMEN-Q LoRA — training & GGUF export

Fine-tunes **Qwen3-VL-4B-Instruct** on the neonatal corpus so the on-device
edge fallback keeps up with the Qwen Cloud flagship. Built and tested for a
single **RTX 4070** (8–12 GB) using 4-bit QLoRA.

## 0. Prereqs
```powershell
pip install unsloth trl datasets pillow
# (a CUDA-enabled torch matching your driver; Unsloth pulls the rest)
```
Datasets are **reused from the original project** — nothing is copied. By
default the scripts read `..\..\Program\training\*.jsonl` and the images in
`..\..\Program\training\processed_vision_data\`. Override with
`LUMEN_Q_DATA_DIR` / `LUMEN_Q_IMAGE_DIR` if you moved them. (Stored image paths
are stale absolute paths; the loaders remap by basename automatically.)

## 1. Sanity smoke test (no save)
```powershell
cd training
python train_qwen_vl.py --stage text --smoke 5
```
If 5 steps run without OOM, you're good. If a vision step OOMs later, drop
`LUMEN_Q_IMAGE_SIZE` to 256 and/or `LUMEN_Q_MAX_LEN` to 768.

## 2. Two-stage training
```powershell
python train_qwen_vl.py --stage all
#   stage 1 (text)   : language layers, IMNCI pairs   -> qwen-vl-4b-lumen-q-stage1-merged
#   stage 2 (vision) : unfreeze vision, lower LR       -> qwen-vl-4b-lumen-q-merged (+ -final adapter)
```
Fast single-run alternative: `python train_qwen_vl.py --stage combined`.

Useful knobs: `LUMEN_Q_IMAGE_SIZE` (384→256 to save VRAM), `LUMEN_Q_MAX_LEN`,
`LUMEN_Q_LORA_R` (16), `LUMEN_Q_VISION_FRAC` (0.5), `LUMEN_Q_GRAD_ACCUM` (4).

## 3. Export to GGUF for the edge runtime
```powershell
$env:LLAMACPP_DIR = "D:\tools\llama.cpp"   # Qwen3-VL-capable build (Oct 2025+)
.\convert_to_gguf.ps1 -Quant Q4_K_M
# -> ..\models\qwen3-vl-4b-lumen-q-Q4_K_M.gguf  +  ..\models\qwen3-vl-4b-mmproj.gguf
```
We export from the **merged** model (not a vision LoRA) because llama.cpp's GGUF
LoRA path doesn't cover the vision tower. `start_edge.ps1` then auto-loads it.

## 4. Three-way evaluation (the writeup table)
Run the backend three ways and evaluate each (see header of
`evaluate_inference.py`):

| Run | Backend config | Command |
|----|----|----|
| Cloud flagship | `DASHSCOPE_API_KEY` set, cloud healthy | `python evaluate_inference.py --run-name cloud` |
| Local base 4B | stock Qwen3-VL-4B GGUF, `FORCE_LOCAL=1` | `python evaluate_inference.py --run-name local-base` |
| Local LUMEN-Q | fine-tuned GGUF, `FORCE_LOCAL=1` | `python evaluate_inference.py --run-name local-lumenq` |

```powershell
python evaluate_inference.py --compare eval_reports\local-base.json eval_reports\local-lumenq.json
```
Reports (JSON + Markdown) land in `eval_reports/`. The narrative to demonstrate:
the stock 4B under-performs on neonatal imagery; LUMEN-Q closes the gap toward
the cloud model, so the **offline path stays clinically safe**.

> Leakage rule: jaundice image cases are drawn from the training corpus — only
> trust them on a held-out split (use images excluded from training), exactly as
> in the original LUMEN eval protocol.
