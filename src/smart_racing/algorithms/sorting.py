from __future__ import annotations

import random

from smart_racing.algorithms.heap import BinaryHeap


def default_comparator(record: dict) -> tuple:
    lap = record.get("best_fastest_lap")
    return (
        -record.get("total_points", 0),
        -record.get("wins", 0),
        record.get("sum_of_finish_positions", 10**9),
        lap if lap is not None else float("inf"),
        record.get("racer_id", 10**9),
    )


def merge_sort(values: list, key=default_comparator, counter=None, trace=None) -> list:
    if len(values) <= 1:
        return values.copy()
    mid = len(values) // 2
    if trace:
        trace("split", {"left": values[:mid], "right": values[mid:]})
    left, right = merge_sort(values[:mid], key, counter, trace), merge_sort(values[mid:], key, counter, trace)
    result = []
    i = j = 0
    while i < len(left) and j < len(right):
        if counter is not None:
            counter[0] += 1
        if trace:
            trace("compare", {"left": left[i], "right": right[j]})
        if key(left[i]) <= key(right[j]):
            result.append(left[i])
            i += 1
        else:
            result.append(right[j])
            j += 1
    merged = result + left[i:] + right[j:]
    if trace:
        trace("merge", {"values": merged})
    return merged


def quick_sort(values: list, key=default_comparator, counter=None, trace=None) -> list:
    """Quick Sort with a seeded random pivot and three-way partitioning.

    Pivot: a position drawn from a fixed-seed generator, so the expected cost
    is O(n log n) for every input order (sorted, reverse-sorted, organ-pipe)
    while runs stay reproducible. A median-of-three pivot was measured to
    degrade on sorted input with this partition scheme (Experiment 5).
    Partition: Dijkstra's three-way ("Dutch national flag") split into
    < pivot | == pivot | > pivot, so duplicate-heavy inputs are not re-sorted.
    Recursion only descends into the smaller side and loops on the larger
    side, bounding stack depth by O(log n).  Average O(n log n), worst case
    still O(n^2) in theory; extra space O(log n).  Not stable, but the
    championship comparator is a total order, so the output is unique.
    """
    arr = values.copy()
    keys = [key(v) for v in arr]

    def less(a, b) -> bool:
        if counter is not None:
            counter[0] += 1
        return a < b

    def swap(i, j):
        arr[i], arr[j] = arr[j], arr[i]
        keys[i], keys[j] = keys[j], keys[i]

    rng = random.Random(0x5EED ^ len(arr))

    def choose_pivot(lo, hi) -> int:
        return rng.randint(lo, hi)

    def partition(lo, hi):
        pivot_index = choose_pivot(lo, hi)
        pivot = keys[pivot_index]
        if trace:
            trace("pivot", {"pivot": arr[pivot_index], "range": (lo, hi), "rule": "seeded random"})
        lt, i, gt = lo, lo, hi
        while i <= gt:
            if trace:
                trace("compare", {"value": arr[i], "pivot": arr[pivot_index] if lt <= pivot_index <= gt else None})
            if less(keys[i], pivot):
                swap(lt, i)
                if trace:
                    trace("swap", {"left": lt, "right": i, "values": arr.copy()})
                lt += 1
                i += 1
            elif less(pivot, keys[i]):
                swap(i, gt)
                if trace:
                    trace("swap", {"left": i, "right": gt, "values": arr.copy()})
                gt -= 1
            else:
                i += 1
        return lt, gt

    def sort(lo, hi):
        while lo < hi:
            lt, gt = partition(lo, hi)
            if lt - lo < hi - gt:
                sort(lo, lt - 1)
                lo = gt + 1
            else:
                sort(gt + 1, hi)
                hi = lt - 1

    sort(0, len(arr) - 1)
    return arr


def heap_sort(values: list, key=default_comparator, counter=None, trace=None) -> list:
    """In-place Heap Sort built on the project's own sift-down.

    Phase 1 builds a max-heap bottom-up in O(n); phase 2 repeatedly swaps the
    root (largest key) to the end of the unsorted region and sifts the new
    root down, giving ascending order.  O(n log n) in all cases, O(1) extra
    space beyond the copied output list, not stable.
    """
    arr = values.copy()
    heap = BinaryHeap(key=key, reverse=True)
    heap.items = arr  # operate in place on the copy
    heap.heapify()
    for end in range(len(arr) - 1, 0, -1):
        arr[0], arr[end] = arr[end], arr[0]
        heap._sift_down(0, end)
        if trace:
            trace("extract", {"value": arr[end], "remaining": arr[:end]})
    if counter is not None:
        counter[0] += heap.comparisons
    return arr


def top_k(values: list, k: int, key=default_comparator, counter=None) -> list:
    """Return the k best records (smallest keys) with a size-k max-heap.

    The heap holds the current best k candidates with the *worst* of them at
    the root.  Each later record is compared with the root and replaces it
    only when it is better.  O(n log k) time, O(k) extra space.  The k
    survivors are then emitted best-first by popping the heap.
    """
    if k <= 0 or not values:
        return []
    heap = BinaryHeap(key=key, reverse=True)
    for value in values:
        if len(heap) < k:
            heap.push(value)
        else:
            heap.comparisons += 1
            if key(value) < key(heap.peek()):
                heap.replace_top(value)
    result = []
    while heap:
        result.append(heap.pop())
    result.reverse()
    if counter is not None:
        counter[0] += heap.comparisons
    return result
