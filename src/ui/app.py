"""Pygame application: window, top bar, side panel with tabs and event log.

The interface never changes the simulation directly: it calls the public
methods of ``Game`` and shows the ActionResult message it receives.
"""

import os

import pygame

from src.models.connections import FOOT, MOTO
from src.models.positions import KIND_NAMES_ES
from src.models.units import SOLDIER_TYPES, STATE_NAMES_ES
from src.persistence.scenario_loader import load_scenario
from src.simulation.game import Game
from src.ui import theme
from src.ui.map_view import MapView
from src.ui.widgets import Button, draw_text, draw_wrapped, wrap_lines

# Tabs of the side panel: (internal key, Spanish label shown on the button).
TABS = [("plan", "Planificación"), ("defense", "Defensa"), ("queries", "Consultas"),
        ("stats", "Indicadores")]
SPEEDS = [1, 2, 5, 10]       # Simulated seconds per real second.
MAX_STEPS_PER_FRAME = 300    # Limit so a slow frame never freezes the window.


class App:
    """The window: reads events, advances the Game and draws every frame."""

    def __init__(self, headless=False):
        pygame.init()
        pygame.display.set_caption("La derrota del General P. Tardo — Grafos")
        # Shrink the window if the screen is smaller than the logical layout.
        info = pygame.display.Info()
        max_width = max(640, info.current_w - 32)
        max_height = max(480, info.current_h - 96)
        scale = min(1.0, max_width / theme.WINDOW_SIZE[0],
                    max_height / theme.WINDOW_SIZE[1])
        window_size = (int(theme.WINDOW_SIZE[0] * scale),
                       int(theme.WINDOW_SIZE[1] * scale))
        self.window = pygame.display.set_mode(window_size, pygame.RESIZABLE)
        # Everything is drawn on `screen` (fixed logical size) and then scaled
        # to the real window, so the layout never depends on the window size.
        self.screen = pygame.Surface(theme.WINDOW_SIZE)
        self._update_viewport()
        self.headless = headless
        self.clock = pygame.time.Clock()   # Real-time clock, only used to limit FPS.
        self.map = MapView(theme.MAP_RECT)
        self.game = None             # Game object; None until a scenario is loaded.
        self.buttons = []            # Buttons of the current frame (rebuilt in draw()).
        self.tab = "plan"            # Open tab of the side panel.
        self.running = False         # True while the logical clock is advancing.
        self.speed_index = 0         # Position in SPEEDS.
        self.accumulator = 0.0       # Simulated seconds not yet consumed by step().
        self.log_scroll = 0          # Lines scrolled up in the "Qué pasó" log.
        self.status = "Cargue un escenario JSON para empezar."   # Message for the user.
        self.load_errors = []        # Problems of the last rejected JSON.
        self.query_title = ""        # Title of the result in the Consultas tab.
        self.query_lines = []        # Lines of that result.
        self.query_mono = False      # True = draw the result with a fixed-width font.
        # Which map layers are visible (the buttons in the Planificación tab).
        self.layers = {"ge": True, "gm": True, "mst": True, "coverage": True,
                       "ranges": False, "weights": False}
        self.reset_selection()
        self.inspect = None          # Position clicked on the map, shown in "Planificación".

    # ------------------------------------------------------------------
    # Scenario loading
    # ------------------------------------------------------------------

    def ask_file(self):
        """Native file chooser (tkinter is part of the standard library)."""
        try:
            import tkinter
            from tkinter import filedialog
            root = tkinter.Tk()
            root.withdraw()   # Hide the empty tkinter window; only the dialog is needed.
            path = filedialog.askopenfilename(
                title="Seleccione el escenario JSON",
                filetypes=[("Escenario JSON", "*.json"), ("Todos", "*.*")])
            root.destroy()
        except Exception as error:   # noqa: BLE001 - any GUI error is reported to the user
            self.status = f"No se pudo abrir el selector de archivos: {error}"
            return
        if path:   # An empty string means the user cancelled the dialog.
            self.load_path(path)

    def load_path(self, path):
        """Load a JSON and start a new Game. Return True if it was accepted."""
        scenario, errors = load_scenario(path)
        if errors:
            # Atomic load: the previous scenario stays untouched.
            self.load_errors = errors
            self.status = (f"Archivo rechazado ({len(errors)} problema(s)). "
                           f"Se conserva el escenario actual.")
            return False
        # Accepted: reset everything that belonged to the previous scenario.
        self.game = Game(scenario)
        self.load_errors = []
        self.running = False
        self.accumulator = 0.0
        self.log_scroll = 0
        self.tab = "plan"
        self.reset_selection()
        self.inspect = None
        self.query_lines = []
        self.map.fit(self.game)
        self.status = f"Escenario cargado: {os.path.basename(path)}. Revise el plan y confirme."
        return True

    # ------------------------------------------------------------------
    # Selection for transport orders
    # ------------------------------------------------------------------

    def reset_selection(self):
        """Clear origin, destination, chosen soldiers and the route preview."""
        self.origin = None        # Position where the soldiers are now.
        self.destination = None   # Position they will go to.
        self.selected = []        # Ids of the soldiers chosen for the trip.
        self.medium = FOOT        # FOOT, MOTO or the id of a helicopter.
        self.preview = None       # Path shown in blue before sending the order.

    def capacity(self):
        """How many soldiers the current medium carries."""
        if self.medium == FOOT:
            return 1
        if self.medium == MOTO:
            return 2
        return 4   # Helicopter.

    def set_medium(self, medium):
        """Change the medium; drop soldiers that no longer fit and redo the preview."""
        self.medium = medium
        self.selected = self.selected[:self.capacity()]
        self.update_preview()

    def toggle_soldier(self, sid):
        """Select or unselect a soldier, respecting the capacity of the medium."""
        if sid in self.selected:
            self.selected.remove(sid)
        elif len(self.selected) < self.capacity():
            self.selected.append(sid)
        else:
            self.status = f"Este medio lleva máximo {self.capacity()} soldado(s)."

    def update_preview(self):
        """Recompute the Dijkstra route for the current origin, destination and medium."""
        self.preview = None
        # Helicopters fly in a straight line, so only FOOT and MOTO have a path.
        if self.game and self.origin and self.destination and self.medium in (FOOT, MOTO):
            self.preview = self.game.route_preview(self.origin, self.destination, self.medium)

    def click_map(self, pos):
        """Left click on the map: inspect a position and, in Defensa, pick origin/destination."""
        if self.game is None:
            return
        vertex = self.map.vertex_at(self.game, pos)
        if vertex is None:
            return   # The click was not on a position.
        self.inspect = vertex
        if self.tab != "defense":
            return   # Only the Defensa tab uses clicks to build an order.
        # First click (or a new one after finishing an order) chooses the origin.
        if self.origin is None or (self.destination is not None):
            available = self.game.soldiers_at(vertex)
            if not available:
                self.status = f"No hay soldados disponibles en {vertex}."
                self.reset_selection_keep_medium()
                return
            self.origin = vertex
            self.destination = None
            # By default, select as many soldiers as the medium can carry.
            self.selected = [s.id for s in available[:self.capacity()]]
            self.status = f"Origen {vertex}. Ahora haga clic en el destino."
        elif vertex == self.origin:
            self.status = "El destino debe ser diferente del origen."
        else:
            # Second click chooses the destination.
            self.destination = vertex
            self.update_preview()
            self.status = f"Destino {vertex}. Revise la ruta y presione Enviar."

    def reset_selection_keep_medium(self):
        """Like reset_selection, but the user keeps the medium already chosen."""
        medium = self.medium
        self.reset_selection()
        self.medium = medium

    def send_order(self):
        """Ask the Game to move the selected soldiers (on foot, moto or helicopter)."""
        game = self.game
        # list(...) passes a copy, so Game cannot change our selection by accident.
        if self.medium in (FOOT, MOTO):
            result = game.move_soldiers(list(self.selected), self.destination, self.medium)
        else:
            result = game.order_flight(self.medium, list(self.selected), self.destination)
        self.status = result.message   # The Game explains why it accepted or refused.
        if result.ok:
            self.reset_selection_keep_medium()

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------

    def confirm(self):
        """Confirm the proposed towers; if accepted, go to the Defensa tab."""
        result = self.game.confirm_towers()
        self.status = result.message + (" Compre soldados en la pestaña Defensa." if result.ok else "")
        if result.ok:
            self.tab = "defense"

    def toggle_run(self):
        """Start or pause the logical clock."""
        self.running = not self.running

    def single_step(self):
        """Advance exactly one logical step (dt) and pause."""
        self.running = False
        self.game.step()

    def cycle_speed(self):
        """Go to the next speed in SPEEDS (after the last one, back to the first)."""
        self.speed_index = (self.speed_index + 1) % len(SPEEDS)

    def buy(self, kind):
        """Buy a soldier; Game checks the budget and returns the message."""
        self.status = self.game.buy_soldier(kind).message

    def query(self, name):
        """Fill query_title and query_lines for the Consultas tab.

        These queries only read the state of the Game; they change nothing.
        """
        game = self.game
        lines = []
        self.query_mono = False
        if name == "convoy":
            # Route the convoy would choose if it had to decide right now.
            decision = game.convoy_route_preview()
            self.query_title = "Ruta del convoy si decidiera ahora (Dijkstra)"
            lines.append(" → ".join(decision.path.vertices))
            lines.append(f"Costo w total: {decision.path.cost:.1f}")
            lines.append(f"Motivo: {decision.reason}")
            weights = game.current_weights()
            for c in decision.path.edges:
                lines.append(f"  {c.id}: t={c.travel_time():.1f}  w={weights[c.id]:.1f}")
        elif name == "weights":
            self.query_title = "Pesos w(e) = t(e) + α·P(e) con las defensas actuales"
            weights = game.current_weights()
            # Most dangerous corridors first (negative weight = descending order).
            for c in sorted(game.gm.edges.values(), key=lambda c: -weights[c.id]):
                penalty = weights[c.id] - c.travel_time()   # P(e) part of w(e).
                lines.append(f"{c.id} ({c.u}–{c.v}): t={c.travel_time():.1f}  "
                             f"penal.={penalty:.1f}  w={weights[c.id]:.1f}")
        elif name == "floyd":
            self.query_title = "Floyd–Warshall: tiempos a pie (s) entre base y torres"
            ids, table = game.tower_time_matrix()
            self.query_mono = True   # Fixed-width font so the columns line up.
            lines.append("      " + "".join(f"{b:>7}" for b in ids))   # Header row.
            for a in ids:
                # "∞" when there is no walking path between the two positions.
                row = "".join(f"{table[a][b]:7.1f}" if table[a][b] != float("inf") else "      ∞"
                              for b in ids)
                lines.append(f"{a:>6}" + row)
        elif name == "bridges":
            self.query_title = "Estado de puentes"
            for road in game.ge.edges.values():
                if not road.is_bridge:
                    continue
                if road.destroyed:
                    # rebuild_ends_at is None while the bridge waits for engineers.
                    state = (f"DESTRUIDO, listo en t={road.rebuild_ends_at:.1f}"
                             if road.rebuild_ends_at else "DESTRUIDO, esperando ingenieros")
                else:
                    state = f"resistencia {road.resistance}/{road.max_resistance}"
                lines.append(f"{road.id} ({road.u}–{road.v}): {state}; reconstruye en "
                             f"{road.rebuild_time:.0f}s con {road.crew} personas")
            lines.append(f"Ingenieros libres: {game.engineers_free}; en espera: "
                         f"{', '.join(game.waiting_rebuilds.to_list()) or 'ninguno'}")
        elif name == "trips":
            self.query_title = "Traslados y vuelos en curso"
            for trip in game.trips.values():
                state = "DETENIDO" if trip.stopped else "en camino"
                # trip.step is the index of the vertex where the trip is now.
                lines.append(f"{trip.id} {', '.join(trip.soldier_ids)} → {trip.destination} "
                             f"({state}); ruta {' → '.join(trip.path.vertices[trip.step:])}")
            for flight in game.flights.values():
                lines.append(f"{flight.id} {flight.helicopter.id} fase {flight.phase} → "
                             f"{flight.to_vertex}; a bordo {', '.join(flight.aboard) or '—'}")
            if not lines:
                lines.append("No hay traslados en curso.")
        self.query_lines = lines

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------

    def run(self):
        """Main loop: events -> advance the simulation -> draw. Runs until the window closes."""
        while True:
            seconds = self.clock.tick(60) / 1000.0   # Real seconds since the last frame (max 60 FPS).
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    pygame.quit()
                    return
                if event.type == pygame.VIDEORESIZE:
                    self.window = pygame.display.set_mode(event.size, pygame.RESIZABLE)
                    self._update_viewport()
                    continue
                self.handle_event(event)
            self.advance(seconds)
            self.draw()
            self._present()
            pygame.display.flip()   # Show the finished frame.

    def _update_viewport(self):
        """Compute where the logical screen is drawn inside the real window.

        The picture keeps its proportions; the leftover space becomes bars.
        """
        window_width, window_height = self.window.get_size()
        scale = min(window_width / theme.WINDOW_SIZE[0],
                    window_height / theme.WINDOW_SIZE[1])
        width = int(theme.WINDOW_SIZE[0] * scale)
        height = int(theme.WINDOW_SIZE[1] * scale)
        # Centered rectangle inside the window.
        self.viewport = pygame.Rect((window_width - width) // 2,
                                    (window_height - height) // 2, width, height)
        self.viewport_scale_x = width / theme.WINDOW_SIZE[0]
        self.viewport_scale_y = height / theme.WINDOW_SIZE[1]

    def _logical_pos(self, pos):
        """Window pixel (mouse) -> position in the logical screen used by the layout."""
        return ((pos[0] - self.viewport.x) / self.viewport_scale_x,
                (pos[1] - self.viewport.y) / self.viewport_scale_y)

    def _present(self):
        """Scale the logical screen into the real window."""
        self.window.fill(theme.BACKGROUND)
        scaled = pygame.transform.smoothscale(self.screen, self.viewport.size)
        self.window.blit(scaled, self.viewport.topleft)

    def advance(self, seconds):
        """Run as many logical steps as the elapsed real time and the speed allow.

        The logical clock does not depend on the FPS: real time is converted
        into simulated time and consumed in steps of dt.
        """
        if not (self.running and self.game and self.game.can_run()):
            self.accumulator = 0.0   # Paused: do not save time for later.
            return
        self.accumulator += seconds * SPEEDS[self.speed_index]
        # Whole steps that fit in the accumulated time (at most MAX_STEPS_PER_FRAME).
        steps = min(int(self.accumulator / self.game.clock.dt), MAX_STEPS_PER_FRAME)
        self.accumulator -= steps * self.game.clock.dt   # Keep the remainder for the next frame.
        for _ in range(steps):
            self.game.step()
        if self.game.finished:
            self.running = False
            self.status = f"Fin de la simulación: {self.game.result}"

    def handle_event(self, event):
        """React to one Pygame event (mouse buttons, motion, wheel and keys)."""
        # Mouse positions are converted to the logical screen first.
        pos = self._logical_pos(event.pos) if hasattr(event, "pos") else None
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            # Left click: buttons have priority over the map.
            for button in self.buttons:
                if button.handle_click(pos):
                    return
            if theme.MAP_RECT.collidepoint(pos):
                self.click_map(pos)
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 3:
            # Right button: start panning the map.
            if theme.MAP_RECT.collidepoint(pos):
                self.map.start_drag(pos)
        elif event.type == pygame.MOUSEBUTTONUP and event.button == 3:
            self.map.stop_drag()
        elif event.type == pygame.MOUSEMOTION:
            self.map.drag(pos)   # Does nothing unless a drag is in progress.
        elif event.type == pygame.MOUSEWHEEL:
            # Wheel events have no position, so ask the mouse directly.
            pos = self._logical_pos(pygame.mouse.get_pos())
            if theme.MAP_RECT.collidepoint(pos) and self.game:
                self.map.zoom(1.15 if event.y > 0 else 1 / 1.15, pos)
            elif theme.LOG_RECT.collidepoint(pos):
                self.log_scroll = max(0, self.log_scroll + event.y)
        elif event.type == pygame.KEYDOWN and self.game:
            # Space pauses/resumes, but only after the towers are confirmed.
            if event.key == pygame.K_SPACE and self.game.towers_locked:
                self.toggle_run()
            elif event.key == pygame.K_ESCAPE:
                self.reset_selection_keep_medium()

    # ------------------------------------------------------------------
    # Drawing
    # ------------------------------------------------------------------

    def draw(self):
        """Draw one full frame. Buttons are created while drawing, then drawn last."""
        self.buttons = []   # Rebuilt every frame, so they always match the current state.
        self.mouse = self._logical_pos(pygame.mouse.get_pos())
        self.screen.fill(theme.BACKGROUND)
        self.draw_top_bar()
        if self.game is None:
            self.draw_welcome()
        else:
            # What the map needs to know about the UI (it never reads App directly).
            state = {"layers": self.layers, "origin": self.origin, "destination": self.destination,
                     "preview_path": self.preview, "inspect": self.inspect}
            self.map.draw(self.screen, self.game, state)
            if self.game.finished:
                self.draw_result_banner()
            self.draw_log()
            self.draw_panel()
        # Buttons last, so nothing covers them.
        for button in self.buttons:
            button.draw(self.screen, self.mouse)

    def add_button(self, rect, label, action, enabled=True, active=False):
        """Register a button for this frame (handle_event uses the same list)."""
        self.buttons.append(Button(rect, label, action, enabled, active))

    def draw_top_bar(self):
        """Top bar: load, confirm towers, start/pause, step, speed and fit buttons."""
        pygame.draw.rect(self.screen, theme.PANEL_BG, theme.TOP_BAR)
        x = 8   # Left edge of the next button; grows after each one.
        self.add_button((x, 8, 150, 32), "Cargar escenario", self.ask_file)
        x += 158
        game = self.game
        if game is not None:
            # Towers can be confirmed only once.
            self.add_button((x, 8, 150, 32), "Confirmar torres", self.confirm,
                            enabled=not game.towers_locked)
            x += 158
            label = "Pausar" if self.running else ("Iniciar" if game.clock.time == 0 else "Continuar")
            self.add_button((x, 8, 100, 32), label, self.toggle_run, enabled=game.can_run(),
                            active=self.running)
            x += 108
            self.add_button((x, 8, 110, 32), f"Paso +{game.clock.dt}s", self.single_step,
                            enabled=game.can_run())
            x += 118
            self.add_button((x, 8, 110, 32), f"Velocidad x{SPEEDS[self.speed_index]}",
                            self.cycle_speed)
            x += 118
            self.add_button((x, 8, 110, 32), "Reencuadrar", lambda: self.map.fit(self.game))
            x += 122
            draw_text(self.screen, game.scenario.name[:42], (x, 16), 20, theme.TEXT_DIM)

    def draw_welcome(self):
        """Screen shown before any scenario is loaded: title and four steps."""
        pygame.draw.rect(self.screen, theme.MAP_BG, theme.MAP_RECT)
        draw_text(self.screen, "La derrota del General P. Tardo", (60, 120), 44, theme.TEXT_DARK, True)
        y = 180
        for line in ["1. Presione 'Cargar escenario' y elija un archivo JSON.",
                     "2. Revise el árbol mínimo y las torres propuestas (pestaña Planificación).",
                     "3. Confirme las torres, compre soldados y llévelos a las torres.",
                     "4. Inicie el reloj y observe cómo el convoy decide su ruta.",
                     "",
                     "Clic izquierdo: seleccionar · Rueda: zoom · Clic derecho + arrastrar: mover"]:
            draw_text(self.screen, line, (60, y), 24, theme.TEXT_DARK)
            y += 32
        # Right side: the list of errors if a file was rejected, or the status.
        self.draw_load_errors(pygame.Rect(930, 60, 440, 700))
        if not self.load_errors:
            draw_wrapped(self.screen, self.status, (930, 60), 430, 22, theme.TEXT)

    def draw_load_errors(self, rect):
        """List the problems of the rejected JSON (at most 20, to fit the area)."""
        if not self.load_errors:
            return
        y = rect.y
        y += draw_wrapped(self.screen, self.status, (rect.x, y), rect.width - 10, 22,
                          theme.LOG_COLORS["Error"]) + 6
        for error in self.load_errors[:20]:
            y += draw_wrapped(self.screen, "• " + error, (rect.x, y), rect.width - 10, 19,
                              theme.TEXT) + 2

    def draw_result_banner(self):
        """Semi-transparent banner over the map with the final result and the time."""
        rect = pygame.Rect(theme.MAP_RECT.x + 160, theme.MAP_RECT.y + 20, 600, 60)
        overlay = pygame.Surface(rect.size, pygame.SRCALPHA)   # SRCALPHA allows transparency.
        overlay.fill((20, 20, 20, 210))   # Last number = opacity (0 to 255).
        self.screen.blit(overlay, rect.topleft)
        win = self.game.result != "Derrota"   # Green for a win, red for a loss.
        color = (120, 230, 140) if win else (255, 110, 110)
        label = theme.font(36, True).render(f"{self.game.result}  (t = {self.game.clock.time:.1f} s)",
                                            True, color)
        self.screen.blit(label, label.get_rect(center=rect.center))

    def draw_log(self):
        """Event log "Qué pasó", below the map. The wheel scrolls it."""
        rect = theme.LOG_RECT
        pygame.draw.rect(self.screen, theme.PANEL_BG, rect)
        pygame.draw.line(self.screen, theme.PANEL_LINE, rect.topleft, rect.topright)
        draw_text(self.screen, "Qué pasó (rueda para desplazar)", (rect.x + 8, rect.y + 6), 20,
                  theme.TEXT_DIM, True)
        # Turn every log entry into one or more screen lines (long ones wrap).
        lines = []
        for entry in self.game.log:
            color = theme.LOG_COLORS.get(entry.category, theme.TEXT)
            text = f"[{entry.time:6.1f}s] {entry.category}: {entry.text}"
            for i, line in enumerate(wrap_lines(text, 18, rect.width - 20)):
                lines.append(("   " + line if i else line, color))   # Indent continuation lines.
        visible = 9   # Lines that fit in the log area.
        # log_scroll = lines scrolled up from the bottom; 0 shows the newest lines.
        end = max(0, len(lines) - self.log_scroll)
        start = max(0, end - visible)
        self.log_scroll = min(self.log_scroll, max(0, len(lines) - visible))   # Do not scroll past the top.
        y = rect.y + 28
        for text, color in lines[start:end]:
            draw_text(self.screen, text, (rect.x + 8, y), 18, color)
            y += 17

    def draw_panel(self):
        """Right panel: summary of the game, status message, tabs and the open tab."""
        rect = theme.PANEL_RECT
        pygame.draw.rect(self.screen, theme.PANEL_BG, rect)
        pygame.draw.line(self.screen, theme.PANEL_LINE, rect.topleft, rect.bottomleft)
        game = self.game
        x, y = rect.x + 12, rect.y + 8   # y grows as each element is drawn.
        ind = game.indicators()
        draw_text(self.screen, f"Tiempo {game.clock.time:6.1f} / {game.params['time_limit']:.0f} s",
                  (x, y), 24, theme.TEXT, True)
        draw_text(self.screen, f"Presupuesto {ind['budget_available']}"
                               f"  (reservado {ind['budget_reserved']})", (x + 220, y + 3), 19)
        y += 26
        # Where is the convoy: waiting at the entrance, on a vertex or on a corridor.
        departure = game.params["convoy_delay"]
        convoy_state = ("esperando en la entrada" if game.clock.time < departure else
                        f"en {game.convoy.vertex}" if game.convoy.corridor is None else
                        f"{game.convoy.vertex}→{game.convoy.target}")
        draw_text(self.screen, f"Enemigos vivos {ind['enemies_alive']}/{ind['enemies_total']}  "
                               f"HP {ind['enemy_hp']}  ·  convoy {convoy_state}", (x, y), 19)
        y += 20
        if self.load_errors:
            y += draw_wrapped(self.screen, "Último archivo rechazado: " + "; ".join(self.load_errors[:3]),
                              (x, y), rect.width - 24, 17, theme.LOG_COLORS["Error"])
        y += draw_wrapped(self.screen, self.status, (x, y + 2), rect.width - 24, 19,
                          theme.SELECTED) + 6

        # One button per tab, all with the same width.
        tab_w = (rect.width - 24) // len(TABS)
        for i, (key, label) in enumerate(TABS):
            # k=key fixes the value now; without it every button would open the last tab.
            self.add_button((x + i * tab_w, y, tab_w - 4, 28), label,
                            lambda k=key: self.set_tab(k), active=self.tab == key)
        y += 38
        # The open tab draws itself inside the rest of the panel.
        content = pygame.Rect(x, y, rect.width - 24, rect.bottom - y - 8)
        {"plan": self.draw_plan_tab, "defense": self.draw_defense_tab,
         "queries": self.draw_queries_tab, "stats": self.draw_stats_tab}[self.tab](content)

    def set_tab(self, key):
        """Open a tab. The route preview only makes sense in Defensa, so it is cleared."""
        self.tab = key
        if key != "defense":
            self.preview = None

    # ----- tabs -----

    def draw_plan_tab(self, area):
        """Planificación: MST, proposed towers table, map layers and position info."""
        game = self.game
        x, y = area.x, area.y
        # --- Minimum spanning tree ---
        draw_text(self.screen, "Árbol de expansión mínima (Kruskal)", (x, y), 21, theme.TEXT, True)
        y += 22
        y += draw_wrapped(self.screen, f"{len(game.tree_edges)} aristas sobre {len(game.base_component)} "
                          f"posiciones de la componente de la base. Peso total "
                          f"{game.tree_weight:.1f} s a pie. Empates: menor id de arista.",
                          (x, y), area.width, 18, theme.TEXT_DIM)
        if game.excluded_candidates:
            # Candidates the base cannot reach on foot can never be towers.
            y += draw_wrapped(self.screen, "Fuera de la componente (no elegibles): "
                              + ", ".join(game.excluded_candidates), (x, y), area.width, 18,
                              theme.LOG_COLORS["Puente"])
        y += 8
        # --- Table with one row per round of the greedy selection ---
        draw_text(self.screen, f"Torres propuestas (K = {game.params['max_towers']}, "
                               f"D0 = {game.params['d0']})", (x, y), 21, theme.TEXT, True)
        y += 22
        draw_text(self.screen, "Ronda Torre     S(p)    C(p)  DT(B,p)", (x, y), 18, theme.TEXT_DIM,
                  mono=True)
        y += 18
        for i, step in enumerate(game.plan.steps, start=1):
            draw_text(self.screen, f"{i:>5} {step.position_id:<6} {step.score:7.2f} "
                                   f"{step.coverage:7.1f} {step.tree_distance:8.1f}", (x, y), 18,
                      mono=True)
            y += 18
        y += 4
        y += draw_wrapped(self.screen, f"Cobertura: {game.plan.covered_length:.1f} de "
                          f"{game.plan.total_length:.1f} ({game.plan.coverage_percent():.0f} %). "
                          f"Empates: menor DT, luego id.", (x, y), area.width, 18, theme.TEXT_DIM)
        y += 8
        # --- Layer buttons: 3 per row ---
        draw_text(self.screen, "Capas del mapa", (x, y), 21, theme.TEXT, True)
        y += 24
        names = [("ge", "Grafo GE"), ("gm", "Laberinto GM"), ("mst", "Árbol mínimo"),
                 ("coverage", "Cobertura"), ("ranges", "Alcances"), ("weights", "Pesos w(e)")]
        for i, (key, label) in enumerate(names):
            bx = x + (i % 3) * 145    # Column: 0, 1 or 2.
            by = y + (i // 3) * 34    # Row: 0 or 1.
            self.add_button((bx, by, 138, 28), label, lambda k=key: self.toggle_layer(k),
                            active=self.layers[key])
        y += 76
        if not game.towers_locked:
            self.add_button((x, y, area.width, 34), "Confirmar torres e ir a Defensa", self.confirm)
            y += 42
        self.draw_inspect(x, y, area.width)

    def toggle_layer(self, key):
        """Show or hide one map layer."""
        self.layers[key] = not self.layers[key]

    def draw_inspect(self, x, y, width):
        """Data of the position clicked on the map (shown at the end of Planificación)."""
        if self.inspect is None or not self.game.ge.has_vertex(self.inspect):
            draw_wrapped(self.screen, "Haga clic en una posición del mapa para ver sus datos.",
                         (x, y), width, 18, theme.TEXT_DIM)
            return
        game = self.game
        p = game.ge.vertex(self.inspect)
        draw_text(self.screen, f"Posición {p.id} — {KIND_NAMES_ES[p.kind]}", (x, y), 21, theme.TEXT, True)
        y += 22
        # Build the list of facts first, then draw them.
        info = [f"Coordenadas ({p.x}, {p.y}), altura z = {p.height}"]
        if p.id in game.tree_distance:
            info.append(f"DT(B,{p.id}) sobre el árbol = {game.tree_distance[p.id]:.1f} s")
        if p.is_candidate():
            watched = sorted(game.plan.watched.get(p.id, []))
            info.append(f"RV = {p.watch_radius}; vigila: {', '.join(watched) or 'ninguno'}")
        if p.id in game.towers:
            t = game.towers[p.id]
            info.append(f"Torre: {', '.join(t.occupants) or 'vacía'}; reservas: "
                        f"{', '.join(t.reserved) or 'ninguna'}")
        here = game.soldiers_at(p.id, only_available=False)
        if here:
            info.append("Soldados aquí: " + ", ".join(f"{s.id} ({s.name()})" for s in here))
        for line in info:
            y += draw_wrapped(self.screen, line, (x, y), width, 18)

    def draw_defense_tab(self, area):
        """Defensa: buy soldiers, choose the medium, build an order and see the towers."""
        game = self.game
        x, y = area.x, area.y
        # --- Buy soldiers (only after the towers are confirmed) ---
        draw_text(self.screen, "Comprar soldados (aparecen en la base)", (x, y), 21, theme.TEXT, True)
        y += 24
        for i, (kind, info) in enumerate(SOLDIER_TYPES.items()):
            enabled = (game.towers_locked and not game.finished
                       and game.budget.can_pay(info["cost"]))
            self.add_button((x + i * 145, y, 138, 30), f"{info['name']} {info['cost']}",
                            lambda k=kind: self.buy(k), enabled=enabled)
        y += 34
        draw_text(self.screen, "Infantería 10 daño·1/s·alc 5   Francotirador 50·0.5/s·20   "
                               "Artillero 100·0.2/s·15 (área)", (x, y), 16, theme.TEXT_DIM)
        y += 22
        # --- Medium: on foot, moto and one button per helicopter ---
        draw_text(self.screen, "Transporte", (x, y), 21, theme.TEXT, True)
        y += 24
        media = [(FOOT, "A pie (1)"), (MOTO, "Moto (1-2)")]
        for heli in game.helicopters.values():
            media.append((heli.id, f"{heli.id} ${heli.cost} {heli.uses}/{heli.max_uses}"))
        for i, (key, label) in enumerate(media):
            bx = x + (i % 3) * 145
            by = y + (i // 3) * 34
            heli = game.helicopters.get(key)   # None for FOOT and MOTO.
            enabled = heli is None or heli.is_available()   # A helicopter with no uses left is off.
            self.add_button((bx, by, 138, 28), label, lambda k=key: self.set_medium(k),
                            enabled=enabled, active=self.medium == key)
        y += 34 * ((len(media) + 2) // 3) + 4   # Rows used: ceil(len(media) / 3).
        y += draw_wrapped(self.screen, "Clic en una posición con soldados (origen) y luego en el "
                          "destino. Esc limpia la selección.", (x, y), area.width, 18,
                          theme.TEXT_DIM) + 4
        draw_text(self.screen, f"Origen: {self.origin or '—'}    Destino: {self.destination or '—'}",
                  (x, y), 20, theme.TEXT, True)
        y += 24
        # --- Soldiers at the origin (click to select or unselect; 12 at most) ---
        if self.origin:
            soldiers = game.soldiers_at(self.origin)
            for i, s in enumerate(soldiers[:12]):
                bx = x + (i % 4) * 108
                by = y + (i // 4) * 30
                self.add_button((bx, by, 102, 26), f"{s.id} {s.name()[:7]}",
                                lambda sid=s.id: self.toggle_soldier(sid), active=s.id in self.selected)
            y += 30 * ((min(len(soldiers), 12) + 3) // 4) + 4
        # --- Route information for the chosen medium ---
        if self.preview is not None:
            y += draw_wrapped(self.screen, f"Ruta Dijkstra: {' → '.join(self.preview.vertices)} "
                              f"({self.preview.cost:.1f} s)", (x, y), area.width, 18,
                              theme.ROUTE_PREVIEW)
        elif self.destination and self.medium in (FOOT, MOTO):
            y += draw_wrapped(self.screen, "No hay ruta con este medio.", (x, y), area.width, 18,
                              theme.LOG_COLORS["Error"])
        elif self.destination:
            # Helicopter: straight line, so time = distance / speed.
            heli = game.helicopters[self.medium]
            a, b = game.ge.vertex(self.origin), game.ge.vertex(self.destination)
            dist = ((a.x - b.x) ** 2 + (a.y - b.y) ** 2) ** 0.5
            y += draw_wrapped(self.screen, f"Vuelo directo {dist:.1f} u → {dist / heli.speed:.1f} s "
                              f"(más el tramo hasta la recogida).", (x, y), area.width, 18,
                              theme.ROUTE_PREVIEW)
        y += 6
        # "Enviar" is enabled only when the order is complete. Game validates it again.
        ready = (self.origin and self.destination and self.selected and game.towers_locked
                 and not game.finished)
        self.add_button((x, y, 200, 32), "Enviar", self.send_order, enabled=bool(ready))
        self.add_button((x + 210, y, 200, 32), "Limpiar selección", self.reset_selection_keep_medium)
        y += 42
        # --- Built towers: occupants (3 max) and reserved soldiers still on the way ---
        draw_text(self.screen, "Torres", (x, y), 21, theme.TEXT, True)
        y += 22
        for tower in game.towers.values():
            names = ", ".join(f"{sid}({game.soldiers[sid].name()[:4]})" for sid in tower.occupants)
            text = f"{tower.id}: {len(tower.occupants)}/3 {names}"
            if tower.reserved:
                text += f"  reservas {', '.join(tower.reserved)}"
            y += draw_wrapped(self.screen, text, (x, y), area.width, 18)

    def draw_queries_tab(self, area):
        """Consultas: buttons that run a query, and the result of the last one."""
        x, y = area.x, area.y
        queries = [("convoy", "Ruta del convoy"), ("weights", "Pesos w(e)"),
                   ("floyd", "Floyd–Warshall"), ("bridges", "Puentes"), ("trips", "Traslados")]
        for i, (key, label) in enumerate(queries):
            bx = x + (i % 3) * 145
            by = y + (i // 3) * 34
            self.add_button((bx, by, 138, 28), label, lambda k=key: self.query(k))
        y += 76
        if not self.query_lines:
            draw_wrapped(self.screen, "Elija una consulta. Los resultados se recalculan con el "
                         "estado actual de los grafos.", (x, y), area.width, 18, theme.TEXT_DIM)
            return
        draw_text(self.screen, self.query_title, (x, y), 20, theme.TEXT, True)
        y += 24
        for line in self.query_lines:
            if y > area.bottom - 18:
                # No more room: show "…" and stop instead of drawing outside the panel.
                draw_text(self.screen, "…", (x, y), 18, theme.TEXT_DIM)
                break
            if self.query_mono:
                y += draw_text(self.screen, line, (x, y), 18, mono=True) + 2
            else:
                y += draw_wrapped(self.screen, line, (x, y), area.width, 18)

    def draw_stats_tab(self, area):
        """Indicadores: totals from Game.indicators(), enemy life bars and helicopters."""
        game = self.game
        x, y = area.x, area.y
        ind = game.indicators()   # Dictionary with every counter of the simulation.
        states = ", ".join(f"{STATE_NAMES_ES[k]} {v}" for k, v in ind["soldier_states"].items())
        lines = [
            f"Presupuesto: disponible {ind['budget_available']}, reservado {ind['budget_reserved']}, "
            f"gastado {ind['budget_spent']}, recompensas {ind['budget_earned']}",
            f"Soldados: {ind['soldiers']} ({states or 'ninguno'})",
            f"Disparos {ind['shots']}, daño causado {ind['damage_dealt']}, máquinas destruidas "
            f"{ind['kills']}",
            f"Decisiones del convoy {ind['convoy_decisions']}, alternativas por no retroceder "
            f"{ind['convoy_alternatives']}, retrocesos {ind['convoy_backtracks']}",
            f"Puentes destruidos {ind['bridges_destroyed']}, reconstruidos {ind['bridges_rebuilt']}, "
            f"ingenieros libres {ind['engineers_free']}",
            f"Traslados terrestres {ind['ground_trips']}, recálculos {ind['route_recalculations']}, "
            f"soldados detenidos {ind['soldiers_stopped']}, vuelos {ind['flights']}",
            f"Cobertura de torres {ind['coverage_percent']:.0f} %",
        ]
        for line in lines:
            y += draw_wrapped(self.screen, line, (x, y), area.width, 18) + 4
        y += 6
        # --- One life bar per enemy machine, in two columns ---
        draw_text(self.screen, "Máquinas enemigas", (x, y), 21, theme.TEXT, True)
        y += 24
        for i, unit in enumerate(game.convoy.units):
            bx = x + (i % 2) * 215
            by = y + (i // 2) * 20
            draw_text(self.screen, f"{unit.id} {unit.name()[:8]}", (bx, by), 17,
                      theme.TEXT if unit.alive else theme.TEXT_DIM)   # Dim if destroyed.
            pygame.draw.rect(self.screen, (80, 20, 20), (bx + 110, by + 3, 90, 9))   # Background.
            pygame.draw.rect(self.screen, (60, 200, 60),
                             (bx + 110, by + 3, int(90 * unit.hp / unit.max_hp), 9))   # Current hp.
        y += 20 * ((len(game.convoy.units) + 1) // 2) + 8   # Rows used: ceil(units / 2).
        # --- Helicopters ---
        draw_text(self.screen, "Helicópteros", (x, y), 21, theme.TEXT, True)
        y += 24
        for heli in game.helicopters.values():
            state = "en vuelo" if heli.busy else f"en {heli.location}"
            draw_text(self.screen, f"{heli.id}: {state}, usos {heli.uses}/{heli.max_uses}, "
                                   f"costo {heli.cost}, vel {heli.speed}", (x, y), 18)
            y += 20


def main():
    """Entry point used by main.py."""
    App().run()
