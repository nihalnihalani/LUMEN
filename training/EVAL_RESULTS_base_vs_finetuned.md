# LUMEN-Q — base vs fine-tuned evaluation

**Setup.** Fine-tuned `unsloth/Qwen3-VL-4B-Instruct` with the two-stage QLoRA recipe
(`train_qwen_vl.py --stage all`): stage 1 text (IMNCI, loss 2.67 → 0.25), stage 2
vision (jaundice/skin-tone, loss → 0.072). Both models scored with identical
training-style prompts on a **leak-free held-out split** — the 50% of
`vision_training_data.jsonl` that training never sees (same seed 3407 partition),
30 images per severity = **150 cases**. Greedy decoding. Triage mapping matches the
corpus exactly (normal/mild → GREEN, moderate → YELLOW, high/severe → RED).

## Headline

| Model | Severity acc | Triage acc | Parse rate | High+severe recall |
|---|---|---|---|---|
| Base Qwen3-VL-4B | 0.140 | 0.107 | 0.647 | 7/60 (0.117) |
| **Fine-tuned LUMEN-Q** | **0.407** | **0.453** | **1.000** | 7/60 (0.117) |

- **Severity accuracy ~2.9×, triage accuracy ~4.2×.**
- **Parse rate 65% → 100%:** the base model fails to produce a usable, parseable
  clinical answer on ~35% of cases (refuses / "NOT_TESTED" / free rambling); the
  fine-tuned model always returns the structured FINDINGS/ASSESSMENT/CLASSIFICATION/
  ACTIONS format.

## Confusion (rows = true grade, cols = predicted grade)

### Base
```
true/pred   normal  mild  moderate  high  severe  None   triage_ok
normal           1     8         6     0       5    10      0/30
mild             1    11         5     0       3    10      0/30
moderate         2     6         4     1       2    15     16/30
high             3    14         3     0       2     8      0/30
severe           2    12         1     0       5    10      0/30
```
Scattered and unreliable: it even calls *normal* babies jaundiced and misses
real high/severe.

### Fine-tuned LUMEN-Q
```
true/pred   normal  mild  moderate  high  severe  None   triage_ok
normal          27     2         1     0       0     0     29/30
mild             1    27         0     2       0     0     28/30
moderate         8    15         4     3       0     0      4/30
high             1    26         0     3       0     0      3/30
severe           0    26         0     4       0     0      4/30
```
Excellent on the common classes (normal 27/30, mild 27/30) and always parseable,
but **biased toward "mild"** — it collapses moderate/high/severe toward mild.

## Honest read
Fine-tuning delivered a large, clear win on reliability and on the common
normal/mild cases, and roughly 3–4× overall accuracy. **But it does not improve
detection of the safety-critical high/severe cases** (recall unchanged at ~12%):
the model under-grades them as "mild". This is consistent with class imbalance —
`severe` is only ~1% of the corpus (192/21,020 rows; ~98 in the training half).

### If pushing high/severe matters (optional follow-ups)
- Oversample / upweight high+severe (or class-balanced sampling) in stage 2.
- Raise `LUMEN_Q_IMAGE_SIZE` (384 → 512) so whole-body Kramer zones are visible.
- Train on the full vision set (`LUMEN_Q_VISION_FRAC=1.0`) rather than 50%.
- Add a safety rule downstream: never downgrade below the colorimetry/GBM head's
  estimate (the original LUMEN ensemble already has a jaundice colorimetry model).

## Reproduce
```powershell
cd "training"
..\.venv\Scripts\python.exe evaluate_hf_base_vs_finetuned.py --per-class 30
# reports -> eval_reports\base_vs_finetuned-<stamp>.{json,md}
```
