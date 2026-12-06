"""Logical clock (seconds) and the queue of timed events.

The clock is independent of the drawing frame rate: the interface asks the
game to advance a fixed step ``dt`` as many times as needed.
"""

from src.structures.min_heap import MinHeap


class Clock:
    def __init__(self, dt):
        self.time = 0.0   # current logical time in seconds
        self.dt = dt      # seconds added by each step
        self.steps = 0    # how many steps have been taken

    def advance(self):
        """Move the clock forward one step and return the new time."""
        self.steps += 1
        # Multiply instead of adding to avoid accumulating rounding errors.
        self.time = round(self.steps * self.dt, 6)
        return self.time


class EventQueue:
    """Events ordered by time. Equal times keep their insertion order."""

    def __init__(self):
        self._heap = MinHeap()
        # Grows with every scheduled event; used to break ties between equal times.
        self._counter = 0

    def __len__(self):
        return len(self._heap)

    def schedule(self, time, kind, data):
        """Add an event that should happen at ``time`` (e.g. a bridge rebuild)."""
        self._counter += 1
        # Priority (time, counter): earlier time first; with the same time,
        # the event scheduled first comes out first.
        self._heap.push((time, self._counter), (time, kind, data))

    def pop_due(self, now):
        """Remove and return every event with time <= now, in order."""
        due = []
        # peek()[0][0] is the time of the earliest event. The small epsilon
        # keeps an event at exactly ``now`` from being missed by float rounding.
        while not self._heap.is_empty() and self._heap.peek()[0][0] <= now + 1e-9:
            due.append(self._heap.pop()[1])
        return due

    def pending(self):
        """Events still waiting, sorted by time, without removing them."""
        return [item for _priority, item in sorted(self._heap.items(), key=lambda pair: pair[0])]
