"""Records, prediction history and CSV export."""

import webbrowser
from datetime import datetime
from urllib.parse import urlencode
import pygame

from frontend.components.widgets import AMBER, MUTED, PANEL_ALT, TEAL, TEXT, button, panel, text
from frontend.screens.base import BaseScreen


class HistoryScreen(BaseScreen):
    title = "Lịch sử"
    subtitle = "Bản ghi sensor, nhãn dự đoán và kết quả forecast được lưu riêng trong PostgreSQL."

    def __init__(self):
        super().__init__()
        self.records = []
        self.forecasts = []
        self.tab = "records"
        self.scroll = 0
        self.record_request = None
        self.forecast_request = None
        self.filters = {"station": "", "start": "", "end": ""}
        self.focus = None
        self.filter_fields = {}

    def on_enter(self, app):
        self.load_records(app)
        self.forecast_request = app.api.request("GET", "/api/v1/forecasts?limit=100")

    def load_records(self, app):
        params = {"station": self.filters["station"].strip()} if self.filters["station"].strip() else {}
        if self.filters["start"].strip():
            start = datetime.strptime(self.filters["start"].strip(), "%Y-%m-%d")
            params["start"] = start.astimezone().isoformat()
        if self.filters["end"].strip():
            end = datetime.strptime(self.filters["end"].strip(), "%Y-%m-%d").replace(hour=23, minute=59, second=59, microsecond=999999)
            params["end"] = end.astimezone().isoformat()
        params["limit"] = 100
        query = urlencode(params)
        self.record_request = app.api.request("GET", "/api/v1/records?" + query)

    def draw(self, app, area):
        super().draw(app, area)
        self.filter_fields = {}
        filter_specs = [
            ("station", "Trạm", 250),
            ("start", "Từ ngày (YYYY-MM-DD)", 205),
            ("end", "Đến ngày (YYYY-MM-DD)", 205),
        ]
        x = area.x + 28
        filter_y = area.y + 102
        for key, label, width in filter_specs:
            text(app.surface, label, x, filter_y, app.fonts["tiny"], MUTED)
            rect = pygame.Rect(x, filter_y + 19, width, 36)
            pygame.draw.rect(app.surface, PANEL_ALT, rect, border_radius=8)
            pygame.draw.rect(app.surface, TEAL if self.focus == key else (38, 85, 105), rect, width=1, border_radius=8)
            value = self.filters[key] or ("Tên trạm" if key == "station" else "YYYY-MM-DD")
            text(app.surface, value, rect.x + 10, rect.y + 9, app.fonts["tiny"], TEXT if self.filters[key] else MUTED, width - 18)
            self.filter_fields[key] = rect
            x += width + 14
        apply_rect = pygame.Rect(x, filter_y + 19, 102, 36)
        button(app.surface, apply_rect, "Lọc", app.fonts["tiny"], active=True)
        self._apply_filter = apply_rect
        reset_rect = pygame.Rect(apply_rect.right + 10, filter_y + 19, 102, 36)
        button(app.surface, reset_rect, "Xóa lọc", app.fonts["tiny"])
        self._reset_filter = reset_rect
        self._tabs = []
        for index, (key, label) in enumerate([("records", "Dữ liệu / AI"), ("forecasts", "Dự báo")]):
            rect = pygame.Rect(area.x + 28 + index * 150, area.y + 158, 136, 38)
            button(app.surface, rect, label, app.fonts["small"], active=self.tab == key)
            self._tabs.append((rect, key))
        export = pygame.Rect(area.right - 188, area.y + 158, 160, 38)
        button(app.surface, export, "Mở CSV xuất", app.fonts["small"], active=False)
        self._export = export
        list_rect = pygame.Rect(area.x + 28, area.y + 208, area.width - 56, area.height - 276)
        panel(app.surface, list_rect)
        entries = self.records if self.tab == "records" else self.forecasts
        old_clip = app.surface.get_clip()
        app.surface.set_clip(list_rect)
        y = list_rect.y + 16 - self.scroll
        if not entries:
            text(app.surface, "Chưa có dữ liệu lưu hoặc chưa kết nối database.", list_rect.x + 18, list_rect.y + 22,
                 app.fonts["small"], MUTED)
        for row in entries:
            if self.tab == "records":
                heading = f"#{row.get('id')}  •  {row.get('species')}  •  {row.get('station') or 'Không gán trạm'}  •  {row.get('measured_at', '')[:16]}"
                classifications = row.get("classifications", [])
                labels = "; ".join(f"{item.get('species')}: {item.get('label')}" for item in classifications) or "Chưa phân loại"
                imputed = row.get("imputations", [])
                imp = "; ".join(f"{item.get('target')}={item.get('value'):.4g} ({item.get('source')})" for item in imputed) or "Không có giá trị imputed"
                extra = f"{labels}  |  {imp}"
            else:
                heading = f"{row.get('station')}  •  {row.get('feature')}  •  {row.get('target_month')}  •  h={row.get('horizon_months')}"
                extra = f"{row.get('predicted_value')}  •  {row.get('method')}  •  dữ liệu tới {row.get('source_last_observed_month')}"
            card = pygame.Rect(list_rect.x + 12, y, list_rect.width - 24, 74)
            panel(app.surface, card, radius=10, fill=PANEL_ALT)
            text(app.surface, heading, card.x + 12, card.y + 10, app.fonts["tiny"], TEAL, card.width - 24)
            text(app.surface, extra, card.x + 12, card.y + 38, app.fonts["tiny"], MUTED, card.width - 24)
            y += 86
        app.surface.set_clip(old_clip)
        self._max_scroll = max(0, y + self.scroll - list_rect.bottom + 16)
        self._list_rect = list_rect
        self.draw_message(app, area, area.bottom - 20)

    def handle_event(self, app, event):
        if event.type == pygame.MOUSEWHEEL:
            if getattr(self, "_list_rect", None) and self._list_rect.collidepoint(pygame.mouse.get_pos()):
                self.scroll = max(0, min(self._max_scroll, self.scroll - event.y * 54))
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            for rect, key in getattr(self, "_tabs", []):
                if rect.collidepoint(event.pos):
                    self.tab = key
                    self.scroll = 0
                    return
            for key, rect in self.filter_fields.items():
                if rect.collidepoint(event.pos):
                    self.focus = key
                    return
            if getattr(self, "_apply_filter", None) and self._apply_filter.collidepoint(event.pos):
                try:
                    for key in ("start", "end"):
                        value = self.filters[key].strip()
                        if value:
                            datetime.strptime(value, "%Y-%m-%d")
                    self.scroll = 0
                    self.load_records(app)
                    self.message, self.message_color = "Đang áp dụng bộ lọc…", MUTED
                except ValueError:
                    self.message, self.message_color = "Ngày phải theo định dạng YYYY-MM-DD.", AMBER
                return
            if getattr(self, "_reset_filter", None) and self._reset_filter.collidepoint(event.pos):
                self.filters = {"station": "", "start": "", "end": ""}
                self.focus = None
                self.scroll = 0
                self.load_records(app)
                self.message, self.message_color = "Đang tải toàn bộ lịch sử…", MUTED
                return
            if getattr(self, "_export", None) and self._export.collidepoint(event.pos):
                webbrowser.open("http://127.0.0.1:8000/api/v1/records/export.csv")
        elif event.type == pygame.KEYDOWN and self.focus:
            key = self.focus
            value = self.filters[key]
            if event.key == pygame.K_BACKSPACE:
                self.filters[key] = value[:-1]
            elif event.key in (pygame.K_RETURN, pygame.K_TAB):
                order = ["station", "start", "end"]
                self.focus = order[(order.index(key) + 1) % len(order)]
            elif event.key == pygame.K_ESCAPE:
                self.focus = None
            elif event.unicode and event.unicode.isprintable() and (key == "station" or event.unicode.isdigit() or event.unicode == "-"):
                self.filters[key] = (value + event.unicode)[:200 if key == "station" else 10]

    def on_api_result(self, request_id, body, error):
        if request_id == self.record_request:
            if error:
                self.message, self.message_color = error, AMBER
            else:
                self.records = body or []
            return
        if request_id == self.forecast_request:
            if error:
                self.message, self.message_color = error, AMBER
            else:
                self.forecasts = body or []

