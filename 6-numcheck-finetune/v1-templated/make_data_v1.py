"""Build a number-checking dataset from public FRED series.

Task: given a short SOURCE paragraph (official U.S. statistics for one month)
and a CLAIM, answer SUPPORTED, REFUTED or NOT_ENOUGH_INFO.

Every number comes from FRED (Federal Reserve Bank of St. Louis), which
republishes U.S. government series (BLS, Federal Reserve Board, Census).
The script downloads the CSVs itself, so anyone can rebuild the exact files.

Splits are by time, so no month appears in more than one split:
  train: 2000-01 .. 2019-12   (five series)
  val:   2020-01 .. 2021-12   (five series)
  test:  2022-01 .. latest    (five series + HOUST, a series never seen in training)

Usage:  python make_data.py            (writes ./data/*)
"""
import csv, hashlib, io, json, random, urllib.request
from datetime import date, datetime, timezone
from pathlib import Path

SEED = 42
OUT = Path(__file__).resolve().parent / "data"

# series id -> (sentence template for the source, decimals, unit word used in claims)
SERIES = {
    "UNRATE":   ("the U.S. unemployment rate was {v} percent", 1),
    "CPIAUCSL": ("the Consumer Price Index for All Urban Consumers (seasonally adjusted, 1982-84=100) stood at {v}", 3),
    "FEDFUNDS": ("the effective federal funds rate averaged {v} percent", 2),
    "PAYEMS":   ("total nonfarm payroll employment was {v} thousand", 0),
    "GS10":     ("the 10-year Treasury constant-maturity yield averaged {v} percent", 2),
}
UNSEEN = {"HOUST": ("housing starts ran at a seasonally adjusted annual rate of {v} thousand units", 0)}
ALL = {**SERIES, **UNSEEN}

INSTRUCTION = ("You check numbers in financial text. Read the SOURCE and the CLAIM. "
               "Answer with exactly one word: SUPPORTED if the source states the claim's number for that "
               "period, REFUTED if the source gives a different number or the number belongs to a different "
               "period, NOT_ENOUGH_INFO if the source does not cover the claim.")


def fetch(sid):
    url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}"
    raw = urllib.request.urlopen(url, timeout=60).read()
    rows = list(csv.reader(io.StringIO(raw.decode())))
    out = {}
    for r in rows[1:]:
        if len(r) < 2 or r[1] in (".", ""):
            continue
        d = date.fromisoformat(r[0])
        out[(d.year, d.month)] = float(r[1])
    return out, hashlib.sha256(raw).hexdigest(), url


def fmt(v, dec):
    return f"{v:,.{dec}f}"


def month_name(ym):
    return date(ym[0], ym[1], 1).strftime("%B %Y")


def perturb_small(v, dec, rng):
    step = 10 ** (-dec) if dec else 1.0
    k = rng.choice([1, 2, 3, 5]) * rng.choice([-1, 1])
    if dec == 0:
        k *= rng.choice([1, 10, 100])          # payrolls/housing: move by units, tens or hundreds
    return v + k * step


def perturb_big(v, dec, rng):
    s = fmt(v, dec)
    digits = [i for i, c in enumerate(s) if c.isdigit()]
    if rng.random() < 0.5 and len(digits) >= 2:
        for _ in range(10):                    # swap two adjacent digits
            i = rng.randrange(len(digits) - 1)
            a, b = digits[i], digits[i + 1]
            if b == a + 1 and s[a] != s[b]:
                t = s[:a] + s[b] + s[a] + s[b + 1:]
                return float(t.replace(",", "")), "digit_swap"
    return v * rng.choice([10, 0.1]), "scale_x10"


def build(data, months, series_ids, rng, split, force=None):
    ex = []
    for ym in months:
        avail = [s for s in series_ids if ym in data[s]]
        if len(avail) < 3:
            continue
        if force:
            if force not in avail:
                continue
            in_src = [force] + rng.sample([x for x in avail if x != force], 2)
            rng.shuffle(in_src)
        else:
            in_src = rng.sample(avail, 3)
        mk = lambda ss: f"Official U.S. statistics for {month_name(ym)}: " + "; ".join(
            ALL[x][0].format(v=fmt(data[x][ym], ALL[x][1])) for x in ss) + "."
        src = mk(in_src)
        def claim(s, v, when):
            return f"In {month_name(when)}, " + ALL[s][0].format(v=fmt(v, ALL[s][1])) + "."
        s = force or rng.choice(in_src); dec = ALL[s][1]; v = data[s][ym]
        items = [
            ("SUPPORTED", "exact", claim(s, v, ym)),
        ]
        if not force:
            s2 = rng.choice([x for x in in_src if x != s])
            items.append(("SUPPORTED", "exact_other_series", claim(s2, data[s2][ym], ym)))
        bad = perturb_small(v, dec, rng)
        if fmt(bad, dec) != fmt(v, dec):
            items.append(("REFUTED", "altered_small", claim(s, bad, ym)))
        bad2, kind = perturb_big(v, dec, rng)
        if fmt(bad2, dec) != fmt(v, dec):
            items.append(("REFUTED", "altered_" + kind, claim(s, bad2, ym)))
        others = [m for m in data[s] if m != ym and fmt(data[s][m], dec) != fmt(v, dec)
                  and abs((m[0] - ym[0]) * 12 + m[1] - ym[1]) <= 24]
        if others:
            m = rng.choice(others)
            # value from another month, but the claim states THIS month
            items.append(("REFUTED", "wrong_period_value", claim(s, data[s][m], ym)))
        srcs = {}
        if force:
            # the unseen series is absent from a second source, and the claim is about it
            alt = rng.sample([x for x in avail if x != force], 3)
            srcs["NOT_ENOUGH_INFO"] = mk(alt)
            items.append(("NOT_ENOUGH_INFO", "series_not_in_source", claim(force, v, ym)))
        else:
            missing = [x for x in series_ids if x not in in_src and ym in data[x]]
            if missing:
                x = rng.choice(missing)
                items.append(("NOT_ENOUGH_INFO", "series_not_in_source", claim(x, data[x][ym], ym)))
        for label, sub, c in items:
            text = srcs.get(label, src)
            ex.append({"instruction": INSTRUCTION, "input": f"SOURCE:\n{text}\n\nCLAIM:\n{c}",
                       "output": label, "_meta": {"split": split, "month": f"{ym[0]}-{ym[1]:02d}",
                                                  "subtype": sub, "series_in_source": in_src}})
    return ex


def main():
    rng = random.Random(SEED)
    OUT.mkdir(exist_ok=True)
    data, prov = {}, {}
    for sid in ALL:
        data[sid], sha, url = fetch(sid)
        prov[sid] = {"url": url, "sha256": sha, "first": "%d-%02d" % min(data[sid]),
                     "last": "%d-%02d" % max(data[sid])}
    seen = list(SERIES)
    allm = sorted(set().union(*[set(d) for d in data.values()]))
    tr = [m for m in allm if (2000, 1) <= m <= (2019, 12)]
    va = [m for m in allm if (2020, 1) <= m <= (2021, 12)]
    te = [m for m in allm if m >= (2022, 1)]
    train = build(data, tr, seen, rng, "train")
    val = build(data, va, seen, rng, "val")
    test_seen = build(data, te, seen, rng, "test_seen_series")
    # unseen series: sources always include HOUST, claims are about HOUST
    test_unseen = build(data, te, seen + ["HOUST"], rng, "test_unseen_series", force="HOUST")
    strip = lambda xs: [{k: e[k] for k in ("instruction", "input", "output")} for e in xs]
    (OUT / "numcheck_train.json").write_text(json.dumps(strip(train), indent=1))
    (OUT / "numcheck_val.json").write_text(json.dumps(strip(val), indent=1))
    with open(OUT / "numcheck_test.jsonl", "w") as f:
        for e in test_seen + test_unseen:
            f.write(json.dumps(e) + "\n")
    (OUT / "dataset_info.json").write_text(json.dumps({
        "numcheck_train": {"file_name": "numcheck_train.json"},
        "numcheck_val": {"file_name": "numcheck_val.json"}}, indent=1))
    manifest = {"built_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), "seed": SEED,
                "sources": prov, "counts": {"train": len(train), "val": len(val),
                "test_seen_series": len(test_seen), "test_unseen_series": len(test_unseen)},
                "files_sha256": {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                                 for p in sorted(OUT.glob("numcheck_*"))}}
    (OUT / "MANIFEST.json").write_text(json.dumps(manifest, indent=1))
    print(json.dumps(manifest["counts"]))


if __name__ == "__main__":
    main()
