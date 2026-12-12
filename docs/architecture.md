# Architecture and data contracts

```text
PyGame desktop app
  └─ asynchronous HTTP client (requests, background worker)
       └─ FastAPI /api/v1
            ├─ cached joblib model registry
            ├─ HK monthly forecast service reading the raw HK CSV
            └─ SQLAlchemy transaction layer
                 └─ Docker Desktop PostgreSQL 16 + named volume
```

## Boundaries

- The HK classifier uses the existing saved temporal pipeline. It does not use `Final_Score`, `Sample No`, `Station` or `Dates` as features; `Depth` stays categorical.
- Oyster and Cobia train/evaluate separately from their provided split files. Both exclude `score_overall`; the API never silently maps one species' features to another.
- Imputation results are stored in `imputed_records`, separate from the submitted sensor JSON in `sensor_records`.
- Classification probabilities, model version, and input record are linked by foreign keys. Forecast rows point to the station, feature, horizon, source cutoff, and forecast model version.
- The application does not import all historical HK measurements into the database. Historical analysis/forecasting reads the original CSV; PostgreSQL stores stations, model metadata, and application-submitted inputs/results.
- Station names are unique per source dataset, so an oyster or cobia station can share a display name with an HK station. Forecast rows always attach to the HK station of that name.
- Repeating an identical sensor submission reuses the sensor row. A later classification, imputation, or forecast for that same model and target updates the stored result.

## Database lifecycle

`scripts/start_database.ps1` opens Docker Desktop if needed, generates a local random password once, creates `.env`, then waits for the PostgreSQL health check. `python -m backend.app.database.init_db` creates the SQLAlchemy schema and seeds observed HK station names and available model metadata idempotently. `scripts/stop_product.ps1 -StopDatabase` stops the container without removing its volume.

Database timestamps use `TIMESTAMPTZ`; sensor records use a stable request fingerprint to avoid inserting identical submitted inputs twice. Model-derived values never overwrite the raw JSON payload.

## Model lifecycle

FastAPI loads model artifacts once at startup. Missing or unreadable artifacts are reported by `/api/v1/health` and `/api/v1/models`; inference returns HTTP 503 for an unavailable model. Inputs must have every feature in the loaded model's schema. Unknown/extra features are rejected to catch accidental leakage fields such as `score_overall`.

