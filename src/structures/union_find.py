"""Disjoint-set (Union-Find) with path compression and union by rank.

Used by Kruskal to know if an edge would close a cycle.
"""


class UnionFind:
    def __init__(self, items):
        # Every item starts in its own set, as its own root.
        self.parent = {item: item for item in items}
        # Rank is an upper bound on the height of each root's tree.
        self.rank = {item: 0 for item in items}

    def find(self, item):
        """Return the root (representative) of the set that contains item."""
        # Walk up the parent links until reaching a node that is its own parent.
        root = item
        while self.parent[root] != root:
            root = self.parent[root]
        # Path compression: point every visited node straight to the root.
        while self.parent[item] != root:
            next_item = self.parent[item]
            self.parent[item] = root
            item = next_item
        return root

    def union(self, a, b):
        """Join the sets of a and b. Return False if they were already joined."""
        root_a = self.find(a)
        root_b = self.find(b)
        # Same root means same set: joining them would close a cycle.
        if root_a == root_b:
            return False
        # Union by rank: make root_a the root with the taller tree.
        if self.rank[root_a] < self.rank[root_b]:
            root_a, root_b = root_b, root_a
        # Hang the shorter tree under the taller one.
        self.parent[root_b] = root_a
        # Two trees of equal height make one tree that is one level taller.
        if self.rank[root_a] == self.rank[root_b]:
            self.rank[root_a] += 1
        return True
