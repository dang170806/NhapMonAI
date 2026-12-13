"""Public REST API for water monitoring and AI predictions."""

from __future__ import annotations

import csv
import io
import json
import logging
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import desc, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, joinedload

from backend.app.core.config import HK_DATA_FILE, PRODUCT_MODEL_DIR, ROOT
from backend.app.database.models import (
    ClassificationResult,
    ForecastResult,
    ImputedRecord,
    SensorRecord,
    Station,
)
from backend.app.database.session import engine, get_session
from backend.app.schemas import (
    ClassificationRequest,
    ForecastRequest,
    ImputationRequest,
    MonitoringRequest,
    SensorRecordRequest,
)
from backend.app.services.models import ModelInputError, ModelUnavailable, registry
from backend.app.services.persistence import (
    get_or_create_record,
    save_classification,
    save_forecast,
    save_imputations,
)
from src.forecasting.hk_monthly import FORECAST_FEATURES, forecast_three_months

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1")


def db_session():
    if engine is None:
        raise HTTPException(status_code=503, detail="Database is not configured. Run scripts/start_database.ps1 first.")
    try:
        yield from get_session()
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


def _require_db() -> None:
    if engine is None:
        raise HTTPException(status_code=503, detail="DATABASE_URL is not configured. Run scripts/start_database.ps1 first.")
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=503, detail="PostgreSQL is unavailable. Start the Docker Desktop database.") from exc


def _infer(species: str, values: dict, input_mode: str = "full"):
    try:
        return registry.classify(species, values, input_mode=input_mode)
    except ModelUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ModelInputError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


def _impute(species: str, values: dict):
    try:
        return registry.impute(species, values)
    except ModelUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ModelInputError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@lru_cache(maxsize=1)
def hk_summary() -> dict:
    if not HK_DATA_FILE.exists():
        return {"available": False, "rows": 0, "stations": 0}
    data = pd.read_csv(HK_DATA_FILE, usecols=["Station", "Dates", "Evaluation_Label", "Temperature (°C)"])
    dates = pd.to_datetime(data["Dates"], errors="coerce")
    return {
        "available": True,
        "rows": int(len(data)),
        "stations": int(data["Station"].nunique()),
        "date_start": str(dates.min().date()) if dates.notna().any() else None,
        "date_end": str(dates.max().date()) if dates.notna().any() else None,
        "class_distribution": {str(k): int(v) for k, v in data["Evaluation_Label"].value_counts().items()},
        "annual_rows": {str(int(k)): int(v) for k, v in dates.dt.year.value_counts().sort_index().items() if pd.notna(k)},
        "temperature_mean": float(data["Temperature (°C)"].mean()),
    }


def _metrics_tables() -> dict:
    result = {}
    for filename in [
        "reports/product_models/classification_metrics.csv",
        "reports/product_models/imputation_metrics.csv",
        "reports/hk_forecasting/forecast_metrics.csv",
        "reports/hk_forecasting/selected_final_test_metrics.csv",
        "reports/hk_temporal_split/yearly_performance.csv",
    ]:
        path = ROOT / filename
        if path.exists():
            rows = pd.read_csv(path).replace({float("nan"): None}).to_dict(orient="records")
            result[Path(filename).stem] = rows
    sensor_metrics_path = ROOT / "reports/product_models/sensor_classification_metrics.csv"
    if sensor_metrics_path.exists():
        result["sensor_classification_metrics"] = pd.read_csv(sensor_metrics_path).to_dict(orient="records")
    for key, filename in {
        "hk_temporal_confusion_matrix": "reports/hk_temporal_split/confusion_matrix.csv",
        "oyster_confusion_matrix": "reports/product_models/oyster_confusion_matrix.csv",
        "cobia_confusion_matrix": "reports/product_models/cobia_confusion_matrix.csv",
        "oyster_sensor_confusion_matrix": "reports/product_models/oyster_sensor_confusion_matrix.csv",
        "cobia_sensor_confusion_matrix": "reports/product_models/cobia_sensor_confusion_matrix.csv",
    }.items():
        path = ROOT / filename
        if path.exists():
            matrix = pd.read_csv(path, index_col=0)
            result[key] = [
                {"actual_label": str(actual), "predicted_label": str(predicted), "count": int(value)}
                for actual, row in matrix.iterrows()
                for predicted, value in row.items()
            ]
    importance_path = ROOT / "reports/hk_temporal_split/feature_importance.csv"
    if importance_path.exists():
        result["hk_temporal_feature_importance"] = pd.read_csv(importance_path).to_dict(orient="records")
    return result


@router.get("/health")
def health():
    database = "not_configured" if engine is None else "unavailable"
    if engine is not None:
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            database = "connected"
        except SQLAlchemyError:
            database = "unavailable"
    model_errors = dict(registry.load_errors)
    return {
        "status": "ok" if registry.classifiers else "degraded",
        "database": database,
        "loaded_models": len(registry.list_models()),
        "unavailable_models": model_errors,
        "version": "1.0.0",
    }


@router.get("/dashboard")
def dashboard(db: Session = Depends(db_session)):
    _require_db()
    sensor_count = db.query(SensorRecord).count()
    return {
        "hk_dataset": hk_summary(),
        "sensor_records": int(sensor_count),
        "classifications": int(db.query(ClassificationResult).count()),
        "imputed_values": int(db.query(ImputedRecord).count()),
        "forecasts": int(db.query(ForecastResult).count()),
        "models_loaded": len(registry.list_models()),
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }


@router.get("/stations")
def stations(db: Session = Depends(db_session)):
    _require_db()
    rows = db.scalars(select(Station).order_by(Station.name)).all()
    return [{"id": row.id, "name": row.name, "zone": row.zone, "source_dataset": row.source_dataset} for row in rows]


@router.get("/models")
def models():
    return {"items": registry.list_models(), "unavailable": registry.load_errors}


@router.get("/metrics")
def metrics():
    return _metrics_tables()


@router.post("/sensor/records", status_code=201)
def create_sensor_record(payload: SensorRecordRequest, db: Session = Depends(db_session)):
    _require_db()
    with db.begin():
        record = get_or_create_record(
            db,
            species=payload.species,
            values=payload.values,
            measured_at=payload.measured_at,
            station_name=payload.station,
        )
    return {"record_id": record.id, "species": record.species, "station": record.station.name if record.station else None,
            "measured_at": record.measured_at.isoformat(), "values": record.values, "source": "sensor_input"}


@router.post("/sensor/complete")
def complete_sensor_data(payload: ImputationRequest, db: Session = Depends(db_session)):
    _require_db()
    imputations = _impute(payload.species, payload.values)
    values_with_provenance = {
        key: {"value": value, "source": "sensor"} for key, value in payload.values.items()
    }
    for item in imputations:
        values_with_provenance[item["target"]] = {
            "value": item["value"], "source": "ai_imputed", "model_id": item["model_id"]
        }
    with db.begin():
        record = get_or_create_record(db, species=payload.species, values=payload.values,
                                      measured_at=payload.measured_at, station_name=payload.station)
        save_imputations(db, record, imputations)
    return {
        "record_id": record.id,
        "species": payload.species,
        "completed_values": values_with_provenance,
        "imputed": imputations,
        "warning": "Ước lượng trên bộ dữ liệu tăng cường; không phải số đo sensor.",
    }


@router.post("/predictions/{species}")
def predict(species: str, payload: ClassificationRequest, db: Session = Depends(db_session)):
    if payload.species != species:
        raise HTTPException(status_code=422, detail="Path species and request species must match.")
    result = _infer(species, payload.values, payload.input_mode)
    _require_db()
    with db.begin():
        record = get_or_create_record(db, species=species, values=payload.values,
                                      measured_at=payload.measured_at, station_name=payload.station)
        row = save_classification(db, record, result)
        db.flush()
        result["result_id"] = row.id
        result["record_id"] = record.id
    return result


@router.post("/monitoring/analyze")
def analyze(payload: MonitoringRequest, db: Session = Depends(db_session)):
    classification = _infer(payload.species, payload.values, payload.input_mode)
    imputations = (
        _impute(payload.species, payload.values)
        if payload.species in {"oyster", "cobia"} and payload.input_mode == "sensor_only"
        else []
    )
    _require_db()
    with db.begin():
        record = get_or_create_record(db, species=payload.species, values=payload.values,
                                      measured_at=payload.measured_at, station_name=payload.station)
        result = save_classification(db, record, classification)
        save_imputations(db, record, imputations)
        db.flush()
        classification["result_id"] = result.id
        classification["record_id"] = record.id
    return {"classification": classification, "imputation": imputations,
            "provenance_warning": "Các model Oyster/Cobia hiện được đánh giá trên dữ liệu tăng cường theo quy tắc."}


def _attach_forecast_quality(result: dict) -> dict:
    result["forecast_origin_note"] = "Dự báo bắt đầu sau tháng đo cuối cùng trong bộ dữ liệu HK; dữ liệu hiện kết thúc năm 2024."
    result["source_is_stale"] = result["last_observed_month"] < (pd.Timestamp.now().to_period("M") - 3).strftime("%Y-%m")
    if result["source_is_stale"]:
        result["warning"] = "Lịch sử HK đã cũ; đây là dự báo sau mốc dữ liệu lịch sử, không phải dự báo thời gian thực hiện tại."
    quality_warnings = []
    quality_path = ROOT / "reports" / "hk_forecasting" / "selected_final_test_metrics.csv"
    if quality_path.exists():
        quality_rows = pd.read_csv(quality_path)
        for item in result["forecasts"]:
            selected = quality_rows[
                (quality_rows["Feature"] == result["feature"])
                & (quality_rows["Horizon_Months"] == item["horizon_months"])
            ]
            if selected.empty:
                item["evaluation"] = None
                continue
            row = selected.iloc[0]
            item["evaluation"] = {
                "split": row["Split"], "observations": int(row["Observations"]),
                "mae": float(row["MAE"]), "rmse": float(row["RMSE"]), "r2": float(row["R2"]),
                "method_selected_on_validation": row["Selected_Method"],
            }
            if float(row["R2"]) < 0:
                quality_warnings.append(
                    f"{result['feature']} • bước {item['horizon_months']}: R²={float(row['R2']):.3f}"
                )
    if quality_warnings:
        result["model_quality_warnings"] = quality_warnings
    return result


@router.post("/forecast")
def forecast(payload: ForecastRequest, db: Session = Depends(db_session)):
    _require_db()
    results = []
    errors = []
    for feature in payload.features:
        try:
            result = forecast_three_months(payload.station, feature)
        except (ValueError, FileNotFoundError) as exc:
            errors.append({"feature": feature, "detail": str(exc)})
            continue
        results.append(_attach_forecast_quality(result))
    if not results:
        detail = errors[0]["detail"] if len(errors) == 1 else errors
        raise HTTPException(status_code=422, detail=detail)
    with db.begin():
        for result in results:
            save_forecast(db, payload.station, result)
    if payload.feature and payload.features == [payload.feature]:
        return results[0]
    return {
        "station": payload.station,
        "results": results,
        "errors": errors,
        "forecast_origin_note": results[0]["forecast_origin_note"],
    }


@router.get("/records")
def records(
    station: str | None = None,
    species: str | None = None,
    start: datetime | None = None,
    end: datetime | None = None,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(db_session),
):
    _require_db()
    stmt = select(SensorRecord).options(
        joinedload(SensorRecord.station), joinedload(SensorRecord.imputations), joinedload(SensorRecord.classifications)
    ).order_by(desc(SensorRecord.measured_at)).limit(limit).offset(offset)
    if species:
        stmt = stmt.where(SensorRecord.species == species)
    if start:
        stmt = stmt.where(SensorRecord.measured_at >= start)
    if end:
        stmt = stmt.where(SensorRecord.measured_at <= end)
    if station:
        stmt = stmt.join(SensorRecord.station).where(Station.name == station)
    rows = db.scalars(stmt).unique().all()
    return [{
        "id": row.id,
        "station": row.station.name if row.station else None,
        "species": row.species,
        "measured_at": row.measured_at.isoformat(),
        "values": row.values,
        "imputations": [{"target": x.target, "value": x.predicted_value, "source": x.provenance} for x in row.imputations],
        "classifications": [{"species": x.species, "label": x.predicted_label, "probabilities": x.probabilities} for x in row.classifications],
    } for row in rows]


@router.get("/records/export.csv")
def export_records(db: Session = Depends(db_session)):
    _require_db()
    rows = db.scalars(select(SensorRecord).options(joinedload(SensorRecord.station)).order_by(SensorRecord.measured_at)).all()
    stream = io.StringIO()
    writer = csv.writer(stream)
    writer.writerow(["record_id", "station", "species", "measured_at", "values_json"])
    for row in rows:
        writer.writerow([row.id, row.station.name if row.station else "", row.species, row.measured_at.isoformat(), json.dumps(row.values, ensure_ascii=False)])
    stream.seek(0)
    return StreamingResponse(iter([stream.getvalue()]), media_type="text/csv; charset=utf-8",
                             headers={"Content-Disposition": "attachment; filename=water_quality_records.csv"})


@router.get("/forecasts")
def forecast_history(
    station: str | None = None,
    feature: str | None = None,
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(db_session),
):
    _require_db()
    stmt = select(ForecastResult, Station.name).join(Station).order_by(desc(ForecastResult.created_at)).limit(limit)
    if station:
        stmt = stmt.where(Station.name == station)
    if feature:
        stmt = stmt.where(ForecastResult.feature == feature)
    rows = db.execute(stmt).all()
    return [{
        "id": result.id, "station": name, "feature": result.feature,
        "target_month": result.target_month, "horizon_months": result.horizon_months,
        "predicted_value": result.predicted_value, "method": result.method,
        "model_version_id": result.model_version_id,
        "source_last_observed_month": result.source_last_observed_month,
        "created_at": result.created_at.isoformat(),
    } for result, name in rows]


@router.get("/forecast/features")
def forecast_features():
    return {"features": FORECAST_FEATURES, "aggregation": "monthly median", "max_horizon_months": 3}

