from kazikmi.ml.vehicle_catalog import (
    UNSPECIFIED_VARIANT,
    UNSPECIFIED_SERIES,
    normalize_vehicle_brand,
    normalize_vehicle_catalog_entry,
    normalize_vehicle_series_query,
    split_vehicle_package,
)


def test_splits_bmw_variant_and_package_levels():
    assert split_vehicle_package("520i M Sport") == ("520i", "M Sport")
    assert split_vehicle_package("520d Premium") == ("520d", "Premium")
    assert split_vehicle_package("525d xDrive Executive M Sport") == (
        "525d xDrive",
        "Executive M Sport",
    )
    assert split_vehicle_package("520i 50th Year M Edition") == (
        "520i",
        "50th Year M Edition",
    )
    assert split_vehicle_package("520i Modern Line") == ("520i", "Modern Line")
    assert split_vehicle_package("520d xDrive Pure") == ("520d xDrive", "Pure")


def test_splits_fiat_engine_and_equipment_levels():
    assert split_vehicle_package("1.4 Fire Easy Plus") == (
        "1.4 Fire",
        "Easy Plus",
    )
    assert split_vehicle_package("1.3 Multijet Urban") == (
        "1.3 Multijet",
        "Urban",
    )


def test_keeps_unknown_variant_explicit_instead_of_guessing():
    assert split_vehicle_package("Easy Plus") == (
        UNSPECIFIED_VARIANT,
        "Easy Plus",
    )


def test_moves_bmw_m_models_below_m_series():
    assert normalize_vehicle_catalog_entry("BMW", "M3", "M3 COMPETITION") == (
        "M Serisi",
        "M3",
        "COMPETITION",
    )
    assert normalize_vehicle_catalog_entry("BMW", "M5", "M5") == (
        "M Serisi",
        "M5",
        None,
    )


def test_moves_bmw_i_and_z_models_below_their_series():
    assert normalize_vehicle_catalog_entry("BMW", "I4", "I4 EDRIVE 40") == (
        "i Serisi",
        "i4 eDrive40",
        None,
    )
    assert normalize_vehicle_catalog_entry("BMW", "I3", "I3 LODGE") == (
        "i Serisi",
        "i3",
        "LODGE",
    )
    assert normalize_vehicle_catalog_entry("BMW", "Z4", "Z4 20I SDRIVE") == (
        "Z Serisi",
        "Z4 20I SDRIVE",
        None,
    )


def test_rejects_bmw_package_names_misclassified_as_series():
    assert normalize_vehicle_catalog_entry(
        "BMW", "50TH YEAR M EDITION", None
    ) is None
    assert normalize_vehicle_catalog_entry("BMW", "SPORT LINE", None) is None


def test_normalizes_maserati_marketplace_series():
    assert normalize_vehicle_catalog_entry("MASERATI", "GHIBLI", "3.0") == (
        "Ghibli",
        "3.0",
        None,
    )
    assert normalize_vehicle_catalog_entry("Maserati", "CAMBIOCORSA", "COUPE") == (
        "Cambiocorsa",
        "COUPE",
        None,
    )
    assert normalize_vehicle_catalog_entry("Maserati", "4 SERISI", "424") is None


def test_splits_mercedes_series_variant_and_package():
    assert normalize_vehicle_brand("Mercedes - Benz") == "Mercedes-Benz"
    assert normalize_vehicle_series_query("Mercedes - Benz", "C") == "C Serisi"
    assert normalize_vehicle_series_query("Mercedes-Benz", "200") == "200 Serisi"
    assert normalize_vehicle_catalog_entry(
        "MERCEDES-BENZ", "C 200 D AMG", None
    ) == ("C Serisi", "C 200 D", "AMG")
    assert normalize_vehicle_catalog_entry(
        "Mercedes-Benz", "E200D", "E 200 D EXCLUSIVE"
    ) == ("E Serisi", "E 200 D", "EXCLUSIVE")
    assert normalize_vehicle_catalog_entry(
        "Mercedes-Benz", "CLA 180", "180 D AMG"
    ) == ("CLA", "CLA 180 D", "AMG")
    assert normalize_vehicle_catalog_entry(
        "Mercedes-Benz", "C 180 AVANTGARDE", None
    ) == ("C Serisi", "C 180", "AVANTGARDE")


def test_uses_mercedes_title_only_when_source_series_is_missing():
    assert normalize_vehicle_catalog_entry(
        "Mercedes-Benz",
        "180 D AMG",
        None,
        title="2017 CLA 180 d AMG",
    ) == ("CLA", "CLA 180 D", "AMG")
    assert normalize_vehicle_catalog_entry(
        "Mercedes-Benz", "180 D AMG", None
    ) == (UNSPECIFIED_SERIES, "180 D", "AMG")
    assert normalize_vehicle_catalog_entry(
        "Mercedes-Benz", "200 AMG", None, title="CLA 200 AMG"
    ) == ("CLA", "CLA 200", "AMG")
    assert normalize_vehicle_catalog_entry(
        "Mercedes-Benz", "200 AMG", None
    ) == (UNSPECIFIED_SERIES, "200", "AMG")
    assert normalize_vehicle_catalog_entry("Mercedes-Benz", "200", "200 D") == (
        "200 Serisi",
        "200 D",
        None,
    )


def test_recovers_mercedes_variant_from_title_when_source_contains_only_trim():
    assert normalize_vehicle_catalog_entry(
        "Mercedes-Benz", "AMG", None, title="C180D AMG Line 9G-Tronic"
    ) == ("C Serisi", "C 180 D", "AMG")
    assert normalize_vehicle_catalog_entry(
        "Mercedes-Benz", "C300", "AMG", title="Mercedes C300 V6"
    ) == ("C Serisi", "C 300", "AMG")
    assert normalize_vehicle_catalog_entry(
        "Mercedes-Benz", "E", "E 200 200 D"
    ) == ("E Serisi", "E 200 D", None)
