#!/usr/bin/env python3
"""Import trusted rows from the standalone kazikmi-data-pipeline database."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from typing import Any

import psycopg
from psycopg.rows import dict_row

from kazikmi.config import get_settings
from kazikmi.ml.reference_market import pipeline_reference_path
from kazikmi.processing.reference_sync import (
    external_pipeline_rows_to_reference,
    publish_reference_origin,
)

PIPELINE_QUERY = """
WITH ranked_prices AS (
    SELECT
        listing_id,
        price,
        seen_at,
        row_number() OVER (
            PARTITION BY listing_id ORDER BY seen_at DESC, id DESC
        ) AS position
    FROM price_snapshots
), current_prices AS (
    SELECT listing_id, price, seen_at
    FROM ranked_prices
    WHERE position = 1
), previous_prices AS (
    SELECT listing_id, price
    FROM ranked_prices
    WHERE position = 2
)
SELECT
    listing.id,
    listing.brand,
    listing.model,
    listing.trim,
    listing.year,
    listing.km,
    listing.fuel,
    listing.transmission,
    listing.body_type,
    listing.heavy_damage,
    listing.painted_parts,
    listing.changed_parts,
    current_prices.price,
    current_prices.seen_at,
    previous_prices.price AS previous_price
FROM listings AS listing
JOIN current_prices ON current_prices.listing_id = listing.id
LEFT JOIN previous_prices ON previous_prices.listing_id = listing.id
WHERE
    listing.is_active IS TRUE
    AND listing.brand IS NOT NULL
    AND listing.model IS NOT NULL
    AND upper(btrim(listing.brand)) <> 'UNKNOWN'
    AND listing.year BETWEEN 1970 AND 2100
    AND listing.km BETWEEN 0 AND 2000000
    AND current_prices.price BETWEEN 1 AND 100000000
ORDER BY listing.id
"""


def _connection_kwargs(args: argparse.Namespace) -> dict[str, Any]:
    if args.database_url:
        return {"conninfo": args.database_url}
    required = {
        "host": args.host,
        "port": args.port,
        "dbname": args.database,
        "user": args.user,
        "password": args.password,
    }
    missing = [name for name, value in required.items() if value in (None, "")]
    if missing:
        raise ValueError(
            "Eksik pipeline bağlantı ayarları: " + ", ".join(sorted(missing))
        )
    return required


def import_pipeline_database(
    connection_kwargs: dict[str, Any],
    output: Path,
) -> dict[str, Any]:
    with psycopg.connect(**connection_kwargs, row_factory=dict_row) as connection:
        connection.execute("SET TRANSACTION READ ONLY")
        rows = connection.execute(PIPELINE_QUERY).fetchall()

    frame = external_pipeline_rows_to_reference(rows)
    publish_reference_origin(frame, output, origin="data_pipeline")
    return {
        "status": "completed",
        "eligible_rows": len(frame),
        "brands": int(frame["brand"].nunique()),
        "models": int(frame[["brand", "series"]].drop_duplicates().shape[0]),
        "rows_with_price_history": int(frame["previous_price"].notna().sum()),
        "reference_periods": sorted(
            frame["reference_period"].dropna().astype(str).unique().tolist()
        ),
        "output": str(output.resolve()),
    }


def main() -> None:
    settings = get_settings().reference_data
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database-url", default=os.getenv("PIPELINE_DATABASE_URL"))
    parser.add_argument("--host", default=os.getenv("PIPELINE_DB_HOST", "localhost"))
    parser.add_argument("--port", type=int, default=int(os.getenv("PIPELINE_DB_PORT", "5433")))
    parser.add_argument("--database", default=os.getenv("PIPELINE_DB_NAME"))
    parser.add_argument("--user", default=os.getenv("PIPELINE_DB_USER"))
    parser.add_argument("--password", default=os.getenv("PIPELINE_DB_PASSWORD"))
    parser.add_argument(
        "--output", type=Path, default=pipeline_reference_path(settings.path)
    )
    args = parser.parse_args()
    try:
        report = import_pipeline_database(_connection_kwargs(args), args.output)
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
