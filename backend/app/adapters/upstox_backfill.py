"""Read-only HistoricalBackfillProvider for final-stage Upstox activation.

DISABLED BY DEFAULT. Makes zero live network requests unless the operator
explicitly sets UPSTOX_BACKFILL_ENABLED=true, UPSTOX_ANALYTICS_TOKEN, and a
non-empty license_reference. Never used during pre-Upstox engineering phases.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from os import getenv
from pathlib import Path
from time import monotonic, sleep

from app.adapters import upstox
from app.adapters.exchanges import IST, today
from app.adapters.provider import Action, Quote
from app.models.bar import Bar, Exchange
from app.services.history_pipeline import validate_calendar

UPSTOX_NOT_PROVIDED = (
    "Verified corporate-action adjustment factors with KNOWN_ON dates",
    "Audited quarterly/annual financial statements & filings",
    "Historical delisted/suspended equity universes (survivorship control)",
    "Authorized sector & benchmark index histories (separate licensing)",
    "AMFI mutual-fund scheme master and historical NAV series",
    "Licensed Indian macroeconomic time series (RBI DBIE attribution)",
)


def plan_backfill_chunks(
    start: date,
    end: date,
    *,
    max_days: int = 365,
    resume_after: date | None = None,
) -> list[tuple[date, date]]:
    """Split [start, end] into non-overlapping inclusive chunks <= max_days."""
    if start > end or max_days < 1:
        raise ValueError("Invalid backfill date range or max_days")
    cursor = max(start, resume_after + timedelta(days=1)) if resume_after else start
    chunks: list[tuple[date, date]] = []
    while cursor <= end:
        chunk_end = min(end, cursor + timedelta(days=max_days - 1))
        chunks.append((cursor, chunk_end))
        cursor = chunk_end + timedelta(days=1)
    return chunks


@dataclass
class UpstoxBackfillAdapter:
    """Mock-testable backfill adapter satisfying HistoricalBackfillProvider."""

    license_reference: str = ""
    max_days_per_request: int = 365
    requests_per_second: float = 2.0
    max_retries: int = 3
    fetcher: Callable[[str, Exchange, date, date], list[Quote]] | None = None
    wait: Callable[[float], None] = sleep
    clock: Callable[[], float] = monotonic
    _last_call: float | None = field(default=None, init=False, repr=False)

    def _enabled(self) -> bool:
        return (
            getenv("UPSTOX_BACKFILL_ENABLED", "").strip().lower() == "true"
            and bool(getenv("UPSTOX_ANALYTICS_TOKEN", "").strip())
            and bool(self.license_reference.strip())
        )

    def entitled(self, dataset: str) -> bool:
        allowed = {"daily_eod", "instruments"}
        return dataset in allowed and self._enabled()

    def _throttle(self) -> None:
        if self.requests_per_second <= 0:
            return
        min_gap = 1.0 / self.requests_per_second
        if self._last_call is not None:
            elapsed = self.clock() - self._last_call
            if elapsed < min_gap:
                self.wait(min_gap - elapsed)
        self._last_call = self.clock()

    def fetch_daily_chunk(
        self,
        isin: str,
        exchange: Exchange,
        start: datetime,
        end: datetime,
    ) -> list[Quote]:
        if self.fetcher is None:
            if not self.entitled("daily_eod"):
                raise PermissionError(
                    "Upstox backfill is disabled until authorized credentials and license_reference are configured."
                )
            if end.date() >= today():
                raise ValueError("Completed sessions only")
        if not self.license_reference.strip():
            raise PermissionError("license_reference required")
        span = (end.date() - start.date()).days + 1
        if span <= 0 or span > self.max_days_per_request:
            raise ValueError(f"Chunk exceeds {self.max_days_per_request} days")

        last_err: Exception | None = None
        for attempt in range(max(1, self.max_retries)):
            self._throttle()
            try:
                if self.fetcher is not None:
                    return self.fetcher(isin, exchange, start.date(), end.date())
                result = upstox.read(
                    exchange, isin, exchange + "_EQ|" + isin, start.date(), end.date()
                )
                rows = result.get("candles")
                received = result.get("received_timestamp")
                if (
                    result.get("data_status") != "HISTORICAL"
                    or not isinstance(rows, list)
                    or not rows
                    or not isinstance(received, datetime)
                ):
                    raise ValueError("Missing historical evidence")
                return [
                    Quote(
                        isin=isin,
                        exchange=exchange,
                        interval="1D",
                        bar=Bar.model_validate(row),
                        source="Upstox Analytics",
                        source_timestamp=row["timestamp"],
                        received_timestamp=received,
                        data_status="HISTORICAL",
                        disclaimer="Historical daily observations only.",
                    )
                    for row in rows
                ]
            except (TimeoutError, ConnectionError, OSError) as exc:
                last_err = exc
                if attempt + 1 >= max(1, self.max_retries):
                    raise
                self.wait(0.25 * 2**attempt)
        assert last_err is not None
        raise last_err

    def fetch_corporate_actions(
        self,
        isin: str,
        exchange: Exchange,
        start: datetime,
        end: datetime,
    ) -> list[Action]:
        # Upstox candle API does not supply verified KNOWN_ON corporate-action factors.
        return []

    def backfill_series(
        self,
        isin: str,
        exchange: Exchange,
        start: date,
        end: date,
        *,
        checkpoint_path: Path | None = None,
        expected_days: set[date] | None = None,
    ) -> dict:
        """Execute resumable, rate-limited chunk backfill with dedup & provenance."""
        scope = f"{exchange}:{isin}:{start}"
        state: dict = {"completed": {}, "last_day": None, "scope": scope}
        if checkpoint_path is not None and checkpoint_path.exists():
            state = json.loads(checkpoint_path.read_text(encoding="utf-8"))
        if state.get("scope") != scope or (
            state.get("last_day") and date.fromisoformat(state["last_day"]) > end
        ):
            raise ValueError("Incompatible checkpoint")
        # A partial download can answer diagnostic queries. A caller requiring
        # calendar validation must re-fetch rather than trust that checkpoint.
        calendar_key = (
            None
            if expected_days is None
            else hashlib.sha256(
                ",".join(map(str, sorted(expected_days))).encode()
            ).hexdigest()
        )
        if expected_days is not None and (
            state.get("calendar_key") != calendar_key or state.get("partial")
        ):
            state = {"completed": {}, "last_day": None, "scope": scope}
        state["calendar_key"] = calendar_key
        resume_after = (
            date.fromisoformat(state["last_day"]) if state.get("last_day") else None
        )
        chunks = plan_backfill_chunks(
            start, end, max_days=self.max_days_per_request, resume_after=resume_after
        )
        dedup: dict[date, Quote] = {}
        chunks_fetched = 0
        for c_start, c_end in chunks:
            key = f"{isin}:{exchange}:{c_start}:{c_end}"
            if key in state["completed"]:
                continue
            quotes = self.fetch_daily_chunk(
                isin,
                exchange,
                datetime.combine(c_start, datetime.min.time(), UTC),
                datetime.combine(c_end, datetime.min.time(), UTC),
            )
            chunks_fetched += 1
            for q in quotes:
                d = q.source_timestamp.astimezone(IST).date()
                if (
                    q.isin != isin
                    or q.exchange != exchange
                    or q.interval != "1D"
                    or not c_start <= d <= c_end
                    or q.bar.timestamp != q.source_timestamp
                    or q.data_status != "HISTORICAL"
                ):
                    raise ValueError("Invalid backfill evidence")
                if d in dedup and dedup[d].bar != q.bar:
                    raise ValueError(f"Conflicting duplicate bar for {isin} on {d}")
                dedup[d] = q
            if expected_days is not None and {
                d for d in expected_days if c_start <= d <= c_end
            } != {d for d in dedup if c_start <= d <= c_end}:
                state["partial"] = True
            state["completed"][key] = dict(rows=len(quotes))
            state["last_day"] = str(c_end)
            if checkpoint_path is not None:
                checkpoint_path.parent.mkdir(parents=True, exist_ok=True)
                tmp = checkpoint_path.with_suffix(".tmp")
                tmp.write_text(
                    json.dumps(state, indent=2, sort_keys=True), encoding="utf-8"
                )
                tmp.replace(checkpoint_path)

        ordered_days = sorted(dedup.keys())
        payload_digest = hashlib.sha256(
            json.dumps(
                [dedup[d].model_dump(mode="json") for d in ordered_days],
                sort_keys=True,
            ).encode()
        ).hexdigest()
        cal = validate_calendar(ordered_days, expected_days)
        return dict(
            isin=isin,
            exchange=exchange,
            license_reference=self.license_reference,
            chunks_fetched=chunks_fetched,
            incomplete=bool(
                state.get("partial")
                or expected_days is None
                or set(ordered_days) != expected_days
            ),
            rows=len(ordered_days),
            date_min=str(ordered_days[0]) if ordered_days else None,
            date_max=str(ordered_days[-1]) if ordered_days else None,
            sha256=payload_digest,
            calendar=cal,
            missing_upstream_datasets=list(UPSTOX_NOT_PROVIDED),
            quotes=[dedup[d] for d in ordered_days],
        )

    # Only dated daily price history is supported.
    def history(self, isin, exchange, interval, start, end):
        if interval != "1D":
            raise PermissionError("Intraday backfill remains disabled pre-Upstox.")
        return self.fetch_daily_chunk(isin, exchange, start, end)

    def listings(self, since):
        return []

    def announcements(self, since):
        return []

    def actions(self, since):
        return []
