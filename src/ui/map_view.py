"""Draws both graphs, units and highlights on the map area.

World coordinates come from the scenario. The view scales them to fit the
map rectangle; the mouse wheel zooms and the right button pans.
"""

import math

import pygame

from src.models.positions import BASE, CANDIDATE, HELIPAD
from src.ui import theme


class MapView:
    """Converts world coordinates to screen pixels and draws everything on the map."""

    def __init__(self, rect):
        self.rect = rect         # Screen area where the map is drawn.
        self.scale = 1.0         # Pixels per world unit (changes with zoom).
        self.offset_x = 0.0      # Screen x of the world point x = 0.
        self.offset_y = 0.0      # Screen y of the world point y = 0.
        self.dragging = False    # True while the right button is held down.
        self.drag_start = None   # Last mouse position seen during a drag.

    # ----- coordinates -----

    def fit(self, game):
        """Choose scale and offset so that both graphs fit and are centered."""
        # Bounding box of every vertex of GE and GM.
        xs, ys = [], []
        for graph in (game.ge, game.gm):
            for v in graph.vertices.values():
                xs.append(v.x)
                ys.append(v.y)
        min_x, max_x, min_y, max_y = min(xs), max(xs), min(ys), max(ys)
        margin = 40
        bottom = 30   # room for the legend
        width = max(max_x - min_x, 1)    # max(..., 1) avoids dividing by zero.
        height = max(max_y - min_y, 1)
        # The smaller scale wins, so the drawing fits in both directions.
        self.scale = min((self.rect.width - 2 * margin) / width,
                         (self.rect.height - 2 * margin - bottom) / height)
        # Move the top-left of the bounding box to the margin, plus half of the
        # free space left over so the drawing is centered.
        self.offset_x = self.rect.x + margin - min_x * self.scale \
            + ((self.rect.width - 2 * margin) - width * self.scale) / 2
        self.offset_y = self.rect.y + margin - min_y * self.scale \
            + ((self.rect.height - 2 * margin - bottom) - height * self.scale) / 2

    def to_screen(self, x, y):
        """World coordinates -> screen pixels (integers, as Pygame needs)."""
        return int(self.offset_x + x * self.scale), int(self.offset_y + y * self.scale)

    def to_world(self, sx, sy):
        """Screen pixels -> world coordinates (inverse of to_screen)."""
        return (sx - self.offset_x) / self.scale, (sy - self.offset_y) / self.scale

    def zoom(self, factor, around):
        """Multiply the scale by factor, keeping the point `around` fixed on screen."""
        wx, wy = self.to_world(*around)   # World point under the mouse before zooming.
        self.scale = max(0.5, min(self.scale * factor, 60))   # Zoom limits.
        # Recompute the offset so that same world point stays under the mouse.
        self.offset_x = around[0] - wx * self.scale
        self.offset_y = around[1] - wy * self.scale

    def start_drag(self, pos):
        """Right button pressed: begin panning."""
        self.dragging = True
        self.drag_start = pos

    def drag(self, pos):
        """Mouse moved: shift the map by how far it moved since the last event."""
        if self.dragging:
            self.offset_x += pos[0] - self.drag_start[0]
            self.offset_y += pos[1] - self.drag_start[1]
            self.drag_start = pos

    def stop_drag(self):
        """Right button released: stop panning."""
        self.dragging = False

    def vertex_at(self, game, pos, radius=14):
        """GE vertex id under the mouse, or None."""
        best, best_d = None, radius   # Only vertices closer than `radius` pixels count.
        for v in game.ge.vertices.values():
            sx, sy = self.to_screen(v.x, v.y)
            d = math.hypot(sx - pos[0], sy - pos[1])
            if d <= best_d:
                best, best_d = v.id, d   # Keep the closest one.
        return best

    # ----- drawing -----

    def draw(self, surface, game, state):
        """Draw the whole map. `state` is the UI state (layers, selection, preview)."""
        pygame.draw.rect(surface, theme.MAP_BG, self.rect)
        surface.set_clip(self.rect)   # Nothing may be drawn outside the map area.
        layers = state["layers"]      # Dict of booleans: which layers the user turned on.
        # Order matters: later things are drawn on top of earlier ones.
        if layers["gm"]:
            self._draw_maze(surface, game, layers)
        if layers["ge"]:
            self._draw_roads(surface, game, layers)
        if layers["ranges"]:
            self._draw_ranges(surface, game)
        if state.get("preview_path") is not None:
            self._draw_path(surface, game.ge, state["preview_path"], theme.ROUTE_PREVIEW, 5)
        if layers["ge"]:
            self._draw_positions(surface, game, state)
        self._draw_travellers(surface, game)
        self._draw_convoy(surface, game)
        surface.set_clip(None)   # The legend is drawn over the whole rectangle.
        self._draw_legend(surface)

    def _line(self, surface, color, a, b, width):
        """Solid line between two world points a and b."""
        pygame.draw.line(surface, color, self.to_screen(*a), self.to_screen(*b), width)

    def _dashed(self, surface, color, a, b, width, dash=8):
        """Dashed line between two world points: draw one segment, skip the next."""
        (ax, ay), (bx, by) = self.to_screen(*a), self.to_screen(*b)
        length = math.hypot(bx - ax, by - ay)
        if length == 0:
            return   # Both points are the same pixel: nothing to draw.
        steps = int(length // dash)   # Number of pieces of about `dash` pixels.
        for i in range(0, steps, 2):  # Step of 2: draw piece i, leave piece i + 1 empty.
            s = i / steps                     # Start of the piece, from 0.0 to 1.0.
            e = min(1.0, (i + 1) / steps)     # End of the piece.
            pygame.draw.line(surface, color, (ax + (bx - ax) * s, ay + (by - ay) * s),
                             (ax + (bx - ax) * e, ay + (by - ay) * e), width)

    def _draw_maze(self, surface, game, layers):
        """Draw GM: corridors, convoy route, weights and the vertices."""
        # Corridors that some chosen tower watches are drawn with another color.
        covered = game.plan.covered if layers["coverage"] else set()
        for c in game.gm.edges.values():
            a, b = game.gm.vertex(c.u), game.gm.vertex(c.v)
            color = theme.CORRIDOR_COVERED if c.id in covered else theme.CORRIDOR
            self._line(surface, color, (a.x, a.y), (b.x, b.y), 7)
        # Route the convoy plans to follow (dashed red line).
        path = game.convoy.planned_path
        if path is not None and not game.finished:
            self._draw_path(surface, game.gm, path, theme.CONVOY_ROUTE, 2, dashed=True)
        # Optional layer: the weight w(e) of each corridor at its midpoint.
        if layers["weights"] and game.last_weights:
            for c in game.gm.edges.values():
                a, b = game.gm.vertex(c.u), game.gm.vertex(c.v)
                sx, sy = self.to_screen((a.x + b.x) / 2, (a.y + b.y) / 2)
                label = theme.font(16).render(f"{game.last_weights[c.id]:.0f}", True, theme.TEXT_DARK)
                surface.blit(label, (sx + 3, sy - 14))
        # Maze vertices: small squares; entrance (green) and exit (red) are bigger.
        for v in game.gm.vertices.values():
            sx, sy = self.to_screen(v.x, v.y)
            special = v.id in (game.scenario.entrance_id, game.scenario.exit_id)
            color = (40, 150, 60) if v.id == game.scenario.entrance_id else (
                (200, 40, 40) if v.id == game.scenario.exit_id else theme.MAZE_VERTEX)
            size = 9 if special else 5   # Half the side of the square.
            pygame.draw.rect(surface, color, (sx - size, sy - size, 2 * size, 2 * size))
            if special:
                text = "Entrada" if v.id == game.scenario.entrance_id else "Salida"
                label = theme.font(18, True).render(text, True, color)
                surface.blit(label, (sx - label.get_width() // 2, sy + 11))   # Centered below.

    def _draw_roads(self, surface, game, layers):
        """Draw the edges of GE: paths, bridges (with their state) and the MST."""
        tree_ids = {e.id for e in game.tree_edges}   # Ids of the MST edges.
        for road in game.ge.edges.values():
            a, b = game.ge.vertex(road.u), game.ge.vertex(road.v)
            pa, pb = (a.x, a.y), (b.x, b.y)
            if road.is_bridge:
                if road.destroyed:
                    self._dashed(surface, theme.BRIDGE_DOWN, pa, pb, 4)
                else:
                    # "Low" = a third of the resistance or less (at least 1).
                    low = road.resistance <= max(1, road.max_resistance // 3)
                    self._line(surface, theme.BRIDGE_LOW if low else theme.BRIDGE_OK, pa, pb, 5)
                # Text at the midpoint: seconds left to rebuild, "espera" if nobody
                # started the rebuild yet, or current/max resistance if it stands.
                sx, sy = self.to_screen((a.x + b.x) / 2, (a.y + b.y) / 2)
                text = (f"{road.rebuild_ends_at - game.clock.time:.0f}s" if road.destroyed
                        and road.rebuild_ends_at else
                        "espera" if road.destroyed else f"{road.resistance}/{road.max_resistance}")
                label = theme.font(17, True).render(text, True, theme.TEXT_DARK)
                surface.blit(label, (sx + 4, sy + 2))
            else:
                # Plain path: purple if only motos can use it, dashed if walking only.
                color = theme.ROAD_MOTO_ONLY if road.foot_time is None else theme.ROAD
                if road.moto_time is None:
                    self._dashed(surface, color, pa, pb, 2, dash=5)
                else:
                    self._line(surface, color, pa, pb, 2)
            # The MST is drawn on top of the edge, in green.
            if layers["mst"] and road.id in tree_ids:
                self._line(surface, theme.MST, pa, pb, 2)

    def _draw_ranges(self, surface, game):
        """Draw one circle per soldier in a tower, with its real attack range."""
        beta = game.params["beta"]
        for tower in game.towers.values():
            sx, sy = self.to_screen(tower.x, tower.y)
            for sid in tower.occupants:
                s = game.soldiers[sid]
                # Range grows with the tower height: base_range * (1 + beta * height).
                reach = s.base_range * (1 + beta * tower.height) * self.scale
                pygame.draw.circle(surface, theme.SOLDIER_COLORS[s.kind], (sx, sy), int(reach), 1)

    def _draw_path(self, surface, graph, path, color, width, dashed=False):
        """Draw a path (list of vertex ids) as one segment per consecutive pair."""
        for a_id, b_id in zip(path.vertices, path.vertices[1:]):
            a, b = graph.vertex(a_id), graph.vertex(b_id)
            if dashed:
                self._dashed(surface, color, (a.x, a.y), (b.x, b.y), width + 1, dash=6)
            else:
                self._line(surface, color, (a.x, a.y), (b.x, b.y), width)

    def _draw_positions(self, surface, game, state):
        """Draw every GE position according to its kind, with badges and labels."""
        selected = {state.get("origin"), state.get("destination")}   # Chosen for a trip.
        inspect = state.get("inspect")                               # Position being inspected.
        chosen = set(game.plan.tower_ids())   # Towers the greedy selection picked.
        for p in game.ge.vertices.values():
            sx, sy = self.to_screen(p.x, p.y)
            if p.id in selected or p.id == inspect:
                pygame.draw.circle(surface, theme.SELECTED, (sx, sy), 16, 3)   # Yellow ring.
            if p.kind == BASE:
                pygame.draw.rect(surface, theme.BASE, (sx - 11, sy - 11, 22, 22), border_radius=3)
                count = len(game.soldiers_at(p.id))
                if count:
                    self._badge(surface, str(count), (sx + 12, sy - 18))   # Soldiers waiting.
            elif p.id in game.towers or (p.id in chosen and not game.towers_locked):
                # Built tower, or a proposed one while the plan is not confirmed yet.
                self._draw_tower(surface, game, p, sx, sy)
            elif p.kind == CANDIDATE:
                excluded = p.id in game.excluded_candidates
                pygame.draw.circle(surface, theme.CANDIDATE, (sx, sy), 9, 2)
                if excluded:
                    # Red slash: the user removed this candidate from the selection.
                    pygame.draw.line(surface, theme.BRIDGE_DOWN, (sx - 7, sy - 7), (sx + 7, sy + 7), 2)
            elif p.kind == HELIPAD:
                pygame.draw.circle(surface, theme.HELIPAD, (sx, sy), 10, 2)
                label = theme.font(18, True).render("H", True, theme.HELIPAD)
                surface.blit(label, label.get_rect(center=(sx, sy)))
            else:
                pygame.draw.circle(surface, theme.TRANSIT, (sx, sy), 4)
            # Soldiers standing here that are not in a base or tower (e.g. a helipad).
            idle = [s for s in game.soldiers_at(p.id, only_available=False)
                    if p.kind != BASE and p.id not in game.towers]
            if idle:
                self._badge(surface, str(len(idle)), (sx + 10, sy - 16))
            label = theme.font(16).render(p.id, True, theme.TEXT_DARK)
            surface.blit(label, (sx - label.get_width() // 2, sy + 11))   # Id under the icon.
            # When inspecting a candidate, show the area its tower would watch.
            if inspect == p.id and p.kind == CANDIDATE:
                pygame.draw.circle(surface, theme.CORRIDOR_COVERED, (sx, sy),
                                   int(p.watch_radius * self.scale), 1)

    def _draw_tower(self, surface, game, p, sx, sy):
        """Draw a tower: triangle, one dot per soldier, counter and last shot."""
        tower = game.towers.get(p.id)   # None if it is only proposed, not built yet.
        pygame.draw.polygon(surface, theme.TOWER, [(sx, sy - 13), (sx - 11, sy + 9), (sx + 11, sy + 9)])
        if tower is None:
            return
        # One colored dot above the tower for each soldier inside.
        for i, sid in enumerate(tower.occupants):
            color = theme.SOLDIER_COLORS[game.soldiers[sid].kind]
            pygame.draw.circle(surface, color, (sx - 10 + i * 10, sy - 20), 4)
        # "2/3" = occupants / maximum; "+1r" = one soldier still on his way (reserved).
        text = f"{len(tower.occupants)}/3" + (f" +{len(tower.reserved)}r" if tower.reserved else "")
        label = theme.font(16, True).render(text, True, theme.TOWER)
        surface.blit(label, (sx + 12, sy - 4))
        # If this tower shot in the last step, draw a line to the convoy.
        shot = any(t == p.id for _sid, t in game.last_shots)
        if shot and game.convoy.alive_units():
            cx, cy = game.convoy.position(game.gm)
            pygame.draw.line(surface, theme.SHOT, (sx, sy), self.to_screen(cx, cy), 2)

    def _badge(self, surface, text, pos):
        """Small gray rounded box with white text (used for counters)."""
        label = theme.font(16, True).render(text, True, (255, 255, 255))
        rect = label.get_rect(center=pos).inflate(8, 4)   # A little bigger than the text.
        pygame.draw.rect(surface, (60, 60, 60), rect, border_radius=6)
        surface.blit(label, label.get_rect(center=pos))

    def _draw_travellers(self, surface, game):
        """Draw soldiers walking or riding on GE, and the helicopters."""
        for trip in game.trips.values():
            x, y = trip.position(game.ge)   # Where the trip is right now, in world units.
            sx, sy = self.to_screen(x, y)
            for i, sid in enumerate(trip.soldier_ids):
                color = theme.SOLDIER_COLORS[game.soldiers[sid].kind]
                # i * 7 shifts each soldier so two on a moto do not overlap.
                pygame.draw.circle(surface, color, (sx + i * 7, sy), 5)
                pygame.draw.circle(surface, (255, 255, 255), (sx + i * 7, sy), 5, 1)   # White edge.
            if trip.stopped:
                # Red X: no route available, the trip waits for a bridge to be rebuilt.
                pygame.draw.line(surface, theme.BRIDGE_DOWN, (sx - 6, sy - 6), (sx + 6, sy + 6), 3)
                pygame.draw.line(surface, theme.BRIDGE_DOWN, (sx - 6, sy + 6), (sx + 6, sy - 6), 3)
        for heli in game.helicopters.values():
            # Is this helicopter flying right now? (None if it is parked.)
            flight = next((f for f in game.flights.values() if f.helicopter is heli), None)
            if flight is not None:
                x, y = flight.position()
            else:
                v = game.ge.vertex(heli.location)   # Parked at its current position.
                x, y = v.x, v.y
            sx, sy = self.to_screen(x, y)
            points = [(sx, sy - 9), (sx - 8, sy + 6), (sx + 8, sy + 6)]
            pygame.draw.polygon(surface, theme.HELIPAD, points)
            if flight is not None and flight.aboard:
                self._badge(surface, str(len(flight.aboard)), (sx + 12, sy - 10))   # Passengers.

    def _draw_convoy(self, surface, game):
        """Draw the convoy as one red circle with the number of machines and a life bar."""
        alive = game.convoy.alive_units()
        if not alive:
            return   # Everybody is destroyed: nothing to draw.
        x, y = game.convoy.position(game.gm)
        sx, sy = self.to_screen(x, y)
        pygame.draw.circle(surface, theme.CONVOY, (sx, sy), 12)
        label = theme.font(18, True).render(str(len(alive)), True, (255, 255, 255))
        surface.blit(label, label.get_rect(center=(sx, sy)))
        # Life bar: dark red background, green part = current hp / total max hp.
        total = sum(u.max_hp for u in game.convoy.units)
        hp = sum(u.hp for u in alive)
        pygame.draw.rect(surface, (80, 0, 0), (sx - 20, sy - 22, 40, 5))
        pygame.draw.rect(surface, (40, 200, 40), (sx - 20, sy - 22, int(40 * hp / total), 5))

    def _draw_legend(self, surface):
        """Draw the color legend along the bottom edge of the map."""
        items = [
            ("Corredor GM", theme.CORRIDOR), ("Corredor vigilado", theme.CORRIDOR_COVERED),
            ("Camino GE", theme.ROAD), ("Árbol mínimo", theme.MST),
            ("Puente", theme.BRIDGE_OK), ("Puente destruido", theme.BRIDGE_DOWN),
            ("Ruta convoy", theme.CONVOY_ROUTE), ("Vista previa", theme.ROUTE_PREVIEW),
        ]
        x = self.rect.x + 8
        y = self.rect.bottom - 22
        for text, color in items:
            pygame.draw.line(surface, color, (x, y + 7), (x + 18, y + 7), 4)   # Color sample.
            label = theme.font(16).render(text, True, theme.TEXT_DARK)
            surface.blit(label, (x + 22, y))
            x += 22 + label.get_width() + 14   # Move right for the next item.
