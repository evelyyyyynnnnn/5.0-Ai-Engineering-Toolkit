# 5.0 — AI Engineering Toolkit

[![tests](https://github.com/evelyyyyynnnnn/5.0-Ai-Engineering-Toolkit/actions/workflows/tests.yml/badge.svg)](https://github.com/evelyyyyynnnnn/5.0-Ai-Engineering-Toolkit/actions/workflows/tests.yml)
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24094775.svg)](https://doi.org/10.5281/zenodo.24094775)

Shared, installable engineering infrastructure behind the portfolio: evaluating
whether language models fabricate answers, tracing extracted values to their source
span, and the research and risk tooling the other repositories use.

Part of a five-repository portfolio on verifiable AI for high-stakes decisions,
alongside secure agent infrastructure (`1.0`), healthcare safety (`2.0`), financial
stability (`3.0`) and decision auditing (`4.0`).

| | |
|---|---|
| Projects with a recorded run on real data | **5 of 6** (the fetch harness is tooling, by design) |
| Tests across the six suites | **179** |
| Most recent reportable run | 2026-12-13 |

## Projects

| Folder | Project | Data in the recorded run | Run | Tests |
|---|---|---|---|---|
| [`1-data-provenance-library/`](1-data-provenance-library/) | Data Provenance / Lineage Library (`spanlineage`) | SEC EDGAR XBRL company-concept API | 2026-09-06 | 33 |
| [`2-llm-eval-calibration-harness/`](2-llm-eval-calibration-harness/) | LLM Evaluation & Calibration Harness for Finance | SEC EDGAR XBRL company-concept API | 2026-09-12 | 49 |
| [`3-quant-productivity-toolkit/`](3-quant-productivity-toolkit/) | Quant Researcher Productivity Toolkit (`qkit-research`) | Fama-French daily research factors | 2026-09-07 | 42 |
| [`4-risk-portfolio-saas/`](4-risk-portfolio-saas/) | Risk-Portfolio Prototype | Fama-French 10 industry daily returns | 2026-09-07 | 38 |
| [`5-data-fetch-harness/`](5-data-fetch-harness/) | Data Fetch Harness | Tooling; no measured result of its own | — | 10 |
| [`6-numcheck-finetune/`](6-numcheck-finetune/) | Number checking with a LoRA fine-tuned open model | FRED monthly series (BLS, Federal Reserve Board, Census) | 2026-12-13 | 7 |

## Headline result

### LLM Evaluation & Calibration Harness — [`2-llm-eval-calibration-harness/`](2-llm-eval-calibration-harness/)

Two open language models, `qwen2.5-coder:7b` and `gemma4`, run locally at
temperature 0, answered **22 questions** whose answers are values filed with the SEC
(10 answerable, 8 unanswerable, 4 traps). Neither produced a fabricated answer
(fabrication rate **0.0**; accuracy **1.0** each), against **0.9091** for the best
deterministic stub scored alongside them.

Limits: a small question set from two companies, scored by a lexical grader.
Sources: `results/llm-qwen2-5-coder-7b-real.json` and
`results/llm-gemma4-latest-real.json` (generated 2026-09-12). The project's
`results/latest-real.json` is a stub-only run (`any_language_model_run: false`) and
measures the harness, not a model.

### Number checking with a fine-tuned open model — [`6-numcheck-finetune/`](6-numcheck-finetune/)

A LoRA fine-tune of `Qwen2.5-0.5B-Instruct` labels 1,021 held-out claims about official
monthly statistics (2022 onward) as supported, refuted or not covered by the source.
The claims use names, units and rounding that differ from the source.
Accuracy: **0.7444**, against **0.2243** for the same model before fine-tuning and
**0.5495** / **0.5583** for two text-matching rules. Limit: it caught none of the 77 claims that
stated a rise or fall of the wrong size or direction, or a move where there was none. Sources: `results/*-real.json` (run 2026-12-13).
An earlier templated version, which a string rule also solved, is kept in `v1-templated/`.

For the other projects, the figures are in each project's own README and results
file, with the run date. No figure is quoted on this page unless it is.

## Packages

Both packages are on PyPI: `spanlineage` (tag `spanlineage-v0.1.0`)
and `qkit-research` (tag `qkit-v0.1.0`). No download count or user is claimed.

## Ground rules

1. **No number without a run log.** Any figure quoted anywhere in this
   repository traces to that project's results file, with the run date inside it.
2. **No simulated data under a real claim.**
3. **Adoption must be documentable** — named institutions, dated
   correspondence, registry statistics. None is claimed here.
4. **Third-party and forked code stays labelled** and is never counted.

## Licence

[Apache License 2.0](LICENSE). Third-party data and vendored code kept under
`*/data/` and `historical-archive/` carry their own terms and are labelled where
they appear.
