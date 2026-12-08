"""Colors, sizes and fonts used by the interface.

Everything visual lives here, so changing the look of the program only
means changing this file. Colors are (red, green, blue) tuples from 0 to 255.
"""

import pygame

# --- Layout ----------------------------------------------------------------
# Logical size of the layout below (920 map + 460 panel, 48 + 580 + 192 high).
# pygame.Rect(x, y, width, height); (0, 0) is the top-left corner.
WINDOW_SIZE = (1380, 820)
MAP_RECT = pygame.Rect(0, 48, 920, 580)      # Map, below the top bar.
LOG_RECT = pygame.Rect(0, 628, 920, 192)     # "Qué pasó" log, below the map.
PANEL_RECT = pygame.Rect(920, 48, 460, 772)  # Right panel with tabs and buttons.
TOP_BAR = pygame.Rect(0, 0, 1380, 48)        # Status bar across the whole width.

# --- General colors --------------------------------------------------------
BACKGROUND = (24, 27, 33)      # Window background (dark).
MAP_BG = (236, 233, 224)       # Map background (light, like paper).
PANEL_BG = (34, 38, 46)        # Side panel background.
PANEL_LINE = (60, 66, 78)      # Borders and separator lines.
TEXT = (230, 232, 236)         # Normal text on dark backgrounds.
TEXT_DIM = (150, 156, 168)     # Secondary text (hints, labels).
TEXT_DARK = (40, 40, 40)       # Text drawn on the light map.

# --- Buttons (one color per state) -----------------------------------------
BUTTON = (58, 64, 78)            # Normal.
BUTTON_HOVER = (78, 86, 104)     # Mouse over it.
BUTTON_ACTIVE = (52, 120, 190)   # Selected (e.g. the open tab).
BUTTON_DISABLED = (44, 47, 55)   # Action not allowed right now.

# --- Map colors --------------------------------------------------------------
# Maze GM
CORRIDOR = (190, 160, 120)          # Corridor not watched by any tower.
CORRIDOR_COVERED = (232, 140, 60)   # Corridor watched by a chosen tower.
MAZE_VERTEX = (130, 100, 70)

# Elevated network GE: edges
ROAD = (120, 126, 138)              # Path usable on foot.
ROAD_MOTO_ONLY = (150, 120, 180)    # Path where walking is not allowed.
MST = (40, 170, 90)                 # Edges of the minimum spanning tree.
BRIDGE_OK = (50, 110, 200)          # Bridge with good resistance.
BRIDGE_LOW = (230, 150, 30)         # Bridge close to breaking.
BRIDGE_DOWN = (210, 50, 50)         # Destroyed bridge.

# Elevated network GE: positions (one color per kind in models/positions.py)
BASE = (30, 80, 200)
CANDIDATE = (90, 90, 90)            # Candidate not chosen as a tower.
TOWER = (20, 120, 70)               # Candidate chosen as a tower.
HELIPAD = (120, 60, 160)
TRANSIT = (110, 110, 110)

# Highlights, convoy and combat
SELECTED = (250, 200, 0)            # Element clicked by the user.
ROUTE_PREVIEW = (0, 170, 220)       # Route shown before confirming a trip.
CONVOY = (200, 40, 40)              # Enemy machines.
CONVOY_ROUTE = (220, 60, 60)        # Corridors the convoy plans to take.
SHOT = (255, 210, 0)                # Line drawn for each shot.
RANGE = (20, 120, 70)               # Circle of a tower's attack range.

# Color of each soldier type.
SOLDIER_COLORS = {
    "infantry": (60, 150, 60),
    "sniper": (40, 90, 200),
    "artillery": (190, 70, 30),
}

# Color of each category in the "Qué pasó" log (keys are the Spanish labels).
LOG_COLORS = {
    "MST": (120, 210, 140),
    "Torres": (120, 210, 140),
    "Laberinto": (210, 180, 130),
    "Compra": (200, 200, 120),
    "Traslado": (140, 190, 240),
    "Vuelo": (200, 150, 240),
    "Puente": (250, 170, 90),
    "Convoy": (250, 120, 120),
    "Combate": (255, 220, 90),
    "Fin": (255, 255, 255),
    "Error": (255, 110, 110),
    "Sistema": (180, 180, 190),
}


# Cache of fonts already created: (size, bold) or ("mono", size) -> Font.
# Creating a Font is slow, so each one is built only the first time.
_fonts = {}

# The default Pygame font has no glyph for some symbols; show ASCII instead.
_REPLACEMENTS = {"→": "->", "∞": "inf", "α": "alfa", "β": "beta"}


def clean(text):
    """Replace the symbols the font cannot draw (arrow, infinity, alpha, beta)."""
    for symbol, plain in _REPLACEMENTS.items():
        text = text.replace(symbol, plain)
    return text


def font(size, bold=False):
    """Default Pygame font of the given size, created once and reused."""
    key = (size, bold)
    if key not in _fonts:
        f = pygame.font.Font(None, size)   # None = Pygame's built-in font.
        f.set_bold(bold)
        _fonts[key] = f
    return _fonts[key]


def mono(size):
    """Fixed-width font for tables (falls back to the default font)."""
    key = ("mono", size)
    if key not in _fonts:
        # SysFont tries each name in order and uses the first one installed.
        _fonts[key] = pygame.font.SysFont("consolas,couriernew,dejavusansmono,monospace", size)
    return _fonts[key]
