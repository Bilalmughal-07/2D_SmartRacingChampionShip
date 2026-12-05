# This script intentionally keeps report prose as long text literals.
# ruff: noqa: E501
from __future__ import annotations

import csv
import json
import platform
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    Image,
    KeepTogether,
    PageBreak,
    Paragraph,
    Preformatted,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from docs.report_algorithm_details import ALGORITHM_DETAILS

ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "output" / "pdf" / "Smart_Racing_Technical_Report.pdf"


def read_rows(name):
    path = ROOT / "experiments" / "data" / name
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as stream:
        return list(csv.DictReader(stream))


def page_number(canvas, doc):
    canvas.saveState()
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(colors.grey)
    canvas.drawString(
        2 * cm, 1.1 * cm, "Smart Racing Championship | Design and Analysis of Algorithms"
    )
    canvas.drawRightString(19 * cm, 1.1 * cm, f"Page {doc.page}")
    canvas.restoreState()


def table(data, widths=None):
    t = Table(data, colWidths=widths, repeatRows=1)
    t.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#15395b")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#b8c5d1")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#eef4f8")]),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    return t


CHARTS = ROOT / "experiments" / "charts"


def read_json(name):
    path = ROOT / "experiments" / "data" / name
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


CELL = ParagraphStyle("cell", fontName="Helvetica", fontSize=7, leading=8.5)
CELL_HEAD = ParagraphStyle("cellhead", parent=CELL, fontName="Helvetica-Bold", textColor=colors.white)


def csv_table(rows, columns, headers, limit=12):
    """Experiment table whose cells wrap instead of spilling into neighbours."""
    data = [[Paragraph(h, CELL_HEAD) for h in headers]]
    data += [[Paragraph(str(row.get(c, "")), CELL) for c in columns] for row in rows[:limit]]
    weights = [2.2 if c in ("case", "graph", "algorithm") else 1.0 for c in columns]
    unit = 17.4 * cm / sum(weights)
    return table(data, [w * unit for w in weights])


def chart(name, width=15 * cm):
    path = CHARTS / name
    if not path.exists():
        return Spacer(1, 2)
    return Image(str(path), width=width, height=width * 4 / 7.2)


EXPERIMENTS = [
    {
        "title": "Experiment 1 - BFS and DFS",
        "key": "experiment_1",
        "csv": "experiment_1_bfs_dfs.csv",
        "objective": "Measure how BFS and DFS traversal cost grows with V+E on sparse (average degree 2.6) and dense (average degree 8) graphs, and verify their results.",
        "method": "Random undirected graphs with two known components and n = 100, 400, 1600, 6400 vertices; full traversals from vertex 0. Checks: BFS edge count equals unit-weight Dijkstra distance; DFS reports exactly 2 components and finds a cycle.",
        "columns": ["algorithm", "density", "vertices", "edges", "mean_ms", "stdev_ms", "visited", "examined_edges", "us_per_v_plus_e"],
        "headers": ["Alg", "Density", "V", "E", "Mean ms", "Std ms", "Visited", "Examined", "us/(V+E)"],
        "limit": 16,
        "charts": ["experiment_1.png"],
        "limitations": "Python interpreter overhead dominates absolute times; cache effects cause a mild drift at the largest sizes.",
    },
    {
        "title": "Experiment 2 - Dijkstra and A*",
        "key": "experiment_2",
        "csv": "experiment_2_dijkstra_astar.csv",
        "objective": "Compare Dijkstra with A* (admissible straight-line heuristic and h = 0) on the game circuits, generated circuits and growing grids; verify equal optimal cost.",
        "method": "Game circuits use the Balanced weighted cost to a mid-lap checkpoint; grids use road lengths 1.0-1.6 times the straight-line distance (so h is admissible). Recorded: runtime, expanded vertices, relaxed edges, heap operations and final cost.",
        "columns": ["graph", "algorithm", "vertices", "mean_ms", "expanded", "relaxed", "heap_operations", "path_cost", "cost_equals_dijkstra"],
        "headers": ["Graph", "Algorithm", "V", "Mean ms", "Expanded", "Relaxed", "Heap ops", "Cost", "= Dijkstra"],
        "limit": 27,
        "charts": ["experiment_2.png"],
        "limitations": "The weighted circuit cost mixes several terms, so the admissible heuristic is weak there; A* gains are largest when cost is close to geometric distance.",
    },
    {
        "title": "Experiment 3 - DP and Greedy",
        "key": "experiment_3",
        "csv": "experiment_3_dp_greedy.csv",
        "objective": "Compare 0/1 knapsack DP with benefit/cost greedy, including the specification example and two team-created counterexamples, and verify DP against exhaustive search.",
        "method": "Named cases plus random instances with 8-160 items and budgets 25/100/400; exhaustive search on every instance with at most 16 items.",
        "columns": ["case", "items", "budget", "dp_benefit", "greedy_benefit", "exhaustive_benefit", "dp_states", "dp_mean_ms", "greedy_mean_ms"],
        "headers": ["Case", "Items", "Budget", "DP", "Greedy", "Exhaustive", "DP states", "DP ms", "Greedy ms"],
        "limit": 12,
        "charts": ["experiment_3.png"],
        "limitations": "DP is pseudo-polynomial: its table grows with the numeric budget, so very large budgets need scaling.",
    },
    {
        "title": "Experiment 4 - Event Priority Queue",
        "key": "experiment_4",
        "csv": "experiment_4_event_heap.csv",
        "objective": "Measure insertion and extraction cost of the event min-heap and verify ordering, ties, cancellation and expiry.",
        "method": "100 to 20 000 events with random trigger times and priorities; extraction order is compared with sorting by (triggerTime, priority, insertionSequence). A separate scenario checks equal-time ties, a cancelled event and an expiry.",
        "columns": ["events", "insert_mean_ms", "extract_mean_ms", "heap_operations", "comparisons", "us_per_op", "order_ok"],
        "headers": ["Events", "Insert ms", "Extract ms", "Heap ops", "Comparisons", "us/op", "Order ok"],
        "limit": 8,
        "charts": ["experiment_4.png"],
        "limitations": "Lazy cancellation keeps dead entries in the heap until they surface, trading memory for O(1) cancel.",
    },
    {
        "title": "Experiment 5 - Sorting and Top-k",
        "key": "experiment_5",
        "csv": "experiment_5_sorting_topk.csv",
        "objective": "Compare Merge, Quick and Heap Sort on random, sorted, reverse-sorted and duplicate-heavy standings, and size-k heap top-k against a full sort.",
        "method": "n = 100-8000 championship records sorted with the shared comparator; comparisons counted in an untimed run; top-k for k = 1, 10, n/2 and n-1 (see experiment_5_topk_vs_sort.csv).",
        "columns": ["algorithm", "input", "n", "mean_ms", "comparisons", "comparisons_per_nlogn"],
        "headers": ["Algorithm", "Input", "n", "Mean ms", "Comparisons", "Cmp / n log n"],
        "limit": 48,
        "filter": lambda row: row.get("n") in ("2000", "8000"),
        "charts": ["experiment_5.png", "experiment_5_topk.png"],
        "limitations": "Python's own sorted() is faster than all three; the study compares the project implementations under identical conditions.",
    },
]


def experiment_sections(styles, body):
    meta = read_json("experiment_metadata.json")
    summary = read_json("summary.json")
    env = (
        f"Environment: {meta.get('platform', platform.platform())}; Python {str(meta.get('python', platform.python_version())).split()[0]}; "
        f"CPU {meta.get('processor', meta.get('machine', 'unrecorded'))}; logical CPUs {meta.get('logical_cpus', 'unrecorded')}; "
        f"seed {meta.get('seed', '-')}; {meta.get('warmup', 2)} warm-up runs then {meta.get('repetitions', 5)} timed runs (mean/median/std). "
        f"Timing: {meta.get('timing', 'perf_counter')}. Individual repetitions are preserved in experiments/data/timing_samples.csv. Theoretical complexity is discussed separately from measured runtime."
    )
    story = [Paragraph(env, body), Spacer(1, 6)]
    for spec in EXPERIMENTS:
        rows = read_rows(spec["csv"])
        if "filter" in spec:
            rows = [r for r in rows if spec["filter"](r)]
        result = summary.get(spec["key"], {})
        checks = {k: v for k, v in result.items() if k != "finding"}
        block = [
            Paragraph(spec["title"], styles["Heading2"]),
            Paragraph(f"<b>Objective.</b> {spec['objective']}", body),
            Paragraph(f"<b>Method.</b> {spec['method']}", body),
            Spacer(1, 4),
        ]
        story += block
        if rows:
            story.append(csv_table(rows, spec["columns"], spec["headers"], spec["limit"]))
        else:
            story.append(Paragraph("Run run_experiments.py to populate this study.", body))
        story.append(Spacer(1, 4))
        for name in spec["charts"]:
            story.append(chart(name))
        story += [
            Paragraph(f"<b>Verification.</b> {json.dumps(checks)}", body),
            Paragraph(f"<b>Interpretation.</b> {result.get('finding', 'n/a')}", body),
            Paragraph(f"<b>Limitations.</b> {spec['limitations']}", body),
            Paragraph(f"<b>Raw data.</b> experiments/data/{spec['csv']}", body),
            PageBreak(),
        ]
    return story



def build():
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    styles = getSampleStyleSheet()
    styles.add(
        ParagraphStyle(
            name="TitleCenter",
            parent=styles["Title"],
            alignment=TA_CENTER,
            fontSize=24,
            leading=30,
            textColor=colors.HexColor("#15395b"),
            spaceAfter=16,
        )
    )
    styles.add(
        ParagraphStyle(
            name="SubCenter",
            parent=styles["Normal"],
            alignment=TA_CENTER,
            fontSize=12,
            leading=16,
            textColor=colors.HexColor("#4f6475"),
        )
    )
    styles["Heading1"].textColor = colors.HexColor("#15395b")
    styles["Heading2"].textColor = colors.HexColor("#1a5c86")
    body = styles["BodyText"]
    story = []
    story += [
        Spacer(1, 4 * cm),
        Paragraph("SMART RACING CHAMPIONSHIP", styles["TitleCenter"]),
        Paragraph("The Algorithmic Racing Challenge", styles["SubCenter"]),
        Spacer(1, 0.7 * cm),
        Paragraph("Technical Report", styles["TitleCenter"]),
        Paragraph("Design and Analysis of Algorithms", styles["SubCenter"]),
        Spacer(1, 2 * cm),
        Paragraph("Group members: ________________________________", styles["SubCenter"]),
        Paragraph("Registration numbers: __________________________", styles["SubCenter"]),
        Paragraph("Section: __________", styles["SubCenter"]),
        PageBreak(),
    ]
    story += [
        Paragraph("1. Introduction and Problem Statement", styles["Heading1"]),
        Paragraph(
            "Smart Racing Championship is a deterministic 2D top-down racing game designed to demonstrate algorithmic problem solving in a changing road network. Circuits are represented as sparse graphs containing intersections, ordered checkpoints, fuel stations, nitro pickups, shortcuts, obstacles, and dynamic road events. The main engineering goal is not graphical realism; it is the correct modelling, implementation, integration, measurement, and explanation of algorithms used during gameplay.",
            body,
        ),
        Spacer(1, 8),
        Paragraph(
            "The system supports route exploration, weighted route optimization, resource planning, event processing, deterministic opponents, championship ranking, visualization, and reproducible experiments. No machine learning or reinforcement learning is used.",
            body,
        ),
        Paragraph("2. System Architecture and Game Flow", styles["Heading1"]),
        Paragraph(
            "The code is separated into model, algorithm, service, and UI layers. The race engine owns a live graph snapshot and shares it with the route planner, ensuring that closures and restrictions immediately affect gameplay. The Algorithm Lab calls the same services as gameplay rather than using detached demonstrations.",
            body,
        ),
        Spacer(1, 6),
        table(
            [
                ["Layer", "Responsibilities"],
                [
                    "Model",
                    "Graph, track, edge, vertex, event, racer, result, and championship records",
                ],
                [
                    "Algorithms",
                    "BFS, DFS, Dijkstra, A*, DP, Greedy, Backtracking, Kruskal, heaps, sorting",
                ],
                [
                    "Services",
                    "Validation, cost model, route planning, event scheduling, race simulation, scoring",
                ],
                ["UI", "Five screens for menu, explorer, race, lab, and dashboard"],
            ],
            [3.3 * cm, 13.0 * cm],
        ),
        PageBreak(),
    ]
    story += [
        Paragraph("3. Data Models, Assumptions, and Rules", styles["Heading1"]),
        Paragraph(
            "Each circuit is G=(V,E) with adjacency lists. Vertex records store coordinates, type, checkpoint order, and service availability. Edge records store distance, base time, fuel cost, difficulty, status, shortcut flag, direction, and independent temporary effects. The validator checks checkpoint count/order, shortcuts, cycles, dead ends, reachability, and numeric invariants before a track is playable.",
            body,
        ),
        Paragraph(
            "Route cost is a non-negative normalized scalar combining distance, effective time, fuel, difficulty, and obstacle penalty. Balanced, Speed, Economy, and Safety presets use different documented weights. The same cost is displayed to the player and optimized by Dijkstra/A*.",
            body,
        ),
        Paragraph(
            "The implementation freezes 100 fuel units, fuelCost = distance / 2.95 per road (tuned by simulation so fuel is decisive: every racer burns at least 75% of a tank in a 2-lap race and at least half of the field must refuel), a 40-unit station purchase cap, a 3-second positive-purchase stop, three nitro charges, two laps, three static obstacles per circuit (penalty 3, placed by backtracking) and a 600-second race limit. Event ordering is (triggerTime, priority, insertionSequence). Finished ties use racer ID; unfinished racers are ranked by completed laps, checkpoints, elapsed time, and racer ID.",
            body,
        ),
        Paragraph(
            "The same rules apply to the player and the opponents: full throttle equals the AI's normal pace, sprint is available to every racer (opponents use it by a fixed rule), and every racer shares refuelling and recovery rules. DP identifies required fuel stops over the remaining laps; the engine purchases up to the legal 40-unit cap there to retain an event/boost reserve. Refuelling is permitted only at a vertex, never mid-road. The recovery policy is identical for all racers: with no legal route a racer waits (elapsed time keeps counting) and is marked DNF after 10 s if no scheduled event can reopen a road, or after 60 s in any case; a racer without fuel for the rest of its current road is marked DNF after 5 s unless it waits at a station that may reopen.",
            body,
        ),
        Paragraph("4. Algorithm Design and Integration", styles["Heading1"]),
        table(
            [
                ["Algorithm", "Functional role", "Complexity"],
                ["BFS", "Reachability and minimum-edge route", "O(V+E)"],
                [
                    "DFS",
                    "Traversal, cycle, components, dead ends, bounded alternatives",
                    "O(V+E) traversal",
                ],
                ["Dijkstra", "Optimal weighted route with non-negative cost", "O((V+E) log V)"],
                ["A*", "Heuristic-guided optimal route", "Worst case comparable to Dijkstra"],
                ["DP", "0/1 pickup and refuelling planning", "Pseudo-polynomial"],
                ["Greedy", "Benefit/cost pickup heuristic", "O(m log m)"],
                ["Backtracking", "Pit-lane, service and obstacle placement with spacing pruning", "Exponential worst case"],
                ["Kruskal / Prim", "Undirected MST backbone of generated circuits (Kruskal); Prim shown for comparison", "O(E log E) / O(E log V)"],
                ["Binary heap (own)", "Race events, Dijkstra/A*, Heap Sort and top-k (no heapq)", "O(log n) update/extract"],
                ["Merge/Quick/Heap Sort", "Championship rankings with one total comparator", "O(n log n); Quick Sort expected"],
            ],
            [3.5 * cm, 9.5 * cm, 3.3 * cm],
        ),
        PageBreak(),
    ]
    story += [
        Paragraph("4.1 Pseudocode and Correctness", styles["Heading1"]),
    ]
    code_style = ParagraphStyle("AlgorithmCode", fontName="Courier", fontSize=8, leading=11,
                                spaceBefore=5, spaceAfter=8)
    for name, pseudocode, reasoning in ALGORITHM_DETAILS:
        story += [KeepTogether([Paragraph(name, styles["Heading2"]),
                  Preformatted(pseudocode, code_style), Paragraph(reasoning, body), Spacer(1, 10)])]
    story += [PageBreak(),
        Paragraph("5. Gameplay Integration", styles["Heading1"]),
        Paragraph(
            "During planning, BFS and DFS explore graph structure; Dijkstra and A* plan checkpoint-aware route legs; DP and Greedy recommend pickup/refuelling decisions. During racing, the event heap applies closures and temporary restrictions, the graph is updated in place, and each affected racer recalculates from its current state. Opponents follow fixed strategies and share fuel, checkpoint, route, and recovery rules with the player.",
            body,
        ),
        Paragraph(
            "The championship dashboard aggregates race results and applies one total comparator to Merge Sort, Quick Sort, Heap Sort, and heap-based top-k retrieval. The complete rankings must match exactly across methods.",
            body,
        ),
        Paragraph(
            "Two front ends share one implementation. The Arcade desktop game and the web frontend (python run_web.py) both call the same planner, race engine, algorithms and scoring; the web screens reach them through a small JSON API, so routes, live races, Algorithm Lab traces and championship standings are produced by the gameplay code itself. New circuits are produced by the generator pipeline: k-nearest candidate roads, a Kruskal MST backbone, extra ring/shortcut/alternative roads, backtracking placement of pit lanes and obstacles, then the track validator and a playtest race; invalid candidates are rejected with reasons.",
            body,
        ),
        Paragraph("6. Testing Strategy", styles["Heading1"]),
        Paragraph(
            "Automated tests cover empty/singleton/disconnected/cyclic/branching/dead-end graphs; source-equals-target and unreachable routing; blocked roads, zero-weight parent cycles and Lab A* heuristic parity; fuel and capacity limits; unavailable stations; zero-cost items; event ties, cancellations, expirations, and overlapping effects; duplicate-heavy sorting; and complete deterministic races.",
            body,
        ),
        Paragraph(
            "A deterministic replay test runs the same track twice and compares finish order and times. Each race uses a fresh deep-copied graph so service state and collected pickups cannot leak between races.",
            body,
        ),
        Paragraph("7. Experimental Studies", styles["Heading1"]),
        Paragraph(
            "The experiment runner uses two warm-up calls and five timed repetitions, excludes rendering and file I/O from timed sections, stores raw CSV data, and generates charts. The seed and environment metadata are written with the measurements.",
            body,
        ),
    ]
    story += experiment_sections(styles, body)
    story += [
        PageBreak(),
        Paragraph("8. Limitations, Advanced Challenges, and Future Work", styles["Heading1"]),
        Paragraph(
            "The current build uses procedurally drawn graphics and deterministic JSON circuits rather than an asset-heavy production game. The live Pygame UI is intentionally compact so the algorithm state remains readable. The scalar route cost is useful for a single optimizer but cannot represent every Pareto-optimal trade-off between time, fuel, safety, and obstacles; changing weights can change the selected route.",
            body,
        ),
        Paragraph(
            "Advanced challenges completed: (1) automatic track generation with an MST backbone, extra roads, backtracking placement and a validator that rejects broken candidates (python run_generate_track.py, or 'Generate new circuit' in the web Track Explorer); (2) multi-objective planning with Balanced, Speed, Economy and Safety presets that select different routes on the same circuit; (3) live championship analytics with a size-k heap top-k compared against full sorting. Future work could add a Pareto-front planner instead of one weighted scalar cost, richer generation controls and a persisted mid-race checkpoint save. Group identity fields remain draft placeholders until the actual member details are supplied.",
            body,
        ),
        Paragraph("9. Conclusion", styles["Heading1"]),
        Paragraph(
            "Smart Racing Championship integrates the required algorithm families into a functioning, testable, and reproducible racing system. The project demonstrates graph modelling, shortest-path optimality, heuristic search, pseudo-polynomial resource planning, deterministic priority queues, constrained generation, sorting, top-k retrieval, complexity analysis, and empirical comparison in one coherent application.",
            body,
        ),
        Paragraph(
            "References and acknowledgements: the supplied Smart Racing Championship project specification; Python standard library; pygame-ce (LGPL); Arcade and pyglet (BSD); Matplotlib (PSF-based license); ReportLab (BSD); pytest (MIT); Ruff (MIT); PyInstaller (GPL with bootloader exception). The original generated menu background is bundled; race artwork and audio are procedural. See LICENSES.md for source links and web-font attribution.",
            body,
        ),
    ]
    doc = SimpleDocTemplate(
        str(OUTPUT),
        pagesize=A4,
        rightMargin=1.8 * cm,
        leftMargin=1.8 * cm,
        topMargin=1.8 * cm,
        bottomMargin=1.8 * cm,
        title="Smart Racing Technical Report",
        author="Smart Racing Championship",
    )
    doc.build(story, onFirstPage=page_number, onLaterPages=page_number)
    print(OUTPUT)


if __name__ == "__main__":
    build()
