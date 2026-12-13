"""LoRA fine-tune of a small open model on the numcheck training split.

Runs on Apple-silicon GPUs (MPS), CUDA or CPU, with plain transformers + peft.
Loss is computed only on the answer tokens (the label word), not the prompt.

  python train.py                      # defaults below
  python train.py --epochs 3 --lr 2e-4

Writes the adapter to saves/<run-name>/ and a training log to results/train-log.json.
"""
import argparse, hashlib, json, math, platform, random, time
from datetime import datetime, timezone
from pathlib import Path

import torch
from peft import LoraConfig, get_peft_model
from transformers import AutoModelForCausalLM, AutoTokenizer, get_cosine_schedule_with_warmup

HERE = Path(__file__).resolve().parent


def device():
    if torch.cuda.is_available():
        return "cuda"
    if torch.backends.mps.is_available():
        return "mps"
    return "cpu"


def encode(tok, ex, max_len):
    prompt = tok.apply_chat_template([{"role": "user", "content": ex["instruction"] + "\n" + ex["input"]}],
                                     tokenize=False, add_generation_prompt=True)
    p_ids = tok(prompt, add_special_tokens=False)["input_ids"]
    a_ids = tok(ex["output"] + tok.eos_token, add_special_tokens=False)["input_ids"]
    ids = (p_ids + a_ids)[:max_len]
    labels = ([-100] * len(p_ids) + a_ids)[:max_len]
    return ids, labels


def batches(items, bs, pad_id, shuffle, rng):
    idx = list(range(len(items)))
    if shuffle:
        rng.shuffle(idx)
    for i in range(0, len(idx), bs):
        chunk = [items[j] for j in idx[i:i + bs]]
        L = max(len(c[0]) for c in chunk)
        ids = torch.full((len(chunk), L), pad_id); lab = torch.full((len(chunk), L), -100)
        att = torch.zeros((len(chunk), L), dtype=torch.long)
        for k, (a, b) in enumerate(chunk):
            ids[k, :len(a)] = torch.tensor(a); lab[k, :len(b)] = torch.tensor(b); att[k, :len(a)] = 1
        yield ids, att, lab


def evaluate(model, data, bs, pad_id, dev):
    model.eval(); tot = n = 0
    with torch.no_grad():
        for ids, att, lab in batches(data, bs, pad_id, False, None):
            out = model(input_ids=ids.to(dev), attention_mask=att.to(dev), labels=lab.to(dev))
            k = int((lab[:, 1:] != -100).sum()); tot += out.loss.item() * k; n += k
    model.train()
    return tot / n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="Qwen/Qwen2.5-0.5B-Instruct")
    ap.add_argument("--epochs", type=int, default=3)
    ap.add_argument("--lr", type=float, default=2e-4)
    ap.add_argument("--batch", type=int, default=2)
    ap.add_argument("--grad-accum", type=int, default=4, help="effective batch = batch x grad-accum")
    ap.add_argument("--rank", type=int, default=16)
    ap.add_argument("--max-len", type=int, default=512)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", default="saves/qwen2.5-0.5b-numcheck-lora")
    a = ap.parse_args()

    random.seed(a.seed); torch.manual_seed(a.seed); rng = random.Random(a.seed)
    dev = device()
    tok = AutoTokenizer.from_pretrained(a.model)
    model = AutoModelForCausalLM.from_pretrained(a.model, dtype=torch.float32).to(dev)
    model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
    model.enable_input_require_grads()
    model = get_peft_model(model, LoraConfig(r=a.rank, lora_alpha=2 * a.rank, lora_dropout=0.05, task_type="CAUSAL_LM",
                                             target_modules=["q_proj", "k_proj", "v_proj", "o_proj",
                                                             "gate_proj", "up_proj", "down_proj"]))
    trainable = sum(p.numel() for p in model.parameters() if p.requires_grad)
    total = sum(p.numel() for p in model.parameters())

    tr_path, va_path = HERE / "data" / "numcheck_train.json", HERE / "data" / "numcheck_val.json"
    train = [encode(tok, e, a.max_len) for e in json.loads(tr_path.read_text())]
    val = [encode(tok, e, a.max_len) for e in json.loads(va_path.read_text())]
    steps = a.epochs * math.ceil(len(train) / (a.batch * a.grad_accum))
    opt = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=a.lr, weight_decay=0.0)
    sch = get_cosine_schedule_with_warmup(opt, int(0.1 * steps), steps)

    log = {"model": a.model, "device": dev, "args": vars(a), "trainable_params": trainable, "total_params": total,
           "train_examples": len(train), "val_examples": len(val),
           "train_file_sha256": hashlib.sha256(tr_path.read_bytes()).hexdigest(),
           "val_file_sha256": hashlib.sha256(va_path.read_bytes()).hexdigest(),
           "started_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "python": platform.python_version(), "torch": torch.__version__,
           "val_loss_before": round(evaluate(model, val, a.batch, tok.pad_token_id, dev), 4), "epochs": []}
    print(json.dumps({k: log[k] for k in ("device", "trainable_params", "train_examples", "val_loss_before")}), flush=True)
    t0 = time.time(); step = 0; model.train()
    for ep in range(1, a.epochs + 1):
        run = 0.0; nb = 0; micro = 0
        for ids, att, lab in batches(train, a.batch, tok.pad_token_id, True, rng):
            out = model(input_ids=ids.to(dev), attention_mask=att.to(dev), labels=lab.to(dev))
            (out.loss / a.grad_accum).backward()
            run += out.loss.item(); nb += 1; micro += 1
            if micro % a.grad_accum == 0:
                torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
                opt.step(); sch.step(); opt.zero_grad(); step += 1
                if step % 10 == 0:
                    print(f"epoch {ep} step {step}/{steps} loss {run / nb:.4f} {time.time() - t0:.0f}s", flush=True)
        if micro % a.grad_accum:
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step(); sch.step(); opt.zero_grad(); step += 1
        vl = evaluate(model, val, a.batch, tok.pad_token_id, dev)
        log["epochs"].append({"epoch": ep, "train_loss": round(run / nb, 4), "val_loss": round(vl, 4),
                              "elapsed_s": round(time.time() - t0, 1)})
        print(json.dumps(log["epochs"][-1]), flush=True)
    out_dir = HERE / a.out; out_dir.mkdir(parents=True, exist_ok=True)
    model.save_pretrained(out_dir); tok.save_pretrained(out_dir)
    log["finished_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    log["train_seconds"] = round(time.time() - t0, 1); log["adapter_dir"] = a.out
    (HERE / "results").mkdir(exist_ok=True)
    (HERE / "results" / "train-log.json").write_text(json.dumps(log, indent=1))


if __name__ == "__main__":
    main()
