"""Scrollable, keyboard-editable PyGame forms."""

from __future__ import annotations

import pygame
from datetime import datetime

from frontend.components.widgets import BORDER, MUTED, PANEL_ALT, TEAL, TEXT, panel, text


class MeasurementForm:
    def __init__(self):
        self.values: dict[str, str] = {}
        self.station = ""
        self.measured_at = datetime.now().strftime("%Y-%m-%d %H:%M")
        self.focus: str | None = None
        self.scroll = 0
        self.field_rects: dict[str, pygame.Rect] = {}
        self.station_rect = None

    def draw(self, surface, area, app, fields: list[str], show_station=True):
        self.field_rects = {}
        panel(surface, area, fill=PANEL_ALT)
        if show_station:
            text(surface, "Trạm (tuỳ chọn)", area.x + 18, area.y + 14, app.fonts["tiny"], MUTED)
            station_width = min(420, max(200, (area.width - 60) // 2))
            self.station_rect = pygame.Rect(area.x + 18, area.y + 38, station_width, 40)
            color = TEAL if self.focus == "__station__" else BORDER
            pygame.draw.rect(surface, (8, 31, 44), self.station_rect, border_radius=8)
            pygame.draw.rect(surface, color, self.station_rect, width=1, border_radius=8)
            station_text = self.station or "Tên trạm hoặc để trống"
            text(surface, station_text, self.station_rect.x + 12, self.station_rect.y + 11, app.fonts["small"], TEXT if self.station else MUTED,
                 self.station_rect.width - 20)
            time_x = self.station_rect.right + 18
            time_width = min(320, max(200, area.right - time_x - 18))
            self.time_rect = pygame.Rect(time_x, area.y + 38, time_width, 40)
            text(surface, "Thời điểm đo (YYYY-MM-DD HH:MM)", time_x, area.y + 14, app.fonts["tiny"], MUTED)
            pygame.draw.rect(surface, (8, 31, 44), self.time_rect, border_radius=8)
            pygame.draw.rect(surface, TEAL if self.focus == "__measured_at__" else BORDER,
                             self.time_rect, width=1, border_radius=8)
            text(surface, self.measured_at, self.time_rect.x + 12, self.time_rect.y + 11,
                 app.fonts["small"], TEXT, self.time_rect.width - 20)
        else:
            self.station_rect = None
            self.time_rect = None

        field_area = pygame.Rect(area.x + 12, area.y + (90 if show_station else 12), area.width - 24,
                                 area.height - (104 if show_station else 24))
        old_clip = surface.get_clip()
        surface.set_clip(field_area)
        columns = 2 if field_area.width >= 640 else 1
        gap = 12
        cell_width = (field_area.width - gap * (columns - 1)) // columns
        cell_height = 66
        row_height = 78
        total_rows = (len(fields) + columns - 1) // columns
        max_scroll = max(0, total_rows * row_height - field_area.height)
        self.scroll = max(0, min(self.scroll, max_scroll))
        for index, key in enumerate(fields):
            col = index % columns
            row = index // columns
            rect = pygame.Rect(field_area.x + col * (cell_width + gap), field_area.y + row * row_height - self.scroll,
                               cell_width, cell_height)
            self.field_rects[key] = rect
            if rect.bottom < field_area.top or rect.top > field_area.bottom:
                continue
            text(surface, key, rect.x + 2, rect.y, app.fonts["tiny"], MUTED, rect.width - 6)
            input_rect = pygame.Rect(rect.x, rect.y + 22, rect.width, 38)
            color = TEAL if self.focus == key else BORDER
            pygame.draw.rect(surface, (8, 31, 44), input_rect, border_radius=8)
            pygame.draw.rect(surface, color, input_rect, width=1, border_radius=8)
            value = self.values.get(key, "")
            value = value if value else "Nhập giá trị"
            text(surface, value, input_rect.x + 10, input_rect.y + 10, app.fonts["small"], TEXT if self.values.get(key) else MUTED,
                 input_rect.width - 18)
        surface.set_clip(old_clip)

    def handle_event(self, event, area, fields: list[str], show_station=True):
        if event.type == pygame.MOUSEWHEEL:
            if area.collidepoint(pygame.mouse.get_pos()):
                self.scroll = max(0, self.scroll - event.y * 54)
            return
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if show_station and self.station_rect and self.station_rect.collidepoint(event.pos):
                self.focus = "__station__"
                return
            if show_station and self.time_rect and self.time_rect.collidepoint(event.pos):
                self.focus = "__measured_at__"
                return
            for key, rect in self.field_rects.items():
                hitbox = pygame.Rect(rect.x, rect.y + 22, rect.width, 38)
                if hitbox.collidepoint(event.pos):
                    self.focus = key
                    return
            self.focus = None
        if event.type == pygame.KEYDOWN and self.focus:
            key = self.focus
            original = (self.station if key == "__station__" else
                        self.measured_at if key == "__measured_at__" else self.values.get(key, ""))
            if event.key == pygame.K_BACKSPACE:
                updated = original[:-1]
            elif event.key in (pygame.K_RETURN, pygame.K_TAB):
                order = (["__station__", "__measured_at__"] if show_station else []) + fields
                try:
                    index = order.index(key)
                except ValueError:
                    index = -1
                next_key = order[(index + 1) % len(order)] if order else None
                self.focus = next_key
                return
            elif event.unicode and event.unicode.isprintable():
                updated = original + event.unicode
            else:
                return
            if key == "__station__":
                self.station = updated[:200]
            elif key == "__measured_at__":
                self.measured_at = updated[:16]
            else:
                self.values[key] = updated[:80]

    def parsed_measured_at(self) -> str:
        try:
            value = datetime.strptime(self.measured_at.strip(), "%Y-%m-%d %H:%M")
        except ValueError as exc:
            raise ValueError("Thời điểm đo phải theo định dạng YYYY-MM-DD HH:MM.") from exc
        return value.astimezone().isoformat(timespec="minutes")

    def parsed_values(self, fields: list[str], allow_partial=False) -> dict:
        missing = [key for key in fields if not self.values.get(key, "").strip()]
        if missing and not allow_partial:
            raise ValueError("Cần nhập đủ: " + ", ".join(missing[:5]) + ("…" if len(missing) > 5 else ""))
        values = {}
        for key in fields:
            raw = self.values.get(key, "").strip()
            if not raw:
                continue
            if key == "Depth":
                allowed = {"Surface Water", "Middle Water", "Bottom Water"}
                if raw not in allowed:
                    raise ValueError("Depth: nhập Surface Water, Middle Water hoặc Bottom Water.")
                values[key] = raw
            else:
                try:
                    values[key] = float(raw.replace(",", "."))
                except ValueError as exc:
                    raise ValueError(f"Giá trị của {key} phải là số.") from exc
        return values

