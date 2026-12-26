"""Mock WhatsApp / Kapso transport. Live delivery is strictly disabled."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Protocol
from uuid import uuid4

CATEGORY_TEMPLATES = {
    "morning_summary": "morning_market_summary_v1",
    "evening_summary": "evening_market_summary_v1",
    "watchlist": "watchlist_event_v1",
    "news": "news_event_v1",
    "forecast_revision": "forecast_update_v1",
    "weekly_report": "weekly_research_report_v1",
    "monthly_summary": "monthly_financial_summary_v1",
}
APPROVED_TEMPLATES = frozenset(CATEGORY_TEMPLATES.values())


def mask_phone(phone: str | None) -> str:
    if not phone or len(phone) < 4:
        return "****"
    return "*" * max(4, len(phone) - 4) + phone[-4:]


class WhatsAppTransport(Protocol):
    live_enabled: bool

    def send_template(
        self,
        *,
        user_id: str,
        phone_e164: str,
        template: str,
        language: str,
        body: str,
        idempotency_key: str,
    ) -> dict: ...


@dataclass
class MockWhatsAppTransport:
    """In-memory mock transport for automated testing and dry-run previews."""

    live_enabled: bool = False
    fail_once_for: set[str] = field(default_factory=set)
    sent: list[dict] = field(default_factory=list)
    _failed_seen: set[str] = field(default_factory=set)

    def send_template(
        self,
        *,
        user_id: str,
        phone_e164: str,
        template: str,
        language: str,
        body: str,
        idempotency_key: str,
    ) -> dict:
        if self.live_enabled:
            raise RuntimeError("Live WhatsApp delivery is forbidden in Phase 3")
        if template not in APPROVED_TEMPLATES:
            raise ValueError(f"Unapproved template: {template}")
        if (
            idempotency_key in self.fail_once_for
            and idempotency_key not in self._failed_seen
        ):
            self._failed_seen.add(idempotency_key)
            raise ConnectionError("Simulated transient transport failure")
        receipt_id = f"mock-{uuid4()}"
        record = dict(
            receipt_id=receipt_id,
            user_id=user_id,
            recipient_masked=mask_phone(phone_e164),
            template=template,
            language=language,
            body=body,
            idempotency_key=idempotency_key,
            status="mock_sent",
            cost_inr=0.0,
            live_delivered=False,
            timestamp=datetime.now(UTC).isoformat(),
        )
        self.sent.append(record)
        return record
