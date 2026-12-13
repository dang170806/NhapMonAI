"""Train the Hong Kong temporal classifier and write the reports the app reads.

The deployed model uses the ten water-quality measurements plus Depth.
Final_Score is the source of Evaluation_Label and is never an input.
A second forest that also sees the nine sediment columns is trained only
as an ablation; it is not saved for the API.

Hyperparameters and the seed are fixed in RF_PARAMS.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.data.hk_schema import LABELS, SAMPLE_KEYS, SEDIMENT_FEATURES, WATER_FEATURES, label_from_score

HK_FILE = ROOT / "data" / "raw" / "hk" / "HK-dataset-final.csv"
MODEL_PATH = ROOT / "models" / "saved" / "random_forest_hk_temporal_split.joblib"
REPORT_DIR = ROOT / "reports" / "hk_temporal_split"
SEED = 42
TRAIN_END_YEAR = 2019
RF_PARAMS = {
    "n_estimators": 200,
    "max_depth": None,
    "min_samples_leaf": 1,
    "max_features": "sqrt",
    "bootstrap": True,
    "random_state": SEED,
    "n_jobs": -1,
}


def load_hk() -> pd.DataFrame:
    if not HK_FILE.exists():
        raise FileNotFoundError(HK_FILE)
    data = pd.read_csv(HK_FILE)
    data["Dates"] = pd.to_datetime(data["Dates"], errors="coerce")
    data = data.dropna(subset=["Dates", "Final_Score", "Evaluation_Label"]).copy()
    expected = data["Final_Score"].map(label_from_score)
    mismatches = int((expected != data["Evaluation_Label"]).sum())
    if mismatches:
        raise ValueError(f"Evaluation_Label disagrees with the Final_Score rule on {mismatches} rows.")
    missing = [column for column in WATER_FEATURES if data[column].isna().any()]
    if missing:
        raise ValueError(f"Water features contain missing values: {missing}")
    data["Year"] = data["Dates"].dt.year.astype(int)
    return data


def make_forest(numeric_features: list[str]) -> Pipeline:
    preprocessor = ColumnTransformer(
        [
            ("numeric", "passthrough", numeric_features),
            ("depth", OneHotEncoder(handle_unknown="ignore", sparse_output=False), ["Depth"]),
        ]
    )
    return Pipeline([
        ("preprocessor", preprocessor),
        ("classifier", RandomForestClassifier(**RF_PARAMS)),
    ])


def make_logistic(numeric_features: list[str]) -> Pipeline:
    preprocessor = ColumnTransformer(
        [
            ("numeric", StandardScaler(), numeric_features),
            ("depth", OneHotEncoder(handle_unknown="ignore", sparse_output=False), ["Depth"]),
        ]
    )
    return Pipeline([
        ("preprocessor", preprocessor),
        ("classifier", LogisticRegression(max_iter=1000, random_state=SEED)),
    ])


def classification_row(name: str, y_true, y_pred, rows: int) -> dict:
    return {
        "Model": name,
        "Rows": int(rows),
        "Accuracy": float(accuracy_score(y_true, y_pred)),
        "Macro_F1": float(f1_score(y_true, y_pred, labels=LABELS, average="macro", zero_division=0)),
        "Macro_Precision": float(precision_score(y_true, y_pred, labels=LABELS, average="macro", zero_division=0)),
        "Macro_Recall": float(recall_score(y_true, y_pred, labels=LABELS, average="macro", zero_division=0)),
        "Balanced_Accuracy": float(balanced_accuracy_score(y_true, y_pred)),
    }


def per_class_table(y_true, y_pred) -> pd.DataFrame:
    rows = []
    for label in LABELS:
        truth = np.asarray(y_true) == label
        support = int(truth.sum())
        rows.append({
            "Label": label,
            "Support": support,
            "Precision": float(precision_score(y_true, y_pred, labels=[label], average="macro", zero_division=0)),
            "Recall": float(recall_score(y_true, y_pred, labels=[label], average="macro", zero_division=0)),
            "F1": float(f1_score(y_true, y_pred, labels=[label], average="macro", zero_division=0)),
        })
    return pd.DataFrame(rows)


def majority_predictions(y_train, y_test) -> np.ndarray:
    majority = pd.Series(y_train).mode().iloc[0]
    return np.full(len(y_test), majority)


def sample_predictions(frame: pd.DataFrame, y_true, y_pred) -> tuple[pd.Series, pd.Series]:
    table = frame[SAMPLE_KEYS].copy()
    table["actual"] = np.asarray(y_true)
    table["predicted"] = np.asarray(y_pred)
    grouped = table.groupby(SAMPLE_KEYS, sort=False)
    actual = grouped["actual"].agg(lambda values: values.mode().iloc[0])
    predicted = grouped["predicted"].agg(lambda values: values.mode().iloc[0])
    return actual, predicted


def feature_importance(model: Pipeline) -> pd.DataFrame:
    preprocessor = model.named_steps["preprocessor"]
    classifier = model.named_steps["classifier"]
    totals: dict[str, float] = {feature: 0.0 for feature in WATER_FEATURES}
    for name, weight in zip(preprocessor.get_feature_names_out(), classifier.feature_importances_):
        matches = [feature for feature in WATER_FEATURES if feature in name]
        if not matches:
            continue
        totals[max(matches, key=len)] += float(weight)
    rows = [
        {"Feature": feature, "Importance": totals[feature], "Model": "random_forest_hk_temporal_split"}
        for feature in WATER_FEATURES
    ]
    return pd.DataFrame(rows).sort_values("Importance", ascending=False)


def yearly_table(frame: pd.DataFrame, y_true, y_pred) -> pd.DataFrame:
    table = frame[["Year"]].copy()
    table["actual"] = np.asarray(y_true)
    table["predicted"] = np.asarray(y_pred)
    rows = []
    for year, group in table.groupby("Year"):
        actual = group["actual"]
        predicted = group["predicted"]
        row = {
            "Year": int(year),
            "Samples": int(len(group)),
            "Accuracy": float(accuracy_score(actual, predicted)),
            "Macro_F1": float(f1_score(actual, predicted, labels=LABELS, average="macro", zero_division=0)),
            "Balanced_Accuracy": float(balanced_accuracy_score(actual, predicted)),
        }
        for label in LABELS:
            row[f"Actual_{label}_Ratio"] = float((actual == label).mean())
            row[f"Recall_{label}"] = float(recall_score(actual, predicted, labels=[label], average="macro", zero_division=0))
            row[f"F1_{label}"] = float(f1_score(actual, predicted, labels=[label], average="macro", zero_division=0))
        rows.append(row)
    return pd.DataFrame(rows)


def data_quality(data: pd.DataFrame) -> dict:
    grouped = data.groupby(SAMPLE_KEYS, sort=False)
    identical = {}
    for column in [
        "Secchi Disc Depth (M)",
        "pH",
        "Unionised Ammonia (mg/L)",
        "Salinity (psu)",
        "Temperature (°C)",
        "Dissolved Oxygen (mg/L)",
        "Suspended Solids (mg/L)",
    ]:
        identical[column] = float((grouped[column].nunique(dropna=False) <= 1).mean())
    depth_counts = grouped.size().value_counts().sort_index()
    return {
        "rows": int(len(data)),
        "samples": int(grouped.ngroups),
        "rows_per_sample": {str(int(k)): int(v) for k, v in depth_counts.items()},
        "ammonia_exactly_0_001_share": float((data["Unionised Ammonia (mg/L)"] == 0.001).mean()),
        "share_of_samples_with_identical_value_across_depths": identical,
        "label_rule": "Final_Score < 0.6 -> Không nuôi được; 0.6 <= score < 0.8 -> Trung tính; score >= 0.8 -> Nuôi được",
        "label_matches_rule": True,
    }


def main() -> None:
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    data = load_hk()
    train = data[data["Year"] <= TRAIN_END_YEAR]
    test = data[data["Year"] >= TRAIN_END_YEAR + 1]
    if train.empty or test.empty:
        raise ValueError("Temporal split produced an empty train or test set.")

    numeric = [feature for feature in WATER_FEATURES if feature != "Depth"]
    forest = make_forest(numeric)
    forest.fit(train[WATER_FEATURES], train["Evaluation_Label"])
    predicted = forest.predict(test[WATER_FEATURES])
    y_test = test["Evaluation_Label"]

    logistic = make_logistic(numeric)
    logistic.fit(train[WATER_FEATURES], train["Evaluation_Label"])
    logistic_predicted = logistic.predict(test[WATER_FEATURES])
    majority_predicted = majority_predictions(train["Evaluation_Label"], y_test)

    sediment_columns = numeric + SEDIMENT_FEATURES
    sediment_complete = data.dropna(subset=SEDIMENT_FEATURES)
    sediment_train = sediment_complete[sediment_complete["Year"] <= TRAIN_END_YEAR]
    sediment_test = sediment_complete[sediment_complete["Year"] >= TRAIN_END_YEAR + 1]
    sediment_features = sediment_columns + ["Depth"]
    sediment_forest = make_forest(sediment_columns)
    sediment_forest.fit(sediment_train[sediment_features], sediment_train["Evaluation_Label"])
    sediment_predicted = sediment_forest.predict(sediment_test[sediment_features])
    water_on_same_rows = forest.predict(sediment_test[WATER_FEATURES])

    sample_actual, sample_predicted = sample_predictions(test, y_test, predicted)
    comparison = pd.DataFrame([
        classification_row("majority_class", y_test, majority_predicted, len(test)),
        classification_row("logistic_regression", y_test, logistic_predicted, len(test)),
        classification_row("random_forest_water", y_test, predicted, len(test)),
        classification_row("random_forest_water_same_sediment_rows", sediment_test["Evaluation_Label"], water_on_same_rows, len(sediment_test)),
        classification_row("random_forest_water_plus_sediment", sediment_test["Evaluation_Label"], sediment_predicted, len(sediment_test)),
        classification_row("random_forest_water_by_sample", sample_actual, sample_predicted, len(sample_actual)),
    ])

    matrix = pd.DataFrame(
        confusion_matrix(y_test, predicted, labels=LABELS),
        index=LABELS,
        columns=LABELS,
    )
    class_table = per_class_table(y_test, predicted)
    importance = feature_importance(forest)
    yearly = yearly_table(test, y_test, predicted)
    quality = data_quality(data)
    bad_label = "Không nuôi được"
    summary = {
        "seed": SEED,
        "train_through_year": TRAIN_END_YEAR,
        "test_years": "2020-2024",
        "random_forest_params": {key: value for key, value in RF_PARAMS.items() if key != "n_jobs"},
        "deployed_features": WATER_FEATURES,
        "excluded_from_deployed_model": ["Final_Score", "Sample No", "Station", "Dates", "Sed_Station", *SEDIMENT_FEATURES],
        "train_rows": int(len(train)),
        "test_rows": int(len(test)),
        "train_bad_class_share": float((train["Evaluation_Label"] == bad_label).mean()),
        "test_bad_class_share": float((y_test == bad_label).mean()),
        "data_quality": quality,
        "class_metrics": class_table.to_dict(orient="records"),
        "comparison": comparison.to_dict(orient="records"),
    }

    joblib.dump(forest, MODEL_PATH, compress=3)
    matrix.to_csv(REPORT_DIR / "confusion_matrix.csv", encoding="utf-8-sig")
    class_table.to_csv(REPORT_DIR / "class_metrics.csv", index=False, encoding="utf-8-sig")
    comparison.to_csv(REPORT_DIR / "model_comparison.csv", index=False, encoding="utf-8-sig")
    importance.to_csv(REPORT_DIR / "feature_importance.csv", index=False, encoding="utf-8-sig")
    yearly.to_csv(REPORT_DIR / "yearly_performance.csv", index=False, encoding="utf-8-sig")
    (REPORT_DIR / "training_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(comparison.round(4).to_string(index=False))
    print(class_table.round(4).to_string(index=False))
    print(f"Saved {MODEL_PATH}")


if __name__ == "__main__":
    main()
