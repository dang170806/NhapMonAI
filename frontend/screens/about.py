"""System readiness and data provenance screen."""

import pygame

from frontend.components.widgets import AMBER, GREEN, MUTED, PANEL_ALT, TEAL, TEXT, panel, text
from frontend.screens.base import BaseScreen


class AboutScreen(BaseScreen):
    title = "Giới thiệu và cấu hình"
    subtitle = "HK Water Quality AI • Desktop client PyGame gọi FastAPI • PostgreSQL chạy trong Docker Desktop."

    def __init__(self):
        super().__init__()
        self.health = None
        self.health_request = None

    def on_enter(self, app):
        self.health_request = app.api.request("GET", "/api/v1/health")

    def draw(self, app, area):
        super().draw(app, area)
        cards = [
            ("Backend", (self.health or {}).get("status", "checking"), GREEN if (self.health or {}).get("status") == "ok" else AMBER),
            ("PostgreSQL", (self.health or {}).get("database", "checking"), GREEN if (self.health or {}).get("database") == "connected" else AMBER),
            ("Model artifacts", str((self.health or {}).get("loaded_models", 0)), TEAL),
        ]
        x, y = area.x + 28, area.y + 112
        gap = 16
        card_width = (area.width - 56 - 2 * gap) // 3
        for i, (title, value, color) in enumerate(cards):
            rect = pygame.Rect(x + i * (card_width + gap), y, card_width, 92)
            panel(app.surface, rect, fill=PANEL_ALT)
            text(app.surface, title, rect.x + 16, rect.y + 14, app.fonts["tiny"], MUTED)
            text(app.surface, value, rect.x + 16, rect.y + 42, app.fonts["heading"], color)
        body = pygame.Rect(x, y + 112, area.width - 56, area.height - 244)
        panel(app.surface, body)
        statements = [
            "HK: 96,094 quan sát, 94 trạm nước, thời gian 1986–2024. Final_Score không nằm trong input model.",
            "HK classifier: Random Forest temporal pipeline đã lưu, huấn luyện dữ liệu đến 2019; test trước đây là 2020–2024.",
            "Oyster/Cobia: file riêng, split train/test riêng, không ghép với HK. Nguồn file ghi rõ data_aug_full_rule_50k; classifier bỏ score_overall.",
            "Imputation: giá trị AI được ghi vào bảng riêng với source=ai; không ghi đè số sensor.",
            "Forecast: monthly median theo station; dữ liệu HK kết thúc năm 2024 nên kết quả không phải dự báo thời gian thực hiện tại.",
            "Mật khẩu PostgreSQL tạo ngẫu nhiên trong .env cục bộ và không được commit.",
            "Swagger UI: http://127.0.0.1:8000/docs",
        ]
        cursor = body.y + 20
        for statement in statements:
            height = text(app.surface, "• " + statement, body.x + 18, cursor, app.fonts["small"], TEXT, body.width - 36)
            cursor += height + 14
        unavailable = (self.health or {}).get("unavailable_models", {})
        if unavailable:
            text(app.surface, f"Model unavailable: {unavailable}", body.x + 18, min(cursor + 4, body.bottom - 40),
                 app.fonts["tiny"], AMBER, body.width - 36)
        self.draw_message(app, area, area.bottom - 20)

    def on_api_result(self, request_id, body, error):
        if request_id == self.health_request:
            if error:
                self.message, self.message_color = error, AMBER
            else:
                self.health = body

