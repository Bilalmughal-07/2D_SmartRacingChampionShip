from __future__ import annotations

from smart_racing.algorithms.heap import BinaryHeap
from smart_racing.model.events import Event


class EventScheduler:
    """Race-event priority queue on the project's own binary min-heap.

    Heap entries are ``((triggerTime, priority, insertionSequence), eventId)``;
    the tuple key gives a deterministic total order for simultaneous events.

    Cancellation uses lazy deletion: ``cancel`` only marks the event and the
    stale entry is discarded when it reaches the root.  This keeps cancel at
    O(1) and avoids an index map for decrease/delete-key, at the cost of the
    heap temporarily holding dead entries (memory O(scheduled events)).
    """

    def __init__(self):
        self._heap = BinaryHeap()
        self.events: dict[int, Event] = {}
        self.sequence = 0
        self.cancelled_skipped = 0

    @property
    def heap(self) -> list[tuple[tuple[float, int, int], int]]:
        """Underlying array (read-only view for visualisation)."""
        return self._heap.items

    @property
    def heap_operations(self) -> int:
        return self._heap.operations

    @property
    def comparisons(self) -> int:
        return self._heap.comparisons

    def schedule(self, event: Event) -> None:
        self.sequence = max(self.sequence, event.insertion_sequence + 1)
        self.events[event.event_id] = event
        self._heap.push((event.key(), event.event_id))

    def cancel(self, event_id: int) -> bool:
        event = self.events.get(event_id)
        if event is None or event.cancelled:
            return False
        event.cancelled = True
        return True

    def pop_due(self, now: float) -> list[Event]:
        due = []
        while self._heap and self._heap.peek()[0][0] <= now + 1e-9:
            _, event_id = self._heap.pop()
            event = self.events[event_id]
            if event.cancelled:
                self.cancelled_skipped += 1
                continue
            due.append(event)
        return due

    def next_time(self) -> float | None:
        return self._heap.peek()[0][0] if self._heap else None

    def __len__(self) -> int:
        return len(self._heap)
