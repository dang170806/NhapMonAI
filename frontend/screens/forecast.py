"""Three-month monthly-naive forecast screen."""

import pygame

from frontend.components.widgets import AMBER, MUTED, PANEL_ALT, TEAL, TEXT, button, panel, text
from frontend.screens.base import BaseScreen


FEATURES = ["Temperature (°C)", "pH", "Dissolved Oxygen (mg/L)", "Salinity (psu)",
            "Unionised Ammonia (mg/L)", "Suspended Solids (mg/L)"]


class ForecastScreen(BaseScreen):
    title = "Dự báo chất lượng nước"
    subtitle = "Dự báo baseline 1–3 tháng bằng giá trị tháng cùng kỳ hoặc quan sát gần nhất; không có khoảng dự báo."

    def __init__(self):
        super().__init__()
        self.station = ""
        self.focus_station = False
        self.feature_index = 0
        self.output = None
        self.station_rect = None

    def draw(self, app, area):
        super().draw(app, area)
        top = pygame.Rect(area.x + 28, area.y + 112, area.width - 56, 132)
        panel(app.surface, top, fill=PANEL_ALT)
        text(app.surface, "HK Water Station", top.x + 18, top.y + 15, app.fonts["tiny"], MUTED)
        self.station_rect = pygame.Rect(top.x + 18, top.y + 39, 350, 40)
        pygame.draw.rect(app.surface, (8, 31, 44), self.station_rect, border_radius=8)
        pygame.draw.rect(app.surface, TEAL if self.focus_station else MUTED, self.station_rect, width=1, border_radius=8)
        text(app.surface, self.station or "Nhập tên trạm HK", self.station_rect.x + 12, self.station_rect.y + 11,
             app.fonts["small"], TEAL if self.station else MUTED)
        feature_rect = pygame.Rect(top.x + 392, top.y + 39, min(440, top.width - 620), 40)
        button(app.surface, feature_rect, FEATURES[self.feature_index], app.fonts["tiny"], active=False)
        self._feature_rect = feature_rect
        action = pygame.Rect(top.right - 178, top.y + 39, 160, 40)
        button(app.surface, action, "Dự báo 3 tháng", app.fonts["small"], active=True, enabled=not self.loading)
        self._action = action
        text(app.surface, "Dữ liệu gốc kết thúc năm 2024; dự báo tính tiếp từ tháng đo cuối của trạm, không phải hiện trạng 2026.",
             top.x + 18, top.y + 91, app.fonts["tiny"], AMBER, top.width - 36)
        result_rect = pygame.Rect(area.x + 28, top.bottom + 18, area.width - 56, area.height - 286)
        panel(app.surface, result_rect)
        text(app.surface, "Kết quả", result_rect.x + 18, result_rect.y + 16, app.fonts["heading"])
        if self.output:
            info_y = result_rect.y + 54
            text(app.surface, f"Mốc cuối có dữ liệu: {self.output.get('last_observed_month')} • {self.output.get('history_months')} tháng quan sát",
                 result_rect.x + 18, info_y, app.fonts["tiny"], MUTED)
            for index, row in enumerate(self.output.get("forecasts", [])):
                y = info_y + 40 + index * 78
                text(app.surface, f"{row['month']}  •  bước {row['horizon_months']}  •  {row['method']}",
                     result_rect.x + 18, y, app.fonts["small"], TEXT)
                text(app.surface, f"{row['value']:.6g} {self.output.get('unit') or ''}",
                     result_rect.x + int(result_rect.width * .60), y, app.fonts["heading"], TEAL)
                quality = row.get("evaluation")
                if quality:
                    text(app.surface, f"Final test {quality['split']}: MAE {quality['mae']:.4g} • R² {quality['r2']:.3f} • n={quality['observations']}",
                         result_rect.x + 18, y + 34, app.fonts["tiny"], MUTED, result_rect.width - 36)
            warning = self.output.get("warning", "")
            if warning:
                text(app.surface, warning, result_rect.x + 18, result_rect.bottom - 55, app.fonts["tiny"], AMBER,
                     result_rect.width - 36)
            quality_warnings = self.output.get("model_quality_warnings", [])
            if quality_warnings:
                text(app.surface, " • ".join(quality_warnings), result_rect.x + 18, result_rect.bottom - 82,
                     app.fonts["tiny"], AMBER, result_rect.width - 36)
        else:
            text(app.surface, "Chọn một trạm HK và chỉ tiêu để xem ba mốc dự báo.",
                 result_rect.x + 18, result_rect.y + 58, app.fonts["small"], MUTED)
        self.draw_message(app, area, area.bottom - 20)

    def handle_event(self, app, event):
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.station_rect and self.station_rect.collidepoint(event.pos):
                self.focus_station = True
                return
            self.focus_station = False
            if getattr(self, "_feature_rect", None) and self._feature_rect.collidepoint(event.pos):
                self.feature_index = (self.feature_index + 1) % len(FEATURES)
                return
            if getattr(self, "_action", None) and self._action.collidepoint(event.pos):
                if not self.station.strip():
                    self.message, self.message_color = "Nhập tên trạm HK.", AMBER
                    return
                self.output = None
                self.request(app, "POST", "/api/v1/forecast", {"station": self.station.strip(), "feature": FEATURES[self.feature_index]})
        elif event.type == pygame.KEYDOWN and self.focus_station:
            if event.key == pygame.K_BACKSPACE:
                self.station = self.station[:-1]
            elif event.key in (pygame.K_RETURN, pygame.K_TAB):
                self.focus_station = False
            elif event.unicode and event.unicode.isprintable():
                self.station = (self.station + event.unicode)[:200]

    def on_api_result(self, request_id, body, error):
        super().on_api_result(request_id, body, error)
        if self.request_id == request_id and body is not None:
            self.output = body

