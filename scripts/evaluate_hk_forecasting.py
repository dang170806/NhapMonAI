"""Rolling-origin validation and final temporal test for HK monthly baselines."""

from __future__ import annotations

import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.forecasting.hk_monthly import FORECAST_FEATURES, load_monthly_hk

REPORT_DIR = ROOT / "reports" / "hk_forecasting"
MODEL_DIR = ROOT / "models" / "saved" / "product"
HORIZONS = (1, 2, 3)
VALIDATION_ORIGIN_START = pd.Period("2018-01", freq="M")
VALIDATION_ORIGIN_END = pd.Period("2020-12", freq="M")
TEST_ORIGIN_START = pd.Period("2021-01", freq="M")
TEST_ORIGIN_END = pd.Period("2024-09", freq="M")


def value_at_or_before(series: pd.Series, month: pd.Period):
    eligible = series.loc[series.index <= month]
    if eligible.empty:
        return np.nan
    return float(eligible.iloc[-1])


def predictions_for_period(monthly: pd.DataFrame, origin_start: pd.Period, origin_end: pd.Period) -> pd.DataFrame:
    rows = []
    for (station, feature), subset in monthly.melt(
        id_vars=["Station", "Month"], value_vars=FORECAST_FEATURES, var_name="Feature", value_name="Actual"
    ).groupby(["Station", "Feature"], sort=False):
        series = subset.set_index("Month")["Actual"].dropna().sort_index()
        if series.empty:
            continue
        for target_month, actual in series.items():
            if not (origin_start + 1 <= target_month <= origin_end + max(HORIZONS)):
                continue
            for horizon in HORIZONS:
                origin = target_month - horizon
                if origin < origin_start or origin > origin_end:
                    continue
                last_value = value_at_or_before(series, origin)
                if pd.isna(last_value):
                    continue
                seasonal_value = value_at_or_before(series, target_month - 12)
                # Seasonal naive is only used when the exact prior-year monthly
                # aggregate exists; otherwise the deployable rule falls back
                # to last observation.
                seasonal_actual_month = target_month - 12
                if seasonal_actual_month in series.index:
                    seasonal_value = float(series.loc[seasonal_actual_month])
                else:
                    seasonal_value = last_value
                history = series.loc[series.index <= origin]
                station_mean = float(history.mean()) if not history.empty else np.nan
                if pd.isna(station_mean):
                    continue
                rows.extend([
                    {"Station": station, "Feature": feature, "Target_Month": str(target_month), "Origin_Month": str(origin), "Horizon_Months": horizon, "Method": "last_value", "Actual": float(actual), "Predicted": last_value},
                    {"Station": station, "Feature": feature, "Target_Month": str(target_month), "Origin_Month": str(origin), "Horizon_Months": horizon, "Method": "seasonal_naive", "Actual": float(actual), "Predicted": seasonal_value},
                    {"Station": station, "Feature": feature, "Target_Month": str(target_month), "Origin_Month": str(origin), "Horizon_Months": horizon, "Method": "station_mean", "Actual": float(actual), "Predicted": station_mean},
                ])
    return pd.DataFrame(rows)


def summarize(predictions: pd.DataFrame, split: str) -> pd.DataFrame:
    rows = []
    for (feature, horizon, method), group in predictions.groupby(["Feature", "Horizon_Months", "Method"]):
        actual = group["Actual"].to_numpy()
        predicted = group["Predicted"].to_numpy()
        denom = np.abs(actual) + np.abs(predicted)
        smape = float(np.mean(np.divide(2 * np.abs(actual - predicted), denom, out=np.zeros_like(actual), where=denom > 0)) * 100)
        rows.append({
            "Split": split,
            "Feature": feature,
            "Horizon_Months": int(horizon),
            "Method": method,
            "Observations": len(group),
            "Stations": group["Station"].nunique(),
            "MAE": float(mean_absolute_error(actual, predicted)),
            "RMSE": float(np.sqrt(mean_squared_error(actual, predicted))),
            "R2": float(r2_score(actual, predicted)) if len(group) > 1 else np.nan,
            "sMAPE_Percent": smape,
        })
    return pd.DataFrame(rows)


def main() -> None:
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    monthly = load_monthly_hk()
    validation = predictions_for_period(monthly, VALIDATION_ORIGIN_START, VALIDATION_ORIGIN_END)
    test = predictions_for_period(monthly, TEST_ORIGIN_START, TEST_ORIGIN_END)
    validation_summary = summarize(validation, "validation_2018_2020")
    test_summary = summarize(test, "final_test_2021_2024")
    selections = []
    for feature in FORECAST_FEATURES:
        for horizon in HORIZONS:
            candidates = validation_summary[(validation_summary.Feature == feature) & (validation_summary.Horizon_Months == horizon)]
            if candidates.empty:
                continue
            candidates = candidates[candidates.Method != "station_mean"]
            if candidates.empty:
                continue
            winner = candidates.sort_values(["MAE", "RMSE"]).iloc[0]
            selections.append({
                "feature": feature,
                "horizon_months": horizon,
                "selected_method": str(winner.Method),
                "validation_mae": float(winner.MAE),
                "validation_rmse": float(winner.RMSE),
            })
    manifest = {
        "model_version": "hk_monthly_naive_v1",
        "aggregation": "monthly median per station",
        "training_selection_period": "expanding historical observations through origin; method selected on 2018-2020 rolling origins",
        "final_test_origins": "2021-01 through 2024-09, horizons 1-3 months",
        "features": FORECAST_FEATURES,
        "selections": selections,
        "limitations": [
            "Historical monitoring data are irregular; monthly medians are used and missing months are not fabricated.",
            "No prediction intervals are available.",
            "Validation and test use the observed HK station network and do not establish performance at unseen stations.",
        ],
    }
    validation_summary.to_csv(REPORT_DIR / "validation_metrics.csv", index=False, encoding="utf-8-sig")
    test_summary.to_csv(REPORT_DIR / "final_test_metrics.csv", index=False, encoding="utf-8-sig")
    pd.concat([validation_summary, test_summary], ignore_index=True).to_csv(REPORT_DIR / "forecast_metrics.csv", index=False, encoding="utf-8-sig")
    selected_rows = []
    station_rows = []
    for item in selections:
        selected = test_summary[
            (test_summary.Feature == item["feature"])
            & (test_summary.Horizon_Months == item["horizon_months"])
            & (test_summary.Method == item["selected_method"])
        ]
        baseline = test_summary[
            (test_summary.Feature == item["feature"])
            & (test_summary.Horizon_Months == item["horizon_months"])
            & (test_summary.Method == "station_mean")
        ]
        if selected.empty:
            continue
        chosen = selected.iloc[0]
        selected_rows.append({
            "Split": chosen.Split,
            "Feature": item["feature"],
            "Horizon_Months": item["horizon_months"],
            "Observations": int(chosen.Observations),
            "Stations": int(chosen.Stations),
            "MAE": float(chosen.MAE),
            "RMSE": float(chosen.RMSE),
            "R2": float(chosen.R2),
            "sMAPE_Percent": float(chosen.sMAPE_Percent),
            "Selected_Method": item["selected_method"],
            "Validation_MAE": item["validation_mae"],
            "Station_Mean_Baseline_R2": float(baseline.iloc[0].R2) if not baseline.empty else np.nan,
            "Station_Mean_Baseline_MAE": float(baseline.iloc[0].MAE) if not baseline.empty else np.nan,
        })
        subset = test[
            (test.Feature == item["feature"])
            & (test.Horizon_Months == item["horizon_months"])
            & (test.Method == item["selected_method"])
        ]
        for station, group in subset.groupby("Station"):
            station_rows.append({
                "Feature": item["feature"],
                "Horizon_Months": item["horizon_months"],
                "Method": item["selected_method"],
                "Station": station,
                "Observations": int(len(group)),
                "MAE": float(mean_absolute_error(group.Actual, group.Predicted)),
            })
    selected_frame = pd.DataFrame(selected_rows)
    station_frame = pd.DataFrame(station_rows)
    selected_frame.to_csv(REPORT_DIR / "selected_final_test_metrics.csv", index=False, encoding="utf-8-sig")
    if not station_frame.empty:
        station_summary = (
            station_frame.groupby(["Feature", "Horizon_Months", "Method"], as_index=False)
            .agg(Median_Station_MAE=("MAE", "median"), Mean_Station_MAE=("MAE", "mean"), Stations=("Station", "nunique"))
        )
        station_summary = station_summary.merge(
            selected_frame[["Feature", "Horizon_Months", "R2", "Station_Mean_Baseline_R2", "MAE"]],
            on=["Feature", "Horizon_Months"],
            how="left",
        )
        station_frame.to_csv(REPORT_DIR / "station_mae.csv", index=False, encoding="utf-8-sig")
        station_summary.to_csv(REPORT_DIR / "station_mae_summary.csv", index=False, encoding="utf-8-sig")
    Path(MODEL_DIR / "hk_forecast_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Selected methods by validation MAE:")
    print(pd.DataFrame(selections).to_string(index=False))
    print("\nFinal temporal test metrics:")
    print(test_summary.round(4).to_string(index=False))
    print(f"\nForecast reports: {REPORT_DIR}")


if __name__ == "__main__":
    main()
