#!/usr/bin/env python3
"""Import trusted rows from the standalone kazikmi-data-pipeline database."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from kazikmi.config import get_settings
from kazikmi.ml.reference_market import pipeline_reference_path
from kazikmi.processing.external_pipeline import import_pipeline_database


def _connection_kwargs(args: argparse.Namespace) -> dict[str, object]:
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
def main() -> None:
    settings = get_settings().reference_data
    pipeline_settings = get_settings().pipeline
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--database-url",
        default=os.getenv("PIPELINE_DATABASE_URL"),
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
