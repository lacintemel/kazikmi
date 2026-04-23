"""
Vehicle segment mapping.

Maps brand:model pairs to market segments for cross-vehicle
recommendations. Loaded from JSON data and cached in memory.
"""

from __future__ import annotations

import json
from pathlib import Path

import structlog

from kazikmi.config import get_settings

logger = structlog.get_logger()

# In-memory cache
_segment_map: dict[str, str] = {}
_segment_data: dict = {}


def _load_segment_data() -> dict:
    """Load segment mapping from JSON file."""
    global _segment_data
    if _segment_data:
        return _segment_data

    settings = get_settings()
    path = settings.data_dir / "segment_mapping.json"

    if not path.exists():
        logger.warning("segment_map.file_not_found", path=str(path))
        return {}

    with open(path) as f:
        _segment_data = json.load(f)

    logger.info("segment_map.loaded", segments=len(_segment_data.get("segments", {})))
    return _segment_data


def _build_lookup() -> dict[str, str]:
    """Build brand:model → segment lookup dict."""
    global _segment_map
    if _segment_map:
        return _segment_map

    data = _load_segment_data()
    for segment_key, segment_info in data.get("segments", {}).items():
        for model_ref in segment_info.get("models", []):
            _segment_map[model_ref.lower()] = segment_key

    logger.info("segment_map.index_built", mappings=len(_segment_map))
    return _segment_map


def get_segment(brand_name: str | None, model_name: str | None) -> str | None:
    """
    Look up the segment for a brand:model pair.

    Args:
        brand_name: e.g., "BMW"
        model_name: e.g., "X5"

    Returns:
        Segment key (e.g., "suv_luxury") or None if not found.
    """
    if not brand_name or not model_name:
        return None

    lookup = _build_lookup()
    key = f"{brand_name}:{model_name}".lower()
    return lookup.get(key)


def get_segment_info(segment_key: str) -> dict | None:
    """Get full metadata for a segment."""
    data = _load_segment_data()
    return data.get("segments", {}).get(segment_key)


def get_all_segments() -> list[dict]:
    """Get all segments with their metadata."""
    data = _load_segment_data()
    return [
        {"key": k, **v}
        for k, v in data.get("segments", {}).items()
    ]


def get_competing_models(segment_key: str) -> list[str]:
    """Get all brand:model pairs in a segment."""
    info = get_segment_info(segment_key)
    return info.get("models", []) if info else []


def reload():
    """Force reload of segment data (e.g., after file update)."""
    global _segment_map, _segment_data
    _segment_map = {}
    _segment_data = {}
    _build_lookup()
