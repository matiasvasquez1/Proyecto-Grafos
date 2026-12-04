"""Simple FIFO queue built on a singly linked list.

Used for BFS and for bridges waiting for an engineering crew.
"""


class _QueueNode:
    def __init__(self, value):
        self.value = value
        self.next = None


class FifoQueue:
    def __init__(self):
        self._head = None
        self._tail = None
        self._size = 0

    def __len__(self):
        return self._size

    def is_empty(self):
        return self._size == 0

    def enqueue(self, value):
        node = _QueueNode(value)
        if self._tail is None:
            self._head = node
        else:
            self._tail.next = node
        self._tail = node
        self._size += 1

    def dequeue(self):
        if self._head is None:
            raise IndexError("La cola está vacía")
        node = self._head
        self._head = node.next
        if self._head is None:
            self._tail = None
        self._size -= 1
        return node.value

    def peek(self):
        if self._head is None:
            raise IndexError("La cola está vacía")
        return self._head.value

    def to_list(self):
        values = []
        node = self._head
        while node is not None:
            values.append(node.value)
            node = node.next
        return values
