"""Deterministic string-matching baseline, scored the same way as the models.

The claims in this dataset reuse the source's own wording, so a few lines of
string matching can label them. This baseline is reported next to the models so
that nobody reads the fine-tuned score as more than it is: on templated text,
fine-tuning teaches a small model what a string rule already does.

  python rule_baseline.py        -> results/rule-real.json
"""
import hashlib, json
from datetime import datetime, timezone
from pathlib import Path

from make_data_v1 import ALL

HERE = Path(__file__).resolve().parent


def predict(inp):
    src, claim = inp.split("CLAIM:")
    src = src.replace("SOURCE:", "").strip(); claim = claim.strip()
    when, body = claim.rstrip(".").split(", ", 1)          # "In January 2022", "the U.S. ... was 4.0 percent"
    month = when.replace("In ", "")
    if month not in src:
        return "NOT_ENOUGH_INFO"
    if body in src:
        return "SUPPORTED"
    for tmpl, _ in ALL.values():
        stem = tmpl.split("{v}")[0]
        if body.startswith(stem):
            return "REFUTED" if stem in src else "NOT_ENOUGH_INFO"
    return "NOT_ENOUGH_INFO"


def main():
    import types, sys
    for name in ("torch", "transformers"):                  # eval.py's scorer is pure Python
        if name not in sys.modules:
            m = types.ModuleType(name); m.AutoModelForCausalLM = m.AutoTokenizer = object; sys.modules[name] = m
    from eval import score
    path = HERE / "data" / "numcheck_test.jsonl"; raw = path.read_bytes()
    rows = []
    for line in raw.decode().splitlines():
        e = json.loads(line)
        rows.append({"gold": e["output"], "pred": predict(e["input"]), "split": e["_meta"]["split"],
                     "subtype": e["_meta"]["subtype"], "month": e["_meta"]["month"]})
    res = {"tag": "rule", "model": "string-matching rule (no model)",
           "run_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "test_file_sha256": hashlib.sha256(raw).hexdigest(), "all": score(rows)}
    for sp in sorted({r["split"] for r in rows}):
        res[sp] = score([r for r in rows if r["split"] == sp])
    (HERE / "results").mkdir(exist_ok=True)
    (HERE / "results" / "rule-real.json").write_text(json.dumps(res, indent=1))
    print(json.dumps({k: res[k]["accuracy"] for k in res if isinstance(res[k], dict)}))


if __name__ == "__main__":
    main()
