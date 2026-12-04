"""Simple FIFO queue built on a singly linked list.

Used for BFS and for bridges waiting for an engineering crew.
"""


class _QueueNode:
    """One link of the list: a stored value and a pointer to the next node."""

    def __init__(self, value):
        self.value = value
        self.next = None


class FifoQueue:
    def __init__(self):
        self._head = None   # front: the next value to leave the queue
        self._tail = None   # back: where new values are added
        self._size = 0      # kept up to date so len() is O(1)

    def __len__(self):
        return self._size

    def is_empty(self):
        return self._size == 0

    def enqueue(self, value):
        """Add a value at the back of the queue in O(1)."""
        node = _QueueNode(value)
        if self._tail is None:
            # Empty queue: the new node is both the front and the back.
            self._head = node
        else:
            self._tail.next = node
        self._tail = node
        self._size += 1

    def dequeue(self):
        """Remove and return the value at the front in O(1). Raise IndexError if empty."""
        if self._head is None:
            raise IndexError("La cola está vacía")
        node = self._head
        self._head = node.next
        if self._head is None:
            # The queue became empty, so the back must be cleared too.
            self._tail = None
        self._size -= 1
        return node.value

    def peek(self):
        """Return the value at the front without removing it. Raise IndexError if empty."""
        if self._head is None:
            raise IndexError("La cola está vacía")
        return self._head.value

    def to_list(self):
        """Return the values as a list, from front to back."""
        values = []
        node = self._head
        while node is not None:
            values.append(node.value)
            node = node.next
        return values
