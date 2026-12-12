"""Sensor observation entry screen."""

import pygame

from frontend.components.form import MeasurementForm
from frontend.components.widgets import AMBER, MUTED, TEAL, button, panel, text
from frontend.screens.base import BaseScreen


SPECIES = ["hk", "oyster", "cobia"]
SPECIES_LABEL = {"hk": "HK", "oyster": "Hàu", "cobia": "Cá giò"}
SENSOR_FIELDS = {
    "hk": ["Unionised Ammonia (mg/L)", "Temperature (°C)", "Suspended Solids (mg/L)", "Secchi Disc Depth (M)", "Salinity (psu)", "pH", "Orthophosphate Phosphorus (mg/L)", "Faecal Coliforms (cfu/100mL)", "Dissolved Oxygen (mg/L)", "5-day Biochemical Oxygen Demand (mg/L)", "Depth"],
    "oyster": ["Nhiệt độ nước biển", "pH", "DO", "Độ mặn"],
    "cobia": ["Độ mặn", "pH", "Nhiệt độ nước biển", "DO"],
}


class SensorScreen(BaseScreen):
    title = "Nhập dữ liệu sensor"
    subtitle = "Ghi riêng giá trị người dùng/sensor cung cấp; trường bỏ trống không được tự điền."

    def __init__(self):
        super().__init__()
        self.species = "hk"
        self.form = MeasurementForm()
        self.form_rect = None
        self.saved = None

    def draw(self, app, area):
        super().draw(app, area)
        self._species_buttons = []
        for index, species in enumerate(SPECIES):
            rect = pygame.Rect(area.x + 28 + index * 122, area.y + 102, 112, 38)
            button(app.surface, rect, SPECIES_LABEL[species], app.fonts["small"], active=self.species == species)
            self._species_buttons.append((rect, species))
        self.form_rect = pygame.Rect(area.x + 28, area.y + 150, area.width - 56, area.height - 220)
        self.form.draw(app.surface, self.form_rect, app, SENSOR_FIELDS[self.species])
        action = pygame.Rect(area.x + 28, area.bottom - 54, 210, 38)
        button(app.surface, action, "Lưu dữ liệu sensor", app.fonts["small"], active=True, enabled=not self.loading)
        self._action = action
        if self.saved:
            panel(app.surface, pygame.Rect(area.x + 260, area.bottom - 70, area.width - 285, 54))
            text(app.surface, f"Đã lưu bản ghi #{self.saved.get('record_id')} • nguồn: sensor/input",
                 area.x + 275, area.bottom - 54, app.fonts["tiny"], TEAL)
        self.draw_message(app, area, area.bottom - 20)

    def handle_event(self, app, event):
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            for rect, species in getattr(self, "_species_buttons", []):
                if rect.collidepoint(event.pos) and species != self.species:
                    self.species = species
                    self.form = MeasurementForm()
                    self.saved = None
                    return
            if getattr(self, "_action", None) and self._action.collidepoint(event.pos):
                try:
                    values = self.form.parsed_values(SENSOR_FIELDS[self.species], allow_partial=True)
                    if not values:
                        raise ValueError("Nhập ít nhất một chỉ tiêu đã đo.")
                    payload = {"species": self.species, "values": values,
                               "measured_at": self.form.parsed_measured_at()}
                    if self.form.station.strip():
                        payload["station"] = self.form.station.strip()
                    self.saved = None
                    self.request(app, "POST", "/api/v1/sensor/records", payload)
                except ValueError as exc:
                    self.message, self.message_color = str(exc), AMBER
                return
        if self.form_rect:
            self.form.handle_event(event, self.form_rect, SENSOR_FIELDS[self.species])

    def on_api_result(self, request_id, body, error):
        super().on_api_result(request_id, body, error)
        if self.request_id == request_id and body is not None:
            self.saved = body

