"""Constraint-based placement by backtracking.

One generic search (`backtrack_select`) chooses ``required`` items from an
ordered candidate list so that every pair of chosen items is compatible.
It is used for fuel/nitro service placement on vertices and for static
obstacle placement on roads.

Pruning rules (each is safe: it only discards states that cannot lead to a
complete valid placement):

* **Capacity:** if fewer candidates remain than placements still needed,
  the branch is abandoned.
* **Spacing:** a candidate closer than ``min_gap`` road hops to an existing
  placement is rejected immediately (services/obstacles must be spread out),
  so no sub-tree below that choice is explored.
* **Forbidden:** checkpoints, start/finish or shortcut roads are filtered
  before the search starts.

Worst case the search explores all C(n, k) subsets (exponential in k);
the pruning makes typical circuit placements finish in a few dozen states.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Callable, Sequence


@dataclass
class PlacementResult:
    placements: list[int]
    valid: bool
    explored_states: int
    pruned_states: int
    reason: str = ""
    details: dict = field(default_factory=dict)


def _trace_counters(explored: int, pruned: int):
    """Small adapter so optional placement traces use the shared counter shape."""
    from smart_racing.algorithms.common import Counters

    return Counters(states=explored, pruned_states=pruned)


def backtrack_select(
    candidates: Sequence,
    required: int,
    compatible: Callable[[object, object], bool],
    trace=None,
    reject_reason: str = "spacing",
) -> PlacementResult:
    """Choose ``required`` pairwise-compatible candidates, in candidate order."""
    placements: list = []
    explored = 0
    pruned = 0

    def search(index: int) -> bool:
        nonlocal explored, pruned
        explored += 1
        if trace:
            trace.emit("enter", {"placements": list(placements), "index": index}, _trace_counters(explored, pruned))
        if len(placements) == required:
            return True
        if len(candidates) - index < required - len(placements):  # capacity pruning
            pruned += 1
            return False
        for pos in range(index, len(candidates)):
            candidate = candidates[pos]
            if not all(compatible(candidate, chosen) for chosen in placements):  # spacing pruning
                pruned += 1
                if trace:
                    trace.emit("reject", {"candidate": candidate, "reason": reject_reason}, _trace_counters(explored, pruned))
                continue
            placements.append(candidate)
            if trace:
                trace.emit("place", {"candidate": candidate, "placements": list(placements)}, _trace_counters(explored, pruned))
            if search(pos + 1):
                return True
            placements.pop()
            if trace:
                trace.emit("backtrack", {"candidate": candidate, "placements": list(placements)}, _trace_counters(explored, pruned))
        return False

    valid = required <= 0 or search(0)
    return PlacementResult(list(placements), valid, explored, pruned, "" if valid else "no feasible placement")


def hop_distances(graph, sources) -> dict[int, dict[int, int]]:
    """Undirected BFS hop distances from each source over open roads."""
    adjacency: dict[int, set[int]] = {v: set() for v in graph.vertices}
    for edge in graph.edges.values():
        if edge.traversable():
            adjacency[edge.from_id].add(edge.to_id)
            adjacency[edge.to_id].add(edge.from_id)
    table: dict[int, dict[int, int]] = {}
    for source in sources:
        dist = {source: 0}
        queue = deque([source])
        while queue:
            vertex = queue.popleft()
            for neighbour in adjacency[vertex]:
                if neighbour not in dist:
                    dist[neighbour] = dist[vertex] + 1
                    queue.append(neighbour)
        table[source] = dist
    return table


def place_services_backtracking(
    vertices: list[int],
    checkpoint_ids: set[int],
    required: int = 2,
    min_gap: int = 2,
    trace=None,
    graph=None,
) -> PlacementResult:
    """Place ``required`` service vertices away from checkpoints.

    With ``graph`` the spacing is measured in road hops (BFS over the
    undirected road network); without it, positions in ``vertices`` are used
    as a 1-D fallback for abstract inputs.
    """
    candidates = [v for v in vertices if v not in checkpoint_ids]
    if graph is not None:
        hops = hop_distances(graph, candidates)

        def compatible(a, b):
            return hops[a].get(b, 10**9) >= min_gap
    else:
        position = {v: i for i, v in enumerate(vertices)}

        def compatible(a, b):
            return abs(position[a] - position[b]) >= min_gap

    result = backtrack_select(candidates, required, compatible, trace, "checkpoint_or_gap")
    result.details = {"min_gap": min_gap, "metric": "road hops" if graph is not None else "list positions"}
    return result


def place_obstacles_backtracking(
    graph,
    required: int,
    forbidden_vertices: set[int],
    min_gap: int = 2,
    trace=None,
    rotate: int = 0,
) -> PlacementResult:
    """Choose ``required`` roads for static obstacles.

    ``rotate`` cyclically shifts the (ID-ordered) candidate list so different
    circuits start the search at different roads; still fully deterministic.
    Candidates are open, non-shortcut roads that do not touch a forbidden
    vertex (the caller passes start/finish), ordered by edge ID.
    Two obstacle roads must be at least ``min_gap`` hops apart (measured
    between their nearest endpoints), so obstacles are spread round the lap.
    """
    candidates = [
        edge.id
        for edge in sorted(graph.edges.values(), key=lambda e: e.id)
        if edge.traversable()
        and not edge.is_shortcut
        and edge.from_id not in forbidden_vertices
        and edge.to_id not in forbidden_vertices
    ]
    if candidates and rotate:
        shift = rotate % len(candidates)
        candidates = candidates[shift:] + candidates[:shift]
    endpoints = {eid: (graph.edges[eid].from_id, graph.edges[eid].to_id) for eid in candidates}
    hops = hop_distances(graph, {v for pair in endpoints.values() for v in pair})

    def compatible(a, b):
        return min(hops[x].get(y, 10**9) for x in endpoints[a] for y in endpoints[b]) >= min_gap

    result = backtrack_select(candidates, required, compatible, trace, "obstacle_spacing")
    result.details = {"min_gap": min_gap, "candidates": len(candidates)}
    return result
