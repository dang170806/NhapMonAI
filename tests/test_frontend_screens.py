import os
import unittest
from datetime import datetime
from types import SimpleNamespace

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame

from frontend.screens.about import AboutScreen
from frontend.screens.classification import ClassificationScreen
from frontend.screens.dashboard import DashboardScreen
from frontend.screens.forecast import FEATURES, ForecastScreen
from frontend.screens.history import HistoryScreen
from frontend.screens.imputation import ImputationScreen
from frontend.screens.performance import PerformanceScreen
from frontend.screens.sensor import SensorScreen


class FrontendScreenTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        cls.surface = pygame.display.set_mode((1440, 900))
        cls.fonts = {
            "title": pygame.font.SysFont("Segoe UI", 29, bold=True),
            "large": pygame.font.SysFont("Segoe UI", 27, bold=True),
            "heading": pygame.font.SysFont("Segoe UI", 19, bold=True),
            "small": pygame.font.SysFont("Segoe UI", 14),
            "tiny": pygame.font.SysFont("Segoe UI", 12),
        }

    @classmethod
    def tearDownClass(cls):
        pygame.quit()

    def test_all_screens_render_without_runtime_errors(self):
        app = SimpleNamespace(surface=self.surface, fonts=self.fonts)
        area = pygame.Rect(260, 94, 1156, 784)
        screens = [
            DashboardScreen(), SensorScreen(), ImputationScreen(), ClassificationScreen(),
            ForecastScreen(), HistoryScreen(), PerformanceScreen(), AboutScreen(),
        ]
        for screen in screens:
            with self.subTest(screen=type(screen).__name__):
                screen.draw(app, area)

    def test_measurement_form_keeps_station_and_time_inputs_inside_narrow_panel(self):
        screen = ClassificationScreen()
        screen.models = {("hk", "full"): {"features": ["Depth"]}}
        app = SimpleNamespace(surface=self.surface, fonts=self.fonts)
        screen.draw(app, pygame.Rect(260, 94, 1156, 784))
        self.assertLessEqual(screen.form.time_rect.right, screen.form_rect.right)
        self.assertIsNotNone(datetime.fromisoformat(screen.form.parsed_measured_at()).tzinfo)

    def test_oyster_sensor_mode_uses_four_measured_features(self):
        screen = ClassificationScreen()
        screen.species = "oyster"
        screen.input_mode = "sensor_only"
        screen.models = {
            ("oyster", "sensor_only"): {
                "features": ["Nhiệt độ nước biển", "pH", "DO", "Độ mặn"],
                "labels": ["Phù hợp", "Rất không phù hợp", "Rất phù hợp"],
                "metrics": {"Macro_F1": 0.76},
                "model_id": "oyster_sensor_test_v1",
            }
        }
        app = SimpleNamespace(surface=self.surface, fonts=self.fonts)
        screen.draw(app, pygame.Rect(260, 94, 1156, 784))
        self.assertEqual(screen._features(), ["Nhiệt độ nước biển", "pH", "DO", "Độ mặn"])
        self.assertEqual(len(screen._mode_buttons), 2)

    def test_forecast_screen_lets_the_user_pick_several_features(self):
        screen = ForecastScreen()
        calls = []

        def capture(method, path, payload=None):
            calls.append((method, path, payload))
            return 7

        app = SimpleNamespace(surface=self.surface, fonts=self.fonts, api=SimpleNamespace(request=capture))
        area = pygame.Rect(260, 94, 1156, 784)
        screen.draw(app, area)
        self.assertEqual(len(screen._feature_rects), len(FEATURES))
        self.assertEqual(screen.selected, {feature for feature, _label in FEATURES})
        click = screen._feature_rects[0][0].center
        screen.handle_event(app, pygame.event.Event(pygame.MOUSEBUTTONDOWN, {"button": 1, "pos": click}))
        self.assertNotIn(FEATURES[0][0], screen.selected)
        screen.station = "SM1"
        screen.handle_event(app, pygame.event.Event(pygame.MOUSEBUTTONDOWN, {"button": 1, "pos": screen._action.center}))
        self.assertEqual(len(calls), len(FEATURES) - 1)
        self.assertTrue(all(method == "POST" and path == "/api/v1/forecast" for method, path, _payload in calls))
        self.assertTrue(all(payload["station"] == "SM1" and "feature" in payload for _method, _path, payload in calls))
        self.assertNotIn(FEATURES[0][0], [payload["feature"] for _method, _path, payload in calls])


if __name__ == "__main__":
    unittest.main()
