"""Real model and evaluation metrics screen."""

import pygame

from frontend.components.widgets import AMBER, BLUE, GREEN, MUTED, PANEL_ALT, TEAL, TEXT, button, draw_chart, panel, text
from frontend.screens.base import BaseScreen


class PerformanceScreen(BaseScreen):
    title = "Hiệu năng model"
    subtitle = "Metrics đọc từ báo cáo CSV và manifest đã lưu; kết quả Oyster/Cobia thuộc benchmark tăng cường."

    def __init__(self):
        super().__init__()
        self.metrics = {}
        self.models = []
        self.metrics_request = None
        self.models_request = None
        self.selected = "classification_metrics"

    def on_enter(self, app):
        self.metrics_request = app.api.request("GET", "/api/v1/metrics")
        self.models_request = app.api.request("GET", "/api/v1/models")

    def draw(self, app, area):
        super().draw(app, area)
        metric_keys = list(self.metrics)
        selector_order = [
            "classification_metrics", "sensor_classification_metrics", "imputation_metrics", "selected_final_test_metrics", "forecast_metrics",
            "yearly_performance", "hk_temporal_confusion_matrix", "hk_temporal_feature_importance",
            "oyster_confusion_matrix", "cobia_confusion_matrix", "oyster_sensor_confusion_matrix",
            "cobia_sensor_confusion_matrix",
        ]
        selectors = [key for key in selector_order if key in metric_keys]
        self._buttons = []
        for index, key in enumerate(selectors):
            x = area.x + 28 + (index % 6) * 184
            y = area.y + 104 + (index // 6) * 42
            rect = pygame.Rect(x, y, 172, 34)
            label = key.replace("_", " ").replace("hk baseline", "HK base")
            button(app.surface, rect, label[:27], app.fonts["tiny"], active=self.selected == key)
            self._buttons.append((rect, key))
        data_rect = pygame.Rect(area.x + 28, area.y + 244, area.width - 56, area.height - 314)
        panel(app.surface, data_rect)
        rows = self.metrics.get(self.selected, [])
        if self.selected == "classification_metrics" and rows:
            labels = {f"{row['Species']} {row.get('Input_Mode', 'full')}": float(row["Macro_F1"]) for row in rows}
            draw_chart(app.surface, pygame.Rect(data_rect.x + 12, data_rect.y + 22, min(440, data_rect.width // 2), min(300, data_rect.height - 30)), labels, app.fonts["tiny"])
            x0 = data_rect.x + min(480, data_rect.width // 2 + 30)
            y = data_rect.y + 24
            for row in rows:
                text(app.surface, f"{row['Species'].upper()} ({row.get('Input_Mode', 'full')})  •  Macro F1 {float(row['Macro_F1']):.4f}  •  Balanced Acc {float(row['Balanced_Accuracy']):.4f}",
                     x0, y, app.fonts["small"], TEAL, data_rect.right - x0 - 18)
                y += 42
                text(app.surface, f"{row.get('Train_Rows')} train / {row.get('Test_Rows')} test • {row.get('Dataset_Provenance')}",
                     x0, y, app.fonts["tiny"], AMBER, data_rect.right - x0 - 18)
                y += 74
        else:
            y = data_rect.y + 18
            for row in rows[:16]:
                key_fields = [k for k in row if k in {"Species", "Input_Mode", "Feature", "Target", "Horizon_Months", "Method", "Split", "Model", "Macro_F1", "MAE", "RMSE", "R2", "Balanced_Accuracy", "Observations", "actual_label", "predicted_label", "count", "Importance"}]
                line = " • ".join(f"{key}={row.get(key)}" for key in key_fields[:7])
                text(app.surface, line, data_rect.x + 18, y, app.fonts["tiny"], TEXT, data_rect.width - 36)
                y += 34
            if not rows:
                text(app.surface, "Chọn một bảng metrics hoặc dữ liệu báo cáo chưa có.", data_rect.x + 18, y,
                     app.fonts["small"], MUTED)
        self.draw_message(app, area, area.bottom - 20)

    def handle_event(self, app, event):
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            for rect, key in getattr(self, "_buttons", []):
                if rect.collidepoint(event.pos):
                    self.selected = key

    def on_api_result(self, request_id, body, error):
        if request_id == self.metrics_request:
            if error:
                self.message, self.message_color = error, AMBER
            else:
                self.metrics = body or {}
                if self.selected not in self.metrics and self.metrics:
                    self.selected = next(iter(self.metrics))
            return
        if request_id == self.models_request:
            if error:
                self.message, self.message_color = error, AMBER
            else:
                self.models = body.get("items", [])

