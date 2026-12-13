"""numcheck v2: build a number-checking dataset whose claims do NOT reuse the source wording.

Task: given a SOURCE (official U.S. statistics for one month, with the prior month in
brackets) and a CLAIM, answer SUPPORTED, REFUTED or NOT_ENOUGH_INFO.

Compared with v1 (templated claims, solvable by string matching), v2 claims
  * name the series differently ("the jobless rate" for the civilian unemployment rate),
  * write numbers differently ("4%", "150.006 million" for 150,006 thousand),
  * round ("about 4 percent"),
  * state month-on-month changes ("rose by 0.2 percentage points from December 2021"),
  * and may state the prior month's value as the current month's (a wrong-period error).
Some phrasings and one series (HOUST) appear only in the test split.

Numbers come from FRED (Federal Reserve Bank of St. Louis), which republishes U.S.
government series (BLS, Federal Reserve Board, Census). Splits are by time:
  train 2000-2019, val 2020-2021, test 2022 onward.

Usage:  python make_data.py     (writes ./data/*)
"""
import csv, hashlib, io, json, random, urllib.request
from datetime import date, datetime, timezone
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

SEED = 42
OUT = Path(__file__).resolve().parent / "data"

# id: (kind, decimals, official name used in the SOURCE, claim aliases seen in training, test-only aliases)
SERIES = {
    "UNRATE":   ("pct", 1, "the civilian unemployment rate",
                 ["the unemployment rate", "the U.S. unemployment rate"], ["the jobless rate"]),
    "CPIAUCSL": ("index", 3, "the Consumer Price Index for All Urban Consumers (CPI-U, seasonally adjusted, 1982-84=100)",
                 ["the CPI-U", "the consumer price index for urban consumers"], ["the headline price index"]),
    "FEDFUNDS": ("pct", 2, "the effective federal funds rate",
                 ["the fed funds rate", "the effective fed funds rate"], ["the overnight policy rate"]),
    "PAYEMS":   ("jobs", 0, "total nonfarm payroll employment",
                 ["nonfarm payrolls", "total payroll employment"], ["the number of U.S. payroll jobs"]),
    "GS10":     ("pct", 2, "the 10-year Treasury constant-maturity yield",
                 ["the 10-year Treasury yield", "the yield on the 10-year note"], ["the benchmark 10-year yield"]),
}
UNSEEN = {"HOUST": ("units", 0, "housing starts (seasonally adjusted annual rate)",
                    ["housing starts", "new home construction starts"], ["residential construction starts"])}
ALL = {**SERIES, **UNSEEN}

FRAMES_SEEN = ["In {M}, {S} was {V}.", "{SC} was {V} in {M}."]
FRAMES_TEST = ["For {M}, official data put {S} at {V}."]
CHANGE_SEEN = ["In {M}, {S} {VERB} by {AMT} from {P}."]
CHANGE_TEST = ["{SC} {VERB} by {AMT} in {M} compared with {P}."]
FLAT_SEEN = ["In {M}, {S} was unchanged from {P}."]
FLAT_TEST = ["{SC} held steady in {M} compared with {P}."]

INSTRUCTION = (
    "You check numbers in financial text against an official source. The SOURCE gives each statistic "
    "for one month, with the prior month's value in brackets. Read the CLAIM, which may name the "
    "statistic or write the number differently. Rules: a value written with 'about' is correct if the "
    "source value rounds to it at the precision shown; a change is the difference between the two "
    "months' values as printed in the source; percent-based changes are in percentage points. Answer "
    "with exactly one word: SUPPORTED if the source confirms the claim, REFUTED if the source shows the "
    "claim is wrong, NOT_ENOUGH_INFO if the source does not cover the statistic or the period.")


def fetch(sid):
    url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}"
    raw = urllib.request.urlopen(url, timeout=60).read()
    out = {}
    for r in list(csv.reader(io.StringIO(raw.decode())))[1:]:
        if len(r) >= 2 and r[1] not in (".", ""):
            d = date.fromisoformat(r[0]); out[(d.year, d.month)] = Decimal(r[1])
    return out, hashlib.sha256(raw).hexdigest(), url


def q(x, places):
    return Decimal(x).quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)


def mname(ym):
    return date(ym[0], ym[1], 1).strftime("%B %Y")


def prev_ym(ym):
    return (ym[0], ym[1] - 1) if ym[1] > 1 else (ym[0] - 1, 12)


def src_val(kind, dec, x):
    x = q(x, dec)
    return {"pct": f"{x} percent", "index": f"{x}", "jobs": f"{x:,} thousand",
            "units": f"{x:,} thousand units"}[kind]


def exact_formats(kind, dec, x):
    x = q(x, dec)
    if kind == "pct":
        return [f"{x} percent", f"{x}%"]
    if kind == "index":
        return [f"{x}", f"an index level of {x}"]
    if kind == "jobs":
        return [f"{x:,} thousand", f"{q(x / 1000, 3)} million"]
    return [f"{x:,} thousand units", f"{q(x / 1000, 3)} million units"]


def about(kind, dec, x):
    """(text, rounded value, step) for an 'about' claim."""
    if kind == "pct":
        p = max(dec - 1, 0); r = q(x, p); return f"about {r} percent", r, Decimal(1).scaleb(-p)
    if kind == "index":
        r = q(x, 1); return f"about {r}", r, Decimal("0.1")
    if kind == "jobs":
        r = q(Decimal(x) / 1000, 1); return f"about {r} million", r, Decimal("0.1")
    r = q(Decimal(x) / 1000, 2); return f"about {r} million units", r, Decimal("0.01")


def about_text(kind, r):
    return {"pct": f"about {r} percent", "index": f"about {r}", "jobs": f"about {r} million",
            "units": f"about {r} million units"}[kind]


def amount(kind, d):
    d = abs(d)
    return {"pct": f"{d} percentage points", "index": f"{d} index points",
            "jobs": f"{d:,} thousand jobs", "units": f"{d:,} thousand units"}[kind]


def step_of(dec):
    return Decimal(1).scaleb(-dec)


class Maker:
    def __init__(self, rng, test):
        self.rng, self.test = rng, test

    def phr(self, sid, frames_seen, frames_test):
        _, _, _, al_seen, al_test = ALL[sid]
        unseen = self.test and self.rng.random() < 0.5
        if unseen:
            # at least one of alias / frame comes from the test-only set
            which = self.rng.choice(["alias", "frame", "both"])
            alias = self.rng.choice(al_test if which in ("alias", "both") else al_seen)
            frame = self.rng.choice(frames_test if which in ("frame", "both") else frames_seen)
        else:
            alias, frame = self.rng.choice(al_seen), self.rng.choice(frames_seen)
        return alias, frame, ("unseen" if unseen else "seen")

    def value_claim(self, sid, ym, vtext):
        alias, frame, ph = self.phr(sid, FRAMES_SEEN, FRAMES_TEST)
        return frame.format(M=mname(ym), S=alias, SC=alias[0].upper() + alias[1:], V=vtext), ph

    def change_claim(self, sid, ym, d, kind, flat=False):
        if flat:
            alias, frame, ph = self.phr(sid, FLAT_SEEN, FLAT_TEST)
            return frame.format(M=mname(ym), P=mname(prev_ym(ym)), S=alias, SC=alias[0].upper() + alias[1:]), ph
        alias, frame, ph = self.phr(sid, CHANGE_SEEN, CHANGE_TEST)
        verb = "rose" if d > 0 else "fell"
        return frame.format(M=mname(ym), P=mname(prev_ym(ym)), S=alias, SC=alias[0].upper() + alias[1:],
                            VERB=verb, AMT=amount(kind, d)), ph


def build(data, months, series_ids, rng, split, test=False, force=None):
    mk = Maker(rng, test); ex = []
    for ym in months:
        pm = prev_ym(ym)
        avail = [s for s in series_ids if ym in data[s] and pm in data[s]]
        if force:
            if force not in avail:
                continue
            in_src = [force] + rng.sample([x for x in avail if x != force], 2); rng.shuffle(in_src)
        else:
            if len(avail) < 4:
                continue
            in_src = rng.sample(avail, 3)
        src = f"Official U.S. statistics for {mname(ym)} (prior month, {mname(pm)}, in brackets): " + "; ".join(
            f"{ALL[s][2]} was {src_val(ALL[s][0], ALL[s][1], data[s][ym])} "
            f"[{src_val(ALL[s][0], ALL[s][1], data[s][pm])}]" for s in in_src) + "."
        s = force or rng.choice(in_src)
        kind, dec = ALL[s][0], ALL[s][1]
        v, pv = q(data[s][ym], dec), q(data[s][pm], dec)
        st = step_of(dec)
        items = []
        # exact, supported
        items.append(("SUPPORTED", "exact_reformatted", *mk.value_claim(s, ym, rng.choice(exact_formats(kind, dec, v)))))
        # rounded, supported / refuted
        txt, r, rstep = about(kind, dec, v)
        items.append(("SUPPORTED", "rounded", *mk.value_claim(s, ym, txt)))
        items.append(("REFUTED", "rounded_wrong", *mk.value_claim(s, ym, about_text(kind, r + rng.choice([-1, 1]) * rstep))))
        # altered exact value
        k = rng.choice([1, 2, 3, 5]) * rng.choice([-1, 1]) * (rng.choice([1, 10, 100]) if dec == 0 else 1)
        bad = v + k * st
        items.append(("REFUTED", "altered_value", *mk.value_claim(s, ym, rng.choice(exact_formats(kind, dec, bad)))))
        # wrong period: the prior month's value stated as this month's
        if pv != v:
            items.append(("REFUTED", "prior_month_value", *mk.value_claim(s, ym, rng.choice(exact_formats(kind, dec, pv)))))
        # month-on-month change
        d = v - pv
        if d != 0:
            items.append(("SUPPORTED", "change_correct", *mk.change_claim(s, ym, d, kind)))
            how = rng.choice(["magnitude", "direction", "flat"])
            if how == "magnitude":
                wrong = d + rng.choice([1, 2, 3]) * rng.choice([-1, 1]) * st * (10 if dec == 0 else 1)
                if wrong == 0 or (wrong > 0) != (d > 0):
                    wrong = d + (st if d > 0 else -st) * (10 if dec == 0 else 1)
                items.append(("REFUTED", "change_wrong_magnitude", *mk.change_claim(s, ym, wrong, kind)))
            elif how == "direction":
                items.append(("REFUTED", "change_wrong_direction", *mk.change_claim(s, ym, -d, kind)))
            else:
                items.append(("REFUTED", "change_claimed_flat", *mk.change_claim(s, ym, 0, kind, flat=True)))
        else:
            items.append(("SUPPORTED", "change_flat_correct", *mk.change_claim(s, ym, 0, kind, flat=True)))
            items.append(("REFUTED", "change_claimed_move", *mk.change_claim(s, ym, st * (10 if dec == 0 else 1), kind)))
        # not enough info: statistic not in the source
        if force:
            alt = rng.sample([x for x in avail if x != force], 3)
            alt_src = f"Official U.S. statistics for {mname(ym)} (prior month, {mname(pm)}, in brackets): " + "; ".join(
                f"{ALL[x][2]} was {src_val(ALL[x][0], ALL[x][1], data[x][ym])} "
                f"[{src_val(ALL[x][0], ALL[x][1], data[x][pm])}]" for x in alt) + "."
            items.append(("NOT_ENOUGH_INFO", "series_not_in_source",
                          *mk.value_claim(s, ym, rng.choice(exact_formats(kind, dec, v))), alt_src))
        else:
            miss = [x for x in series_ids if x not in in_src and ym in data[x]]
            x = rng.choice(miss)
            items.append(("NOT_ENOUGH_INFO", "series_not_in_source",
                          *mk.value_claim(x, ym, rng.choice(exact_formats(ALL[x][0], ALL[x][1], data[x][ym])))))
        # not enough info: a month the source does not cover (two months earlier)
        ppm = prev_ym(pm)
        if ppm in data[s]:
            items.append(("NOT_ENOUGH_INFO", "period_not_in_source",
                          *mk.value_claim(s, ppm, rng.choice(exact_formats(kind, dec, q(data[s][ppm], dec))))))
        for it in items:
            label, sub, claim, ph = it[:4]
            text = it[4] if len(it) > 4 else src
            ex.append({"instruction": INSTRUCTION, "input": f"SOURCE:\n{text}\n\nCLAIM:\n{claim}", "output": label,
                       "_meta": {"split": split, "month": f"{ym[0]}-{ym[1]:02d}", "subtype": sub,
                                 "phrasing": ph, "series": s}})
    return ex


def main():
    rng = random.Random(SEED); OUT.mkdir(exist_ok=True)
    data, prov = {}, {}
    for sid in ALL:
        data[sid], sha, url = fetch(sid)
        prov[sid] = {"url": url, "sha256": sha, "first": "%d-%02d" % min(data[sid]), "last": "%d-%02d" % max(data[sid])}
    seen = list(SERIES)
    allm = sorted(set().union(*[set(d) for d in data.values()]))
    tr = [m for m in allm if (2000, 1) <= m <= (2019, 12)]
    va = [m for m in allm if (2020, 1) <= m <= (2021, 12)]
    te = [m for m in allm if m >= (2022, 1)]
    train = build(data, tr, seen, rng, "train")
    val = build(data, va, seen, rng, "val")
    test_seen = build(data, te, seen, rng, "test_seen_series", test=True)
    test_unseen = build(data, te, seen + ["HOUST"], rng, "test_unseen_series", test=True, force="HOUST")
    strip = lambda xs: [{k: e[k] for k in ("instruction", "input", "output")} for e in xs]
    (OUT / "numcheck_train.json").write_text(json.dumps(strip(train), indent=1))
    (OUT / "numcheck_val.json").write_text(json.dumps(strip(val), indent=1))
    with open(OUT / "numcheck_test.jsonl", "w") as f:
        for e in test_seen + test_unseen:
            f.write(json.dumps(e) + "\n")
    manifest = {"dataset": "numcheck v2 (paraphrased claims)",
                "built_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), "seed": SEED,
                "sources": prov, "counts": {"train": len(train), "val": len(val),
                "test_seen_series": len(test_seen), "test_unseen_series": len(test_unseen)},
                "files_sha256": {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                                 for p in sorted(OUT.glob("numcheck_*"))}}
    (OUT / "MANIFEST.json").write_text(json.dumps(manifest, indent=1))
    print(json.dumps(manifest["counts"]))


if __name__ == "__main__":
    main()
