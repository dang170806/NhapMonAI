"""Three-month monthly-naive forecast screen."""

import pygame

from frontend.components.widgets import AMBER, BORDER, INPUT, MUTED, PANEL_ALT, TEAL, TEXT, button, panel, text
from frontend.screens.base import BaseScreen


FEATURES = [
    ("Temperature (°C)", "Nhiệt độ"),
    ("pH", "pH"),
    ("Dissolved Oxygen (mg/L)", "Oxy hòa tan"),
    ("Salinity (psu)", "Độ mặn"),
    ("Unionised Ammonia (mg/L)", "Amoniac không ion hóa"),
    ("Suspended Solids (mg/L)", "Chất rắn lơ lửng"),
]
FEATURE_LABELS = dict(FEATURES)


class ForecastScreen(BaseScreen):
    title = "Dự báo chất lượng nước"
    subtitle = "Chọn một hoặc nhiều tiêu chí. Mỗi tiêu chí được dự báo 1–3 tháng từ tháng đo cuối của trạm."

    def __init__(self):
        super().__init__()
        self.station = ""
        self.focus_station = False
        self.selected = {feature for feature, _label in FEATURES}
        self.output = None
        self.station_rect = None
        self.result_scroll = 0
        self._feature_rects = []
        self._result_rect = None
        self.pending = {}
        self._received = {}
        self._errors = []

    def draw(self, app, area):
        super().draw(app, area)
        top = pygame.Rect(area.x + 28, area.y + 100, area.width - 56, 92)
        panel(app.surface, top, fill=PANEL_ALT)
        text(app.surface, "HK Water Station", top.x + 18, top.y + 12, app.fonts["tiny"], MUTED)
        self.station_rect = pygame.Rect(top.x + 18, top.y + 36, min(420, top.width - 250), 40)
        pygame.draw.rect(app.surface, INPUT, self.station_rect, border_radius=8)
        pygame.draw.rect(app.surface, TEAL if self.focus_station else BORDER, self.station_rect, width=2, border_radius=8)
        text(app.surface, self.station or "Nhập tên trạm HK", self.station_rect.x + 12, self.station_rect.y + 11,
             app.fonts["small"], TEAL if self.station else MUTED)
        action = pygame.Rect(top.right - 230, top.y + 36, 212, 40)
        button(app.surface, action, "Dự báo tiêu chí đã chọn", app.fonts["tiny"], active=True, enabled=not self.loading)
        self._action = action

        body_top = top.bottom + 16
        list_rect = pygame.Rect(area.x + 28, body_top, 360, area.bottom - body_top - 48)
        panel(app.surface, list_rect)
        text(app.surface, "Tiêu chí dự báo", list_rect.x + 18, list_rect.y + 16, app.fonts["heading"])
        text(app.surface, f"{len(self.selected)}/{len(FEATURES)} đang chọn", list_rect.x + 190, list_rect.y + 20,
             app.fonts["tiny"], MUTED)
        self._feature_rects = []
        all_rect = pygame.Rect(list_rect.x + 16, list_rect.y + 54, list_rect.width - 32, 34)
        self._draw_check(app, all_rect, len(self.selected) == len(FEATURES), "Chọn tất cả")
        self._all_rect = all_rect
        for index, (feature, label) in enumerate(FEATURES):
            row = pygame.Rect(list_rect.x + 16, list_rect.y + 96 + index * 42, list_rect.width - 32, 36)
            self._draw_check(app, row, feature in self.selected, label)
            self._feature_rects.append((row, feature))

        result_rect = pygame.Rect(list_rect.right + 16, body_top, area.right - list_rect.right - 44, list_rect.height)
        panel(app.surface, result_rect)
        self._result_rect = result_rect
        text(app.surface, "Kết quả", result_rect.x + 18, result_rect.y + 16, app.fonts["heading"])
        content = pygame.Rect(result_rect.x + 8, result_rect.y + 50, result_rect.width - 16, result_rect.height - 62)
        self._draw_results(app, content)
        self.draw_message(app, area, area.bottom - 20)

    def _draw_check(self, app, rect, checked, label):
        box = pygame.Rect(rect.x + 8, rect.y + 8, 18, 18)
        pygame.draw.rect(app.surface, INPUT, box, border_radius=4)
        pygame.draw.rect(app.surface, TEAL if checked else MUTED, box, width=2, border_radius=4)
        if checked:
            pygame.draw.line(app.surface, TEAL, (box.x + 4, box.y + 9), (box.x + 8, box.y + 13), 2)
            pygame.draw.line(app.surface, TEAL, (box.x + 8, box.y + 13), (box.x + 14, box.y + 4), 2)
        text(app.surface, label, box.right + 10, rect.y + 8, app.fonts["small"], TEXT if checked else MUTED, rect.width - 46)

    def _draw_results(self, app, content):
        blocks = self._result_blocks()
        if not blocks:
            text(app.surface, "Chọn tiêu chí bên trái rồi bấm dự báo.", content.x + 10, content.y + 8,
                 app.fonts["small"], MUTED, content.width - 20)
            return
        app.surface.set_clip(content)
        y = content.y - self.result_scroll
        for block in blocks:
            if block["kind"] == "note":
                y += text(app.surface, block["text"], content.x + 10, y, app.fonts["tiny"], MUTED, content.width - 20)
                y += 8
            elif block["kind"] == "title":
                y += 6
                text(app.surface, block["text"], content.x + 10, y, app.fonts["small"], TEAL, content.width - 20)
                y += 26
            elif block["kind"] == "row":
                text(app.surface, block["left"], content.x + 10, y, app.fonts["tiny"], TEXT, int(content.width * 0.62))
                text(app.surface, block["right"], content.x + int(content.width * 0.62), y, app.fonts["small"], TEAL)
                y += 22
                if block.get("quality"):
                    y += text(app.surface, block["quality"], content.x + 10, y, app.fonts["tiny"], MUTED, content.width - 20)
            elif block["kind"] == "warning":
                y += text(app.surface, block["text"], content.x + 10, y, app.fonts["tiny"], AMBER, content.width - 20)
                y += 4
        app.surface.set_clip(None)
        self._result_height = y + self.result_scroll - content.y
        max_scroll = max(0, self._result_height - content.height)
        self.result_scroll = min(self.result_scroll, max_scroll)

    def _result_blocks(self):
        if not self.output:
            return []
        blocks = []
        first = (self.output.get("results") or [None])[0]
        if first:
            blocks.append({
                "kind": "note",
                "text": f"Mốc cuối có dữ liệu: {first.get('last_observed_month')} • {first.get('history_months')} tháng quan sát",
            })
        for result in self.output.get("results", []):
            label = FEATURE_LABELS.get(result.get("feature"), result.get("feature"))
            blocks.append({"kind": "title", "text": label})
            unit = result.get("unit") or ""
            for row in result.get("forecasts", []):
                quality = row.get("evaluation")
                quality_text = ""
                if quality:
                    quality_text = f"Final test: MAE {quality['mae']:.4g} • R² {quality['r2']:.3f} • n={quality['observations']}"
                blocks.append({
                    "kind": "row",
                    "left": f"{row['month']}  •  bước {row['horizon_months']}  •  {row['method']}",
                    "right": f"{row['value']:.6g} {unit}".strip(),
                    "quality": quality_text,
                })
            for warning in result.get("model_quality_warnings", []):
                blocks.append({"kind": "warning", "text": warning})
        for error in self.output.get("errors", []):
            label = FEATURE_LABELS.get(error.get("feature"), error.get("feature"))
            blocks.append({"kind": "title", "text": label})
            blocks.append({"kind": "warning", "text": error.get("detail", "Không dự báo được.")})
        return blocks

    def handle_event(self, app, event):
        if event.type == pygame.MOUSEWHEEL and self._result_rect and self._result_rect.collidepoint(pygame.mouse.get_pos()):
            self.result_scroll = max(0, self.result_scroll - event.y * 28)
            return
        if event.type != pygame.MOUSEBUTTONDOWN or event.button != 1:
            if event.type == pygame.KEYDOWN and self.focus_station:
                if event.key == pygame.K_BACKSPACE:
                    self.station = self.station[:-1]
                elif event.key in (pygame.K_RETURN, pygame.K_TAB):
                    self.focus_station = False
                elif event.unicode and event.unicode.isprintable():
                    self.station = (self.station + event.unicode)[:200]
            return
        if self.station_rect and self.station_rect.collidepoint(event.pos):
            self.focus_station = True
            return
        self.focus_station = False
        if getattr(self, "_all_rect", None) and self._all_rect.collidepoint(event.pos):
            self.selected = set() if len(self.selected) == len(FEATURES) else {feature for feature, _label in FEATURES}
            return
        for rect, feature in self._feature_rects:
            if rect.collidepoint(event.pos):
                if feature in self.selected:
                    self.selected.remove(feature)
                else:
                    self.selected.add(feature)
                return
        if getattr(self, "_action", None) and self._action.collidepoint(event.pos):
            if not self.station.strip():
                self.message, self.message_color = "Nhập tên trạm HK.", AMBER
                return
            chosen = [feature for feature, _label in FEATURES if feature in self.selected]
            if not chosen:
                self.message, self.message_color = "Chọn ít nhất một tiêu chí.", AMBER
                return
            self.output = None
            self.result_scroll = 0
            self.pending = {}
            self._received = {}
            self._errors = []
            self.loading = True
            self.message = "Đang xử lý…"
            self.message_color = MUTED
            for feature in chosen:
                request_id = app.api.request(
                    "POST", "/api/v1/forecast", {"station": self.station.strip(), "feature": feature}
                )
                self.pending[request_id] = feature

    def on_api_result(self, request_id, body, error):
        feature = self.pending.get(request_id)
        if feature is None:
            return
        del self.pending[request_id]
        if error or body is None:
            self._errors.append({"feature": feature, "detail": error or "Không dự báo được."})
        else:
            self._received[feature] = body
        if self.pending:
            finished = len(self._received) + len(self._errors)
            self.message = f"Đang xử lý… {finished}/{finished + len(self.pending)}"
            return
        self.loading = False
        ordered = [self._received[name] for name, _label in FEATURES if name in self._received]
        self.output = {"results": ordered, "errors": self._errors}
        if self._errors:
            self.message = f"Đã dự báo {len(ordered)} tiêu chí. {len(self._errors)} tiêu chí không đủ lịch sử."
            self.message_color = AMBER
        else:
            self.message = "Đã nhận dữ liệu từ API."
            self.message_color = TEAL
