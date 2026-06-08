"""
Benchmark script for Ad Performance Aggregator.
Measures wall-clock time and peak RSS memory usage.

Usage:
    python benchmark.py --input ad_data.csv --output results/
"""

import argparse
import os
import subprocess
import sys
import time

try:
    import resource
    HAS_RESOURCE = True
except ImportError:
    HAS_RESOURCE = False  # Windows


def get_peak_rss_kb() -> int:
    if HAS_RESOURCE:
        return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return 0


def main():
    parser = argparse.ArgumentParser(description="Benchmark the aggregator.")
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True, default="results/")
    args = parser.parse_args()

    file_size_mb = os.path.getsize(args.input) / (1024 * 1024)
    print(f"File size: {file_size_mb:.1f} MB")
    print(f"Processing: {args.input} → {args.output}")
    print("-" * 50)

    start = time.perf_counter()
    rss_before = get_peak_rss_kb()

    ret = subprocess.call([
        sys.executable, "aggregator.py",
        "--input", args.input,
        "--output", args.output,
    ])

    elapsed = time.perf_counter() - start
    rss_after = get_peak_rss_kb()

    print("-" * 50)
    print(f"Exit code       : {ret}")
    print(f"Processing time : {elapsed:.2f}s")
    if HAS_RESOURCE:
        print(f"Peak RSS        : {rss_after / 1024:.1f} MB")
    print(f"Throughput      : {file_size_mb / elapsed:.1f} MB/s")


if __name__ == "__main__":
    main()
