"""Binary min-heap written for the project (no heapq).

Items are (priority, item) pairs. ``priority`` can be any comparable value,
usually a tuple such as (distance, vertex_id) so ties are broken in a fixed way.
"""


class MinHeap:
    def __init__(self):
        # The tree is stored in a list: the children of index i are at
        # 2*i + 1 and 2*i + 2, and its parent is at (i - 1) // 2.
        # Invariant: every parent's priority is <= its children's priorities,
        # so the smallest pair is always at index 0.
        self._data = []

    def __len__(self):
        return len(self._data)

    def is_empty(self):
        return len(self._data) == 0

    def push(self, priority, item):
        """Add an item with the given priority in O(log n)."""
        # Put the new pair at the end, then move it up to its place.
        self._data.append((priority, item))
        self._sift_up(len(self._data) - 1)

    def peek(self):
        """Return the pair with the smallest priority without removing it."""
        if self.is_empty():
            raise IndexError("El heap está vacío")
        return self._data[0]

    def pop(self):
        """Remove and return the (priority, item) pair with the smallest priority."""
        if self.is_empty():
            raise IndexError("El heap está vacío")
        top = self._data[0]
        # Take the last pair out of the list and move it to the root,
        # then push it down until the invariant holds again. O(log n).
        last = self._data.pop()
        if self._data:
            self._data[0] = last
            self._sift_down(0)
        return top

    def items(self):
        """Copy of the stored pairs in heap order (not sorted)."""
        return list(self._data)

    # ----- internal helpers -----
    # Only priorities ([0]) are compared, so items never need to be comparable.

    def _sift_up(self, index):
        """Move the pair at index up while it is smaller than its parent."""
        while index > 0:
            parent = (index - 1) // 2
            if self._data[index][0] < self._data[parent][0]:
                self._swap(index, parent)
                index = parent
            else:
                break

    def _sift_down(self, index):
        """Move the pair at index down while a child is smaller than it."""
        size = len(self._data)
        while True:
            left = 2 * index + 1
            right = left + 1
            # Find the smallest of the node and its (up to two) children.
            smallest = index
            if left < size and self._data[left][0] < self._data[smallest][0]:
                smallest = left
            if right < size and self._data[right][0] < self._data[smallest][0]:
                smallest = right
            if smallest == index:
                # Already smaller than both children: done.
                break
            self._swap(index, smallest)
            index = smallest

    def _swap(self, i, j):
        self._data[i], self._data[j] = self._data[j], self._data[i]
