#!/usr/bin/env python3
"""Publish accumulated trusted pipeline listings for KazikMi analysis."""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path

from kazikmi.config import get_settings
from kazikmi.db import dispose_engine, get_session_factory
from kazikmi.ml.reference_market import pipeline_reference_path
from kazikmi.processing.reference_sync import sync_pipeline_reference


async def _run(output: Path, minimum_quality: float) -> dict[str, object]:
    factory = get_session_factory()
    try:
        async with factory() as session:
            return await sync_pipeline_reference(
                session,
                output,
                minimum_quality=minimum_quality,
            )
    finally:
        await dispose_engine()


def main() -> None:
    settings = get_settings().reference_data
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output", type=Path, default=pipeline_reference_path(settings.path)
    )
    parser.add_argument(
        "--minimum-quality",
        type=float,
        default=settings.pipeline_min_quality,
    )
    args = parser.parse_args()
    if not 0 <= args.minimum_quality <= 1:
        parser.error("--minimum-quality 0 ile 1 arasında olmalıdır")
    report = asyncio.run(_run(args.output, args.minimum_quality))
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
