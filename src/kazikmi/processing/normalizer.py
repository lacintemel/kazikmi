"""
Brand/Model/Package normalization.

Resolves raw title strings to canonical (brand_id, model_id, package_id)
references. Handles multi-word brands, typos via fuzzy matching, and
common aliases.

This is the MOST CRITICAL component for data quality — everything
downstream (ML features, recommendations) depends on correct grouping.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import structlog
from rapidfuzz import fuzz, process

from kazikmi.config import get_settings

logger = structlog.get_logger()


@dataclass
class NormalizedVehicle:
    """Result of vehicle normalization."""

    brand_name: str | None = None
    brand_id: int | None = None
    model_name: str | None = None
    model_id: int | None = None
    package_name: str | None = None
    package_id: int | None = None
    confidence: float = 0.0  # 0–1 indicating match confidence
    method: str = ""         # "exact", "alias", "fuzzy", "unresolved"


@dataclass
class BrandEntry:
    """A canonical brand with aliases for matching."""

    id: int
    name: str
    aliases: list[str] = field(default_factory=list)
    # All names (canonical + aliases) sorted by length desc for longest-match-first
    all_names: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.all_names = sorted(
            [self.name] + self.aliases,
            key=len,
            reverse=True,  # Longest first: "Mercedes-Benz" before "Mercedes"
        )


@dataclass
class ModelEntry:
    """A canonical model for matching."""

    id: int
    brand_id: int
    name: str
    segment: str


class VehicleNormalizer:
    """
    Resolves raw listing titles to canonical brand/model/package references.

    Resolution strategy (executed in order):
    1. Exact match against known brand + model combinations
    2. Alias lookup for common abbreviations ("Merc" → "Mercedes-Benz")
    3. Fuzzy match (rapidfuzz, threshold >= 85) for typos
    4. Log unresolvable titles for manual review

    Multi-word brand handling:
    - Brands sorted by name length descending
    - "Land Rover Discovery" matches "Land Rover" before "Land"
    """

    def __init__(
        self,
        brands: list[BrandEntry] | None = None,
        models: list[ModelEntry] | None = None,
    ) -> None:
        # Load from DB or from JSON seed data
        self.brands = brands or []
        self.models = models or []

        # Build lookup indexes
        self._brand_by_name: dict[str, BrandEntry] = {}
        self._brand_by_id: dict[int, BrandEntry] = {}
        self._models_by_brand: dict[int, list[ModelEntry]] = {}
        self._all_model_names: dict[int, list[str]] = {}  # brand_id → [model_names]

        self._build_indexes()

    def _build_indexes(self) -> None:
        """Build fast lookup structures from brand/model lists."""
        for brand in self.brands:
            self._brand_by_id[brand.id] = brand
            for name in brand.all_names:
                self._brand_by_name[name.lower()] = brand

        for model in self.models:
            self._models_by_brand.setdefault(model.brand_id, []).append(model)
            self._all_model_names.setdefault(model.brand_id, []).append(model.name)

    def normalize(self, raw_title: str) -> NormalizedVehicle:
        """
        Resolve a raw listing title to canonical vehicle references.

        Args:
            raw_title: The full listing title, e.g. "BMW 3 Serisi 320i Sport Line 2021"

        Returns:
            NormalizedVehicle with resolved references and confidence score.
        """
        title_lower = raw_title.lower().strip()
        result = NormalizedVehicle()

        # Step 1: Match brand (longest-match-first)
        brand = self._match_brand(title_lower)
        if brand is None:
            logger.warning("normalizer.brand_unresolved", raw_title=raw_title)
            result.method = "unresolved"
            return result

        result.brand_name = brand.name
        result.brand_id = brand.id

        # Step 2: Extract model from remainder
        remainder = self._remove_brand(title_lower, brand)
        model = self._match_model(brand.id, remainder)

        if model:
            result.model_name = model.name
            result.model_id = model.id
            result.confidence = 0.9

            # Step 3: Package is whatever's left after brand + model
            package_remainder = remainder.replace(model.name.lower(), "").strip()
            if package_remainder and len(package_remainder) > 2:
                result.package_name = package_remainder.title()
                result.confidence = 0.95

            result.method = "exact"
        else:
            # Try fuzzy model matching
            fuzzy_model = self._fuzzy_match_model(brand.id, remainder)
            if fuzzy_model:
                result.model_name = fuzzy_model.name
                result.model_id = fuzzy_model.id
                result.confidence = 0.7
                result.method = "fuzzy"
            else:
                result.confidence = 0.4
                result.method = "brand_only"
                logger.info(
                    "normalizer.model_unresolved",
                    brand=brand.name,
                    remainder=remainder,
                )

        return result

    def _match_brand(self, title_lower: str) -> BrandEntry | None:
        """
        Match brand by exact or alias lookup.

        Checks all known names for each brand, longest first.
        "Land Rover Discovery" → matches "Land Rover" (not "Land").
        """
        # Sort all brands by longest name first (across all names)
        for brand in sorted(self.brands, key=lambda b: max(len(n) for n in b.all_names), reverse=True):
            for name in brand.all_names:
                # Check if title starts with this brand name
                if title_lower.startswith(name.lower()):
                    return brand
                # Check if brand name appears anywhere
                if f" {name.lower()} " in f" {title_lower} ":
                    return brand

        # Fallback: fuzzy brand matching
        all_brand_names = list(self._brand_by_name.keys())
        if all_brand_names:
            # Try matching first 1-3 words
            for n_words in [3, 2, 1]:
                candidate = " ".join(title_lower.split()[:n_words])
                result = process.extractOne(
                    candidate,
                    all_brand_names,
                    scorer=fuzz.ratio,
                    score_cutoff=85,
                )
                if result:
                    return self._brand_by_name[result[0]]

        return None

    def _remove_brand(self, title_lower: str, brand: BrandEntry) -> str:
        """Remove the matched brand name from the title."""
        for name in brand.all_names:
            name_lower = name.lower()
            if title_lower.startswith(name_lower):
                return title_lower[len(name_lower):].strip()
            title_lower = title_lower.replace(name_lower, "").strip()
        return title_lower

    def _match_model(self, brand_id: int, remainder: str) -> ModelEntry | None:
        """Exact match model from the remaining title text."""
        models = self._models_by_brand.get(brand_id, [])
        remainder_lower = remainder.lower()

        # Try longest model name first
        for model in sorted(models, key=lambda m: len(m.name), reverse=True):
            if remainder_lower.startswith(model.name.lower()):
                return model

        return None

    def _fuzzy_match_model(self, brand_id: int, remainder: str) -> ModelEntry | None:
        """Fuzzy match model using rapidfuzz."""
        model_names = self._all_model_names.get(brand_id, [])
        if not model_names:
            return None

        # Try matching first 1-3 words of remainder
        for n_words in [3, 2, 1]:
            candidate = " ".join(remainder.split()[:n_words])
            if not candidate:
                continue

            result = process.extractOne(
                candidate,
                model_names,
                scorer=fuzz.ratio,
                score_cutoff=80,
            )
            if result:
                matched_name = result[0]
                models = self._models_by_brand.get(brand_id, [])
                return next((m for m in models if m.name == matched_name), None)

        return None

    @classmethod
    def from_json(cls, brands_path: Path | None = None) -> "VehicleNormalizer":
        """
        Create a VehicleNormalizer from JSON seed data files.

        Used before the database is populated. After DB migration,
        load from database instead.
        """
        settings = get_settings()
        brands_path = brands_path or settings.data_dir / "brand_aliases.json"

        brands: list[BrandEntry] = []
        models: list[ModelEntry] = []
        if brands_path.exists():
            with open(brands_path) as f:
                alias_data = json.load(f)

            for idx, (brand_name, aliases) in enumerate(alias_data.items(), start=1):
                brands.append(BrandEntry(id=idx, name=brand_name, aliases=aliases))

        segment_path = settings.data_dir / "segment_mapping.json"
        if segment_path.exists():
            with open(segment_path) as f:
                segment_data = json.load(f)

            brand_ids = {brand.name.casefold(): brand.id for brand in brands}
            seen: set[tuple[int, str]] = set()
            for segment, details in segment_data.get("segments", {}).items():
                for entry in details.get("models", []):
                    if ":" not in entry:
                        continue
                    brand_name, model_name = entry.split(":", 1)
                    brand_id = brand_ids.get(brand_name.casefold())
                    key = (brand_id or 0, model_name.casefold())
                    if not brand_id or key in seen:
                        continue
                    seen.add(key)
                    models.append(
                        ModelEntry(
                            id=len(models) + 1,
                            brand_id=brand_id,
                            name=model_name,
                            segment=segment,
                        )
                    )

        return cls(brands=brands, models=models)
