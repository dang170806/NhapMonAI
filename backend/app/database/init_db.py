"""Create application tables and seed only observed HK stations/model metadata."""

from __future__ import annotations

import json
import logging
from pathlib import Path

import pandas as pd
from sqlalchemy import select, text

from backend.app.core.config import HK_DATA_FILE, PRODUCT_MODEL_DIR, ROOT
from backend.app.database import models as _models  # noqa: F401
from backend.app.database.models import ModelVersion, Station
from backend.app.database.session import Base, SessionLocal, engine
from backend.app.services.models import HK_CLASSIFIER_KEY
from src.forecasting.hk_monthly import FORECAST_MODEL_VERSION


def _align_station_identity() -> None:
    """Allow the same station name in different datasets.

    Older databases enforced uniqueness on name alone, so an oyster station
    could not share a name with an HK station.
    """
    with engine.begin() as connection:
        connection.execute(text("ALTER TABLE stations DROP CONSTRAINT IF EXISTS stations_name_key"))
        connection.execute(text("DROP INDEX IF EXISTS stations_name_key"))
        connection.execute(text(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_stations_name_source ON stations (name, source_dataset)"
        ))


def initialize_database() -> None:
    if engine is None or SessionLocal is None:
        raise RuntimeError("DATABASE_URL missing. Start the local product script to create .env.")
    Base.metadata.create_all(bind=engine)
    _align_station_identity()
    with SessionLocal.begin() as db:
        if HK_DATA_FILE.exists():
            station_rows = pd.read_csv(HK_DATA_FILE, usecols=["Station", "Water Control Zone"])
            station_rows = station_rows.dropna(subset=["Station"]).drop_duplicates("Station")
            existing = {
                (row.name, row.source_dataset) for row in db.scalars(select(Station)).all()
            }
            for row in station_rows.to_dict(orient="records"):
                name = str(row["Station"])
                if (name, "hk") not in existing:
                    db.add(Station(name=name, zone=str(row["Water Control Zone"]) if pd.notna(row["Water Control Zone"]) else None,
                                   source_dataset="hk"))
        manifest_path = PRODUCT_MODEL_DIR / "manifest.json"
        model_rows = []
        if manifest_path.exists():  
            manifest = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
            for species, entries in manifest.items():
                model_rows.append({
                    "model_key": entries["model_id"], "task": "classification", "species": species,
                    "artifact_path": entries["artifact"], "metrics": entries.get("metrics", {}),
                    "provenance": entries.get("provenance", ""),
                })
                sensor_classifier = entries.get("sensor_classifier")
                if sensor_classifier:
                    model_rows.append({
                        "model_key": sensor_classifier["model_id"], "task": "classification",
                        "species": species, "artifact_path": sensor_classifier["artifact"],
                        "metrics": sensor_classifier.get("metrics", {}),
                        "provenance": sensor_classifier.get("provenance", ""),
                    })
                for key, info in entries.items():
                    if isinstance(info, dict) and info.get("task") == "regression_imputation":
                        model_rows.append({
                            "model_key": info["model_id"], "task": "regression_imputation", "species": species,
                            "artifact_path": info["artifact"], "metrics": info.get("metrics", {}),
                            "provenance": info.get("provenance", ""),
                        })
        hk_model = Path("models/saved/random_forest_hk_temporal_split.joblib")
        if (ROOT / hk_model).exists():
            model_rows.append({
                "model_key": HK_CLASSIFIER_KEY, "task": "classification", "species": "hk",
                "artifact_path": hk_model.as_posix(), "metrics": {},
                "provenance": "Rows through 2019. Evaluation_Label is the Final_Score threshold (<0.6 / 0.6-0.8 / >=0.8), not an expert label. Final_Score is excluded. Temporal test 2020-2024.",
            })
        model_rows.append({
            "model_key": FORECAST_MODEL_VERSION, "task": "forecast", "species": "hk",
            "artifact_path": "models/saved/product/hk_forecast_manifest.json", "metrics": {},
            "provenance": "Monthly median last-value or seasonal naive; method selected on 2018-2020 and tested on 2021-2024",
        })
        existing_models = {row.model_key: row for row in db.scalars(select(ModelVersion)).all()}
        for item in model_rows:
            record = existing_models.get(item["model_key"])
            if record is None:
                db.add(ModelVersion(
                    model_key=item["model_key"], task=item["task"], species=item["species"], version="1",
                    artifact_path=item["artifact_path"], metrics=item["metrics"], provenance=item["provenance"],
                ))
            else:
                record.task = item["task"]
                record.species = item["species"]
                record.artifact_path = item["artifact_path"]
                record.metrics = item["metrics"]
                record.provenance = item["provenance"]
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
    print("Database schema ready. HK stations and available model versions are registered.")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    initialize_database()
