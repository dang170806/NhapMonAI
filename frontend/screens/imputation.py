"""Sensor value completion with measured/imputed provenance."""

import pygame

from frontend.components.form import MeasurementForm
from frontend.components.widgets import AMBER, GREEN, MUTED, PANEL_ALT, TEAL, TEXT, button, panel, text
from frontend.screens.base import BaseScreen


IMPUTATION_FIELDS = {
    "oyster": ["Nhiệt độ nước biển", "pH", "DO", "Độ mặn"],
    "cobia": ["Độ mặn", "pH", "Nhiệt độ nước biển", "DO"],
}


class ImputationScreen(BaseScreen):
    title = "Bổ sung chỉ tiêu"
    subtitle = "Nhập số đo cảm biến; kết quả AI luôn được gắn nhãn riêng và lưu như giá trị suy luận."

    def __init__(self):
        super().__init__()
        self.species = "oyster"
        self.form = MeasurementForm()
        self.form_rect = None
        self.output = None

    def draw(self, app, area):
        super().draw(app, area)
        self._species_buttons = []
        for index, (species, label) in enumerate([("oyster", "Hàu"), ("cobia", "Cá giò")]):
            rect = pygame.Rect(area.x + 28 + index * 122, area.y + 102, 112, 38)
            button(app.surface, rect, label, app.fonts["small"], active=self.species == species)
            self._species_buttons.append((rect, species))
        self.form_rect = pygame.Rect(area.x + 28, area.y + 150, (area.width - 76) // 2, area.height - 220)
        self.form.draw(app.surface, self.form_rect, app, IMPUTATION_FIELDS[self.species])
        action = pygame.Rect(area.x + 28, area.bottom - 54, 210, 38)
        button(app.surface, action, "Ước lượng chỉ tiêu", app.fonts["small"], active=True, enabled=not self.loading)
        self._action = action
        result_rect = pygame.Rect(self.form_rect.right + 20, area.y + 150, area.right - self.form_rect.right - 48, area.height - 220)
        panel(app.surface, result_rect)
        text(app.surface, "Kết quả và nguồn", result_rect.x + 18, result_rect.y + 16, app.fonts["heading"])
        if self.output:
            text(app.surface, f"Bản ghi #{self.output.get('record_id')}", result_rect.x + 18, result_rect.y + 54,
                 app.fonts["tiny"], MUTED)
            y = result_rect.y + 84
            for item in self.output.get("imputed", []):
                text(app.surface, item["target"], result_rect.x + 18, y, app.fonts["small"], TEXT, result_rect.width - 36)
                y += 26
                text(app.surface, f"{item['value']:.5g}  •  AI  •  {item['model_id']}", result_rect.x + 18, y,
                     app.fonts["tiny"], TEAL, result_rect.width - 36)
                y += 22
                metric = item.get("validation", {})
                text(app.surface, f"Test artificiale: MAE {metric.get('mae', 0):.4g} | RMSE {metric.get('rmse', 0):.4g} | R² {metric.get('r2', 0):.3f}",
                     result_rect.x + 18, y, app.fonts["tiny"], MUTED, result_rect.width - 36)
                y += 48
                for warning in item.get("input_range_warnings", []):
                    text(app.surface, warning, result_rect.x + 18, y, app.fonts["tiny"], AMBER, result_rect.width - 36)
                    y += 24
                if item.get("range_warning"):
                    text(app.surface, item["range_warning"], result_rect.x + 18, y, app.fonts["tiny"], AMBER, result_rect.width - 36)
                    y += 24
            text(app.surface, "Dữ liệu tăng cường; cần xác nhận bằng phép đo trước khi dùng cho quyết định nuôi.",
                 result_rect.x + 18, min(y + 4, result_rect.bottom - 54), app.fonts["tiny"], AMBER,
                 result_rect.width - 36)
        else:
            text(app.surface, "Chưa có kết quả", result_rect.x + 18, result_rect.y + 58, app.fonts["small"], MUTED)
        self.draw_message(app, area, area.bottom - 20)

    def handle_event(self, app, event):
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            for rect, species in getattr(self, "_species_buttons", []):
                if rect.collidepoint(event.pos) and species != self.species:
                    self.species = species
                    self.form = MeasurementForm()
                    self.output = None
                    return
            if getattr(self, "_action", None) and self._action.collidepoint(event.pos):
                try:
                    values = self.form.parsed_values(IMPUTATION_FIELDS[self.species])
                    payload = {"species": self.species, "values": values,
                               "measured_at": self.form.parsed_measured_at()}
                    if self.form.station.strip():
                        payload["station"] = self.form.station.strip()
                    self.output = None
                    self.request(app, "POST", "/api/v1/sensor/complete", payload)
                except ValueError as exc:
                    self.message, self.message_color = str(exc), AMBER
                return
        if self.form_rect:
            self.form.handle_event(event, self.form_rect, IMPUTATION_FIELDS[self.species])

    def on_api_result(self, request_id, body, error):
        super().on_api_result(request_id, body, error)
        if self.request_id == request_id and body is not None:
            self.output = body
            self.message = body.get("warning", "")
            self.message_color = AMBER

