"""Train deployable Oyster/Cobia classifiers and sensor imputation models.

The source files are explicitly named as rule-based augmented data. Reports
and model manifests retain that limitation; no score_overall field is used as
an input because it is closely related to the generated label.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestRegressor
from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    mean_absolute_error,
    mean_squared_error,
    r2_score,
)


ROOT = Path(__file__).resolve().parents[1]
MODEL_DIR = ROOT / "models" / "saved" / "product"
REPORT_DIR = ROOT / "reports" / "product_models"
DATASETS = {
    "oyster": {
        "train": ROOT / "data/raw/oyster/data_aug_full_rule_50k_train.csv",
        "test": ROOT / "data/raw/oyster/data_aug_full_rule_50k_test(1).csv",
        "sensors": ["Nhiệt độ nước biển", "pH", "DO", "Độ mặn"],
        "imputation_targets": ["TSS", "NH3", "BOD5"],
    },
    "cobia": {
        "train": ROOT / "data/raw/cobia/data_aug_full_rule_50k_train(1).csv",
        "test": ROOT / "data/raw/cobia/data_aug_full_rule_50k_test(2).csv",
        "sensors": ["Độ mặn", "pH", "Nhiệt độ nước biển", "DO"],
        "imputation_targets": [
            "Tổng chất rắn lơ lửng (TSS)",
            "Amoni (NH4+)",
            "Phosphat (PO43- tính theo P)",
        ],
    },
}


def rmse(y_true, y_pred) -> float:
    return float(np.sqrt(mean_squared_error(y_true, y_pred)))


def train_one(species: str, config: dict) -> tuple[list[dict], list[dict], dict]:
    train_path: Path = config["train"]
    test_path: Path = config["test"]
    if not train_path.exists() or not test_path.exists():
        raise FileNotFoundError(f"Missing dataset for {species}: {train_path} or {test_path}")
    train = pd.read_csv(train_path)
    test = pd.read_csv(test_path)
    if "label3" not in train or "label3" not in test:
        raise ValueError(f"{species}: expected source label column 'label3'.")

    target_col = "label3"
    excluded = {target_col, "score_overall"}
    features = [c for c in train.columns if c not in excluded]
    missing = sorted(set(features) - set(test.columns))
    if missing:
        raise ValueError(f"{species}: test file is missing features: {missing}")
    if train[features].isna().any().any() or test[features].isna().any().any():
        raise ValueError(f"{species}: missing feature values found; define an explicit policy before training.")
    if not all(pd.api.types.is_numeric_dtype(train[c]) for c in features):
        raise ValueError(f"{species}: this deployment baseline expects numeric model inputs.")

    labels = sorted(train[target_col].dropna().unique().tolist())
    unknown_test_labels = sorted(set(test[target_col].dropna().unique()) - set(labels))
    if unknown_test_labels:
        raise ValueError(f"{species}: test contains unseen labels: {unknown_test_labels}")

    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    model_id = f"{species}_histgradient_v1"
    classifier = HistGradientBoostingClassifier(
        max_iter=200,
        learning_rate=0.08,
        max_leaf_nodes=31,
        l2_regularization=1.0,
        random_state=42,
    )
    classifier.fit(train[features], train[target_col])
    predictions = classifier.predict(test[features])
    probabilities = classifier.predict_proba(test[features])
    class_order = classifier.classes_.tolist()
    metrics = {
        "Species": species,
        "Model_ID": model_id,
        "Train_Rows": len(train),
        "Test_Rows": len(test),
        "Features": len(features),
        "Accuracy": float(accuracy_score(test[target_col], predictions)),
        "Macro_F1": float(f1_score(test[target_col], predictions, average="macro", zero_division=0)),
        "Weighted_F1": float(f1_score(test[target_col], predictions, average="weighted", zero_division=0)),
        "Balanced_Accuracy": float(balanced_accuracy_score(test[target_col], predictions)),
        "Mean_Max_Class_Probability": float(probabilities.max(axis=1).mean()),
        "Dataset_Provenance": "rule-based augmented dataset; not field sensor validation",
    }
    report = classification_report(test[target_col], predictions, labels=class_order, zero_division=0)
    (REPORT_DIR / f"{species}_classification_report.txt").write_text(report, encoding="utf-8")
    pd.DataFrame(
        confusion_matrix(test[target_col], predictions, labels=class_order),
        index=class_order,
        columns=class_order,
    ).to_csv(REPORT_DIR / f"{species}_confusion_matrix.csv", encoding="utf-8-sig")

    classifier_path = MODEL_DIR / f"{model_id}.joblib"
    joblib.dump(classifier, classifier_path, compress=3)
    model_manifest = {
        "model_id": model_id,
        "species": species,
        "task": "classification",
        "artifact": str(classifier_path.relative_to(ROOT)).replace("\\", "/"),
        "features": features,
        "feature_ranges": {
            feature: {"min": float(train[feature].min()), "max": float(train[feature].max())}
            for feature in features
        },
        "labels": class_order,
        "training_rows": len(train),
        "evaluation_rows": len(test),
        "dataset_train": str(train_path.relative_to(ROOT)).replace("\\", "/"),
        "dataset_test": str(test_path.relative_to(ROOT)).replace("\\", "/"),
        "provenance": "rule-based augmented dataset; not field sensor validation",
        "metrics": metrics,
        "parameters": classifier.get_params(deep=False),
    }

    imputation_results = []
    missing_sensors = sorted(set(config["sensors"]) - set(features))
    if missing_sensors:
        raise ValueError(f"{species}: required sensor features absent: {missing_sensors}")
    for target in config["imputation_targets"]:
        if target not in train or target not in test:
            raise ValueError(f"{species}: imputation target not found: {target}")
        regressor = RandomForestRegressor(
            n_estimators=100,
            min_samples_leaf=3,
            max_features=1.0,
            random_state=42,
            n_jobs=-1,
        )
        regressor.fit(train[config["sensors"]], train[target])
        pred = regressor.predict(test[config["sensors"]])
        truth = test[target].to_numpy()
        baseline = np.full_like(truth, float(train[target].median()), dtype=float)
        row = {
            "Species": species,
            "Target": target,
            "Input_Sensors": ";".join(config["sensors"]),
            "Train_Rows": len(train),
            "Test_Rows": len(test),
            "MAE": float(mean_absolute_error(truth, pred)),
            "RMSE": rmse(truth, pred),
            "R2": float(r2_score(truth, pred)),
            "Median_Baseline_MAE": float(mean_absolute_error(truth, baseline)),
            "Median_Baseline_RMSE": rmse(truth, baseline),
            "Beats_Median_Baseline_MAE": bool(mean_absolute_error(truth, pred) < mean_absolute_error(truth, baseline)),
            "Dataset_Provenance": "rule-based augmented dataset; artificial missing evaluation",
        }
        imputation_results.append(row)
        imputation_id = f"{species}_impute_{len(imputation_results)}_v1"
        artifact = MODEL_DIR / f"{imputation_id}.joblib"
        joblib.dump(regressor, artifact, compress=3)
        model_manifest[imputation_id] = {
            "model_id": imputation_id,
            "task": "regression_imputation",
            "target": target,
            "features": config["sensors"],
            "sensor_ranges": {
                feature: {"min": float(train[feature].min()), "max": float(train[feature].max())}
                for feature in config["sensors"]
            },
            "training_target_min": float(train[target].min()),
            "training_target_max": float(train[target].max()),
            "artifact": str(artifact.relative_to(ROOT)).replace("\\", "/"),
            "train_rows": len(train),
            "test_rows": len(test),
            "metrics": row,
            "provenance": "rule-based augmented dataset; artificial missing evaluation",
        }

    return [metrics], imputation_results, {species: model_manifest}


def main() -> None:
    previous_manifest_path = MODEL_DIR / "manifest.json"
    previous_manifest = (
        json.loads(previous_manifest_path.read_text(encoding="utf-8"))
        if previous_manifest_path.exists() else {}
    )
    classification = []
    imputation = []
    manifests = {}
    for species, config in DATASETS.items():
        print(f"Training {species} models ...", flush=True)
        cls_rows, imp_rows, manifest = train_one(species, config)
        classification.extend(cls_rows)
        imputation.extend(imp_rows)
        previous_sensor = previous_manifest.get(species, {}).get("sensor_classifier")
        if previous_sensor:
            manifest[species]["sensor_classifier"] = previous_sensor
        manifests.update(manifest)
        row = cls_rows[0]
        print(
            f"  classifier Macro F1={row['Macro_F1']:.4f}; "
            f"Balanced Accuracy={row['Balanced_Accuracy']:.4f}"
        )
    pd.DataFrame(classification).to_csv(REPORT_DIR / "classification_metrics.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame(imputation).to_csv(REPORT_DIR / "imputation_metrics.csv", index=False, encoding="utf-8-sig")
    (MODEL_DIR / "manifest.json").write_text(json.dumps(manifests, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Models: {MODEL_DIR}")
    print(f"Reports: {REPORT_DIR}")


if __name__ == "__main__":
    main()
