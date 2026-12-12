import os
import unittest
from datetime import datetime
from types import SimpleNamespace

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame

from frontend.screens.about import AboutScreen
from frontend.screens.classification import ClassificationScreen
from frontend.screens.dashboard import DashboardScreen
from frontend.screens.forecast import ForecastScreen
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


if __name__ == "__main__":
    unittest.main()
