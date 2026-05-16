#!/usr/bin/env python
"""
Clean a raw market CSV with the middle-50% quartile filter.

Example:
    python scripts/clean_market_data.py raw.csv cleaned.csv --rejected rejected.csv
"""

from __future__ import annotations

import argparse

from kazikmi.processing.iqr_filter import IQRFilterConfig, clean_market_csv


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Clean raw scraped market data before DB insert.")
    parser.add_argument("input_csv", help="Path to raw scraped CSV.")
    parser.add_argument("output_csv", help="Path where cleaned CSV will be written.")
    parser.add_argument("--rejected", help="Optional CSV path for rejected rows and audit metadata.")
    parser.add_argument(
        "--min-group-size",
        type=int,
        default=8,
        help="Minimum comparable listings required before using detailed group quartiles.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    report = clean_market_csv(
        args.input_csv,
        args.output_csv,
        rejected_output_path=args.rejected,
        config=IQRFilterConfig(minimum_group_size=args.min_group_size),
    )
    print(
        "Cleaned market data: "
        f"rows_in={report.rows_in}, "
        f"rows_kept={report.rows_kept}, "
        f"rows_rejected_by_iqr={report.rows_rejected_by_iqr}, "
        f"rejection_rate={report.rejection_rate:.2%}"
    )


if __name__ == "__main__":
    main()
