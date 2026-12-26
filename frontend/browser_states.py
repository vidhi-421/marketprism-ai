"""Exercise the built dashboard using intercepted fixtures only, at every width."""

from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect

HORIZONS = ("1D", "5D", "20D", "60D")


def check_states(browser, width, respond):
    page = browser.new_page(
        viewport={"width": width, "height": 900}, service_workers="block"
    )
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.set_default_timeout(6000)
    held = []
    state = "loading"

    def intercept(route):
        url = urlsplit(route.request.url)
        if url.hostname != "desk.test":
            return route.abort()
        if url.path == "/v1/securities":
            if state == "loading":
                held.append(route)
                return
            if state == "error":
                return route.fulfill(status=503, json={"error": "private diagnostic"})
        if url.path == "/v1/research/kaggle" and state == "research":
            return route.fulfill(
                json={
                    "data_status": "RESEARCH_ONLY",
                    "status": "INSUFFICIENT_EVIDENCE",
                    "security": "TEST",
                    "model_version": "fixture-research-v1",
                    "source_timestamp": "2024-12-31",
                    "horizons": {
                        h: {"abstained": True, "reasons": ["missing_fit_history"]}
                        for h in HORIZONS
                    },
                }
            )
        if url.path.endswith("/models"):
            return route.fulfill(
                json={
                    "data_status": "HISTORICAL",
                    "version": "fixture-archive-v2",
                    "source_timestamp": "2025-01-25",
                    "abstained": True,
                    "models": {
                        h: {
                            "abstained": True,
                            "selected": "logistic",
                            "reasons": ["insufficient_independent_origins"],
                        }
                        for h in HORIZONS
                    },
                }
            )
        if url.path == "/v1/forecast" or url.path.endswith("/forecast-card"):
            if url.path == "/v1/forecast":
                assert route.request.method == "POST"
                payload = route.request.post_data_json
                h = payload["horizon"]
                assert payload == {"isin": "fixture", "exchange": "NSE", "horizon": h}
                assert h in HORIZONS
            else:
                h = parse_qs(url.query)["horizon"][0]
            return route.fulfill(
                json={
                    "exchange": "NSE",
                    "data_status": "STALE",
                    "horizon": h,
                    "source_timestamp": "2025-01-25",
                    "model_version": "fixture-archive-v2",
                    "abstained": True,
                    "abstention_reasons": ["forecast_expired"],
                }
            )
        return respond(route)

    page.route("**/*", intercept)
    page.goto("https://desk.test/", wait_until="domcontentloaded")
    status = page.locator("#status")
    expect(status).to_have_text("Scanning…")
    page.wait_for_load_state("load")
    assert len(held) == 1
    held.pop().fulfill(json={"data_status": "DEMO", "securities": [], "total": 0})
    expect(page.locator("#list")).to_contain_text("No matching results.")
    state = "error"
    page.locator("#reload").click()
    expect(status).to_contain_text("UNAVAILABLE")
    expect(page.locator("body")).not_to_contain_text("private diagnostic")
    state = "demo"
    page.locator("#reload").click()
    expect(status).to_contain_text("DEMO")
    expect(page.locator("#priceSource")).to_have_text("DEMO")
    expect(page.locator("#chartStamp")).to_contain_text("2025-01-25")
    expect(page.locator("body")).not_to_contain_text("LIVE")
    page.locator("#signin").click()
    page.locator("#token").fill("fixture")
    page.locator("#access button").click()
    ml = page.locator("#mlContent")
    expect(ml).to_contain_text("REAL_DATA_PENDING")
    state = "research"
    page.locator("#reload").click()
    expect(ml).to_contain_text("RESEARCH_ONLY")
    page.locator("#list").get_by_text("NSE TEST").click()
    for h in HORIZONS:
        ml.get_by_role("button", name=h, exact=True).click()
        expect(page.locator("#horizon")).to_have_value(h)
        expect(ml).to_contain_text(f"Why {h} abstained")
        expect(ml).to_contain_text("Fewer than 30 non-overlapping holdout origins")
        expect(ml).to_contain_text("fixture-archive-v2")
        expect(ml).to_contain_text("2025-01-25")
        expect(page.locator("#quantContent")).to_contain_text(
            f"Forecast card ({h} · Abstained)"
        )
        expect(page.locator("#quantContent")).to_contain_text("STALE")
        expect(page.locator("#quantContent")).to_contain_text("forecast_expired")
        ml.get_by_text("Private Kaggle benchmark · RESEARCH_ONLY", exact=True).click()
        summary = ml.locator("details[open] p").first
        expect(summary).to_be_visible()
        expect(summary).to_contain_text(
            f"fixture-research-v1 · 2024-12-31 · INSUFFICIENT_EVIDENCE · {h}"
        )
        expect(summary).to_contain_text("missing_fit_history")
        expect(ml).not_to_contain_text("LIVE")
        assert page.evaluate("document.body.scrollWidth <= innerWidth"), (width, h)
    assert not errors, errors
    page.close()
    print("Browser state coverage passed", width)
