"""Two non-model baselines, scored exactly like the models.

1. exact_sentence  - the v1 rule: SUPPORTED only if the claim's wording appears in the source.
                     It solved v1 (templated claims) perfectly; v2 is built so that it cannot.
2. number_lookup   - a fairer simple rule: NOT_ENOUGH_INFO if the claim's month is not one of the
                     source's two months; otherwise SUPPORTED if every number in the claim appears
                     among the source's numbers, else REFUTED.

A careful hand-written parser (aliases, unit conversion, rounding, differences) could score
higher than either; these baselines show what naive matching gets, nothing more.

  python rule_baseline.py   -> results/rule-exact_sentence-real.json, results/rule-number_lookup-real.json
"""
import hashlib, json, re, sys, types
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
MONTHS = r"(January|February|March|April|May|June|July|August|September|October|November|December) \d{4}"
NUM = r"\d[\d,]*(?:\.\d+)?"


def split(inp):
    src, claim = inp.split("CLAIM:")
    return src.replace("SOURCE:", "").strip(), claim.strip()


def exact_sentence(inp):
    src, claim = split(inp)
    m = re.search(MONTHS, claim)
    if not m or m.group(0) not in src:
        return "NOT_ENOUGH_INFO"
    body = re.sub(r"^In " + MONTHS + ", ", "", claim).rstrip(".")
    return "SUPPORTED" if body in src else "REFUTED"


def number_lookup(inp):
    src, claim = split(inp)
    m = re.search(MONTHS, claim)
    if not m or m.group(0) not in src:
        return "NOT_ENOUGH_INFO"
    strip_dates = lambda t: re.sub(MONTHS, " ", t).replace("1982-84=100", " ")
    src_nums = {n.replace(",", "") for n in re.findall(NUM, strip_dates(src))}
    claim_nums = [n.replace(",", "") for n in re.findall(NUM, strip_dates(claim))]
    if not claim_nums:
        return "REFUTED"
    return "SUPPORTED" if all(n in src_nums for n in claim_nums) else "REFUTED"


def main():
    for name in ("torch", "transformers"):            # eval.py's scorer is pure Python
        if name not in sys.modules:
            m = types.ModuleType(name); m.AutoModelForCausalLM = m.AutoTokenizer = object; sys.modules[name] = m
    from eval import score
    path = HERE / "data" / "numcheck_test.jsonl"; raw = path.read_bytes()
    exs = [json.loads(l) for l in raw.decode().splitlines() if l.strip()]
    out = HERE / "results"; out.mkdir(exist_ok=True); summary = {}
    for fn in (exact_sentence, number_lookup):
        rows = [{"gold": e["output"], "pred": fn(e["input"]), "split": e["_meta"]["split"],
                 "subtype": e["_meta"]["subtype"], "phrasing": e["_meta"]["phrasing"]} for e in exs]
        res = {"tag": f"rule-{fn.__name__}", "model": f"rule: {fn.__name__} (no model)",
               "run_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
               "test_file_sha256": hashlib.sha256(raw).hexdigest(), "all": score(rows)}
        for sp in sorted({r["split"] for r in rows}):
            res[sp] = score([r for r in rows if r["split"] == sp])
        for ph in ("seen", "unseen"):
            res[f"phrasing_{ph}"] = score([r for r in rows if r["phrasing"] == ph])
        (out / f"rule-{fn.__name__}-real.json").write_text(json.dumps(res, indent=1))
        summary[fn.__name__] = {k: res[k]["accuracy"] for k in res if isinstance(res[k], dict)}
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
