"""Undirected graph stored as an adjacency list.

The graph does not know what its vertices or edges mean. It only needs:
- vertex objects with an ``id`` attribute
- edge objects with ``id``, ``u`` and ``v`` attributes

Both GE (elevated network) and GM (maze) use this same class.
"""


class Graph:
    def __init__(self, name):
        # The name is only used in error messages.
        self.name = name
        self.vertices = {}    # vertex id -> vertex object
        self.edges = {}       # edge id -> edge object
        self.adjacency = {}   # vertex id -> list of edge objects touching it

    # ----- building -----

    def add_vertex(self, vertex):
        """Add a vertex. Raise ValueError if its id is already used."""
        if vertex.id in self.vertices:
            raise ValueError(f"Vértice repetido en {self.name}: {vertex.id}")
        self.vertices[vertex.id] = vertex
        # A new vertex starts with no incident edges.
        self.adjacency[vertex.id] = []

    def add_edge(self, edge):
        """Add an edge between two existing vertices. Repeated ids and loops are rejected."""
        if edge.id in self.edges:
            raise ValueError(f"Arista repetida en {self.name}: {edge.id}")
        if edge.u not in self.vertices or edge.v not in self.vertices:
            raise ValueError(f"La arista {edge.id} usa un vértice que no existe en {self.name}")
        if edge.u == edge.v:
            raise ValueError(f"La arista {edge.id} es un lazo (u = v)")
        self.edges[edge.id] = edge
        # Undirected: the same edge object is listed at both ends.
        self.adjacency[edge.u].append(edge)
        self.adjacency[edge.v].append(edge)

    # ----- queries -----

    def has_vertex(self, vertex_id):
        return vertex_id in self.vertices

    def vertex(self, vertex_id):
        """Return the vertex with this id. Raise KeyError if it does not exist."""
        return self.vertices[vertex_id]

    def edge(self, edge_id):
        """Return the edge with this id. Raise KeyError if it does not exist."""
        return self.edges[edge_id]

    def incident_edges(self, vertex_id):
        """Return the list of edges that touch this vertex."""
        return self.adjacency[vertex_id]

    def neighbors(self, vertex_id, edge_filter=None):
        """Yield (neighbor_id, edge) pairs, optionally keeping only allowed edges."""
        for edge in self.adjacency[vertex_id]:
            # edge_filter lets callers skip edges, e.g. ones that are closed or broken.
            if edge_filter is None or edge_filter(edge):
                yield self.other_end(edge, vertex_id), edge

    @staticmethod
    def other_end(edge, vertex_id):
        """Given one end of an edge, return the id at the opposite end."""
        return edge.v if edge.u == vertex_id else edge.u

    def edge_between(self, a, b, edge_filter=None):
        """Return an edge joining a and b (lowest id first), or None."""
        # There can be several parallel edges between a and b; collect all allowed ones.
        found = [e for e in self.adjacency[a]
                 if self.other_end(e, a) == b and (edge_filter is None or edge_filter(e))]
        if not found:
            return None
        # Pick the lowest id so the result is always the same.
        return min(found, key=lambda e: e.id)

    def vertex_count(self):
        return len(self.vertices)

    def edge_count(self):
        return len(self.edges)
