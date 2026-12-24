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
    if path.endswith("/risk-guidance"):
        post = route.request.method == "POST"
        result = {
            "exchange": "NSE",
            "data_status": "HISTORICAL",
            "source_timestamp": "2025-01-02",
            "source": "Fixture",
            "horizon": "1D",
            "outcomes": 40,
            "confidence": 0.83,
            "english": "Example explanation",
            "hinglish": "Test explanation",
        }
        if "horizon=5D" in url.query:
            return route.fulfill(
                json={
                    **result,
                    "horizon": "5D",
                    "abstained": True,
                    "risk_level": "Insufficient evidence",
                    "kelly_message": "Kelly sizing unavailable: insufficient verified historical outcomes.",
                }
            )
        if post:
            assert route.request.post_data_json == {
                "exchange": "NSE",
                "capital": 100000,
                "allocation": 10000,
                "horizon": "1D",
                "sector_exposure": 0.2,
                "fraction": "half",
                "loss_budget": 0.01,
            }
            result["scenario"] = {
                "at_stop": {"loss_inr": 400, "decline": 0.04, "portfolio_loss": 0.004},
                "declines": [
                    {"decline": d, "loss_inr": 10000 * d, "portfolio_loss": d / 10}
                    for d in (0.01, 0.03, 0.05, 0.1)
                ],
                "sector_after": 0.3,
                "concentration_warning": True,
            }
        return route.fulfill(
            json={
                **result,
                "abstained": False,
                "risk_level": "Medium risk",
                "estimated_downside": 0.04,
                "reward_per_risk": 1,
                "stop_loss_reference": 96,
                "kelly": {
                    "allocation_max": 0.05,
                    "allocation_max_inr": 5000 if post else None,
                    "loss_budget": 0.01,
                },
                "evidence": {
                    "win_probability": 0.6,
                    "average_win": 0.04,
                    "average_loss": 0.02,
                },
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
        panel = page.locator("#risk")
        panel.get_by_text("Risk & Guidance").wait_for()
        panel.get_by_text("Medium risk").wait_for()
        probability = panel.get_by_label("Historical win probability")
        assert not probability.is_editable() and probability.input_value() == "60.0%"
        panel.get_by_label("Total capital").fill("100000")
        panel.get_by_label("Hypothetical allocation").fill("10000")
        panel.get_by_label("Existing same-sector").fill("20")
        panel.get_by_label("Kelly fraction").select_option("half")
        panel.get_by_text("Calculate impact").click()
        panel.get_by_text("Concentration warning", exact=False).wait_for()
        panel.get_by_text("₹400.00", exact=True).wait_for()
        panel.get_by_text("up to ₹5,000.00", exact=False).wait_for()
        page.set_viewport_size({"width": 375, "height": 800})
        assert panel.evaluate("n => n.scrollWidth <= n.clientWidth")
        panel.get_by_label("Forecast horizon").select_option("5D")
        panel.get_by_text(
            "Kelly sizing unavailable: insufficient verified historical outcomes."
        ).wait_for()
        assert not panel.get_by_label("Kelly fraction").is_visible()
        assert not panel.get_by_text("₹400.00").count()
        page.locator("[name=as_of]").fill("2025-01-02")
        page.get_by_text("Replay to date").click()
        page.get_by_text("Fixture · Historical replay").wait_for()
        page.set_viewport_size({"width": 375, "height": 800})
        assert page.evaluate("document.body.scrollWidth <= window.innerWidth")
        assert not errors, errors
        browser.close()
        print("Dashboard smoke test passed")
