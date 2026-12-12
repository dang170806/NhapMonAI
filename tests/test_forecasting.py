import unittest
from unittest.mock import patch

import pandas as pd

from src.forecasting.hk_monthly import forecast_three_months


class ForecastingTests(unittest.TestCase):
    def test_forecast_uses_last_observation_and_calendar_horizons(self):
        months = pd.period_range("2023-01", periods=24, freq="M")
        frame = pd.DataFrame({
            "Station": ["TEST-STATION"] * len(months),
            "Month": months,
            "Temperature (°C)": [float(i) for i in range(len(months))],
        })
        methods = {("Temperature (°C)", horizon): "last_value" for horizon in (1, 2, 3)}
        with patch("src.forecasting.hk_monthly.load_monthly_hk", return_value=frame), patch(
            "src.forecasting.hk_monthly.select_forecast_method", return_value=methods
        ):
            result = forecast_three_months("TEST-STATION", "Temperature (°C)")
        self.assertEqual([row["month"] for row in result["forecasts"]], ["2025-01", "2025-02", "2025-03"])
        self.assertEqual([row["value"] for row in result["forecasts"]], [23.0, 23.0, 23.0])
        self.assertEqual(result["model_version"], "hk_monthly_naive_v1")


if __name__ == "__main__":
    unittest.main()
