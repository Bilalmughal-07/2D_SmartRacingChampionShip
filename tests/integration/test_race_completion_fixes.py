from dataclasses import replace

import pytest

from smart_racing.config import DEFAULT_CONFIG
from smart_racing.model.events import EventType
from smart_racing.model.graph import Edge, Track, Vertex, VertexType
from smart_racing.services.race_engine import RaceEngine
from smart_racing.services.route_planner import RoutePlanner
from smart_racing.services.track_loader import load_tracks
from smart_racing.web.api import APIError, GameAPI


def fuel_track():
    return Track("fuel_probe", "Fuel probe", [
        Vertex(0, 0, 0, VertexType.START),
        Vertex(1, 1, 0, VertexType.FUEL_STATION),
        Vertex(2, 2, 0, VertexType.FINISH),
    ], [Edge(0, 0, 1, 1, 1, 40), Edge(1, 1, 2, 1, 1, 70)], 0, 2, [], laps=1)


def test_feasible_resource_plan_is_executable_above_refuel_threshold():
    track = fuel_track()
    plan = RoutePlanner(track).plan_route(0, 2, checkpoint_aware=False)
    assert plan["resources"]["fuel_feasible"]
    engine = RaceEngine(track, config=replace(DEFAULT_CONFIG, laps=1),
                        route_config={"player_path": plan["path"], "checkpoint_aware": False},
                        events_enabled=False)
    assert all(r.finish_time is not None and not r.dnf for r in engine.run())


def test_refuel_cannot_happen_after_leaving_the_station():
    engine = RaceEngine(fuel_track(), events_enabled=False)
    racer = engine.racers[0]
    racer.current_vertex = 1
    racer.current_path = [1, 2]
    racer.edge_progress = 0.5
    racer.fuel = 24
    engine.tick()
    assert racer.fuel <= 24
    assert not any(e.startswith("refuel+") for e in racer.decision_log)
    assert not engine.request_refuel()


def test_cost_change_replans_the_player_route_before_entering_the_road():
    track = load_tracks()[0]
    plan = RoutePlanner(track).plan_checkpoints(track.start_id, include_resources=False)
    engine = RaceEngine(track, route_config={"player_path": plan["path"]}, events_enabled=False)
    engine.schedule_event(EventType.SPEED_RESTRICTION, 0, 4, plan["metrics"]["edge_ids"][0],
                          15, {"speed_cap": 0.001})
    engine.tick()
    fresh = engine.planner.plan_checkpoints(track.start_id, include_resources=False)
    assert engine.player_route == fresh["path"]


def test_time_limit_finalizes_every_racer_and_checkpoint_count_is_exact():
    track = load_tracks()[0]
    engine = RaceEngine(track, config=replace(DEFAULT_CONFIG, race_time_limit=0.01), events_enabled=False)
    engine.tick()
    assert engine.state.finished and all(r.dnf for r in engine.results())
    engine = RaceEngine(track, events_enabled=False)
    assert all(r.completed_checkpoints == 20 for r in engine.run())


def test_api_rejects_infeasible_and_stale_selected_paths():
    track = load_tracks()[0]
    for edge in track.edges:
        edge.fuel_cost = 200
    api = GameAPI([track])
    with pytest.raises(APIError, match="[Ff]uel"):
        api.start_race(track.id)
    api = GameAPI()
    with pytest.raises(APIError, match="[Rr]oute|[Pp]ath"):
        api.start_race(player_path=[0, 9999])
    assert not api.races


def test_api_preserves_selected_route_b_and_free_exploration_endpoints():
    api = GameAPI()
    track = api.tracks[api.base_ids[0]]
    plan = RoutePlanner(track, "safety").plan_checkpoints(track.start_id)
    state = api.start_race(track.id, "safety", player_path=plan["path"], events=False)
    assert state["player_route"] == plan["path"] and state["preset"] == "safety"
    source, destination = 11, 5
    plan = RoutePlanner(track).plan_route(source, destination, checkpoint_aware=False)
    state = api.start_race(track.id, source=source, destination=destination,
                           checkpoint_aware=False, player_path=plan["path"], events=False)
    assert state["laps"] == 1
    assert state["player_route"] == plan["path"]
    for _ in range(100):
        state = api.race_state(state["race_id"], 2)
        if state["finished"]:
            break
    assert state["finished"] and all(not r["dnf"] for r in state["results"])


def test_web_championship_records_only_played_rounds_once_and_persists(tmp_path):
    state_path = tmp_path / "season.json"
    api = GameAPI(state_path=state_path)
    season = api.championship()
    assert season["completed_rounds"] == 0
    assert all(r["points"] == 0 for r in season["standings"])
    api.start_championship()
    for track_id in api.base_ids:
        state = api.start_race(track_id, race_mode="championship", events=False)
        for _ in range(200):
            state = api.race_state(state["race_id"], 2)
            if state["finished"]:
                break
        assert state["finished"]
        before = api.championship()
        api.race_state(state["race_id"], 2)
        assert api.championship()["records"]["total_points"] == before["records"]["total_points"]
    assert api.championship()["status"] == "COMPLETED"
    assert GameAPI(state_path=state_path).championship()["completed_rounds"] == 3


def test_race_start_checks_the_whole_race_and_a_stale_closed_road():
    api = GameAPI()
    # This BFS route is affordable once but cannot refuel over a second lap.
    once = api.start_race("circuit_03", algorithm="bfs", laps=1, events=False)
    assert once["laps"] == 1
    with pytest.raises(APIError, match="Fuel feasibility"):
        api.start_race("circuit_03", algorithm="bfs", laps=2)
    track = api.tracks["circuit_01"]
    report = RoutePlanner(track).plan_checkpoints(track.start_id)
    with pytest.raises(APIError, match="blocked|valid|Fuel"):
        api.start_race(track.id, player_path=report["path"], blocked=[report["metrics"]["edge_ids"][0]])


def test_nitro_expiring_mid_tick_charges_only_the_boosted_portion():
    track = Track("boost", "Boost", [Vertex(0, 0, 0, VertexType.START),
                  Vertex(1, 10, 0, VertexType.FINISH)], [Edge(0, 0, 1, 10, 10, 10)], 0, 1, [])
    engine = RaceEngine(track, route_config={"checkpoint_aware": False}, events_enabled=False)
    player = engine.racers[0]
    player.current_path, player.edge_progress = [0, 1], 0.1
    player.active_nitro, player.nitro_remaining = True, 0.5
    engine.tick(1.0)
    assert player.edge_progress == pytest.approx(0.225)
    assert player.fuel == pytest.approx(98.0)
    assert not player.active_nitro
