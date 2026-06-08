"""
Tests for Ad Performance Aggregator.
Run with: python -m pytest tests/ -v
"""

import csv
import os
import tempfile
from pathlib import Path

import pytest

import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from aggregator import (
    CampaignStats,
    parse_row,
    process_file,
    validate_header,
    write_top10_cpa,
    write_top10_ctr,
)


# ---------------------------------------------------------------------------
# CampaignStats unit tests
# ---------------------------------------------------------------------------

class TestCampaignStats:
    def test_initial_state(self):
        s = CampaignStats()
        assert s.total_impressions == 0
        assert s.total_clicks == 0
        assert s.total_spend == 0.0
        assert s.total_conversions == 0

    def test_update_accumulates(self):
        s = CampaignStats()
        s.update(1000, 50, 25.0, 5)
        s.update(2000, 100, 50.0, 10)
        assert s.total_impressions == 3000
        assert s.total_clicks == 150
        assert s.total_spend == 75.0
        assert s.total_conversions == 15

    def test_ctr_normal(self):
        s = CampaignStats()
        s.update(10000, 500, 100.0, 10)
        assert pytest.approx(s.ctr) == 0.05

    def test_ctr_zero_impressions(self):
        s = CampaignStats()
        assert s.ctr is None

    def test_cpa_normal(self):
        s = CampaignStats()
        s.update(10000, 500, 200.0, 10)
        assert pytest.approx(s.cpa) == 20.0

    def test_cpa_zero_conversions(self):
        s = CampaignStats()
        s.update(10000, 500, 200.0, 0)
        assert s.cpa is None

    def test_to_row_with_values(self):
        s = CampaignStats()
        s.update(10000, 500, 200.0, 10)
        row = s.to_row("CMP001")
        assert row[0] == "CMP001"
        assert row[1] == 10000
        assert row[2] == 500
        assert row[3] == 200.0
        assert row[4] == 10
        assert pytest.approx(row[5]) == 0.05
        assert pytest.approx(row[6]) == 20.0

    def test_to_row_no_conversions(self):
        s = CampaignStats()
        s.update(10000, 500, 200.0, 0)
        row = s.to_row("CMP001")
        assert row[6] == ""


# ---------------------------------------------------------------------------
# parse_row tests
# ---------------------------------------------------------------------------

class TestParseRow:
    def _make_row(self, campaign_id="CMP001", date="2025-01-01",
                  impressions="10000", clicks="500",
                  spend="200.0", conversions="10"):
        return {
            "campaign_id": campaign_id,
            "date": date,
            "impressions": impressions,
            "clicks": clicks,
            "spend": spend,
            "conversions": conversions,
        }

    def test_valid_row(self):
        result = parse_row(self._make_row(), 2)
        assert result == ("CMP001", 10000, 500, 200.0, 10)

    def test_empty_campaign_id(self):
        result = parse_row(self._make_row(campaign_id=""), 2)
        assert result is None

    def test_whitespace_campaign_id_stripped(self):
        result = parse_row(self._make_row(campaign_id="  CMP001  "), 2)
        assert result[0] == "CMP001"

    def test_non_integer_impressions(self):
        result = parse_row(self._make_row(impressions="abc"), 2)
        assert result is None

    def test_negative_clicks(self):
        result = parse_row(self._make_row(clicks="-1"), 2)
        assert result is None

    def test_float_spend(self):
        result = parse_row(self._make_row(spend="45.75"), 2)
        assert result[3] == 45.75

    def test_zero_conversions_allowed(self):
        result = parse_row(self._make_row(conversions="0"), 2)
        assert result is not None
        assert result[4] == 0


# ---------------------------------------------------------------------------
# validate_header tests
# ---------------------------------------------------------------------------

class TestValidateHeader:
    def test_valid_header(self):
        validate_header(
            ["campaign_id", "date", "impressions", "clicks", "spend", "conversions"],
            "test.csv"
        )

    def test_missing_column(self):
        with pytest.raises(ValueError, match="Missing columns"):
            validate_header(
                ["campaign_id", "date", "impressions", "clicks", "spend"],
                "test.csv"
            )

    def test_extra_columns_allowed(self):
        validate_header(
            ["campaign_id", "date", "impressions", "clicks", "spend", "conversions", "extra"],
            "test.csv"
        )


# ---------------------------------------------------------------------------
# Integration tests
# ---------------------------------------------------------------------------

SAMPLE_ROWS = [
    ("CMP001", "2025-01-01", 12000, 300, 45.50, 12),
    ("CMP002", "2025-01-01", 8000, 120, 28.00, 4),
    ("CMP001", "2025-01-02", 14000, 340, 48.20, 15),
    ("CMP003", "2025-01-01", 5000, 60, 15.00, 3),
    ("CMP002", "2025-01-02", 8500, 150, 31.00, 5),
    ("CMP004", "2025-01-01", 1000, 400, 50.00, 0),
    ("CMP005", "2025-01-01", 20000, 200, 10.00, 100),
]


def write_sample_csv(path: str, rows=SAMPLE_ROWS):
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["campaign_id", "date", "impressions", "clicks", "spend", "conversions"])
        for row in rows:
            writer.writerow(row)


class TestProcessFile:
    def test_aggregates_multiple_dates(self, tmp_path):
        csv_path = str(tmp_path / "test.csv")
        write_sample_csv(csv_path)
        stats = process_file(csv_path)
        assert stats["CMP001"].total_impressions == 26000
        assert stats["CMP001"].total_clicks == 640
        assert pytest.approx(stats["CMP001"].total_spend) == 93.70
        assert stats["CMP001"].total_conversions == 27

    def test_all_campaigns_present(self, tmp_path):
        csv_path = str(tmp_path / "test.csv")
        write_sample_csv(csv_path)
        stats = process_file(csv_path)
        assert set(stats.keys()) == {"CMP001", "CMP002", "CMP003", "CMP004", "CMP005"}

    def test_skips_malformed_rows(self, tmp_path):
        csv_path = str(tmp_path / "test.csv")
        rows = list(SAMPLE_ROWS) + [("CMP999", "2025-01-01", "bad", 0, 0.0, 0)]
        write_sample_csv(csv_path, rows)
        stats = process_file(csv_path)
        assert "CMP001" in stats
        assert "CMP999" not in stats

    def test_missing_file_raises(self):
        with pytest.raises((OSError, FileNotFoundError)):
            process_file("/nonexistent/path/to/file.csv")


class TestWriteOutputs:
    def test_top10_ctr_output(self, tmp_path):
        csv_path = str(tmp_path / "test.csv")
        write_sample_csv(csv_path)
        stats = process_file(csv_path)
        out_path = write_top10_ctr(stats, str(tmp_path))

        assert os.path.isfile(out_path)
        with open(out_path, newline="") as f:
            reader = csv.DictReader(f)
            rows = list(reader)

        assert rows[0]["campaign_id"] == "CMP004"
        assert float(rows[0]["CTR"]) == pytest.approx(0.4)
        assert rows[0]["CPA"] == ""

    def test_top10_cpa_excludes_zero_conversions(self, tmp_path):
        csv_path = str(tmp_path / "test.csv")
        write_sample_csv(csv_path)
        stats = process_file(csv_path)
        out_path = write_top10_cpa(stats, str(tmp_path))

        with open(out_path, newline="") as f:
            reader = csv.DictReader(f)
            rows = list(reader)

        campaign_ids = [r["campaign_id"] for r in rows]
        assert "CMP004" not in campaign_ids

    def test_top10_cpa_sorted_ascending(self, tmp_path):
        csv_path = str(tmp_path / "test.csv")
        write_sample_csv(csv_path)
        stats = process_file(csv_path)
        out_path = write_top10_cpa(stats, str(tmp_path))

        with open(out_path, newline="") as f:
            reader = csv.DictReader(f)
            rows = list(reader)

        cpas = [float(r["CPA"]) for r in rows]
        assert cpas == sorted(cpas)

    def test_top10_ctr_sorted_descending(self, tmp_path):
        csv_path = str(tmp_path / "test.csv")
        write_sample_csv(csv_path)
        stats = process_file(csv_path)
        out_path = write_top10_ctr(stats, str(tmp_path))

        with open(out_path, newline="") as f:
            reader = csv.DictReader(f)
            rows = list(reader)

        ctrs = [float(r["CTR"]) for r in rows]
        assert ctrs == sorted(ctrs, reverse=True)

    def test_output_has_correct_header(self, tmp_path):
        csv_path = str(tmp_path / "test.csv")
        write_sample_csv(csv_path)
        stats = process_file(csv_path)
        out_path = write_top10_ctr(stats, str(tmp_path))

        with open(out_path, newline="") as f:
            reader = csv.DictReader(f)
            assert set(reader.fieldnames) == {
                "campaign_id", "total_impressions", "total_clicks",
                "total_spend", "total_conversions", "CTR", "CPA"
            }

    def test_max_10_rows_output(self, tmp_path):
        csv_path = str(tmp_path / "test.csv")
        rows = [
            (f"CMP{i:03d}", "2025-01-01", 10000, 100 + i, 50.0, 5)
            for i in range(1, 21)
        ]
        write_sample_csv(csv_path, rows)
        stats = process_file(csv_path)

        ctr_path = write_top10_ctr(stats, str(tmp_path))
        with open(ctr_path, newline="") as f:
            rows_out = list(csv.DictReader(f))
        assert len(rows_out) <= 10

        cpa_path = write_top10_cpa(stats, str(tmp_path))
        with open(cpa_path, newline="") as f:
            rows_out = list(csv.DictReader(f))
        assert len(rows_out) <= 10


# ---------------------------------------------------------------------------
# Edge cases
# ---------------------------------------------------------------------------

class TestEdgeCases:
    def test_empty_data(self, tmp_path):
        csv_path = str(tmp_path / "empty.csv")
        with open(csv_path, "w") as f:
            f.write("campaign_id,date,impressions,clicks,spend,conversions\n")
        stats = process_file(csv_path)
        assert len(stats) == 0

    def test_output_dir_created_if_missing(self, tmp_path):
        csv_path = str(tmp_path / "test.csv")
        write_sample_csv(csv_path)
        stats = process_file(csv_path)
        new_dir = str(tmp_path / "new_subdir" / "results")
        write_top10_ctr(stats, new_dir)
        assert os.path.isdir(new_dir)
