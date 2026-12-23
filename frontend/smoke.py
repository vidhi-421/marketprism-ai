"""Optional isolated browser smoke check of the built site. All requests are intercepted."""

from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright

root = Path(__file__).parent / "dist"


def respond(route):
    url = urlsplit(route.request.url)
    if url.hostname != "desk.test":
        return route.abort()
    path = url.path
    if not path.startswith("/v1/"):
        return route.fulfill(path=root / (path[1:] or "index.html"))
    if path == "/v1/securities":
        return route.fulfill(json={"data_status": "DEMO", "securities": [], "total": 0})
    if path == "/v1/desk/filters":
        return route.fulfill(
            json={
                "filters": {
                    "sector": [],
                    "industry": [],
                    "market_cap": [],
                    "liquidity": [],
                }
            }
        )
    if path == "/v1/desk/scanner":
        return route.fulfill(
            json={
                "data_status": "HISTORICAL",
                "results": [
                    {
                        "isin": "fixture",
                        "name": "Fixture",
                        "exchange": "NSE",
                        "listings": {"NSE": "TEST"},
                        "confidence": 0.7,
                        "trend": "up",
                        "source_timestamp": "2025-01-02",
                    }
                ],
                "total": 1,
            }
        )
    if path.endswith(("/analysis", "/backtest")):
        return route.fulfill(
            json={
                "data_status": "HISTORICAL",
                "source_timestamp": "2025-01-02",
                "indicators": {},
                "support_zone": [],
                "resistance_zone": [],
                "patterns": [],
                "forecasts": {},
                "trend": "sideways",
                "last_close": 10,
                "sample_size": 60,
            }
        )
    return route.fulfill(
        json={"data_status": "UNAVAILABLE", "items": [], "abstained": True}
    )


if __name__ == "__main__":
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge", headless=True)
        page = browser.new_page()
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.route("**/*", respond)
        page.set_default_timeout(5000)
        page.goto("https://desk.test/")
        page.get_by_text("DEMO", exact=False).first.wait_for()
        page.locator("#token").fill("fixture")
        page.get_by_text("Connect", exact=True).click()
        page.get_by_text("NSE TEST").click()
        page.get_by_text("Walk-forward results").wait_for()
        page.locator("[name=as_of]").fill("2025-01-02")
        page.get_by_text("Replay to date").click()
        page.get_by_text("Fixture · Historical replay").wait_for()
        page.set_viewport_size({"width": 375, "height": 800})
        assert page.evaluate("document.body.scrollWidth <= window.innerWidth")
        assert not errors, errors
        browser.close()
        print("Dashboard smoke test passed")
