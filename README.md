# Ad Performance Aggregator

A CLI tool that processes large CSV ad data files (~1 GB) and outputs two aggregated ranking reports.

---

## Features

- **Memory-efficient**: streams the CSV in configurable chunks — peak RAM stays proportional to chunk size + number of unique campaigns, not file size
- **Zero dependencies**: stdlib only (`csv`, `argparse`, `collections`, `pathlib`)
- **Robust**: validates header, skips malformed rows with warnings, handles edge cases gracefully
- **Tested**: 30 unit + integration tests covering all logic paths

---

## Requirements

- Python 3.10+
- No third-party packages required

---

## Setup

Open the source folder on your machine:

```text
cd ad-perf-aggregator
```

If you downloaded the project as a ZIP, extract it first and then open the extracted folder.
There is no separate install step because the project uses only the Python standard library.

---

## Running the program

```bash
python aggregator.py --input ad_data.csv --output results/
```

This will create two files inside `results/`:

| File | Description |
|---|---|
| `top10_ctr.csv` | Top 10 campaigns by CTR (Click-Through Rate), descending |
| `top10_cpa.csv` | Top 10 campaigns by CPA (Cost Per Acquisition), ascending; excludes zero-conversion campaigns |

### Output columns

```
campaign_id, total_impressions, total_clicks, total_spend, total_conversions, CTR, CPA
```

- **CTR** = `total_clicks / total_impressions`
- **CPA** = `total_spend / total_conversions` (empty if `total_conversions = 0`)

---

## Running tests

```bash
pip install pytest
python -m pytest tests/ -v
```

Expected result: **30 passed**.

---

## Docker

```bash
# Build
docker build -t ad-aggregator .

# Run (mount your data directory)
docker run --rm \
  -v /path/to/data:/data \
  -v /path/to/output:/output \
  ad-aggregator \
  python aggregator.py --input /data/ad_data.csv --output /output/
```

---

## Libraries used

| Library | Purpose |
|---|---|
| `csv` | Streaming CSV reader/writer |
| `argparse` | CLI argument parsing |
| `collections.defaultdict` | Auto-initializing campaign stats dict |
| `pathlib.Path` | Cross-platform path handling |
| `logging` | Progress and warning output |
| `time` | Processing time measurement |

No external packages are required.

---

## Processing time & memory (1 GB file)

Use the benchmark script to capture machine-specific results for your review environment:

```bash
python benchmark.py --input ad_data.csv --output results/
```

Record the reported processing time, peak RSS, and throughput in your submission notes after
running it on the target dataset or a representative sample.

---

### Why plain `csv` instead of pandas?

Pandas would load the entire 1 GB file into RAM at once (or require explicit `chunksize` configuration). Using stdlib `csv.DictReader` with an explicit chunk buffer gives full control over memory usage without any install overhead.

### CampaignStats with `__slots__`

Using `__slots__` prevents Python from creating a per-instance `__dict__`, reducing memory by ~30–40 bytes per object. With millions of unique campaigns this matters.

### Chunk size (100,000 rows)

At ~60 bytes per row, a 100k-row chunk uses roughly 6 MB. Adjusting `CHUNK_SIZE` at the top of `aggregator.py` lets you tune the throughput/memory tradeoff.

### Row skipping vs failing hard

Malformed rows (bad types, empty campaign ID, negative values) are skipped with a `WARNING` log rather than aborting the entire run. This matches real-world ETL expectations where a handful of bad rows in 10M should not crash the pipeline.

### CPA empty string vs null

The output CSV uses an empty string for CPA when `conversions = 0`, rather than `null` or `0`. This avoids false zeros and is consistent with the spec ("ignore or return null").
