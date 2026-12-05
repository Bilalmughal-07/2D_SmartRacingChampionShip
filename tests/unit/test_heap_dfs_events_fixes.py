import random

from smart_racing.algorithms.dfs import connected_components, dfs, find_dead_ends
from smart_racing.algorithms.heap import BinaryHeap
from smart_racing.algorithms.sorting import heap_sort, merge_sort, quick_sort, top_k
from smart_racing.model.events import Event, EventType
from smart_racing.model.graph import Edge, EdgeStatus, Graph, Vertex, VertexType
from smart_racing.services.event_scheduler import EventScheduler
from smart_racing.services.race_engine import RaceEngine
from smart_racing.services.track_loader import load_tracks


# ---------------------------------------------------------------- heap ----
def test_binary_heap_orders_and_counts_without_heapq():
    rng = random.Random(7)
    values = [rng.randint(0, 50) for _ in range(200)]
    heap = BinaryHeap(values)  # O(n) heapify
    out = [heap.pop() for _ in range(len(values))]
    assert out == sorted(values)
    assert heap.comparisons > 0 and heap.operations == len(values)
    max_heap = BinaryHeap(reverse=True)
    for value in values:
        max_heap.push(value)
    assert max_heap.peek() == max(values)


def test_sorting_and_top_k_do_not_use_heapq():
    import smart_racing.algorithms.sorting as sorting
    import smart_racing.services.event_scheduler as scheduler

    assert not hasattr(sorting, "heapq")
    assert not hasattr(scheduler, "heapq")


def _records(n, seed=3, duplicates=False):
    rng = random.Random(seed)
    return [
        {
            "racer_id": i,
            "total_points": rng.randint(0, 3 if duplicates else 100),
            "wins": rng.randint(0, 1 if duplicates else 5),
            "sum_of_finish_positions": rng.randint(0, 2 if duplicates else 40),
            "best_fastest_lap": 1.0 if duplicates else rng.random() * 100,
        }
        for i in range(n)
    ]


def _key(r):
    return (-r["total_points"], -r["wins"], r["sum_of_finish_positions"], r["best_fastest_lap"], r["racer_id"])


def test_all_sorts_agree_on_every_input_shape():
    base = _records(300)
    shapes = {
        "random": base,
        "sorted": sorted(base, key=_key),
        "reverse": sorted(base, key=_key, reverse=True),
        "duplicates": _records(300, duplicates=True),
        "single": base[:1],
        "empty": [],
    }
    for name, values in shapes.items():
        expected = sorted(values, key=_key)
        for sorter in (merge_sort, quick_sort, heap_sort):
            assert sorter(values, key=_key) == expected, (sorter.__name__, name)
        for k in (0, 1, 5, len(values)):
            assert top_k(values, k, key=_key) == expected[:k], (name, k)


def test_quick_sort_handles_large_sorted_input_without_deep_recursion():
    values = sorted(_records(5000), key=_key)
    assert quick_sort(values, key=_key) == values
    assert quick_sort(values[::-1], key=_key) == values


def test_final_racer_id_tie_breaker():
    tied = [
        {"racer_id": rid, "total_points": 50, "wins": 1, "sum_of_finish_positions": 6, "best_fastest_lap": 30.0}
        for rid in (4, 2, 3, 1)
    ]
    for sorter in (merge_sort, quick_sort, heap_sort):
        assert [r["racer_id"] for r in sorter(tied, key=_key)] == [1, 2, 3, 4]
    assert [r["racer_id"] for r in top_k(tied, 2, key=_key)] == [1, 2]


# ----------------------------------------------------------------- dfs ----
def _branch_graph():
    # 0-1-2-0 is a cycle; 2-3-4 is a dead-end branch; 5-6 is a separate component.
    vertices = [Vertex(i, i, 0) for i in range(7)]
    edges = [
        Edge(0, 0, 1, 1, 1, 1),
        Edge(1, 1, 2, 1, 1, 1),
        Edge(2, 2, 0, 1, 1, 1),
        Edge(3, 2, 3, 1, 1, 1),
        Edge(4, 3, 4, 1, 1, 1),
        Edge(5, 5, 6, 1, 1, 1),
    ]
    return Graph(vertices, edges)


def test_dfs_finds_whole_dead_end_branch_and_components():
    graph = _branch_graph()
    result = dfs(graph, 0, 1)
    assert result.details["dead_ends"] == [3, 4, 5, 6]  # branch + unreachable component
    assert result.details["component_count"] == 2
    assert result.details["components"] == [[0, 1, 2, 3, 4], [5, 6]]
    assert result.details["cycle_edges"]


def test_dead_end_respects_mandatory_vertices_and_one_way_roads():
    graph = _branch_graph()
    assert find_dead_ends(graph, {0, 1, 4}) == {5, 6}  # 3-4 lead to a mandatory vertex
    one_way = Graph(
        [Vertex(i, i, 0) for i in range(4)],
        [Edge(0, 0, 1, 1, 1, 1), Edge(1, 1, 2, 1, 1, 1), Edge(2, 2, 0, 1, 1, 1), Edge(3, 1, 3, 1, 1, 1, directed=True), Edge(4, 3, 2, 1, 1, 1, directed=True)],
    )
    assert find_dead_ends(one_way, {0, 2}, target=2) == set()
    one_way.set_edge_status(4, EdgeStatus.BLOCKED)
    assert find_dead_ends(one_way, {0, 2}, target=2) == {3}


def test_dfs_dead_ends_match_designated_dead_ends_on_every_circuit():
    for track in load_tracks():
        result = dfs(track.graph(), track.start_id, track.finish_id, protected=track.checkpoint_ids)
        designated = sorted(v.id for v in track.vertices if v.type == VertexType.DEAD_END)
        assert result.details["dead_ends"] == designated
        assert result.details["component_count"] == 1
    assert connected_components(Graph([Vertex(0, 0, 0)], [])) == [[0]]


# -------------------------------------------------------------- events ----
def test_scheduler_lazy_cancellation_and_tie_order():
    scheduler = EventScheduler()
    scheduler.schedule(Event(1, EventType.OIL_SPILL, 5, 3, 0))
    scheduler.schedule(Event(2, EventType.ROAD_BLOCKAGE, 5, 1, 1))
    scheduler.schedule(Event(3, EventType.ROAD_BLOCKAGE, 5, 1, 2))
    scheduler.schedule(Event(4, EventType.NITRO_BOOSTER, 4, 6, 3))
    assert scheduler.cancel(3) and not scheduler.cancel(3) and not scheduler.cancel(99)
    assert [e.event_id for e in scheduler.pop_due(5)] == [4, 2, 1]
    assert scheduler.cancelled_skipped == 1 and len(scheduler) == 0


def _engine():
    track = load_tracks()[0]
    return RaceEngine(track, events_enabled=False)


def test_overlapping_closures_on_one_edge_are_independent():
    engine = _engine()
    shortcut = next(e.id for e in engine.graph.edges.values() if e.is_shortcut)
    engine.schedule_event(EventType.ROAD_BLOCKAGE, 1.0, 1, shortcut, 2.0)
    engine.schedule_event(EventType.SHORTCUT_TOGGLE, 1.5, 2, shortcut, 5.0)
    engine.tick(1.0)
    engine.tick(0.5)
    assert engine.graph.edges[shortcut].status == EdgeStatus.BLOCKED
    engine.tick(1.6)  # t=3.1: blockage cleared, shortcut closure still active
    assert engine.graph.edges[shortcut].status == EdgeStatus.BLOCKED
    engine.tick(3.5)  # t=6.6: shortcut re-opened
    assert engine.graph.edges[shortcut].status == EdgeStatus.OPEN


def test_invalid_event_targets_are_rejected_and_logged():
    engine = _engine()
    normal = next(e.id for e in engine.graph.edges.values() if not e.is_shortcut)
    not_station = engine.track.start_id
    engine.schedule_event(EventType.SHORTCUT_TOGGLE, 1.0, 2, normal, 5.0)
    engine.schedule_event(EventType.FUEL_STATION, 1.0, 5, not_station, 5.0, {"active": False})
    engine.schedule_event(EventType.ROAD_BLOCKAGE, 1.0, 1, 99999, 5.0)
    engine.tick(1.0)
    assert len(engine.ignored_events) == 3
    assert engine.graph.edges[normal].status == EdgeStatus.OPEN


def test_fuel_station_outages_overlap_and_restore():
    engine = _engine()
    station = next(v.id for v in engine.graph.vertices.values() if v.type == VertexType.FUEL_STATION)
    engine.schedule_event(EventType.FUEL_STATION, 1.0, 5, station, 2.0, {"active": False})
    engine.schedule_event(EventType.FUEL_STATION, 2.0, 5, station, 4.0, {"active": False})
    engine.tick(2.0)
    assert not engine.graph.vertices[station].active
    engine.tick(1.5)  # t=3.5: first outage over, second still active
    assert not engine.graph.vertices[station].active
    engine.tick(3.0)  # t=6.5: both over
    assert engine.graph.vertices[station].active


def test_nitro_booster_expiry_and_cancellation_on_collection():
    engine = _engine()
    pickup = next(v.id for v in engine.graph.vertices.values() if v.type == VertexType.NITRO_PICKUP)
    engine.graph.vertices[pickup].active = False  # already collected earlier
    engine.schedule_event(EventType.NITRO_BOOSTER, 1.0, 6, pickup, 3.0)
    engine.tick(1.0)
    assert engine.graph.vertices[pickup].active
    engine.tick(3.1)
    assert not engine.graph.vertices[pickup].active  # expired uncollected

    engine.schedule_event(EventType.NITRO_BOOSTER, 5.0, 6, pickup, 3.0)
    engine.tick(1.0)
    racer = engine.racers[1]
    racer.current_vertex, racer.nitro_charges = pickup, 0
    racer.edge_progress = 0.0  # arrival at the pickup, not travel on the old road
    engine._consume_vertex_actions(racer)
    assert racer.nitro_charges == 1
    engine.tick(3.5)
    assert engine.scheduler.cancelled_skipped == 1  # pending expiry was cancelled


def test_default_race_uses_all_six_event_families_with_valid_targets():
    seen = set()
    for track in load_tracks():
        engine = RaceEngine(track)
        engine.run()
        for event in engine.scheduler.events.values():
            seen.add(event.type)
            if event.type == EventType.SHORTCUT_TOGGLE:
                assert engine.graph.edges[event.target_id].is_shortcut
    assert {
        EventType.ROAD_BLOCKAGE,
        EventType.SHORTCUT_TOGGLE,
        EventType.OIL_SPILL,
        EventType.SPEED_RESTRICTION,
        EventType.FUEL_STATION,
        EventType.NITRO_BOOSTER,
    } <= seen
