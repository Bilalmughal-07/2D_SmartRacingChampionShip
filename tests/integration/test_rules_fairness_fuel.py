"""Race-rule regressions: player/AI parity, fuel pressure, DNF recovery,
static obstacles and graph-aware backtracking placement."""

from smart_racing.algorithms.backtracking import (
    hop_distances,
    place_obstacles_backtracking,
    place_services_backtracking,
)
from smart_racing.model.graph import EdgeStatus, Graph
from smart_racing.services.race_engine import RaceEngine
from smart_racing.services.track_loader import OBSTACLES_PER_TRACK, load_tracks


def test_full_throttle_player_is_not_faster_than_normal_ai():
    track = load_tracks()[0]
    engine = RaceEngine(track, events_enabled=False)
    engine.set_player_input(1.0, 0.0)
    player = engine.racers[0]
    # Same edge, same tick: compare progress made by player and an AI racer.
    for racer in engine.racers[:2]:
        racer.nitro_charges = 0
    engine.tick()
    ai = engine.racers[1]
    assert player.edge_progress <= ai.edge_progress + 1e-9


def test_fuel_is_decisive_and_all_racers_finish_on_every_circuit():
    for track in load_tracks():
        engine = RaceEngine(track)
        results = engine.run()
        assert all(not r.dnf and r.finish_time is not None for r in results), track.id
        # Every racer burns at least 75 % of a tank in a 2-lap race ...
        assert all(r.fuel_used >= 0.75 * engine.config.max_fuel for r in results), track.id
        refuelled = [any(e.startswith("refuel") for e in racer.decision_log) for racer in engine.racers]
        # ... at least half of the field has to stop for fuel ...
        assert sum(refuelled) >= len(engine.racers) / 2, track.id
        # ... and anyone who skips refuelling finishes nearly empty.
        for racer, stopped in zip(engine.racers, refuelled):
            if not stopped:
                assert racer.fuel < 0.25 * engine.config.max_fuel, (track.id, racer.id)


def test_stuck_racer_is_marked_dnf_instead_of_looping():
    track = load_tracks()[0]
    engine = RaceEngine(track, events_enabled=False)
    start = track.start_id
    for _target, edge in engine.graph.neighbors(start, include_blocked=True):
        engine.graph.set_edge_status(edge.id, EdgeStatus.BLOCKED)
    for _ in range(int((engine.STALL_NO_ROUTE + 1) / engine.config.fixed_timestep)):
        engine.tick()
    assert all(racer.dnf for racer in engine.racers)
    assert any("DNF" in line for line in engine.state.event_log)
    # Elapsed time keeps counting while stalled (documented recovery rule).
    assert all(racer.total_time >= engine.STALL_NO_ROUTE for racer in engine.racers)


def test_out_of_fuel_away_from_station_is_dnf():
    track = load_tracks()[1]
    engine = RaceEngine(track, events_enabled=False)
    for racer in engine.racers:
        racer.fuel = 0.0
    for _ in range(int((engine.STALL_LOW_FUEL + 1) / engine.config.fixed_timestep)):
        engine.tick()
    assert all(racer.dnf for racer in engine.racers)


def test_each_circuit_has_spaced_static_obstacles_off_start_finish():
    for track in load_tracks():
        obstacles = [e for e in track.edges if e.obstacle_penalty > 0]
        assert len(obstacles) == OBSTACLES_PER_TRACK
        assert not any(e.is_shortcut for e in obstacles)
        assert not any({e.from_id, e.to_id} & {track.start_id, track.finish_id} for e in obstacles)
        graph = track.graph()
        hops = hop_distances(graph, {v for e in obstacles for v in (e.from_id, e.to_id)})
        for i, a in enumerate(obstacles):
            for b in obstacles[i + 1:]:
                gap = min(hops[x][y] for x in (a.from_id, a.to_id) for y in (b.from_id, b.to_id))
                assert gap >= 2


def test_service_backtracking_uses_road_hops_when_graph_given():
    track = load_tracks()[0]
    graph: Graph = track.graph()
    result = place_services_backtracking(sorted(graph.vertices), set(track.checkpoint_ids), required=3, min_gap=3, graph=graph)
    assert result.valid and result.details["metric"] == "road hops"
    hops = hop_distances(graph, result.placements)
    for i, a in enumerate(result.placements):
        for b in result.placements[i + 1:]:
            assert hops[a][b] >= 3
    impossible = place_obstacles_backtracking(graph, required=50, forbidden_vertices=set())
    assert not impossible.valid and impossible.pruned_states > 0


def test_fixed_route_ai_refuels_ahead_not_behind():
    track = load_tracks()[1]
    engine = RaceEngine(track, events_enabled=False)
    engine.run()
    navigator = engine.racers[1]
    refuels = sum(entry.startswith("refuel") for entry in navigator.decision_log)
    assert 1 <= refuels <= 4
    assert not navigator.dnf
