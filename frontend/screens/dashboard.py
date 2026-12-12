"""Dashboard with statistics from the HK source file and PostgreSQL."""

import pygame

from frontend.components.widgets import AMBER, BLUE, GREEN, MUTED, PANEL_ALT, TEAL, draw_chart, panel, text
from frontend.screens.base import BaseScreen


class DashboardScreen(BaseScreen):
    title = "Tổng quan"
    subtitle = "Dữ liệu quan trắc HK và trạng thái hệ thống."

    def __init__(self):
        super().__init__()
        self.data = None

    def on_enter(self, app):
        if not self.loading:
            self.request(app, "GET", "/api/v1/dashboard")

    def on_api_result(self, request_id, body, error):
        super().on_api_result(request_id, body, error)
        if body is not None and self.request_id == request_id:
            self.data = body

    def draw(self, app, area):
        super().draw(app, area)
        x, y = area.x + 28, area.y + 112
        gap = 16
        card_w = (area.width - 56 - 3 * gap) // 4
        values = self.data or {}
        hk = values.get("hk_dataset", {})
        stats = [
            ("Mẫu HK", f"{hk.get('rows', 0):,}", TEAL),
            ("Trạm nước", f"{hk.get('stations', 0):,}", BLUE),
            ("Dự đoán đã lưu", f"{values.get('classifications', 0):,}", GREEN),
            ("Dữ liệu hoàn thiện", f"{values.get('imputed_values', 0):,}", AMBER),
        ]
        for index, (label, value, color) in enumerate(stats):
            rect = pygame.Rect(x + index * (card_w + gap), y, card_w, 106)
            panel(app.surface, rect, fill=PANEL_ALT)
            text(app.surface, label, rect.x + 16, rect.y + 16, app.fonts["small"], MUTED)
            text(app.surface, value, rect.x + 16, rect.y + 48, app.fonts["large"], color)

        chart_y = y + 130
        chart_h = max(210, area.height - 370)
        left = pygame.Rect(x, chart_y, (area.width - 56 - gap) // 2, chart_h)
        right = pygame.Rect(left.right + gap, chart_y, left.width, chart_h)
        panel(app.surface, left)
        panel(app.surface, right)
        text(app.surface, "Phân bố nhãn HK", left.x + 18, left.y + 14, app.fonts["heading"])
        draw_chart(app.surface, pygame.Rect(left.x + 16, left.y + 60, left.width - 32, left.height - 76),
                   hk.get("class_distribution", {}), app.fonts["tiny"])
        text(app.surface, "Số mẫu theo năm", right.x + 18, right.y + 14, app.fonts["heading"])
        annual = hk.get("annual_rows", {})
        if len(annual) > 12:
            annual = dict(list(annual.items())[-12:])
        draw_chart(app.surface, pygame.Rect(right.x + 16, right.y + 60, right.width - 32, right.height - 76),
                   annual, app.fonts["tiny"])
        note_y = chart_y + chart_h + 12
        date_span = f"Giai đoạn dữ liệu: {hk.get('date_start', '—')} đến {hk.get('date_end', '—')}"
        text(app.surface, date_span, x + 2, note_y, app.fonts["small"], MUTED)
        text(app.surface, "Dữ liệu Oyster/Cobia là tập tăng cường theo quy tắc, hiển thị riêng khỏi thống kê HK.",
             x + 2, note_y + 24, app.fonts["tiny"], AMBER, area.width - 56)

