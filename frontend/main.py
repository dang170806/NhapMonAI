"""PyGame desktop dashboard entry point."""

from __future__ import annotations

import sys
import time
from pathlib import Path

import pygame

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from frontend.components.widgets import AMBER, BG, BORDER, GREEN, INPUT, MUTED, NAV_ACTIVE, PANEL_ALT, SIDEBAR, TEAL, TEXT, button, panel, text
from frontend.screens.about import AboutScreen
from frontend.screens.classification import ClassificationScreen
from frontend.screens.dashboard import DashboardScreen
from frontend.screens.forecast import ForecastScreen
from frontend.screens.history import HistoryScreen
from frontend.screens.imputation import ImputationScreen
from frontend.screens.performance import PerformanceScreen
from frontend.screens.sensor import SensorScreen
from frontend.services.api_client import ApiClient


NAVIGATION = [
    ("dashboard", "Tổng quan", DashboardScreen),
    ("sensor", "Nhập sensor", SensorScreen),
    ("imputation", "Bổ sung dữ liệu", ImputationScreen),
    ("classification", "Phân loại / cảnh báo", ClassificationScreen),
    ("forecast", "Dự báo 3 tháng", ForecastScreen),
    ("history", "Lịch sử", HistoryScreen),
    ("performance", "Hiệu năng model", PerformanceScreen),
    ("about", "Giới thiệu / cài đặt", AboutScreen),
]


class DesktopApp:
    def __init__(self):
        pygame.init()
        pygame.display.set_caption("HK Water Quality AI • Giám sát chất lượng nước")
        self.surface = pygame.display.set_mode((1440, 900), pygame.RESIZABLE)
        self.clock = pygame.time.Clock()
        self.api = ApiClient()
        self.fonts = {
            "title": pygame.font.SysFont("Segoe UI", 28, bold=True),
            "large": pygame.font.SysFont("Segoe UI", 26, bold=True),
            "heading": pygame.font.SysFont("Segoe UI", 18, bold=True),
            "small": pygame.font.SysFont("Segoe UI", 15),
            "tiny": pygame.font.SysFont("Segoe UI", 13),
        }
        self.screens = {key: cls() for key, _, cls in NAVIGATION}
        self.active_key = "dashboard"
        self.active_screen = self.screens[self.active_key]
        self.active_screen.on_enter(self)
        self.health = None
        self.health_request = self.api.request("GET", "/api/v1/health")
        self.last_health_poll = time.monotonic()
        self._nav_rects = []
        self.running = True

    def navigate(self, key):
        self.active_key = key
        self.active_screen = self.screens[key]
        self.active_screen.on_enter(self)

    def _layout(self):
        width, height = self.surface.get_size()
        sidebar = pygame.Rect(0, 0, 244, height)
        topbar = pygame.Rect(244, 0, width - 244, 78)
        content = pygame.Rect(260, 94, max(500, width - 284), max(450, height - 116))
        return width, height, sidebar, topbar, content

    def draw_shell(self):
        self.surface.fill(BG)
        width, height, sidebar, topbar, content = self._layout()
        pygame.draw.rect(self.surface, SIDEBAR, sidebar)
        pygame.draw.line(self.surface, BORDER, (sidebar.right - 1, 0), (sidebar.right - 1, height), 1)
        brand = pygame.Rect(18, 22, 48, 48)
        pygame.draw.rect(self.surface, TEAL, brand, border_radius=14)
        text(self.surface, "WQ", brand.x + 7, brand.y + 13, self.fonts["heading"], (255, 255, 255))
        text(self.surface, "WATER QUALITY", 78, 23, self.fonts["small"], TEXT)
        text(self.surface, "AI MONITORING", 78, 46, self.fonts["tiny"], MUTED)

        pygame.draw.rect(self.surface, INPUT, topbar)
        pygame.draw.line(self.surface, BORDER, (topbar.x, topbar.bottom - 1), (width, topbar.bottom - 1), 1)
        title = dict((key, label) for key, label, _ in NAVIGATION)[self.active_key]
        text(self.surface, title, topbar.x + 28, 20, self.fonts["heading"], TEXT)
        text(self.surface, "Hong Kong monitoring • Oyster • Cobia", topbar.x + 28, 47, self.fonts["tiny"], MUTED)
        api_state = self.health.get("status", "đang kết nối") if self.health else "đang kết nối"
        db_state = self.health.get("database", "checking") if self.health else "checking"
        ready = api_state == "ok" and db_state == "connected"
        pygame.draw.circle(self.surface, GREEN if ready else AMBER, (width - 238, 34), 6)
        text(self.surface, f"API {api_state}  •  DB {db_state}", width - 222, 26, self.fonts["tiny"], MUTED)

        self._nav_rects = []
        nav_y = 126
        for index, (key, label, _) in enumerate(NAVIGATION):
            rect = pygame.Rect(14, nav_y + index * 55, 216, 44)
            is_active = key == self.active_key
            if is_active:
                pygame.draw.rect(self.surface, NAV_ACTIVE, rect, border_radius=11)
                pygame.draw.rect(self.surface, TEAL, pygame.Rect(rect.x, rect.y + 8, 3, 28), border_radius=2)
            text(self.surface, f"{index + 1:02d}", rect.x + 16, rect.y + 13, self.fonts["tiny"], TEAL if is_active else MUTED)
            text(self.surface, label, rect.x + 52, rect.y + 12, self.fonts["small"], TEXT)
            self._nav_rects.append((rect, key))

        footer_y = height - 98
        panel(self.surface, pygame.Rect(14, footer_y, 216, 78), radius=12, fill=PANEL_ALT)
        text(self.surface, "Chạy trên máy này", 28, footer_y + 16, self.fonts["tiny"], TEAL)
        text(self.surface, "Đối chiếu trước khi dùng", 28, footer_y + 40, self.fonts["tiny"], MUTED, 188)
        self.active_screen.draw(self, content)

    def process_api(self):
        for request_id, body, error in self.api.poll():
            if request_id == self.health_request:
                if not error:
                    self.health = body
            for screen in self.screens.values():
                screen.on_api_result(request_id, body, error)
        if time.monotonic() - self.last_health_poll > 15 and not self.api.pending:
            self.health_request = self.api.request("GET", "/api/v1/health")
            self.last_health_poll = time.monotonic()

    def run(self):
        while self.running:
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    self.running = False
                elif event.type == pygame.VIDEORESIZE:
                    self.surface = pygame.display.set_mode((max(1120, event.w), max(720, event.h)), pygame.RESIZABLE)
                elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    for rect, key in self._nav_rects:
                        if rect.collidepoint(event.pos):
                            self.navigate(key)
                            break
                    else:
                        self.active_screen.handle_event(self, event)
                else:
                    self.active_screen.handle_event(self, event)
            self.process_api()
            self.draw_shell()
            pygame.display.flip()
            self.clock.tick(60)
        pygame.quit()


def main():
    DesktopApp().run()


if __name__ == "__main__":
    main()

