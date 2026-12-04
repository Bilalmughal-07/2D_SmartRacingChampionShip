"""The web API must expose the authoritative engine, planner, algorithms and
scoring (no re-implementation), and the HTTP layer must serve it."""

import json
import threading
import urllib.request

import pytest

from smart_racing.services.route_planner import RoutePlanner
from smart_racing.services.track_loader import load_tracks
from smart_racing.web.api import APIError, GameAPI
from smart_racing.web.server import make_server


@pytest.fixture(scope="module")
def api():
    return GameAPI()


def test_routes_match_the_game_planner_and_react_to_closures(api):
    track = load_tracks()[1]
    expected = RoutePlanner(track, "speed").plan_checkpoints(track.start_id, algorithm="dijkstra")
    data = api.routes(track.id, "speed", "dijkstra")
    assert data["selected"]["path"] == expected["path"]
    assert data["selected"]["weighted_cost"] == round(expected["metrics"]["weighted_cost"], 3)
    assert set(data["presets"]) == {"balanced", "speed", "economy", "safety"}
    closed = data["selected"]["edges"][0]
    rerouted = api.routes(track.id, "speed", "dijkstra", [closed])
    assert closed not in rerouted["selected"]["edges"]
    assert rerouted["selected"]["weighted_cost"] >= data["selected"]["weighted_cost"]


def test_astar_and_dijkstra_agree_on_cost(api):
    for track_id in ("circuit_01", "circuit_02", "circuit_03"):
        d = api.routes(track_id, "balanced", "dijkstra")["selected"]
        a = api.routes(track_id, "balanced", "astar")["selected"]
        assert abs(d["weighted_cost"] - a["weighted_cost"]) < 1e-6


def test_free_exploration_uses_selected_endpoints_and_compares_all_presets(api):
    for track in load_tracks():
        source = track.checkpoint_ids[2]
        destination = track.checkpoint_ids[5]
        data = api.routes(track.id, "balanced", "dijkstra", source=source,
                          destination=destination, mode="explore")
        assert data["mode"] == "explore"
        assert (data["source"], data["destination"]) == (source, destination)
        assert set(data["presets"]) == {"balanced", "speed", "economy", "safety"}
        for name, route in data["presets"].items():
            expected = RoutePlanner(track, name).plan_route(
                source, destination, algorithm="dijkstra", checkpoint_aware=False
            )
            assert route["path"] == expected["path"]
            assert route["path"][0] == source and route["path"][-1] == destination
        assert data["selected"] == data["presets"]["balanced"]


def test_free_exploration_validates_endpoints_and_reacts_to_closures(api):
    track = load_tracks()[0]
    source, destination = track.start_id, track.checkpoint_ids[1]
    baseline = api.routes(track.id, "speed", "astar", source=source,
                          destination=destination, mode="explore")
    edge = baseline["selected"]["edges"][0]
    changed = api.routes(track.id, "speed", "astar", [edge], source=source,
                         destination=destination, mode="explore")
    assert changed["selected"] is None or edge not in changed["selected"]["edges"]
    assert api.routes(track.id, "speed", "astar", source=source,
                      destination=destination, mode="explore")["selected"]["path"] == baseline["selected"]["path"]
    assert api.tracks[track.id].graph().edges[edge].traversable()
    for kwargs in ({"source": -1, "destination": destination, "mode": "explore"},
                   {"source": source, "destination": 9999, "mode": "explore"},
                   {"source": source, "destination": destination, "mode": "invalid"}):
        with pytest.raises(APIError):
            api.routes(track.id, **kwargs)


def test_race_rejects_unreachable_plan(api):
    track = load_tracks()[0]
    with pytest.raises(APIError, match="No valid fuel-feasible race plan"):
        api.start_race(track.id, blocked=[edge.id for edge in track.edges])


def test_free_exploration_race_uses_exact_planned_path_and_one_lap(api):
    for track in load_tracks():
        source, destination = track.checkpoint_ids[2], track.checkpoint_ids[5]
        planned = api.routes(track.id, "balanced", "dijkstra", source=source,
                             destination=destination, mode="explore")["selected"]
        state = api.start_race(track.id, "balanced", "dijkstra", events=False,
                               source=source, destination=destination, mode="explore")
        assert state["mode"] == "explore"
        assert (state["source"], state["destination"]) == (source, destination)
        assert state["player_route"] == planned["path"]
        assert state["laps"] == 1 and state["checkpoints"] == 0
        for _ in range(100):
            state = api.race_state(state["race_id"], 2.0)
            if state["finished"]:
                break
        assert state["finished"] and not any(r["dnf"] for r in state["racers"])
    with pytest.raises(APIError, match="different source and destination"):
        api.start_race("circuit_01", source=3, destination=3, mode="explore")


@pytest.mark.parametrize("track_id,preset,algorithm,blocked", [
    ("circuit_01", "balanced", "dijkstra", [1]),
    ("circuit_02", "economy", "astar", []),
    ("circuit_03", "safety", "bfs", []),
])
def test_live_race_runs_to_a_fair_finish(api, track_id, preset, algorithm, blocked):
    state = api.start_race(track_id, preset, algorithm, blocked)
    assert state["elapsed"] == 0 and len(state["racers"]) == 4
    for _ in range(500):
        state = api.race_state(state["race_id"], 2.0)
        if state["finished"]:
            break
    assert state["finished"]
    assert not any(r["dnf"] for r in state["racers"])  # player gets the same refuel rule as the AI
    assert [r["position"] for r in state["results"]] == [1, 2, 3, 4]
    assert state["edges"][str(blocked[0])] == "Blocked" if blocked else True


def test_race_controls_use_engine_rules(api):
    state = api.start_race("circuit_01")
    api.race_state(state["race_id"], 0.5)
    first = api.race_control(state["race_id"], "nitro")
    assert first["ok"]
    with pytest.raises(APIError):
        api.race_control(state["race_id"], "teleport")


@pytest.mark.parametrize("algorithm", ["dijkstra", "astar", "bfs", "dfs", "prim", "kruskal", "backtracking",
                                       "dp", "greedy", "merge", "quick", "heap", "eventheap"])
def test_lab_traces_come_from_real_implementations(api, algorithm):
    trace = api.lab_trace(algorithm, "circuit_01")
    assert trace["total_steps"] == len(trace["steps"]) > 0
    json.dumps(trace)


def test_lab_dijkstra_trace_final_state_matches_algorithm_result(api):
    trace = api.lab_trace("dijkstra", "circuit_02")
    final = trace["steps"][-1]
    assert trace["result"]["path"][-1] == trace["target"]
    assert trace["target"] in final["visited"]


def test_knapsack_lab_uses_specification_example(api):
    result = api.lab_trace("dp")["result"]
    assert result["dp_value"] == 48 and result["dp_selected"] == ["B", "C"]
    assert result["greedy_value"] == 30 and result["greedy_selected"] == ["A"]


def test_championship_sorts_agree_and_top_k_matches(api):
    for method in ("merge", "quick", "heap"):
        data = api.championship(method, 2)
        assert data["sort_check"]["all_agree"] and data["sort_check"]["top_k_matches_sort"]
        assert data["records"]["total_points"] == sum(row["points"] for row in data["standings"])
        assert len(data["rounds"]) == 3


def test_generated_circuit_is_registered_and_routable(api):
    data = api.generate(6)
    assert data["generation"]["valid"] and not data["generation"]["rejected_example"]["valid"]
    assert api.routes(data["track"]["id"])["selected"] is not None


def test_http_server_serves_static_files_and_api():
    server = make_server("127.0.0.1", 0)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        base = f"http://127.0.0.1:{port}"
        html = urllib.request.urlopen(base + "/").read().decode()
        assert "<main id=\"app\"" in html
        tracks = json.loads(urllib.request.urlopen(base + "/api/tracks").read())
        assert len(tracks["tracks"]) == 3
        exploration = json.loads(urllib.request.urlopen(
            base + "/api/routes?track=circuit_01&mode=explore&source=3&destination=6"
        ).read())
        assert exploration["mode"] == "explore"
        assert exploration["selected"]["path"][0] == 3
        assert exploration["selected"]["path"][-1] == 6
        assert len(exploration["presets"]) == 4
        request = urllib.request.Request(base + "/api/race", data=b"{}", headers={"Content-Type": "application/json"}, method="POST")
        race = json.loads(urllib.request.urlopen(request).read())
        assert race["race_id"].startswith("race-")
        with pytest.raises(urllib.error.HTTPError) as err:
            urllib.request.urlopen(base + "/../pyproject.toml")
        assert err.value.code == 404
        with pytest.raises(urllib.error.HTTPError) as err:
            urllib.request.urlopen(base + "/api/routes?track=nope")
        assert err.value.code == 400
    finally:
        server.shutdown()
        server.server_close()
