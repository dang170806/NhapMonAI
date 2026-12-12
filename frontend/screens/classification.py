"""Separate HK/Oyster/Cobia classifier user interface."""

import pygame

from frontend.components.form import MeasurementForm
from frontend.components.widgets import AMBER, MUTED, PANEL_ALT, TEAL, TEXT, button, panel, text
from frontend.screens.base import BaseScreen


SPECIES_LABEL = {"hk": "HK", "oyster": "Hàu", "cobia": "Cá giò"}


class ClassificationScreen(BaseScreen):
    title = "Phân loại và cảnh báo"
    subtitle = "Hàu/cá giò có chế độ 4 sensor hoặc đủ chỉ tiêu; kết quả benchmark không thay phép đo hiện trường."

    def __init__(self):
        super().__init__()
        self.species = "hk"
        self.input_mode = "full"
        self.form = MeasurementForm()
        self.form_rect = None
        self.models = {}
        self.output = None
        self._models_request = None

    def on_enter(self, app):
        if not self.models and not self.loading:
            self._models_request = app.api.request("GET", "/api/v1/models")

    def _features(self):
        info = self.models.get((self.species, self.input_mode))
        return info.get("features", []) if info else []

    def draw(self, app, area):
        super().draw(app, area)
        self._species_buttons = []
        for index, species in enumerate(["hk", "oyster", "cobia"]):
            rect = pygame.Rect(area.x + 28 + index * 122, area.y + 102, 112, 38)
            button(app.surface, rect, SPECIES_LABEL[species], app.fonts["small"], active=self.species == species)
            self._species_buttons.append((rect, species))
        self._mode_buttons = []
        if self.species in {"oyster", "cobia"}:
            for index, (mode, label) in enumerate([("sensor_only", "4 sensor"), ("full", "Đủ chỉ tiêu")]):
                rect = pygame.Rect(area.x + 420 + index * 142, area.y + 102, 132, 38)
                button(app.surface, rect, label, app.fonts["small"], active=self.input_mode == mode,
                       enabled=(self.species, mode) in self.models)
                self._mode_buttons.append((rect, mode))
        features = self._features()
        form_width = (area.width - 76) // 2
        self.form_rect = pygame.Rect(area.x + 28, area.y + 150, form_width, area.height - 220)
        if features:
            self.form.draw(app.surface, self.form_rect, app, features)
        else:
            panel(app.surface, self.form_rect)
            text(app.surface, "Đang tải model hoặc model chưa khả dụng.", self.form_rect.x + 18, self.form_rect.y + 22,
                 app.fonts["small"], AMBER, self.form_rect.width - 36)
        action = pygame.Rect(area.x + 28, area.bottom - 54, 190, 38)
        action_label = "Phân loại + ước lượng" if self.input_mode == "sensor_only" else "Chạy phân loại"
        button(app.surface, action, action_label, app.fonts["tiny"], active=True, enabled=bool(features) and not self.loading)
        self._action = action
        result_rect = pygame.Rect(self.form_rect.right + 20, area.y + 150, area.right - self.form_rect.right - 48, area.height - 220)
        panel(app.surface, result_rect)
        text(app.surface, "Dự đoán", result_rect.x + 18, result_rect.y + 16, app.fonts["heading"])
        info = self.models.get((self.species, self.input_mode), {})
        if self.output:
            text(app.surface, self.output.get("label", "—"), result_rect.x + 18, result_rect.y + 58,
                 app.fonts["large"], TEAL, result_rect.width - 36)
            text(app.surface, f"Model: {self.output.get('model_id')} • bản ghi #{self.output.get('record_id')}",
                 result_rect.x + 18, result_rect.y + 108, app.fonts["tiny"], MUTED, result_rect.width - 36)
            y = result_rect.y + 154
            probabilities = self.output.get("probabilities", {})
            maximum = max(probabilities.values(), default=1)
            for label, probability in probabilities.items():
                text(app.surface, f"{label}: {probability:.1%}", result_rect.x + 18, y,
                     app.fonts["small"], TEXT, result_rect.width - 36)
                bar = pygame.Rect(result_rect.x + 18, y + 27, int((result_rect.width - 48) * probability / max(maximum, 1e-8)), 8)
                pygame.draw.rect(app.surface, TEAL, bar, border_radius=4)
                y += 54
            for item in self.output.get("imputation", []):
                text(app.surface, f"AI ước lượng • {item['target']}: {item['value']:.5g}",
                     result_rect.x + 18, y, app.fonts["tiny"], TEAL, result_rect.width - 36)
                y += 22
            if self.input_mode == "sensor_only":
                score = (info.get("metrics") or {}).get("Macro_F1")
                score_text = f" Macro F1 test {float(score):.3f}." if score is not None else ""
                warning = "Sàng lọc sơ bộ từ 4 sensor trên dữ liệu tăng cường; cần đo kiểm trước khi quyết định." + score_text
            elif self.species in {"oyster", "cobia"}:
                warning = "Benchmark tăng cường theo quy tắc; chưa phải xác nhận hiệu quả ngoài hiện trường."
            else:
                warning = "Đánh giá thời gian: mô hình HK train đến 2019; phân phối tương lai có thể đổi."
            range_warnings = self.output.get("input_range_warnings", [])
            if range_warnings:
                warning += " Input ngoài khoảng train: " + "; ".join(range_warnings)
            text(app.surface, warning, result_rect.x + 18, min(y + 10, result_rect.bottom - 74), app.fonts["tiny"], AMBER,
                 result_rect.width - 36)
        elif info:
            metrics = info.get("metrics") or {}
            text(app.surface, f"Model: {info.get('model_id')}", result_rect.x + 18, result_rect.y + 58,
                 app.fonts["small"], TEXT, result_rect.width - 36)
            text(app.surface, f"Feature: {len(info.get('features', []))} • Lớp: {len(info.get('labels', []))}",
                 result_rect.x + 18, result_rect.y + 92, app.fonts["tiny"], MUTED)
            if metrics:
                text(app.surface, f"Test Macro F1: {metrics.get('Macro_F1', 0):.4f}", result_rect.x + 18,
                     result_rect.y + 126, app.fonts["small"], TEAL)
            provenance = info.get("provenance", "")
            text(app.surface, provenance, result_rect.x + 18, result_rect.y + 166, app.fonts["tiny"], AMBER,
                 result_rect.width - 36)
        else:
            text(app.surface, "Model chưa được load.", result_rect.x + 18, result_rect.y + 58, app.fonts["small"], AMBER)
        self.draw_message(app, area, area.bottom - 20)

    def handle_event(self, app, event):
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            for rect, species in getattr(self, "_species_buttons", []):
                if rect.collidepoint(event.pos) and species != self.species:
                    self.species = species
                    self.input_mode = "full" if species == "hk" else "sensor_only"
                    self.form = MeasurementForm()
                    self.output = None
                    return
            for rect, mode in getattr(self, "_mode_buttons", []):
                if rect.collidepoint(event.pos) and mode != self.input_mode and (self.species, mode) in self.models:
                    self.input_mode = mode
                    self.form = MeasurementForm()
                    self.output = None
                    return
            if getattr(self, "_action", None) and self._action.collidepoint(event.pos):
                features = self._features()
                try:
                    values = self.form.parsed_values(features)
                    payload = {"species": self.species, "input_mode": self.input_mode, "values": values,
                               "measured_at": self.form.parsed_measured_at()}
                    if self.form.station.strip():
                        payload["station"] = self.form.station.strip()
                    self.output = None
                    endpoint = "/api/v1/monitoring/analyze" if self.input_mode == "sensor_only" else f"/api/v1/predictions/{self.species}"
                    self.request(app, "POST", endpoint, payload)
                except ValueError as exc:
                    self.message, self.message_color = str(exc), AMBER
                return
        if self.form_rect:
            self.form.handle_event(event, self.form_rect, self._features())

    def on_api_result(self, request_id, body, error):
        if request_id == self._models_request:
            if not error and body:
                self.models = {
                    (item["species"], item.get("mode", "full")): item
                    for item in body.get("items", []) if item.get("task") == "classification"
                }
                if (self.species, self.input_mode) not in self.models and self.models:
                    self.species, self.input_mode = next(iter(self.models))
            else:
                self.message, self.message_color = error or "Model registry không khả dụng.", AMBER
            return
        super().on_api_result(request_id, body, error)
        if self.request_id == request_id and body is not None:
            if "classification" in body:
                self.output = body["classification"]
                self.output["imputation"] = body.get("imputation", [])
            else:
                self.output = body

