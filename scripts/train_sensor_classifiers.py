"""Train four-sensor preliminary classifiers on the existing train/test files.

This adds alternative sensor-only models without replacing the full-feature
classifiers or their reports. Results remain labeled as augmented benchmark
evaluation rather than field validation.
"""

from __future__ import annotations

import json
from pathlib import Path

import joblib
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
)


ROOT = Path(__file__).resolve().parents[1]
MODEL_DIR = ROOT / "models" / "saved" / "product"
REPORT_DIR = ROOT / "reports" / "product_models"
DATASETS = {
    "oyster": {
        "train": ROOT / "data/raw/oyster/data_aug_full_rule_50k_train.csv",
        "test": ROOT / "data/raw/oyster/data_aug_full_rule_50k_test(1).csv",
        "features": ["Nhiệt độ nước biển", "pH", "DO", "Độ mặn"],
    },
    "cobia": {
        "train": ROOT / "data/raw/cobia/data_aug_full_rule_50k_train(1).csv",
        "test": ROOT / "data/raw/cobia/data_aug_full_rule_50k_test(2).csv",
        "features": ["Độ mặn", "pH", "Nhiệt độ nước biển", "DO"],
    },
}


def train_one(species: str, config: dict) -> dict:
    train = pd.read_csv(config["train"])
    test = pd.read_csv(config["test"])
    features = config["features"]
    for frame, split in ((train, "train"), (test, "test")):
        missing = set(features + ["label3"]) - set(frame.columns)
        if missing:
            raise ValueError(f"{species} {split} file is missing columns: {sorted(missing)}")
        if frame[features + ["label3"]].isna().any().any():
            raise ValueError(f"{species} {split} sensor inputs/labels contain missing values")
    labels = sorted(train["label3"].unique().tolist())
    if set(test["label3"].unique()) - set(labels):
        raise ValueError(f"{species} test split contains labels not present in train")

    model_id = f"{species}_sensor_histgradient_v1"
    model = HistGradientBoostingClassifier(
        max_iter=200,
        learning_rate=0.08,
        max_leaf_nodes=31,
        l2_regularization=1.0,
        random_state=42,
    )
    model.fit(train[features], train["label3"])
    predicted = model.predict(test[features])
    probabilities = model.predict_proba(test[features])
    metrics = {
        "Species": species,
        "Model_ID": model_id,
        "Input_Mode": "sensor_only",
        "Train_Rows": len(train),
        "Test_Rows": len(test),
        "Features": len(features),
        "Accuracy": float(accuracy_score(test["label3"], predicted)),
        "Macro_F1": float(f1_score(test["label3"], predicted, average="macro", zero_division=0)),
        "Weighted_F1": float(f1_score(test["label3"], predicted, average="weighted", zero_division=0)),
        "Balanced_Accuracy": float(balanced_accuracy_score(test["label3"], predicted)),
        "Mean_Max_Class_Probability": float(probabilities.max(axis=1).mean()),
        "Dataset_Provenance": "rule-based augmented dataset; sensor-only benchmark; not field validation",
    }

    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    artifact = MODEL_DIR / f"{model_id}.joblib"
    joblib.dump(model, artifact, compress=3)
    class_order = model.classes_.tolist()
    (REPORT_DIR / f"{species}_sensor_classification_report.txt").write_text(
        classification_report(test["label3"], predicted, labels=class_order, zero_division=0),
        encoding="utf-8",
    )
    pd.DataFrame(
        confusion_matrix(test["label3"], predicted, labels=class_order),
        index=class_order,
        columns=class_order,
    ).to_csv(REPORT_DIR / f"{species}_sensor_confusion_matrix.csv", encoding="utf-8-sig")
    return {
        "model_id": model_id,
        "species": species,
        "task": "classification",
        "mode": "sensor_only",
        "artifact": str(artifact.relative_to(ROOT)).replace("\\", "/"),
        "features": features,
        "feature_ranges": {
            feature: {"min": float(train[feature].min()), "max": float(train[feature].max())}
            for feature in features
        },
        "labels": [str(label) for label in class_order],
        "training_rows": len(train),
        "evaluation_rows": len(test),
        "dataset_train": str(config["train"].relative_to(ROOT)).replace("\\", "/"),
        "dataset_test": str(config["test"].relative_to(ROOT)).replace("\\", "/"),
        "provenance": "rule-based augmented dataset; sensor-only benchmark; not field validation",
        "metrics": metrics,
        "parameters": model.get_params(deep=False),
    }


def main() -> None:
    manifest_path = MODEL_DIR / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    metric_rows = []
    for species, config in DATASETS.items():
        entry = train_one(species, config)
        manifest[species]["sensor_classifier"] = entry
        metric_rows.append(entry["metrics"])
        print(
            f"{species}: sensor-only Macro F1={entry['metrics']['Macro_F1']:.4f}; "
            f"Balanced Accuracy={entry['metrics']['Balanced_Accuracy']:.4f}"
        )
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    pd.DataFrame(metric_rows).to_csv(
        REPORT_DIR / "sensor_classification_metrics.csv", index=False, encoding="utf-8-sig"
    )


if __name__ == "__main__":
    main()
