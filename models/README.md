# models/

Local model weights live here but are **not committed** (too large for git;
see `.gitignore`). Populate this folder locally:

- **Base (stock) edge model** — download from `unsloth/Qwen3-VL-4B-Instruct-GGUF`:
  - `qwen3-vl-4b-base-IQ4_XS.gguf`
  - `qwen3-vl-4b-mmproj.gguf`
- **Fine-tuned edge model** — produced by `training/convert_to_gguf.ps1` from the
  merged LUMEN-Q model:
  - `qwen3-vl-4b-lumen-q-IQ4_XS.gguf` (auto-preferred by `start_edge.ps1` /
    `backend/config.py` when present)

The committed training trace (scripts, `training/eval_reports/`, the final LoRA
adapter) is enough to reproduce these; see `training/TRAINING_GUIDE.md`.
