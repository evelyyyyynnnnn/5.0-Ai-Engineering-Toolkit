# numcheck: fine-tuning a small open model to check numbers against an official source

**Question.** A claim cites a number from official U.S. statistics. Can a small open model, fine-tuned with LoRA, tell whether the source supports it, refutes it, or does not cover it? The claim may name the statistic differently, change the units, round the number or state a month-on-month change.

**Answer (run of 13 Dec 2026).** Partly.
- After fine-tuning, accuracy on 1,021 held-out claims rose from **0.2243** to **0.7444**. Two simple text-matching rules scored **0.5495** and **0.5583**.
- The fine-tuned model caught **none of the 77** claims that stated a rise or fall of the wrong size or direction, or a move where the value was unchanged. It labelled 69 of them SUPPORTED and 8 NOT_ENOUGH_INFO. Of 38 claims of "unchanged" when the value had moved, it caught 21 (2 labelled SUPPORTED, 15 NOT_ENOUGH_INFO).
- It does better on claims worded as in training (0.8084) than on wording it never saw (0.6827), and on the five training series (0.8257) than on an unseen series (0.6667).

Sources: `results/*-real.json`.

## Results (test split: 2022 onward)

| | exact-sentence rule | number-lookup rule | base model | fine-tuned (LoRA) |
|---|---|---|---|---|
| Accuracy, all 1,021 claims | 0.5495 | 0.5583 | 0.2243 | **0.7444** |
| Macro-F1 | 0.4417 | 0.5367 | 0.1222 | **0.7441** |
| Series seen in training (499) | 0.5431 | 0.5691 | 0.2265 | 0.8257 |
| Series never seen: housing starts (522) | 0.5556 | 0.5479 | 0.2222 | 0.6667 |
| Phrasing seen in training | 0.5589 | 0.5649 | 0.2315 | 0.8084 |
| Phrasing never seen in training | 0.5404 | 0.5519 | 0.2173 | 0.6827 |

**Accuracy by claim type, fine-tuned model:**

| Claim type | n | Accuracy |
|---|---|---|
| `altered_value` | 115 | 0.6957 |
| `prior_month_value` (last month's number stated as this month's) | 102 | 0.7353 |
| `rounded` | 115 | 0.6783 |
| `rounded_wrong` | 115 | 0.7826 |
| `exact_reformatted` | 115 | 0.7739 |
| `change_correct` | 102 | 0.9216 |
| `change_wrong_magnitude` | 32 | **0.0** |
| `change_wrong_direction` | 32 | **0.0** |
| `change_claimed_move` | 13 | **0.0** |
| `change_claimed_flat` | 38 | 0.5526 |
| `series_not_in_source` | 115 | 1.0 |
| `period_not_in_source` | 114 | 1.0 |

**What the numbers mean**
- The base model answers NOT_ENOUGH_INFO to almost everything (1,020 of 1,021).
- The fine-tuned model learned to match renamed statistics, units and rounding. It did not learn to check the size or direction of a change: it labelled 69 of the 77 wrong ones SUPPORTED and the other 8 NOT_ENOUGH_INFO (`results/lora-predictions.jsonl`).
- It also over-uses NOT_ENOUGH_INFO (precision 0.5682).
- The rules catch every wrong change, because they look for the exact number in the source. They fail on correct claims that are reworded or rounded.

## Earlier version (v1, kept in `v1-templated/`)

v1 claims reused the source's own wording. The fine-tuned model reached 1.0, but so did a three-line string-matching rule (`v1-templated/results/rule-real.json`). v1 therefore measured nothing a rule cannot do, and v2 was built to fix that. The v1 files are kept unchanged as a record.

## Data
- Monthly series from FRED (Federal Reserve Bank of St. Louis):
  - UNRATE, CPIAUCSL, PAYEMS (Bureau of Labor Statistics)
  - FEDFUNDS, GS10 (Federal Reserve Board)
  - HOUST (Census Bureau)
- `make_data.py` downloads them and records the URL and SHA-256 of each file in `data/MANIFEST.json`.
- Each source gives three statistics for one month, with the prior month's values in brackets.
- Splits are by time: train 2000–2019 (2,137 claims), validation 2020–2021 (213), test 2022 onward (1,021).
- HOUST, and some aliases and sentence frames, appear only in the test split.
- Labels are correct by construction; see `tests/`.

## Model and training
- Qwen/Qwen2.5-0.5B-Instruct (Apache-2.0)
- LoRA rank 16 on all attention and MLP projections (8.8 M trainable parameters)
- 3 epochs, learning rate 2e-4, effective batch 8, seed 42
- Trained on an Apple M4 (MPS) in 3,622 s. Logs: `results/train-log.json` and the full console output in `results/run.log`.
- The trained adapters are attached to the GitHub release [`numcheck-v0.1.0`](https://github.com/evelyyyyynnnnn/5.0-Ai-Engineering-Toolkit/releases/tag/numcheck-v0.1.0), not committed:
  - `numcheck-v2-lora-adapter.zip` (this run). SHA-256 of `adapter_model.safetensors`: `3cf6628643e9d01ca7278f2a0491a9ede4d2a5372889d584d95230f2132a6937`.
  - `numcheck-v1-lora-adapter.zip` (the v1 run). SHA-256 of `adapter_model.safetensors`: `c336c522016db40de29556cf35081be4515d9a5ec819d8bd5b8139099591478f`.
  - To score without retraining, unzip into `saves/` and run `python eval.py --tag lora --adapter saves/qwen2.5-0.5b-numcheck-lora`.

## Reproduce
```bash
pip install -r requirements-run.txt
PY=python bash run_mac.sh            # data, rules, base score, training, fine-tuned score
python -m pytest tests -q            # light tests, standard library only
```

## Limits
- The claims are generated from templates and paraphrase lists, not real analyst text.
- It is one small model and one training seed; numbers vary between runs.
- The test set covers six series and 59 months.
- A careful hand-written parser could beat both rules.

Report these numbers as they are, including the change-claim failure.
