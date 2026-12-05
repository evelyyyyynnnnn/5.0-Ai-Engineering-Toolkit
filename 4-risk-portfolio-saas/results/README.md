# Results — Risk & Portfolio Service

This file is the only source for the numbers quoted elsewhere in this
repository; if a figure is not here with a run date, it is not cited.

| File | Data | Reportable |
|---|---|---|
| [`latest-real.json`](latest-real.json) | Fama-French 10-industry value-weighted daily returns (URL, hash and retrieval time in `data/MANIFEST.json`) | **yes** |
| [`latest.json`](latest.json) | labelled synthetic data, for tests | no |

## Measured result

Run `2026-09-07T00:16:52+00:00` · 10 industry portfolios · 2,600 days,
2016-03-30 to 2026-07-31 · betas against the Fama-French US market factor ·
two portfolios, both authored for the test (`portfolios_are_authored: true`)

| Portfolio | Ann. volatility | 95% VaR (historical) | Expected shortfall | Max drawdown | Report time |
|---|---:|---:|---:|---:|---:|
| EQUAL-WEIGHT | 0.173 | 0.0150 | 0.0263 | 0.368 | 7.4 ms |
| HIGH-BETA-TILT | 0.228 | 0.0212 | 0.0338 | 0.401 | 3.7 ms |

Warnings raised by the checks: in EQUAL-WEIGHT, Durbl carries 16% of risk on
10% of capital; in HIGH-BETA-TILT, Durbl carries 64% of risk on 40% of capital
(5.0 effective positions across 10 holdings).

**VaR backtest** (rolling 250-day window, 2,350 test days)

| Portfolio | Level | Expected exceptions | Observed | Kupiec p | Independence p |
|---|---|---:|---:|---:|---:|
| EQUAL-WEIGHT | 95% | 117.5 | 131 | 0.209 | 0.0001 |
| EQUAL-WEIGHT | 99% | 23.5 | 41 | 0.001 | 0.0006 |
| HIGH-BETA-TILT | 95% | 117.5 | 139 | 0.048 | 0.0096 |
| HIGH-BETA-TILT | 99% | 23.5 | 38 | 0.006 | 0.0029 |

## What this does *not* establish

- **A well-calibrated VaR.** Only the equal-weight 95% VaR passes the Kupiec
  coverage test, and every case fails the independence test: exceptions
  cluster in time. The backtest is reported because it shows where the
  historical-window model falls short.
- **Real portfolios.** Both portfolios were written for the test; no client or
  production holdings are involved.
