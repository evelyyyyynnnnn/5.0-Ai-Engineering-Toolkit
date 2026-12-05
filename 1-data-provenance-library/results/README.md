# Results — Data Provenance Library (`spanlineage`)

This file is the only source for the numbers quoted elsewhere in this
repository; if a figure is not here with a run date, it is not cited.

| File | Data | Reportable |
|---|---|---|
| [`latest-real.json`](latest-real.json) | SEC EDGAR XBRL company-concept API, values as filed with the accession number of each filing (hashes in `data/MANIFEST.json`) | **yes** |
| [`latest.json`](latest.json) | labelled synthetic data, for tests | no |

## Measured result

Run `2026-09-06T23:58:59+00:00` · `spanlineage` 0.1.0 · 3 companies attempted, 2 completed

| Company | Filing | Revenue | Gross margin | R&D intensity | Every cited span verified | Edited source detected |
|---|---|---:|---:|---:|:---:|:---:|
| AAPL | 10-K, FY2025, accession 0000320193-25-000079 | $416.161 bn | 0.4691 | 0.0830 | yes | yes |
| MSFT | 10-K, FY2026, accession 0001193125-26-323660 | $331.839 bn | 0.6794 | 0.1072 | yes | yes |

Each derived figure (gross profit, gross margin, R&D intensity) is a graph back
to the exact characters of the filed values it was computed from. When the
source document was altered, the library reported "document has changed" for
the affected span.

## What this does *not* establish

- **Coverage.** KO failed: no usable revenue concept was found, and the failure
  is recorded in the file rather than filled in.
- **Restatements.** When a figure is filed more than once, the earliest filing
  for that period is used, so a lineage never cites a document published after
  the number it explains. Later restatements are not followed.
