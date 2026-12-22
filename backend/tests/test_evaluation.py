import pytest

from app.adapters.demo import ISIN, bars
from app.config import EVENT
from app.services.evaluation import split, walk
from app.services.history import daily


def test_walk():
    rows = daily(bars[ISIN, "NSE", "1D", EVENT])
    assert list(map(len, split(rows))) == [36, 12, 12]
    with pytest.raises(ValueError):
        split(rows[::-1])
    result = walk(rows, rows, rows, "IT", 2)
    assert len(result) == 3 and result[0]["directional_accuracy"] is None
    assert all(
        m["count"] == 11
        and m["rmse"] >= m["mae"]
        and 0 <= m["brier"] <= 1
        and 0 <= m["coverage"] <= 1
        and sum(b["count"] for b in m["calibration"]) == 11
        for m in result
    )
    validation = walk(rows, rows, rows, "IT", phase="validation")
    changed = rows[:-1] + [rows[-1].model_copy(update={"close": 1000})]
    assert validation == walk(changed, rows, rows, "IT", phase="validation")
    assert result == walk(rows, changed, changed, "IT", 2)
