"""Independent mathematical tests for conformal, cross-sectional, wavelet & intel modules."""

from datetime import UTC, date, datetime, timedelta
from math import ceil

import numpy as np
import pytest

from app.services.conformal import (
    adaptive_conformal_sequence,
    cqr_fit,
    cqr_predict,
    evaluate_interval_coverage,
    risk_coverage_curve,
    split_conformal_fit,
    split_conformal_predict,
    weighted_conformal_quantile,
)
from app.services.cross_sectional import (
    date_grouped_purged_splits,
    effective_independent_dates,
    haar_wavelet_features,
    survivorship_audit,
    svm_and_sgd_baselines,
)
from app.services.fundamentals_intel import (
    analyze_news_batch,
    combined_research_note,
    event_study_car,
    financial_ratios,
    fuse_point_in_time_features,
    sector_evaluation,
    valuation_scenarios,
)


def test_split_conformal_exact_finite_sample_quantile():
    y_cal = np.arange(1.0, 21.0)
    yhat_cal = np.zeros(20)
    cal = split_conformal_fit(y_cal, yhat_cal, alpha=0.10)
    # ceil((20+1)*0.90) = ceil(18.9) = 19th order statistic = 19.0
    assert cal["q_hat"] == pytest.approx(19.0)
    assert ceil(21 * 0.90) == 19
    lo, hi = split_conformal_predict(cal, np.array([10.0, 20.0]))
    np.testing.assert_allclose(lo, [-9.0, 1.0])
    np.testing.assert_allclose(hi, [29.0, 39.0])


def test_cqr_aci_weighted_conformal_and_coverage():
    rng = np.random.default_rng(421)
    y_cal = rng.normal(0.0, 1.0, 100)
    q_lo_cal = np.full(100, -1.2)
    q_hi_cal = np.full(100, 1.2)
    cqr = cqr_fit(y_cal, q_lo_cal, q_hi_cal, alpha=0.10)
    lo, hi = cqr_predict(cqr, np.array([-1.0, -2.0]), np.array([1.0, 2.0]))
    assert np.all(lo <= hi)
    # Heteroskedastic widths preserved
    assert (hi[1] - lo[1]) > (hi[0] - lo[0])

    # Weighted quantile emphasizes more recent larger residuals
    scores = np.array([0.1] * 10 + [2.0] * 10)
    w_recent = weighted_conformal_quantile(scores, alpha=0.10, decay=0.80)
    w_equal = weighted_conformal_quantile(scores, alpha=0.10, decay=1.0)
    assert w_recent >= w_equal

    # ACI tracks coverage online under sudden variance shift
    y_shift = np.concatenate([rng.normal(0, 0.5, 40), rng.normal(0, 2.0, 40)])
    aci = adaptive_conformal_sequence(
        y_shift, np.zeros_like(y_shift), rng.normal(0, 0.5, 50), alpha=0.10, gamma=0.05
    )
    assert 0.0 <= aci["empirical_coverage"] <= 1.0
    assert aci["coverage_ci"] is not None

    diag = evaluate_interval_coverage(
        np.array([0.0, 0.5, 5.0, 6.0]),
        np.array([-1.0, -1.0, -1.0, -1.0]),
        np.array([1.0, 1.0, 1.0, 1.0]),
        alpha=0.10,
    )
    assert diag["empirical_coverage"] == pytest.approx(0.5)
    assert diag["shift_detected"] is True
    assert diag["mean_winkler_score"] > diag["mean_width"]


def test_risk_coverage_curve_and_aurc():
    y = np.array([1, 0, 1, 1, 0, 1, 0, 0, 1, 1])
    p = np.array([0.9, 0.1, 0.85, 0.7, 0.45, 0.52, 0.51, 0.2, 0.95, 0.48])
    rc = risk_coverage_curve(y, p)
    assert rc["total_n"] == 10
    assert rc["aurc"] is not None and 0.0 <= rc["aurc"] <= 1.0
    # Higher confidence points should show non-increasing coverage
    covs = [pt["coverage"] for pt in rc["points"]]
    assert covs == sorted(covs, reverse=True)


def test_cross_sectional_splits_wavelets_and_linear_baselines():
    unique_days = [date(2024, 1, 1) + timedelta(days=i) for i in range(60)]
    # 3 stocks per day -> 180 rows, still only 60 distinct calendar dates!
    dates = [d for d in unique_days for _ in range(3)]
    assert effective_independent_dates(dates, horizon=5) == 12
    splits = date_grouped_purged_splits(dates, horizon=2)
    train_d = {dates[i] for i in splits["train"]}
    cal_d = {dates[i] for i in splits["cal"]}
    val_d = {dates[i] for i in splits["validation"]}
    test_d = {dates[i] for i in splits["test"]}
    # Zero cross-sectional date overlap across splits
    assert train_d.isdisjoint(cal_d)
    assert cal_d.isdisjoint(val_d)
    assert val_d.isdisjoint(test_d)
    # Exact >= horizon purging gap
    assert (min(cal_d) - max(train_d)).days >= 2

    surv = survivorship_audit([{"isin": "A", "status": "ACTIVE"}])
    assert surv["survivorship_bias_warning"] is True

    # Haar wavelet Parseval energy conservation test
    sig = np.array([1.0, 2.0, 4.0, 3.0, 5.0, 7.0, 6.0, 8.0])
    w = haar_wavelet_features(sig)
    assert not w["abstained"]
    assert (
        w["energy_approx_l2"] + w["energy_detail_l1"] + w["energy_detail_l2"]
    ) == pytest.approx(w["total_energy"], rel=1e-9)

    # SVM & SGD calibrated baselines
    rng = np.random.default_rng(421)
    x = rng.normal(size=(160, 4))
    y = (x[:, 0] - 0.8 * x[:, 1] > 0).astype(int)
    preds = svm_and_sgd_baselines(x[:80], y[:80], x[80:120], y[80:120], x[120:])
    assert set(preds.keys()) == {"linear_svm", "sgd_log"}
    assert all(np.all((0.0 <= p) & (p <= 1.0)) for p in preds.values())


def test_fundamentals_event_study_news_and_pit_fusion():
    ratios = financial_ratios(
        {
            "revenue": 1000.0,
            "operating_income": 200.0,
            "net_income": 150.0,
            "shareholders_equity": 1000.0,
            "total_assets": 2000.0,
            "total_debt": 500.0,
            "current_assets": 600.0,
            "current_liabilities": 300.0,
            "interest_expense": 25.0,
            "operating_cash_flow": 180.0,
        }
    )
    assert ratios["net_margin"] == pytest.approx(0.15)
    assert ratios["earnings_quality_ratio"] == pytest.approx(1.2)
    assert financial_ratios({"revenue": 0.0, "net_income": 10.0})["net_margin"] is None

    se = sector_evaluation("Banking & NBFC", {"roe": 0.16, "gnpa_ratio": 0.02})
    assert se["profile"] == "banking" and se["completeness"] == pytest.approx(0.4)

    val = valuation_scenarios(
        eps=25.0, fcf=100.0, growth=0.08, terminal_growth=0.03, wacc=0.11, shares=50.0
    )
    assert val["pe_scenarios"]["base"] == pytest.approx(400.0)
    assert val["dcf_per_share"] > 0
    with pytest.raises(ValueError):
        valuation_scenarios(fcf=100.0, wacc=0.05, terminal_growth=0.06, shares=10.0)

    # Event study detects strong +10% shock cleanly without contaminating estimation window
    rets = [0.001 if i % 2 == 0 else -0.001 for i in range(80)]
    rets[70] = 0.10
    es = event_study_car(rets, event_index=70, est_window=60, pre=2, post=5)
    assert not es["abstained"] and es["statistically_notable"] is True

    # News dedup, future blocking, credibility weighting, and PIT fusion
    as_of = datetime(2025, 1, 10, 12, 0, tzinfo=UTC)
    items = [
        {
            "headline": "ALPHA reports record profit growth",
            "source": "NSE",
            "source_tier": "exchange_filing",
            "published_at": as_of - timedelta(days=1),
        },
        {
            "headline": "ALPHA reports record profit growth!",
            "source": "Dup",
            "source_tier": "unverified",
            "published_at": as_of - timedelta(hours=12),
        },
        {
            "headline": "Future leak headline loss",
            "source": "Wire",
            "source_tier": "verified_wire",
            "published_at": as_of + timedelta(hours=1),
        },
    ]
    news = analyze_news_batch(items, as_of=as_of, symbol="ALPHA")
    assert news["duplicates_removed"] == 1
    assert news["future_items_blocked"] == 1
    assert news["weighted_sentiment"] > 0

    fused = fuse_point_in_time_features(
        as_of=as_of,
        technical={"rsi14": 55.0},
        fundamentals=[
            {"known_at": as_of - timedelta(days=5), "values": {"roe": 0.14}},
            {"known_at": as_of + timedelta(days=1), "values": {"roe": 0.99}},
        ],
        macro=[{"known_at": as_of - timedelta(days=2), "values": {"repo_rate": 0.065}}],
        sentiment_items=items,
    )
    assert fused["fundamental"]["roe"] == pytest.approx(0.14)
    assert fused["future_news_blocked"] == 1

    note = combined_research_note(
        symbol="ALPHA",
        data_status="HISTORICAL",
        trend="sideways",
        abstained=True,
        news_count=1,
    )
    assert "withheld" in note["english"] and "roka gaya" in note["hinglish"]
