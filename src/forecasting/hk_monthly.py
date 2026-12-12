"""Leakage-safe monthly-naive forecasting utilities for HK station data."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parents[2]
HK_FILE = ROOT / "data" / "raw" / "hk" / "HK-dataset-final.csv"
FORECAST_MODEL_VERSION = "hk_monthly_naive_v1"
FORECAST_FEATURES = [
    "Temperature (°C)",
    "pH",
    "Dissolved Oxygen (mg/L)",
    "Salinity (psu)",
    "Unionised Ammonia (mg/L)",
    "Suspended Solids (mg/L)",
]


@lru_cache(maxsize=1)
def load_monthly_hk() -> pd.DataFrame:
    columns = ["Station", "Dates", *FORECAST_FEATURES]
    if not HK_FILE.exists():
        raise FileNotFoundError(f"HK history not found: {HK_FILE}")
    data = pd.read_csv(HK_FILE, usecols=columns)
    data["Dates"] = pd.to_datetime(data["Dates"], errors="coerce")
    data = data.dropna(subset=["Station", "Dates"])
    data["Month"] = data["Dates"].dt.to_period("M")
    monthly = data.groupby(["Station", "Month"], observed=True)[FORECAST_FEATURES].median().reset_index()
    return monthly.sort_values(["Station", "Month"]).reset_index(drop=True)


def select_forecast_method(validation_metrics_path: Path | None = None) -> dict[tuple[str, int], str]:
    """Load the fixed validation-selected method; defaults to last observation."""
    path = validation_metrics_path or ROOT / "models" / "saved" / "product" / "hk_forecast_manifest.json"
    if not path.exists():
        return {(feature, horizon): "last_value" for feature in FORECAST_FEATURES for horizon in (1, 2, 3)}
    import json

    raw = json.loads(path.read_text(encoding="utf-8-sig"))
    return {(row["feature"], int(row["horizon_months"])): row["selected_method"] for row in raw["selections"]}


def forecast_three_months(station: str, feature: str) -> dict:
    """Create three calendar-month forecasts after the latest station reading."""
    if feature not in FORECAST_FEATURES:
        raise ValueError(f"Unsupported forecast feature: {feature}")
    monthly = load_monthly_hk()
    history = monthly.loc[monthly["Station"] == station, ["Month", feature]].dropna().copy()
    if len(history) < 24:
        raise ValueError(f"Trạm {station} chỉ có {len(history)} tháng có dữ liệu {feature}; cần ít nhất 24.")
    series = history.set_index("Month")[feature].sort_index()
    last_month = series.index.max()
    last_value = float(series.loc[last_month])
    methods = select_forecast_method()
    forecasts = []
    for horizon in (1, 2, 3):
        target_month = last_month + horizon
        method = methods.get((feature, horizon), "last_value")
        seasonal_month = target_month - 12
        if method == "seasonal_naive" and seasonal_month in series.index:
            value = float(series.loc[seasonal_month])
        else:
            method = "last_value" if method == "seasonal_naive" else method
            value = last_value
        forecasts.append({
            "month": str(target_month),
            "horizon_months": horizon,
            "value": value,
            "method": method,
        })
    return {
        "station": station,
        "feature": feature,
        "unit": feature[feature.rfind("(") + 1 : -1] if "(" in feature and feature.endswith(")") else None,
        "last_observed_month": str(last_month),
        "history_months": int(series.size),
        "model_version": FORECAST_MODEL_VERSION,
        "provenance": "historical HK station measurements; monthly median aggregation",
        "prediction_interval": None,
        "forecasts": forecasts,
    }
