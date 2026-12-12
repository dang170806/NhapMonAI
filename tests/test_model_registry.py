import unittest

import numpy as np

from backend.app.services.models import ModelInputError, ModelRegistry


class FakeClassifier:
    classes_ = np.array(["bad", "good"])

    def predict(self, frame):
        return np.array(["good"])

    def predict_proba(self, frame):
        return np.array([[0.15, 0.85]])


class FakeRegressor:
    def predict(self, frame):
        return np.array([12.5])


class ModelRegistryTests(unittest.TestCase):
    def setUp(self):
        self.registry = ModelRegistry()
        self.registry.classifiers["oyster"] = {
            "model": FakeClassifier(),
            "model_id": "oyster_test_v1",
            "features": ["pH"],
            "labels": ["bad", "good"],
            "provenance": "unit test fixture",
        }

    def test_classifier_returns_label_probabilities_and_version(self):
        result = self.registry.classify("oyster", {"pH": 7.8})
        self.assertEqual(result["label"], "good")
        self.assertAlmostEqual(result["probabilities"]["good"], 0.85)
        self.assertEqual(result["model_id"], "oyster_test_v1")

    def test_sensor_only_classifier_uses_its_own_feature_schema(self):
        self.registry.sensor_classifiers["oyster"] = {
            "model": FakeClassifier(), "model_id": "oyster_sensor_test_v1",
            "features": ["DO"], "labels": ["bad", "good"],
            "provenance": "unit test fixture", "mode": "sensor_only",
        }
        result = self.registry.classify("oyster", {"DO": 6.0}, input_mode="sensor_only")
        self.assertEqual(result["input_mode"], "sensor_only")
        self.assertEqual(result["model_id"], "oyster_sensor_test_v1")

    def test_trained_oyster_sensor_classifier_and_imputers_load_together(self):
        registry = ModelRegistry()
        registry.load_all()
        self.assertIn("oyster", registry.sensor_classifiers)
        self.assertFalse(registry.load_errors)
        values = {"Nhiệt độ nước biển": 26.3679, "pH": 7.9945, "DO": 5.2961, "Độ mặn": 12.3685}
        result = registry.classify("oyster", values, input_mode="sensor_only")
        estimates = registry.impute("oyster", values)
        self.assertIn(result["label"], registry.sensor_classifiers["oyster"]["labels"])
        self.assertEqual(len(estimates), 3)
        self.assertTrue(all(row["source"] == "ai_imputed" for row in estimates))

    def test_classifier_rejects_missing_and_extra_features(self):
        with self.assertRaises(ModelInputError):
            self.registry.classify("oyster", {})
        with self.assertRaises(ModelInputError):
            self.registry.classify("oyster", {"pH": 7.8, "score_overall": 0.9})

    def test_classifier_rejects_negative_measurements(self):
        self.registry.classifiers["oyster"]["features"] = ["DO"]
        with self.assertRaisesRegex(ModelInputError, "cannot be negative"):
            self.registry.classify("oyster", {"DO": -0.1})

    def test_classifier_rejects_non_physical_ph_and_allows_training_range_noise(self):
        with self.assertRaisesRegex(ModelInputError, "between 0 and 14"):
            self.registry.classify("oyster", {"pH": -0.2})
        self.registry.classifiers["oyster"]["features"] = ["Pb"]
        self.registry.classifiers["oyster"]["feature_ranges"] = {"Pb": {"min": -0.0004, "max": 0.2}}
        result = self.registry.classify("oyster", {"Pb": -0.0002})
        self.assertEqual(result["label"], "good")
        with self.assertRaisesRegex(ModelInputError, "training minimum"):
            self.registry.classify("oyster", {"Pb": -1.0})

    def test_imputation_marks_output_as_ai_estimate(self):
        self.registry.imputers["oyster"] = {
            "TSS": {
                "model": FakeRegressor(),
                "model_id": "oyster_impute_tss_v1",
                "features": ["pH"],
                "metrics": {"MAE": 1.0, "RMSE": 2.0, "R2": 0.6, "Beats_Median_Baseline_MAE": True},
                "provenance": "unit test fixture",
            }
        }
        output = self.registry.impute("oyster", {"pH": 7.8})[0]
        self.assertEqual(output["source"], "ai_imputed")
        self.assertEqual(output["value"], 12.5)
        self.assertEqual(output["model_id"], "oyster_impute_tss_v1")

    def test_imputation_rejects_negative_sensor_inputs_and_unused_fields(self):
        self.registry.imputers["oyster"] = {
            "TSS": {
                "model": FakeRegressor(), "model_id": "oyster_impute_tss_v1",
                "features": ["DO"], "metrics": {"MAE": 1.0, "RMSE": 2.0, "R2": 0.6,
                                                     "Beats_Median_Baseline_MAE": True},
                "provenance": "unit test fixture",
            }
        }
        with self.assertRaisesRegex(ModelInputError, "cannot be negative"):
            self.registry.impute("oyster", {"DO": -1.0})
        with self.assertRaisesRegex(ModelInputError, "Unsupported sensor"):
            self.registry.impute("oyster", {"DO": 5.0, "score_overall": 99})


if __name__ == "__main__":
    unittest.main()
