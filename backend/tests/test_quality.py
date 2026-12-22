from datetime import timedelta

import pytest
from fastapi import HTTPException

from app.adapters.demo import ISIN
from app.adapters.provider import Action, Replay
from app.config import EVENT, RECEIVED
from app.services.quality import adjusted, ingest, retrieve, valid_isin


def test_ingest():
    assert valid_isin("INE002A01018") and not valid_isin("INE002A01019")
    (q,) = Replay().history(ISIN, "NSE", "1m", EVENT, EVENT)
    cache = {}
    for _ in range(2):
        ingest(cache, [q], [EVENT], RECEIVED, 60)
    assert len(cache) == 1
    for rows, times, now in [
        ([q, q], [EVENT], RECEIVED),
        ([q], [], RECEIVED),
        ([q], [EVENT], EVENT + timedelta(days=1)),
    ]:
        with pytest.raises(HTTPException):
            ingest(cache, rows, times, now, 60)
    action = Action(
        **Replay().metadata(EVENT),
        kind="split",
        isin=ISIN,
        effective=RECEIVED,
        share_factor=2,
    )
    assert adjusted(q, action, RECEIVED).close == 50 and q.bar.close == 100


def test_retry():
    waits = []

    def fail():
        raise TimeoutError

    with pytest.raises(HTTPException):
        retrieve(fail, waits.append)
    assert waits == [0.25, 0.5, 1]
