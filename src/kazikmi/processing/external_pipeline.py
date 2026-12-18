"""Read the standalone data-pipeline database into the local sidecar."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import psycopg
from psycopg.rows import dict_row
from psycopg.conninfo import conninfo_to_dict

from kazikmi.config import NEON_MARKET_FILE
from kazikmi.processing.reference_sync import (
    external_pipeline_rows_to_reference,
    publish_reference_origin,
)

STAGING_CTE = """, latest_staging AS (
    SELECT DISTINCT ON (source, source_listing_id)
        source,
        source_listing_id,
        raw_payload ->> 'title' AS title
    FROM staging_listings
    ORDER BY source, source_listing_id, collected_at DESC, id DESC
)"""
STAGING_JOIN = """LEFT JOIN latest_staging ON
    latest_staging.source = listing.source
    AND latest_staging.source_listing_id = listing.source_listing_id
"""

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
){staging_cte}
SELECT
    listing.id,
    listing.brand,
    listing.model,
    to_jsonb(listing) ? 'series' AS has_series,
    NULLIF(btrim(to_jsonb(listing)->>'series'), '') AS series,
    to_jsonb(listing)->>'city' AS city,
    listing.trim,
    listing.year,
    listing.km,
    listing.fuel,
    listing.transmission,
    listing.body_type,
    listing.heavy_damage,
    listing.painted_parts,
    listing.changed_parts,
    {title} AS title,
    current_prices.price,
    current_prices.seen_at,
    previous_prices.price AS previous_price
FROM listings AS listing
JOIN current_prices ON current_prices.listing_id = listing.id
LEFT JOIN previous_prices ON previous_prices.listing_id = listing.id
{staging_join}
WHERE
    {active}
    AND listing.brand IS NOT NULL
    AND COALESCE(NULLIF(btrim(to_jsonb(listing)->>'series'), ''), NULLIF(btrim(listing.model), '')) IS NOT NULL
    AND upper(btrim(listing.brand)) <> 'UNKNOWN'
    AND listing.year BETWEEN 1970 AND 2100
    AND listing.km BETWEEN 0 AND 2000000
    AND current_prices.price BETWEEN 1 AND 100000000
ORDER BY listing.id
"""


def pipeline_query(*, staging: bool, active: bool) -> str:
    # The Neon export includes listings and snapshots only. All fragments
    # here are constants, never interpolated database or user values.
    return PIPELINE_QUERY.format(
        staging_cte=STAGING_CTE if staging else "",
        staging_join=STAGING_JOIN if staging else "",
        title="latest_staging.title" if staging else "NULL::text",
        active="listing.is_active IS TRUE" if active else "TRUE",
    )


def import_pipeline_database(
    connection_kwargs: dict[str, Any],
    output: Path,
) -> dict[str, Any]:
    """Refresh the external pipeline partition in one read-only transaction."""
    neon = output.name == NEON_MARKET_FILE
    if neon:
        params = conninfo_to_dict(**connection_kwargs)
        if not str(params.get("host") or "").lower().endswith(".neon.tech"):
            raise ValueError("Neon önbelleği için Neon bağlantısı gerekli")
    options: dict[str, Any] = {"connect_timeout": 12, **connection_kwargs}
    with psycopg.connect(**options, row_factory=dict_row) as connection:
        connection.execute("SET TRANSACTION READ ONLY")
        connection.execute("SET LOCAL search_path TO public")
        columns = connection.execute("""
            SELECT to_regclass('public.staging_listings') IS NOT NULL AS staging,
                   EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public'
                       AND table_name='listings' AND column_name='is_active') AS active
        """).fetchone()
        if columns is None:
            raise ValueError("Kaynak tablo yapısı doğrulanamadı")
        rows = connection.execute(pipeline_query(**columns)).fetchall()

    frame = external_pipeline_rows_to_reference(rows, structured=neon)
    if frame.empty:
        raise ValueError("Boş aktarım reddedildi, mevcut veri korundu")
    origin = "neon" if neon else "data_pipeline"
    frame["data_origin"] = origin
    publish_reference_origin(frame, output, origin=origin)
    return {
        "status": "completed",
        "eligible_rows": len(frame),
        "source_brand_labels": int(frame["brand"].nunique()),
        "rows_without_series": int(frame["series_unknown"].sum()),
        "rows_with_price_history": int(frame["previous_price"].notna().sum()),
        "reference_periods": sorted(
            frame["reference_period"].dropna().astype(str).unique().tolist()
        ),
        "output": str(output.resolve()),
    }
