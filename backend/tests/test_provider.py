from app.adapters.demo import ISIN
from app.adapters.provider import Replay
from app.config import EVENT


def test_provider():
    p = Replay()
    assert {x.exchange for x in p.listings(EVENT)} == {"BSE", "NSE"}
    for interval in ["1m", "5m", "15m", "30m", "1H", "1D"]:
        (q,) = p.history(ISIN, "NSE", interval, EVENT, EVENT)
        assert q.data_status == "DEMO" and q.received_timestamp > q.source_timestamp
    assert not p.announcements(EVENT) and not p.actions(EVENT)
