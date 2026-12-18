"""Preview or apply verified monthly segment returns to the Neon catalog."""

import argparse
import json
from dataclasses import asdict
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import sqlalchemy as sa
from sqlalchemy.engine import Connection

from kazikmi.config import get_settings
from kazikmi.ml.market_index import (
    Rate,
    calculate,
    observations,
    read_rates,
    read_segments,
)
from kazikmi.ml.reference_market import load_reference_market
from kazikmi.models.indices import current, history, indices, segments


def run(
    conn: Connection,
    groups,
    mapping,
    incoming: list[Rate],
    *,
    apply: bool,
    publish: bool,
) -> dict:
    if publish and not apply:
        raise ValueError("Yayın için --apply gerekli")
    if apply and conn.dialect.name == "postgresql":
        conn.execute(sa.text("SELECT pg_advisory_xact_lock(87933142)"))
    existing = {
        (r.brand, r.series): r.segment for r in conn.execute(sa.select(segments))
    }
    stored = {
        (r.segment, r.period): Rate(**r)
        for r in conn.execute(sa.select(indices)).mappings()
    }
    new_segments, new_rates = [], []
    for key, segment in mapping.items():
        if key in existing and existing[key] != segment:
            raise ValueError(f"Farklı segment zaten kayıtlı: {key}")
        if key not in existing:
            new_segments.append(dict(brand=key[0], series=key[1], segment=segment))
    for rate in incoming:
        key_rate = rate.segment, rate.period
        if key_rate in stored and stored[key_rate] != rate:
            raise ValueError(f"Farklı oran veya kaynak zaten kayıtlı: {key_rate}")
        if key_rate not in stored:
            new_rates.append(asdict(rate))
            stored[key_rate] = rate
    all_segments = existing | mapping
    projections, comparison = calculate(groups, all_segments, list(stored.values()))
    if publish and not projections:
        raise ValueError("Yayınlanabilir tahmin yok")
    if apply:
        if new_segments:
            conn.execute(segments.insert(), new_segments)
        if new_rates:
            conn.execute(indices.insert(), new_rates)
        if projections:
            seen = set(
                conn.scalars(
                    sa.select(history.c.digest).where(
                        history.c.digest.in_([row["digest"] for row in projections])
                    )
                )
            )
            additions = [row for row in projections if row["digest"] not in seen]
            if additions:
                conn.execute(history.insert(), additions)
        if publish:
            # Only the derived pointers are replaced. The history is append-only.
            conn.execute(current.delete())
            conn.execute(
                current.insert(),
                [
                    {k: row[k] for k in ("brand", "series", "year", "digest")}
                    for row in projections
                ],
            )
    return dict(
        mode="publish" if publish else "apply" if apply else "preview",
        segments=len(all_segments),
        new_segments=len(new_segments),
        new_rates=len(new_rates),
        covered_listings=sum(
            v.count for k, rows in groups.items() if k[:2] in all_segments for v in rows
        ),
        rates=len(stored),
        estimates=len(projections),
        comparison=comparison,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--rates", type=Path, help="Verified monthly nominal changes, CSV"
    )
    parser.add_argument(
        "--segments", type=Path, default=Path("data/index_segments.csv")
    )
    parser.add_argument(
        "--apply", action="store_true", help="Store inputs and calculation history"
    )
    parser.add_argument(
        "--publish",
        action="store_true",
        help="Activate calculated estimates in vehicle details",
    )
    args = parser.parse_args()
    settings = get_settings()
    today: date = datetime.now(ZoneInfo("Europe/Istanbul")).date()
    incoming = read_rates(args.rates, today) if args.rates else []
    mapping = read_segments(args.segments)
    groups = observations(
        load_reference_market(str(settings.reference_data.path.resolve()))
    )
    if not groups:
        raise ValueError("Tarihli Neon ilanı yok")
    engine = sa.create_engine(
        settings.application_database_url, connect_args={"connect_timeout": 12}
    )
    try:
        with engine.begin() as conn:
            if not args.apply:
                conn.execute(sa.text("SET TRANSACTION READ ONLY"))
            if settings.database.isolated_schema:
                conn.execute(sa.text("SET LOCAL search_path TO kazikmi_app"))
            report = run(
                conn, groups, mapping, incoming, apply=args.apply, publish=args.publish
            )
    except sa.exc.SQLAlchemyError as error:
        raise SystemExit(
            f"Endeks işlemi tamamlanamadı: {type(error).__name__}"
        ) from None
    finally:
        engine.dispose()
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
