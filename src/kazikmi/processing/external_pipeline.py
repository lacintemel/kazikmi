"""Read the standalone data-pipeline database into the local sidecar."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import psycopg
from psycopg.rows import dict_row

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
), latest_staging AS (
    SELECT DISTINCT ON (source, source_listing_id)
        source,
        source_listing_id,
        raw_payload ->> 'title' AS title
    FROM staging_listings
    ORDER BY source, source_listing_id, collected_at DESC, id DESC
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
    latest_staging.title,
    current_prices.price,
    current_prices.seen_at,
    previous_prices.price AS previous_price
FROM listings AS listing
JOIN current_prices ON current_prices.listing_id = listing.id
LEFT JOIN previous_prices ON previous_prices.listing_id = listing.id
LEFT JOIN latest_staging ON
    latest_staging.source = listing.source
    AND latest_staging.source_listing_id = listing.source_listing_id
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


def import_pipeline_database(
    connection_kwargs: dict[str, Any],
    output: Path,
) -> dict[str, Any]:
    """Refresh the external pipeline partition in one read-only transaction."""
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
