# LUMEN-Q base vs fine-tuned — 20260615-094121

Held-out cases: **150** (per-class 30); by severity: {'high': 30, 'moderate': 30, 'normal': 30, 'severe': 30, 'mild': 30}

| Model | Severity acc | Traffic-light acc | Parse rate | Severe recall | Severe missed |
|---|---|---|---|---|---|
| base | 0.140 | 0.107 | 0.647 | 0.1167 | 53/60 |
| finetuned | 0.407 | 0.453 | 1.000 | 0.1167 | 53/60 |
