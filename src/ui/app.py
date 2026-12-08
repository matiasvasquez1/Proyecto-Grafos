"""Pygame application: top bar, map, side panel with tabs and event log.

The interface never changes the simulation directly: it calls the public
methods of ``Game`` and shows the ActionResult message it receives.
"""

import os

import pygame

from src.models.connections import FOOT, MOTO
from src.models.positions import KIND_NAMES_ES
from src.models.units import IN_TOWER, SOLDIER_TYPES, STATE_NAMES_ES
from src.persistence.scenario_loader import load_scenario
from src.simulation.game import DEFEAT, Game
from src.ui import theme
from src.ui.map_view import MapView
from src.ui.widgets import (Button, bar, card, draw_text, draw_wrapped, stat_card,
                            wrap_lines)

TABS = [("plan", "Plan"), ("defense", "Defensa"), ("queries", "Consultas"), ("stats", "Indicadores")]
SPEEDS = [1, 2, 5, 10]
MAX_STEPS_PER_FRAME = 300
SHOT_LIFETIME = 0.35   # seconds a shot line stays on screen

SOLDIER_HELP = {
    "infantry": "Barato, alcance muy corto (5)",
    "sniper": "Mucho daño a una máquina, alcance largo (20)",
    "artillery": "Golpea a TODAS las máquinas en rango (15)",
}

GUIDE_STEPS = [
    "Cargar un escenario JSON",
    "Revisar el árbol mínimo y las torres propuestas",
    "Confirmar las torres",
    "Comprar soldados",
    "Llevar soldados a las torres",
    "Iniciar el reloj",
    "Observar cómo decide el convoy",
]


class App:
    def __init__(self, headless=False):
        pygame.init()
        pygame.display.set_caption("La derrota del General P. Tardo — Grafos")
        size = theme.PREFERRED_SIZE if headless else theme.choose_window_size()
        self.layout = theme.Layout(*size)
        self.screen = pygame.display.set_mode(size)
        self.headless = headless
        self.clock = pygame.time.Clock()
        self.map = MapView(self.layout.map)
        # Small screens: shorter cards and guide so the panel still fits.
        self.compact = size[1] < 820
        self.game = None
        self.buttons = []
        self.tab = "plan"
        self.running = False
        self.speed_index = 0
        self.accumulator = 0.0
        self.log_scroll = 0
        self.frame = 0
        self.shots = []
        self.status = "Presione 'Cargar escenario' para empezar."
        self.status_ok = True
        self.load_errors = []
        self.query_title = ""
        self.query_lines = []
        self.query_mono = False
        self.layers = {"ge": True, "gm": True, "mst": True, "coverage": True,
                       "ranges": False, "weights": False}
        self.mouse = (0, 0)
        self.reset_selection()
        self.inspect = None

    def notify(self, message, ok=True):
        self.status = message
        self.status_ok = ok

    # ------------------------------------------------------------------
    # Scenario loading
    # ------------------------------------------------------------------

    def ask_file(self):
        """Native file chooser (tkinter is part of the standard library)."""
        try:
            import tkinter
            from tkinter import filedialog
            root = tkinter.Tk()
            root.withdraw()
            root.attributes("-topmost", True)
            path = filedialog.askopenfilename(
                title="Seleccione el escenario JSON",
                filetypes=[("Escenario JSON", "*.json"), ("Todos", "*.*")])
            root.destroy()
        except Exception as error:   # noqa: BLE001 - any GUI error is reported to the user
            self.notify(f"No se pudo abrir el selector de archivos: {error}", ok=False)
            return
        if path:
            self.load_path(path)

    def load_path(self, path):
        scenario, errors = load_scenario(path)
        if errors:
            # Atomic load: the previous scenario stays untouched.
            self.load_errors = errors
            self.notify(f"Archivo rechazado ({len(errors)} problema(s)). Se conserva el "
                        f"escenario anterior.", ok=False)
            return False
        self.game = Game(scenario)
        self.load_errors = []
        self.running = False
        self.accumulator = 0.0
        self.log_scroll = 0
        self.shots = []
        self.tab = "plan"
        self.reset_selection()
        self.inspect = None
        self.query_lines = []
        self.map.fit(self.game)
        self.notify(f"Escenario cargado: {os.path.basename(path)}. Revise el plan y confirme las torres.")
        return True

    # ------------------------------------------------------------------
    # Selection for transport orders
    # ------------------------------------------------------------------

    def reset_selection(self):
        self.origin = None
        self.destination = None
        self.selected = []
        self.medium = FOOT
        self.preview = None

    def reset_selection_keep_medium(self):
        medium = self.medium
        self.reset_selection()
        self.medium = medium

    def capacity(self):
        if self.medium == FOOT:
            return 1
        if self.medium == MOTO:
            return 2
        return 4

    def set_medium(self, medium):
        self.medium = medium
        self.selected = self.selected[:self.capacity()]
        self.update_preview()

    def toggle_soldier(self, sid):
        if sid in self.selected:
            self.selected.remove(sid)
        elif len(self.selected) < self.capacity():
            self.selected.append(sid)
        else:
            self.notify(f"Este medio lleva máximo {self.capacity()} soldado(s).", ok=False)

    def update_preview(self):
        self.preview = None
        if self.game and self.origin and self.destination and self.medium in (FOOT, MOTO):
            self.preview = self.game.route_preview(self.origin, self.destination, self.medium)

    def click_map(self, pos):
        if self.game is None:
            return
        vertex = self.map.vertex_at(self.game, pos)
        if vertex is None:
            return
        self.inspect = vertex
        if self.tab != "defense":
            return
        if self.origin is None or self.destination is not None:
            available = self.game.soldiers_at(vertex)
            if not available:
                self.notify(f"No hay soldados disponibles en {vertex}. Elija una posición con "
                            f"soldados (por ejemplo la base B).", ok=False)
                self.reset_selection_keep_medium()
                return
            self.origin = vertex
            self.destination = None
            self.selected = [s.id for s in available[:self.capacity()]]
            self.notify(f"Origen {vertex}. Ahora haga clic en la torre destino.")
        elif vertex == self.origin:
            self.notify("El destino debe ser diferente del origen.", ok=False)
        else:
            self.destination = vertex
            self.update_preview()
            self.notify(f"Destino {vertex}. Revise la ruta azul y presione Enviar.")

    def send_order(self):
        game = self.game
        if self.medium in (FOOT, MOTO):
            result = game.move_soldiers(list(self.selected), self.destination, self.medium)
        else:
            result = game.order_flight(self.medium, list(self.selected), self.destination)
        self.notify(result.message, result.ok)
        if result.ok:
            self.reset_selection_keep_medium()

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------

    def confirm(self):
        result = self.game.confirm_towers()
        self.notify(result.message + (" Ahora compre soldados." if result.ok else ""), result.ok)
        if result.ok:
            self.tab = "defense"

    def toggle_run(self):
        self.running = not self.running

    def single_step(self):
        self.running = False
        self._step_game()

    def set_speed(self, index):
        self.speed_index = index

    def buy(self, kind):
        result = self.game.buy_soldier(kind)
        self.notify(result.message, result.ok)

    def query(self, name):
        game = self.game
        lines = []
        self.query_mono = False
        if name == "convoy":
            decision = game.convoy_route_preview()
            self.query_title = "Ruta del convoy si decidiera ahora (Dijkstra)"
            lines.append(" → ".join(decision.path.vertices))
            lines.append(f"Costo total w = {decision.path.cost:.1f}")
            lines.append(f"Motivo: {decision.reason}")
            weights = game.current_weights()
            for c in decision.path.edges:
                lines.append(f"  {c.id}: tiempo {c.travel_time():.1f}  ·  peso con peligro {weights[c.id]:.1f}")
        elif name == "weights":
            self.query_title = "Pesos w(e) = t(e) + α·P(e) con las defensas actuales"
            weights = game.current_weights()
            for c in sorted(game.gm.edges.values(), key=lambda c: -weights[c.id]):
                penalty = weights[c.id] - c.travel_time()
                lines.append(f"{c.id} ({c.u}–{c.v}): t={c.travel_time():.1f}  peligro={penalty:.1f}  "
                             f"w={weights[c.id]:.1f}")
        elif name == "floyd":
            self.query_title = "Floyd–Warshall: tiempos a pie (s) entre base y torres"
            self.query_mono = True
            ids, table = game.tower_time_matrix()
            lines.append("      " + "".join(f"{b:>7}" for b in ids))
            for a in ids:
                row = "".join(f"{table[a][b]:7.1f}" if table[a][b] != float("inf") else "    inf"
                              for b in ids)
                lines.append(f"{a:>6}" + row)
        elif name == "bridges":
            self.query_title = "Estado de los puentes"
            for road in game.ge.edges.values():
                if not road.is_bridge:
                    continue
                if road.destroyed:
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
                lines.append(f"{trip.id} {', '.join(trip.soldier_ids)} → {trip.destination} "
                             f"({state}); ruta {' → '.join(trip.path.vertices[trip.step:])}")
            for flight in game.flights.values():
                lines.append(f"{flight.id} {flight.helicopter.id} → {flight.to_vertex}; "
                             f"a bordo {', '.join(flight.aboard) or '—'}")
            if not lines:
                lines.append("No hay traslados en curso.")
        self.query_lines = lines

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------

    def run(self):
        while True:
            seconds = self.clock.tick(60) / 1000.0
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    pygame.quit()
                    return
                self.handle_event(event)
            self.advance(seconds)
            self.draw()
            pygame.display.flip()

    def _step_game(self):
        self.game.step()
        for sid, tower_id in self.game.last_shots:
            self.shots.append([tower_id, self.game.soldiers[sid].kind, 0.0])

    def advance(self, seconds):
        self.frame += 1
        for shot in self.shots:
            shot[2] += seconds
        self.shots = [s for s in self.shots if s[2] < SHOT_LIFETIME][-40:]
        if not (self.running and self.game and self.game.can_run()):
            self.accumulator = 0.0
            return
        self.accumulator += seconds * SPEEDS[self.speed_index]
        steps = min(int(self.accumulator / self.game.clock.dt), MAX_STEPS_PER_FRAME)
        self.accumulator -= steps * self.game.clock.dt
        for _ in range(steps):
            self._step_game()
        if self.game.finished:
            self.running = False
            self.notify(f"Fin de la simulación: {self.game.result}", self.game.result != DEFEAT)

    def handle_event(self, event):
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            for button in self.buttons:
                if button.handle_click(event.pos):
                    return
            if self.layout.map.collidepoint(event.pos):
                self.click_map(event.pos)
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 3:
            if self.layout.map.collidepoint(event.pos):
                self.map.start_drag(event.pos)
        elif event.type == pygame.MOUSEBUTTONUP and event.button == 3:
            self.map.stop_drag()
        elif event.type == pygame.MOUSEMOTION:
            self.map.drag(event.pos)
        elif event.type == pygame.MOUSEWHEEL:
            pos = pygame.mouse.get_pos()
            if self.layout.map.collidepoint(pos) and self.game:
                self.map.zoom(1.15 if event.y > 0 else 1 / 1.15, pos)
            elif self.layout.log.collidepoint(pos):
                self.log_scroll = max(0, self.log_scroll + event.y)
        elif event.type == pygame.KEYDOWN and self.game:
            if event.key == pygame.K_SPACE and self.game.towers_locked:
                self.toggle_run()
            elif event.key == pygame.K_ESCAPE:
                self.reset_selection_keep_medium()
            elif event.key == pygame.K_l:
                self.map.show_legend = not self.map.show_legend
            elif event.key in (pygame.K_1, pygame.K_2, pygame.K_3, pygame.K_4):
                self.set_tab(TABS[event.key - pygame.K_1][0])

    # ------------------------------------------------------------------
    # Drawing
    # ------------------------------------------------------------------

    def draw(self):
        self.buttons = []
        self.mouse = pygame.mouse.get_pos()
        self.screen.fill(theme.BACKGROUND)
        self.draw_top_bar()
        if self.game is None:
            self.draw_welcome()
        else:
            hover = self.map.vertex_at(self.game, self.mouse) if self.layout.map.collidepoint(self.mouse) else None
            state = {"layers": self.layers, "origin": self.origin, "destination": self.destination,
                     "preview_path": self.preview, "inspect": self.inspect, "hover": hover,
                     "shots": self.shots, "tick": self.frame}
            self.map.draw(self.screen, self.game, state)
            self.draw_log()
            self.draw_panel()
            if self.game.finished:
                self.draw_result()
        for button in self.buttons:
            button.draw(self.screen, self.mouse)
        if self.game is not None and not self.game.finished:
            self.map.draw_hover(self.screen, self.game, self.mouse)

    def add_button(self, rect, label, action, enabled=True, active=False, style="normal", color=None):
        self.buttons.append(Button(rect, label, action, enabled, active, style, color))

    # ----- top bar -----

    def draw_top_bar(self):
        top = self.layout.top
        pygame.draw.rect(self.screen, theme.TOP_BG, top)
        pygame.draw.line(self.screen, theme.LINE, top.bottomleft, top.bottomright)
        draw_text(self.screen, "Proyecto Grafos", (14, 11), 22, theme.TEXT, bold=True)
        subtitle = self.game.scenario.name if self.game else "Estructuras de Datos"
        draw_text(self.screen, subtitle[:46], (14, 33), 15, theme.TEXT_DIM)

        x = 400
        self.add_button((x, 12, 150, 36), "Cargar escenario", self.ask_file,
                        style="primary" if self.game is None else "normal")
        x += 158
        game = self.game
        if game is None:
            return
        self.add_button((x, 12, 150, 36), "Confirmar torres", self.confirm,
                        enabled=not game.towers_locked,
                        style="primary" if not game.towers_locked else "normal")
        x += 158
        label = "Pausar" if self.running else ("Iniciar" if game.clock.time == 0 else "Continuar")
        self.add_button((x, 12, 110, 36), label, self.toggle_run, enabled=game.can_run(),
                        style="primary" if game.can_run() and not self.running else "normal",
                        active=self.running)
        x += 118
        self.add_button((x, 12, 96, 36), f"Paso {game.clock.dt}s", self.single_step,
                        enabled=game.can_run())
        x += 110
        draw_text(self.screen, "Velocidad", (x, 4), 14, theme.TEXT_DIM)
        for i, speed in enumerate(SPEEDS):
            self.add_button((x + i * 44, 20, 40, 30), f"x{speed}", lambda i=i: self.set_speed(i),
                            active=self.speed_index == i)
        x += 4 * 44 + 12
        if x + 110 <= self.layout.size[0] - 10:
            self.add_button((x, 12, 110, 36), "Reencuadrar", lambda: self.map.fit(self.game))

    # ----- welcome -----

    def draw_welcome(self):
        area = pygame.Rect(0, self.layout.top.bottom, self.layout.size[0],
                           self.layout.size[1] - self.layout.top.bottom)
        pygame.draw.rect(self.screen, theme.BACKGROUND, area)
        center_x = area.centerx
        y = area.y + 50
        title = theme.font(46, True).render("La derrota del General P. Tardo", True, theme.TEXT)
        self.screen.blit(title, title.get_rect(midtop=(center_x, y)))
        y += 58
        sub = theme.font(21).render("Defienda el corredor: un convoy de máquinas cruza el laberinto "
                                    "y sus soldados deben detenerlo desde las torres.", True, theme.TEXT_DIM)
        self.screen.blit(sub, sub.get_rect(midtop=(center_x, y)))
        y += 50
        width = 760
        box = pygame.Rect(center_x - width // 2, y, width, 300)
        card(self.screen, box)
        steps = [
            ("1", "Cargue un escenario", "Botón de arriba. Elija un archivo de la carpeta data."),
            ("2", "Revise el plan", "Kruskal arma el árbol mínimo y el sistema propone las torres."),
            ("3", "Confirme las torres y compre soldados", "Infantería, francotiradores y artilleros."),
            ("4", "Lleve los soldados a las torres", "A pie, en moto o en helicóptero (Dijkstra)."),
            ("5", "Inicie el reloj", "El convoy busca la ruta con menos tiempo y peligro."),
        ]
        sy = box.y + 22
        for number, head, body in steps:
            draw_text(self.screen, number + ".", (box.x + 30, sy + 2), 21, theme.GOLD, bold=True)
            draw_text(self.screen, head, (box.x + 70, sy + 2), 21, theme.TEXT, bold=True)
            draw_text(self.screen, body, (box.x + 70, sy + 25), 17, theme.TEXT_DIM)
            sy += 54
        y = box.bottom + 24
        self.add_button((center_x - 140, y, 280, 48), "Cargar escenario", self.ask_file, style="primary")
        y += 66
        hint = "Mapa: clic = seleccionar · rueda = zoom · clic derecho + arrastrar = mover · espacio = pausa · L = leyenda"
        h = theme.font(16).render(hint, True, theme.TEXT_DIM)
        self.screen.blit(h, h.get_rect(midtop=(center_x, y)))
        if self.load_errors:
            ebox = pygame.Rect(center_x - width // 2, y + 34, width, 30 + 20 * min(6, len(self.load_errors)))
            card(self.screen, ebox, border=theme.BAD)
            ey = ebox.y + 8
            draw_text(self.screen, self.status, (ebox.x + 14, ey), 17, theme.BAD, bold=True)
            for error in self.load_errors[:6]:
                ey += 20
                draw_text(self.screen, "• " + error, (ebox.x + 14, ey), 16)

    # ----- overlays on the map -----

    def draw_result(self):
        game = self.game
        rect = self.layout.map
        box = pygame.Rect(0, 0, 520, 250)
        box.center = rect.center
        win = game.result != DEFEAT
        card(self.screen, box, color=theme.PANEL_BG, border=theme.GOOD if win else theme.BAD)
        title = theme.font(38, True).render(game.result, True, theme.GOOD if win else theme.BAD)
        self.screen.blit(title, title.get_rect(midtop=(box.centerx, box.y + 22)))
        ind = game.indicators()
        lines = [
            f"Tiempo: {game.clock.time:.1f} s",
            f"Máquinas destruidas: {ind['kills']} de {ind['enemies_total']}",
            f"Daño causado: {ind['damage_dealt']} · disparos: {ind['shots']}",
            f"Decisiones del convoy: {ind['convoy_decisions']} · puentes destruidos: {ind['bridges_destroyed']}",
            f"Recompensas ganadas: {ind['budget_earned']}",
        ]
        y = box.y + 80
        for line in lines:
            surface_line = theme.font(18).render(theme.clean(line), True, theme.TEXT)
            self.screen.blit(surface_line, surface_line.get_rect(midtop=(box.centerx, y)))
            y += 24
        hint = theme.font(16).render("Cargue el escenario otra vez para jugar de nuevo", True, theme.TEXT_DIM)
        self.screen.blit(hint, hint.get_rect(midtop=(box.centerx, box.bottom - 30)))

    # ----- log -----

    def draw_log(self):
        rect = self.layout.log
        pygame.draw.rect(self.screen, theme.PANEL_BG, rect)
        pygame.draw.line(self.screen, theme.LINE, rect.topleft, rect.topright)
        draw_text(self.screen, "Registro", (rect.x + 10, rect.y + 6), 17, theme.TEXT, bold=True)
        draw_text(self.screen, "(rueda del mouse para ver más)", (rect.x + 90, rect.y + 8), 14, theme.TEXT_DIM)
        lines = []
        for entry in self.game.log:
            color = theme.BAD if entry.category == "Error" else (220, 218, 200)
            text = f"{entry.time:5.1f}s  {entry.category}: {entry.text}"
            for line in wrap_lines(text, 16, rect.width - 24):
                lines.append((line, color))
        visible = (rect.height - 32) // 17
        self.log_scroll = min(self.log_scroll, max(0, len(lines) - visible))
        end = max(0, len(lines) - self.log_scroll)
        start = max(0, end - visible)
        y = rect.y + 28
        for text, color in lines[start:end]:
            draw_text(self.screen, text, (rect.x + 10, y), 16, color)
            y += 17

    def draw_panel(self):
        rect = self.layout.panel
        pygame.draw.rect(self.screen, theme.PANEL_BG, rect)
        pygame.draw.line(self.screen, theme.LINE, rect.topleft, rect.bottomleft)
        game = self.game
        ind = game.indicators()
        x, y = rect.x + 12, rect.y + 12
        w = (rect.width - 34) // 2
        ch = 52

        limit = game.params["time_limit"]
        departure = game.params["convoy_delay"]
        if game.clock.time < departure:
            convoy_note = f"convoy sale en {departure - game.clock.time:.0f} s"
        else:
            convoy_note = "convoy en marcha" if not game.finished else "simulación terminada"
        stat_card(self.screen, pygame.Rect(x, y, w, ch), "Tiempo", f"{game.clock.time:.1f} s",
                  f"de {limit:.0f} s · {convoy_note}", theme.ACCENT, game.clock.time / limit)
        stat_card(self.screen, pygame.Rect(x + w + 10, y, w, ch), "Presupuesto",
                  f"${ind['budget_available']}",
                  f"reservado ${ind['budget_reserved']} · ganado ${ind['budget_earned']}", theme.GOLD)
        y += ch + 10
        total_hp = sum(u.max_hp for u in game.convoy.units)
        stat_card(self.screen, pygame.Rect(x, y, w, ch), "Convoy enemigo",
                  f"{ind['enemies_alive']}/{ind['enemies_total']} vivas",
                  f"vida total {ind['enemy_hp']}/{total_hp}", theme.BAD, ind['enemy_hp'] / total_hp)
        in_towers = sum(1 for s in game.soldiers.values() if s.state == IN_TOWER)
        towers = len(game.towers) or len(game.plan.tower_ids())
        stat_card(self.screen, pygame.Rect(x + w + 10, y, w, ch), "Defensa",
                  f"{in_towers}/{towers * 3} en torres",
                  f"{len(game.soldiers)} soldados · {towers} torres", theme.GOOD,
                  in_towers / (towers * 3) if towers else 0)
        y += ch + 10

        y = self.draw_guide(x, y, rect.width - 24)
        # Last message in a yellow box (red-ish when something failed).
        box_h = 12 + 18 * len(wrap_lines(self.status, 16, rect.width - 50))
        status_box = pygame.Rect(x, y, rect.width - 24, box_h)
        pygame.draw.rect(self.screen, theme.NOTE if self.status_ok else theme.NOTE_ERROR, status_box)
        pygame.draw.rect(self.screen, theme.NOTE_TEXT, status_box, 2)
        draw_wrapped(self.screen, self.status, (x + 10, y + 7), rect.width - 50, 16, theme.NOTE_TEXT)
        y += box_h + 10

        tab_w = (rect.width - 24) // len(TABS)
        for i, (key, label) in enumerate(TABS):
            self.add_button((x + i * tab_w, y, tab_w - 4, 32), label,
                            lambda k=key: self.set_tab(k), active=self.tab == key, style="tab")
        y += 42
        content = pygame.Rect(x, y, rect.width - 24, rect.bottom - y - 8)
        {"plan": self.draw_plan_tab, "defense": self.draw_defense_tab,
         "queries": self.draw_queries_tab, "stats": self.draw_stats_tab}[self.tab](content)

    def current_step(self):
        """Index in GUIDE_STEPS of what the user should do now."""
        game = self.game
        if not game.towers_locked:
            return 2
        if not game.soldiers:
            return 3
        anyone_placed = any(s.state == IN_TOWER for s in game.soldiers.values()) or game.trips or game.flights
        if not anyone_placed:
            return 4
        if game.clock.time == 0 and not self.running:
            return 5
        return 6

    def draw_guide(self, x, y, width):
        """One plain line that says which step the user is on."""
        if self.game.finished:
            text = "Terminado: revise la pestaña Indicadores o cargue otro escenario."
        else:
            step = self.current_step()
            text = f"Paso {step + 1} de {len(GUIDE_STEPS)}: {GUIDE_STEPS[step]}"
        height = draw_wrapped(self.screen, text, (x, y), width, 16, theme.TEXT_DIM)
        return y + height + 6

    def set_tab(self, key):
        self.tab = key
        if key != "defense":
            self.preview = None

    def section(self, title, x, y):
        draw_text(self.screen, title.upper(), (x, y), 15, theme.TEXT_DIM, bold=True)
        return y + 20

    # ----- tabs -----

    def draw_plan_tab(self, area):
        game = self.game
        x, y = area.x, area.y
        y = self.section("Árbol de expansión mínima (Kruskal)", x, y)
        y += draw_wrapped(self.screen, f"{len(game.tree_edges)} aristas conectan las "
                          f"{len(game.base_component)} posiciones alcanzables desde la base. "
                          f"Peso total: {game.tree_weight:.1f} s a pie.", (x, y), area.width, 16) + 2
        if game.excluded_candidates:
            y += draw_wrapped(self.screen, "No elegibles (no conectan con la base): "
                              + ", ".join(game.excluded_candidates), (x, y), area.width, 16, theme.WARN) + 2
        y += 6
        y = self.section(f"Torres propuestas · K = {game.params['max_towers']}, D0 = {game.params['d0']}", x, y)
        header = pygame.Rect(x, y, area.width, 22)
        card(self.screen, header, radius=6)
        draw_text(self.screen, "Ronda Torre     S(p)    C(p)  DT(B,p)", (x + 8, y + 3), 16, theme.TEXT_DIM, mono=True)
        y += 24
        for i, step in enumerate(game.plan.steps, start=1):
            draw_text(self.screen, f"{i:>5} {step.position_id:<6} {step.score:7.2f} "
                                   f"{step.coverage:7.1f} {step.tree_distance:8.1f}", (x + 8, y), 16, mono=True)
            y += 19
        y += 4
        draw_text(self.screen, f"Cobertura: {game.plan.coverage_percent():.0f} %", (x, y), 16, theme.TEXT, bold=True)
        bar(self.screen, (x + 130, y + 5, area.width - 130, 8), game.plan.coverage_percent() / 100,
            theme.CORRIDOR_COVERED)
        y += 24
        y = self.section("Mostrar en el mapa", x, y)
        names = [("ge", "Red de soldados"), ("gm", "Laberinto"), ("mst", "Árbol mínimo"),
                 ("coverage", "Cobertura"), ("ranges", "Alcances"), ("weights", "Pesos w(e)")]
        bw = (area.width - 12) // 3
        for i, (key, label) in enumerate(names):
            self.add_button((x + (i % 3) * (bw + 6), y + (i // 3) * 34, bw, 30), label,
                            lambda k=key: self.toggle_layer(k), active=self.layers[key])
        y += 74
        if not game.towers_locked:
            self.add_button((x, y, area.width, 36), "Confirmar torres e ir a Defensa", self.confirm,
                            style="primary")
            y += 44
        self.draw_inspect(x, y, area.width, area.bottom)

    def toggle_layer(self, key):
        self.layers[key] = not self.layers[key]

    def draw_inspect(self, x, y, width, bottom):
        if self.inspect is None or not self.game.ge.has_vertex(self.inspect):
            draw_wrapped(self.screen, "Tip: haga clic en una posición o pase el mouse por el mapa "
                         "para ver sus datos.", (x, y), width, 16, theme.TEXT_DIM)
            return
        game = self.game
        p = game.ge.vertex(self.inspect)
        y = self.section(f"Posición {p.id} · {KIND_NAMES_ES[p.kind]}", x, y)
        info = [f"Coordenadas ({p.x}, {p.y}), altura z = {p.height}"]
        if p.id in game.tree_distance:
            info.append(f"DT(B,{p.id}) por el árbol = {game.tree_distance[p.id]:.1f} s")
        if p.is_candidate():
            watched = sorted(game.plan.watched.get(p.id, []))
            info.append(f"RV = {p.watch_radius}; vigila: {', '.join(watched) or 'ninguno'}")
        for line in info:
            if y > bottom - 18:
                break
            y += draw_wrapped(self.screen, line, (x, y), width, 16)

    def draw_defense_tab(self, area):
        game = self.game
        x, y = area.x, area.y
        y = self.section("1 · Comprar soldados (aparecen en la base)", x, y)
        bw = (area.width - 12) // 3
        for i, (kind, info) in enumerate(SOLDIER_TYPES.items()):
            bx = x + i * (bw + 6)
            enabled = game.towers_locked and not game.finished and game.budget.can_pay(info["cost"])
            self.add_button((bx, y, bw, 34), f"{info['name']} ${info['cost']}", lambda k=kind: self.buy(k),
                            enabled=enabled, color=theme.SOLDIER_COLORS[kind])
            if not self.compact:
                draw_wrapped(self.screen, SOLDIER_HELP[kind], (bx + 2, y + 38), bw - 4, 14, theme.TEXT_DIM,
                             spacing=0)
        y += 42 if self.compact else 74
        y = self.section("2 · Elegir transporte", x, y)
        media = [(FOOT, "A pie · 1"), (MOTO, "Moto · 1-2")]
        for heli in game.helicopters.values():
            media.append((heli.id, f"{heli.id} ${heli.cost} ({heli.max_uses - heli.uses})"))
        for i, (key, label) in enumerate(media):
            heli = game.helicopters.get(key)
            enabled = heli is None or heli.is_available()
            self.add_button((x + (i % 3) * (bw + 6), y + (i // 3) * 34, bw, 30), label,
                            lambda k=key: self.set_medium(k), enabled=enabled, active=self.medium == key)
        y += 34 * ((len(media) + 2) // 3) + 4
        y = self.section("3 · Clic en el origen y luego en el destino", x, y)
        route = pygame.Rect(x, y, area.width, 34)
        card(self.screen, route, radius=8)
        draw_text(self.screen, f"Origen: {self.origin or '—'}", (x + 12, y + 8), 18, theme.TEXT, bold=True)
        draw_text(self.screen, "→", (x + area.width // 2 - 10, y + 8), 18, theme.TEXT_DIM, bold=True)
        draw_text(self.screen, f"Destino: {self.destination or '—'}", (x + area.width // 2 + 20, y + 8), 18,
                  theme.TEXT, bold=True)
        y += 40
        if self.origin:
            soldiers = game.soldiers_at(self.origin)
            sw = (area.width - 18) // 4
            for i, s in enumerate(soldiers[:8]):
                self.add_button((x + (i % 4) * (sw + 6), y + (i // 4) * 30, sw, 26), f"{s.id}",
                                lambda sid=s.id: self.toggle_soldier(sid), active=s.id in self.selected,
                                color=theme.SOLDIER_COLORS[s.kind])
            y += 30 * ((min(len(soldiers), 8) + 3) // 4) + 2
        if self.preview is not None:
            y += draw_wrapped(self.screen, f"Ruta (Dijkstra): {' → '.join(self.preview.vertices)} · "
                              f"{self.preview.cost:.1f} s", (x, y), area.width, 16, theme.ROUTE_PREVIEW)
        elif self.destination and self.medium in (FOOT, MOTO):
            y += draw_wrapped(self.screen, "No hay ruta con este medio (¿puente destruido o camino sin moto?).",
                              (x, y), area.width, 16, theme.BAD)
        elif self.destination:
            heli = game.helicopters[self.medium]
            a, b = game.ge.vertex(self.origin), game.ge.vertex(self.destination)
            dist = ((a.x - b.x) ** 2 + (a.y - b.y) ** 2) ** 0.5
            y += draw_wrapped(self.screen, f"Vuelo en línea recta: {dist:.1f} u → {dist / heli.speed:.1f} s",
                              (x, y), area.width, 16, theme.ROUTE_PREVIEW)
        y += 4
        ready = bool(self.origin and self.destination and self.selected and game.towers_locked
                     and not game.finished)
        half = (area.width - 8) // 2
        self.add_button((x, y, half, 36), f"Enviar ({len(self.selected)})", self.send_order,
                        enabled=ready, style="primary")
        self.add_button((x + half + 8, y, half, 36), "Limpiar", self.reset_selection_keep_medium)
        y += 46
        if y < area.bottom - 30:
            y = self.section("Torres", x, y)
            for tower in game.towers.values():
                if y > area.bottom - 20:
                    break
                draw_text(self.screen, tower.id, (x, y), 17, theme.TEXT, bold=True)
                for i in range(3):
                    cx = x + 60 + i * 18
                    if i < len(tower.occupants):
                        kind = game.soldiers[tower.occupants[i]].kind
                        pygame.draw.circle(self.screen, theme.SOLDIER_COLORS[kind], (cx, y + 9), 7)
                    elif i < tower.used_slots():
                        pygame.draw.circle(self.screen, theme.ACCENT, (cx, y + 9), 7, 2)
                    else:
                        pygame.draw.circle(self.screen, theme.LINE, (cx, y + 9), 7, 1)
                names = ", ".join(game.soldiers[sid].name() for sid in tower.occupants) or "vacía"
                if tower.reserved:
                    names += f" · llegando {len(tower.reserved)}"
                draw_text(self.screen, names, (x + 120, y), 16, theme.TEXT_DIM)
                y += 22

    def draw_queries_tab(self, area):
        x, y = area.x, area.y
        queries = [("convoy", "Ruta del convoy"), ("weights", "Pesos w(e)"),
                   ("floyd", "Floyd–Warshall"), ("bridges", "Puentes"), ("trips", "Traslados")]
        bw = (area.width - 12) // 3
        for i, (key, label) in enumerate(queries):
            self.add_button((x + (i % 3) * (bw + 6), y + (i // 3) * 36, bw, 32), label,
                            lambda k=key: self.query(k))
        y += 80
        if not self.query_lines:
            draw_wrapped(self.screen, "Elija una consulta. Se calcula con el estado actual de los grafos, "
                         "así que puede repetirla en cualquier momento.", (x, y), area.width, 16, theme.TEXT_DIM)
            return
        box = pygame.Rect(x, y, area.width, area.bottom - y)
        card(self.screen, box)
        ty = self.section(self.query_title, x + 12, y + 10)
        for line in self.query_lines:
            if ty > box.bottom - 20:
                draw_text(self.screen, "…", (x + 12, ty), 16, theme.TEXT_DIM)
                break
            if self.query_mono:
                ty += draw_text(self.screen, line, (x + 12, ty), 16, mono=True) + 2
            else:
                ty += draw_wrapped(self.screen, line, (x + 12, ty), area.width - 24, 16)

    def draw_stats_tab(self, area):
        game = self.game
        x, y = area.x, area.y
        ind = game.indicators()
        tiles = [
            ("Disparos", ind["shots"]), ("Daño", ind["damage_dealt"]), ("Destruidas", ind["kills"]),
            ("Decisiones convoy", ind["convoy_decisions"]), ("Evitó retroceder", ind["convoy_alternatives"]),
            ("Retrocesos", ind["convoy_backtracks"]),
            ("Puentes caídos", ind["bridges_destroyed"]), ("Reconstruidos", ind["bridges_rebuilt"]),
            ("Recálculos ruta", ind["route_recalculations"]),
        ]
        tw = (area.width - 12) // 3
        for i, (label, value) in enumerate(tiles):
            tile = pygame.Rect(x + (i % 3) * (tw + 6), y + (i // 3) * 52, tw, 46)
            card(self.screen, tile, radius=8)
            draw_text(self.screen, str(value), (tile.x + 10, tile.y + 3), 24, theme.TEXT, bold=True)
            draw_text(self.screen, label, (tile.x + 10, tile.y + 27), 14, theme.TEXT_DIM)
        y += 52 * 3 + 6
        states = ", ".join(f"{STATE_NAMES_ES[k]} {v}" for k, v in ind["soldier_states"].items())
        y += draw_wrapped(self.screen, f"Soldados: {states or 'ninguno'} · gastado ${ind['budget_spent']}",
                          (x, y), area.width, 16, theme.TEXT_DIM) + 6
        y = self.section("Máquinas enemigas", x, y)
        col = (area.width - 10) // 2
        for i, unit in enumerate(game.convoy.units):
            bx = x + (i % 2) * (col + 10)
            by = y + (i // 2) * 20
            if by > area.bottom - 60:
                break
            pygame.draw.circle(self.screen, theme.ENEMY_COLORS[unit.kind], (bx + 5, by + 8), 5)
            draw_text(self.screen, f"{unit.id} {unit.name()[:8]}", (bx + 14, by), 15,
                      theme.TEXT if unit.alive else theme.TEXT_DIM)
            bar(self.screen, (bx + 118, by + 5, col - 122, 8), unit.hp / unit.max_hp,
                theme.GOOD if unit.alive else theme.LINE)
        y += 20 * ((len(game.convoy.units) + 1) // 2) + 8
        if y < area.bottom - 30:
            y = self.section("Helicópteros", x, y)
            for heli in game.helicopters.values():
                state = "en vuelo" if heli.busy else f"estacionado en {heli.location}"
                draw_text(self.screen, f"{heli.id}: {state} · usos {heli.uses}/{heli.max_uses} · "
                                       f"${heli.cost}", (x, y), 16)
                y += 20


def main():
    theme.make_window_sharp()
    App().run()