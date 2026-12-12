"""PostgreSQL schema for source records and AI-derived results."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.database.session import Base


class Station(Base):
    __tablename__ = "stations"
    __table_args__ = (UniqueConstraint("name", "source_dataset", name="uq_stations_name_source"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(200), index=True)
    zone: Mapped[str | None] = mapped_column(String(200), nullable=True)
    source_dataset: Mapped[str] = mapped_column(String(40), default="hk")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ModelVersion(Base):
    __tablename__ = "model_versions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    model_key: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    task: Mapped[str] = mapped_column(String(60))
    species: Mapped[str] = mapped_column(String(40))
    version: Mapped[str] = mapped_column(String(40))
    artifact_path: Mapped[str] = mapped_column(Text)
    metrics: Mapped[dict] = mapped_column(JSONB, default=dict)
    provenance: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class SensorRecord(Base):
    __tablename__ = "sensor_records"
    __table_args__ = (
        UniqueConstraint("request_fingerprint", name="uq_sensor_request_fingerprint"),
        Index("ix_sensor_records_station_measured_at", "station_id", "measured_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    station_id: Mapped[int | None] = mapped_column(ForeignKey("stations.id", ondelete="SET NULL"), nullable=True)
    species: Mapped[str] = mapped_column(String(40))
    measured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    values: Mapped[dict] = mapped_column(JSONB)
    request_fingerprint: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    station: Mapped[Station | None] = relationship()
    imputations: Mapped[list["ImputedRecord"]] = relationship(back_populates="sensor_record", cascade="all, delete-orphan")
    classifications: Mapped[list["ClassificationResult"]] = relationship(back_populates="sensor_record", cascade="all, delete-orphan")


class ImputedRecord(Base):
    __tablename__ = "imputed_records"
    __table_args__ = (Index("ix_imputed_sensor_target", "sensor_record_id", "target"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    sensor_record_id: Mapped[int] = mapped_column(ForeignKey("sensor_records.id", ondelete="CASCADE"))
    target: Mapped[str] = mapped_column(String(200))
    predicted_value: Mapped[float] = mapped_column(Float)
    provenance: Mapped[str] = mapped_column(String(20), default="ai")
    model_version_id: Mapped[int | None] = mapped_column(ForeignKey("model_versions.id"), nullable=True)
    model_metrics: Mapped[dict] = mapped_column(JSONB, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    sensor_record: Mapped[SensorRecord] = relationship(back_populates="imputations")


class ClassificationResult(Base):
    __tablename__ = "classification_results"
    __table_args__ = (Index("ix_classification_species_created", "species", "created_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    sensor_record_id: Mapped[int] = mapped_column(ForeignKey("sensor_records.id", ondelete="CASCADE"))
    species: Mapped[str] = mapped_column(String(40))
    predicted_label: Mapped[str] = mapped_column(String(120))
    probabilities: Mapped[dict] = mapped_column(JSONB)
    model_version_id: Mapped[int | None] = mapped_column(ForeignKey("model_versions.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    sensor_record: Mapped[SensorRecord] = relationship(back_populates="classifications")


class ForecastResult(Base):
    __tablename__ = "forecast_results"
    __table_args__ = (Index("ix_forecast_station_month", "station_id", "target_month"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    station_id: Mapped[int] = mapped_column(ForeignKey("stations.id", ondelete="CASCADE"))
    feature: Mapped[str] = mapped_column(String(200))
    target_month: Mapped[str] = mapped_column(String(7))
    horizon_months: Mapped[int] = mapped_column(Integer)
    predicted_value: Mapped[float] = mapped_column(Float)
    method: Mapped[str] = mapped_column(String(40))
    model_version_id: Mapped[int | None] = mapped_column(ForeignKey("model_versions.id"), nullable=True)
    source_last_observed_month: Mapped[str] = mapped_column(String(7))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

