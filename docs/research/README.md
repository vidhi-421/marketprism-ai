# MarketPrism AI — Permanent Scientific Research Repository

**Project:** MarketPrism AI (Cocktail AI) — evidence-based, uncertainty-aware financial intelligence for Indian retail users
**Repository:** https://github.com/vidhi-421/marketprism-ai
**Documentation branch:** `docs/scientific-research` (source snapshot f7e1078)
**This documentation set:** permanent, self-contained, traceable research record
**Status:** Research and planning. **No real-market data was used, no model was trained, and no deployment occurred.** All findings are either verified from a named source, derived analytically, or explicitly labelled unverified.

---

## 0. How to use this repository

This branch exists so that Antigravity, Codex, GitHub Copilot and future agents can consult the complete scientific record **without reading prior Claude conversations**.

Rules of use:

1. **Preserve original findings separately from corrected implementation specifications.** Where a method was corrected, the original claim remains visible in `MATHEMATICAL_CORRECTIONS.md` and `FINAL_SCIENTIFIC_EVALUATION.md`; the corrected version is the operative one.
2. **Trust the labels.** Every statement carries a status:
   - **VERIFIED** — checked against a named primary source or against repository code read directly in this session.
   - **DERIVED** — mathematically derived by me in this session (e.g. a worked example, a bound).
   - **REPORTED** — stated by a source, but that source section was not fully read or the claim was not independently re-derived.
   - **ASSUMPTION** — a planning estimate or a modelling choice, not a fact.
   - **UNVERIFIED** — not found, ambiguous, or dependent on a live system I did not access.
3. **No guaranteed accuracy.** Nothing here guarantees prediction accuracy or investment returns. This project is research-only and executes no trades.
4. **Do not treat this documentation as a substitute for empirical validation.** It is a specification and audit trail, not evidence of performance.
5. **No copyrighted PDFs are stored here.** Bibliographic records, DOI links, and permitted analytical summaries are used instead.
6. **No secrets.** This branch contains no API keys, tokens, credentials, or personal data.

### Start here

| If you need… | Read |
|---|---|
| The whole picture in one page | `MASTER_SCIENTIFIC_RESEARCH.md` |
| What was found in the 18 papers | `RESEARCH_PAPER_INVENTORY.md`, `PAPER_BY_PAPER_ANALYSIS.md` |
| Exact equations and worked examples | `MATHEMATICAL_FORMULAS.md` |
| What was wrong and what replaces it | `MATHEMATICAL_CORRECTIONS.md` |
| Statistical method guidance | `STATISTICAL_METHODS.md` |
| How to implement a model | `ML_ALGORITHM_SPECIFICATIONS.md` |
| How the 22-stage pipeline works | `AUTOMATED_22_STAGE_ML_PIPELINE.md` |
| What data is needed and where to get it | `DATASET_REQUIREMENTS.md` |
| What to build first | `RESEARCH_IMPLEMENTATION_MATRIX.md` |
| Testable numerical specifications | `NUMERICAL_TEST_SPECIFICATIONS.md` |
| Commercial positioning | `STARTUP_DIFFERENTIATION.md` |
| Production reliability | `PRODUCTION_RELIABILITY.md` |
| Upstox integration facts | `UPSTOX_RESEARCH_REFERENCE.md` |
| The final verdict | `FINAL_SCIENTIFIC_EVALUATION.md` |
| Concrete engineering instructions | `ANTIGRAVITY_IMPLEMENTATION_GUIDE.md` |

---

## 1. Document index (complete, with links)

| # | Document | Purpose | Status |
|---|---|---|---|
| 1 | [README.md](README.md) | This index, conventions, and how to use the repository | Complete |
| 2 | [MASTER_SCIENTIFIC_RESEARCH.md](MASTER_SCIENTIFIC_RESEARCH.md) | Consolidated narrative: research programme, key findings, architecture, limitations | Complete |
| 3 | [RESEARCH_PAPER_INVENTORY.md](RESEARCH_PAPER_INVENTORY.md) | All 18 unique papers, bibliographic records, MD5s, page counts, read-depth status | Complete |
| 4 | [PAPER_BY_PAPER_ANALYSIS.md](PAPER_BY_PAPER_ANALYSIS.md) | Per-paper analysis: problem, method, results, leakage/reproducibility, adoption decision | Complete |
| 5 | [MATHEMATICAL_FORMULAS.md](MATHEMATICAL_FORMULAS.md) | Verified equations with definitions, assumptions, pseudocode, worked examples, edge cases, unit tests | Complete |
| 6 | [MATHEMATICAL_CORRECTIONS.md](MATHEMATICAL_CORRECTIONS.md) | Errata log: original error, correct form, source, numerical check, unit test | Complete |
| 7 | [STATISTICAL_METHODS.md](STATISTICAL_METHODS.md) | Significance, dependence, bootstrap, HAC, multiple testing, effective sample size, drift | Complete |
| 8 | [ML_ALGORITHM_SPECIFICATIONS.md](ML_ALGORITHM_SPECIFICATIONS.md) | Objective, training, features, outputs, hyperparameters, validation, production limits, pseudocode, tests | Complete |
| 9 | [PREDICTION_ENGINE_ARCHITECTURE.md](PREDICTION_ENGINE_ARCHITECTURE.md) | Horizon-by-horizon design, outputs, abstention, partial publication | Complete |
| 10 | [CONFORMAL_PREDICTION_RESEARCH.md](CONFORMAL_PREDICTION_RESEARCH.md) | 11 conformal methods: scores, calibration, guarantees, assumptions, limitations | Complete |
| 11 | [PREDICTION_RELIABILITY_AND_ABSTENTION.md](PREDICTION_RELIABILITY_AND_ABSTENTION.md) | Reliability gates, selective prediction, selective-publication bias, risk–coverage, AURC | Complete |
| 12 | [FUNDAMENTAL_AND_SENTIMENT_RESEARCH.md](FUNDAMENTAL_AND_SENTIMENT_RESEARCH.md) | Fundamentals, valuation, sectors, news/sentiment, events, macro, fusion | Complete |
| 13 | [AUTOMATED_22_STAGE_ML_PIPELINE.md](AUTOMATED_22_STAGE_ML_PIPELINE.md) | Stage-by-stage specification: inputs, outputs, rules, failures, recovery, acceptance, tests | Complete |
| 14 | [DATASET_REQUIREMENTS.md](DATASET_REQUIREMENTS.md) | Required datasets, sources, coverage, licensing, storage/RAM/CPU estimates | Complete |
| 15 | [RESEARCH_IMPLEMENTATION_MATRIX.md](RESEARCH_IMPLEMENTATION_MATRIX.md) | Paper → technique → formula → algorithm → dataset → spec → test → acceptance traceability | Complete |
| 16 | [NUMERICAL_TEST_SPECIFICATIONS.md](NUMERICAL_TEST_SPECIFICATIONS.md) | Concrete numerical cases with expected outputs for unit tests | Complete |
| 17 | [STARTUP_DIFFERENTIATION.md](STARTUP_DIFFERENTIATION.md) | Competitive context, differentiation, defensibility, validation experiments | Complete |
| 18 | [PRODUCTION_RELIABILITY.md](PRODUCTION_RELIABILITY.md) | Reliability architecture, monitoring, rollback, backups, security, licensing limits | Complete |
| 19 | [UPSTOX_RESEARCH_REFERENCE.md](UPSTOX_RESEARCH_REFERENCE.md) | Verified Upstox API facts, limits, endpoints, and the commercial-use restriction | Complete |
| 20 | [FINAL_SCIENTIFIC_EVALUATION.md](FINAL_SCIENTIFIC_EVALUATION.md) | Prioritized findings, P0–P3/rejected classifications, remaining research gaps | Complete |
| 21 | [ANTIGRAVITY_IMPLEMENTATION_GUIDE.md](ANTIGRAVITY_IMPLEMENTATION_GUIDE.md) | Implementation-ready prompt and acceptance criteria, phase-gated | Complete |

---

## 2. Research inventory at a glance

- **19 PDF files** supplied; **18 unique works** (p10.pdf and p11.pdf are byte-identical duplicates: MD5 `c4b5df8bb1b78c1c260cc247bc94a041`, 735,692 bytes, 15 pages).
- **Verified fully read** in prior sessions: 5 papers in full (PLSTM-TAL; Conformal PID; flow-based conformal; the Tampere MSc thesis; the calibration paper's supplementary sections plus main text) and substantially complete analysis of 13 others.
- **Reported but not fully re-read in this session:** specific experimental tables in several papers. These are labelled `REPORTED` and should be re-checked before being cited as findings.
- **Verified directly in this session:** repository structure and the live promotion/rollback and readiness logic in `backend/app/services/releases.py` and `backend/app/services/quant.py`; the Upstox API documentation pages.

---

## 3. Integration and evidence

The 21 documents from f7e1078 were reviewed against engineering checkpoint
10a131f. The [implementation matrix](RESEARCH_IMPLEMENTATION_MATRIX.md)
maps proposals to code. The [release checklist](../../READINESS.md) tracks verification.
Paper results from the supplied inventory have not been independently reproduced.
These documents grant no data, deployment, provider or delivery permissions.
