"""Automatic circuit generation (Act 4 / Advanced Challenge 1).

Pipeline, with the algorithm used at each step:

1. **Place vertices** (seeded RNG): a start, 10 checkpoints on a jittered
   ellipse in angular order, a finish on the start/finish timing line, and
   inner junctions spread with a minimum spacing.
2. **Candidate roads**: each non-finish vertex links to its k nearest
   neighbours (undirected, weighted by straight-line length). The candidate
   graph must be connected, otherwise Kruskal would only produce a spanning
   forest and the attempt is rejected.
3. **MST backbone**: Kruskal's algorithm (union-find) over the candidates.
4. **Extra roads**: the lap ring (consecutive checkpoints, finish and the
   timing line), two shortcuts through dedicated junctions, and the
   shortest non-MST candidates as alternatives. An MST alone has no cycles,
   so these are required.
5. **Dead end**: a spur vertex attached to one junction.
6. **Constraint-based placement by backtracking**: fuel-station pit lanes
   at least ``SERVICE_GAP`` ring segments apart, nitro pit lanes at least
   ``NITRO_GAP`` apart, obstacle roads at least 2 road hops apart.
7. **Validation** with the same `TrackValidator` used for the built-in
   circuits (ordered checkpoint reachability, lap return, cycles, dead end,
   shortcuts, services, fuel-plan feasibility), plus a playtest race in which
   every racer must finish. Invalid candidates are
   rejected with their reasons and a new candidate is built, up to
   ``MAX_ATTEMPTS`` times.
"""

from __future__ import annotations

import copy
import math
import random
from dataclasses import dataclass, field

from smart_racing.algorithms.backtracking import backtrack_select
from smart_racing.algorithms.mst import UnionFind, kruskal_mst
from smart_racing.model.graph import Edge, Track, Vertex, VertexType
from smart_racing.services.track_loader import FUEL_DISTANCE_RATIO, place_static_obstacles
from smart_racing.services.track_validator import TrackValidator

MAX_ATTEMPTS = 25
CHECKPOINTS = 10
K_NEAREST = 3
INNER_JUNCTIONS = 7
FUEL_STATIONS = 3
NITRO_PICKUPS = 2
SERVICE_GAP = 3  # ring segments between fuel pit lanes (3 lanes on 11 segments)
NITRO_GAP = 2
COORD_PER_DISTANCE = 15.0  # map units per road-distance unit
RING_WINDING = 1.35  # ring roads are longer than the straight line
CENTER = (400.0, 350.0)


@dataclass
class GenerationReport:
    seed: int
    track: Track | None
    valid: bool
    attempts: list[dict] = field(default_factory=list)
    mst_edges: list[tuple[int, int, float]] = field(default_factory=list)
    candidate_edges: list[tuple[int, int, float]] = field(default_factory=list)
    service_placement: dict = field(default_factory=dict)
    obstacle_placement: dict = field(default_factory=dict)


def _dist(a: Vertex, b: Vertex) -> float:
    return math.hypot(a.x - b.x, a.y - b.y)


def _road_length(a: Vertex, b: Vertex, factor: float = 1.0) -> float:
    return max(1.0, round(_dist(a, b) * factor / COORD_PER_DISTANCE, 1))


class _Builder:
    def __init__(self):
        self.vertices: list[Vertex] = []
        self.edges: list[Edge] = []
        self.pairs: set[frozenset] = set()

    def vertex(self, x, y, kind=VertexType.INTERSECTION) -> Vertex:
        v = Vertex(len(self.vertices), round(x, 1), round(y, 1), kind)
        self.vertices.append(v)
        return v

    def road(self, a: Vertex, b: Vertex, distance: float, difficulty: int = 2, shortcut: bool = False) -> bool:
        key = frozenset((a.id, b.id))
        if a.id == b.id or key in self.pairs:
            return False
        self.pairs.add(key)
        self.edges.append(
            Edge(
                len(self.edges), a.id, b.id, float(distance), float(distance) / 4.0,
                float(distance) / FUEL_DISTANCE_RATIO, max(1, min(5, difficulty)), is_shortcut=shortcut,
            )
        )
        return True


def _build_candidate(rng: random.Random, report: GenerationReport, attempt: int):
    b = _Builder()
    cx, cy = CENTER
    rx, ry = rng.uniform(280, 320), rng.uniform(220, 250)
    ring: list[Vertex] = []
    for i in range(CHECKPOINTS + 1):  # start + 10 checkpoints, clockwise from the top
        angle = -math.pi / 2 + 2 * math.pi * i / (CHECKPOINTS + 1) + rng.uniform(-0.12, 0.12)
        radius = rng.uniform(0.9, 1.08)
        kind = VertexType.START if i == 0 else VertexType.CHECKPOINT
        v = b.vertex(cx + rx * radius * math.cos(angle), cy + ry * radius * math.sin(angle), kind)
        if i:
            v.checkpoint_order = i
        ring.append(v)
    start = ring[0]

    inner: list[Vertex] = []
    tries = 0
    while len(inner) < INNER_JUNCTIONS and tries < 500:
        tries += 1
        x, y = cx + rng.uniform(-0.6, 0.6) * rx, cy + rng.uniform(-0.6, 0.6) * ry
        if all(math.hypot(x - p.x, y - p.y) >= 70 for p in inner + ring):
            inner.append(b.vertex(x, y))

    # 2. Candidate roads: k nearest neighbours (finish excluded; it is added
    #    on the timing line afterwards).
    nodes = ring + inner
    candidates: dict[frozenset, tuple[int, int, float]] = {}
    for v in nodes:
        nearest = sorted((u for u in nodes if u.id != v.id), key=lambda u: (_dist(u, v), u.id))[:K_NEAREST]
        for u in nearest:
            a, c = sorted((v.id, u.id))
            candidates[frozenset((a, c))] = (a, c, round(_dist(v, u), 2))
    candidate_list = sorted(candidates.values(), key=lambda e: (e[2], e[0], e[1]))
    report.candidate_edges = candidate_list
    uf = UnionFind([v.id for v in nodes])
    for a, c, _w in candidate_list:
        uf.union(a, c)
    if len({uf.find(v.id) for v in nodes}) > 1:
        return None, ["candidate road graph is disconnected; Kruskal would yield a spanning forest, not a tree"]

    # 3. Kruskal MST backbone.
    mst = kruskal_mst([v.id for v in nodes], candidate_list)
    report.mst_edges = mst["edges"]
    by_id = {v.id: v for v in b.vertices}
    for a, c, _w in mst["edges"]:
        b.road(by_id[a], by_id[c], _road_length(by_id[a], by_id[c]), rng.choice((2, 2, 3)))

    # 4. Lap ring (winding roads) + finish on the timing line.
    for i in range(1, CHECKPOINTS + 1):
        b.road(ring[i - 1], ring[i], _road_length(ring[i - 1], ring[i], RING_WINDING), 2)
    finish = b.vertex(start.x, start.y, VertexType.FINISH)
    b.road(ring[-1], finish, _road_length(ring[-1], start, RING_WINDING), 2)
    b.road(finish, start, 2.0, 1)
    # Alternatives: the shortest candidates the MST did not take.
    mst_pairs = {frozenset((a, c)) for a, c, _ in mst["edges"]}
    extras = [e for e in candidate_list if frozenset(e[:2]) not in mst_pairs][:3]
    for a, c, _w in extras:
        b.road(by_id[a], by_id[c], _road_length(by_id[a], by_id[c]), 3)

    # Two shortcuts: a direct but harder cut between consecutive checkpoints,
    # through a junction pulled inside the ring.
    segments = rng.sample(range(1, CHECKPOINTS), 2)
    for seg in sorted(segments):
        a, c = ring[seg], ring[seg + 1]
        mx, my = (a.x + c.x) / 2, (a.y + c.y) / 2
        j = b.vertex(mx + (cx - mx) * 0.22, my + (cy - my) * 0.22)
        b.road(a, j, _road_length(a, j), 4, shortcut=True)
        b.road(j, c, _road_length(j, c), 4, shortcut=True)

    # 5. Dead-end spur off a junction.
    hub = inner[rng.randrange(len(inner))] if inner else ring[3]
    dx, dy = hub.x - cx, hub.y - cy
    norm = math.hypot(dx, dy) or 1.0
    spur = b.vertex(hub.x + 55 * dx / norm, hub.y + 55 * dy / norm, VertexType.DEAD_END)
    b.road(hub, spur, _road_length(hub, spur), 2)

    # 6a. Pit lanes by backtracking. Fuel stations: FUEL_STATIONS ring
    #     segments pairwise >= SERVICE_GAP segments apart (cyclic), so a
    #     station is always within about a third of a lap. Nitro pickups:
    #     NITRO_PICKUPS of the remaining segments, >= NITRO_GAP apart.
    #     Shortcut segments are excluded in both searches.
    n_seg = CHECKPOINTS + 1  # segments 0..9 between ring vertices, 10 = CP10 -> finish
    order = list(range(n_seg))
    rng.shuffle(order)

    def cyclic_gap(gap):
        def ok(s, t):
            d = abs(s - t)
            return min(d, n_seg - d) >= gap
        return ok

    fuel = backtrack_select([s for s in order if s not in segments], FUEL_STATIONS, cyclic_gap(SERVICE_GAP), reject_reason="fuel_spacing")
    nitro = backtrack_select(
        [s for s in order if s not in segments and s not in fuel.placements], NITRO_PICKUPS, cyclic_gap(NITRO_GAP),
        reject_reason="nitro_spacing",
    )
    report.service_placement = {
        "fuel_segments": fuel.placements, "nitro_segments": nitro.placements,
        "valid": fuel.valid and nitro.valid,
        "explored": fuel.explored_states + nitro.explored_states,
        "pruned": fuel.pruned_states + nitro.pruned_states,
    }
    if not (fuel.valid and nitro.valid):
        return b, ["no pit-lane placement satisfies the service spacing rules"]
    ring_plus_finish = ring + [finish]
    lanes = [(seg, VertexType.FUEL_STATION) for seg in fuel.placements] + [(seg, VertexType.NITRO_PICKUP) for seg in nitro.placements]
    for seg, kind in lanes:
        a, c = ring_plus_finish[seg], ring_plus_finish[seg + 1]
        mx, my = (a.x + c.x) / 2, (a.y + c.y) / 2
        ox, oy = mx - cx, my - cy
        norm = math.hypot(ox, oy) or 1.0
        pit = b.vertex(mx + 38 * ox / norm, my + 38 * oy / norm, kind)
        b.road(a, pit, _road_length(a, pit), 1)
        b.road(pit, c, _road_length(pit, c), 1)

    # 6b. Static obstacles (shared rule with the built-in circuits).
    obstacles = place_static_obstacles(b.vertices, b.edges, {start.id, finish.id}, rotate=attempt * 7)
    report.obstacle_placement = {
        "edges": obstacles.placements, "valid": obstacles.valid,
        "explored": obstacles.explored_states, "pruned": obstacles.pruned_states,
    }
    return b, []


def _to_track(b: _Builder, seed: int) -> Track:
    start = next(v for v in b.vertices if v.type == VertexType.START)
    finish = next(v for v in b.vertices if v.type == VertexType.FINISH)
    checkpoints = [v.id for v in sorted((v for v in b.vertices if v.checkpoint_order), key=lambda v: v.checkpoint_order)]
    return Track(
        f"generated_{seed}", f"Generated Circuit #{seed}", b.vertices, b.edges, start.id, finish.id,
        checkpoints, laps=2, time_limit=600, seed=seed,
        description="Generated by MST backbone + extra roads + backtracking placement.", theme="metro",
    )


def _playtest(track: Track) -> list[str]:
    """Race the candidate once (events off): every racer must finish.

    The static validator checks one-lap fuel feasibility; a full 2-lap race
    with the real engine also catches station spacing the AI cannot use.
    """
    from smart_racing.services.race_engine import RaceEngine

    results = RaceEngine(track, events_enabled=False).run()
    return [f"playtest: racer {r.racer_id} did not finish" for r in results if r.dnf or r.finish_time is None]


def generate_track(seed: int = 1, max_attempts: int = MAX_ATTEMPTS) -> GenerationReport:
    """Build and validate a circuit; retry up to ``max_attempts`` candidates."""
    report = GenerationReport(seed, None, False)
    validator = TrackValidator()
    for attempt in range(1, max_attempts + 1):
        rng = random.Random(seed * 7919 + attempt)
        builder, errors = _build_candidate(rng, report, attempt)
        if not errors and builder is not None:
            track = _to_track(builder, seed)
            verdict = validator.validate(track)
            errors = verdict.errors or _playtest(track)
            if not errors:
                report.attempts.append({"attempt": attempt, "valid": True, "errors": []})
                report.track, report.valid = track, True
                return report
        report.attempts.append({"attempt": attempt, "valid": False, "errors": errors})
    return report


def rejected_example(track: Track) -> dict:
    """Show the validator rejecting a broken variant of a generated circuit.

    The variant keeps the MST backbone but loses its shortcuts and its lap
    ring road between CP1 and CP2 — i.e. what an MST without extra roads
    looks like — so the validator must reject it.
    """
    broken = copy.deepcopy(track)
    cp1, cp2 = broken.checkpoint_ids[0], broken.checkpoint_ids[1]
    broken.edges = [
        e for e in broken.edges
        if not e.is_shortcut and {e.from_id, e.to_id} != {cp1, cp2}
    ]
    for e in broken.edges:
        e.is_shortcut = False
    verdict = TrackValidator().validate(broken)
    return {
        "change": "removed both shortcuts and the CP1-CP2 ring road",
        "valid": verdict.valid,
        "errors": verdict.errors,
    }
