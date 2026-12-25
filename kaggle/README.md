# MarketPrism AI — Kaggle Cloud Integration

Private, free-quota cloud execution helpers for MarketPrism AI.

## Guardrails

- **Private kernels only:** `is_private: true` is enforced in code and metadata.
- **No local raw dataset downloads:** Datasets attach in Kaggle Cloud only; `backend/app/workers/kaggle_cloud.py` refuses raw data extensions (`.csv`, `.zip`, `.parquet`, `.xlsx`).
- **No real-market training without approval:** `train_pipeline.py` stays in synthetic dry-run mode unless both `ALLOW_REAL_MARKET_TRAINING=true` and `REAL_DATASET_LICENSE_APPROVED=true` are explicitly set.
- **Credentials stay in environment:** Never place `KAGGLE_API_TOKEN` or `kaggle.json` inside this directory or commit it to Git.
- **Scientific gates unchanged:** Minimum sessions (`1D=374`, `5D=780`, `20D=2970`, `60D=8810`), baseline dominance on validation & holdout, 80% coverage, >= 30 non-overlapping holdout origins, drift `<= 3.0`, confidence `>= 60%`.
