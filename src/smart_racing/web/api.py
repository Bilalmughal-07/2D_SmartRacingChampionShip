"""JSON API behind the web frontend.

Every value returned here comes from the same planner, race engine,
algorithms and scoring code that the Arcade game uses - the web screens are
another view of the authoritative implementation, not a re-implementation.
`GameAPI` has no HTTP code so it can be unit-tested directly.
"""

from __future__ import annotations

import copy
import itertools
import json
import math
import threading
from dataclasses import replace
from pathlib import Path
from time import perf_counter

from smart_racing.algorithms.astar import astar
from smart_racing.algorithms.backtracking import place_services_backtracking
from smart_racing.algorithms.bfs import bfs
from smart_racing.algorithms.common import TraceCollector
from smart_racing.algorithms.dfs import dfs
from smart_racing.algorithms.dijkstra import dijkstra
from smart_racing.algorithms.dynamic_programming import knapsack_01
from smart_racing.algorithms.greedy import greedy_knapsack
from smart_racing.algorithms.mst import kruskal_mst, prim_mst
from smart_racing.algorithms.sorting import heap_sort, merge_sort, quick_sort, top_k
from smart_racing.config import DEFAULT_CONFIG
from smart_racing.model.events import Event, EventType
from smart_racing.model.graph import EdgeStatus, Track, VertexType
from smart_racing.model.race import ChampionshipEntry
from smart_racing.services.event_scheduler import EventScheduler
from smart_racing.services.race_engine import RaceEngine
from smart_racing.services.race_route_validation import validate_planned_route
from smart_racing.services.route_planner import ALGORITHM_COMPLEXITY, CostModel, RoutePlanner
from smart_racing.services.scoring import POINTS, championship_key, record_results
from smart_racing.services.track_generator import generate_track, rejected_example
from smart_racing.services.track_loader import load_tracks

_PSEUDOCODE = {
    "dijkstra": "d[start] <- 0; other distances <- inf\nheap <- [(0,start)]\nwhile heap:\n  extract (distance,u); skip stale\n  for open u->v:\n    if d[u]+cost(u,v) < d[v]:\n      update d[v], parent[v]; push\nreconstruct target by parents",
    "astar": "g[start] <- 0; heap key <- g+h\nextract minimum f; discard stale g\nrelax open neighbours on strict g improvement\npush (g[v]+h(v),g[v],v)\nreconstruct target",
    "bfs": "queue <- [start]; mark start\nwhile queue:\n  pop u\n  for each open road u->v:\n    if v unseen:\n      mark v; parent[v] <- u; enqueue v\nreconstruct target by parents",
    "dfs": "push start with next-neighbour cursor\nwhile stack:\n  inspect one outgoing edge\n  unseen child: record parent, push\n  active ancestor: record cycle\n  no neighbours left: finish, pop\nrun component and dead-end passes",
    "dp": "dp[0,b] <- 0\nfor each item i, budget b:\n  dp[i,b] <- max(exclude i,\n    benefit[i] + dp[i-1, b-cost[i]])\nbacktrack selections",
    "greedy": "take zero-cost positive-benefit items\nsort by descending benefit/cost\nfor item in order:\n  take if it fits remaining budget",
    "backtracking": "search(candidateIndex, chosen):\n  if enough chosen: succeed\n  if remaining insufficient: prune\n  for each compatible candidate:\n    choose; recurse; undo on failure",
    "kruskal": "sort edges by weight\nfor edge (u,v):\n  if find(u) != find(v):\n    accept edge; union components",
    "prim": "tree <- {start}\nheap <- edges from start\nwhile heap:\n  extract min-weight edge to new vertex\n  add vertex to tree; push its edges",
    "merge": "split list in halves\nrecursively sort both\nmerge by taking smaller key\nprefer left on equal (stable)",
    "quick": "choose pivot (seeded random)\npartition into < pivot, == pivot, > pivot\nrecurse on smaller side; iterate larger",
    "heap": "bottom-up max-heapify\nfor end from n-1 down to 1:\n  swap root with end\n  shrink heap; sift root down",
    "eventheap": "push: append; sift up until parent <= child\npop: replace root with last; sift down\nkey: (triggerTime, priority, sequence)\ncancel: mark ID; skip when popped",
}

RACER_NAMES = {1: "Player", 2: "Navigator", 3: "Shortcut", 4: "Distance"}
STRATEGY_LABEL = {"human": "Player", "fixed_route": "Fixed route", "shortcut": "Shortcut-first", "min_distance": "Min distance"}
ALGORITHMS = {"dijkstra": "Dijkstra", "astar": "A*", "bfs": "BFS", "dfs": "DFS"}
MAX_ADVANCE_SECONDS = 2.0


class APIError(ValueError):
    """Bad request (unknown id, bad parameter)."""


def _r(value, digits=2):
    if value is None:
        return None
    if isinstance(value, float):
        if math.isinf(value):
            return None
        return round(value, digits)
    return value


# ---------------------------------------------------------------- tracks --
def track_payload(track: Track) -> dict:
    graph = track.graph()
    return {
        "id": track.id,
        "name": track.name,
        "description": track.description,
        "theme": track.theme,
        "start": track.start_id,
        "finish": track.finish_id,
        "checkpoints": list(track.checkpoint_ids),
        "laps": track.laps,
        "vertices": [
            {"id": v.id, "x": v.x, "y": v.y, "type": v.type.value, "order": v.checkpoint_order, "active": v.active}
            for v in track.vertices
        ],
        "edges": [
            {
                "id": e.id, "from": e.from_id, "to": e.to_id, "distance": e.distance,
                "difficulty": e.difficulty, "fuel": _r(e.effective_fuel()), "time": _r(e.effective_time()),
                "shortcut": e.is_shortcut, "directed": e.directed, "obstacle": e.obstacle_penalty,
                "status": e.status.value,
            }
            for e in track.edges
        ],
        "stats": {"vertices": len(graph.vertices), "edges": len(graph.edges)},
    }


def _counters(counters) -> dict:
    if counters is None:
        return {}
    if hasattr(counters, "__dict__"):
        return dict(counters.__dict__)
    return dict(counters)


def _dp(result) -> dict | None:
    if result is None:
        return None
    selected = result.selected
    return {
        "value": _r(result.value), "feasible": result.feasible, "states": result.states,
        "selected": [s.get("id", s) if isinstance(s, dict) else s for s in selected],
    }


def route_payload(report: dict | None, planner: RoutePlanner, algorithm: str) -> dict | None:
    if not report:
        return None
    metrics = report["metrics"]
    resources = report.get("resources") or {}
    fuel = resources.get("fuel")
    nitro = resources.get("nitro") or {}
    return {
        "preset": report.get("preset"),
        "algorithm": ALGORITHMS.get(algorithm, algorithm),
        "path": report["path"],
        "edges": metrics["edge_ids"],
        "valid": metrics["valid"],
        "distance": _r(metrics["distance"]),
        "time": _r(metrics["travel_time"]),
        "fuel": _r(metrics["fuel"]),
        "risk": _r(metrics["risk"]),
        "difficulty": _r(sum(planner.graph.edges[e].effective_difficulty() for e in metrics["edge_ids"]) / max(1, len(metrics["edge_ids"]))),
        "obstacles": sum(1 for e in metrics["edge_ids"] if planner.graph.edges[e].obstacle_penalty > 0),
        "weighted_cost": _r(metrics["weighted_cost"], 3),
        "optimizes_weighted_cost": algorithm in {"dijkstra", "astar"},
        "counters": _counters(report.get("counters")),
        "elapsed_ms": _r(report.get("elapsed_ms"), 3),
        "complexity": ALGORITHM_COMPLEXITY.get(ALGORITHMS.get(algorithm, algorithm), ""),
        "resources": {
            "fuel_feasible": resources.get("fuel_feasible"),
            "stops": resources.get("required_refuelling_stops", []),
            "fuel_dp_states": getattr(fuel, "states", None),
            "fuel_scale": resources.get("fuel_scale"),
            "nitro_budget": nitro.get("budget"),
            "nitro_items": [i["id"] for i in nitro.get("items", [])],
            "nitro_dp": _dp(nitro.get("dp")),
            "nitro_greedy": _dp(nitro.get("greedy")),
        },
    }


class GameAPI:
    def __init__(self, tracks: list[Track] | None = None, state_path: Path | None = None):
        self.lock = threading.RLock()
        self.tracks: dict[str, Track] = {t.id: t for t in (tracks or load_tracks())}
        self.base_ids = list(self.tracks)
        self.generation: dict[str, dict] = {}
        self.races: dict[str, dict] = {}
        self._race_ids = itertools.count(1)
        self.state_path = Path(state_path) if state_path else None
        self._championship = self._empty_championship()
        if self.state_path and self.state_path.exists():
            try:
                data = json.loads(self.state_path.read_text(encoding="utf-8"))
                if data.get("track_ids") == self.base_ids:
                    data["entries"] = [ChampionshipEntry(**e) for e in data["entries"]]
                    for race in data["per_race"]:
                        race["positions"] = {int(k): v for k, v in race["positions"].items()}
                    data["active_race"] = None  # restart an unfinished round after a server restart
                    self._championship = data
            except (OSError, ValueError, TypeError, KeyError):
                self._championship = self._empty_championship()

    # -- helpers -----------------------------------------------------------
    def _track(self, track_id: str | None) -> Track:
        track_id = track_id or self.base_ids[0]
        if track_id not in self.tracks:
            raise APIError(f"unknown track {track_id!r}")
        return self.tracks[track_id]

    @staticmethod
    def _algorithm(name: str | None) -> str:
        key = (name or "dijkstra").lower().replace("*", "star").replace("a star", "astar")
        if key not in ALGORITHMS:
            raise APIError(f"algorithm must be one of {sorted(ALGORITHMS)}")
        return key

    @staticmethod
    def _preset(name: str | None) -> str:
        key = (name or "balanced").lower()
        if key not in CostModel.PRESETS:
            raise APIError(f"preset must be one of {sorted(CostModel.PRESETS)}")
        return key

    # -- tracks --------------------------------------------------------------
    def list_tracks(self) -> dict:
        with self.lock:
            return {"tracks": [track_payload(self.tracks[i]) for i in self.tracks]}

    def generate(self, seed: int) -> dict:
        with self.lock:
            report = generate_track(int(seed))
            if not report.valid:
                return {"valid": False, "attempts": report.attempts}
            track = report.track
            self.tracks[track.id] = track
            info = {
                "valid": True,
                "attempts": report.attempts,
                "candidate_roads": len(report.candidate_edges),
                "mst_edges": [list(e[:2]) for e in report.mst_edges],
                "service_placement": report.service_placement,
                "obstacle_placement": report.obstacle_placement,
                "rejected_example": rejected_example(track),
            }
            self.generation[track.id] = info
            return {"track": track_payload(track), "generation": info}

    # -- routes (Track Explorer) -------------------------------------------------
    def routes(self, track_id=None, preset=None, algorithm=None, blocked=()) -> dict:
        with self.lock:
            track = self._track(track_id)
            preset, algorithm = self._preset(preset), self._algorithm(algorithm)
            blocked = [int(b) for b in blocked]

            def planner_for(name):
                planner = RoutePlanner(track, name)
                for edge_id in blocked:
                    if edge_id in planner.graph.edges:
                        planner.graph.set_edge_status(edge_id, EdgeStatus.BLOCKED)
                return planner

            planner = planner_for(preset)
            def race_report(current):
                report = current.plan_checkpoints(track.start_id, algorithm=algorithm, include_resources=False)
                if report:
                    report["resources"] = current.resource_plan(
                        report["path"], continuation_paths=[report["path"]] * (track.laps - 1)
                    )
                return route_payload(report, current, algorithm)

            selected = race_report(planner)
            presets = {}
            for name in CostModel.PRESETS:
                other = planner_for(name)
                presets[name] = race_report(other)
            alternative = next(
                (r for name, r in presets.items() if name != preset and r and selected and r["path"] != selected["path"]),
                None,
            )
            return {
                "track": track.id, "preset": preset, "algorithm": ALGORITHMS[algorithm], "blocked": blocked,
                "selected": selected, "alternative": alternative, "presets": presets,
                "reachable": selected is not None,
            }

    # -- free exploration (single source → destination, no checkpoints) ----------------
    def free_route(self, track_id=None, source=None, destination=None, preset=None, algorithm=None, blocked=()) -> dict:
        with self.lock:
            track = self._track(track_id)
            preset, algorithm = self._preset(preset), self._algorithm(algorithm)
            blocked = [int(b) for b in blocked]
            src = int(source) if source is not None else track.start_id
            dst = int(destination) if destination is not None else track.finish_id
            if src not in {v.id for v in track.vertices}:
                raise APIError(f"source vertex {src} not on this circuit")
            if dst not in {v.id for v in track.vertices}:
                raise APIError(f"destination vertex {dst} not on this circuit")

            def planner_for(name):
                planner = RoutePlanner(track, name)
                for edge_id in blocked:
                    if edge_id in planner.graph.edges:
                        planner.graph.set_edge_status(edge_id, EdgeStatus.BLOCKED)
                return planner

            planner = planner_for(preset)
            selected = route_payload(
                planner.plan_route(src, dst, algorithm=algorithm, checkpoint_aware=False),
                planner, algorithm,
            )
            presets = {}
            for name in CostModel.PRESETS:
                other = planner_for(name)
                presets[name] = route_payload(
                    other.plan_route(src, dst, algorithm=algorithm, checkpoint_aware=False),
                    other, algorithm,
                )
            return {
                "track": track.id, "preset": preset, "algorithm": ALGORITHMS[algorithm],
                "blocked": blocked, "source": src, "destination": dst,
                "selected": selected, "presets": presets,
                "reachable": selected is not None,
            }

    # -- races (Racing screen) -------------------------------------------------------
    def start_race(self, track_id=None, preset=None, algorithm=None, blocked=(), events=True,
                   *, player_path=None, source=None, destination=None, checkpoint_aware=True,
                   laps=None, race_mode="quick") -> dict:
        with self.lock:
            track = self._track(track_id)
            preset, algorithm = self._preset(preset), self._algorithm(algorithm)
            if race_mode not in {"quick", "championship"}:
                raise APIError("race_mode must be quick or championship")
            if race_mode == "championship":
                season = self._championship
                index = len(season["per_race"])
                if season["status"] != "ACTIVE" or index >= len(self.base_ids):
                    raise APIError("Start a championship before planning an official race")
                if track.id != self.base_ids[index] or not checkpoint_aware:
                    raise APIError("Championship must follow the scheduled circuit and all checkpoints")
                if season.get("active_race"):
                    raise APIError("The current championship round is already running")
            source = track.start_id if source is None else int(source)
            destination = track.finish_id if destination is None else int(destination)
            laps = int(laps if laps is not None else track.laps) if checkpoint_aware else 1
            if laps not in (1, 2, 3, 5):
                raise APIError("laps must be 1, 2, 3 or 5")
            planner = RoutePlanner(track, preset)
            for edge_id in blocked:
                if int(edge_id) not in planner.graph.edges:
                    raise APIError(f"unknown blocked road {edge_id}")
                planner.graph.set_edge_status(int(edge_id), EdgeStatus.BLOCKED)
            if source not in planner.graph.vertices or destination not in planner.graph.vertices:
                raise APIError("Route source/destination is not on this circuit")
            if player_path is not None:
                path = [int(v) for v in player_path]
                if any(v not in planner.graph.vertices for v in path):
                    raise APIError("Route path contains a vertex outside the circuit")
                plan = {"path": path, "metrics": planner.path_metrics(path), "resources": {}}
            else:
                plan = planner.plan_route(source, destination, algorithm, bool(checkpoint_aware))
            if plan:
                plan["resources"] = planner.resource_plan(plan["path"], continuation_paths=[plan["path"]] * (laps - 1))
            validation = validate_planned_route(
                track, planner.graph, plan, route_revision=0, graph_revision=0,
                source_id=source, destination_id=destination, resource_accepted=True,
                checkpoint_aware=bool(checkpoint_aware),
            )
            if not validation["valid"]:
                raise APIError("Race blocked: " + " ".join(validation["errors"]))
            config = {
                "preset": preset, "strategy": preset, "algorithm": ALGORITHMS[algorithm],
                "player_path": plan["path"], "blocked_edges": [int(b) for b in blocked],
                "source": source, "destination": destination, "checkpoint_aware": bool(checkpoint_aware),
                "race_mode": race_mode,
            }
            engine = RaceEngine(copy.deepcopy(track), config=replace(DEFAULT_CONFIG, laps=laps),
                                route_config=config, events_enabled=bool(events))
            race_id = f"race-{next(self._race_ids)}"
            self.races[race_id] = {"engine": engine, "preset": preset, "algorithm": ALGORITHMS[algorithm]}
            if race_mode == "championship":
                self._championship["active_race"] = race_id
                self._save_championship()
            return self.race_state(race_id, 0)

    def race_state(self, race_id: str, advance: float = 0.0) -> dict:
        with self.lock:
            if race_id not in self.races:
                raise APIError(f"unknown race {race_id!r}")
            session = self.races[race_id]
            engine: RaceEngine = session["engine"]
            advance = max(0.0, min(MAX_ADVANCE_SECONDS, float(advance)))
            for _ in range(int(round(advance / engine.config.fixed_timestep))):
                if engine.state.finished:
                    break
                engine.tick()
            if engine.state.finished and engine.route_config.get("race_mode") == "championship":
                self._record_championship_result(race_id, engine)
            return self._race_payload(race_id, session)

    def race_control(self, race_id: str, action: str, value=None) -> dict:
        with self.lock:
            if race_id not in self.races:
                raise APIError(f"unknown race {race_id!r}")
            engine: RaceEngine = self.races[race_id]["engine"]
            if action == "nitro":
                ok = engine.activate_nitro(1)
            elif action == "sprint":
                ok = engine.activate_sprint(1)
            elif action == "refuel":
                ok = engine.request_refuel()
            elif action == "throttle":
                engine.set_player_input(float(value if value is not None else 1.0), 0.0)
                ok = True
            elif action == "end":
                engine.end_race("dnf_player_ended_race")
                ok = True
            else:
                raise APIError("action must be nitro, sprint, refuel, throttle or end")
            return {"ok": bool(ok), **self.race_state(race_id, 0)}

    def _racer_xy(self, engine: RaceEngine, racer) -> tuple[float, float]:
        if racer.current_path and racer.edge_progress > 0 and racer.current_edge_index + 1 < len(racer.current_path):
            a = engine.graph.vertices[racer.current_path[racer.current_edge_index]]
            b = engine.graph.vertices[racer.current_path[racer.current_edge_index + 1]]
            t = max(0.0, min(1.0, racer.edge_progress))
            return a.x + (b.x - a.x) * t, a.y + (b.y - a.y) * t
        v = engine.graph.vertices[racer.current_vertex]
        return v.x, v.y

    def _speed(self, engine: RaceEngine, racer) -> int:
        if racer.finished or racer.dnf or racer.waiting > 0 or racer.edge_progress <= 0 or len(racer.current_path) < 2:
            return 0
        edge = engine.graph.edge_between(racer.current_path[racer.current_edge_index], racer.current_path[racer.current_edge_index + 1])
        if edge is None or edge.effective_time() <= 0:
            return 0
        multiplier = (engine.config.nitro_speed_multiplier if racer.active_nitro else 1.0) * (
            engine.config.sprint_speed_multiplier if racer.sprint_active else 1.0
        )
        # Road units per second scaled to a km/h-like display value.
        return int(round(edge.distance / edge.effective_time() * multiplier * 36))

    EVENT_TEXT = {
        "road_blockage": ("Road closed", "red"), "road_reopen": ("Road reopened", "green"),
        "shortcut_toggle": ("Shortcut toggled", "gold"), "oil_spill": ("Oil spill", "red"),
        "speed_restriction": ("Speed restriction", "red"), "effect_expire": ("Hazard cleared", "cyan"),
        "fuel_station": ("Fuel station closed", "red"), "fuel_station_restore": ("Fuel station reopened", "green"),
        "nitro_booster": ("Nitro booster active", "gold"), "nitro_expire": ("Nitro booster expired", "cyan"),
    }

    def _event_text(self, engine: RaceEngine, line: str) -> dict:
        """Turn an engine log line into readable text with road/vertex names."""
        import re

        track = engine.track
        match = re.match(r"t=([\d.]+): (\w+) target=(\d+)", line)
        if not match:
            kind = "red" if ("DNF" in line or "ignored" in line) else "cyan"
            return {"text": line, "kind": kind}
        time, name, target = match.group(1), match.group(2), int(match.group(3))
        label, kind = self.EVENT_TEXT.get(name, (name.replace("_", " "), "cyan"))
        if name in ("fuel_station", "fuel_station_restore", "nitro_booster", "nitro_expire"):
            where = self._label(track, target)
        else:
            edge = engine.graph.edges.get(target)
            where = f"{self._label(track, edge.from_id)}-{self._label(track, edge.to_id)}" if edge else f"E{target}"
        return {"text": f"{time}s · {label}: {where}", "kind": kind}

    def _race_payload(self, race_id: str, session: dict) -> dict:
        engine: RaceEngine = session["engine"]
        track = engine.track
        n_cp = len(track.checkpoint_ids)
        laps = engine.config.laps
        order = sorted(
            engine.racers,
            key=lambda r: (
                r.dnf, not r.finished, -r.lap, -r.next_checkpoint, -r.edge_progress,
                r.total_time if r.finished else 0.0, r.id,
            ),
        )
        leader_time = order[0].total_time if order and order[0].finished else None
        racers = []
        for position, r in enumerate(order, 1):
            x, y = self._racer_xy(engine, r)
            gap = None
            if r.finished and leader_time is not None and position > 1:
                gap = _r(r.total_time - leader_time, 1)
            racers.append({
                "id": r.id, "name": RACER_NAMES.get(r.id, r.name), "human": r.is_human,
                "strategy": STRATEGY_LABEL.get(r.strategy_type.value, r.strategy_type.value),
                "position": position, "x": _r(x, 1), "y": _r(y, 1),
                "lap": min(r.lap + 1, laps), "laps_done": r.lap, "checkpoint": min(r.next_checkpoint, n_cp),
                "fuel": _r(r.fuel, 1), "nitro": r.nitro_charges, "nitro_active": r.active_nitro,
                "sprint_active": r.sprint_active, "sprint_ready": (not r.sprint_active and r.sprint_cooldown <= 0),
                "finished": r.finished, "dnf": r.dnf, "time": _r(r.total_time, 1), "gap": gap,
                "best_lap": _r(r.fastest_lap, 2), "speed": self._speed(engine, r), "refuelling": r.waiting > 0,
                "fuel_used": _r(r.fuel_used, 1),
            })
        events = [self._event_text(engine, line) for line in engine.state.event_log[-6:]]
        payload = {
            "race_id": race_id, "track": track.id, "track_name": track.name,
            "mode": engine.route_config.get("race_mode", "quick"),
            "preset": session["preset"], "algorithm": session["algorithm"],
            "elapsed": _r(engine.state.elapsed, 1), "finished": engine.state.finished,
            "laps": laps, "checkpoints": n_cp, "max_fuel": engine.config.max_fuel, "max_nitro": engine.config.max_nitro,
            "racers": racers, "events": events,
            "edges": {str(e.id): e.status.value for e in engine.graph.edges.values()},
            # Active temporary hazards per road, for drawing oil / speed limits.
            "hazards": {
                str(e.id): sorted({"oil" if "difficulty_penalty" in v else "speed" if "speed_cap" in v else "closure"
                                   for v in e.effects.values()} - {"closure"})
                for e in engine.graph.edges.values()
                if any("difficulty_penalty" in v or "speed_cap" in v for v in e.effects.values())
            },
            "stations": {str(v.id): v.active for v in engine.graph.vertices.values() if v.type in (VertexType.FUEL_STATION, VertexType.NITRO_PICKUP)},
            "player_route": list(engine.player_route),
        }
        if engine.state.finished:
            payload["results"] = [
                {"position": res.finish_position, "racer": RACER_NAMES.get(res.racer_id, str(res.racer_id)), "racer_id": res.racer_id,
                 "time": _r(res.finish_time, 1), "points": res.points_awarded, "dnf": res.dnf, "best_lap": _r(res.fastest_lap, 2)}
                for res in engine.results()
            ]
        return payload

    # -- championship (Dashboard) ------------------------------------------------------
    def championship(self, sort: str = "merge", k: int = 3, refresh: bool = False) -> dict:
        with self.lock:
            sorters = {"merge": merge_sort, "quick": quick_sort, "heap": heap_sort}
            if sort not in sorters:
                raise APIError("sort must be merge, quick or heap")
            data = self._championship
            entries = [copy.copy(e) for e in data["entries"]]
            timings = {}
            orders = {}
            for name, sorter in sorters.items():
                counter = [0]
                start = perf_counter()
                ranked = sorter(entries, key=championship_key, counter=counter)
                timings[name] = {"comparisons": counter[0], "ms": _r((perf_counter() - start) * 1000, 4)}
                orders[name] = [e.racer_id for e in ranked]
            ranked = sorters[sort](entries, key=championship_key)
            k = max(1, min(int(k), len(entries)))
            leaders = top_k(entries, k, key=championship_key)
            per_race = data["per_race"]
            standings = []
            for position, entry in enumerate(ranked, 1):
                standings.append({
                    "position": position, "racer_id": entry.racer_id, "name": entry.name,
                    "points": entry.total_points, "wins": entry.wins,
                    "podiums": sum(1 for race in per_race if race["positions"].get(entry.racer_id, 99) <= 3),
                    "sum_positions": entry.sum_of_finish_positions, "best_lap": _r(entry.best_fastest_lap, 2),
                    "races": [per_race[i]["positions"].get(entry.racer_id) if i < len(per_race) else None for i in range(len(self.base_ids))],
                })
            all_laps = [(e.best_fastest_lap, e.name) for e in entries if e.best_fastest_lap is not None]
            fastest = min(all_laps) if all_laps else (None, None)
            most_wins = max(entries, key=lambda e: (e.wins, -e.racer_id))
            return {
                "season": "3-circuit championship", "rounds": [self.tracks[t].name for t in self.base_ids],
                "status": data["status"], "completed_rounds": len(per_race),
                "next_track": self.base_ids[len(per_race)] if len(per_race) < len(self.base_ids) else None,
                "active_race": data.get("active_race"),
                "sort": sort, "standings": standings,
                "top_k": {"k": k, "racer_ids": [e.racer_id for e in leaders], "names": [e.name for e in leaders]},
                "sort_check": {"orders": orders, "all_agree": len({tuple(v) for v in orders.values()}) == 1,
                               "top_k_matches_sort": [e.racer_id for e in leaders] == orders[sort][:k]},
                "timings": timings,
                "latest_race": per_race[-1] if per_race else None,
                "records": {
                    "fastest_lap": _r(fastest[0], 2), "fastest_lap_by": fastest[1],
                    "most_wins": most_wins.wins, "most_wins_by": most_wins.name,
                    "total_points": sum(e.total_points for e in entries),
                    "events_fired": data["events_fired"],
                },
                "points_table": POINTS,
                "tie_break": ["Most wins", "Lowest sum of finishing positions", "Best fastest lap", "Lower racer ID"],
            }

    def _empty_championship(self):
        return {"entries": [ChampionshipEntry(i, name) for i, name in RACER_NAMES.items()],
                "per_race": [], "events_fired": 0, "status": "NOT_STARTED",
                "active_race": None, "track_ids": list(self.base_ids)}

    def _save_championship(self):
        if self.state_path:
            self.state_path.parent.mkdir(parents=True, exist_ok=True)
            payload = {**self._championship, "entries": [e.__dict__ for e in self._championship["entries"]]}
            temporary = self.state_path.with_suffix(".tmp")
            temporary.write_text(json.dumps(payload, indent=2), encoding="utf-8")
            temporary.replace(self.state_path)

    def start_championship(self, reset=False):
        with self.lock:
            if reset or self._championship["status"] == "NOT_STARTED":
                self._championship = self._empty_championship()
                self._championship["status"] = "ACTIVE"
                self._save_championship()
            return self.championship()

    def _record_championship_result(self, race_id, engine):
        season = self._championship
        if season.get("active_race") != race_id:
            return
        results = engine.results()
        entries = {e.racer_id: e for e in season["entries"]}
        record_results(entries, results)
        index = len(season["per_race"]) + 1
        winner_time = next((r.finish_time for r in results if r.finish_position == 1), None)
        season["per_race"].append({
            "round": f"R{index}", "track": engine.track.id, "track_name": engine.track.name,
            "race_id": race_id, "positions": {r.racer_id: r.finish_position for r in results},
            "results": [{"position": r.finish_position, "racer": RACER_NAMES[r.racer_id],
                         "racer_id": r.racer_id, "time": _r(r.finish_time, 1),
                         "gap": _r(r.finish_time - winner_time, 1) if winner_time is not None and r.finish_time is not None else None,
                         "points": r.points_awarded, "dnf": r.dnf} for r in results],
        })
        season["events_fired"] += len(engine.state.event_log)
        season["active_race"] = None
        if index >= len(self.base_ids):
            season["status"] = "COMPLETED"
        self._save_championship()

    # -- Algorithm Lab ---------------------------------------------------------------
    def lab_trace(self, algorithm: str, track_id=None, source=None, target=None, preset=None) -> dict:
        with self.lock:
            track = self._track(track_id)
            graph = track.graph()
            source = track.start_id if source in (None, "") else int(source)
            # Default target: the mid-lap checkpoint (the finish sits next to
            # the start on the timing line, which would make a trivial trace).
            target = track.checkpoint_ids[len(track.checkpoint_ids) // 2 - 1] if target in (None, "") else int(target)
            if source not in graph.vertices or target not in graph.vertices:
                raise APIError("source/target vertex does not exist")
            preset = self._preset(preset)
            name = (algorithm or "dijkstra").lower()
            builders = {
                "dijkstra": self._trace_weighted, "astar": self._trace_weighted, "bfs": self._trace_bfs,
                "dfs": self._trace_dfs, "prim": self._trace_mst, "kruskal": self._trace_mst,
                "backtracking": self._trace_backtracking, "dp": self._trace_knapsack, "greedy": self._trace_knapsack,
                "merge": self._trace_sort, "quick": self._trace_sort, "heap": self._trace_sort, "eventheap": self._trace_events,
            }
            if name not in builders:
                raise APIError(f"algorithm must be one of {sorted(builders)}")
            payload = builders[name](name, track, graph, source, target, preset)
            payload.update({"algorithm": name, "track": track.id, "source": source, "target": target})
            payload["total_steps"] = len(payload["steps"])
            payload["pseudocode"] = _PSEUDOCODE.get(name, "")
            return payload

    @staticmethod
    def _label(track: Track, vertex_id) -> str:
        if vertex_id is None:
            return "-"
        v = next((x for x in track.vertices if x.id == vertex_id), None)
        if v is None:
            return f"V{vertex_id}"
        if v.type == VertexType.START:
            return "S"
        if v.type == VertexType.FINISH:
            return "F"
        if v.checkpoint_order:
            return f"C{v.checkpoint_order}"
        return f"V{v.id}"

    def _trace_weighted(self, name, track, graph, source, target, preset):
        planner = RoutePlanner(track, preset)
        cost = planner.cost_model.cost
        trace = TraceCollector()
        if name == "dijkstra":
            result = dijkstra(graph, source, target, edge_cost=cost, trace=trace)
        else:
            from smart_racing.services.route_planner import admissible_heuristic

            result = astar(graph, source, target, edge_cost=cost,
                           heuristic=admissible_heuristic(graph, cost), trace=trace)
        L = lambda v: self._label(track, v)  # noqa: E731
        dist = {source: 0.0}
        visited: list[int] = []
        pq: list[tuple[float, int]] = [(0.0, source)]
        steps = []
        for step in trace.steps:
            s, op = step.state, step.operation
            edge = None
            if op in ("extract_min", "expand"):
                vertex = s["vertex"]
                value = s.get("distance", s.get("g"))
                if (value, vertex) in pq:
                    pq.remove((value, vertex))
                if vertex not in visited:
                    visited.append(vertex)
                text = f"Extract {L(vertex)} from the heap · d = {value:.3f}"
                active = vertex
            else:
                frm, to = s["from"], s["to"]
                value = s.get("distance", s.get("g"))
                old = dist.get(to)
                dist[to] = value
                pq.append((value, to))
                edge = [frm, to]
                active = to
                text = f"Relax {L(frm)} → {L(to)} · d = {value:.3f}" + (f" < {old:.3f} (update)" if old is not None else " (first reach)")
            steps.append({
                "op": op, "text": text, "active": active, "edge": edge, "visited": list(visited),
                "dist": {str(k): _r(v, 3) for k, v in dist.items()},
                "queue": [[v, _r(d, 3)] for d, v in sorted(pq)[:8]], "counters": step.counters,
            })
        return {
            "title": "Dijkstra's Algorithm" if name == "dijkstra" else "A* Search",
            "complexity": "O((V+E) log V)",
            "about": ("Finds the cheapest route under the weighted cost model, extracting the unvisited vertex with the smallest tentative cost from a binary min-heap."
                      if name == "dijkstra" else
                      "Like Dijkstra but orders the heap by g(n) + h(n); h is straight-line length times the minimum cost-per-length ratio, an admissible and consistent lower bound."),
            "steps": steps,
            "result": {"path": result.path, "cost": _r(result.cost, 3), "edges": result.details.get("edge_ids", []),
                       "elapsed_ms": _r(result.elapsed_ms, 3), "counters": _counters(result.counters), "preset": preset},
            "view": "graph",
        }

    def _trace_bfs(self, name, track, graph, source, target, preset):
        trace = TraceCollector()
        result = bfs(graph, source, target, trace=trace)
        L = lambda v: self._label(track, v)  # noqa: E731
        visited, steps = [], []
        for step in trace.steps:
            s = step.state
            if step.operation == "dequeue":
                visited.append(s["current"])
                text, edge, active = f"Dequeue {L(s['current'])}", None, s["current"]
                queue = s["queue"]
            else:
                text, edge, active = f"Discover {L(s['neighbor'])} from {L(s['current'])}", [s["current"], s["neighbor"]], s["neighbor"]
                queue = (steps[-1]["queue_ids"] if steps else []) + [s["neighbor"]]
            steps.append({"op": step.operation, "text": text, "active": active, "edge": edge, "visited": list(visited),
                          "queue_ids": list(queue), "queue": [[v, None] for v in queue[:8]], "counters": step.counters})
        return {"title": "Breadth-First Search", "complexity": "O(V+E)",
                "about": "Explores level by level with a FIFO queue; returns the path with the fewest roads, which need not be the cheapest weighted route.",
                "steps": steps, "result": {"path": result.path, "edge_count": result.details.get("edge_count"),
                                           "counters": _counters(result.counters)}, "view": "graph"}

    def _trace_dfs(self, name, track, graph, source, target, preset):
        trace = TraceCollector()
        result = dfs(graph, source, target, trace=trace, protected=track.checkpoint_ids)
        L = lambda v: self._label(track, v)  # noqa: E731
        visited, steps = [], []
        for step in trace.steps:
            s, op = step.state, step.operation
            edge, active = None, s.get("vertex", s.get("to"))
            if op == "discover":
                visited.append(s["vertex"])
                text = f"Discover {L(s['vertex'])}" + (f" from {L(s.get('parent'))}" if s.get("parent") is not None else "")
                if s.get("parent") is not None:
                    edge = [s["parent"], s["vertex"]]
            elif op == "inspect_edge":
                text, edge = f"Inspect road {L(s['from'])} → {L(s['to'])}", [s["from"], s["to"]]
            elif op == "cycle":
                text, edge = f"Cycle found: {L(s['from'])} → {L(s['to'])} reaches a vertex on the stack", [s["from"], s["to"]]
            elif op == "dead_end":
                text = f"Dead end: {L(s['vertex'])} cannot reach the finish without reversing"
            else:
                text = f"Backtrack from {L(s['vertex'])}"
            stack = s.get("stack", steps[-1]["queue_ids"] if steps else [])
            steps.append({"op": op, "text": text, "active": active, "edge": edge, "visited": list(visited),
                          "queue_ids": list(stack), "queue": [[v, None] for v in list(stack)[-8:]], "counters": step.counters})
        return {"title": "Depth-First Search", "complexity": "O(V+E)",
                "about": "Goes as deep as possible before backtracking; reports cycles, connected components and dead ends (non-mandatory vertices that cannot reach the finish without reversing).",
                "steps": steps, "result": {"path": result.path, "cycles": len(result.details["cycle_edges"]),
                                           "dead_ends": result.details["dead_ends"], "components": result.details["component_count"],
                                           "counters": _counters(result.counters)}, "view": "graph"}

    def _trace_mst(self, name, track, graph, source, target, preset):
        trace = TraceCollector()
        edges = [(e.from_id, e.to_id, e.distance) for e in track.edges if not e.directed]
        if name == "prim":
            result = prim_mst(list(graph.vertices), edges, start=track.start_id, trace=trace)
        else:
            result = kruskal_mst(list(graph.vertices), edges, trace=trace)
        L = lambda v: self._label(track, v)  # noqa: E731
        accepted, steps = [], []
        for step in trace.steps:
            a, b = step.state["edge"]
            ok = step.operation == "accept"
            if ok:
                accepted.append([a, b])
            steps.append({"op": step.operation, "edge": [a, b], "active": b, "mst": list(accepted),
                          "visited": sorted({v for e in accepted for v in e}),
                          "text": (f"Accept {L(a)}-{L(b)} (length {step.state['weight']})" if ok
                                   else f"Reject {L(a)}-{L(b)}: both ends already connected (would form a cycle)"),
                          "counters": step.counters})
        return {"title": "Prim's Algorithm" if name == "prim" else "Kruskal's Algorithm",
                "complexity": "O(E log V)" if name == "prim" else "O(E log E)",
                "about": ("Grows one tree from the start, always taking the cheapest road (from a binary min-heap) that reaches a new vertex."
                          if name == "prim" else "Sorts roads by length and adds each one unless union-find shows its ends are already connected."),
                "steps": steps, "result": {"total_weight": _r(result["total_weight"]), "edges": len(result["edges"]),
                                           "is_tree": result["is_tree"], "components": result["components"]}, "view": "graph"}

    def _trace_backtracking(self, name, track, graph, source, target, preset):
        trace = TraceCollector()
        result = place_services_backtracking(sorted(graph.vertices), set(track.checkpoint_ids) | {track.start_id, track.finish_id},
                                             required=3, min_gap=3, trace=trace, graph=graph)
        L = lambda v: self._label(track, v)  # noqa: E731
        steps = []
        for step in trace.steps:
            s, op = step.state, step.operation
            placed = s.get("placements", steps[-1]["placed"] if steps else [])
            if op == "place":
                text = f"Place service at {L(s['candidate'])}"
            elif op == "reject":
                text = f"Reject {L(s['candidate'])}: closer than 3 road hops to a placed service"
            elif op == "backtrack":
                text = f"Undo {L(s['candidate'])} and try the next candidate"
            else:
                text = f"Search depth {len(placed)} · next candidate index {s.get('index')}"
            steps.append({"op": op, "text": text, "active": s.get("candidate"), "placed": list(placed),
                          "visited": list(placed), "edge": None, "counters": step.counters})
        return {"title": "Backtracking Placement", "complexity": "Exponential worst case; pruned",
                "about": "Places 3 service points on non-checkpoint vertices so that every pair is at least 3 road hops apart; violating choices are pruned and failed branches are undone.",
                "steps": steps, "result": {"placements": result.placements, "valid": result.valid,
                                           "explored": result.explored_states, "pruned": result.pruned_states}, "view": "graph"}

    def _trace_knapsack(self, name, track, graph, source, target, preset):
        items = [{"id": 1, "name": "A", "cost": 6, "benefit": 30}, {"id": 2, "name": "B", "cost": 5, "benefit": 24},
                 {"id": 3, "name": "C", "cost": 5, "benefit": 24}]
        budget = 10
        dp_result = knapsack_01(items, budget)
        greedy_result = greedy_knapsack(items, budget)
        table = dp_result.details["table"]
        steps = []
        if name == "dp":
            for i, row in enumerate(table[1:], 1):
                it = items[i - 1]
                steps.append({"op": "fill_row", "text": f"Row {i} (item {it['name']}, cost {it['cost']}, benefit {it['benefit']}): dp[{i}][b] = max(skip, take)",
                              "table": [[_r(v) for v in r] for r in table[: i + 1]], "row": i, "counters": {"states": (i + 1) * (budget + 1)}})
            steps.append({"op": "trace_back", "text": f"Trace back from dp[3][{budget}] = {dp_result.value:g}: take {', '.join(s['name'] for s in dp_result.selected)}",
                          "table": [[_r(v) for v in r] for r in table], "row": 3, "selected": [s["name"] for s in dp_result.selected],
                          "counters": {"states": dp_result.states}})
        else:
            remaining = budget
            taken: list[str] = []
            for it in sorted(items, key=lambda x: (-x["benefit"] / x["cost"], x["id"])):
                take = it in greedy_result.selected
                if take:
                    remaining -= it["cost"]
                    taken.append(it["name"])
                steps.append({"op": "take" if take else "skip",
                              "text": f"{it['name']}: ratio {it['benefit'] / it['cost']:.2f} → {'take' if take else 'does not fit'} (budget left {remaining})",
                              "selected": list(taken), "counters": {"states": len(items)}})
        return {"title": "0/1 Knapsack (DP)" if name == "dp" else "Greedy Selection",
                "complexity": "O(mB) pseudo-polynomial" if name == "dp" else "O(m log m)",
                "about": "Specification example: budget 10, A (6, 30), B (5, 24), C (5, 24). DP is optimal (B + C = 48); benefit/cost greedy takes A first and stops at 30.",
                "items": items, "budget": budget, "steps": steps,
                "result": {"dp_value": dp_result.value, "dp_selected": [s["name"] for s in dp_result.selected],
                           "greedy_value": greedy_result.value, "greedy_selected": [s["name"] for s in greedy_result.selected]},
                "view": "table"}

    def _trace_sort(self, name, track, graph, source, target, preset):
        data = self._championship or self._run_championship()
        self._championship = data
        entries = [copy.copy(e) for e in data["entries"]]
        names = {e.racer_id: e.name for e in entries}
        steps = []
        counter = [0]

        def describe(value):
            return names.get(getattr(value, "racer_id", None), str(value))

        def callback(operation, state):
            values = state.get("values") or state.get("remaining")
            order = [describe(v) for v in values] if isinstance(values, list) else None
            if operation == "compare":
                a = state.get("left", state.get("value"))
                b = state.get("right", state.get("pivot"))
                text = f"Compare {describe(a)} with {describe(b)} using the championship comparator"
            elif operation == "pivot":
                text = f"Pivot {describe(state['pivot'])} (seeded random choice) on range {state['range']}"
            elif operation == "swap":
                text = f"Swap positions {state['left']} and {state['right']}"
            elif operation == "split":
                text = f"Split into {[describe(v) for v in state['left']]} | {[describe(v) for v in state['right']]}"
            elif operation == "merge":
                text = f"Merge → {order}"
            else:
                text = f"Extract {describe(state.get('value'))} from the max-heap to the sorted tail"
            steps.append({"op": operation, "text": text, "order": order, "counters": {"comparisons": counter[0]}})

        sorter = {"merge": merge_sort, "quick": quick_sort, "heap": heap_sort}[name]
        ranked = sorter(entries, key=championship_key, counter=counter, trace=callback)
        return {"title": {"merge": "Merge Sort", "quick": "Quick Sort", "heap": "Heap Sort"}[name],
                "complexity": {"merge": "O(n log n), stable", "quick": "O(n log n) average, O(n²) worst", "heap": "O(n log n), in place"}[name],
                "about": "Ranks the championship standings with the shared comparator: points, wins, sum of positions, fastest lap, racer ID.",
                "steps": steps, "records": [{"name": e.name, "points": e.total_points, "wins": e.wins} for e in entries],
                "result": {"order": [e.name for e in ranked], "comparisons": counter[0]}, "view": "list"}

    def _trace_events(self, name, track, graph, source, target, preset):
        scheduler = EventScheduler()
        specs = [(1, EventType.NITRO_BOOSTER, 40.0, 6), (2, EventType.ROAD_BLOCKAGE, 40.0, 1), (3, EventType.OIL_SPILL, 40.0, 3),
                 (4, EventType.SPEED_RESTRICTION, 45.0, 4), (5, EventType.FUEL_STATION, 52.0, 5), (6, EventType.SHORTCUT_TOGGLE, 40.0, 2)]
        steps = []
        for event_id, kind, time, priority in specs:
            scheduler.schedule(Event(event_id, kind, time, priority, event_id, 0))
            steps.append({"op": "insert", "text": f"Insert E{event_id} {kind.value} (t={time:g}, priority {priority})",
                          "heap": [item[1] for item in scheduler.heap], "counters": {"heap_operations": scheduler.heap_operations}})
        scheduler.cancel(6)
        steps.append({"op": "cancel", "text": "Cancel E6 (lazy deletion: marked, skipped when it reaches the top)",
                      "heap": [item[1] for item in scheduler.heap], "counters": {"heap_operations": scheduler.heap_operations}})
        for event in scheduler.pop_due(60.0):
            steps.append({"op": "extract_min", "text": f"Fire E{event.event_id} {event.type.value} (t={event.trigger_time:g}, priority {event.priority})",
                          "heap": [item[1] for item in scheduler.heap], "counters": {"heap_operations": scheduler.heap_operations}})
        return {"title": "Event Min-Heap", "complexity": "O(log n) insert / extract",
                "about": "Race events are ordered by (trigger time, priority, insertion sequence); cancellation uses lazy deletion.",
                "steps": steps, "result": {"fired": [s["text"] for s in steps if s["op"] == "extract_min"],
                                           "skipped_cancelled": scheduler.cancelled_skipped}, "view": "heap"}
