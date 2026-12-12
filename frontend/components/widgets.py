"""Theme and drawing helpers for the desktop dashboard."""

from __future__ import annotations

import pygame


BG = (7, 24, 36)
SIDEBAR = (10, 34, 49)
PANEL = (15, 47, 66)
PANEL_ALT = (20, 57, 77)
TEXT = (229, 244, 249)
MUTED = (145, 181, 194)
TEAL = (46, 207, 196)
BLUE = (85, 166, 232)
GREEN = (117, 214, 159)
AMBER = (248, 192, 93)
RED = (238, 116, 124)
BORDER = (38, 85, 105)


def text(surface, value, x, y, font, color=TEXT, max_width=None, line_gap=5):
    value = str(value)
    words = value.split()
    lines, line = [], ""
    for word in words:
        candidate = f"{line} {word}".strip()
        if max_width and font.size(candidate)[0] > max_width and line:
            lines.append(line)
            line = word
        else:
            line = candidate
    if line or not lines:
        lines.append(line)
    for index, content in enumerate(lines):
        rendered = font.render(content, True, color)
        surface.blit(rendered, (x, y + index * (font.get_linesize() + line_gap)))
    return len(lines) * (font.get_linesize() + line_gap)


def panel(surface, rect, radius=16, fill=PANEL, border=BORDER):
    pygame.draw.rect(surface, fill, rect, border_radius=radius)
    if border:
        pygame.draw.rect(surface, border, rect, width=1, border_radius=radius)


def button(surface, rect, label, font, active=False, enabled=True):
    fill = TEAL if active else PANEL_ALT
    if not enabled:
        fill = (33, 57, 68)
    pygame.draw.rect(surface, fill, rect, border_radius=10)
    color = BG if active else (TEXT if enabled else MUTED)
    rendered = font.render(label, True, color)
    surface.blit(rendered, rendered.get_rect(center=rect.center))


def draw_chart(surface, rect, values: dict, font, colors=None):
    """Draw a compact labeled bar chart from real API values."""
    colors = colors or [TEAL, BLUE, GREEN, AMBER, RED]
    pygame.draw.line(surface, BORDER, (rect.x + 6, rect.bottom - 28), (rect.right - 6, rect.bottom - 28), 1)
    if not values:
        label = font.render("Chưa có số liệu", True, MUTED)
        surface.blit(label, label.get_rect(center=rect.center))
        return
    numeric = {str(k): max(0, float(v)) for k, v in values.items()}
    maximum = max(numeric.values()) or 1
    slot = max(1, (rect.width - 18) // len(numeric))
    bar_width = max(18, min(64, int(slot * 0.54)))
    for index, (label, value) in enumerate(numeric.items()):
        x = rect.x + 10 + index * slot + (slot - bar_width) // 2
        height = int((rect.height - 64) * value / maximum)
        y = rect.bottom - 30 - height
        pygame.draw.rect(surface, colors[index % len(colors)], (x, y, bar_width, height), border_radius=6)
        value_surface = font.render(f"{value:,.0f}", True, TEXT)
        surface.blit(value_surface, value_surface.get_rect(center=(x + bar_width // 2, max(rect.y + 5, y - 16))))
        name = label if len(label) <= 14 else label[:12] + "…"
        name_surface = font.render(name, True, MUTED)
        surface.blit(name_surface, name_surface.get_rect(center=(x + bar_width // 2, rect.bottom - 15)))

