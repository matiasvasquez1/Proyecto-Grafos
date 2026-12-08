"""Colors, fonts and window layout used by the interface."""

import pygame
import sys

# ----------------------------------------------------------------------
# Layout: computed once from the screen size so the window always fits.
# ----------------------------------------------------------------------

PREFERRED_SIZE = (1440, 860)
MIN_SIZE = (1180, 700)
TOP_HEIGHT = 60
PANEL_WIDTH = 470
LOG_HEIGHT = 170


class Layout:
    def __init__(self, width, height):
        self.size = (width, height)
        self.top = pygame.Rect(0, 0, width, TOP_HEIGHT)
        map_width = width - PANEL_WIDTH
        self.map = pygame.Rect(0, TOP_HEIGHT, map_width, height - TOP_HEIGHT - LOG_HEIGHT)
        self.log = pygame.Rect(0, height - LOG_HEIGHT, map_width, LOG_HEIGHT)
        self.panel = pygame.Rect(map_width, TOP_HEIGHT, PANEL_WIDTH, height - TOP_HEIGHT)


def choose_window_size():
    """Preferred size, shrunk to fit screens with scaling (e.g. laptops at 125-150 %)."""
    info = pygame.display.Info()
    width, height = PREFERRED_SIZE
    if info.current_w > 0 and info.current_h > 0:
        width = min(width, info.current_w - 40)
        height = min(height, info.current_h - 90)
    return max(width, MIN_SIZE[0]), max(height, MIN_SIZE[1])


# ----------------------------------------------------------------------
# Colors (flat military green, no shadows or gradients)
# ----------------------------------------------------------------------

BACKGROUND = (40, 47, 34)
TOP_BG = (34, 40, 29)
PANEL_BG = (40, 47, 34)
CARD = (52, 61, 44)
LINE = (20, 24, 16)
TEXT = (236, 232, 214)
TEXT_DIM = (170, 170, 140)
TEXT_DARK = (40, 44, 32)
ACCENT = (70, 110, 200)
GOOD = (88, 190, 110)
WARN = (240, 170, 60)
BAD = (225, 85, 75)
GOLD = (230, 196, 96)

# Buttons: light square buttons with a thin dark border.
BUTTON = (205, 205, 190)
BUTTON_HOVER = (225, 225, 210)
BUTTON_ACTIVE = (170, 190, 130)
BUTTON_DISABLED = (120, 124, 110)
BUTTON_TEXT = (20, 24, 16)
BUTTON_TEXT_DISABLED = (70, 70, 60)

# Status note under the stats (yellow box with black text).
NOTE = (250, 226, 120)
NOTE_ERROR = (240, 150, 130)
NOTE_TEXT = (20, 20, 20)

# Map
MAP_BG = (126, 164, 96)
CORRIDOR = (196, 168, 120)
CORRIDOR_COVERED = (226, 160, 84)
ENTRANCE = (46, 150, 80)
EXIT = (205, 50, 50)
ROAD = (110, 112, 100)
ROAD_MOTO_ONLY = (150, 115, 185)
MST = (245, 245, 245)          # tree that joins the towers (white so it is not confused)
BRIDGE_OK = (52, 112, 205)
BRIDGE_LOW = (235, 150, 30)
BRIDGE_DOWN = (210, 50, 50)
BASE = (36, 90, 210)
CANDIDATE = (95, 95, 100)
TOWER = (240, 200, 50)          # yellow triangles
TOWER_EDGE = (30, 30, 30)
HELIPAD = (128, 70, 170)
TRANSIT = (90, 90, 80)
SELECTED = (255, 196, 0)
ROUTE_PREVIEW = (0, 170, 225)
CONVOY = (200, 40, 40)
CONVOY_ROUTE = (215, 55, 55)
SHOT = (255, 214, 40)
TOOLTIP_BG = (34, 40, 29)

SOLDIER_COLORS = {
    "infantry": (70, 170, 80),
    "sniper": (55, 110, 220),
    "artillery": (215, 95, 40),
}

ENEMY_COLORS = {
    "tank": (90, 30, 30),
    "truck": (170, 60, 40),
    "robot": (230, 110, 110),
}

# ----------------------------------------------------------------------
# Fonts
# ----------------------------------------------------------------------

_FONT_NAMES = "segoeui,arial,helvetica,dejavusans,freesans"
_MONO_NAMES = "consolas,couriernew,dejavusansmono,monospace"
_fonts = {}

# Some symbols are missing in common fonts; show plain text instead.
_REPLACEMENTS = {"→": "->", "∞": "inf", "α": "alfa", "β": "beta"}


def clean(text):
    for symbol, plain in _REPLACEMENTS.items():
        text = text.replace(symbol, plain)
    return text


def font(size, bold=False):
    key = ("sans", size, bold)
    if key not in _fonts:
        try:
            _fonts[key] = pygame.font.SysFont(_FONT_NAMES, int(size * 0.78), bold=bold)
        except Exception:   # noqa: BLE001 - fall back to the font bundled with Pygame
            f = pygame.font.Font(None, size)
            f.set_bold(bold)
            _fonts[key] = f
    return _fonts[key]


def mono(size):
    key = ("mono", size)
    if key not in _fonts:
        _fonts[key] = pygame.font.SysFont(_MONO_NAMES, int(size * 0.78))
    return _fonts[key]

def make_window_sharp():
    """On Windows with 125-150 % scaling, tell Windows we draw real pixels.

    Without this, Windows stretches the window and everything looks blurry.
    Must run before pygame.init().
    """
    if not sys.platform.startswith("win"):
        return
    try:
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (AttributeError, OSError):
            ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass    # if it fails the window still works, only less sharp
