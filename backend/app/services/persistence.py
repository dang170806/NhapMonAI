"""Transactional persistence helpers for inference and forecast outputs."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.database.models import (
    ClassificationResult,
    ForecastResult,
    ImputedRecord,
    ModelVersion,
    SensorRecord,
    Station,
)


def _utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def get_or_create_station(db: Session, name: str, source_dataset: str) -> Station:
    station = db.scalars(
        select(Station).where(Station.name == name, Station.source_dataset == source_dataset)
    ).first()
    if station is None:
        station = Station(name=name, source_dataset=source_dataset)
        db.add(station)
        db.flush()
    return station


def get_or_create_record(
    db: Session,
    *,
    species: str,
    values: dict,
    measured_at: datetime,
    station_name: str | None,
) -> SensorRecord:
    measured_at = _utc(measured_at)
    fingerprint_payload = json.dumps(
        {"species": species, "values": values, "measured_at": measured_at.isoformat(), "station": station_name},
        sort_keys=True,
        ensure_ascii=False,
        allow_nan=False,
        default=str,
    )
    fingerprint = hashlib.sha256(fingerprint_payload.encode("utf-8")).hexdigest()
    existing = db.scalar(select(SensorRecord).where(SensorRecord.request_fingerprint == fingerprint))
    if existing:
        return existing
    station = get_or_create_station(db, station_name, species) if station_name else None
    record = SensorRecord(
        station_id=station.id if station else None,
        species=species,
        measured_at=measured_at,
        values=values,
        request_fingerprint=fingerprint,
    )
    db.add(record)
    db.flush()
    return record


def model_version_id(db: Session, model_key: str) -> int | None:
    version = db.scalar(select(ModelVersion).where(ModelVersion.model_key == model_key))
    return version.id if version else None


def save_classification(db: Session, record: SensorRecord, result: dict) -> ClassificationResult:
    version_id = model_version_id(db, result["model_id"])
    existing = db.scalars(
        select(ClassificationResult).where(
            ClassificationResult.sensor_record_id == record.id,
            ClassificationResult.species == result["species"],
            ClassificationResult.model_version_id == version_id,
        )
    ).first()
    if existing is not None:
        existing.predicted_label = result["label"]
        existing.probabilities = result["probabilities"]
        return existing
    row = ClassificationResult(
        sensor_record_id=record.id,
        species=result["species"],
        predicted_label=result["label"],
        probabilities=result["probabilities"],
        model_version_id=version_id,
    )
    db.add(row)
    return row


def save_imputations(db: Session, record: SensorRecord, outputs: list[dict]) -> None:
    for item in outputs:
        version_id = model_version_id(db, item["model_id"])
        existing = db.scalars(
            select(ImputedRecord).where(
                ImputedRecord.sensor_record_id == record.id,
                ImputedRecord.target == item["target"],
                ImputedRecord.model_version_id == version_id,
            )
        ).first()
        if existing is not None:
            existing.predicted_value = item["value"]
            existing.provenance = "ai"
            existing.model_metrics = item["validation"]
            continue
        db.add(ImputedRecord(
            sensor_record_id=record.id,
            target=item["target"],
            predicted_value=item["value"],
            provenance="ai",
            model_version_id=version_id,
            model_metrics=item["validation"],
        ))


def save_forecast(db: Session, station_name: str, result: dict) -> list[ForecastResult]:
    station = get_or_create_station(db, station_name, "hk")
    version = model_version_id(db, result["model_version"])
    rows = []
    for item in result["forecasts"]:
        existing = db.scalars(
            select(ForecastResult).where(
                ForecastResult.station_id == station.id,
                ForecastResult.feature == result["feature"],
                ForecastResult.target_month == item["month"],
                ForecastResult.horizon_months == item["horizon_months"],
                ForecastResult.source_last_observed_month == result["last_observed_month"],
            )
        ).first()
        if existing is not None:
            existing.predicted_value = item["value"]
            existing.method = item["method"]
            existing.model_version_id = version
            rows.append(existing)
            continue
        row = ForecastResult(
            station_id=station.id,
            feature=result["feature"],
            target_month=item["month"],
            horizon_months=item["horizon_months"],
            predicted_value=item["value"],
            method=item["method"],
            model_version_id=version,
            source_last_observed_month=result["last_observed_month"],
        )
        db.add(row)
        rows.append(row)
    return rows

