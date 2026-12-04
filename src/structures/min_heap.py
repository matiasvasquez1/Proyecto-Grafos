"""Binary min-heap written for the project (no heapq).

Items are (priority, item) pairs. ``priority`` can be any comparable value,
usually a tuple such as (distance, vertex_id) so ties are broken in a fixed way.
"""


class MinHeap:
    def __init__(self):
        self._data = []

    def __len__(self):
        return len(self._data)

    def is_empty(self):
        return len(self._data) == 0

    def push(self, priority, item):
        self._data.append((priority, item))
        self._sift_up(len(self._data) - 1)

    def peek(self):
        if self.is_empty():
            raise IndexError("El heap está vacío")
        return self._data[0]

    def pop(self):
        """Remove and return the (priority, item) pair with the smallest priority."""
        if self.is_empty():
            raise IndexError("El heap está vacío")
        top = self._data[0]
        last = self._data.pop()
        if self._data:
            self._data[0] = last
            self._sift_down(0)
        return top

    def items(self):
        """Copy of the stored pairs in heap order (not sorted)."""
        return list(self._data)

    # ----- internal helpers -----

    def _sift_up(self, index):
        while index > 0:
            parent = (index - 1) // 2
            if self._data[index][0] < self._data[parent][0]:
                self._swap(index, parent)
                index = parent
            else:
                break

    def _sift_down(self, index):
        size = len(self._data)
        while True:
            left = 2 * index + 1
            right = left + 1
            smallest = index
            if left < size and self._data[left][0] < self._data[smallest][0]:
                smallest = left
            if right < size and self._data[right][0] < self._data[smallest][0]:
                smallest = right
            if smallest == index:
                break
            self._swap(index, smallest)
            index = smallest

    def _swap(self, i, j):
        self._data[i], self._data[j] = self._data[j], self._data[i]
