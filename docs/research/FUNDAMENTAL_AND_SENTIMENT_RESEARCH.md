# Fundamental and Sentiment Research

**Purpose:** research scope for fundamental analysis, valuation, sector intelligence, news/sentiment, corporate events, macro, and fusion. Labels: `[KNOWN]` (established field knowledge), `[VERIFY]` (requires verification), `[EST]` (estimate), `[EMP]` (empirical, dataset-dependent).

**Rule:** no fabricated competitor/legal/market statistics; no guaranteed returns; research-only.

---

## 1. Fundamental analysis

- **Financial statements:** income statement, balance sheet, cash flow (Upstox provides these by ISIN; history depth and point-in-time behavior `[VERIFY]`).
- **Ratios:** profitability (margin, ROE, ROA), liquidity, leverage, efficiency, growth, valuation (P/E, P/B, EV/EBITDA).
- **Point-in-time:** use disclosure/availability timestamps, not period-end dates; handle restatements.
- **Quality flags:** missing filings, stale data, negative equity, extreme ratios.

## 2. Valuation

- **Methods:** DCF (assumption-heavy), relative valuation (multiples), asset-based, residual income.
- **Limitations:** DCF is highly sensitive to growth/discount assumptions; multiples require comparable peers; no single "fair value".
- **Rule:** present ranges and assumptions, not a single price target; distinguish model output from fact.

## 3. Sector-specific intelligence

- Sector classification (GICS-like or NSE/BSE sector indices), sector rotation, relative strength, sector earnings cycles, commodity/interest-rate sensitivity.
- **Limitation:** sector labels change; point-in-time membership required; avoid look-ahead in sector assignment.

## 4. Financial news intelligence

- **Ingestion:** headline, summary, timestamp, source, entities, relevance.
- **Deduplication:** near-duplicate detection; source credibility weighting.
- **Event extraction:** earnings, M&A, regulatory, management, guidance, litigation, macro.
- **Upstox constraint:** news API provides only the past 7 days; historical news requires a separate authorized source.

## 5. Corporate event intelligence

- **Events:** dividends, bonus, splits, rights, buybacks, earnings, M&A, regulatory actions, management changes, insolvency.
- **Availability timestamps:** announcement vs ex-date vs record date vs effective date.
- **Impact:** event-study style (abnormal returns) with proper windows and significance; avoid post-hoc cherry-picking.

## 6. Macroeconomic intelligence

- **Variables:** rates, inflation, FX, liquidity, industrial production, fiscal indicators, global risk.
- **Sources:** RBI/DBIE, MoF, licensed macro providers `[VERIFY]`.
- **Limitation:** macro series are low-frequency and revised; point-in-time vintage matters.

## 7. Mathematical news-impact modelling

- **Sentiment scoring:** lexicon vs FinBERT vs lightweight classifiers; timestamp alignment is critical.
- **Aggregation:** document → entity → daily score; decay/weighting by recency and source.
- **Volatility-adjusted sentiment:** interaction terms; regime conditioning.
- **Fusion with price features:** only with timestamp-correct, point-in-time features; avoid leakage.

## 8. Combined prediction intelligence

- **Horizon suitability:** fundamentals (slow, 20D/60D), sentiment (fast, 1D/5D), technical (all), macro (slow).
- **Feature selection:** per-horizon; avoid using slow features for fast horizons without justification.
- **Fusion:** baseline (concatenate) vs weighted; evaluate with proper baselines and timestamp alignment.

## 9. Explainable research scoring

- **Dimensions:** data quality, model skill, calibration, uncertainty, regime, drift, freshness, abstention reason.
- **Output:** a transparent score with components, not a single opaque number.

## 10. Automatic market-wide intelligence

- **Scope:** scanning a universe; ranking; watchlists; alerts; opted-in notifications.
- **Constraints:** no trading; no personalized investment advice; research-only; consent for notifications.

## 11. Beginner-friendly explanations (EN/Hinglish)

- Plain language; define terms; link to evidence; distinguish facts from estimates; no guaranteed returns; no buy/sell recommendations.

## 12. Existing code comparison

Classify each recommendation as: Already implemented / Requires independent verification / Requires improvement / Missing / Experimental challenger / Deferred / Rejected. Do not assume old-snapshot gaps are missing in the latest tree; re-read live code.

## 13. Roadmap (prioritized)

P0: data quality, point-in-time features, baseline models, calibration reporting, abstention.
P1: conformal intervals, drift monitoring, fundamental features, sentiment (lightweight).
P2: ensembles, weighted conformal, sector-specific models.
P3: FinBERT, deep learning, intraday, advanced NLP.

---

*End of Fundamental and Sentiment Research.*