"""Score every non-sensor column from the four sensors. Does not save models.

A target is inferable only when the forest beats the training-median baseline
and R² on the held-out augmented test file is at least 0.15. Columns below
that line stay measured inputs.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, r2_score

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.train_product_models import DATASETS, rmse

OUT = ROOT / "reports" / "product_models" / "sensor_imputation_screen.csv"
R2_FLOOR = 0.15


def main() -> None:
    rows = []
    for species, config in DATASETS.items():
        train = pd.read_csv(config["train"])
        test = pd.read_csv(config["test"])
        sensors = config["sensors"]
        targets = [column for column in train.columns if column not in {*sensors, "label3", "score_overall"}]
        for target in targets:
            regressor = RandomForestRegressor(
                n_estimators=100,
                min_samples_leaf=3,
                max_features=1.0,
                random_state=42,
                n_jobs=-1,
            )
            regressor.fit(train[sensors], train[target])
            predicted = regressor.predict(test[sensors])
            truth = test[target].to_numpy()
            baseline = float(train[target].median())
            baseline_pred = [baseline] * len(truth)
            mae = float(mean_absolute_error(truth, predicted))
            baseline_mae = float(mean_absolute_error(truth, baseline_pred))
            score = float(r2_score(truth, predicted))
            rows.append({
                "Species": species,
                "Target": target,
                "MAE": mae,
                "RMSE": rmse(truth, predicted),
                "R2": score,
                "Median_Baseline_MAE": baseline_mae,
                "Beats_Median": mae < baseline_mae,
                "Kept": bool(mae < baseline_mae and score >= R2_FLOOR),
            })
            print(f"{species:6} {target:40} R2={score:7.3f} MAE={mae:.4g} baseline={baseline_mae:.4g}", flush=True)
    frame = pd.DataFrame(rows).sort_values(["Species", "R2"], ascending=[True, False])
    OUT.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(OUT, index=False, encoding="utf-8-sig")
    print(f"Wrote {OUT}")


if __name__ == "__main__":
    main()
