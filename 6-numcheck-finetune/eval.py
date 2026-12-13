"""Score a model on the held-out test set (2022 onward, plus the unseen HOUST series),
broken down by split, by error type and by whether the claim's phrasing was seen in training.

Run twice, once for the base model and once with the LoRA adapter:
  python eval.py --tag base
  python eval.py --tag lora --adapter saves/qwen2.5-0.5b-numcheck-lora

Writes results/<tag>-real.json with every metric, the run time, model ids,
the SHA-256 of the test file, and per-example predictions in a .jsonl next to it.
"""
import argparse, hashlib, json, platform, subprocess, time
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

HERE = Path(__file__).resolve().parent
LABELS = ["SUPPORTED", "REFUTED", "NOT_ENOUGH_INFO"]


def parse(text):
    t = text.upper().replace("NOT ENOUGH INFO", "NOT_ENOUGH_INFO")
    hits = [(t.find(l), l) for l in LABELS if l in t]
    return min(hits)[1] if hits else "UNPARSED"


def prf(gold, pred, label):
    tp = sum(g == label and p == label for g, p in zip(gold, pred))
    fp = sum(g != label and p == label for g, p in zip(gold, pred))
    fn = sum(g == label and p != label for g, p in zip(gold, pred))
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    return {"precision": round(p, 4), "recall": round(r, 4),
            "f1": round(2 * p * r / (p + r), 4) if p + r else 0.0, "support": tp + fn}


def score(rows):
    gold = [r["gold"] for r in rows]; pred = [r["pred"] for r in rows]
    per = {l: prf(gold, pred, l) for l in LABELS}
    by_sub = defaultdict(lambda: [0, 0])
    for r in rows:
        by_sub[r["subtype"]][0] += r["pred"] == r["gold"]; by_sub[r["subtype"]][1] += 1
    return {"n": len(rows), "accuracy": round(sum(g == p for g, p in zip(gold, pred)) / len(rows), 4),
            "macro_f1": round(sum(per[l]["f1"] for l in LABELS) / 3, 4), "per_label": per,
            "accuracy_by_subtype": {k: {"correct": c, "n": n, "accuracy": round(c / n, 4)}
                                    for k, (c, n) in sorted(by_sub.items())},
            "unparsed": sum(p == "UNPARSED" for p in pred),
            "predicted_label_counts": dict(Counter(pred))}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="Qwen/Qwen2.5-0.5B-Instruct")
    ap.add_argument("--adapter", default=None)
    ap.add_argument("--tag", required=True)
    ap.add_argument("--test", default=str(HERE / "data" / "numcheck_test.jsonl"))
    ap.add_argument("--limit", type=int, default=0, help="score only the first N examples (smoke test)")
    a = ap.parse_args()

    tok = AutoTokenizer.from_pretrained(a.model)
    tok.padding_side = "left"
    dev = "cuda" if torch.cuda.is_available() else "mps" if torch.backends.mps.is_available() else "cpu"
    model = AutoModelForCausalLM.from_pretrained(a.model, dtype=torch.float32).to(dev)
    if a.adapter:
        from peft import PeftModel
        model = PeftModel.from_pretrained(model, a.adapter)
    model.eval()

    raw = Path(a.test).read_bytes()
    exs = [json.loads(l) for l in raw.decode().splitlines() if l.strip()]
    if a.limit:
        exs = exs[: a.limit]
    t0 = time.time(); rows = []
    for i in range(0, len(exs), 16):
        batch = exs[i:i + 16]
        prompts = [tok.apply_chat_template([{"role": "user", "content": e["instruction"] + "\n" + e["input"]}],
                                           tokenize=False, add_generation_prompt=True) for e in batch]
        enc = tok(prompts, return_tensors="pt", padding=True).to(model.device)
        with torch.no_grad():
            out = model.generate(**enc, max_new_tokens=8, do_sample=False, pad_token_id=tok.eos_token_id)
        for e, o in zip(batch, out):
            text = tok.decode(o[enc["input_ids"].shape[1]:], skip_special_tokens=True)
            rows.append({"gold": e["output"], "pred": parse(text), "raw": text.strip(),
                         "split": e["_meta"]["split"], "subtype": e["_meta"]["subtype"],
                         "phrasing": e["_meta"].get("phrasing", "seen"),
                         "month": e["_meta"]["month"]})
    res = {"tag": a.tag, "model": a.model, "adapter": a.adapter,
           "run_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "seconds": round(time.time() - t0, 1), "test_file_sha256": hashlib.sha256(raw).hexdigest(),
           "limit": a.limit or None, "device": dev, "gpu": torch.cuda.get_device_name(0) if torch.cuda.is_available() else None,
           "python": platform.python_version(), "torch": torch.__version__,
           "all": score(rows)}
    for sp in sorted({r["split"] for r in rows}):
        res[sp] = score([r for r in rows if r["split"] == sp])
    for ph in sorted({r["phrasing"] for r in rows}):
        res[f"phrasing_{ph}"] = score([r for r in rows if r["phrasing"] == ph])
    try:
        res["git_commit"] = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=HERE, text=True).strip()
    except Exception:
        res["git_commit"] = None
    out = HERE / "results"; out.mkdir(exist_ok=True)
    (out / f"{a.tag}-real.json").write_text(json.dumps(res, indent=1))
    with open(out / f"{a.tag}-predictions.jsonl", "w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    print(json.dumps({k: res[k]["accuracy"] for k in res if isinstance(res[k], dict) and "accuracy" in res[k]}, indent=1))


if __name__ == "__main__":
    main()
