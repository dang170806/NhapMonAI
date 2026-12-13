"""Validated API request and response shapes."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class StrictRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SpeciesModeRequest(StrictRequest):
    species: Literal["hk", "oyster", "cobia"]
    values: dict[str, float | str]
    input_mode: Literal["full", "sensor_only"] = "full"
    station: str | None = None
    measured_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @model_validator(mode="after")
    def hk_requires_full_features(self):
        if self.species == "hk" and self.input_mode == "sensor_only":
            raise ValueError("HK classification only accepts input_mode 'full'.")
        return self


class ClassificationRequest(SpeciesModeRequest):
    pass


class ImputationRequest(StrictRequest):
    species: Literal["oyster", "cobia"]
    values: dict[str, float]
    station: str | None = None
    measured_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class MonitoringRequest(SpeciesModeRequest):
    pass


class ForecastRequest(StrictRequest):
    station: str = Field(min_length=1, max_length=200)
    feature: str | None = None
    features: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def resolve_selected_features(self):
        chosen = list(self.features)
        if self.feature and self.feature not in chosen:
            chosen.insert(0, self.feature)
        if not chosen:
            raise ValueError("Chọn ít nhất một tiêu chí dự báo.")
        if len(chosen) > 6:
            raise ValueError("Chỉ dự báo tối đa 6 tiêu chí mỗi lần.")
        self.features = chosen
        return self


class SensorRecordRequest(StrictRequest):
    species: Literal["hk", "oyster", "cobia"]
    values: dict[str, Any]
    station: str | None = None
    measured_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class HealthResponse(BaseModel):
    status: str
    database: str
    loaded_models: int
    unavailable_models: dict[str, str]
    version: str

