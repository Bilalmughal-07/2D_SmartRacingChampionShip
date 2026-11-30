"""Array-backed binary heap written for the project (no ``heapq``).

The heap stores items in a Python list using the implicit tree layout:
for index ``i`` the children are ``2i + 1`` and ``2i + 2`` and the parent is
``(i - 1) // 2``.  Ordering is decided by ``key(item)``; the smallest key is
at the root.  A max-heap is obtained with ``reverse=True``.

Complexity:
    push / pop      O(log n)   (one sift-up / sift-down)
    peek            O(1)
    heapify         O(n)       (bottom-up construction)

``operations`` counts pushes and pops (structural heap operations) and
``comparisons`` counts key comparisons, so experiments can report both.
"""

from __future__ import annotations

from typing import Any, Callable, Iterable


def _identity(item: Any) -> Any:
    return item


class BinaryHeap:
    def __init__(
        self,
        items: Iterable[Any] = (),
        key: Callable[[Any], Any] = _identity,
        reverse: bool = False,
    ) -> None:
        self.key = key
        self.reverse = reverse
        self.items: list[Any] = list(items)
        self.operations = 0
        self.comparisons = 0
        if self.items:
            self.heapify()

    # -- ordering ---------------------------------------------------------
    def _before(self, a: Any, b: Any) -> bool:
        """Return True when ``a`` must sit above ``b`` in the heap."""
        self.comparisons += 1
        ka, kb = self.key(a), self.key(b)
        return ka > kb if self.reverse else ka < kb

    # -- core sift operations ----------------------------------------------
    def _sift_up(self, index: int) -> None:
        items = self.items
        while index > 0:
            parent = (index - 1) // 2
            if not self._before(items[index], items[parent]):
                break
            items[index], items[parent] = items[parent], items[index]
            index = parent

    def _sift_down(self, index: int, size: int | None = None) -> None:
        items = self.items
        size = len(items) if size is None else size
        while True:
            left = 2 * index + 1
            if left >= size:
                return
            best = left
            right = left + 1
            if right < size and self._before(items[right], items[left]):
                best = right
            if not self._before(items[best], items[index]):
                return
            items[index], items[best] = items[best], items[index]
            index = best

    # -- public API ---------------------------------------------------------
    def heapify(self) -> None:
        """Bottom-up O(n) construction over the current item list."""
        for index in range(len(self.items) // 2 - 1, -1, -1):
            self._sift_down(index)

    def push(self, item: Any) -> None:
        self.items.append(item)
        self._sift_up(len(self.items) - 1)
        self.operations += 1

    def pop(self) -> Any:
        if not self.items:
            raise IndexError("pop from empty heap")
        self.operations += 1
        last = self.items.pop()
        if not self.items:
            return last
        top = self.items[0]
        self.items[0] = last
        self._sift_down(0)
        return top

    def replace_top(self, item: Any) -> Any:
        """Pop the root and push ``item`` in one O(log n) sift-down."""
        if not self.items:
            raise IndexError("replace_top on empty heap")
        self.operations += 1
        top = self.items[0]
        self.items[0] = item
        self._sift_down(0)
        return top

    def peek(self) -> Any:
        if not self.items:
            raise IndexError("peek on empty heap")
        return self.items[0]

    def __len__(self) -> int:
        return len(self.items)

    def __bool__(self) -> bool:
        return bool(self.items)


class MinHeap(BinaryHeap):
    """Backward-compatible name for a natural-order min-heap."""

    def __init__(self, items: Iterable[Any] = ()) -> None:
        super().__init__(items)
