"""Base desktop screen behaviour."""

from __future__ import annotations

from frontend.components.widgets import MUTED, PANEL, TEXT, TEAL, panel, text


class BaseScreen:
    title = ""
    subtitle = ""

    def __init__(self):
        self.message = ""
        self.message_color = MUTED
        self.request_id = None
        self.result = None
        self.loading = False

    def on_enter(self, app):
        pass

    def on_api_result(self, request_id, body, error):
        if self.request_id != request_id:
            return
        self.loading = False
        if error:
            self.message = error
            self.message_color = (238, 116, 124)
        else:
            self.result = body
            self.message = "Đã nhận dữ liệu từ API."
            self.message_color = TEAL

    def request(self, app, method, path, payload=None):
        if self.loading:
            return
        self.loading = True
        self.message = "Đang xử lý…"
        self.message_color = MUTED
        self.request_id = app.api.request(method, path, payload)

    def draw_heading(self, app, area):
        text(app.surface, self.title, area.x + 28, area.y + 20, app.fonts["title"], TEXT)
        text(app.surface, self.subtitle, area.x + 28, area.y + 58, app.fonts["small"], MUTED, area.width - 60)

    def draw_message(self, app, area, y=None):
        if self.message:
            text(app.surface, self.message, area.x + 28, y if y is not None else area.bottom - 36,
                 app.fonts["small"], self.message_color, area.width - 56)

    def draw(self, app, area):
        panel(app.surface, area)
        self.draw_heading(app, area)

    def handle_event(self, app, event):
        pass

