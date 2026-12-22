from dataclasses import replace

from app.adapters.demo import ISIN, bars
from app.config import EVENT
from app.services.gate import Checks, gate
from app.services.history import daily


def test_gate():
    rows = daily(bars[ISIN, "NSE", "1D", EVENT])
    ok = Checks(True, True, 0.05, 0.01)
    assert gate(rows, ok)[0] == "VALIDATED"
    assert gate(rows, replace(ok, demo=True))[0] == "DEMO"
    assert gate(rows, replace(ok, provider_ok=False))[0] == "UNAVAILABLE"
    assert gate(rows, replace(ok, disagreement=0.5))[0] == "HIGH_UNCERTAINTY"
    for sample, check in [
        (rows[:2], ok),
        ([None] * 40, ok),
        (rows, replace(ok, model_ok=False)),
        (rows, replace(ok, calibration_error=None)),
        (rows[:-1] + [rows[-1].model_copy(update={"volume": 0})], ok),
    ]:
        assert gate(sample, check)[0] == "ABSTAINED"
