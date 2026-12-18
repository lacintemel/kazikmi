#!/usr/bin/env python3
"""Import trusted rows from the standalone kazikmi-data-pipeline database."""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import psycopg
from psycopg.conninfo import conninfo_to_dict

from kazikmi.config import get_settings
from kazikmi.processing.external_pipeline import import_pipeline_database


def _connection_kwargs(args: argparse.Namespace) -> dict[str, object]:
    if args.database_url:
        params = conninfo_to_dict(args.database_url)
        if sys.platform == "darwin" and params.get("host") == "host.docker.internal":
            params["host"] = "127.0.0.1"
        return params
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


def watch_database(params, output, minutes):
    """Refresh on start and after changes. Keep serving the last good file on errors."""
    previous = None
    while True:
        try:
            with psycopg.connect(**{"connect_timeout": 10, **params}) as conn:
                conn.execute("SET TRANSACTION READ ONLY")
                stamp = conn.execute("""
                    SELECT (SELECT count(*) FROM public.listings),
                           (SELECT max(id) FROM public.listings),
                           (SELECT max(id) FROM public.price_snapshots),
                           (SELECT max(seen_at) FROM public.price_snapshots),
                           (SELECT sum(n_tup_ins+n_tup_upd+n_tup_del) FROM pg_stat_user_tables
                            WHERE schemaname='public' AND relname IN ('listings', 'price_snapshots', 'staging_listings'))
                """).fetchone()
            if stamp != previous or not output.exists():
                report = import_pipeline_database(params, output)
                print("İlan aktarımı tamamlandı", report["eligible_rows"], flush=True)
                previous = stamp
        except Exception as error:
            print(
                "İlan aktarımı başarısız, tekrar denenecek",
                type(error).__name__,
                flush=True,
            )
        time.sleep(minutes * 60)


def main() -> None:
    settings = get_settings().reference_data
    pipeline_settings = get_settings().pipeline
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--database-url",
        default=pipeline_settings.connection_kwargs().get("conninfo")
        if pipeline_settings.configured
        else None,
    )
    parser.add_argument("--host", default=pipeline_settings.db_host or "localhost")
    parser.add_argument("--port", type=int, default=pipeline_settings.db_port)
    parser.add_argument("--database", default=pipeline_settings.db_name)
    parser.add_argument("--user", default=pipeline_settings.db_user)
    parser.add_argument(
        "--password",
        default=(
            pipeline_settings.db_password.get_secret_value()
            if pipeline_settings.db_password
            else None
        ),
    )
    parser.add_argument(
        "--output", type=Path, default=settings.external_output
    )
    parser.add_argument("--watch", action="store_true")
    args = parser.parse_args()
    if args.watch:
        if pipeline_settings.configured and pipeline_settings.sync_enabled:
            watch_database(
                _connection_kwargs(args),
                args.output,
                pipeline_settings.sync_interval_minutes,
            )
        return
    try:
        report = import_pipeline_database(_connection_kwargs(args), args.output)
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
