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
        return route.fulfill(
            json={
                "data_status": "DEMO",
                "securities": [
                    {
                        "name": "Fixture",
                        "isin": "fixture",
                        "sector": "Test sector",
                        "listings": {"NSE": "TEST"},
                    }
                ],
                "total": 1,
            }
        )
    if path.endswith("/candles"):
        return route.fulfill(
            json={
                "isin": "fixture",
                "exchange": "NSE",
                "source_timestamp": "2025-01-12",
                "source": "Fixture",
                "data_status": "DEMO" if "demo" in url.query else "HISTORICAL",
                "candles": [
                    {
                        "timestamp": f"2025-01-{i:02}",
                        "open": 100 + i,
                        "high": 102 + i,
                        "low": 98 + i,
                        "close": 101 + i % 3 + i - 2,
                        "volume": 100 * i,
                    }
                    for i in range(1, 13)
                ],
            }
        )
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
    if path == "/v1/planning/profile":
        return route.fulfill(
            json={
                "profile": None,
                "stored": False,
                "rules": {
                    "reserve_months": 6,
                    "debt_warning_percent": 40,
                    "minimum_timeline_months": 12,
                    "allocation_cap_percent": 5,
                },
            }
        )
    if path == "/v1/planning/assessment":
        body = route.request.post_data_json
        assert route.request.method == "POST" and url.query == "explain=true"
        ready = body["monthly_income"] > 30000
        return route.fulfill(
            json={
                "ready": ready,
                "readiness": "Ready for research" if ready else "Prioritise resilience",
                "guidance": "May be suitable for further research."
                if ready
                else "Do not allocate currently.",
                "monthly_surplus": body["monthly_income"] - 30000,
                "debt_to_income": 0.125,
                "emergency_target": 180000,
                "emergency_gap": 0,
                "goal_monthly_contribution": 10000,
                "goal_shortfall": 0,
                "maximum_monthly_allocation": 5000 if ready else 0,
                "loss_budget_inr": 1000,
                "english": "Review your budget.",
                "hinglish": "Budget dekhein.",
            }
        )
    if path == "/v1/planning/compare/fixture":
        return route.fulfill(
            json={
                "source": "Fixture",
                "data_status": "HISTORICAL",
                "exchange": "NSE",
                "suitability": {"balanced": "May be suitable for further research."},
                "risk": {
                    "risk_level": "Medium risk",
                    "data_status": "HISTORICAL",
                    "outcomes": 40,
                    "horizon": "1D",
                },
            }
        )
    if path == "/v1/mutual-funds":
        return route.fulfill(
            json={
                "abstained": True,
                "message": "Mutual-fund data unavailable: connect an authorised source or import a verified file.",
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
            payload = route.request.post_data_json
            assert payload == {
                "exchange": "NSE",
                "capital": 100000,
                "allocation": 10000 if payload["fraction"] == "half" else 5000,
                "horizon": "1D",
                "sector_exposure": 0.2,
                "fraction": "half" if payload["allocation"] == 10000 else "quarter",
                "loss_budget": 0.01,
            }
            result["scenario"] = {
                "at_stop": {
                    "loss_inr": payload["allocation"] * 0.04,
                    "decline": 0.04,
                    "portfolio_loss": payload["allocation"] * 0.04 / 100000,
                },
                "declines": [
                    {
                        "decline": d,
                        "loss_inr": payload["allocation"] * d,
                        "portfolio_loss": d * payload["allocation"] / 100000,
                    }
                    for d in (0.01, 0.03, 0.05, 0.1)
                ],
                "sector_after": 0.2 + payload["allocation"] / 100000,
                "concentration_warning": payload["allocation"] > 5000,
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
    if path.endswith("/models"):
        return route.fulfill(
            json={
                "data_status": "HISTORICAL",
                "source_timestamp": "2025-01-02",
                "version": "fixture",
                "abstained": True,
                "models": {"60D": {"abstained": True, "reasons": ["Too few sessions"]}},
            }
        )
    if path.endswith(("/analysis", "/backtest")):
        return route.fulfill(
            json={
                "data_status": "HISTORICAL",
                "source_timestamp": "2025-01-02",
                "explanation": {
                    "provider": "Local",
                    "english": "Verified explanation",
                    "hinglish": "Data ki jaankari",
                    "disclaimer": "Educational guidance only.",
                }
                if "explain=true" in url.query
                else None,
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


def check_planning(page):
    guide = page.locator("#guide")
    form = guide.locator("details form").first
    assert not form.evaluate("f=>f.checkValidity()")
    for name, value in {
        "monthly_income": 80000,
        "monthly_expenses": 20000,
        "emi": 10000,
        "savings": 100000,
        "emergency_fund": 180000,
        "goal_remaining": 240000,
        "timeline_months": 24,
        "monthly_investable": 10000,
        "stock_exposure": 20,
        "mutual_fund_exposure": 30,
        "sector_exposure": 20,
        "loss_budget_percent": 1,
    }.items():
        form.locator(f"[name={name}]").fill(str(value))
    form.locator("[name=financial_goal]").select_option("Home")
    form.locator("[name=risk_preference]").select_option("balanced")
    assert form.evaluate("f=>f.checkValidity()")
    form.get_by_text("Assess readiness").click()
    guide.get_by_text("Ready for research", exact=True).wait_for()
    guide.get_by_text("₹50,000.00", exact=True).wait_for()
    guide.get_by_text("Hinglish", exact=True).click()
    guide.get_by_text("Budget dekhein.").wait_for()
    guide.get_by_text("English", exact=True).click()
    guide.get_by_text("Review your budget.").wait_for()
    guide.get_by_text("₹200.00", exact=True).wait_for()
    assert guide.evaluate("n=>n.scrollWidth<=n.clientWidth")
    assert not any(
        word in button.lower().split()
        for button in page.locator("button").all_text_contents()
        for word in ["buy", "sell", "order", "execute", "invest"]
    )
    guide.get_by_text("Mutual funds", exact=True).click()
    guide.get_by_text("Mutual-fund data unavailable", exact=False).wait_for()
    guide.get_by_text("Stocks", exact=True).click()
    guide.get_by_text("Risk & Guidance", exact=True).wait_for()
    guide.get_by_text("Financial profile", exact=False).click()
    form.locator("[name=monthly_income]").fill("30000")
    form.get_by_text("Assess readiness").click()
    guide.locator(".readiness").get_by_text("Do not allocate currently.").wait_for()
    assert not page.get_by_text("Educational allocation range").count()
    guide.get_by_text("Financial profile", exact=False).click()
    form.get_by_text("Clear profile").click()
    assert not guide.locator("[name=monthly_income]").input_value()


if __name__ == "__main__":
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge", headless=True)
        page = browser.new_page(
            color_scheme="light", viewport={"width": 1440, "height": 960}
        )
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.route("**/*", respond)
        page.set_default_timeout(5000)
        page.goto("https://desk.test/")
        page.get_by_text("DEMO", exact=False).first.wait_for()
        page.locator("#plot svg").wait_for()
        assert page.locator("html").get_attribute("data-theme") == "light"
        page.locator("#theme").click()
        page.reload()
        assert page.locator("html").get_attribute("data-theme") == "dark"
        page.locator("#theme").click()
        page.emulate_media(color_scheme="dark")
        assert page.locator("html").get_attribute("data-theme") == "light"
        page.evaluate("localStorage.removeItem('cocktail-theme')")
        page.reload()
        assert page.locator("html").get_attribute("data-theme") == "dark"
        page.locator("#theme").click()
        page.locator(".exchanges label").nth(1).click()
        page.locator("#heat").get_by_text("No verified listings.").wait_for()
        page.locator(".exchanges label").first.click()
        page.locator("#plot svg").wait_for()
        page.locator("#advanced").click()
        page.locator("#ohlc").wait_for()
        page.locator("#period button").first.click()
        page.locator("#chartStyle button").last.click()
        page.locator("#plot polyline").wait_for()
        assert "5 sessions" in page.locator("#plot svg").get_attribute("aria-label")
        for width in (1440, 768, 375):
            page.set_viewport_size({"width": width, "height": 850})
            assert page.evaluate("document.body.scrollWidth <= window.innerWidth"), (
                width
            )
            page.locator("#menu").click()
            if width < 1000:
                page.locator("#nav").wait_for()
                page.keyboard.press("Escape")
            else:
                page.locator("#menu").click()
        page.set_viewport_size({"width": 1440, "height": 960})
        page.locator("#signin").click()
        assert not page.locator("#notes").is_checked()
        page.locator("#notes").check()
        page.locator("#token").fill("fixture")
        page.locator("#access button").click()
        page.locator("#list").get_by_text("NSE TEST").click()
        page.get_by_text("Walk-forward results").wait_for()
        page.get_by_text("Historical model comparison").click()
        page.get_by_text("Insufficient evidence · Too few sessions").wait_for()
        page.get_by_text("Historical model comparison").click()
        page.locator("#detail").get_by_text(
            "Verified explanation", exact=False
        ).wait_for()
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
        check_planning(page)
        page.locator("[name=as_of]").fill("2025-01-02")
        page.get_by_text("Replay to date").click()
        page.get_by_text("Fixture · Historical replay").wait_for()
        page.set_viewport_size({"width": 375, "height": 800})
        assert page.evaluate("document.body.scrollWidth <= window.innerWidth")
        assert not errors, errors
        browser.close()
        print("Dashboard smoke test passed")
