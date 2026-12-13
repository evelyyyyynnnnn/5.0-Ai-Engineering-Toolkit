"""Light tests for numcheck v2: labels are correct by construction, and the scorer works.
No network, GPU or model download: torch / transformers are replaced by empty stand-ins.
"""
import random
import re
import sys
import types
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
for name in ("torch", "transformers"):
    if name not in sys.modules:
        m = types.ModuleType(name)
        m.AutoModelForCausalLM = m.AutoTokenizer = object
        sys.modules[name] = m

import eval as ev  # noqa: E402
import make_data as md  # noqa: E402
import rule_baseline as rb  # noqa: E402


def fake_data():
    months = [(y, m) for y in (2021, 2022, 2023) for m in range(1, 13)]
    data = {}
    for k, sid in enumerate(md.ALL):
        base = {"pct": Decimal("3.0"), "index": Decimal("280.000"), "jobs": Decimal("150000"),
                "units": Decimal("1500")}[md.ALL[sid][0]]
        data[sid] = {ym: base + Decimal(k) + Decimal(i % 5) * md.step_of(md.ALL[sid][1]) * 3
                     for i, ym in enumerate(months)}
    return data, months[2:]


def examples(test=False, force=None, seed=0):
    data, months = fake_data()
    ids = list(md.SERIES) + (["HOUST"] if force else [])
    return md.build(data, months, ids, random.Random(seed), "t", test=test, force=force)


def test_all_labels_and_subtypes_present():
    ex = examples()
    assert {e["output"] for e in ex} == {"SUPPORTED", "REFUTED", "NOT_ENOUGH_INFO"}
    subs = {e["_meta"]["subtype"] for e in ex}
    assert {"exact_reformatted", "rounded", "rounded_wrong", "altered_value", "prior_month_value",
            "series_not_in_source", "period_not_in_source"} <= subs


def test_training_never_uses_test_only_phrasing():
    test_aliases = [a for v in md.ALL.values() for a in v[4]]
    for e in examples(test=False):
        claim = e["input"].split("CLAIM:")[1]
        assert e["_meta"]["phrasing"] == "seen"
        assert not any(a in claim or a[0].upper() + a[1:] in claim for a in test_aliases)
        assert "official data put" not in claim and "compared with" not in claim and "held steady" not in claim


def test_test_split_has_unseen_phrasing():
    assert any(e["_meta"]["phrasing"] == "unseen" for e in examples(test=True))


def test_change_claims_match_source_difference():
    for e in examples(seed=3):
        if e["_meta"]["subtype"] != "change_correct":
            continue
        src, claim = e["input"].split("CLAIM:")
        sid = e["_meta"]["series"]; name = md.ALL[sid][2]
        seg = src[src.index(name):].split(";")[0]
        cur, prev = [Decimal(x.replace(",", "")) for x in re.findall(r"\d[\d,]*\.?\d*", seg.split(" was ", 1)[1])[:2]]
        amt = Decimal(re.search(r"by ([\d,.]+)", claim).group(1).replace(",", ""))
        assert amt == abs(cur - prev) and (("rose" in claim) == (cur > prev))


def test_unseen_series_mode():
    ex = examples(force="HOUST")
    nei = [e for e in ex if e["_meta"]["subtype"] == "series_not_in_source"]
    assert nei and all("housing starts" not in e["input"].split("CLAIM:")[0] for e in nei)


def test_rules():
    s = "SOURCE:\nOfficial U.S. statistics for January 2022 (prior month, December 2021, in brackets): " \
        "the civilian unemployment rate was 4.0 percent [3.9 percent].\n\nCLAIM:\n"
    assert rb.number_lookup(s + "In January 2022, the jobless rate was 4.0%.") == "SUPPORTED"
    assert rb.number_lookup(s + "In January 2022, the jobless rate was 4.2%.") == "REFUTED"
    assert rb.number_lookup(s + "In March 2021, the jobless rate was 4.0%.") == "NOT_ENOUGH_INFO"


def test_parse_and_score():
    assert ev.parse(" REFUTED.") == "REFUTED" and ev.parse("Not enough info") == "NOT_ENOUGH_INFO"
    assert ev.parse("maybe") == "UNPARSED"
    rows = [{"gold": g, "pred": p, "subtype": s} for g, p, s in [
        ("SUPPORTED", "SUPPORTED", "exact"), ("REFUTED", "SUPPORTED", "altered"),
        ("REFUTED", "REFUTED", "altered"), ("NOT_ENOUGH_INFO", "NOT_ENOUGH_INFO", "nei")]]
    s = ev.score(rows)
    assert s["accuracy"] == 0.75 and s["per_label"]["REFUTED"]["recall"] == 0.5
