"""Startup-loaded model registry and checked inference interfaces."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

import joblib
import numpy as np

from backend.app.core.config import MODEL_DIR, PRODUCT_MODEL_DIR, ROOT
from src.forecasting.hk_monthly import FORECAST_FEATURES

logger = logging.getLogger(__name__)

HK_FEATURES = [
    "Unionised Ammonia (mg/L)", "Temperature (°C)", "Suspended Solids (mg/L)",
    "Secchi Disc Depth (M)", "Salinity (psu)", "pH",
    "Orthophosphate Phosphorus (mg/L)", "Faecal Coliforms (cfu/100mL)",
    "Dissolved Oxygen (mg/L)", "5-day Biochemical Oxygen Demand (mg/L)", "Depth",
]
HK_CLASSIFIER_KEY = "hk_random_forest_temporal_v1"


class ModelUnavailable(RuntimeError):
    pass


class ModelInputError(ValueError):
    pass


def validate_measurement(feature: str, numeric: float, bounds: dict | None = None) -> None:
    """Reject values that cannot occur for the feature.

    pH is a physical scale. Other features may be slightly negative only when the
    published training range itself extends below zero, as with measurement noise
    on Pb and NH3.
    """
    if not np.isfinite(numeric):
        raise ModelInputError(f"Feature {feature!r} must be finite.")
    if feature == "pH":
        if not 0 < numeric <= 14:
            raise ModelInputError(f"Feature {feature!r} must be between 0 and 14.")
        return
    if numeric < 0:
        floor = float(bounds["min"]) if bounds and bounds.get("min") is not None else 0.0
        if floor >= 0 or numeric < floor:
            if floor >= 0:
                raise ModelInputError(f"Feature {feature!r} cannot be negative.")
            raise ModelInputError(f"Feature {feature!r} is below the training minimum {floor}.")


class ModelRegistry:
    def __init__(self) -> None:
        self.classifiers: dict[str, dict[str, Any]] = {}
        self.sensor_classifiers: dict[str, dict[str, Any]] = {}
        self.imputers: dict[str, dict[str, Any]] = {}
        self.load_errors: dict[str, str] = {}

    @staticmethod
    def _load_artifact(relative_path: str):
        artifact = (ROOT / relative_path).resolve()
        if not artifact.is_relative_to(ROOT.resolve()) or not artifact.exists():
            raise FileNotFoundError(f"Model artifact missing or outside project: {relative_path}")
        return joblib.load(artifact)

    def load_all(self) -> None:
        self.classifiers.clear()
        self.sensor_classifiers.clear()
        self.imputers.clear()
        self.load_errors.clear()
        hk_path = MODEL_DIR / "random_forest_hk_temporal_split.joblib"
        try:
            model = joblib.load(hk_path)
            self.classifiers["hk"] = {
                "model": model,
                "model_id": HK_CLASSIFIER_KEY,
                "features": HK_FEATURES,
                "labels": [str(label) for label in model.classes_],
                "provenance": "HK monitoring data, trained through 2019; held-out period was 2020-2024",
                "source": "data/raw/hk/HK-dataset-final.csv",
                "feature_ranges": {},
            }
        except Exception as exc:
            self.load_errors["hk_classifier"] = str(exc)
            logger.exception("Could not load HK classifier")

        manifest_path = PRODUCT_MODEL_DIR / "manifest.json"
        if not manifest_path.exists():
            self.load_errors["species_models"] = "models/saved/product/manifest.json not found"
            return
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
        except Exception as exc:
            self.load_errors["species_manifest"] = str(exc)
            return

        for species, entries in manifest.items():
            classifier_info = entries
            try:
                self.classifiers[species] = {
                    "model": self._load_artifact(classifier_info["artifact"]),
                    "model_id": classifier_info["model_id"],
                    "features": classifier_info["features"],
                    "labels": classifier_info["labels"],
                    "provenance": classifier_info["provenance"],
                    "source": classifier_info["dataset_train"],
                    "metrics": classifier_info["metrics"],
                    "feature_ranges": classifier_info.get("feature_ranges", {}),
                }
            except Exception as exc:
                self.load_errors[f"{species}_classifier"] = str(exc)
                logger.exception("Could not load %s classifier", species)
            sensor_info = entries.get("sensor_classifier")
            if sensor_info:
                try:
                    self.sensor_classifiers[species] = {
                        "model": self._load_artifact(sensor_info["artifact"]),
                        "model_id": sensor_info["model_id"],
                        "features": sensor_info["features"],
                        "labels": sensor_info["labels"],
                        "provenance": sensor_info["provenance"],
                        "source": sensor_info["dataset_train"],
                        "metrics": sensor_info["metrics"],
                        "feature_ranges": sensor_info.get("feature_ranges", {}),
                        "mode": "sensor_only",
                    }
                except Exception as exc:
                    self.load_errors[f"{species}_sensor_classifier"] = str(exc)
                    logger.exception("Could not load %s sensor-only classifier", species)
            for key, info in entries.items():
                if not isinstance(info, dict) or info.get("task") != "regression_imputation":
                    continue
                try:
                    self.imputers.setdefault(species, {})[info["target"]] = {
                        "model": self._load_artifact(info["artifact"]),
                        "model_id": info["model_id"],
                        "features": info["features"],
                        "metrics": info["metrics"],
                        "provenance": info["provenance"],
                        "sensor_ranges": info.get("sensor_ranges", {}),
                        "training_target_min": info.get("training_target_min"),
                        "training_target_max": info.get("training_target_max"),
                    }
                except Exception as exc:
                    self.load_errors[f"{species}_imputer_{key}"] = str(exc)
                    logger.exception("Could not load %s imputer %s", species, key)

    def classify(self, species: str, values: dict[str, Any], input_mode: str = "full") -> dict[str, Any]:
        if input_mode not in {"full", "sensor_only"}:
            raise ModelInputError(f"Unsupported input mode: {input_mode}")
        model_set = self.sensor_classifiers if input_mode == "sensor_only" else self.classifiers
        model_info = model_set.get(species)
        if not model_info:
            raise ModelUnavailable(f"Classifier for {species!r} in mode {input_mode!r} is unavailable.")
        features = model_info["features"]
        missing = [feature for feature in features if feature not in values or values[feature] is None]
        extra = [key for key in values if key not in features]
        if missing:
            raise ModelInputError(f"Missing required model features: {missing}")
        if extra:
            raise ModelInputError(f"Unsupported input fields: {extra}")
        row = {}
        range_warnings = []
        for feature in features:
            value = values[feature]
            if feature == "Depth" and species == "hk":
                if not isinstance(value, str) or value not in {"Surface Water", "Middle Water", "Bottom Water"}:
                    raise ModelInputError("Depth must be Surface Water, Middle Water or Bottom Water.")
                row[feature] = value
            else:
                try:
                    numeric = float(value)
                except (TypeError, ValueError) as exc:
                    raise ModelInputError(f"Feature {feature!r} must be numeric.") from exc
                validate_measurement(feature, numeric, model_info.get("feature_ranges", {}).get(feature))
                row[feature] = numeric
                bounds = model_info.get("feature_ranges", {}).get(feature)
                if bounds and (numeric < bounds["min"] or numeric > bounds["max"]):
                    range_warnings.append(f"{feature} is outside training range [{bounds['min']}, {bounds['max']}].")
        try:
            import pandas as pd

            frame = pd.DataFrame([row], columns=features)
            model = model_info["model"]
            label = str(model.predict(frame)[0])
            probabilities = model.predict_proba(frame)[0]
        except Exception as exc:
            raise ModelInputError(f"Model rejected the input schema: {exc}") from exc
        return {
            "species": species,
            "input_mode": input_mode,
            "label": label,
            "probabilities": {str(c): float(p) for c, p in zip(model.classes_, probabilities)},
            "model_id": model_info["model_id"],
            "provenance": model_info["provenance"],
            "input_range_warnings": range_warnings,
        }

    def impute(self, species: str, values: dict[str, Any]) -> list[dict[str, Any]]:
        targets = self.imputers.get(species)
        if not targets:
            raise ModelUnavailable(f"Imputation models for {species!r} are unavailable.")
        supported_features = set(next(iter(targets.values()))["features"])
        extras = [key for key in values if key not in supported_features]
        if extras:
            raise ModelInputError(f"Unsupported sensor input fields: {extras}")
        outputs = []
        for target, info in targets.items():
            missing = [feature for feature in info["features"] if feature not in values or values[feature] is None]
            if missing:
                raise ModelInputError(f"{species} imputation requires measured sensor features: {missing}")
            try:
                import pandas as pd

                numeric_values = {}
                for feature in info["features"]:
                    try:
                        numeric_values[feature] = float(values[feature])
                    except (TypeError, ValueError) as exc:
                        raise ModelInputError(f"Feature {feature!r} must be numeric.") from exc
                    validate_measurement(feature, numeric_values[feature], info.get("sensor_ranges", {}).get(feature))
                row = pd.DataFrame([numeric_values], columns=info["features"])
                predicted = float(info["model"].predict(row)[0])
            except ModelInputError:
                raise
            except Exception as exc:
                raise ModelInputError(f"Could not impute {target!r}: {exc}") from exc
            metric = info["metrics"]
            outside = predicted < 0 and target not in {"pH"}
            input_range_warnings = []
            for feature in info.get("features", []):
                bounds = info.get("sensor_ranges", {}).get(feature)
                if bounds and not (bounds["min"] <= float(values[feature]) <= bounds["max"]):
                    input_range_warnings.append(f"{feature} is outside training range [{bounds['min']}, {bounds['max']}].")
            target_min = info.get("training_target_min")
            target_max = info.get("training_target_max")
            if target_min is not None and target_max is not None and not (target_min <= predicted <= target_max):
                outside = True
            outputs.append({
                "target": target,
                "value": predicted,
                "source": "ai_imputed",
                "model_id": info["model_id"],
                "validation": {
                    "mae": metric["MAE"],
                    "rmse": metric["RMSE"],
                    "r2": metric["R2"],
                    "beats_median_baseline_mae": metric["Beats_Median_Baseline_MAE"],
                },
                "warning": "Estimate from artificially masked augmented data; not a measured sensor value.",
                "range_warning": "Prediction is outside the target training range or is negative; review before use." if outside else None,
                "input_range_warnings": input_range_warnings,
            })
        return outputs

    def list_models(self) -> list[dict[str, Any]]:
        records = []
        for species, info in self.classifiers.items():
            records.append({
                "model_id": info["model_id"], "species": species, "task": "classification",
                "mode": "full",
                "features": info["features"], "labels": info["labels"], "provenance": info["provenance"],
                "metrics": info.get("metrics"), "loaded": True,
            })
        for species, info in self.sensor_classifiers.items():
            records.append({
                "model_id": info["model_id"], "species": species, "task": "classification",
                "mode": "sensor_only", "features": info["features"], "labels": info["labels"],
                "provenance": info["provenance"], "metrics": info.get("metrics"), "loaded": True,
            })
        for species, targets in self.imputers.items():
            for target, info in targets.items():
                records.append({
                    "model_id": info["model_id"], "species": species, "task": "regression_imputation",
                    "target": target, "features": info["features"], "provenance": info["provenance"],
                    "metrics": info["metrics"], "loaded": True,
                })
        return records


registry = ModelRegistry()

