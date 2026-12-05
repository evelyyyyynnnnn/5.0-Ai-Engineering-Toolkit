# Results — Quant Productivity Toolkit (`qkit-research`)

This file is the only source for the numbers quoted elsewhere in this
repository; if a figure is not here with a run date, it is not cited.

| File | Data | Reportable |
|---|---|---|
| [`latest-real.json`](latest-real.json) | Kenneth R. French Data Library daily research factors, 1926-07-01 to 2026-07-31 (26,296 days), and a market index cumulated from them | **yes** |
| [`latest.json`](latest.json) | labelled synthetic data, for tests | no |

## Measured result

Run `2026-09-07T00:09:53+00:00` · `qkit-research` 0.1.0

**Look-ahead check (8 features on the real market series)**

| Feature | Flagged | Max correlation with current or future return |
|---|:---:|---:|
| copies next period's return | yes | 1.000 |
| copies this period's return | yes | 1.000 |
| centred rolling mean, 3 samples | yes | 0.617 |
| centred rolling mean, 9 samples | **no** (leaks, missed) | 0.3485 |
| momentum: last period's return | no | 0.046 |
| trailing mean, properly lagged | no | 0.018 |
| realised volatility, properly lagged | no | 0.012 |
| pure noise | no | 0.011 |

No properly lagged feature was falsely flagged.

**Strategy-search check.** 199 moving-average rules tried on the market index;
best Sharpe 0.946 (fast 2, slow 30), median 0.786. Expected maximum Sharpe from
noise alone over 199 tries: 0.271. Deflated Sharpe over all trials: 1.0 — the
best rule survives the correction for the number of rules searched.

## What this does *not* establish

- **Complete leak detection.** Every centred window contains the future, but
  only the 3-sample one was caught. A correlation threshold cannot see a wide
  enough centred window; reading how a feature was built is the fix.
- **Survivorship bias.** `survivorship_reported` is `false`: no free source
  publishes point-in-time index membership with delisted names.
- **A tradeable strategy.** The search runs on an index built from factor
  returns, not on the prices of any traded instrument, and ignores costs.
