from datetime import date
from decimal import Decimal

import pandas as pd
import pytest
import sqlalchemy as sa

from kazikmi.db.market_indices import projection_query
from kazikmi.ml.market_index import (
    Observation,
    Rate,
    calculate,
    observations,
    project,
    read_rates,
    read_segments,
)
from kazikmi.models.indices import current, history, indices, segments
from scripts.market_indices import run

CAR = ("BMW", "5 Serisi", 2025)
MAP = {CAR[:2]: "E"}
BASE = Observation(date(2025, 12, 1), 1_000_000, 5)
URL = "https://betam.bahcesehir.edu.tr/test"
JAN = Rate("E", date(2026, 1, 1), Decimal("2.5"), URL, date(2026, 2, 18))
FEB = Rate("E", date(2026, 2, 1), Decimal("-1"), URL, date(2026, 3, 15))
RATES = {(r.segment, r.period): r for r in [JAN, FEB]}


def test_projection_compounds_without_crossing_segments_or_gaps():
    row = project(CAR, "E", BASE, FEB.period, RATES)
    assert row and row["estimated_price"] == 1_014_750
    assert row["base_price"] == BASE.price
    assert len(row["steps"]) == 2
    assert not project(CAR, "D", BASE, FEB.period, RATES)
    assert not project(CAR, "E", BASE, FEB.period, {("E", FEB.period): FEB})
    assert not project(CAR, "E", Observation(BASE.period, 90, 2), JAN.period, RATES)
    assert not project(CAR, "E", BASE, BASE.period, RATES)


def test_retrospective_checks_keep_the_latest_observed_price_separate():
    frame = pd.DataFrame(
        [
            dict(
                data_origin="neon",
                brand=CAR[0],
                series=CAR[1],
                year=CAR[2],
                observed_at=day,
                price=price,
            )
            for day, price in [("2026-01-08", 1025000), ("2025-12-10", 1000000)]
            for _ in range(3)
        ]
    )
    groups = observations(frame)
    rows, comparison = calculate(groups, MAP, [JAN, FEB])
    assert rows[0]["base_price"] == 1025000
    assert rows[0]["estimated_price"] == 1014750
    assert comparison["pairs"] == 1 and comparison["indexed_mape_pct"] == 0
    assert comparison["unchanged_mape_pct"] > 0
    groups[CAR].append(Observation(FEB.period, 950000, 1))
    assert not calculate(groups, MAP, [JAN, FEB])[0]
    with pytest.raises(ValueError):
        observations(frame.assign(data_origin="estimate"))


def test_reject_invalid_rates_and_ambiguous_mappings(tmp_path):
    path = tmp_path / "input.csv"
    path.write_text("brand,series,segment\nBMW,5 Serisi,E\nBMW,5 Serisi,C\n")
    with pytest.raises(ValueError):
        read_segments(path)
    head = "segment,period,monthly_pct,source_url,published_on\n"
    valid = f"E,2026-01,2.5,{URL},2026-02-18\n"
    today = date(2026, 3, 1)
    path.write_text(head + valid)
    assert read_rates(path, today) == [JAN]
    for bad in (
        valid * 2,
        valid.replace("2.5", "NaN"),
        valid.replace("2.5", "-100"),
        valid.replace(URL, "https://example.org/test"),
        valid.replace("02-18", "03-02"),
        valid.replace("02-18", "01-28"),
    ):
        path.write_text(head + bad)
        with pytest.raises(ValueError):
            read_rates(path, today)


def test_preview_history_publish_idempotence_and_stale_baseline():
    engine = sa.create_engine("sqlite://")
    with engine.begin() as conn:
        for table in (indices, segments, history, current):
            table.create(conn)
        args = conn, {CAR: [BASE]}, MAP, [JAN, FEB]
        assert run(*args, apply=False, publish=False)["estimates"] == 1
        assert not conn.execute(indices.select()).all()
        run(*args, apply=True, publish=False)
        assert not conn.execute(current.select()).all()
        run(*args, apply=True, publish=True)
        run(*args, apply=True, publish=True)
        assert len(conn.execute(history.select()).all()) == 1
        baseline = dict(label="2025-12", count=5, price=BASE.price)
        detail = dict(latest="2025-12-10", months=[baseline])
        row = conn.execute(projection_query(*CAR, detail)).one()
        assert row.estimated_price == 1014750
        assert row.steps[0]["source_url"] == URL
        baseline["price"] += 1
        assert not conn.execute(projection_query(*CAR, detail)).all()
        detail["latest"] = "2026-02-01"
        assert projection_query(*CAR, detail) is None
        with pytest.raises(ValueError):
            run(conn, args[1], {CAR[:2]: "C"}, [], apply=True, publish=True)
