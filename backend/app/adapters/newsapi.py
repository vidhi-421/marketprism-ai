"""Opt-in NewsAPI headlines. No persistence, redirects or authenticated user data."""

import json
import os
import time
from collections import deque
from datetime import UTC, datetime, timedelta
from threading import Lock

import httpx


def parse_articles(payload, received):
    articles = payload.get("articles") if isinstance(payload, dict) else None
    if (
        not isinstance(articles, list)
        or payload.get("status") != "ok"
        or len(articles) > 50
    ):
        raise ValueError("Invalid news response")
    items = []
    for article in articles:
        try:
            title = article["title"]
            publisher = article["source"]["name"]
            stamp = datetime.fromisoformat(article["publishedAt"])
            if (
                not isinstance(title, str)
                or not 1 <= len(title.strip()) <= 500
                or not isinstance(publisher, str)
                or not 1 <= len(publisher.strip()) <= 160
                or stamp.utcoffset() is None
                or stamp > received
            ):
                continue
            items.append(
                dict(
                    headline=title.strip(),
                    source=publisher.strip(),
                    published_at=stamp.astimezone(UTC),
                    received_at=received,
                )
            )
        except (KeyError, TypeError, ValueError, OverflowError):
            continue
    return items


class Headlines:
    """Single-process development budget shared by all users, including retries."""

    def __init__(self):
        self.lock = Lock()
        self.cache = {}
        self.attempts = deque()
        self.cooldown = 0.0

    def fetch(self, company):
        key = os.getenv("NEWS_API_KEY")
        if (
            not key
            or os.getenv("NEWS_API_ENABLED") != "true"
            or os.getenv("APP_ENV", "development") != "development"
        ):
            return [], "disabled"
        if not self.lock.acquire(blocking=False):
            return [], "busy"
        try:
            now = time.monotonic()
            self.cache = {k: v for k, v in self.cache.items() if v[0] > now}
            if company in self.cache:
                return self.cache[company][1], "cached"
            for attempt in range(2):
                now = time.monotonic()
                while self.attempts and self.attempts[0] <= now - 86400:
                    self.attempts.popleft()
                if (
                    now < self.cooldown
                    or len(self.attempts) >= 80
                    or sum(t > now - 60 for t in self.attempts) >= 5
                ):
                    return [], "rate_limited"
                self.attempts.append(now)
                try:
                    with httpx.Client(
                        timeout=4, trust_env=False, follow_redirects=False
                    ) as client:
                        with client.stream(
                            "GET",
                            "https://newsapi.org/v2/everything",
                            headers={"X-Api-Key": key},
                            params={
                                "q": f'"{company}"',
                                "searchIn": "title",
                                "language": "en",
                                "sortBy": "publishedAt",
                                "pageSize": 50,
                                "from": (datetime.now(UTC) - timedelta(days=7))
                                .date()
                                .isoformat(),
                            },
                        ) as r:
                            if r.status_code == 429:
                                delay = r.headers.get("retry-after", "")
                                self.cooldown = time.monotonic() + max(
                                    60,
                                    int(delay)
                                    if delay.isascii()
                                    and delay.isdigit()
                                    and len(delay) <= 9
                                    else 3600,
                                )
                                return [], "rate_limited"
                            if r.status_code == 200:
                                buf = bytearray()
                                for chunk in r.iter_bytes(chunk_size=8192):
                                    buf.extend(chunk)
                                    if len(buf) > 512 * 1024:
                                        return [], "invalid_response"
                                rows = parse_articles(
                                    json.loads(buf), datetime.now(UTC)
                                )
                                self.cache[company] = (time.monotonic() + 300, rows)
                                return rows, "fetched"
                            if r.status_code not in (500, 502, 503, 504):
                                return [], "unavailable"
                except (httpx.TimeoutException, httpx.NetworkError):
                    pass
                except (ValueError, httpx.HTTPError, RecursionError):
                    return [], "invalid_response"
                if attempt == 0:
                    time.sleep(0.25)
            return [], "unavailable"
        finally:
            self.lock.release()


headlines = Headlines()
