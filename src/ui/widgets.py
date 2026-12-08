"""Small drawing helpers: buttons, boxes, bars, wrapped text and tooltips.

Everything is flat: plain rectangles with a thin border, no shadows.
"""

import pygame

from src.ui import theme


class Button:
    """Clickable rectangle. ``style`` is kept for compatibility ("normal", "primary", "tab")."""

    def __init__(self, rect, label, action, enabled=True, active=False, style="normal",
                 color=None):
        self.rect = pygame.Rect(rect)
        self.label = label
        self.action = action
        self.enabled = enabled
        self.active = active
        self.style = style
        self.color = color      # optional dot shown before the label

    def draw(self, surface, mouse_pos):
        if not self.enabled:
            bg = theme.BUTTON_DISABLED
        elif self.active:
            bg = theme.BUTTON_ACTIVE
        elif self.rect.collidepoint(mouse_pos):
            bg = theme.BUTTON_HOVER
        else:
            bg = theme.BUTTON
        pygame.draw.rect(surface, bg, self.rect)
        pygame.draw.rect(surface, theme.LINE, self.rect, 1)
        text_color = theme.BUTTON_TEXT if self.enabled else theme.BUTTON_TEXT_DISABLED
        label = theme.font(19).render(theme.clean(self.label), True, text_color)
        rect = label.get_rect(center=self.rect.center)
        if self.color is not None:
            rect.x += 7
            pygame.draw.circle(surface, self.color, (rect.x - 9, rect.centery), 5)
        surface.blit(label, rect)

    def handle_click(self, pos):
        if self.enabled and self.rect.collidepoint(pos):
            self.action()
            return True
        return False


def draw_text(surface, text, pos, size=20, color=theme.TEXT, bold=False, mono=False):
    chosen = theme.mono(size) if mono else theme.font(size, bold)
    image = chosen.render(theme.clean(str(text)), True, color)
    surface.blit(image, pos)
    return image.get_height()


def text_width(text, size=20, bold=False):
    return theme.font(size, bold).size(theme.clean(text))[0]


def wrap_lines(text, size, max_width, bold=False):
    """Split text into lines that fit in max_width pixels."""
    f = theme.font(size, bold)
    lines = []
    current = ""
    for word in theme.clean(text).split(" "):
        candidate = word if not current else current + " " + word
        if f.size(candidate)[0] <= max_width:
            current = candidate
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def draw_wrapped(surface, text, pos, max_width, size=20, color=theme.TEXT, spacing=2, bold=False):
    """Draw text wrapped to max_width. Return the total height used."""
    x, y = pos
    height = 0
    for line in wrap_lines(text, size, max_width, bold):
        height += draw_text(surface, line, (x, y + height), size, color, bold) + spacing
    return height


def card(surface, rect, color=None, radius=0, border=None):
    """A plain box: only a thin border, or filled when a color is given."""
    if color is not None:
        pygame.draw.rect(surface, color, rect)
    pygame.draw.rect(surface, border or theme.LINE, rect, 2 if border else 1)


def bar(surface, rect, fraction, color, back=(30, 34, 26)):
    rect = pygame.Rect(rect)
    pygame.draw.rect(surface, back, rect)
    fraction = max(0.0, min(1.0, fraction))
    if fraction > 0:
        pygame.draw.rect(surface, color, (rect.x, rect.y, int(rect.width * fraction), rect.height))


def stat_card(surface, rect, title, value, subtitle="", accent=None, fraction=None):
    """One indicator as text: "Title: value" and a small line below."""
    draw_text(surface, f"{title}: {value}", (rect.x + 2, rect.y + 6), 19, theme.TEXT, bold=True)
    if subtitle:
        draw_text(surface, subtitle, (rect.x + 2, rect.y + 30), 15, theme.TEXT_DIM)


def tooltip(surface, lines, pos, bounds):
    """Box with several lines near the mouse, kept inside ``bounds``."""
    if not lines:
        return
    f_title = theme.font(18, True)
    f_body = theme.font(16)
    width = max([f_title.size(theme.clean(lines[0]))[0]]
                + [f_body.size(theme.clean(line))[0] for line in lines[1:]]) + 20
    height = 12 + f_title.get_height() + (len(lines) - 1) * (f_body.get_height() + 2) + 8
    x = pos[0] + 16
    y = pos[1] + 16
    if x + width > bounds.right:
        x = pos[0] - width - 10
    if y + height > bounds.bottom:
        y = pos[1] - height - 10
    rect = pygame.Rect(x, y, width, height)
    pygame.draw.rect(surface, theme.TOOLTIP_BG, rect)
    pygame.draw.rect(surface, theme.LINE, rect, 1)
    ty = rect.y + 6
    surface.blit(f_title.render(theme.clean(lines[0]), True, theme.GOLD), (rect.x + 10, ty))
    ty += f_title.get_height() + 2
    for line in lines[1:]:
        surface.blit(f_body.render(theme.clean(line), True, theme.TEXT), (rect.x + 10, ty))
        ty += f_body.get_height() + 2
