from __future__ import annotations

import copy
import math
import random
from dataclasses import dataclass

from smart_racing.algorithms.dijkstra import dijkstra
from smart_racing.config import DEFAULT_CONFIG, GameConfig
from smart_racing.model.events import Event, EventType
from smart_racing.model.graph import EdgeStatus, Track, VertexType
from smart_racing.model.race import Racer, RaceResult, RacerStrategy, RaceState
from smart_racing.services.event_scheduler import EventScheduler
from smart_racing.services.route_planner import RoutePlanner
from smart_racing.services.scoring import points_for_position


@dataclass
class RaceSnapshot:
    elapsed: float
    racers: list[dict]
    events: list[str]
    finished: bool


class RaceEngine:
    def __init__(
        self,
        track: Track,
        config: GameConfig = DEFAULT_CONFIG,
        racers: list[Racer] | None = None,
        route_config: dict | None = None,
        *,
        events_enabled: bool = True,
        ai_difficulty: str = "Normal",
    ):
        self.track = track
        self.config = config
        self.events_enabled = bool(events_enabled)
        self.ai_difficulty = str(ai_difficulty or "Normal").title()
        self.ai_multiplier = {"Easy": 0.88, "Normal": 1.0, "Hard": 1.10}.get(
            self.ai_difficulty, 1.0
        )
        self.route_config = {
            "algorithm": "Dijkstra",
            "preset": "balanced",
            "source": track.start_id,
            "destination": track.finish_id,
            "checkpoint_aware": True,
        }
        if route_config:
            self.route_config.update(route_config)
        self.route_algorithm = str(self.route_config.get("algorithm") or "Dijkstra").lower()
        if self.route_algorithm == "a*":
            self.route_algorithm = "astar"
        self.strategy_preset = str(
            self.route_config.get("strategy") or self.route_config.get("preset") or "balanced"
        ).lower()
        self.checkpoint_aware = bool(self.route_config.get("checkpoint_aware", True))
        self.race_start_vertex = int(self.route_config.get("source", track.start_id))
        self.race_destination = int(self.route_config.get("destination", track.finish_id))
        self.player_route = [
            int(vertex_id) for vertex_id in self.route_config.get("player_path", [])
        ]
        self.original_player_route = list(self.player_route)
        self.player_deviated = False
        self.player_reroute_reason = ""
        # Each race owns a graph snapshot; services and pickup availability must
        # not leak into the next replay or championship race.
        self.graph = copy.deepcopy(track.graph())
        for edge_id in self.route_config.get("blocked_edges", []):
            if edge_id in self.graph.edges:
                self.graph.set_edge_status(edge_id, EdgeStatus.BLOCKED)
        self.planner = RoutePlanner(track, str(self.route_config.get("preset") or "balanced"))
        # Gameplay and the planner must share the same live graph so event mutations
        # are visible to every route calculation and to the Algorithm Lab snapshot.
        self.planner.graph = self.graph
        self.scheduler = EventScheduler()
        self.state = RaceState(str(self.route_config.get("race_id") or track.id))
        self.racers = racers or [
            Racer(
                1,
                "Player",
                True,
                RacerStrategy.HUMAN,
                self.race_start_vertex,
                config.initial_fuel,
                config.initial_nitro,
            ),
            Racer(
                2,
                "Navigator",
                False,
                RacerStrategy.FIXED_ROUTE,
                self.race_start_vertex,
                config.initial_fuel,
                config.initial_nitro,
            ),
            Racer(
                3,
                "Shortcut",
                False,
                RacerStrategy.SHORTCUT,
                self.race_start_vertex,
                config.initial_fuel,
                config.initial_nitro,
            ),
            Racer(
                4,
                "Distance",
                False,
                RacerStrategy.MIN_DISTANCE,
                self.race_start_vertex,
                config.initial_fuel,
                config.initial_nitro,
            ),
        ]
        self._next_event_id = 1
        # Overlapping fuel-station outages (vertex -> outage IDs) and the
        # pending expiry event of each boosted nitro pickup (vertex -> event).
        self._station_outages: dict[int, set[str]] = {}
        self._nitro_expiry_event: dict[int, int] = {}
        self.ignored_events: list[str] = []
        self._graph_revision = 0
        self._racer_route_revisions: dict[int, int] = {}
        self._last_checkpoint_progress = {r.id: 0.0 for r in self.racers}
        self._checkpoint_progress = {r.id: (0, 0) for r in self.racers}
        self.ai_routes: dict[int, list[int]] = {}
        for racer in self.racers:
            if not racer.is_human:
                plan = self._standard_plan(self.race_start_vertex, 0, "balanced")
                if plan and plan.get("path"):
                    self.ai_routes[racer.id] = list(plan["path"])
        if self.events_enabled:
            self._schedule_default_events()

    def _schedule_default_events(self):
        # Event targets and later trigger times vary by circuit/race ID, but
        # the seeded generator keeps replay decisions deterministic.
        seed = self.track.seed * 1009 + sum(ord(char) for char in str(self.state.race_id))
        rng = random.Random(seed)
        edge_ids = sorted(self.graph.edges)
        normal_edges = [e for e in edge_ids if not self.graph.edges[e].is_shortcut] or edge_ids
        shortcut_edges = [e for e in edge_ids if self.graph.edges[e].is_shortcut]
        stations = sorted(v.id for v in self.graph.vertices.values() if v.type == VertexType.FUEL_STATION)
        pickups = sorted(v.id for v in self.graph.vertices.values() if v.type == VertexType.NITRO_PICKUP)
        # Each event type draws its target from the matching element class:
        # shortcut events only target designated shortcuts, station events
        # only fuel stations, nitro boosters only nitro pickup vertices.
        events = [
            (12.0, 1, EventType.ROAD_BLOCKAGE, rng.choice(normal_edges), 12.0, {}),
        ]
        if shortcut_edges:
            events.append((25.0 + rng.randint(0, 4), 2, EventType.SHORTCUT_TOGGLE, rng.choice(shortcut_edges), 20.0, {}))
        events.append((38.0 + rng.randint(0, 5), 3, EventType.OIL_SPILL, rng.choice(edge_ids), 20.0, {"difficulty_penalty": 2, "time_multiplier": 1.5, "obstacle_penalty": 2}))
        events.append((55.0 + rng.randint(0, 6), 4, EventType.SPEED_RESTRICTION, rng.choice(edge_ids), 15.0, {"speed_cap": 2.5}))
        if stations:
            events.append((30.0 + rng.randint(0, 6), 5, EventType.FUEL_STATION, rng.choice(stations), 30.0, {"active": False}))
        if pickups:
            events.append((20.0 + rng.randint(0, 6), 6, EventType.NITRO_BOOSTER, rng.choice(pickups), 25.0, {}))
        for trigger, priority, kind, target, duration, payload in events:
            self.schedule_event(kind, trigger, priority, target, duration, payload)

    def cancel_event(self, event_id: int) -> bool:
        """Cancel a scheduled event (lazy deletion in the scheduler heap)."""
        return self.scheduler.cancel(event_id)

    _EDGE_EVENTS = {
        EventType.ROAD_BLOCKAGE,
        EventType.ROAD_REOPEN,
        EventType.SHORTCUT_TOGGLE,
        EventType.OIL_SPILL,
        EventType.SPEED_RESTRICTION,
        EventType.EFFECT_EXPIRE,
    }

    def _validate_event(self, event: Event) -> str | None:
        """Return why an event cannot be applied now, or None when valid."""
        target = event.target_id
        if target is None:
            return "missing target"
        if event.type in self._EDGE_EVENTS:
            if target not in self.graph.edges:
                return f"edge {target} does not exist"
            if event.type == EventType.SHORTCUT_TOGGLE and not self.graph.edges[target].is_shortcut:
                return f"edge {target} is not a designated shortcut"
            if event.type == EventType.ROAD_REOPEN and not (
                event.effect_id and self.graph.has_closure(target, event.effect_id)
            ):
                return f"edge {target} has no matching closure to clear"
            if event.type == EventType.EFFECT_EXPIRE and not event.effect_id:
                return "expiry has no effect ID"
            return None
        vertex = self.graph.vertices.get(target)
        if vertex is None:
            return f"vertex {target} does not exist"
        if event.type in (EventType.FUEL_STATION, EventType.FUEL_STATION_RESTORE):
            if vertex.type != VertexType.FUEL_STATION:
                return f"vertex {target} is not a fuel station"
        elif event.type in (EventType.NITRO_BOOSTER, EventType.NITRO_EXPIRE):
            if vertex.type != VertexType.NITRO_PICKUP:
                return f"vertex {target} is not a nitro pickup"
            if event.type == EventType.NITRO_BOOSTER and vertex.active:
                return f"nitro pickup {target} is already active"
        return None

    def _route_targets(self, checkpoint_index: int = 0) -> list[int]:
        if not self.checkpoint_aware:
            return [self.race_destination]
        remaining = self.track.checkpoint_ids[max(0, checkpoint_index):]
        if self.race_destination in remaining:
            return remaining[: remaining.index(self.race_destination) + 1]
        return [*remaining, self.race_destination]

    def _standard_plan(self, source: int, checkpoint_index: int, preset: str, algorithm: str = "dijkstra"):
        saved = self.planner.cost_model.preset
        self.planner.cost_model.set_preset(preset if preset in self.planner.cost_model.PRESETS else "balanced")
        try:
            if self.checkpoint_aware:
                return self.planner.plan_checkpoints(
                    source,
                    checkpoint_index,
                    algorithm=algorithm,
                    destination=self.race_destination,
                    include_resources=False,
                )
            return self.planner.plan_route(
                source,
                self.race_destination,
                algorithm=algorithm,
                checkpoint_aware=False,
                include_resources=False,
            )
        finally:
            self.planner.cost_model.set_preset(saved)

    def _shortest_distance_plan(self, source: int, checkpoint_index: int):
        current = source
        path: list[int] = []
        for target in self._route_targets(checkpoint_index):
            result = dijkstra(self.graph, current, target, edge_cost=lambda edge: edge.distance)
            if not result.path:
                return None
            path.extend(result.path if not path else result.path[1:])
            current = target
        if not path:
            return None
        return {
            "path": path,
            "metrics": self.planner.path_metrics(path),
            "algorithm": "dijkstra",
            "preset": "distance",
            "checkpoint_aware": self.checkpoint_aware,
        }

    @staticmethod
    def _with_current_prefix(current: int, result: dict | None) -> dict | None:
        if not result or not result.get("path"):
            return None
        path = list(result["path"])
        if path[0] != current:
            path.insert(0, current)
        return {**result, "path": path}

    def schedule_event(
        self, event_type, trigger_time, priority, target_id=None, duration=0.0, payload=None
    ):
        event = Event(
            self._next_event_id,
            event_type,
            trigger_time,
            priority,
            self.scheduler.sequence,
            target_id,
            duration,
            payload or {},
        )
        self._next_event_id += 1
        self.scheduler.schedule(event)
        return event.event_id

    def _apply_event(self, event: Event) -> None:
        target = event.target_id
        problem = self._validate_event(event)
        if problem is not None:
            message = f"t={self.state.elapsed:.1f}: ignored {event.type.value} ({problem})"
            self.ignored_events.append(message)
            self.state.event_log.append(message)
            return
        label = f"t={self.state.elapsed:.1f}: {event.type.value} target={target}"
        self.state.event_log.append(label)
        self._graph_revision += 1
        if event.type == EventType.ROAD_BLOCKAGE:
            # Each blockage is its own closure, so two overlapping blockages
            # (or a blockage plus a closed shortcut) on one edge are
            # independent; the road reopens only after the last one clears.
            event.effect_id = event.effect_id or f"block-{event.event_id}"
            self.graph.add_closure(target, event.effect_id)
            self._schedule_expiry(event, EventType.ROAD_REOPEN)
        elif event.type == EventType.ROAD_REOPEN:
            self.graph.remove_closure(target, event.effect_id)
        elif event.type == EventType.SHORTCUT_TOGGLE:
            closure_id = f"shortcut-{target}"
            if self.graph.has_closure(target, closure_id):
                self.graph.remove_closure(target, closure_id)
            else:
                self.graph.add_closure(target, closure_id)
            if event.duration:
                self._schedule_expiry(event, EventType.SHORTCUT_TOGGLE)
        elif event.type in (EventType.OIL_SPILL, EventType.SPEED_RESTRICTION):
            effect_id = event.effect_id or f"event-{event.event_id}"
            event.effect_id = effect_id
            self.graph.add_effect(target, effect_id, event.payload or {})
            self._schedule_expiry(event, EventType.EFFECT_EXPIRE)
        elif event.type == EventType.EFFECT_EXPIRE:
            self.graph.remove_effect(target, event.effect_id)
        elif event.type == EventType.FUEL_STATION:
            # payload {"active": False} = outage (temporary, restored on
            # expiry); {"active": True} = cancel all outages immediately.
            if (event.payload or {}).get("active", False):
                self._station_outages.pop(target, None)
                self.graph.activate_vertex(target, True)
            else:
                event.effect_id = event.effect_id or f"outage-{event.event_id}"
                self._station_outages.setdefault(target, set()).add(event.effect_id)
                self.graph.activate_vertex(target, False)
                self._schedule_expiry(event, EventType.FUEL_STATION_RESTORE)
        elif event.type == EventType.FUEL_STATION_RESTORE:
            outages = self._station_outages.get(target, set())
            outages.discard(event.effect_id)
            if not outages:
                self._station_outages.pop(target, None)
                self.graph.activate_vertex(target, True)
        elif event.type == EventType.NITRO_BOOSTER:
            self.graph.activate_vertex(target, True)
            previous = self._nitro_expiry_event.pop(target, None)
            if previous is not None:
                self.cancel_event(previous)
            expiry_id = self._schedule_expiry(event, EventType.NITRO_EXPIRE)
            if expiry_id is not None:
                self._nitro_expiry_event[target] = expiry_id
        elif event.type == EventType.NITRO_EXPIRE:
            if self._nitro_expiry_event.get(target) == event.event_id:
                del self._nitro_expiry_event[target]
                self.graph.activate_vertex(target, False)

    def _schedule_expiry(self, original: Event, expiry_type: EventType) -> int | None:
        if original.duration <= 0:
            return None
        expiry = Event(
            self._next_event_id,
            expiry_type,
            original.trigger_time + original.duration,
            original.priority,
            self.scheduler.sequence,
            original.target_id,
            0,
            original.payload,
            effect_id=original.effect_id,
        )
        self._next_event_id += 1
        self.scheduler.schedule(expiry)
        return expiry.event_id

    def _consume_vertex_actions(self, racer: Racer):
        if racer.edge_progress > 0:
            return
        vertex = self.graph.vertices[racer.current_vertex]
        planned_buy = 0.0
        if vertex.type == VertexType.FUEL_STATION and vertex.active:
            # Execute the same discrete purchase plan shown in the Explorer.
            # Planning the remaining laps also reserves fuel across the timing
            # line instead of assuming a fresh full tank on each lap.
            remaining = self._remaining_resource_route(racer)
            if remaining:
                lap_plan = self._standard_plan(self.race_start_vertex, 0, self.strategy_preset)
                continuation = [lap_plan["path"]] * max(0, self.config.laps - racer.lap - 1) if lap_plan else []
                resources = self.planner.resource_plan(
                    remaining, starting_fuel=racer.fuel, capacity=self.config.max_fuel,
                    purchase_cap=self.config.fuel_purchase_cap,
                    stop_time=self.config.fuel_station_stop_time,
                    continuation_paths=continuation,
                )
                for stop in resources.get("required_refuelling_stops", []):
                    if stop["leg_index"] == 0:
                        planned_buy = stop["buy"]
                        break
                if not resources["fuel_feasible"]:
                    # Changed events or manually used boosts may invalidate a
                    # previous resource plan. Buy the legal cap, then recover
                    # or DNF through the ordinary bounded stall policy.
                    planned_buy = self.config.fuel_purchase_cap
        if (
            vertex.type == VertexType.FUEL_STATION
            and vertex.active
            and (planned_buy > 0 or racer.manual_refuel or racer.fuel < self.config.max_fuel * 0.25)
        ):
            # The DP identifies required stops; purchasing the legal cap at
            # those stops retains a reserve for later outages and boosts.
            purchase = min(self.config.fuel_purchase_cap, self.config.max_fuel - racer.fuel)
            if purchase > 0:
                racer.fuel += purchase
                racer.waiting += self.config.fuel_station_stop_time
                racer.decision_log.append(f"refuel+{purchase:.1f}")
            racer.manual_refuel = False
        if (
            vertex.type == VertexType.NITRO_PICKUP
            and vertex.active
            and racer.nitro_charges < self.config.max_nitro
        ):
            racer.nitro_charges += 1
            vertex.active = False
            racer.decision_log.append("nitro_pickup")
            # A boosted pickup that is collected no longer needs its timed
            # expiry: cancel it (lazy deletion) so it is skipped at the top.
            pending = self._nitro_expiry_event.pop(vertex.id, None)
            if pending is not None:
                self.cancel_event(pending)
        if (
            self.checkpoint_aware
            and
            racer.next_checkpoint < len(self.track.checkpoint_ids)
            and racer.current_vertex == self.track.checkpoint_ids[racer.next_checkpoint]
        ):
            racer.next_checkpoint += 1
            racer.decision_log.append(f"checkpoint_{racer.next_checkpoint}")
        reached_destination = racer.current_vertex == (
            self.track.finish_id if self.checkpoint_aware else self.race_destination
        )
        checkpoints_complete = not self.checkpoint_aware or racer.next_checkpoint == len(self.track.checkpoint_ids)
        if reached_destination and checkpoints_complete:
            lap_time = racer.total_time - racer.lap_started_at
            racer.fastest_lap = (
                lap_time if racer.fastest_lap is None else min(racer.fastest_lap, lap_time)
            )
            racer.lap += 1
            racer.lap_started_at = racer.total_time
            if racer.lap >= self.config.laps:
                racer.finished = True
            else:
                # The finish line is the same physical position as the start
                # line. Keep the finish vertex as the authoritative lap
                # boundary, then place every racer back on the start vertex so
                # the transferred player route can be replayed from index 0 on
                # the next lap. Leaving the racer at ``finish_id`` makes an
                # exact player path appear to have no next road and causes the
                # player to wait indefinitely while AI racers re-plan.
                racer.current_vertex = self.race_start_vertex
                racer.next_checkpoint = 0
                racer.current_path = []
                racer.current_edge_index = 0
                racer.planned_route_index = 0

    def _remaining_resource_route(self, racer: Racer) -> list[int]:
        route = self.player_route if racer.is_human else self.ai_routes.get(racer.id, [])
        index = racer.planned_route_index
        if route and index < len(route) and route[index] == racer.current_vertex:
            return route[index:]
        if racer.strategy_type == RacerStrategy.MIN_DISTANCE:
            plan = self._shortest_distance_plan(racer.current_vertex, racer.next_checkpoint)
        else:
            plan = self._standard_plan(racer.current_vertex, racer.next_checkpoint, self.strategy_preset)
        return plan["path"] if plan else []

    def _fuel_detour_plan(self, racer: Racer) -> dict | None:
        if racer.fuel >= self.config.max_fuel * 0.25:
            return None
        current_vertex = self.graph.vertices.get(racer.current_vertex)
        if current_vertex and current_vertex.type == VertexType.FUEL_STATION:
            return None
        if racer.lap >= self.config.laps - 1:
            # Final lap: no detour when the fuel left already covers the rest
            # of the lap (otherwise a racer could U-turn to a station behind
            # it, refuel, and repeat that loop instead of finishing).
            rest = self._standard_plan(racer.current_vertex, racer.next_checkpoint, "balanced")
            if rest and rest.get("path") and self.planner.path_metrics(rest["path"])["fuel"] <= racer.fuel:
                return None
        stations = [
            vertex.id
            for vertex in self.graph.vertices.values()
            if vertex.type == VertexType.FUEL_STATION and vertex.active
        ]
        candidates = []
        for station_id in stations:
            result = dijkstra(self.graph, racer.current_vertex, station_id, edge_cost=lambda edge: edge.distance)
            if result.path:
                needed = self.planner.path_metrics(result.path)["fuel"]
                affordable = needed <= racer.fuel + 1e-9
                candidates.append((not affordable, result.cost, station_id, result.path))
        if not candidates:
            return None
        if racer.strategy_type == RacerStrategy.FIXED_ROUTE:
            # "First eligible station": the earliest station still AHEAD on
            # the stored route that the remaining fuel can reach. Stations
            # already passed rank last, which prevents driving back to an
            # early station and looping between it and the route.
            route = self.ai_routes.get(racer.id, [])
            here = racer.planned_route_index
            ahead = {}
            for index, vertex_id in enumerate(route):
                if index >= here and vertex_id not in ahead:
                    ahead[vertex_id] = index
            candidates.sort(key=lambda item: (item[0], ahead.get(item[2], 10_000), item[1], item[2]))
        else:
            # Nearest reachable station (by road distance), affordable first.
            candidates.sort(key=lambda item: (item[0], item[1], item[2]))
        path = candidates[0][3]
        return {"path": path, "fuel_detour": True}

    def _recalculate_player_route(self, racer: Racer, reason: str) -> dict | None:
        result = self._standard_plan(racer.current_vertex, racer.next_checkpoint, self.strategy_preset, self.route_algorithm)
        if not result or len(result.get("path", [])) < 2:
            return None
        self.player_route = list(result["path"])
        self.player_deviated = True
        self.player_reroute_reason = reason
        racer.planned_route_index = 0
        # Do not call _planned_player_plan here: that method intentionally
        # calls back into this function when it sees a blocked edge.  Returning
        # the segment directly keeps a second simultaneous closure a safe wait
        # state instead of creating recursive replanning or a false DNF.
        plan = self._route_segment(racer, self.player_route)
        return plan if plan and not plan.get("planned_blocked") else None

    def _plan_player_exit(self, racer: Racer) -> dict | None:
        selected = racer.selected_exit
        if selected is None or racer.selected_exit_vertex != racer.current_vertex:
            return None
        edge = self.graph.edge_between(racer.current_vertex, selected)
        if edge is None or not edge.traversable():
            return None
        if self.player_route and racer.planned_route_index + 1 < len(self.player_route):
            expected = self.player_route[racer.planned_route_index + 1]
            if selected == expected:
                return self._planned_player_plan(racer)
        suffix = self._standard_plan(selected, racer.next_checkpoint, self.strategy_preset, self.route_algorithm)
        if not suffix or len(suffix.get("path", [])) < 1:
            return None
        path = [racer.current_vertex, *suffix["path"]]
        self.player_route = path
        self.player_deviated = True
        self.player_reroute_reason = "manual alternative road"
        racer.planned_route_index = 0
        return {"path": path[:2], "metrics": {"edge_ids": [edge.id]}, "planned": True, "rerouted": True}

    def _player_heading(self, racer: Racer) -> tuple[float, float]:
        if racer.current_path and racer.current_edge_index + 1 < len(racer.current_path):
            source = self.graph.vertices[racer.current_path[racer.current_edge_index]]
            target = self.graph.vertices[racer.current_path[racer.current_edge_index + 1]]
        elif racer.last_edge_from is not None and racer.last_edge_to is not None:
            source = self.graph.vertices[racer.last_edge_from]
            target = self.graph.vertices[racer.last_edge_to]
        elif self.player_route and racer.planned_route_index + 1 < len(self.player_route):
            source = self.graph.vertices[self.player_route[racer.planned_route_index]]
            target = self.graph.vertices[self.player_route[racer.planned_route_index + 1]]
        else:
            return 1.0, 0.0
        dx, dy = target.x - source.x, target.y - source.y
        length = max(1.0, math.hypot(dx, dy))
        return dx / length, dy / length

    def _decision_vertex(self, racer: Racer) -> int:
        """Return the junction where the player's next decision is made."""
        if racer.current_path and racer.edge_progress > 0 and racer.current_edge_index + 1 < len(racer.current_path):
            return racer.current_path[racer.current_edge_index + 1]
        return racer.current_vertex

    def _ordered_player_exits(self, racer: Racer, vertex_id: int | None = None) -> list[int]:
        vertex_id = racer.current_vertex if vertex_id is None else vertex_id
        hx, hy = self._player_heading(racer)
        options = []
        for target, edge in self.graph.neighbors(vertex_id):
            if not edge.traversable():
                continue
            vertex = self.graph.vertices[target]
            dx, dy = vertex.x - self.graph.vertices[vertex_id].x, vertex.y - self.graph.vertices[vertex_id].y
            length = max(1.0, math.hypot(dx, dy))
            cross = hx * (dy / length) - hy * (dx / length)
            dot = hx * (dx / length) + hy * (dy / length)
            options.append((math.atan2(cross, dot), target))
        return [target for _angle, target in sorted(options, key=lambda item: (item[0], item[1]))]

    def _choose_plan(self, racer: Racer):
        if (
            racer.strategy_type == RacerStrategy.HUMAN
            and racer.selected_exit is not None
            and racer.selected_exit_vertex == racer.current_vertex
            and racer.exit_confirmed
        ):
            selected_plan = self._plan_player_exit(racer)
            if selected_plan is not None:
                racer.selected_exit = None
                racer.selected_exit_vertex = None
                racer.exit_confirmed = False
                return selected_plan
        if racer.strategy_type == RacerStrategy.HUMAN and self.player_route:
            # Same refuel rule as the opponents: below 25 % the planned route
            # detours to the nearest reachable station. A junction the player
            # chose manually (handled above) always takes precedence.
            detour = self._fuel_detour_plan(racer)
            if detour is not None:
                return detour
            planned = self._planned_player_plan(racer)
            if planned is not None:
                return planned
            rerouted = self._recalculate_player_route(racer, "planned road unavailable")
            return rerouted or {"path": [racer.current_vertex]}

        detour = self._fuel_detour_plan(racer)
        if detour is not None:
            return detour
        if racer.strategy_type == RacerStrategy.FIXED_ROUTE:
            route = self.ai_routes.get(racer.id, [])
            planned = self._route_segment(racer, route)
            if planned is not None and not planned.get("planned_blocked"):
                return planned
            rerouted = self._standard_plan(racer.current_vertex, racer.next_checkpoint, "balanced")
            if rerouted and rerouted.get("path"):
                self.ai_routes[racer.id] = list(rerouted["path"])
                racer.planned_route_index = 0
                return self._route_segment(racer, self.ai_routes[racer.id]) or rerouted
            return {"path": [racer.current_vertex]}
        if racer.strategy_type == RacerStrategy.SHORTCUT:
            shortcut_candidates = []
            for target, edge in self.graph.neighbors(racer.current_vertex):
                if not edge.traversable() or not edge.is_shortcut:
                    continue
                # A shortcut is a route choice, not a U-turn.  Without this
                # guard an undirected shortcut can be selected again from its
                # far endpoint while the same checkpoint is still pending,
                # making the AI oscillate forever between two vertices.
                if racer.last_edge_from is not None and target == racer.last_edge_from:
                    continue
                suffix = self._standard_plan(target, racer.next_checkpoint, "speed")
                if suffix and suffix.get("path") and racer.current_vertex not in suffix["path"]:
                    shortcut_candidates.append((edge.id, target, suffix))
            if shortcut_candidates:
                _edge_id, target, suffix = sorted(shortcut_candidates)[0]
                racer.planned_route_index = 0
                return self._with_current_prefix(racer.current_vertex, suffix)
            result = self._standard_plan(racer.current_vertex, racer.next_checkpoint, "speed")
            return result or {"path": [racer.current_vertex]}
        if racer.strategy_type == RacerStrategy.MIN_DISTANCE:
            result = self._shortest_distance_plan(racer.current_vertex, racer.next_checkpoint)
            return result or {"path": [racer.current_vertex]}
        result = self._standard_plan(racer.current_vertex, racer.next_checkpoint, "balanced")
        return result or {"path": [racer.current_vertex]}

    def _route_segment(self, racer: Racer, route: list[int]) -> dict | None:
        if len(route) < 2:
            return None
        index = max(0, racer.planned_route_index)
        if index >= len(route) or route[index] != racer.current_vertex:
            matches = [position for position, vertex_id in enumerate(route[:-1]) if vertex_id == racer.current_vertex]
            if not matches:
                return None
            index = matches[0]
            racer.planned_route_index = index
        if index >= len(route) - 1:
            return None
        target = route[index + 1]
        edge = self.graph.edge_between(racer.current_vertex, target)
        if edge is None or not edge.traversable():
            return {"path": [racer.current_vertex, target], "planned_blocked": True}
        return {"path": [racer.current_vertex, target], "planned": True, "metrics": {"edge_ids": [edge.id]}}

    def _planned_player_plan(self, racer: Racer) -> dict | None:
        """Return the next exact player road from the Explorer handoff."""
        if len(self.player_route) < 2:
            return None
        plan = self._route_segment(racer, self.player_route)
        if plan and plan.get("planned_blocked"):
            return self._recalculate_player_route(racer, "road event blocked the active route")
        return plan

    def _advance_racer(self, racer: Racer, dt: float):
        if racer.finished or racer.dnf:
            return
        if racer.waiting > 0:
            racer.waiting = max(0.0, racer.waiting - dt)
            racer.total_time += dt
            return
        self._consume_vertex_actions(racer)
        if racer.finished:
            return
        if racer.waiting > 0:
            racer.waiting = max(0.0, racer.waiting - dt)
            racer.total_time += dt
            return
        plan = {}
        if racer.edge_progress > 0 and len(racer.current_path) > racer.current_edge_index + 1:
            next_vertex = racer.current_path[racer.current_edge_index + 1]
        else:
            if self._racer_route_revisions.get(racer.id, 0) != self._graph_revision:
                self._racer_route_revisions[racer.id] = self._graph_revision
                if racer.is_human and self.player_route:
                    self._recalculate_player_route(racer, "road conditions changed")
                elif racer.strategy_type == RacerStrategy.FIXED_ROUTE:
                    refreshed = self._standard_plan(racer.current_vertex, racer.next_checkpoint, "balanced")
                    if refreshed:
                        self.ai_routes[racer.id] = refreshed["path"]
                        racer.planned_route_index = 0
            plan = self._choose_plan(racer)
            if not plan or len(plan["path"]) < 2:
                # Recovery rule (identical for every racer): wait in place for
                # a scheduled event to reopen a road; elapsed time keeps
                # counting. DNF after STALL_NO_ROUTE seconds with nothing
                # pending, or after STALL_LIMIT seconds in any case.
                self._stall(racer, dt, "wait_no_route")
                if (racer.stalled >= self.STALL_NO_ROUTE and self.scheduler.next_time() is None) or racer.stalled >= self.STALL_LIMIT:
                    self._mark_dnf(racer, "dnf_no_route")
                return
            racer.current_path = plan["path"]
            racer.current_edge_index = 0
            racer.edge_progress = 0.0
            next_vertex = plan["path"][1]
        if plan.get("planned_blocked"):
            racer.dnf = True
            racer.decision_log.append("planned_route_blocked")
            return
        edge = self.graph.edge_between(racer.current_vertex, next_vertex)
        if edge is None or (not edge.traversable() and racer.edge_progress == 0):
            racer.current_path = []
            racer.decision_log.append("reroute_blocked")
            return
        if racer.edge_progress == 0.0:
            auto_nitro = (
                racer.nitro_charges > 0
                and racer.fuel > self.config.max_fuel * 0.35
                and (
                    (racer.strategy_type == RacerStrategy.FIXED_ROUTE and edge.distance >= 10 and edge.difficulty <= 3)
                    or (racer.strategy_type == RacerStrategy.SHORTCUT and edge.is_shortcut)
                    or (racer.strategy_type == RacerStrategy.MIN_DISTANCE and edge.effective_time() >= 10)
                )
            )
            if (
                not racer.is_human
                and not racer.sprint_active
                and racer.sprint_cooldown <= 0
                and racer.fuel > self.config.max_fuel * 0.5
                and (edge.is_shortcut if racer.strategy_type == RacerStrategy.SHORTCUT else edge.distance >= 12)
            ):
                # AI racers use the same sprint ability as the player under a
                # fixed rule: SHORTCUT sprints on shortcuts, others on long roads.
                self.activate_sprint(racer.id)
            if racer.manual_nitro or auto_nitro:
                racer.nitro_charges -= 1
                racer.nitro_uses += 1
                racer.active_nitro = True
                racer.manual_nitro = False
                racer.nitro_remaining = self.config.nitro_duration
                racer.decision_log.append("nitro_activate")
        if racer.strategy_type == RacerStrategy.HUMAN:
            control_multiplier = max(0.25, 0.35 + 0.65 * racer.throttle - 0.45 * racer.brake)
        else:
            control_multiplier = self.ai_multiplier
        progress, consumed = self._edge_motion(racer, edge, dt, control_multiplier)
        normal_remaining_time = max(edge.effective_time(), 1e-9) * (1.0 - racer.edge_progress) / max(control_multiplier, 0.1)
        _, remaining_fuel = self._edge_motion(racer, edge, normal_remaining_time, control_multiplier)
        if racer.active_nitro:
            racer.nitro_remaining = max(0.0, racer.nitro_remaining - dt)
            racer.active_nitro = racer.nitro_remaining > 0
        if racer.sprint_active:
            previous_remaining = racer.sprint_remaining
            racer.sprint_remaining = max(0.0, previous_remaining - dt)
            racer.sprint_active = racer.sprint_remaining > 0
            if not racer.sprint_active:
                racer.sprint_cooldown = max(0.0, self.config.sprint_cooldown - (dt - previous_remaining))
        else:
            racer.sprint_cooldown = max(0.0, racer.sprint_cooldown - dt)
        # Only the untravelled part of the road still needs fuel.
        if racer.fuel + 1e-9 < remaining_fuel:
            self._stall(racer, dt, "wait_low_fuel")
            vertex = self.graph.vertices[racer.current_vertex]
            station_may_reopen = (
                vertex.type == VertexType.FUEL_STATION and self.scheduler.next_time() is not None
            )
            if racer.stalled >= self.STALL_LOW_FUEL and not station_may_reopen:
                self._mark_dnf(racer, "dnf_out_of_fuel")
            elif racer.stalled >= self.STALL_LIMIT:
                self._mark_dnf(racer, "dnf_out_of_fuel")
            return
        racer.stalled = 0.0
        racer.fuel -= consumed
        racer.fuel_used += consumed
        racer.total_time += dt
        racer.edge_progress += progress
        if racer.edge_progress >= 1.0 - 1e-9:
            source_vertex = racer.current_vertex
            racer.fuel = max(0.0, racer.fuel)
            racer.current_vertex = next_vertex
            racer.current_edge_index = 0
            racer.current_path = []
            racer.edge_progress = 0.0
            if racer.selected_exit_vertex != racer.current_vertex:
                racer.selected_exit = None
                racer.selected_exit_vertex = None
                racer.exit_confirmed = False
            racer.last_edge_from = source_vertex
            racer.last_edge_to = next_vertex
            racer.decision_log.append(f"move_{edge.id}")
            active_route = self.player_route if racer.is_human else self.ai_routes.get(racer.id, [])
            if active_route:
                for position in range(racer.planned_route_index, len(active_route) - 1):
                    if active_route[position] == source_vertex and active_route[position + 1] == next_vertex:
                        racer.planned_route_index = position + 1
                        break
            self._consume_vertex_actions(racer)

    def _edge_motion(self, racer: Racer, edge, dt: float, control: float) -> tuple[float, float]:
        """Integrate boost boundaries without charging fuel beyond road arrival."""
        nitro_end = racer.nitro_remaining if racer.active_nitro else 0.0
        sprint_end = racer.sprint_remaining if racer.sprint_active else 0.0
        boundaries = sorted({0.0, max(0.0, dt), min(dt, nitro_end), min(dt, sprint_end)})
        remaining, progress, fuel = 1.0 - racer.edge_progress, 0.0, 0.0
        for start, end in zip(boundaries, boundaries[1:]):
            nitro, sprint = start < nitro_end, start < sprint_end
            speed = control * (self.config.nitro_speed_multiplier if nitro else 1.0)
            speed *= self.config.sprint_speed_multiplier if sprint else 1.0
            portion = min(remaining, (end - start) * speed / max(edge.effective_time(), 1e-9))
            multiplier = self.config.nitro_fuel_multiplier if nitro else 1.0
            multiplier *= self.config.sprint_fuel_multiplier if sprint else 1.0
            fuel += edge.effective_fuel() * portion * multiplier
            progress += portion
            remaining -= portion
            if remaining <= 1e-12:
                break
        return progress, fuel

    # Recovery-rule constants (seconds of simulated time), same for all racers.
    STALL_NO_ROUTE = 10.0
    STALL_LOW_FUEL = 5.0
    STALL_LIMIT = 60.0

    def _stall(self, racer: Racer, dt: float, reason: str) -> None:
        """Count time a racer cannot move; elapsed race time keeps running."""
        racer.stalled += dt
        racer.total_time += dt
        if not racer.decision_log or racer.decision_log[-1] != reason:
            racer.decision_log.append(reason)

    def _mark_dnf(self, racer: Racer, reason: str) -> None:
        racer.dnf = True
        racer.decision_log.append(reason)
        self.state.event_log.append(f"t={self.state.elapsed:.1f}: racer {racer.id} DNF ({reason[4:].replace('_', ' ')})")

    def _player(self) -> Racer | None:
        return next((racer for racer in self.racers if racer.is_human), None)

    def set_player_input(self, throttle: float, brake: float = 0.0) -> None:
        """Update presentation-independent player controls for the next fixed step."""
        racer = self._player()
        if racer is None:
            return
        racer.throttle = max(0.0, min(1.0, float(throttle)))
        racer.brake = max(0.0, min(1.0, float(brake)))

    def available_player_exits(self) -> list[int]:
        racer = self._player()
        if racer is None or racer.finished or racer.dnf:
            return []
        return self._ordered_player_exits(racer, self._decision_vertex(racer))

    def cycle_player_exit(self, direction: int) -> int | None:
        """Select a valid outgoing graph neighbor; selection never mutates topology."""
        racer = self._player()
        decision_vertex = self._decision_vertex(racer) if racer is not None else None
        options = (
            self._ordered_player_exits(racer, decision_vertex)
            if racer is not None and decision_vertex is not None
            else []
        )
        if racer is None or not options:
            return None
        if racer.selected_exit_vertex != decision_vertex or racer.selected_exit not in options:
            heading = self._player_heading(racer)
            signed = []
            current = self.graph.vertices[decision_vertex]
            for target in options:
                vertex = self.graph.vertices[target]
                angle = math.atan2(
                    heading[0] * (vertex.y - current.y) - heading[1] * (vertex.x - current.x),
                    heading[0] * (vertex.x - current.x) + heading[1] * (vertex.y - current.y),
                )
                signed.append((angle, target))
            left = [item for item in signed if item[0] < -0.05]
            right = [item for item in signed if item[0] > 0.05]
            if direction < 0 and left:
                index = options.index(max(left, key=lambda item: item[0])[1])
            elif direction > 0 and right:
                index = options.index(min(right, key=lambda item: item[0])[1])
            else:
                index = 0 if direction >= 0 else len(options) - 1
        else:
            index = (options.index(racer.selected_exit) + (1 if direction >= 0 else -1)) % len(options)
        racer.selected_exit = options[index]
        racer.selected_exit_vertex = decision_vertex
        racer.exit_confirmed = False
        racer.decision_log.append(f"select_exit_{racer.selected_exit}")
        return racer.selected_exit

    def confirm_player_exit(self) -> bool:
        racer = self._player()
        decision_vertex = self._decision_vertex(racer) if racer is not None else None
        options = (
            self._ordered_player_exits(racer, decision_vertex)
            if racer is not None and decision_vertex is not None
            else []
        )
        if (
            racer is None
            or racer.selected_exit_vertex != decision_vertex
            or racer.selected_exit not in options
        ):
            return False
        racer.exit_confirmed = True
        racer.decision_log.append(f"confirm_exit_{racer.selected_exit}")
        return True

    def request_refuel(self) -> bool:
        racer = self._player()
        if racer is None:
            return False
        vertex = self.graph.vertices[racer.current_vertex]
        if (vertex.type != VertexType.FUEL_STATION or not vertex.active or racer.waiting > 0
                or racer.edge_progress > 0 or racer.finished or racer.dnf):
            return False
        racer.manual_refuel = True
        racer.decision_log.append("manual_refuel_requested")
        return True

    def activate_nitro(self, racer_id: int = 1) -> bool:
        racer = next((item for item in self.racers if item.id == racer_id), None)
        if racer is None or racer.nitro_charges <= 0 or racer.active_nitro:
            return False
        racer.manual_nitro = True
        return True

    def activate_sprint(self, racer_id: int = 1) -> bool:
        racer = next((item for item in self.racers if item.id == racer_id), None)
        if racer is None or racer.sprint_active or racer.sprint_cooldown > 0:
            return False
        racer.sprint_active = True
        racer.sprint_remaining = self.config.sprint_duration
        racer.decision_log.append("sprint_activate")
        return True

    def end_race(self, reason="dnf_race_ended") -> None:
        """Finalize every unfinished racer exactly once, preserving finishers."""
        for racer in self.racers:
            if not racer.finished and not racer.dnf:
                self._mark_dnf(racer, reason)
        self.state.finished = True

    def tick(self, dt: float | None = None) -> RaceSnapshot:
        if self.state.finished:
            return self.snapshot()
        dt = self.config.fixed_timestep if dt is None else dt
        self.state.elapsed += dt
        for event in self.scheduler.pop_due(self.state.elapsed):
            self._apply_event(event)
        for racer in self.racers:
            self._advance_racer(racer, dt)
            progress = (racer.lap, racer.next_checkpoint) if self.checkpoint_aware else (racer.lap, racer.current_vertex)
            if progress != self._checkpoint_progress[racer.id]:
                self._checkpoint_progress[racer.id] = progress
                self._last_checkpoint_progress[racer.id] = self.state.elapsed
            elif (not racer.finished and not racer.dnf and
                  self.state.elapsed - self._last_checkpoint_progress[racer.id] >= self.STALL_LIMIT):
                self._mark_dnf(racer, "dnf_no_checkpoint_progress")
        active = [r for r in self.racers if not r.finished and not r.dnf]
        if not active or self.state.elapsed >= self.config.race_time_limit:
            self.end_race("dnf_time_limit")
        return self.snapshot()

    def run(self, max_ticks: int = 50000) -> list[RaceResult]:
        ticks = 0
        while not self.state.finished and ticks < max_ticks:
            self.tick()
            ticks += 1
        if ticks >= max_ticks:
            self.end_race("dnf_tick_limit")
        return self.results()

    def results(self) -> list[RaceResult]:
        """Classification of the race as it stands (final once finished)."""
        ranked = sorted(
            self.racers,
            key=lambda r: (not r.finished, r.lap * -1, r.next_checkpoint * -1, r.total_time, r.id),
        )
        results = []
        for position, racer in enumerate(ranked, 1):
            results.append(
                RaceResult(
                    self.state.race_id,
                    racer.id,
                    position,
                    racer.total_time if racer.finished else None,
                    racer.fastest_lap,
                    points_awarded=points_for_position(position) if racer.finished else 0,
                    dnf=racer.dnf,
                    fuel_used=round(racer.fuel_used, 3),
                    nitro_used=racer.nitro_uses,
                    completed_checkpoints=(racer.lap * len(self.track.checkpoint_ids)) + (0 if racer.finished else racer.next_checkpoint),
                    event_count=len(self.state.event_log),
                    mode=str(self.route_config.get("race_mode") or ""),
                    round_index=self.route_config.get("round_index"),
                )
            )
        return results

    def snapshot(self) -> RaceSnapshot:
        return RaceSnapshot(
            self.state.elapsed,
            [
                {
                    "id": r.id,
                    "name": r.name,
                    "vertex": r.current_vertex,
                    "fuel": round(r.fuel, 2),
                    "nitro": r.nitro_charges,
                    "lap": r.lap,
                    "checkpoint": r.next_checkpoint,
                    "finished": r.finished,
                    "dnf": r.dnf,
                    "progress": round(r.edge_progress, 4),
                    "active_nitro": r.active_nitro,
                    "nitro_remaining": round(r.nitro_remaining, 2),
                    "sprint_active": r.sprint_active,
                    "sprint_remaining": round(r.sprint_remaining, 2),
                    "sprint_cooldown": round(r.sprint_cooldown, 2),
                    "waiting": round(r.waiting, 2),
                    "selected_exit": r.selected_exit,
                    "selected_exit_vertex": r.selected_exit_vertex,
                    "exit_confirmed": r.exit_confirmed,
                }
                for r in self.racers
            ],
            self.state.event_log[-8:],
            self.state.finished,
        )
