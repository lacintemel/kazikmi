"""Derive vehicle variant and trim levels from catalog labels."""

from __future__ import annotations

import re
from typing import NamedTuple

UNSPECIFIED_VARIANT = "Motor seçeneği belirtilmemiş"

# Package-family starters seen across the maintained Turkish vehicle catalog.
# The first occurrence separates the engine/model variant from the equipment
# package while preserving the source spelling shown to users.
TRIM_STARTERS = frozenset(
    {
        "50th",
        "active",
        "actual",
        "advanced",
        "allure",
        "amg",
        "amg+",
        "ambition",
        "avantgarde",
        "base",
        "business",
        "cabrio",
        "comfort",
        "comfortline",
        "c-edition",
        "classic",
        "competition",
        "coupe",
        "cross",
        "cs",
        "design",
        "dream",
        "dynamic",
        "easy",
        "edition",
        "elegance",
        "elite",
        "emotion",
        "esprit",
        "exclusive",
        "executive",
        "feel",
        "fascination",
        "flame",
        "gt",
        "gran",
        "highline",
        "icon",
        "innovation",
        "joy",
        "life",
        "limited",
        "lodge",
        "loft",
        "lounge",
        "luxury",
        "m",
        "mirror",
        "modern",
        "opening",
        "panoramic",
        "passion",
        "pop",
        "popstar",
        "premium",
        "prestige",
        "prime",
        "pure",
        "progressive",
        "rockstar",
        "selection",
        "s-design",
        "shine",
        "special",
        "sport",
        "start",
        "standart",
        "street",
        "style",
        "stil",
        "techno",
        "titanium",
        "touch",
        "touring",
        "trend",
        "trendline",
        "urban",
        "vision",
    }
)

BMW_PACKAGE_ONLY_SERIES = frozenset(
    {
        "50th year m edition",
        "modern line",
        "pure",
        "sport line",
        "standart",
    }
)

MASERATI_SERIES = {
    "cambiocorsa": "Cambiocorsa",
    "ghibli": "Ghibli",
    "grancabrio": "GranCabrio",
    "grancabrio e": "GranCabrio E",
    "granturismo": "GranTurismo",
    "granturismo e": "GranTurismo E",
    "mc20": "MC20",
    "quattroporte": "Quattroporte",
    "spyder": "Spyder",
}
MERCEDES_SERIES_CODES = (
    "MAYBACH S",
    "AMG GT",
    "CLA",
    "CLC",
    "CLE",
    "CLK",
    "CLS",
    "EQE",
    "EQS",
    "GLA",
    "GLB",
    "GLC",
    "GLE",
    "GLK",
    "GLS",
    "SLC",
    "SLK",
    "ML",
    "SL",
    "CL",
    "A",
    "B",
    "C",
    "E",
    "G",
    "R",
    "S",
    "V",
    "X",
)
MERCEDES_LETTER_SERIES = frozenset({"A", "B", "C", "E", "G", "R", "S", "V", "X"})
UNSPECIFIED_SERIES = "Serisi belirtilmemiş"


class VehicleCatalogLevel(NamedTuple):
    variant: str
    package: str | None


class VehicleCatalogEntry(NamedTuple):
    series: str
    variant: str
    package: str | None


def _clean_text(value: object) -> str | None:
    if value is None:
        return None
    text = " ".join(str(value).strip().split())
    if not text or text.casefold() in {"nan", "<na>", "none"}:
        return None
    return text


def normalize_vehicle_brand(value: object) -> str | None:
    """Collapse source spelling variants into one user-facing brand label."""
    text = _clean_text(value)
    if text is None:
        return None
    compact = re.sub(r"[\s-]+", "", text).casefold()
    if compact == "mercedesbenz":
        return "Mercedes-Benz"
    if compact == "maserati":
        return "Maserati"
    return text


def _canonicalize_bmw_variant(value: str) -> str:
    electric = re.fullmatch(
        r"i(\d+)\s+(edrive|xdrive)\s*(\d+)",
        value,
        flags=re.IGNORECASE,
    )
    if electric:
        drive = "eDrive" if electric.group(2).casefold() == "edrive" else "xDrive"
        return f"i{electric.group(1)} {drive}{electric.group(3)}"

    electric_m = re.fullmatch(
        r"i(\d+)\s+m(\d+)(?:\s+xdrive)?",
        value,
        flags=re.IGNORECASE,
    )
    if electric_m:
        suffix = " xDrive" if value.casefold().endswith("xdrive") else ""
        return f"i{electric_m.group(1)} M{electric_m.group(2)}{suffix}"

    electric_model = re.fullmatch(r"i(\d+)", value, flags=re.IGNORECASE)
    if electric_model:
        return f"i{electric_model.group(1)}"
    return value


def _mercedes_series_code(value: str, *, allow_numeric: bool = False) -> str | None:
    normalized = value.upper().replace("İ", "I").replace("-", " ")
    for code in MERCEDES_SERIES_CODES:
        escaped = re.escape(code).replace(r"\ ", r"\s+")
        if re.match(rf"^{escaped}(?=\s*\d|\s+SERISI\s*$|\s*$)", normalized):
            return code
    if allow_numeric:
        numeric = re.match(
            r"^(190|200|230|240|250|260|280|300|320|500|560)(?=\s|$)",
            normalized,
        )
        return numeric.group(1) if numeric else None
    return None


def _mercedes_series_from_context(value: str | None) -> str | None:
    if value is None:
        return None
    normalized = (
        value.upper().replace("İ", "I").replace("-", " ").replace("+", " ")
    )
    for code in MERCEDES_SERIES_CODES:
        escaped = re.escape(code).replace(r"\ ", r"\s+")
        if re.search(rf"(?<![A-Z0-9]){escaped}(?=\s*\d|\s+AMG|\b)", normalized):
            return code
    return None


def _mercedes_series_label(code: str) -> str:
    if code in MERCEDES_LETTER_SERIES or code.isdigit():
        return f"{code} Serisi"
    return code.title() if code == "MAYBACH S" else code


def normalize_vehicle_series_query(brand: object, series: object) -> str | None:
    """Map legacy series selections to the current user-facing catalog label."""
    series_text = _clean_text(series)
    if series_text is None:
        return None
    canonical_brand = normalize_vehicle_brand(brand)
    if canonical_brand != "Mercedes-Benz":
        return series_text

    code = _mercedes_series_code(series_text, allow_numeric=True)
    if code is None:
        return series_text
    normalized = series_text.upper().replace("İ", "I").replace("-", " ")
    canonical_label = _mercedes_series_label(code)
    if normalized.strip() in {code, canonical_label.upper().replace("İ", "I")}:
        return canonical_label
    return series_text


def _mercedes_variant_from_context(value: str | None, series_code: str) -> str | None:
    if value is None:
        return None
    normalized = re.sub(
        r"[^A-Z0-9]+",
        " ",
        value.upper().replace("İ", "I"),
    ).strip()
    escaped = re.escape(series_code).replace(r"\ ", r"\s+")
    match = re.search(
        rf"(?<![A-Z0-9]){escaped}\s*(\d{{2,3}})(?:\s*(D|CDI|CGI))?\b",
        normalized,
    )
    if match is None:
        return None
    suffix = f" {match.group(2)}" if match.group(2) else ""
    return f"{series_code} {match.group(1)}{suffix}"


def _collapse_repeated_mercedes_variant(value: str) -> str:
    tokens = value.split()
    midpoint = len(tokens) // 2
    if len(tokens) % 2 == 0 and [item.casefold() for item in tokens[:midpoint]] == [
        item.casefold() for item in tokens[midpoint:]
    ]:
        return " ".join(tokens[:midpoint])
    if len(tokens) >= 3 and tokens[1].isdigit() and tokens[2] == tokens[1]:
        return " ".join(tokens[:2] + tokens[3:])
    return value


def _normalize_mercedes_entry(
    source_series: str,
    source_package: str | None,
    explicit_variant: str | None,
    title: str | None,
) -> VehicleCatalogEntry:
    descriptor = source_package or source_series
    series_code = _mercedes_series_code(descriptor) or _mercedes_series_code(source_series)
    if series_code is None:
        series_code = _mercedes_series_from_context(title)
    if series_code is None and re.fullmatch(
        r"190|200|230|240|250|260|280|300|320|500|560",
        source_series,
        flags=re.IGNORECASE,
    ):
        series_code = _mercedes_series_code(source_series, allow_numeric=True)

    context_variant = (
        _mercedes_variant_from_context(title, series_code) if series_code else None
    )

    if source_package and series_code:
        package_code = _mercedes_series_code(source_package)
        if package_code is None:
            source_code = _mercedes_series_code(source_series)
            if series_code.isdigit() and re.match(
                rf"^{re.escape(series_code)}(?:\s|$)",
                source_package,
                flags=re.IGNORECASE,
            ):
                descriptor = source_package
            elif source_variant := _mercedes_variant_from_context(
                source_series, series_code
            ):
                descriptor = f"{source_variant} {source_package}"
            elif source_code:
                descriptor = f"{source_code} {source_package}"
            elif context_variant:
                descriptor = f"{context_variant} {source_package}"
            elif not re.match(r"^[A-Z]", source_package, flags=re.IGNORECASE):
                descriptor = f"{series_code} {source_package}"
    elif series_code and _mercedes_series_code(descriptor) is None:
        descriptor_levels = split_vehicle_package(descriptor)
        if descriptor_levels.variant == UNSPECIFIED_VARIANT and context_variant:
            descriptor = f"{context_variant} {descriptor}"
        else:
            descriptor = f"{series_code} {descriptor}"

    if explicit_variant and explicit_variant != UNSPECIFIED_VARIANT:
        levels = VehicleCatalogLevel(explicit_variant, source_package)
    else:
        levels = split_vehicle_package(descriptor)
    levels = VehicleCatalogLevel(
        _collapse_repeated_mercedes_variant(levels.variant),
        levels.package,
    )
    return VehicleCatalogEntry(
        _mercedes_series_label(series_code) if series_code else UNSPECIFIED_SERIES,
        levels.variant,
        levels.package,
    )


def split_vehicle_package(value: object) -> VehicleCatalogLevel:
    """Split a combined source label into variant and equipment package."""
    text = _clean_text(value)
    if text is None:
        return VehicleCatalogLevel(UNSPECIFIED_VARIANT, None)

    tokens = text.split()
    split_index = next(
        (
            index
            for index, token in enumerate(tokens)
            if token.casefold() in TRIM_STARTERS
        ),
        None,
    )
    if split_index is None:
        return VehicleCatalogLevel(text, None)
    if split_index == 0:
        return VehicleCatalogLevel(UNSPECIFIED_VARIANT, text)
    return VehicleCatalogLevel(
        " ".join(tokens[:split_index]),
        " ".join(tokens[split_index:]),
    )


def normalize_vehicle_catalog_entry(
    brand: object,
    series: object,
    package: object,
    *,
    variant: object = None,
    title: object = None,
) -> VehicleCatalogEntry | None:
    """Canonicalize known source hierarchy mistakes without inventing data."""
    brand_text = _clean_text(brand)
    series_text = _clean_text(series)
    if brand_text is None or series_text is None:
        return None

    canonical_brand = normalize_vehicle_brand(brand_text) or brand_text
    normalized_brand = canonical_brand.casefold()
    normalized_series = series_text.casefold()
    if normalized_brand == "bmw":
        if normalized_series in BMW_PACKAGE_ONLY_SERIES:
            return None
        family_match = re.fullmatch(r"([miz])\s*\d+", normalized_series)
        if family_match:
            series_text = {
                "i": "i Serisi",
                "m": "M Serisi",
                "z": "Z Serisi",
            }[family_match.group(1)]

    if normalized_brand == "maserati":
        if normalized_series == "4 serisi":
            return None
        series_text = MASERATI_SERIES.get(normalized_series, series_text)

    explicit_variant = _clean_text(variant)
    package_text = _clean_text(package)
    if normalized_brand == "mercedes-benz":
        return _normalize_mercedes_entry(
            series_text,
            package_text,
            explicit_variant,
            _clean_text(title),
        )

    if explicit_variant is not None:
        if normalized_brand == "bmw":
            explicit_variant = _canonicalize_bmw_variant(explicit_variant)
        return VehicleCatalogEntry(series_text, explicit_variant, package_text)

    levels = split_vehicle_package(package_text)
    if normalized_brand == "maserati" and levels.variant == UNSPECIFIED_VARIANT:
        levels = VehicleCatalogLevel(package_text or UNSPECIFIED_VARIANT, None)
    derived_variant = levels.variant
    if normalized_brand == "bmw":
        derived_variant = _canonicalize_bmw_variant(derived_variant)
    return VehicleCatalogEntry(series_text, derived_variant, levels.package)
