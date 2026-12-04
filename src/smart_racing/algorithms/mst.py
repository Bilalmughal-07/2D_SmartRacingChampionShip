from __future__ import annotations


class UnionFind:
    def __init__(self, values):
        self.parent = {v: v for v in values}
        self.rank = {v: 0 for v in values}

    def find(self, value):
        if self.parent[value] != value:
            self.parent[value] = self.find(self.parent[value])
        return self.parent[value]

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra == rb:
            return False
        if self.rank[ra] < self.rank[rb]:
            ra, rb = rb, ra
        self.parent[rb] = ra
        if self.rank[ra] == self.rank[rb]:
            self.rank[ra] += 1
        return True


def kruskal_mst(vertices: list[int], edges: list[tuple[int, int, float]], trace=None) -> dict:
    uf = UnionFind(vertices)
    chosen = []
    total = 0.0
    for source, target, weight in sorted(edges, key=lambda e: (e[2], e[0], e[1])):
        accepted = uf.union(source, target)
        if trace:
            from smart_racing.algorithms.common import Counters

            trace.emit("accept" if accepted else "reject_cycle", {"edge": (source, target), "weight": weight, "accepted": len(chosen)}, Counters(examined_edges=len(chosen) + 1))
        if accepted:
            chosen.append((source, target, weight))
            total += weight
    return {
        "edges": chosen,
        "total_weight": total,
        "is_tree": len(chosen) == max(0, len(vertices) - 1),
        "components": len({uf.find(v) for v in vertices}),
    }


def prim_mst(vertices: list[int], edges: list[tuple[int, int, float]], start: int | None = None, trace=None) -> dict:
    """Prim's algorithm with the project's binary heap: O(E log V).

    Grows one tree from ``start``; when the graph is disconnected it restarts
    from the smallest unreached vertex, so the result is a minimum spanning
    forest and ``components`` reports how many trees it has.
    """
    from smart_racing.algorithms.common import Counters
    from smart_racing.algorithms.heap import BinaryHeap

    adjacency: dict = {v: [] for v in vertices}
    for source, target, weight in edges:
        adjacency[source].append((weight, target, source))
        adjacency[target].append((weight, source, target))
    in_tree: set = set()
    chosen: list[tuple[int, int, float]] = []
    total = 0.0
    components = 0
    heap_ops = 0
    for root in ([start] if start is not None else []) + sorted(vertices):
        if root in in_tree:
            continue
        components += 1
        in_tree.add(root)
        heap = BinaryHeap()
        for weight, target, source in adjacency[root]:
            heap.push((weight, source, target))
        while heap:
            weight, source, target = heap.pop()
            heap_ops = heap.operations
            if target in in_tree:
                if trace:
                    trace.emit("reject_cycle", {"edge": (source, target), "weight": weight, "accepted": len(chosen)}, Counters(heap_operations=heap_ops))
                continue
            in_tree.add(target)
            chosen.append((source, target, weight))
            total += weight
            if trace:
                trace.emit("accept", {"edge": (source, target), "weight": weight, "accepted": len(chosen)}, Counters(heap_operations=heap_ops))
            for next_weight, nxt, frm in adjacency[target]:
                if nxt not in in_tree:
                    heap.push((next_weight, frm, nxt))
    return {
        "edges": chosen,
        "total_weight": total,
        "is_tree": components == 1 and len(chosen) == max(0, len(vertices) - 1),
        "components": components,
    }
