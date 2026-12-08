"""Minimal button widget and text helpers for Pygame."""

import pygame

from src.ui import theme


class Button:
    """Rectangular button with a label. Calls `action` when it is clicked."""

    def __init__(self, rect, label, action, enabled=True, active=False, tooltip=""):
        self.rect = pygame.Rect(rect)   # Position and size on the screen.
        self.label = label              # Text drawn in the middle (Spanish).
        self.action = action            # Function with no arguments, called on click.
        self.enabled = enabled          # False = grayed out, clicks are ignored.
        self.active = active            # True = highlighted (e.g. the open tab).
        self.tooltip = tooltip          # Help text shown when the mouse is over it.

    def draw(self, surface, mouse_pos):
        """Draw the button; its color depends on its state."""
        # Order matters: a disabled button never shows hover or active colors.
        if not self.enabled:
            color = theme.BUTTON_DISABLED
        elif self.active:
            color = theme.BUTTON_ACTIVE
        elif self.rect.collidepoint(mouse_pos):
            color = theme.BUTTON_HOVER
        else:
            color = theme.BUTTON
        pygame.draw.rect(surface, color, self.rect, border_radius=5)
        text_color = theme.TEXT if self.enabled else theme.TEXT_DIM
        label = theme.font(20).render(theme.clean(self.label), True, text_color)
        # Center the text inside the button.
        surface.blit(label, label.get_rect(center=self.rect.center))

    def handle_click(self, pos):
        """Run the action if the click is on this enabled button.

        Return True when the click was used, so the caller can stop looking
        for other buttons under the same point.
        """
        if self.enabled and self.rect.collidepoint(pos):
            self.action()
            return True
        return False


def draw_text(surface, text, pos, size=20, color=theme.TEXT, bold=False, mono=False):
    """Draw one line of text at pos (top-left corner). Return its height in pixels."""
    # The mono font is 4 smaller so tables and normal text look the same size.
    chosen = theme.mono(size - 4) if mono else theme.font(size, bold)
    image = chosen.render(theme.clean(text), True, color)   # True = smooth edges.
    surface.blit(image, pos)
    return image.get_height()   # Lets the caller place the next line below.


def wrap_lines(text, size, max_width):
    """Split text into lines that fit in max_width pixels."""
    words = theme.clean(text).split(" ")
    lines = []        # Finished lines.
    current = ""      # Line being built.
    f = theme.font(size)
    for word in words:
        candidate = word if not current else current + " " + word
        # Measure in pixels (not characters): letters have different widths.
        if f.size(candidate)[0] <= max_width:
            current = candidate
        else:
            # The word does not fit: close the current line and start a new one.
            if current:
                lines.append(current)
            current = word   # A single word longer than max_width is kept whole.
    if current:
        lines.append(current)   # Do not lose the last line.
    return lines


def draw_wrapped(surface, text, pos, max_width, size=20, color=theme.TEXT, spacing=2):
    """Draw text wrapped to max_width. Return the total height used."""
    x, y = pos
    height = 0   # Pixels used so far; also the offset of the next line.
    for line in wrap_lines(text, size, max_width):
        h = draw_text(surface, line, (x, y + height), size, color)
        height += h + spacing   # spacing = extra pixels between lines.
    return height
