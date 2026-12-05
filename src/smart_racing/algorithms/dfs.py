from __future__ import annotations

from smart_racing.algorithms.common import AlgorithmResult, Timer
from smart_racing.model.graph import Graph


def dfs(
    graph: Graph,
    start: int,
    target: int | None = None,
    max_paths: int = 20,
    max_path_length: int = 100,
    trace=None,
    protected=None,
) -> AlgorithmResult:
    """Iterative DFS: traversal order, cycle edges, components, dead ends and
    a bounded enumeration of alternative simple paths.

    ``protected`` lists mandatory vertices (start/finish/checkpoints) that are
    never classified as dead ends.  Traversal is O(V + E); the alternative
    path enumeration is exponential in the worst case and is therefore capped
    by ``max_paths`` and ``max_path_length``.
    """
    result = AlgorithmResult()
    with Timer() as timer:
        visited: set[int] = set()
        discovery: dict[int, int] = {}
        finish: dict[int, int] = {}
        parent: dict[int, int | None] = {start: None}
        cycle_edges: list[tuple[int, int]] = []
        dead_ends: list[int] = []
        order: list[int] = []
        clock = 0
        stack: list[tuple[int, int, list[tuple[int, int]]]] = [(start, 0, graph.neighbors(start))]
        visited.add(start)
        discovery[start] = clock
        clock += 1
        order.append(start)
        if trace:
            trace.emit("discover", {"vertex": start, "stack": [start]}, result.counters)
        while stack:
            node, index, neighbors = stack[-1]
            if index >= len(neighbors):
                stack.pop()
                finish[node] = clock
                clock += 1
                if len(neighbors) == 0:
                    dead_ends.append(node)
                if trace:
                    trace.emit("backtrack", {"vertex": node, "stack": [item[0] for item in stack]}, result.counters)
                continue
            neighbor, _edge = neighbors[index]
            stack[-1] = (node, index + 1, neighbors)
            result.counters.examined_edges += 1
            if trace:
                trace.emit("inspect_edge", {"from": node, "to": neighbor, "stack": [item[0] for item in stack]}, result.counters)
            if neighbor in visited:
                if neighbor not in finish and (parent.get(node) != neighbor or _edge.directed):
                    cycle_edges.append((node, neighbor))
                    if trace:
                        trace.emit("cycle", {"from": node, "to": neighbor}, result.counters)
                continue
            visited.add(neighbor)
            parent[neighbor] = node
            discovery[neighbor] = clock
            clock += 1
            order.append(neighbor)
            stack.append((neighbor, 0, graph.neighbors(neighbor)))
            if trace:
                trace.emit("discover", {"vertex": neighbor, "parent": node, "stack": [item[0] for item in stack]}, result.counters)
        result.counters.visited_vertices = len(visited)
        path: list[int] = []
        if target is not None and target in visited:
            cur: int | None = target
            while cur is not None:
                path.append(cur)
                cur = parent[cur]
            path.reverse()

        alternatives: list[list[int]] = []
        search_states = 0
        max_search_states = max(1000, max_paths * max_path_length * 10)
        if target is not None and target in visited:
            can_finish = _can_reach(graph, target)

            def walk(cur: int, current: list[int]) -> None:
                nonlocal search_states
                search_states += 1
                if (len(alternatives) >= max_paths or len(current) > max_path_length
                        or search_states > max_search_states or cur not in can_finish):
                    return
                if cur == target:
                    alternatives.append(current.copy())
                    return
                for nxt, _edge in graph.neighbors(cur):
                    if nxt not in current:
                        walk(nxt, current + [nxt])

            walk(start, [start])
            alternatives = [p for p in alternatives if p != path]
        components = connected_components(graph)
        protected_set = {start} | ({target} if target is not None else set()) | set(protected or ())
        dead_end_set = find_dead_ends(graph, protected_set, target)
        # Vertices with no outgoing road found during the traversal are
        # reported too (directed sinks), but only when not mandatory.
        dead_end_set.update(v for v in dead_ends if v not in protected_set)
        dead_ends = sorted(dead_end_set)
        if trace:
            for vertex_id in dead_ends:
                trace.emit("dead_end", {"vertex": vertex_id, "stack": []}, result.counters)
        result.path = path
        result.value = order
        result.details = {
            "cycle_edges": cycle_edges,
            "dead_ends": dead_ends,
            "components": components,
            "component_count": len(components),
            "discovery": discovery,
            "finish": finish,
            "alternative_paths": alternatives,
            "reachable": target is None or target in visited,
            "alternative_search_states": search_states,
            "alternative_search_truncated": search_states > max_search_states,
        }
    result.elapsed_ms = timer.elapsed_ms
    return result


def _undirected_neighbours(graph: Graph) -> dict[int, set[int]]:
    """Distinct open neighbours of every vertex, ignoring edge direction."""
    adjacency: dict[int, set[int]] = {v: set() for v in graph.vertices}
    for edge in graph.edges.values():
        if not edge.traversable() or edge.from_id == edge.to_id:
            continue
        adjacency[edge.from_id].add(edge.to_id)
        adjacency[edge.to_id].add(edge.from_id)
    return adjacency


def connected_components(graph: Graph) -> list[list[int]]:
    """Weakly connected components by iterative DFS over the undirected view.

    Each vertex is pushed and popped once and each edge is scanned twice, so
    the cost is O(V + E).  Components are returned in ascending order of their
    smallest vertex ID, each sorted, for deterministic output.
    """
    adjacency = _undirected_neighbours(graph)
    seen: set[int] = set()
    components: list[list[int]] = []
    for root in sorted(graph.vertices):
        if root in seen:
            continue
        seen.add(root)
        stack = [root]
        component = []
        while stack:
            vertex = stack.pop()
            component.append(vertex)
            for neighbour in adjacency[vertex]:
                if neighbour not in seen:
                    seen.add(neighbour)
                    stack.append(neighbour)
        components.append(sorted(component))
    return components


def _can_reach(graph: Graph, target: int) -> set[int]:
    """All vertices with a directed open path to ``target`` (reverse DFS)."""
    reverse: dict[int, list[int]] = {v: [] for v in graph.vertices}
    for vertex in graph.vertices:
        for neighbour, _edge in graph.neighbors(vertex):
            reverse[neighbour].append(vertex)
    seen = {target}
    stack = [target]
    while stack:
        vertex = stack.pop()
        for previous in reverse[vertex]:
            if previous not in seen:
                seen.add(previous)
                stack.append(previous)
    return seen


def find_dead_ends(graph: Graph, protected: set[int], target: int | None = None) -> set[int]:
    """Dead ends per the project definition: a non-mandatory vertex from which
    the finish cannot be reached without reversing.

    1. Branch pruning: repeatedly remove non-protected vertices that have at
       most one distinct open neighbour left.  A car entering such a vertex can
       only leave the way it came, so the whole removed branch is a dead end.
       Implemented with a work-list, each vertex is removed once: O(V + E).
    2. Directed check (when ``target`` is given): any non-protected vertex
       with no directed open path to the target is a dead end as well; this
       covers one-way roads.  Computed with one reverse DFS: O(V + E).
    """
    adjacency = _undirected_neighbours(graph)
    degree = {v: len(n) for v, n in adjacency.items()}
    removed: set[int] = set()
    work = [v for v in sorted(graph.vertices) if v not in protected and degree[v] <= 1]
    while work:
        vertex = work.pop()
        if vertex in removed:
            continue
        removed.add(vertex)
        for neighbour in adjacency[vertex]:
            if neighbour in removed:
                continue
            degree[neighbour] -= 1
            if neighbour not in protected and degree[neighbour] <= 1:
                work.append(neighbour)
    if target is not None and target in graph.vertices:
        reach = _can_reach(graph, target)
        removed.update(v for v in graph.vertices if v not in reach and v not in protected)
    return removed
