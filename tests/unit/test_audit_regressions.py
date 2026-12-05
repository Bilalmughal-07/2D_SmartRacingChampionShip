import copy
import itertools
import random
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from smart_racing.algorithms.dfs import dfs
from smart_racing.algorithms.dynamic_programming import refuel_dp
from smart_racing.model.graph import Edge, Graph, Vertex, VertexType
from smart_racing.services.route_planner import RoutePlanner
from smart_racing.services.track_loader import load_tracks
from smart_racing.services.track_validator import TrackValidator


@pytest.mark.parametrize("algorithm", ["dijkstra", "astar"])
def test_zero_weight_cycle_terminates_with_a_simple_optimal_path(algorithm):
    # A subprocess bounds the failure: a parent cycle used to hang reconstruction.
    code = f'''from smart_racing.algorithms.{algorithm} import {algorithm}
from smart_racing.model.graph import Edge, Graph, Vertex
g = Graph([Vertex(i, i, 0) for i in range(4)], [
    Edge(0, 2, 0, 0, 0, 0), Edge(1, 0, 1, 0, 0, 0), Edge(2, 1, 3, 1, 1, 1)])
r = {algorithm}(g, 2, 3)
assert r.path == [2, 0, 1, 3] and r.cost == 1
assert {algorithm}(g, 2, 2).path == [2]
'''
    src_dir = str(Path(__file__).resolve().parents[2] / "src")
    env = {**__import__("os").environ, "PYTHONPATH": src_dir}
    subprocess.run([sys.executable, "-c", code], check=True, timeout=5, env=env)


def test_dfs_detects_directed_parent_cycle():
    graph = Graph([Vertex(0, 0, 0), Vertex(1, 1, 0)], [
        Edge(0, 0, 1, 1, 1, 1, directed=True),
        Edge(1, 1, 0, 1, 1, 1, directed=True),
    ])
    assert dfs(graph, 0).details["cycle_edges"]


def test_arcade_lab_uses_the_planners_admissible_heuristic():
    from smart_racing.arcade_ui.lab_view import AlgorithmLabView

    track = load_tracks()[0]
    view = SimpleNamespace(
        source_id=0, target_id=3, track=track, preset="balanced",
        _trace_steps=AlgorithmLabView._trace_steps,
        _graph_explanation=AlgorithmLabView._graph_explanation,
    )
    actual, _ = AlgorithmLabView._run_graph_algorithm(view, "A*", track.graph())
    expected = RoutePlanner(track).plan_leg(0, 3)
    assert actual.cost == pytest.approx(expected.cost)


def test_planning_closures_do_not_mutate_the_authoritative_track():
    track = load_tracks()[0]
    before = copy.deepcopy(track.edges)
    planner = RoutePlanner(track)
    planner.graph.set_edge_status(track.edges[0].id, "Blocked")
    assert track.edges == before


def test_validator_reports_dangling_edges_and_checkpoint_order_errors():
    track = load_tracks()[0]
    track.edges[0].to_id = 9999
    report = TrackValidator().validate(track)
    assert not report.valid and any("dangling" in e for e in report.errors)
    track = load_tracks()[0]
    for vertex in track.vertices:
        if vertex.type == VertexType.CHECKPOINT:
            vertex.checkpoint_order = 1
    assert not TrackValidator().validate(track).valid


def test_validator_rejects_a_tree_with_shortcut_and_dead_end_labels():
    track = load_tracks()[0]
    # Retain a spanning tree, preserving all service vertices and checkpoint IDs.
    graph, seen, edges, todo = track.graph(), {track.start_id}, [], [track.start_id]
    while todo:
        for target, edge in graph.neighbors(todo.pop()):
            if target not in seen:
                seen.add(target)
                edges.append(edge)
                todo.append(target)
    track.edges = edges
    for edge in track.edges[:2]:
        edge.is_shortcut = True
    report = TrackValidator().validate(track)
    assert not report.valid and any("cycle" in e for e in report.errors)


def test_refuel_sliding_window_dp_matches_exhaustive_legal_purchases():
    rng = random.Random(147)
    for _ in range(50):
        capacity, cap, initial = 6, 3, rng.randrange(7)
        demands = [rng.randrange(5) for _ in range(4)]
        stops = [{"available": bool(rng.randrange(2))} for _ in demands]
        optimum = float("inf")
        for purchases in itertools.product(range(cap + 1), repeat=len(demands)):
            fuel, time = initial, 0
            for stop, demand, buy in zip(stops, demands, purchases):
                if (buy and not stop["available"]) or fuel + buy > capacity or fuel + buy < demand:
                    break
                fuel += buy - demand
                time += 3 if buy else 0
            else:
                optimum = min(optimum, time)
        result = refuel_dp(stops, demands, capacity, initial, cap)
        assert result.value == optimum
        assert result.feasible == (optimum != float("inf"))
