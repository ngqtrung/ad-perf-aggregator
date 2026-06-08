"""
Ad Performance Aggregator
Processes large CSV files (~1GB) in chunks to minimize memory usage.
"""

import argparse
import csv
import logging
import os
import sys
import time
from collections import defaultdict
from pathlib import Path
from typing import Optional

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)

CHUNK_SIZE = 100_000  # rows per chunk

EXPECTED_COLUMNS = {"campaign_id", "date", "impressions", "clicks", "spend", "conversions"}

OUTPUT_HEADER = ["campaign_id", "total_impressions", "total_clicks", "total_spend",
                 "total_conversions", "CTR", "CPA"]


class CampaignStats:
    """Accumulates aggregated stats for a single campaign."""

    __slots__ = ("total_impressions", "total_clicks", "total_spend", "total_conversions")

    def __init__(self):
        self.total_impressions: int = 0
        self.total_clicks: int = 0
        self.total_spend: float = 0.0
        self.total_conversions: int = 0

    def update(self, impressions: int, clicks: int, spend: float, conversions: int) -> None:
        self.total_impressions += impressions
        self.total_clicks += clicks
        self.total_spend += spend
        self.total_conversions += conversions

    @property
    def ctr(self) -> Optional[float]:
        if self.total_impressions == 0:
            return None
        return self.total_clicks / self.total_impressions

    @property
    def cpa(self) -> Optional[float]:
        if self.total_conversions == 0:
            return None
        return self.total_spend / self.total_conversions

    def to_row(self, campaign_id: str) -> list:
        ctr = self.ctr
        cpa = self.cpa
        return [
            campaign_id,
            self.total_impressions,
            self.total_clicks,
            round(self.total_spend, 2),
            self.total_conversions,
            round(ctr, 6) if ctr is not None else "",
            round(cpa, 2) if cpa is not None else "",
        ]


def validate_header(fieldnames: list[str], filepath: str) -> None:
    actual = set(fieldnames)
    missing = EXPECTED_COLUMNS - actual
    if missing:
        raise ValueError(
            f"Missing columns in '{filepath}': {missing}. "
            f"Found: {actual}"
        )


def parse_row(row: dict, line_number: int) -> Optional[tuple]:
    """
    Parse and validate a single CSV row.
    Returns (campaign_id, impressions, clicks, spend, conversions) or None on error.
    """
    try:
        campaign_id = row["campaign_id"].strip()
        if not campaign_id:
            logger.warning("Line %d: empty campaign_id, skipping", line_number)
            return None

        impressions = int(row["impressions"])
        clicks = int(row["clicks"])
        spend = float(row["spend"])
        conversions = int(row["conversions"])

        if impressions < 0 or clicks < 0 or spend < 0 or conversions < 0:
            logger.warning("Line %d: negative values detected, skipping", line_number)
            return None

        return campaign_id, impressions, clicks, spend, conversions

    except (KeyError, ValueError) as exc:
        logger.warning("Line %d: malformed row (%s), skipping", line_number, exc)
        return None


def process_file(input_path: str) -> dict[str, CampaignStats]:
    """
    Stream-process the CSV in chunks and aggregate stats per campaign.
    Memory usage stays roughly proportional to CHUNK_SIZE + number of unique campaigns,
    not the total file size.
    """
    stats: dict[str, CampaignStats] = defaultdict(CampaignStats)
    total_rows = 0
    skipped_rows = 0

    file_size_mb = os.path.getsize(input_path) / (1024 * 1024)
    logger.info("Input file: %s (%.1f MB)", input_path, file_size_mb)

    with open(input_path, newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)

        if reader.fieldnames is None:
            raise ValueError(f"Cannot read header from '{input_path}'")
        validate_header(list(reader.fieldnames), input_path)

        chunk: list = []
        for line_number, row in enumerate(reader, start=2):  # line 1 is header
            chunk.append((row, line_number))

            if len(chunk) >= CHUNK_SIZE:
                skipped_rows += _process_chunk(chunk, stats)
                total_rows += len(chunk)
                chunk.clear()

                if total_rows % 1_000_000 == 0:
                    logger.info("  Processed %s rows so far...", f"{total_rows:,}")

        # Flush remaining rows
        if chunk:
            skipped_rows += _process_chunk(chunk, stats)
            total_rows += len(chunk)

    logger.info(
        "Finished processing: %s total rows, %s skipped, %s unique campaigns",
        f"{total_rows:,}", f"{skipped_rows:,}", f"{len(stats):,}",
    )
    return stats


def _process_chunk(chunk: list, stats: dict[str, CampaignStats]) -> int:
    """Process a chunk of rows and update stats. Returns number of skipped rows."""
    skipped = 0
    for row, line_number in chunk:
        parsed = parse_row(row, line_number)
        if parsed is None:
            skipped += 1
            continue
        campaign_id, impressions, clicks, spend, conversions = parsed
        stats[campaign_id].update(impressions, clicks, spend, conversions)
    return skipped


def write_top10_ctr(stats: dict[str, CampaignStats], output_dir: str) -> str:
    """Write top 10 campaigns by CTR (highest first)."""
    ranked = sorted(
        ((cid, s) for cid, s in stats.items() if s.ctr is not None),
        key=lambda x: x[1].ctr,
        reverse=True,
    )[:10]

    output_path = os.path.join(output_dir, "top10_ctr.csv")
    _write_csv(output_path, ranked)
    logger.info("Written: %s", output_path)
    return output_path


def write_top10_cpa(stats: dict[str, CampaignStats], output_dir: str) -> str:
    """Write top 10 campaigns by CPA (lowest first). Excludes zero-conversion campaigns."""
    ranked = sorted(
        ((cid, s) for cid, s in stats.items() if s.cpa is not None),
        key=lambda x: x[1].cpa,
    )[:10]

    output_path = os.path.join(output_dir, "top10_cpa.csv")
    _write_csv(output_path, ranked)
    logger.info("Written: %s", output_path)
    return output_path


def _write_csv(output_path: str, ranked: list) -> None:
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(OUTPUT_HEADER)
        for campaign_id, s in ranked:
            writer.writerow(s.to_row(campaign_id))


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Ad Performance Aggregator — processes large CSV ad data files."
    )
    parser.add_argument(
        "--input", required=True, metavar="FILE",
        help="Path to the input CSV file (e.g. ad_data.csv)",
    )
    parser.add_argument(
        "--output", required=True, metavar="DIR",
        help="Directory to write output CSV files (e.g. results/)",
    )
    args = parser.parse_args()

    input_path = args.input
    output_dir = args.output

    if not os.path.isfile(input_path):
        logger.error("Input file not found: %s", input_path)
        sys.exit(1)

    Path(output_dir).mkdir(parents=True, exist_ok=True)

    start_time = time.perf_counter()

    try:
        stats = process_file(input_path)
        write_top10_ctr(stats, output_dir)
        write_top10_cpa(stats, output_dir)
    except ValueError as exc:
        logger.error("Data error: %s", exc)
        sys.exit(1)
    except OSError as exc:
        logger.error("File I/O error: %s", exc)
        sys.exit(1)

    elapsed = time.perf_counter() - start_time
    logger.info("Done in %.2f seconds.", elapsed)


if __name__ == "__main__":
    main()
