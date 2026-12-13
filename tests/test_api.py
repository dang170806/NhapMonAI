import unittest

from pydantic import ValidationError

from backend.app.main import app
from backend.app.api.v1 import _metrics_tables
from backend.app.schemas import ClassificationRequest, ForecastRequest, MonitoringRequest


class ApiSmokeTests(unittest.TestCase):
    def test_application_exposes_required_openapi_routes(self):
        spec = app.openapi()
        expected = {
            "/api/v1/health", "/api/v1/stations", "/api/v1/sensor/complete",
            "/api/v1/predictions/{species}", "/api/v1/monitoring/analyze",
            "/api/v1/forecast", "/api/v1/records", "/api/v1/metrics", "/api/v1/models",
        }
        self.assertTrue(expected.issubset(set(spec["paths"])))
        self.assertEqual(spec["info"]["version"], "1.0.0")

    def test_evaluation_matrices_and_feature_importance_are_available(self):
        metrics = _metrics_tables()
        self.assertEqual(len(metrics["hk_temporal_confusion_matrix"]), 9)
        self.assertEqual(len(metrics["oyster_confusion_matrix"]), 9)
        self.assertEqual(len(metrics["cobia_confusion_matrix"]), 9)
        self.assertTrue(metrics["hk_temporal_feature_importance"])
        self.assertNotIn("model_comparison", metrics)
        self.assertNotIn("hk_baseline_feature_importance", metrics)
        self.assertTrue(all(row["Model"] == "random_forest_hk_temporal_split" for row in metrics["hk_temporal_feature_importance"]))

    def test_hk_sensor_only_mode_is_rejected(self):
        for model in (ClassificationRequest, MonitoringRequest):
            with self.subTest(model=model.__name__):
                with self.assertRaises(ValidationError):
                    model(species="hk", input_mode="sensor_only", values={"pH": 8.0})

    def test_forecast_request_accepts_one_feature_or_a_list(self):
        single = ForecastRequest(station="SM1", feature="pH")
        self.assertEqual(single.features, ["pH"])
        many = ForecastRequest(station="SM1", features=["pH", "Temperature (°C)"])
        self.assertEqual(many.features, ["pH", "Temperature (°C)"])
        self.assertIsNone(many.feature)
        with self.assertRaises(ValidationError):
            ForecastRequest(station="SM1")


if __name__ == "__main__":
    unittest.main()
