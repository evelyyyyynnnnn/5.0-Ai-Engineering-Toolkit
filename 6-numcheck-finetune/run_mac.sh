#!/usr/bin/env bash
# Full run on one machine (Apple-silicon Mac, CUDA GPU or CPU).
#   bash run_mac.sh            (uses $PY, default: python)
set -euo pipefail
cd "$(dirname "$0")"
PY="${PY:-python}"
echo "== 1. build the dataset from public FRED series"; [ -f data/MANIFEST.json ] && [ "${REBUILD:-0}" != 1 ] && echo "(data/ exists; set REBUILD=1 to rebuild)" || $PY make_data.py
echo "== 1b. non-model baselines";                     $PY rule_baseline.py
echo "== 2. score the base model (before)";            $PY eval.py --tag base
echo "== 3. LoRA fine-tune";                            $PY train.py
echo "== 4. score the fine-tuned model (after)";        $PY eval.py --tag lora --adapter saves/qwen2.5-0.5b-numcheck-lora
echo "== done: compare results/base-real.json with results/lora-real.json"
