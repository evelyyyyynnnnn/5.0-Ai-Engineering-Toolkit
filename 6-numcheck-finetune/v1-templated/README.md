# v1 (templated claims) — kept as a record

In v1, each claim reused the source sentence word for word, with only the number changed. Results from the run of 13 Dec 2026:
- The fine-tuned model scored 1.0, up from 0.21 for the base model (`results/lora-real.json`, `results/base-real.json`).
- A three-line string-matching rule also scored 1.0 (`results/rule-real.json`).

So v1 showed only that the pipeline works, not that a model is needed. The parent folder holds v2, which uses paraphrased claims.

To rerun v1, use `make_data_v1.py` and `rule_baseline_v1.py` with the parent folder's `eval.py` and `train.py`. Point them at this folder's `data/`.
