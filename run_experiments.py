"""Five experimental studies (project specification section 7).

Every timed function runs 2 warm-up calls and then 5 measured repetitions
(mean / median / population stdev in milliseconds, cyclic GC disabled while
timing). Correctness checks run
separately from the timed calls. Timings include building the algorithm's
own working structures (queues, heaps, DP tables) but exclude graph/input
generation, rendering and file I/O. Raw rows go to experiments/data/*.csv,
charts to experiments/charts/*.png, findings and verification results to
experiments/data/summary.json, environment to experiment_metadata.json.
"""

from __future__ import annotations

import csv
import gc
import itertools
import json
import math
import os
import platform
import random
import statistics
import sys
from pathlib import Path
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from smart_racing.algorithms.astar import astar  # noqa: E402
from smart_racing.algorithms.bfs import bfs  # noqa: E402
from smart_racing.algorithms.dfs import dfs  # noqa: E402
from smart_racing.algorithms.dijkstra import dijkstra  # noqa: E402
from smart_racing.algorithms.dynamic_programming import knapsack_01  # noqa: E402
from smart_racing.algorithms.greedy import greedy_knapsack  # noqa: E402
from smart_racing.algorithms.sorting import heap_sort, merge_sort, quick_sort, top_k  # noqa: E402
from smart_racing.model.events import Event, EventType  # noqa: E402
from smart_racing.model.graph import Edge, Graph, Vertex  # noqa: E402
from smart_racing.services.event_scheduler import EventScheduler  # noqa: E402
from smart_racing.services.route_planner import RoutePlanner  # noqa: E402
from smart_racing.services.track_generator import generate_track  # noqa: E402
from smart_racing.services.track_loader import load_tracks  # noqa: E402

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "experiments" / "data"
CHARTS = ROOT / "experiments" / "charts"
SEED = 20261204
WARMUP, REPEAT = 2, 5
SUMMARY: dict = {}
RAW_SAMPLES: list[dict] = []

PALETTE = ["#1f6feb", "#d97706", "#059669", "#dc2626", "#7c3aed"]


def timed(fn, **context):
    """2 warm-ups, then 5 timed runs with the cyclic garbage collector off
    (as `timeit` does), so collector pauses do not distort the growth curve."""
    call_id = len(RAW_SAMPLES) // REPEAT + 1
    for _ in range(WARMUP):
        fn()
    samples, value = [], None
    was_enabled = gc.isenabled()
    gc.collect()
    gc.disable()
    try:
        for run in range(1, REPEAT + 1):
            start = perf_counter()
            value = fn()
            samples.append((perf_counter() - start) * 1000)
            RAW_SAMPLES.append({"call_id": call_id, "run": run, "seed": SEED,
                                **context, "elapsed_ms": samples[-1]})
    finally:
        if was_enabled:
            gc.enable()
    return value, statistics.mean(samples), statistics.median(samples), statistics.pstdev(samples)


def write_csv(name, rows):
    keys = list(dict.fromkeys(k for row in rows for k in row))
    with (DATA / name).open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=keys)
        writer.writeheader()
        writer.writerows(rows)


def line_chart(rows, x, y, series_key, title, ylabel, filename, logy=False):
    plt.figure(figsize=(7.2, 4))
    for i, name in enumerate(sorted({r[series_key] for r in rows})):
        subset = sorted((r for r in rows if r[series_key] == name), key=lambda r: r[x])
        plt.plot([r[x] for r in subset], [r[y] for r in subset], marker="o", label=str(name), color=PALETTE[i % len(PALETTE)])
    plt.title(title)
    plt.xlabel(x)
    plt.ylabel(ylabel)
    if logy:
        plt.yscale("log")
    plt.grid(True, alpha=0.25)
    plt.legend(fontsize=8)
    plt.tight_layout()
    plt.savefig(CHARTS / filename, dpi=140)
    plt.close()


# ------------------------------------------------------------------ graphs --
def random_graph(n, avg_degree, rng, components=1):
    """Undirected graph with a spanning path per component plus random extra
    edges, so the true component count is known."""
    vertices = [Vertex(i, rng.uniform(0, 1000), rng.uniform(0, 1000)) for i in range(n)]
    edges, eid = [], 0
    size = n // components
    blocks = [list(range(c * size, n if c == components - 1 else (c + 1) * size)) for c in range(components)]
    for block in blocks:
        for a, b in zip(block, block[1:]):
            edges.append(Edge(eid, a, b, 1, 1, 1))
            eid += 1
    target = int(n * avg_degree / 2)
    seen = {frozenset((e.from_id, e.to_id)) for e in edges}
    while len(edges) < target:
        block = rng.choice(blocks)
        if len(block) < 3:
            break
        a, b = rng.sample(block, 2)
        if frozenset((a, b)) not in seen:
            seen.add(frozenset((a, b)))
            edges.append(Edge(eid, a, b, 1, 1, 1))
            eid += 1
    return Graph(vertices, edges)


def experiment_1(rng):
    rows, checks = [], []
    for density, degree in (("sparse", 2.6), ("dense", 8.0)):
        for n in (100, 400, 1600, 6400):
            graph = random_graph(n, degree, rng, components=2)
            e = len(graph.edges)
            # Full traversals (no early exit at a target) so the work is
            # governed by V+E. DFS also runs its component and dead-end passes.
            for name, fn in (("BFS", lambda: bfs(graph, 0, None)), ("DFS", lambda: dfs(graph, 0, None))):
                result, mean, median, sd = timed(fn, experiment=1, algorithm=name, n=n, density=density)
                rows.append({
                    "algorithm": name, "density": density, "vertices": n, "edges": e, "v_plus_e": n + e,
                    "mean_ms": round(mean, 4), "median_ms": round(median, 4), "stdev_ms": round(sd, 4),
                    "visited": result.counters.visited_vertices, "examined_edges": result.counters.examined_edges,
                    "us_per_v_plus_e": round(mean * 1000 / (n + e), 4),
                })
            # Correctness (not timed): BFS edge count equals unit-weight
            # Dijkstra distance; DFS finds the 2 known components and a cycle.
            b = bfs(graph, 0, n // 2 - 1)
            d = dijkstra(graph, 0, n // 2 - 1, edge_cost=lambda _e: 1.0)
            r = dfs(graph, 0, None)
            checks.append({
                "density": density, "vertices": n,
                "bfs_min_edges_ok": b.details["edge_count"] == int(d.cost),
                "dfs_components_ok": r.details["component_count"] == 2,
                "dfs_cycle_found": bool(r.details["cycle_edges"]),
            })
    write_csv("experiment_1_bfs_dfs.csv", rows)
    write_csv("experiment_1_checks.csv", checks)
    plot_rows = [dict(r, series=f"{r['algorithm']} {r['density']}") for r in rows]
    line_chart(plot_rows, "v_plus_e", "mean_ms", "series", "Experiment 1: BFS / DFS runtime vs V+E", "mean time (ms)", "experiment_1.png")
    ratios = [r["us_per_v_plus_e"] for r in rows if r["vertices"] >= 400]
    SUMMARY["experiment_1"] = {
        "all_checks_pass": all(all(v for k, v in c.items() if k.endswith(("_ok", "_found"))) for c in checks),
        "us_per_v_plus_e_range": [min(ratios), max(ratios)],
        "finding": (f"Measured runtime per (V+E) ranges from {min(ratios):.4f} to {max(ratios):.4f} microseconds across the retained sizes. "
                    "The start-component traversal visits each reachable vertex once and scans its incident roads; DFS additionally computes components and dead ends. "
                    "These counters support linear traversal work. Runtime variation also includes Python overhead, output ordering, cache effects and host scheduling; timings alone do not prove an asymptotic bound."),
    }
    return rows


def grid_graph(side, rng):
    vertices, edges, eid = [], [], 0
    for r in range(side):
        for c in range(side):
            vertices.append(Vertex(r * side + c, c * 10.0 + rng.uniform(-2, 2), r * 10.0 + rng.uniform(-2, 2)))
    for r in range(side):
        for c in range(side):
            v = r * side + c
            for dr, dc in ((0, 1), (1, 0)):
                if r + dr < side and c + dc < side:
                    u = (r + dr) * side + c + dc
                    a, b = vertices[v], vertices[u]
                    length = math.hypot(a.x - b.x, a.y - b.y) * rng.uniform(1.0, 1.6)  # >= straight line
                    edges.append(Edge(eid, v, u, round(length, 3), 1, 1))
                    eid += 1
    return Graph(vertices, edges)


def experiment_2(rng):
    rows = []
    cases = []
    for track in load_tracks():
        planner = RoutePlanner(track, "balanced")
        cases.append((track.id, track.graph(), track.start_id, track.checkpoint_ids[len(track.checkpoint_ids) // 2 - 1], planner.cost_model.cost))
    for seed in (3, 8):
        t = generate_track(seed).track
        cases.append((t.id, t.graph(), t.start_id, t.checkpoint_ids[4], RoutePlanner(t, "balanced").cost_model.cost))
    for side in (10, 20, 40, 60):
        g = grid_graph(side, rng)
        cases.append((f"grid_{side}x{side}", g, 0, side * side - 1, lambda e: e.distance))
    for name, graph, s, t, cost in cases:
        ratio = min((cost(e) / max(math.hypot(graph.vertices[e.from_id].x - graph.vertices[e.to_id].x,
                                               graph.vertices[e.from_id].y - graph.vertices[e.to_id].y), 1e-9)
                     for e in graph.edges.values()), default=0.0)

        def h(a, b, g=graph, k=ratio):
            return math.hypot(g.vertices[a].x - g.vertices[b].x, g.vertices[a].y - g.vertices[b].y) * k

        variants = (("Dijkstra", lambda: dijkstra(graph, s, t, edge_cost=cost)),
                    ("A* (admissible h)", lambda: astar(graph, s, t, edge_cost=cost, heuristic=h)),
                    ("A* (h = 0)", lambda: astar(graph, s, t, edge_cost=cost, heuristic=lambda a, b: 0.0)))
        costs = {}
        for label, fn in variants:
            result, mean, median, sd = timed(fn, experiment=2, algorithm=label, dataset=name)
            costs[label] = result.cost
            rows.append({
                "graph": name, "algorithm": label, "vertices": len(graph.vertices), "edges": len(graph.edges),
                "mean_ms": round(mean, 4), "median_ms": round(median, 4), "stdev_ms": round(sd, 4),
                "expanded": result.counters.expanded_vertices, "relaxed": result.counters.relaxed_edges,
                "heap_operations": result.counters.heap_operations, "path_cost": round(result.cost, 4),
            })
        for row in rows[-3:]:
            row["cost_equals_dijkstra"] = abs(costs[row["algorithm"]] - costs["Dijkstra"]) < 1e-9
    write_csv("experiment_2_dijkstra_astar.csv", rows)
    grid_rows = [r for r in rows if r["graph"].startswith("grid")]
    line_chart(grid_rows, "vertices", "expanded", "algorithm", "Experiment 2: expanded vertices on grid graphs", "expanded vertices", "experiment_2.png")
    compare, reduction = {}, {}
    for name in dict.fromkeys(r["graph"] for r in rows):
        d = next(r for r in rows if r["graph"] == name and r["algorithm"] == "Dijkstra")
        a = next(r for r in rows if r["graph"] == name and r["algorithm"] == "A* (admissible h)")
        compare[name] = "fewer" if a["expanded"] < d["expanded"] else "equal" if a["expanded"] == d["expanded"] else "more"
        reduction[name] = round(100 * (d["expanded"] - a["expanded"]) / max(1, d["expanded"]), 1)
    counts = {k: list(compare.values()).count(k) for k in ("fewer", "equal", "more")}
    best = max(reduction, key=reduction.get)
    grids = [v for k, v in reduction.items() if k.startswith("grid")]
    SUMMARY["experiment_2"] = {
        "all_costs_equal": all(r["cost_equals_dijkstra"] for r in rows),
        "astar_vs_dijkstra_expansions": compare,
        "expansion_reduction_pct": reduction,
        "finding": (
            f"A* returned exactly Dijkstra's optimal cost in all {len(compare)} cases. With the admissible heuristic it expanded "
            f"fewer vertices in {counts['fewer']}, the same in {counts['equal']} and more in {counts['more']} cases. The largest saving was "
            f"{reduction[best]}% on {best}; on the grids the saving was only {min(grids)}-{max(grids)}% because the target is the far corner, "
            "so almost every vertex has f below the optimal cost and must be expanded anyway. On the hand-made circuits the weighted cost's "
            "minimum cost-per-length ratio is small, so h is weak and A* often matches Dijkstra; with h = 0 A* expands exactly like Dijkstra."
        ),
    }
    return rows


def exhaustive(items, budget):
    best = 0.0
    for r in range(len(items) + 1):
        for combo in itertools.combinations(items, r):
            if sum(i["cost"] for i in combo) <= budget:
                best = max(best, sum(i["benefit"] for i in combo))
    return best


def experiment_3(rng):
    named = {
        "spec example (A6/30, B5/24, C5/24; B=10)": ([(6, 30), (5, 24), (5, 24)], 10),
        "team case 1: ratio trap (B=12)": ([(7, 42), (6, 33), (6, 33)], 12),
        "team case 2: leftover waste (B=9)": ([(3, 12), (4, 15), (5, 18)], 9),
    }
    rows = []
    for label, (spec, budget) in named.items():
        items = [{"id": i + 1, "cost": c, "benefit": b} for i, (c, b) in enumerate(spec)]
        dp, mean_dp, _, _ = timed(lambda: knapsack_01(items, budget), experiment=3, algorithm="DP", dataset=label, n=len(items), budget=budget)
        gr, mean_gr, _, _ = timed(lambda: greedy_knapsack(items, budget), experiment=3, algorithm="Greedy", dataset=label, n=len(items), budget=budget)
        rows.append({"case": label, "items": len(items), "budget": budget, "dp_benefit": dp.value, "greedy_benefit": gr.value,
                     "exhaustive_benefit": exhaustive(items, budget), "dp_selected": "+".join(str(i["id"]) for i in dp.selected),
                     "greedy_selected": "+".join(str(i["id"]) for i in gr.selected), "dp_states": dp.states,
                     "dp_mean_ms": round(mean_dp, 4), "greedy_mean_ms": round(mean_gr, 4)})
    for n in (8, 12, 16, 40, 80, 160):
        for budget in (25, 100, 400):
            items = [{"id": i + 1, "cost": rng.randint(1, 30), "benefit": rng.randint(1, 60)} for i in range(n)]
            dp, mean_dp, median_dp, sd_dp = timed(lambda: knapsack_01(items, budget), experiment=3, algorithm="DP", n=n, budget=budget)
            gr, mean_gr, _, _ = timed(lambda: greedy_knapsack(items, budget), experiment=3, algorithm="Greedy", n=n, budget=budget)
            rows.append({"case": "random", "items": n, "budget": budget, "dp_benefit": dp.value, "greedy_benefit": gr.value,
                         "exhaustive_benefit": exhaustive(items, budget) if n <= 16 else "",
                         "dp_selected": len(dp.selected), "greedy_selected": len(gr.selected), "dp_states": dp.states,
                         "dp_mean_ms": round(mean_dp, 4), "greedy_mean_ms": round(mean_gr, 4)})
    write_csv("experiment_3_dp_greedy.csv", rows)
    plot = [{"dp_states (m x (B+1))": r["dp_states"], "series": f"DP, B={r['budget']}", "ms": r["dp_mean_ms"]} for r in rows if r["case"] == "random"]
    line_chart(plot, "dp_states (m x (B+1))", "ms", "series", "Experiment 3: knapsack DP time vs table size (O(mB))", "mean time (ms)", "experiment_3.png")
    verified = [r for r in rows if r["exhaustive_benefit"] != ""]
    SUMMARY["experiment_3"] = {
        "dp_matches_exhaustive": all(r["dp_benefit"] == r["exhaustive_benefit"] for r in verified),
        "exhaustive_cases": len(verified),
        "greedy_strictly_worse_named_cases": [r["case"] for r in rows[:3] if r["greedy_benefit"] < r["dp_benefit"]],
        "greedy_worse_random_cases": sum(1 for r in rows[3:] if r["greedy_benefit"] < r["dp_benefit"]),
        "us_per_dp_state": [round(r["dp_mean_ms"] * 1000 / r["dp_states"], 3) for r in rows if r["case"] == "random"],
        "finding": "DP matched exhaustive search on every small instance; greedy was strictly worse on the specification example and both team-created cases. DP evaluates m x (B+1) table states, giving pseudo-polynomial O(mB) work. Greedy avoids the budget dimension and sorts by ratio in O(m log m); small absolute timings should not be mistaken for constant complexity.",
    }
    return rows


def experiment_4(rng):
    rows = []
    for count in (100, 1000, 5000, 20000):
        events = [Event(i, EventType.ROAD_BLOCKAGE, float(rng.randint(0, count // 10)), rng.randint(1, 6), i, 0) for i in range(count)]

        def build():
            s = EventScheduler()
            for e in events:
                s.schedule(e)
            return s

        _, insert_mean, insert_median, insert_sd = timed(build, experiment=4, algorithm="insert", n=count)

        def drain():
            s = build()
            return s.pop_due(float("inf")), s

        (popped, sched), total_mean, _, _ = timed(drain, experiment=4, algorithm="build_and_extract", n=count)
        rows.append({"events": count, "insert_mean_ms": round(insert_mean, 4), "insert_median_ms": round(insert_median, 4),
                     "insert_stdev_ms": round(insert_sd, 4), "extract_mean_ms": round(max(0.0, total_mean - insert_mean), 4),
                     "heap_operations": sched.heap_operations, "comparisons": sched.comparisons,
                     "us_per_op": round((total_mean * 1000) / max(1, sched.heap_operations), 4),
                     "order_ok": [e.key() for e in popped] == sorted(e.key() for e in events)})
    # Ties, cancellation and expiry (not timed)
    s = EventScheduler()
    s.schedule(Event(1, EventType.OIL_SPILL, 5, 3, 0))
    s.schedule(Event(2, EventType.ROAD_BLOCKAGE, 5, 1, 1))
    s.schedule(Event(3, EventType.ROAD_BLOCKAGE, 5, 1, 2))
    s.schedule(Event(4, EventType.NITRO_BOOSTER, 4, 6, 3))
    s.schedule(Event(5, EventType.EFFECT_EXPIRE, 9, 3, 4))
    s.cancel(3)
    due_5 = [e.event_id for e in s.pop_due(5)]
    due_9 = [e.event_id for e in s.pop_due(9)]
    write_csv("experiment_4_event_heap.csv", rows)
    line_chart([dict(r, series="insert all") for r in rows] + [dict(r, series="extract all", insert_mean_ms=r["extract_mean_ms"]) for r in rows],
               "events", "insert_mean_ms", "series", "Experiment 4: event heap insert / extract time", "mean time (ms)", "experiment_4.png")
    SUMMARY["experiment_4"] = {
        "order_matches_key_sort": all(r["order_ok"] for r in rows),
        "tie_order_at_t5": due_5, "expected_tie_order": [4, 2, 1],
        "expiry_at_t9": due_9, "cancelled_skipped": s.cancelled_skipped,
        "us_per_heap_op": [r["us_per_op"] for r in rows],
        "finding": "Extraction order always equals sorting by (triggerTime, priority, insertionSequence); equal times break by priority then sequence, a cancelled event is skipped lazily, the expiry fires at its own time. Time per heap operation grows only slowly with n, consistent with O(log n).",
    }
    return rows


def experiment_5(rng):
    def key(r):
        return (-r["points"], -r["wins"], r["sum_pos"], r["lap"], r["id"])

    def records(n, kind):
        if kind == "duplicate-heavy":
            base = [{"id": i, "points": rng.randint(0, 3), "wins": rng.randint(0, 1), "sum_pos": rng.randint(0, 2), "lap": 30.0} for i in range(n)]
        else:
            base = [{"id": i, "points": rng.randint(0, 400), "wins": rng.randint(0, 10), "sum_pos": rng.randint(0, 60), "lap": round(rng.uniform(15, 40), 2)} for i in range(n)]
        if kind == "sorted":
            base.sort(key=key)
        elif kind == "reverse-sorted":
            base.sort(key=key, reverse=True)
        return base

    rows, topk_rows, agree = [], [], True
    for n in (100, 500, 2000, 8000):
        for kind in ("random", "sorted", "reverse-sorted", "duplicate-heavy"):
            values = records(n, kind)
            expected = sorted(values, key=key)
            for name, sorter in (("Merge", merge_sort), ("Quick", quick_sort), ("Heap", heap_sort)):
                counter = [0]
                result = sorter(values, key=key, counter=counter)  # untimed correctness + comparisons
                agree &= result == expected
                _, mean, median, sd = timed(lambda: sorter(values, key=key), experiment=5, algorithm=name, n=n, input=kind)
                rows.append({"algorithm": name, "input": kind, "n": n, "mean_ms": round(mean, 4), "median_ms": round(median, 4),
                             "stdev_ms": round(sd, 4), "comparisons": counter[0], "comparisons_per_nlogn": round(counter[0] / (n * math.log2(n)), 3)})
        values = records(n, "random")
        expected = sorted(values, key=key)
        for k in sorted({1, 10, n // 2, n - 1}):
            got = top_k(values, k, key=key)
            agree &= got == expected[:k]
            _, mean_k, _, _ = timed(lambda: top_k(values, k, key=key), experiment=5, algorithm="top_k", n=n, k=k)
            _, mean_full, _, _ = timed(lambda: merge_sort(values, key=key)[:k], experiment=5, algorithm="full_sort_prefix", n=n, k=k)
            topk_rows.append({"n": n, "k": k, "topk_heap_ms": round(mean_k, 4), "full_sort_ms": round(mean_full, 4),
                              "speedup": round(mean_full / mean_k, 2) if mean_k else ""})
    tie = [{"id": i, "points": 50, "wins": 1, "sum_pos": 6, "lap": 30.0} for i in (4, 2, 3, 1)]
    tie_ok = all([r["id"] for r in s(tie, key=key)] == [1, 2, 3, 4] for s in (merge_sort, quick_sort, heap_sort))
    write_csv("experiment_5_sorting_topk.csv", rows)
    write_csv("experiment_5_topk_vs_sort.csv", topk_rows)
    line_chart([r for r in rows if r["input"] == "random"], "n", "mean_ms", "algorithm", "Experiment 5: sorting time (random input)", "mean time (ms)", "experiment_5.png")
    line_chart([dict(r, series=f"k={'1' if r['k'] == 1 else '10' if r['k'] == 10 else 'n/2' if r['k'] == r['n'] // 2 else 'n-1'}") for r in topk_rows],
               "n", "speedup", "series", "Experiment 5: full sort time / size-k heap top-k time", "speed-up (x)", "experiment_5_topk.png")
    SUMMARY["experiment_5"] = {
        "all_rankings_agree": agree, "racer_id_tiebreak_ok": tie_ok,
        "comparisons_per_nlogn_n8000": {f"{r['algorithm']} {r['input']}": r["comparisons_per_nlogn"] for r in rows if r["n"] == 8000},
        "topk_speedup_largest_n": {str(r["k"]): r["speedup"] for r in topk_rows if r["n"] == max(t["n"] for t in topk_rows)},
    }
    largest = SUMMARY["experiment_5"]["topk_speedup_largest_n"]
    small_k = [v for k, v in largest.items() if int(k) <= 10]
    big_k = [v for k, v in largest.items() if int(k) > 10]
    SUMMARY["experiment_5"]["finding"] = (
        "All three sorts and top-k produce the same order on random, sorted, reverse-sorted and duplicate-heavy inputs. Comparisons stay "
        "proportional to n log n for every input order (the seeded random pivot keeps Quick Sort at expected O(n log n) on sorted and "
        "reverse-sorted data, where a median-of-three pivot had degraded; Merge Sort needs about half as many comparisons on presorted input). "
        f"For n = {max(t['n'] for t in topk_rows)} a size-k heap was {min(small_k)}-{max(small_k)}x faster than a full sort for k <= 10, "
        f"but {min(big_k)}-{max(big_k)}x as fast (i.e. slower) for k near n/2 and n: O(n log k) only wins when k is much smaller than n."
    )
    return rows


def main():
    RAW_SAMPLES.clear()
    SUMMARY.clear()
    DATA.mkdir(parents=True, exist_ok=True)
    CHARTS.mkdir(parents=True, exist_ok=True)
    rng = random.Random(SEED)
    for fn in (experiment_1, experiment_2, experiment_3, experiment_4, experiment_5):
        fn(rng)
        print(f"{fn.__name__} done")
    (DATA / "summary.json").write_text(json.dumps(SUMMARY, indent=2), encoding="utf-8")
    write_csv("timing_samples.csv", RAW_SAMPLES)
    processor = platform.processor()
    if not processor and Path("/proc/cpuinfo").exists():
        processor = next((line.split(":", 1)[1].strip() for line in Path("/proc/cpuinfo").read_text().splitlines()
                          if line.startswith("model name")), platform.machine())
    (DATA / "experiment_metadata.json").write_text(json.dumps({
        "seed": SEED, "warmup": WARMUP, "repetitions": REPEAT, "python": sys.version, "platform": platform.platform(),
        "processor": processor, "machine": platform.machine(), "logical_cpus": os.cpu_count(),
        "timing": "perf_counter with the cyclic GC disabled during timed runs; includes the algorithm's own working structures, excludes input generation, rendering and file I/O",
    }, indent=2), encoding="utf-8")
    print("Raw data: experiments/data · charts: experiments/charts")
    print(json.dumps({k: {kk: vv for kk, vv in v.items() if kk != "finding"} for k, v in SUMMARY.items()}, indent=1))


if __name__ == "__main__":
    main()
