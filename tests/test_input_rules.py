"""Input rules stated in the report, without loading saved models."""

import unittest

import numpy as np
from pydantic import ValidationError

from backend.app.schemas import ClassificationRequest, MonitoringRequest
from backend.app.services.models import ModelInputError, validate_measurement
from src.data.hk_schema import label_from_score


class LabelRuleTests(unittest.TestCase):
    def test_final_score_thresholds(self):
        self.assertEqual(label_from_score(0.0), "Không nuôi được")
        self.assertEqual(label_from_score(0.599), "Không nuôi được")
        self.assertEqual(label_from_score(0.6), "Trung tính")
        self.assertEqual(label_from_score(0.799), "Trung tính")
        self.assertEqual(label_from_score(0.8), "Nuôi được")
        self.assertEqual(label_from_score(0.93), "Nuôi được")


class MeasurementRuleTests(unittest.TestCase):
    def test_ph_must_lie_between_zero_and_fourteen(self):
        validate_measurement("pH", 8.1, None)
        for value in (0.0, -0.1, 14.1, float("nan"), float("inf")):
            with self.subTest(value=value):
                with self.assertRaises(ModelInputError):
                    validate_measurement("pH", value, None)

    def test_negative_value_needs_a_negative_training_minimum(self):
        with self.assertRaisesRegex(ModelInputError, "cannot be negative"):
            validate_measurement("DO", -0.1, None)
        validate_measurement("Pb", -0.0002, {"min": -0.0004, "max": 0.2})
        with self.assertRaisesRegex(ModelInputError, "training minimum"):
            validate_measurement("Pb", -1.0, {"min": -0.0004, "max": 0.2})

    def test_non_finite_values_are_rejected(self):
        with self.assertRaises(ModelInputError):
            validate_measurement("Temperature (°C)", np.inf, None)


class RequestModeTests(unittest.TestCase):
    def test_hk_sensor_only_is_rejected_by_both_classification_requests(self):
        for model in (ClassificationRequest, MonitoringRequest):
            with self.subTest(model=model.__name__):
                with self.assertRaises(ValidationError):
                    model(species="hk", input_mode="sensor_only", values={"pH": 8.0})


if __name__ == "__main__":
    unittest.main()
