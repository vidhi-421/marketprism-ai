"""Isolated browser smoke check of the built site. All requests are intercepted."""

from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright

root = Path(__file__).parent / "dist"
watchlist_state = set()


def respond(route):
    url = urlsplit(route.request.url)
    if url.hostname != "desk.test":
        return route.abort()
    path = url.path
    if path == "/fixture-policy.js":
        return route.fulfill(content_type="text/javascript",body="export const fixtureMode = true;")
    if not path.startswith("/v1/"):
        return route.fulfill(path=root / (path[1:] or "index.html"))
    if path == "/v1/chat/research":
        body = route.request.post_data_json
        if body["question"] == "Retry fixture" and not getattr(
            respond, "retried", False
        ):
            respond.retried = True
            return route.fulfill(status=500, json={})
        ctx = body["context"]
        assert ctx["detail"] in ("beginner", "advanced") and "preview=true" in url.query
        return route.fulfill(
            json={
                "data_status": "STALE",
                "abstained": True,
                "reason": "forecast_expired",
                "answer": "Forecast expire ho gaya hai.",
                "source": "Fixture archive",
                "source_timestamp": "2025-01-24",
                "symbols": [ctx["symbol"]],
                "horizon": ctx["horizon"],
                "exchange": ctx["exchange"],
                "intent": "forecast",
                "disclaimer": "Research only.",
            }
        )
    if path == "/v1/desk/indices":
        return route.fulfill(
            json={
                "items": [
                    {
                        "name": "SENSEX",
                        "source": "BSE",
                        "source_timestamp": "2025-01-24T10:00:00Z",
                        "data_status": "STALE",
                        "abstained": True,
                        "close": None,
                    }
                ]
            }
        )
    if path == "/v1/market/overview":
        return route.fulfill(
            json={
                "data_status": "DEMO",
                "security_count": 2,
                "listing_count": 4,
                "issue_count": 0,
                "sectors": ["Technology", "Banking"],
            }
        )
    if path == "/v1/reliability/status":
        return route.fulfill(
            json={
                "data_status": "DEMO",
                "status": "ok",
                "clock": "frozen demo replay",
                "issues": [],
            }
        )
    if path == "/v1/monitor/database":
        return route.fulfill(
            json={
                "data_status": "DEMO",
                "database": "in-memory",
                "migrations": "not configured",
            }
        )
    if path == "/v1/monitor/automation":
        return route.fulfill(
            json={
                "data_status": "DEMO",
                "status": "disabled",
                "delivery_enabled": False,
            }
        )
    if path == "/v1/research/kaggle":
        return route.fulfill(
            json={
                "data_status": "REAL_DATA_PENDING",
                "training": "REAL_TRAINING_BLOCKED",
                "abstained": True,
            }
        )
    if path == "/v1/accuracy":
        return route.fulfill(
            json={
                "data_status": "DEMO",
                "evaluated": 0,
                "accuracy": None,
                "mae": None,
                "rmse": None,
                "brier": None,
            }
        )
    if path == "/v1/private/watchlist":
        return route.fulfill(
            json={"data_status": "HISTORICAL", "items": sorted(watchlist_state)}
        )
    if path.startswith("/v1/private/watchlist/"):
        isin = path.rsplit("/", 1)[-1]
        if route.request.method == "PUT":
            watchlist_state.add(isin)
        elif route.request.method == "DELETE":
            watchlist_state.discard(isin)
        return route.fulfill(
            json={
                "data_status": "HISTORICAL",
                "isin": isin,
                "watching": isin in watchlist_state,
            }
        )
    if path.endswith("/quant-analytics"):
        return route.fulfill(
            json={
                "data_status": "HISTORICAL",
                "source": "Fixture",
                "source_timestamp": "2025-01-25",
                "reference_price": 120.4,
                "sample_size": 60,
                "trend": {
                    "wma20": 115.2,
                    "adx14": {"adx": 27.4, "plus_di": 31.2, "minus_di": 12.1},
                },
                "momentum": {"roc10": 0.042, "stochastic14": {"k": 72.1, "d": 68.4}},
                "volatility": {
                    "annualized_volatility": 0.21,
                    "downside_deviation_annual": 0.13,
                },
                "volume": {"volume_sma20": 2100, "obv": 15400},
                "structure": {
                    "breakout20": {"state": "breakout", "volume_confirmed": True}
                },
                "statistics": {
                    "sharpe": 1.12,
                    "sortino": 1.64,
                    "var95": {"var": 0.022, "expected_shortfall": 0.031},
                    "assumptions": {
                        "risk_free_annual": 0.06,
                        "trading_days_per_year": 252,
                    },
                },
                "monte_carlo20": {
                    "abstained": False,
                    "seed": 421,
                    "paths": 500,
                    "p05_price": 108.0,
                    "p25_price": 116.0,
                    "p50_price": 122.0,
                    "p75_price": 128.0,
                    "p95_price": 136.0,
                    "prob_positive": 0.58,
                    "disclaimer": "Hypothetical seeded simulation only.",
                },
            }
        )
    if path == "/v1/forecast":
        payload = route.request.post_data_json
        return route.fulfill(
            json={
                **payload,
                "data_status": "RESEARCH_ONLY",
                "source_timestamp": "2025-01-25",
                "model_version": "fixture-promoted",
                "abstained": False,
                "evidence": "HISTORICAL_ONLY",
                "probability_up": 0.65,
                "probability_down": 0.35,
                "confidence": 0.65,
                "downside_risk": 0.02,
                "interval90": [-0.02, 0.04],
                "expected_return_pct": 1.0,
            }
        )
    if path.endswith("/forecast-card"):
        return route.fulfill(
            json={
                "data_status": "HISTORICAL",
                "horizon": "1D",
                "abstained": True,
                "abstention_reasons": ["not_promoted"],
                "expires_at": "2025-01-28",
            }
        )
    if path.endswith("/target-arrival"):
        return route.fulfill(
            json={
                "data_status": "HISTORICAL",
                "abstained": False,
                "seed": 421,
                "empirical_windows": 40,
                "empirical_hit_probability": 0.425,
                "mc_paths": 1000,
                "mc_hit_probability": 0.62,
                "mc_miss_probability": 0.38,
                "mc_time_to_hit": {"p25_days": 3, "median_days": 6, "p75_days": 10},
                "disclaimer": "Scenario estimate only.",
            }
        )
    if path == "/v1/notifications/preferences":
        if route.request.method == "PUT":
            payload = route.request.post_data_json
            return route.fulfill(
                json={
                    "data_status": "DEMO",
                    "delivery_enabled": False,
                    "whatsapp_enabled": False,
                    **payload,
                }
            )
        return route.fulfill(
            json={
                "data_status": "DEMO",
                "delivery_enabled": False,
                "whatsapp_enabled": False,
                "consent": False,
                "language": "english",
            }
        )
    if path == "/v1/notifications/unsubscribe":
        return route.fulfill(
            json={"data_status": "DEMO", "consent": False, "delivery_enabled": False}
        )
    if path == "/v1/private/notifications":
        payload = route.request.post_data_json
        return route.fulfill(
            json={"data_status": "HISTORICAL", "consent": payload["consent"]}
        )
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
                    },
                    {
                        "name": "Peer Co",
                        "isin": "peer",
                        "sector": "Banking",
                        "listings": {"NSE": "PEER"},
                    },
                ],
                "total": 2,
            }
        )
    if path.endswith("/candles"):
        is_peer = "/peer/" in path
        return route.fulfill(
            json={
                "isin": "peer" if is_peer else "fixture",
                "exchange": "NSE",
                "source_timestamp": "2025-01-25",
                "source": "Fixture",
                "data_status": "DEMO" if "demo" in url.query else "HISTORICAL",
                "candles": [
                    {
                        "timestamp": f"2025-01-{i:02}",
                        "open": round(100 + i * (1.2 if is_peer else 0.8), 2),
                        "high": round(
                            max(
                                100 + i * (1.2 if is_peer else 0.8),
                                101 + i % 3 + i * (1.1 if is_peer else 0.85) - 1,
                            )
                            + 2,
                            2,
                        ),
                        "low": round(
                            min(
                                100 + i * (1.2 if is_peer else 0.8),
                                101 + i % 3 + i * (1.1 if is_peer else 0.85) - 1,
                            )
                            - 2,
                            2,
                        ),
                        "close": round(
                            101 + i % 3 + i * (1.1 if is_peer else 0.85) - 1, 2
                        ),
                        "volume": 1000 + 100 * i,
                    }
                    for i in range(1, 25)
                ],
            }
        )
    if path.endswith("/indicators"):
        return route.fulfill(
            json={
                "data_status": "DEMO",
                "sample_size": 60,
                "source": "Fixture",
                "source_timestamp": "2025-01-25",
                "indicators": {
                    "rsi14": 55.2,
                    "macd": 1.4,
                    "atr14": 3.1,
                    "vwap20_typical": 112.5,
                    "volume_ratio": 1.15,
                },
            }
        )
    if path == "/v1/desk/filters":
        return route.fulfill(
            json={
                "filters": {
                    "sector": ["Test sector", "Banking"],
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
                        "sector": "Test sector",
                        "exchange": "NSE",
                        "listings": {"NSE": "TEST"},
                        "confidence": 0.7,
                        "trend": "up",
                        "source_timestamp": "2025-01-25",
                    }
                ],
                "total": 1,
            }
        )
    if path == "/v1/desk/fixture/pulse":
        return route.fulfill(
            json={
                "data_status": "HISTORICAL",
                "source": "Fixture archive",
                "source_timestamp": "2025-01-24",
                "summary": {
                    "day": "2025-01-24",
                    "prior": "2025-01-23",
                    "advances": 1,
                    "declines": 0,
                    "unchanged": 0,
                    "excluded": 1,
                    "gainers": [{"symbol": "TEST", "change": 0.01}],
                    "losers": [],
                },
                "selected": {"symbol": "TEST", "change": 0.01, "volume_ratio": 2},
                "calendar": [],
                "notices": [],
            }
        )
    if path == "/v1/desk/fixture/options":
        return route.fulfill(
            json={
                "data_status": "UNAVAILABLE",
                "abstained": True,
                "reason": "no_verified_chain",
            }
        )
    if path == "/v1/desk/fixture/news":
        return route.fulfill(
            json={
                "data_status": "HISTORICAL",
                "source": "NewsAPI",
                "source_timestamp": "2025-01-24T10:00:00Z",
                "weighted_sentiment": 0,
                "items": [
                    {
                        "headline": "Fixture headline",
                        "source_tier": "unverified",
                        "source": "Fixture publisher",
                        "published_at": "2025-01-24T10:00:00Z",
                        "received_at": "2025-01-24T10:02:00Z",
                    }
                ],
            }
        )
    if path == "/v1/desk/fixture/disclosures":
        if "kind=news" in url.query:
            return route.fulfill(
                json={
                    "data_status": "HISTORICAL",
                    "source": "NSE issuer disclosures",
                    "source_timestamp": "2025-01-24T10:00:00Z",
                    "items": [
                        {
                            "headline": "Board approves quarterly financial results",
                            "source": "NSE issuer disclosures",
                            "source_timestamp": "2025-01-24T10:00:00Z",
                            "received_timestamp": "2025-01-24T10:02:00Z",
                        }
                    ],
                }
            )
        return route.fulfill(
            json={
                "data_status": "HISTORICAL",
                "source": "NSE issuer disclosures",
                "abstained": True,
                "reason": "stale_disclosure",
                "items": [],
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
                "source_timestamp": "2025-01-25",
                "version": "daily-purged-v2",
                "dataset": "fixture-dataset",
                "abstained": True,
                "models": {
                    "1D": {
                        "selected": "xgboost",
                        "seed": 421,
                        "drift_z": 1.42,
                        "independent_origins": 34,
                        "abstained": True,
                        "reasons": ["baseline_not_beaten", "not_promoted"],
                        "importance": {
                            "rsi14": 0.45,
                            "momentum20": 0.31,
                            "volume_ratio": 0.19,
                        },
                        "holdout": {
                            "xgboost": {
                                "n": 34,
                                "accuracy": 0.588,
                                "precision": 0.61,
                                "recall": 0.55,
                                "f1": 0.578,
                                "mae": 0.014,
                                "rmse": 0.021,
                                "brier": 0.241,
                                "coverage": 0.88,
                            },
                            "frequency": {
                                "n": 34,
                                "accuracy": 0.59,
                                "precision": 0.59,
                                "recall": 1.0,
                                "f1": 0.742,
                                "mae": 0.015,
                                "rmse": 0.022,
                                "brier": 0.24,
                                "coverage": 0.9,
                            },
                        },
                    },
                    "60D": {
                        "abstained": True,
                        "selected": "logistic",
                        "reasons": ["insufficient_independent_origins"],
                    },
                },
            }
        )
    if path.endswith(("/analysis", "/backtest")):
        return route.fulfill(
            json={
                "data_status": "HISTORICAL",
                "source_timestamp": "2025-01-25",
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
    import sys

    from browser_states import check_states

    with sync_playwright() as p:
        browser = p.chromium.launch(
            channel="msedge" if sys.platform == "win32" else "chrome", headless=True
        )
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
        page.locator("#windowStats").wait_for()
        page.locator("#compare svg").wait_for()
        page.locator("#systemPanel").get_by_text("2 securities").wait_for()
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
        # Overlay toggle check
        page.locator("#overlays button[data-overlay='sma20']").click()
        page.locator("#plot polyline.overlay-sma").wait_for()
        page.locator("#advanced").click()
        page.locator("#ohlc").wait_for()
        page.locator("#period button").first.click()
        page.locator("#chartStyle button").last.click()
        page.locator("#plot polyline.series").wait_for()
        assert "5 sessions" in page.locator("#plot svg").get_attribute("aria-label")
        # Intraday controls remain disabled
        for tf in ("1m", "5m", "15m", "30m"):
            assert page.locator(
                f"#intradayControls button[data-intraday='{tf}']"
            ).is_disabled()
        # Check responsive viewports
        for width in (1440, 768, 375):
            page.set_viewport_size({"width": width, "height": 850})
            assert page.evaluate("document.body.scrollWidth <= window.innerWidth"), (
                width
            )
            page.locator("#chatSymbol").fill("TEST")
            page.locator("#chatExchange").select_option("BSE")
            page.locator("#chatHorizon").select_option("20D")
            page.locator("#chatQuestion").fill("Retry fixture")
            page.locator("#ask button").click()
            if width == 1440:
                page.locator("#retryChat").click()
            page.locator("#answer").get_by_text(
                "Forecast expire ho gaya hai."
            ).wait_for()
            summary = page.locator("#answer").inner_text()
            assert all(
                x in summary
                for x in ("STALE", "BSE", "TEST", "20D", "2025-01-24", "Research only")
            )
            assert page.evaluate("document.body.scrollWidth <= window.innerWidth")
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
        page.locator("#trendBadge").get_by_text("Sideways").wait_for()
        page.locator("#indices").get_by_text("Stale / withheld").wait_for()
        panel = page.locator("#analyzer")
        panel.get_by_text("Check market breadth and stock move").click()
        panel.get_by_text("Volume threshold reached").wait_for()
        panel.get_by_text("Inspect option chain").click()
        panel.get_by_text("no_verified_chain", exact=False).wait_for()
        amounts = page.locator("#allocation input")
        amounts.first.fill("250")
        page.locator("#allocation").get_by_text("HHI", exact=False).wait_for()
        for viewport in (375, 768, 1440):
            page.set_viewport_size({"width": viewport, "height": 850})
            assert page.evaluate("document.body.scrollWidth <= window.innerWidth")
        # Verify ML dashboard full metrics & Hinglish abstention
        ml = page.locator("#mlDashboard")
        ml.get_by_text("Private Kaggle benchmark · REAL_DATA_PENDING").click()
        ml.get_by_text("REAL_TRAINING_BLOCKED", exact=False).wait_for()
        ml.get_by_text("Precision").first.wait_for()
        ml.get_by_text("RMSE").first.wait_for()
        ml.get_by_text("rsi14").wait_for()
        ml.get_by_text("Why 1D abstained:").wait_for()
        page.locator("#mlLang").click()
        ml.get_by_text("Abstention ka kaaran (1D):").wait_for()
        ml.get_by_text("60D", exact=True).click()
        ml.get_by_text("Abstention ka kaaran (60D):").wait_for()
        page.locator("#mlLang").click()
        # Verify watchlist add/remove & mock notification panel
        page.locator("#watchToggle").click()
        page.locator("#watchBody").get_by_text("fixture").wait_for()
        page.locator("#watchToggle").get_by_text("Saved in watchlist").wait_for()
        page.locator("#watchBody").get_by_label("Notification language").select_option(
            "hinglish"
        )
        page.locator("#watchBody").get_by_text("mock_inactive", exact=False).wait_for()
        # Verify quant analytics & target-arrival panel
        qc = page.locator("#quantContent")
        qc.get_by_text("WMA 20").wait_for()
        qc.get_by_text("fixture-promoted", exact=False).wait_for()
        qc.get_by_text("Confidence 65.0%", exact=False).wait_for()
        qc.get_by_text("Breakout (vol confirmed)").wait_for()
        qc.locator("[name=target_price]").fill("130")
        qc.get_by_text("Estimate target arrival").click()
        qc.get_by_text("Empirical hit rate").wait_for()
        # Verify news/disclosures structured cards
        page.locator("#filings").get_by_text(
            "Board approves quarterly financial results"
        ).wait_for()
        page.locator("#filings").get_by_text("STALE").first.wait_for()
        filings = page.locator("#filings")
        filings.get_by_role("button", name="Check news context").click()
        filings.get_by_text("Fixture publisher (unverified)", exact=False).wait_for()
        filings.get_by_text(
            "Sentiment does not affect forecasts", exact=False
        ).wait_for()
        filings.get_by_text("Headline sentiment (-1 to +1) 0.00").wait_for()
        # Existing Historical model comparison details check
        page.get_by_text("Historical model comparison").click()
        page.get_by_text("daily-purged-v2").first.wait_for()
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
        qc.get_by_text("Current forecasts and simulations", exact=False).wait_for()
        assert not ml.get_by_text("Private Kaggle benchmark", exact=False).count()
        assert not ml.get_by_text("daily-purged-v2", exact=False).count()
        page.set_viewport_size({"width": 768, "height": 900})
        assert page.evaluate("document.body.scrollWidth <= window.innerWidth")
        page.set_viewport_size({"width": 375, "height": 800})
        assert page.evaluate("document.body.scrollWidth <= window.innerWidth")
        # Capture screenshots in scratch folder if requested via env
        import os

        shot_dir = os.environ.get("SMOKE_SHOTS")
        if shot_dir:
            sd = Path(shot_dir)
            sd.mkdir(parents=True, exist_ok=True)
            page.set_viewport_size({"width": 1440, "height": 960})
            page.evaluate("window.scrollTo(0, 0)")
            page.screenshot(path=str(sd / "desktop-light.png"), full_page=True)
            page.locator("#theme").click()
            page.screenshot(path=str(sd / "desktop-dark.png"), full_page=True)
            page.locator("#theme").click()
            page.set_viewport_size({"width": 375, "height": 812})
            page.evaluate("window.scrollTo(0, 0)")
            page.screenshot(path=str(sd / "mobile-light.png"), full_page=True)
        assert not errors, errors
        for width in (375, 768, 1440):
            check_states(browser, width, respond)
        browser.close()
        print("Dashboard smoke test passed")
