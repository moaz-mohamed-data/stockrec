# stockrec

A command-line tool that compares an ERP stock export with a physical stock count and lists the differences that need a person to look at them.

Stock counts rarely match the system exactly. The useful questions are which differences are real, which are data problems (duplicate count rows, wrong unit of measure, negative stock posted upstream), and which ones cost money. `stockrec` loads both files into SQLite, applies a small set of explicit rules, and prints a ranked report.

## What it checks

| Code | Meaning |
|---|---|
| `SHORTAGE` / `OVERAGE` | Counted quantity is below / above the system quantity, outside your tolerance |
| `NOT_COUNTED` | In the system, missing from the count sheet |
| `UNEXPECTED_ITEM` | Counted, but not in the system for that location |
| `NEGATIVE_SYSTEM_STOCK` | The system itself holds a negative quantity |
| `UOM_MISMATCH` | Counted in a different unit (for example cases) and no conversion factor is on file |

Other behaviour worth knowing:

- Duplicate rows for the same SKU and location are summed and the finding says so.
- Material numbers padded with leading zeros (`000000000000100037`) match their short form (`100037`).
- Quantities such as `7-` (trailing minus), `1,234.5` and `1.234,5` are parsed; anything unreadable is listed as an import issue instead of being dropped.
- Severity is `high` when the value impact or percentage variance is large (both thresholds are options), otherwise `medium` or `low`.

## Install and run

Requires Python 3.10 or newer and nothing else at runtime.

```bash
pip install -e ".[dev]"
python scripts/make_sample_data.py        # synthetic data, see below

stockrec import-system sample_data/system_stock_sap.csv --profile sap
stockrec import-count  sample_data/counts.csv
stockrec reconcile --uom-table sample_data/uom_table.json
```

Output of that exact sequence:

```text
system: imported 40 rows, skipped 0 (batch 1)
count: imported 41 rows, skipped 1 (batch 2)
  row 43: BAD_QTY: not a number: 'n/a'
SEV     CODE                   SKU     LOC   SYSTEM  COUNTED  VAR  VAR%   VALUE  NOTES
high    NEGATIVE_SYSTEM_STOCK  100407  0001  -7      139      146  -      861.4  system quantity is negative (posting error upstream)
high    OVERAGE                100074  0002  399     798      399  100    558.6  2 count rows summed
high    SHORTAGE               100111  0002  145     75       -70  -48.3  -336   
high    OVERAGE                100185  0002  72      97       25   34.7   67.5   
medium  UNEXPECTED_ITEM        999999  0001  -       14       14   -      -      counted but not in the system for this location
low     SHORTAGE               100037  0001  347     335      -12  -3.5   -22.8  
low     NOT_COUNTED            100296  0001  322     -        -    -      -      in the system but not counted

7 findings; net value impact 1128.70
```

Other options: `--tolerance-abs N`, `--tolerance-pct N`, `--format text|csv|json|markdown`, `--output FILE`, `--fail-on-findings` (exit code 1, useful in a script), `--map file.json` to describe your own column names.

## The sample data is synthetic

`scripts/make_sample_data.py` generates 20 made-up grocery items in two locations with a fixed random seed, then injects differences so each rule has something to find. It is not real company data and the findings above say nothing about any real store.

## Layout

```text
src/stockrec/
  parsing.py   SKU and quantity cleanup
  ingest.py    CSV reading, column profiles, unit-of-measure conversion
  rules.py     the reconciliation logic (pure functions, no I/O)
  db.py        SQLite schema and queries
  report.py    text, CSV, JSON and Markdown output
  cli.py       argument parsing and wiring
tests/         pytest suite, including an end-to-end run on the sample data
```

`rules.py` takes plain lists of `StockLine` objects and returns `Finding` objects, so it is tested without files or a database.

## Tests

```bash
pytest -q
```

## Limitations and roadmap

Current limits, stated plainly:

- CSV input only. No Excel files.
- Tolerances are global, not per item category.
- Only the most recent system and count imports are compared.
- A unit-of-measure factor applies to a SKU everywhere; there are no per-location pack sizes.

Planned next:

- [ ] `.xlsx` input
- [ ] Per-category tolerance file
- [ ] A recount list: the high-severity items as a sheet to hand back to the counters
- [ ] Compare any two imports, and show which findings are new since the last run
- [ ] Batch and bin level reconciliation
- [ ] HTML report
