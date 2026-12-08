"""Draws both graphs, units and highlights on the map area.

World coordinates come from the scenario. The view scales them to fit the
map rectangle; the mouse wheel zooms and the right button pans.
"""

import math

import pygame

from src.algorithms.geometry import distance
from src.models.connections import MEDIUM_NAMES_ES
from src.models.positions import BASE, CANDIDATE, HELIPAD, KIND_NAMES_ES
from src.models.tower import TOWER_CAPACITY
from src.models.units import STATE_NAMES_ES
from src.ui import theme
from src.ui.widgets import tooltip


class MapView:
    def __init__(self, rect):
        self.rect = rect
        self.scale = 1.0
        self.offset_x = 0.0
        self.offset_y = 0.0
        self.dragging = False
        self.drag_start = None
        self.show_legend = False      # key L shows it

    # ------------------------------------------------------------------
    # Coordinates
    # ------------------------------------------------------------------

    def fit(self, game):
        xs, ys = [], []
        for graph in (game.ge, game.gm):
            for v in graph.vertices.values():
                xs.append(v.x)
                ys.append(v.y)
        min_x, max_x, min_y, max_y = min(xs), max(xs), min(ys), max(ys)
        margin = 50
        width = max(max_x - min_x, 1)
        height = max(max_y - min_y, 1)
        usable_w = self.rect.width - 2 * margin
        usable_h = self.rect.height - 2 * margin
        self.scale = min(usable_w / width, usable_h / height)
        self.offset_x = self.rect.x + margin - min_x * self.scale + (usable_w - width * self.scale) / 2
        self.offset_y = self.rect.y + margin - min_y * self.scale + (usable_h - height * self.scale) / 2

    def to_screen(self, x, y):
        return int(self.offset_x + x * self.scale), int(self.offset_y + y * self.scale)

    def to_world(self, sx, sy):
        return (sx - self.offset_x) / self.scale, (sy - self.offset_y) / self.scale

    def zoom(self, factor, around):
        wx, wy = self.to_world(*around)
        self.scale = max(0.5, min(self.scale * factor, 60))
        self.offset_x = around[0] - wx * self.scale
        self.offset_y = around[1] - wy * self.scale

    def start_drag(self, pos):
        self.dragging = True
        self.drag_start = pos

    def drag(self, pos):
        if self.dragging:
            self.offset_x += pos[0] - self.drag_start[0]
            self.offset_y += pos[1] - self.drag_start[1]
            self.drag_start = pos

    def stop_drag(self):
        self.dragging = False

    def vertex_at(self, game, pos, radius=16):
        """GE vertex id under the mouse, or None."""
        best, best_d = None, radius
        for v in game.ge.vertices.values():
            sx, sy = self.to_screen(v.x, v.y)
            d = math.hypot(sx - pos[0], sy - pos[1])
            if d <= best_d:
                best, best_d = v.id, d
        return best

    def corridor_at(self, game, pos, radius=8):
        """GM corridor under the mouse, or None."""
        best, best_d = None, radius
        for c in game.gm.edges.values():
            a, b = game.gm.vertex(c.u), game.gm.vertex(c.v)
            d = _point_segment_distance(pos, self.to_screen(a.x, a.y), self.to_screen(b.x, b.y))
            if d <= best_d:
                best, best_d = c, d
        return best

    # ------------------------------------------------------------------
    # Drawing entry point
    # ------------------------------------------------------------------

    def draw(self, surface, game, state):
        self.tick = state.get("tick", 0)
        pygame.draw.rect(surface, theme.MAP_BG, self.rect)
        surface.set_clip(self.rect)
        layers = state["layers"]
        hover_vertex = state.get("hover")
        if layers["gm"]:
            self._draw_maze(surface, game, layers)
        if layers["ge"]:
            self._draw_roads(surface, game, layers)
        if layers["ranges"] or hover_vertex in game.towers:
            self._draw_ranges(surface, game, None if layers["ranges"] else hover_vertex)
        if state.get("preview_path") is not None:
            self._draw_path(surface, game.ge, state["preview_path"], theme.ROUTE_PREVIEW, 6)
        self._draw_shots(surface, game, state.get("shots", []))
        if layers["ge"]:
            self._draw_positions(surface, game, state)
        self._draw_travellers(surface, game)
        self._draw_convoy(surface, game)
        if self.show_legend:
            self._draw_legend(surface)
        surface.set_clip(None)

    def draw_hover(self, surface, game, mouse):
        """Tooltip for whatever is under the mouse."""
        if not self.rect.collidepoint(mouse):
            return
        lines = self._hover_lines(game, mouse)
        tooltip(surface, lines, mouse, self.rect)

    # ------------------------------------------------------------------
    # Pieces
    # ------------------------------------------------------------------

    def _line(self, surface, color, a, b, width):
        pygame.draw.line(surface, color, self.to_screen(*a), self.to_screen(*b), width)

    def _dashed(self, surface, color, a, b, width, dash=9, phase=0.0):
        (ax, ay), (bx, by) = self.to_screen(*a), self.to_screen(*b)
        length = math.hypot(bx - ax, by - ay)
        if length < 1:
            return
        ux, uy = (bx - ax) / length, (by - ay) / length
        pos = -(phase % (2 * dash))
        while pos < length:
            s = max(0.0, pos)
            e = min(length, pos + dash)
            if e > s:
                pygame.draw.line(surface, color, (ax + ux * s, ay + uy * s), (ax + ux * e, ay + uy * e), width)
            pos += 2 * dash

    def _label(self, surface, text, center, size=15, color=theme.TEXT_DARK, bold=False):
        image = theme.font(size, bold).render(theme.clean(text), True, color)
        surface.blit(image, image.get_rect(center=center))

    def _draw_maze(self, surface, game, layers):
        covered = game.plan.covered if layers["coverage"] else set()
        for c in game.gm.edges.values():
            a, b = game.gm.vertex(c.u), game.gm.vertex(c.v)
            color = theme.CORRIDOR_COVERED if c.id in covered else theme.CORRIDOR
            self._line(surface, color, (a.x, a.y), (b.x, b.y), 10)
        path = game.convoy.planned_path
        if path is not None and not game.finished:
            for a_id, b_id in zip(path.vertices, path.vertices[1:]):
                a, b = game.gm.vertex(a_id), game.gm.vertex(b_id)
                self._dashed(surface, theme.CONVOY_ROUTE, (a.x, a.y), (b.x, b.y), 2, 7)
        if layers["weights"] and game.last_weights:
            for c in game.gm.edges.values():
                a, b = game.gm.vertex(c.u), game.gm.vertex(c.v)
                center = self.to_screen((a.x + b.x) / 2, (a.y + b.y) / 2)
                self._label(surface, f"{game.last_weights[c.id]:.0f}", (center[0], center[1] - 12), 14)
        for vid, color, text in ((game.scenario.entrance_id, theme.ENTRANCE, "ENTRADA"),
                                 (game.scenario.exit_id, theme.EXIT, "SALIDA")):
            v = game.gm.vertex(vid)
            sx, sy = self.to_screen(v.x, v.y)
            pygame.draw.circle(surface, color, (sx, sy), 11)
            flag = theme.font(14, True).render("IN" if color == theme.ENTRANCE else "OUT", True,
                                               (255, 255, 255))
            surface.blit(flag, flag.get_rect(center=(sx, sy)))
            self._label(surface, text, (sx, sy + 22), 14)

    def _draw_roads(self, surface, game, layers):
        tree_ids = {e.id for e in game.tree_edges}
        for road in game.ge.edges.values():
            a, b = game.ge.vertex(road.u), game.ge.vertex(road.v)
            pa, pb = (a.x, a.y), (b.x, b.y)
            in_tree = layers["mst"] and road.id in tree_ids
            if road.is_bridge:
                if in_tree:      # white border so the bridge color stays visible
                    self._line(surface, theme.MST, pa, pb, 8)
                if road.destroyed:
                    self._dashed(surface, theme.BRIDGE_DOWN, pa, pb, 4, 7)
                else:
                    low = road.resistance <= max(1, road.max_resistance // 3)
                    self._line(surface, theme.BRIDGE_LOW if low else theme.BRIDGE_OK, pa, pb, 4)
                self._draw_bridge_badge(surface, game, road, a, b)
            else:
                color = theme.ROAD_MOTO_ONLY if road.foot_time is None else theme.ROAD
                if road.moto_time is None:
                    self._dashed(surface, color, pa, pb, 2, 5)
                else:
                    self._line(surface, color, pa, pb, 2)
            if in_tree and not road.is_bridge:
                self._line(surface, theme.MST, pa, pb, 3)

    def _draw_bridge_badge(self, surface, game, road, a, b):
        sx, sy = self.to_screen((a.x + b.x) / 2, (a.y + b.y) / 2)
        if road.destroyed:
            text = (f"{max(0.0, road.rebuild_ends_at - game.clock.time):.0f}s"
                    if road.rebuild_ends_at else "rota")
            color = theme.BRIDGE_DOWN
        else:
            text = f"{road.resistance}/{road.max_resistance}"
            color = (20, 40, 110)
        surface.blit(theme.font(15, True).render(text, True, color), (sx + 5, sy - 6))

    def _draw_ranges(self, surface, game, only_tower):
        beta = game.params["beta"]
        for tower in game.towers.values():
            if only_tower is not None and tower.id != only_tower:
                continue
            center = self.to_screen(tower.x, tower.y)
            for sid in tower.occupants:
                s = game.soldiers[sid]
                reach = int(s.base_range * (1 + beta * tower.height) * self.scale)
                pygame.draw.circle(surface, theme.SOLDIER_COLORS[s.kind], center, reach, 1)

    def _draw_path(self, surface, graph, path, color, width):
        for a_id, b_id in zip(path.vertices, path.vertices[1:]):
            a, b = graph.vertex(a_id), graph.vertex(b_id)
            self._line(surface, color, (a.x, a.y), (b.x, b.y), width)

    def _draw_shots(self, surface, game, shots):
        if not game.convoy.alive_units():
            return
        target = self.to_screen(*game.convoy.position(game.gm))
        for tower_id, kind, age in shots:
            tower = game.towers.get(tower_id)
            if tower is None:
                continue
            start = self.to_screen(tower.x, tower.y)
            width = 4 if kind == "artillery" else 2
            color = theme.SOLDIER_COLORS[kind] if age > 0.15 else theme.SHOT
            pygame.draw.line(surface, color, start, target, width)
            if kind == "artillery":
                pygame.draw.circle(surface, theme.SHOT, target, int(18 + 30 * age), 2)

    def _draw_positions(self, surface, game, state):
        selected = {state.get("origin"), state.get("destination")}
        hover = state.get("hover")
        chosen = set(game.plan.tower_ids())
        pulse = 2 + int(2 * math.sin(self.tick * 0.15))
        for p in game.ge.vertices.values():
            sx, sy = self.to_screen(p.x, p.y)
            if p.id in selected:
                pygame.draw.circle(surface, theme.SELECTED, (sx, sy), 20 + pulse, 3)
            elif p.id == hover or p.id == state.get("inspect"):
                pygame.draw.circle(surface, theme.SELECTED, (sx, sy), 19, 2)
            if p.kind == BASE:
                self._draw_base(surface, game, p, sx, sy)
            elif p.id in game.towers or (p.id in chosen and not game.towers_locked):
                self._draw_tower(surface, game, p, sx, sy)
            elif p.kind == CANDIDATE:
                pygame.draw.circle(surface, (255, 255, 255), (sx, sy), 10)
                pygame.draw.circle(surface, theme.CANDIDATE, (sx, sy), 10, 2)
                if p.id in game.excluded_candidates:
                    pygame.draw.line(surface, theme.BRIDGE_DOWN, (sx - 7, sy - 7), (sx + 7, sy + 7), 3)
            elif p.kind == HELIPAD:
                pygame.draw.circle(surface, (255, 255, 255), (sx, sy), 12)
                pygame.draw.circle(surface, theme.HELIPAD, (sx, sy), 12, 2)
                h = theme.font(17, True).render("H", True, theme.HELIPAD)
                surface.blit(h, h.get_rect(center=(sx, sy)))
            else:
                pygame.draw.circle(surface, theme.TRANSIT, (sx, sy), 4)
            waiting = [s for s in game.soldiers_at(p.id, only_available=False)
                       if p.kind != BASE and p.id not in game.towers]
            if waiting:
                self._badge(surface, str(len(waiting)), (sx + 13, sy - 15), theme.ACCENT)
            self._label(surface, p.id, (sx, sy + 22), 14)
            if p.id == (state.get("inspect") or hover) and p.kind == CANDIDATE:
                pygame.draw.circle(surface, theme.CORRIDOR_COVERED, (sx, sy),
                                   int(p.watch_radius * self.scale), 2)

    def _draw_base(self, surface, game, p, sx, sy):
        rect = pygame.Rect(sx - 14, sy - 14, 28, 28)
        pygame.draw.rect(surface, (255, 255, 255), rect.inflate(4, 4), border_radius=6)
        pygame.draw.rect(surface, theme.BASE, rect, border_radius=5)
        b = theme.font(18, True).render("B", True, (255, 255, 255))
        surface.blit(b, b.get_rect(center=rect.center))
        count = len(game.soldiers_at(p.id))
        if count:
            self._badge(surface, f"{count} listos", (sx, sy - 26), theme.ACCENT)

    def _draw_tower(self, surface, game, p, sx, sy):
        # Yellow triangle with a dark border.
        pygame.draw.polygon(surface, theme.TOWER_EDGE, [(sx, sy - 19), (sx - 16, sy + 11), (sx + 16, sy + 11)])
        pygame.draw.polygon(surface, theme.TOWER, [(sx, sy - 15), (sx - 12, sy + 8), (sx + 12, sy + 8)])
        tower = game.towers.get(p.id)
        if tower is None:
            mark = theme.font(15, True).render("?", True, theme.TOWER_EDGE)
            surface.blit(mark, mark.get_rect(center=(sx, sy + 1)))
            return
        # Three slots: filled = occupant, blue ring = reserved, thin ring = free.
        for i in range(TOWER_CAPACITY):
            cx = sx - 14 + i * 14
            cy = sy - 26
            if i < len(tower.occupants):
                color = theme.SOLDIER_COLORS[game.soldiers[tower.occupants[i]].kind]
                pygame.draw.circle(surface, color, (cx, cy), 6)
            elif i < tower.used_slots():
                pygame.draw.circle(surface, theme.ACCENT, (cx, cy), 6, 2)
            else:
                pygame.draw.circle(surface, theme.TOWER_EDGE, (cx, cy), 5, 1)

    def _badge(self, surface, text, center, color):
        label = theme.font(14, True).render(theme.clean(text), True, (255, 255, 255))
        rect = label.get_rect(center=center).inflate(8, 2)
        pygame.draw.rect(surface, color, rect)
        surface.blit(label, label.get_rect(center=rect.center))

    def _draw_travellers(self, surface, game):
        for trip in game.trips.values():
            sx, sy = self.to_screen(*trip.position(game.ge))
            for i, sid in enumerate(trip.soldier_ids):
                color = theme.SOLDIER_COLORS[game.soldiers[sid].kind]
                pygame.draw.circle(surface, color, (sx + i * 9, sy), 6)
            if trip.stopped:
                pygame.draw.line(surface, theme.BRIDGE_DOWN, (sx - 7, sy - 7), (sx + 7, sy + 7), 3)
                pygame.draw.line(surface, theme.BRIDGE_DOWN, (sx - 7, sy + 7), (sx + 7, sy - 7), 3)
        for heli in game.helicopters.values():
            flight = next((f for f in game.flights.values() if f.helicopter is heli), None)
            if flight is not None:
                x, y = flight.position()
            else:
                v = game.ge.vertex(heli.location)
                x, y = v.x, v.y
            sx, sy = self.to_screen(x, y)
            if flight is None:
                sx, sy = sx + 16, sy + 12     # parked: beside the position, not on top of it
            pygame.draw.rect(surface, theme.HELIPAD, (sx - 7, sy - 4, 14, 8))
            if flight is not None and flight.aboard:
                self._badge(surface, str(len(flight.aboard)), (sx + 14, sy - 10), theme.HELIPAD)

    def _draw_convoy(self, surface, game):
        alive = game.convoy.alive_units()
        if not alive:
            return
        sx, sy = self.to_screen(*game.convoy.position(game.gm))
        pygame.draw.circle(surface, theme.CONVOY, (sx, sy), 13)
        label = theme.font(17, True).render(str(len(alive)), True, (255, 255, 255))
        surface.blit(label, label.get_rect(center=(sx, sy)))
        # Life bar of the whole convoy.
        total = sum(u.max_hp for u in game.convoy.units)
        hp = sum(u.hp for u in alive)
        pygame.draw.rect(surface, (90, 20, 20), (sx - 20, sy - 24, 40, 5))
        pygame.draw.rect(surface, (60, 200, 80), (sx - 20, sy - 24, int(40 * hp / total), 5))

    def _draw_legend(self, surface):
        items = [
            ("line", theme.CORRIDOR, "Corredor del laberinto"),
            ("line", theme.CORRIDOR_COVERED, "Corredor vigilado"),
            ("line", theme.ROAD, "Camino de soldados"),
            ("line", theme.MST, "Árbol de las torres (Kruskal)"),
            ("line", theme.BRIDGE_OK, "Puente"),
            ("line", theme.BRIDGE_DOWN, "Puente destruido"),
            ("dash", theme.CONVOY_ROUTE, "Ruta del convoy"),
            ("line", theme.ROUTE_PREVIEW, "Ruta de soldados"),
            ("tri", theme.TOWER, "Torre"),
            ("dot", theme.SOLDIER_COLORS["infantry"], "Infantería"),
            ("dot", theme.SOLDIER_COLORS["sniper"], "Francotirador"),
            ("dot", theme.SOLDIER_COLORS["artillery"], "Artillero"),
        ]
        width, row = 210, 17
        rect = pygame.Rect(self.rect.right - width - 10, self.rect.bottom - len(items) * row - 34,
                           width, len(items) * row + 24)
        pygame.draw.rect(surface, theme.MAP_BG, rect)
        pygame.draw.rect(surface, theme.LINE, rect, 1)
        surface.blit(theme.font(15, True).render("Leyenda (tecla L)", True, theme.TEXT_DARK),
                     (rect.x + 8, rect.y + 4))
        y = rect.y + 22
        for kind, color, text in items:
            if kind == "dot":
                pygame.draw.circle(surface, color, (rect.x + 18, y + 7), 5)
            elif kind == "tri":
                pygame.draw.polygon(surface, color, [(rect.x + 18, y + 1), (rect.x + 11, y + 13),
                                                     (rect.x + 25, y + 13)])
                pygame.draw.polygon(surface, theme.TOWER_EDGE, [(rect.x + 18, y + 1), (rect.x + 11, y + 13),
                                                                (rect.x + 25, y + 13)], 1)
            elif kind == "dash":
                for i in range(3):
                    pygame.draw.line(surface, color, (rect.x + 8 + i * 8, y + 7), (rect.x + 12 + i * 8, y + 7), 3)
            else:
                pygame.draw.line(surface, color, (rect.x + 8, y + 7), (rect.x + 28, y + 7), 4)
            surface.blit(theme.font(14).render(theme.clean(text), True, theme.TEXT_DARK), (rect.x + 36, y))
            y += row

    def _hover_lines(self, game, mouse):
        vid = self.vertex_at(game, mouse)
        if vid is not None:
            return self._position_lines(game, vid)
        sx, sy = self.to_screen(*game.convoy.position(game.gm))
        if game.convoy.alive_units() and math.hypot(sx - mouse[0], sy - mouse[1]) < 20:
            return self._convoy_lines(game)
        corridor = self.corridor_at(game, mouse)
        if corridor is not None:
            return self._corridor_lines(game, corridor)
        return []

    def _position_lines(self, game, vid):
        p = game.ge.vertex(vid)
        lines = [f"{p.id} · {KIND_NAMES_ES[p.kind]}"]
        if p.id in game.towers:
            t = game.towers[p.id]
            lines[0] = f"{p.id} · Torre ({len(t.occupants)}/3)"
            for sid in t.occupants:
                s = game.soldiers[sid]
                reach = s.base_range * (1 + game.params["beta"] * t.height)
                lines.append(f"  {sid} {s.name()} · alcance {reach:.1f}")
            if t.reserved:
                lines.append(f"  En camino: {', '.join(t.reserved)}")
        if p.is_candidate():
            watched = sorted(game.plan.watched.get(p.id, []))
            lines.append(f"Radio de vigilancia RV = {p.watch_radius}, altura z = {p.height}")
            lines.append(f"Vigila: {', '.join(watched) or 'ningún corredor'}")
        if p.id in game.tree_distance:
            lines.append(f"Distancia a la base por el árbol: {game.tree_distance[p.id]:.1f} s")
        elif p.kind == CANDIDATE:
            lines.append("Fuera de la componente de la base: no elegible")
        here = game.soldiers_at(p.id, only_available=False)
        if here and p.id not in game.towers:
            lines.append("Aquí: " + ", ".join(f"{s.id} ({STATE_NAMES_ES[s.state]})" for s in here[:5]))
        roads = [r for r in game.ge.incident_edges(p.id)]
        for r in roads[:4]:
            other = r.v if r.u == p.id else r.u
            times = []
            for medium, value in (("foot", r.foot_time), ("moto", r.moto_time)):
                if value is not None:
                    times.append(f"{MEDIUM_NAMES_ES[medium]} {value:g}s")
            extra = " · puente destruido" if r.destroyed else (" · puente" if r.is_bridge else "")
            lines.append(f"  → {other}: {', '.join(times)}{extra}")
        return lines

    def _corridor_lines(self, game, corridor):
        weights = game.current_weights()
        lines = [f"Corredor {corridor.id} ({corridor.u}–{corridor.v})",
                 f"Longitud {corridor.length:g} · velocidad {corridor.speed:g} · t(e) = {corridor.travel_time():.1f} s",
                 f"Peso con peligro w(e) = {weights[corridor.id]:.1f}"]
        guards = [tid for tid, watched in game.plan.watched.items()
                  if corridor.id in watched and tid in game.plan.tower_ids()]
        lines.append(f"Vigilado por: {', '.join(guards) or 'ninguna torre'}")
        return lines

    def _convoy_lines(self, game):
        alive = game.convoy.alive_units()
        lines = [f"Convoy enemigo · {len(alive)} máquinas vivas"]
        for unit in alive[:8]:
            lines.append(f"  {unit.id} {unit.name()}: {unit.hp}/{unit.max_hp} HP")
        if len(alive) > 8:
            lines.append(f"  ... y {len(alive) - 8} más")
        if game.convoy.planned_path is not None:
            lines.append("Ruta: " + " → ".join(game.convoy.planned_path.vertices))
        return lines


def _point_segment_distance(p, a, b):
    (px, py), (ax, ay), (bx, by) = p, a, b
    dx, dy = bx - ax, by - ay
    if dx == 0 and dy == 0:
        return distance(px, py, ax, ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return distance(px, py, ax + t * dx, ay + t * dy)
